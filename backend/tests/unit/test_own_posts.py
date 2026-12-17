from __future__ import annotations

import pytest

from inferno_ghostwriter.db import Sample
from inferno_ghostwriter.llm import Citation, ResearchResult
from inferno_ghostwriter.writer.own_posts import OwnLinks, clean_sites, keep_own, known_pages, links_from, menu_block, on_own_site


def sample(title: str, url: str, text: str) -> Sample:
    return Sample(persona_id=1, kind="own", source_name=url, source_type="url", title=title, markdown=text)


def test_on_own_site() -> None:
    sites = ["https://medium.example/@me", "https://me.newsletter.example"]
    assert on_own_site("https://medium.example/@me/pie-charts-123", sites)
    assert on_own_site("https://www.medium.example/@me", sites)
    assert not on_own_site("https://medium.example/@someone-else/post", sites)
    assert not on_own_site("https://medium.example/@meh/post", sites)
    assert on_own_site("https://me.newsletter.example/p/charts", sites)
    assert not on_own_site("https://other.newsletter.example/p/charts", sites)


def test_clean_sites() -> None:
    assert clean_sites(["me.blog.example/", " https://me.blog.example ", "", "https://x.example/#top"]) == [
        "https://me.blog.example",
        "https://x.example",
    ]
    with pytest.raises(ValueError):
        clean_sites(["not a site"])
    with pytest.raises(ValueError):
        clean_sites([f"https://s{i}.example" for i in range(11)])


def test_known_pages_need_no_search_and_skip_this_post() -> None:
    samples = [
        sample("Why pie charts fail", "https://me.blog.example/pies", "Pie charts and angles and slices."),
        sample("Gardening notes", "https://me.blog.example/garden", "Tomatoes and soil."),
        sample("Uploaded file", "notes.docx", "Pie charts again."),
        sample("This very post", "https://me.blog.example/this", "Pie charts."),
    ]
    own = links_from([], samples, query="pie charts slices", exclude_title="This very post")
    assert [p.url for p in own.pages] == ["https://me.blog.example/pies", "https://me.blog.example/garden"]
    assert own and not OwnLinks()
    best = known_pages(own, query="pie chart slices", avoid=["https://me.blog.example/garden/"])
    assert [p.url for p in best] == ["https://me.blog.example/pies"] and best[0].cited_text.startswith("Pie charts")
    assert "Why pie charts fail (https://me.blog.example/pies)" in menu_block(own)
    assert menu_block(None) == "" and "anything else" in menu_block(OwnLinks(sites=["https://me.blog.example"]))


def test_keep_own_drops_other_sites() -> None:
    result = ResearchResult(text="t", citations=[Citation(url="https://me.blog.example/a"), Citation(url="https://elsewhere.example/a")])
    assert [c.url for c in keep_own(result, ["https://me.blog.example"]).citations] == ["https://me.blog.example/a"]
