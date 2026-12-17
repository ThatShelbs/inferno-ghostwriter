"""References: generation weaves them in, and each one can be redrawn, reverted or removed."""

from __future__ import annotations

from fastapi.testclient import TestClient

from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.llm import ResearchResult
from tests.api.test_flow import create_persona, ready_post, upload


def test_generation_weaves_in_verified_references(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = ready_post(client, sample_docx)
    refs = project["references"]

    assert project["status"] == "ready"
    # About one per 150 words (a 1,500-word post gets ten); the author has no own posts on the web, so none link them.
    assert len(refs) == 10 and all(r["status"] == "ready" and r["in_post"] for r in refs)
    assert {r["kind"] for r in refs} >= {"source", "quote", "social_post", "resource", "related_article"}
    assert "own_post" not in {r["kind"] for r in refs}
    for ref in refs:
        assert f"]({ref['url']})" in project["markdown"]
        assert len(ref["history"]) == 1
    # Quotes and posts are blockquotes with the exact words found; resources go in a list before the meme.
    quote = next(r for r in refs if r["kind"] == "quote")
    assert f'> "{quote["quote"]}" — [{quote["speaker"]}]({quote["url"]})' in project["markdown"]
    deeper = project["markdown"].index("## Go deeper")
    assert project["markdown"].index("](https://example.com/resource/") > deeper
    assert deeper < project["markdown"].index("{{image:meme}}")
    # The post ends with a real list of things to explore, not one lonely link.
    listed = [r for r in refs if r["placement"] == "go_deeper"]
    assert 3 <= len(listed) <= 6
    lines = project["markdown"].split("\n")
    assert all(any(line.startswith("- [") and f"]({r['url']})" in line for line in lines) for r in listed)
    # Every book link says whether it is an affiliate link.
    for book in (r for r in refs if r["kind"] == "book"):
        assert f"]({book['url']}) (non-affiliate link)" in project["markdown"]
    # References are researched and woven before the images are drawn, so images see the final text.
    tasks = fake_llm.tasks()
    assert tasks.index("reference plan") < tasks.index("research") < tasks.index("reference weave") < tasks.index("opening ideas")
    # Image placeholders all survive.
    assert project["markdown"].count("{{image:") == len(project["images"])


def test_reference_count_zero_skips_the_pass(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    pid = create_persona(client)["id"]
    upload(client, pid, sample_docx)
    client.post(f"/api/personas/{pid}/voice-profile")
    created = client.post("/api/projects", json={"prompt": "Pie charts", "dials": {"revision_passes": 0, "reference_count": 0}}).json()
    project = client.get(f"/api/projects/{created['project']['id']}").json()

    assert project["references"] == [] and project["resolved_dials"]["reference_count"] == 0
    assert "reference plan" not in fake_llm.tasks()

    # "Find references" adds them to the existing post as a job, and the change can be undone.
    job = client.post(f"/api/projects/{project['id']}/references", json={"count": 2, "kinds": ["source"]})
    assert job.status_code == 202 and job.json()["status"] == "succeeded", job.text
    out = client.get(f"/api/projects/{project['id']}").json()
    assert [r["kind"] for r in out["references"]] == ["source", "source"]
    assert out["revisions"][0]["kind"] == "reference"
    assert all(f"]({r['url']})" in out["markdown"] for r in out["references"])


def test_redraw_revert_and_remove_one_reference(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    source = next(r for r in project["references"] if r["kind"] == "source")
    others = {r["id"]: r["url"] for r in project["references"] if r["id"] != source["id"]}

    # Redraw finds a different link for the same spot; the rest of the post keeps its references.
    job = client.post(f"/api/references/{source['id']}/redraw")
    assert job.status_code == 202 and job.json()["status"] == "succeeded", job.text
    out = client.get(url).json()
    redrawn = next(r for r in out["references"] if r["id"] == source["id"])
    assert redrawn["url"] != source["url"] and redrawn["in_post"]
    assert f"({source['url']})" not in out["markdown"] and f"({redrawn['url']})" in out["markdown"]
    assert len(redrawn["history"]) == 2
    assert {r["id"]: r["url"] for r in out["references"] if r["id"] != source["id"]} == others
    assert out["revisions"][0]["kind"] == "reference"
    # The old link is not offered to the researcher again.
    assert source["url"] in [c for c in fake_llm.calls if c["kind"] == "research"][-1]["prompt"]

    # Switching kind: a quote instead of the source, in the same sentence.
    job = client.post(f"/api/references/{source['id']}/redraw", json={"kind": "quote"})
    assert job.json()["status"] == "succeeded", job.json()
    out = client.get(url).json()
    assert next(r for r in out["references"] if r["id"] == source["id"])["kind"] == "quote"

    # Versions: swap the first one back.
    out = client.post(f"/api/references/{source['id']}/revert", json={"index": 0}).json()
    back = next(r for r in out["references"] if r["id"] == source["id"])
    assert back["url"] == source["url"] and source["url"] in out["markdown"]
    assert client.post(f"/api/references/{source['id']}/revert", json={"index": 9}).status_code == 404

    # Remove puts the sentence back the way it read before.
    out = client.delete(f"/api/references/{source['id']}").json()
    assert source["id"] not in [r["id"] for r in out["references"]]
    assert f"({source['url']})" not in out["markdown"]
    assert "Pie charts have a fan club." in out["markdown"]

    # Removing every "Go deeper" item also removes its heading.
    for ref in [r for r in out["references"] if r["placement"] == "go_deeper"]:
        out = client.delete(f"/api/references/{ref['id']}").json()
    assert "## Go deeper" not in out["markdown"]
    assert client.delete("/api/references/9999").status_code == 404


def test_edited_out_reference_is_flagged(client: TestClient, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    ref = next(r for r in project["references"] if r["kind"] == "source")
    markdown = project["markdown"].replace(f"]({ref['url']})", "](https://example.org/mine)")
    out = client.patch(url, json={"markdown": markdown, "learn": False}).json()
    assert next(r for r in out["references"] if r["id"] == ref["id"])["in_post"] is False
    assert client.post(f"/api/references/{ref['id']}/revert", json={"index": 0}).status_code == 409


def test_a_failed_search_fails_one_reference_not_the_post(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    original = fake_llm.research

    async def flaky(**kwargs):  # type: ignore[no-untyped-def]
        if "Reference kind: quote" in kwargs["prompt"]:
            return ResearchResult(text="Nothing verifiable.", citations=[])
        return await original(**kwargs)

    monkeypatch.setattr(fake_llm, "research", flaky)
    project = ready_post(client, sample_docx)

    assert project["status"] == "ready"
    statuses = {r["kind"]: r["status"] for r in project["references"]}
    assert statuses["quote"] == "error" and statuses["source"] == "ready"
    quote = next(r for r in project["references"] if r["kind"] == "quote")
    assert "Redraw" in (quote["error"] or "") and not quote["in_post"]

    # Redraw tries again; this time the search finds something.
    monkeypatch.setattr(fake_llm, "research", original)
    job = client.post(f"/api/references/{quote['id']}/redraw").json()
    assert job["status"] == "succeeded", job
    out = client.get(f"/api/projects/{project['id']}").json()
    fixed = next(r for r in out["references"] if r["id"] == quote["id"])
    assert fixed["status"] == "ready" and fixed["in_post"] and fixed["url"] in out["markdown"]


def test_invented_links_and_quotes_are_rejected(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    original = fake_llm.structured

    async def liar(**kwargs):  # type: ignore[no-untyped-def]
        result = await original(**kwargs)
        if kwargs["task"] == "reference weave":
            for edit in result.edits:
                if "/source/" in edit.url:
                    edit.replace = edit.replace.replace(edit.url, "https://made-up.example/paper")
                if edit.quote:
                    edit.replace = edit.replace.replace(edit.quote, "Words nobody ever said, I promise you.")
                    edit.quote = "Words nobody ever said, I promise you."
        return result

    monkeypatch.setattr(fake_llm, "structured", liar)
    project = ready_post(client, sample_docx)
    statuses = {r["kind"]: r["status"] for r in project["references"]}
    assert {k: v for k, v in statuses.items() if k != "book"} == {
        "source": "error",
        "quote": "error",
        "social_post": "error",
        "resource": "ready",
        "related_article": "ready",
    }
    assert "made-up.example" not in project["markdown"] and "nobody ever said" not in project["markdown"]


def test_regeneration_replaces_references_and_deletes_clean_up(client: TestClient, sample_docx: bytes, services) -> None:  # type: ignore[no-untyped-def]
    from sqlmodel import Session, select

    from inferno_ghostwriter.db import ProjectReference

    project = ready_post(client, sample_docx)
    old_urls = {r["url"] for r in project["references"]}
    client.post(f"/api/projects/{project['id']}/generate")
    out = client.get(f"/api/projects/{project['id']}").json()
    assert len(out["references"]) == 10 and not old_urls & {r["url"] for r in out["references"]}
    assert all(f"]({r['url']})" in out["markdown"] for r in out["references"])

    client.delete(f"/api/projects/{project['id']}")
    with Session(services.engine) as session:
        assert session.exec(select(ProjectReference)).all() == []


def test_section_add_source_is_tracked_as_a_reference(client: TestClient, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    selection = "So the next time you reach for a pie, reach for a bar instead."
    assert selection in project["markdown"]
    out = client.post(f"/api/projects/{project['id']}/rewrite", json={"selection": selection, "action": "add_source"}).json()
    added = out["references"][-1]
    assert added["url"] == "https://example.com/guide" and added["in_post"] and added["slot_id"] == "r11"


def test_reference_settings_and_persona_default(client: TestClient) -> None:
    out = client.put("/api/settings", json={"reference_max_searches": 2, "check_reference_links": False}).json()
    assert out["reference_max_searches"] == 2 and out["check_reference_links"] is False
    persona = create_persona(client)
    assert persona["default_reference_count"] is None
    url = f"/api/personas/{persona['id']}"
    assert client.patch(url, json={"default_reference_count": 0}).json()["default_reference_count"] == 0
    assert client.patch(url, json={"default_reference_count": None}).json()["default_reference_count"] is None


def test_add_reference_by_pasting_a_url(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    pid = create_persona(client)["id"]
    upload(client, pid, sample_docx)
    client.post(f"/api/personas/{pid}/voice-profile")
    created = client.post("/api/projects", json={"prompt": "Pie charts", "dials": {"revision_passes": 0, "reference_count": 0}}).json()
    url = f"/api/projects/{created['project']['id']}"
    link = "https://mixtape.example/index.html"

    job = client.post(f"{url}/references/url", json={"url": link})
    assert job.status_code == 202 and job.json()["status"] == "succeeded", job.text
    out = client.get(url).json()
    (ref,) = out["references"]
    assert ref["url"] == link and ref["user_supplied"] and ref["in_post"] and ref["placement"] == "go_deeper"
    assert f"]({link})" in out["markdown"] and "## Go deeper" in out["markdown"]
    assert out["revisions"][0]["kind"] == "reference"

    # The same link twice is refused, and a note-free "source" goes inline in a sentence.
    again = client.post(f"{url}/references/url", json={"url": link})
    assert again.json()["status"] == "failed" and "already" in again.json()["error"]
    inline = client.post(f"{url}/references/url", json={"url": "https://papers.example/a", "kind": "source"})
    assert inline.json()["status"] == "succeeded", inline.text
    out = client.get(url).json()
    assert [r["placement"] for r in out["references"]] == ["go_deeper", "inline"]

    # Redraw re-reads the pasted page instead of swapping in a searched link.
    redraw = client.post(f"/api/references/{out['references'][0]['id']}/redraw")
    assert redraw.json()["status"] == "succeeded", redraw.text
    out = client.get(url).json()
    assert out["references"][0]["url"] == link and len(out["references"][0]["history"]) == 2

    # Bad input: not a web address, or a page that cannot be read.
    assert client.post(f"{url}/references/url", json={"url": "mixtape dot com"}).status_code == 422
    bad = client.post(f"{url}/references/url", json={"url": "https://unreadable.example/"})
    assert bad.json()["status"] == "failed"
    assert len(client.get(url).json()["references"]) == 2


def test_quotes_rotate_through_different_people(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    pid = create_persona(client)["id"]
    upload(client, pid, sample_docx)
    client.post(f"/api/personas/{pid}/voice-profile")
    body = {"prompt": "Pie charts", "dials": {"revision_passes": 0, "reference_count": 4, "reference_kinds": ["quote"]}}
    project = client.get(f"/api/projects/{client.post('/api/projects', json=body).json()['project']['id']}").json()

    speakers = [r["speaker"] for r in project["references"] if r["status"] == "ready"]
    assert len(speakers) >= 2 and len(set(speakers)) == len(speakers)
    # The planner is dealt a bench of voices for the post's topic and told who not to quote.
    plan = next(c for c in fake_llm.calls if c.get("task") == "reference plan")["prompt"]
    assert "Candidate voices for quotes:" in plan


def test_redraw_by_person(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = ready_post(client, sample_docx)
    quote = next(r for r in project["references"] if r["kind"] == "quote")
    source = next(r for r in project["references"] if r["kind"] == "source")

    # "Someone else": anyone but the people this quote has used.
    job = client.post(f"/api/references/{quote['id']}/redraw", json={"other_speaker": True})
    assert job.json()["status"] == "succeeded", job.json()
    research = [c for c in fake_llm.calls if c["kind"] == "research"][-1]["prompt"]
    assert "Do not use anything by: " in research and quote["speaker"] in research
    redrawn = next(r for r in client.get(f"/api/projects/{project['id']}").json()["references"] if r["id"] == quote["id"])
    assert redrawn["speaker"] != quote["speaker"]

    # "Quote...": only that person's words will do; nothing is made up when none are found.
    job = client.post(f"/api/references/{quote['id']}/redraw", json={"speaker": "Hadley Wickham"})
    research = [c for c in fake_llm.calls if c["kind"] == "research"][-1]["prompt"]
    assert "Only something Hadley Wickham said or posted will do." in research
    assert job.json()["status"] == "failed" and "Hadley Wickham" in (job.json()["error"] or "")

    # Only quotes and social posts are redrawn by person.
    assert client.post(f"/api/references/{source['id']}/redraw", json={"speaker": "Hadley Wickham"}).status_code == 422


def test_voice_lists_and_picker(client: TestClient, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    pid = project["persona_id"]
    lists = {"favorite_voices": [" Cole  Nussbaumer Knaflic", "cole nussbaumer knaflic"], "blocked_voices": ["Elon Musk"]}
    out = client.patch(f"/api/personas/{pid}", json=lists).json()
    assert out["favorite_voices"] == ["Cole Nussbaumer Knaflic"] and out["blocked_voices"] == ["Elon Musk"]

    voices = client.get(f"/api/projects/{project['id']}/reference-voices").json()
    suggested = [v["name"] for v in voices if v["suggested"]]
    assert suggested[0] == "Cole Nussbaumer Knaflic" and "Elon Musk" not in suggested
    assert len(voices) > len(suggested)
    found = client.get("/api/reference-voices", params={"q": "wick"}).json()
    assert [v["name"] for v in found] == ["Hadley Wickham"] and found[0]["platforms"]


def test_own_posts_and_affiliate_settings(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from inferno_ghostwriter.writer import closing

    monkeypatch.setattr(closing, "OWN_CHANCE", 1.0)  # usually, not always: make this post one that links the author's
    persona = create_persona(client)
    url = f"/api/personas/{persona['id']}"
    assert persona["own_sites"] == [] and persona["amazon_affiliate_tag"] == ""
    out = client.patch(url, json={"own_sites": ["example.com/own-post/", "https://example.com/own-post"], "amazon_affiliate_tag": "me-20"})
    assert out.status_code == 200, out.text
    assert out.json()["own_sites"] == ["https://example.com/own-post"] and out.json()["amazon_affiliate_tag"] == "me-20"
    assert client.patch(url, json={"amazon_affiliate_tag": "not a tag!"}).status_code == 422
    assert client.patch(url, json={"own_sites": ["not a site"]}).status_code == 422
    assert client.patch(url, json={"default_reference_count": 31}).status_code == 422
    assert client.patch(url, json={"default_reference_count": 30}).json()["default_reference_count"] == 30
    client.patch(url, json={"default_reference_count": None})

    upload(client, persona["id"], sample_docx)
    client.post(f"{url}/voice-profile")
    created = client.post("/api/projects", json={"prompt": "Pie charts", "dials": {"revision_passes": 0}}).json()
    project = client.get(f"/api/projects/{created['project']['id']}").json()
    own = [r for r in project["references"] if r["kind"] == "own_post" and r["status"] == "ready"]
    # The author's own post is searched for on their own site only, and linked.
    assert own and all(r["url"].startswith("https://example.com/own-post/") and f"]({r['url']})" in project["markdown"] for r in own)
    research = next(c for c in fake_llm.calls if c["kind"] == "research" and "Reference kind: own_post" in c["prompt"])["prompt"]
    assert "Search only these sites" in research and "https://example.com/own-post" in research
