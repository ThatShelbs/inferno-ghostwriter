from __future__ import annotations

import httpx
import pytest

from inferno_ghostwriter.db import ProjectReference
from inferno_ghostwriter.llm import Citation, ResearchResult
from inferno_ghostwriter.writer.closing import ClosingPlan
from inferno_ghostwriter.writer.dials import auto_reference_count
from inferno_ghostwriter.writer.links import HttpLinkChecker
from inferno_ghostwriter.writer.references import (
    PlannedReference,
    add_go_deeper,
    check_edit,
    in_post,
    norm_url,
    plan_references,
    remove_go_deeper,
)
from inferno_ghostwriter.writer.schemas import ReferenceEdit, ReferencePlan, ReferenceSlot

POST = """# Title

*Subtitle line.*

{{image:hero}}

First paragraph says something. It has two sentences.

## Section

Second paragraph makes a claim.

```python
code = "Do not anchor here."
```

Third paragraph wraps up.

{{image:meme}}
"""


def slot(kind: str, anchor: str = "", placement: str = "inline") -> ReferenceSlot:
    return ReferenceSlot(kind=kind, placement=placement, anchor=anchor, purpose="p", query="q")  # type: ignore[arg-type]


def edit(replace: str, *, url: str = "", quote: str = "") -> ReferenceEdit:
    return ReferenceEdit(slot="r1", find="", replace=replace, url=url, title="", speaker="", quote=quote)


@pytest.mark.parametrize(("words", "count"), [(800, 8), (1500, 10), (2000, 13), (3000, 20), (4500, 30), (6000, 30)])
def test_reference_count_grows_with_length(words: int, count: int) -> None:
    assert auto_reference_count(words) == count


def test_plan_keeps_placeable_slots_only() -> None:
    plan = ReferencePlan(
        slots=[
            slot("source", "First paragraph says something."),
            slot("quote", "First paragraph says something.", "blockquote"),  # overlaps the source's sentence: dropped
            slot("quote", "Second paragraph makes a claim.", "blockquote"),
            slot("source", 'code = "Do not anchor here."'),  # in code: dropped
            slot("source", "# Title"),  # the title: dropped
            slot("resource", "not in the post"),  # falls back to the list
            slot("social_post", "Third paragraph wraps up.", "go_deeper"),  # posts never go in the list
            slot("related_article", placement="go_deeper"),
        ]
    )
    planned = plan_references(plan, POST, count=10, kinds=["source", "quote", "social_post", "resource", "related_article"])
    # Inline references in reading order, then the list.
    assert [(p.slot_id, p.kind, p.placement) for p in planned] == [
        ("r1", "source", "inline"),
        ("r2", "quote", "blockquote"),
        ("r3", "social_post", "blockquote"),
        ("r4", "resource", "go_deeper"),
        ("r5", "related_article", "go_deeper"),
    ]
    # A blockquote anchor runs to the end of its paragraph so the quote goes after it.
    assert planned[2].anchor == "Third paragraph wraps up."
    assert plan_references(plan, POST, count=2, kinds=["quote"], start_index=4)[0].slot_id == "r4"
    assert plan_references(plan, POST, count=0, kinds=["source"]) == []


def test_a_paragraph_holds_two_references_that_never_overlap() -> None:
    plan = ReferencePlan(
        slots=[
            slot("source", "First paragraph says something."),
            slot("quote", "It has two sentences.", "blockquote"),
            slot("social_post", "It has two sentences.", "blockquote"),  # a second blockquote in the paragraph: dropped
            slot("source", "It has two sentences."),  # overlaps the quote's anchor: dropped
        ]
    )
    planned = plan_references(plan, POST, count=10, kinds=["source", "quote", "social_post"])
    assert [(p.kind, p.anchor) for p in planned] == [
        ("source", "First paragraph says something."),
        ("quote", "It has two sentences."),
    ]


def test_books_are_capped_and_the_closing_list_is_padded_by_code() -> None:
    plan = ReferencePlan(slots=[slot("book", placement="go_deeper") for _ in range(4)])
    closing = ClosingPlan(list_size=5, own_slots=1, flavor="one thing to read, one to watch, one to try")
    planned = plan_references(
        plan, POST, count=8, kinds=["book", "resource", "related_article", "own_post"], closing=closing, topic="Charts", title="Pies"
    )
    kinds = [p.kind for p in planned]
    assert all(p.placement == "go_deeper" for p in planned) and len(planned) == 5
    # The author's own post first, two books at most, then code-planned items that search for different things.
    assert kinds[0] == "own_post" and kinds.count("book") == 2 and kinds.count("own_post") == 1
    padded = [p for p in planned if p.kind in ("resource", "related_article")]
    assert padded and len({p.query for p in padded}) == len(padded) and all(p.query.startswith("Charts Pies") for p in padded)
    assert [p.slot_id for p in planned] == ["r1", "r2", "r3", "r4", "r5"]


def test_a_list_of_one_or_two_links_is_left_out() -> None:
    plan = ReferencePlan(slots=[slot("source", "First paragraph says something."), slot("resource", placement="go_deeper")])
    no_list = ClosingPlan(list_size=0, own_slots=0, flavor="")
    planned = plan_references(plan, POST, count=5, kinds=["source", "resource"], closing=no_list)
    assert [p.kind for p in planned] == ["source"]
    # Added to a list the post already has, one more item is fine.
    planned = plan_references(plan, POST, count=5, kinds=["source", "resource"], closing=no_list, listed_before=3)
    assert [p.kind for p in planned] == ["source", "resource"]


def test_check_edit_rejects_invented_urls_and_quotes() -> None:
    research = ResearchResult(
        text='Box wrote "All models are wrong, but some are useful."',
        citations=[Citation(url="https://www.example.com/box/", title="Box 1976")],
    )
    planned = PlannedReference("r1", "quote", "blockquote", "A claim.", "", "")
    good = "A claim.\n\n> “All models are wrong, but some are useful.” — [George Box](https://example.com/box)"
    error, fields = check_edit(planned, edit(good, quote="All models are wrong, but some are useful."), research)
    assert error is None and fields["url"] == "https://example.com/box" and fields["title"] == "Box 1976"

    assert check_edit(planned, edit(good.replace("example.com/box", "invented.org/x")), research)[0]
    made_up = good.replace("but some are useful", "and none are useful")
    assert "verify" in (check_edit(planned, edit(made_up, quote="All models are wrong, and none are useful."), research)[0] or "")
    assert "didn't link" in (check_edit(planned, edit("A claim, as Box said."), research)[0] or "")
    assert "Couldn't find" in (check_edit(planned, edit(""), research)[0] or "")

    listed = PlannedReference("r2", "resource", "go_deeper", "", "", "")
    error, fields = check_edit(listed, edit("* [Box](https://example.com/box)\n  is worth it"), research)
    assert error is None and fields["replace"] == "- [Box](https://example.com/box) is worth it"


def test_go_deeper_list_is_created_extended_and_removed() -> None:
    one = add_go_deeper(POST, "Go deeper", "- [A](https://a.example)")
    assert one.index("## Go deeper") < one.index("- [A](https://a.example)") < one.index("{{image:meme}}")
    two = add_go_deeper(one, "Go deeper", "- [B](https://b.example)")
    assert "- [A](https://a.example)\n- [B](https://b.example)\n" in two
    back = remove_go_deeper(remove_go_deeper(two, "Go deeper", "- [A](https://a.example)"), "Go deeper", "- [B](https://b.example)")
    assert "Go deeper" not in back and back.strip() == POST.strip()


def test_in_post() -> None:
    row = ProjectReference(project_id=1, slot_id="r1", kind="source", inserted="Second paragraph [x](https://x.example).")
    assert not in_post(row, POST)
    assert in_post(row, POST.replace("Second paragraph makes a claim.", row.inserted))
    listed = ProjectReference(project_id=1, slot_id="r2", kind="resource", placement="go_deeper", inserted="- [A](https://a.example)")
    assert in_post(listed, add_go_deeper(POST, "Go deeper", listed.inserted))
    assert not in_post(listed, "intro - [A](https://a.example) inline")


def test_norm_url() -> None:
    assert norm_url("HTTPS://WWW.Example.com/a/#frag") == norm_url("https://example.com/a")


async def test_link_checker_only_trusts_clear_evidence() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "gone.example":
            raise httpx.ConnectError("[Errno 11001] getaddrinfo failed", request=request)
        if request.url.host == "flaky.example":
            raise httpx.ConnectError("connection reset", request=request)
        return httpx.Response({"/404": 404, "/410": 410, "/403": 403, "/429": 429}.get(request.url.path, 200))

    checker = HttpLinkChecker(transport=httpx.MockTransport(handler))
    urls = [f"https://site.example/{code}" for code in ("404", "410", "403", "429", "ok")]
    dead = await checker.dead([*urls, "https://gone.example/", "https://flaky.example/", "mailto:x@y.z"])
    assert dead == {"https://site.example/404", "https://site.example/410", "https://gone.example/"}


async def test_demo_research_never_offers_a_tried_url() -> None:
    from inferno_ghostwriter.demo import FakeLLM

    # The demo app's fake restarts its counter with the app, so it must skip what the prompt says was tried.
    prompt = "Reference kind: source\nDo not use these URLs, they were already tried: https://example.com/source/1, https://example.com/source/2\n"
    result = await FakeLLM().research(system=[], prompt=prompt, effort="low")
    assert [c.url for c in result.citations] == ["https://example.com/source/3"]


async def test_page_reader_extracts_text_and_refuses_private_addresses() -> None:
    from inferno_ghostwriter.writer.pages import HttpPageReader, PageReadError

    html = (
        "<html><head><title>Causal Inference: The Mixtape</title><meta name='description' content='A friendly book.'>"
        "<style>p{}</style></head><body><nav>Menu</nav><p>Potential outcomes explained.</p><script>x()</script></body></html>"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/redirect":
            return httpx.Response(302, headers={"location": "http://127.0.0.1/secret"})
        if request.url.path == "/gone":
            return httpx.Response(404)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=html)

    reader = HttpPageReader(transport=httpx.MockTransport(handler))
    page = await reader.read("https://book.example/index.html")
    assert page.title == "Causal Inference: The Mixtape" and page.description == "A friendly book."
    assert page.text == "Potential outcomes explained."
    for bad in (
        "http://localhost/x",
        "http://192.168.1.5/",
        "ftp://book.example/",
        "https://book.example/redirect",
        "https://book.example/gone",
    ):
        with pytest.raises(PageReadError):
            await reader.read(bad)


async def test_many_slots_are_woven_in_batches() -> None:
    from inferno_ghostwriter.config import Settings
    from inferno_ghostwriter.db import Persona
    from inferno_ghostwriter.demo import FakeLLM
    from inferno_ghostwriter.writer.dials import Dials, resolve
    from inferno_ghostwriter.writer.references import WEAVE_BATCH, weave_batches

    llm = FakeLLM()
    slots = [
        (
            PlannedReference(f"r{i}", "resource", "go_deeper", "", "p", "q"),
            ResearchResult(text="", citations=[Citation(url=f"https://example.com/r/{i}", title=f"R{i}")]),
        )
        for i in range(1, WEAVE_BATCH + 4)
    ]
    dials = resolve(Dials(), Persona(name="P"), "Pie charts", default_revisions=0)
    heading, edits = await weave_batches(llm=llm, settings=Settings(), system=[], markdown=POST, dials=dials, slots=slots)
    assert heading == "Go deeper" and sorted(edits) == sorted(p.slot_id for p, _ in slots)
    assert sum(1 for c in llm.calls if c.get("task") == "reference weave") == 2
