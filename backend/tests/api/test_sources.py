"""Sources a post is about: a folder, a repo, a page, pasted text or a screenshot, read before the post is written."""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from inferno_ghostwriter.demo import FakeLLM, png_bytes
from inferno_ghostwriter.llm.base import LLMImagesUnsupportedError
from tests.api.test_interview import ready_persona


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    """A project folder big enough that its digest is worth a model call."""
    root = tmp_path / "pie-tool"
    root.mkdir()
    (root / "README.md").write_text("# Pie tool\n\n" + "It turns pie charts into bars with great enthusiasm. " * 250, encoding="utf-8")
    (root / "app.py").write_text("def to_bars(pie):\n    return sorted(pie)\n", encoding="utf-8")
    (root / ".env").write_text("ANTHROPIC_API_KEY=sk-abcdefghijklmnopqrstuvwxyz123456\n", encoding="utf-8")
    return root


def create(client: TestClient, sources: list[dict[str, Any]], **extra: Any) -> dict[str, Any]:
    response = client.post("/api/projects", json={"prompt": "Why I built my pie chart tool", "sources": sources, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def digests(fake_llm: FakeLLM) -> int:
    return fake_llm.tasks().count("source digest")


def prompt_of(fake_llm: FakeLLM, task: str) -> str:
    return next(c["prompt"] for c in fake_llm.calls if c["task"] == task)


def test_a_post_without_sources_is_unchanged(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    project = create(client, [])["project"]
    assert project["sources"] == [] and project["status"] == "ready"
    assert "<source_material>" not in prompt_of(fake_llm, "post plan")
    assert "source digest" not in fake_llm.tasks()


def test_every_kind_of_source_reaches_the_plan_the_draft_and_the_editor(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, folder: Path
) -> None:
    ready_persona(client, sample_docx)
    created = create(
        client,
        [
            {"kind": "folder", "ref": str(folder), "role": "mine"},
            {"kind": "github", "ref": "https://github.com/me/small-tool", "role": "about", "note": "Compare it with mine"},
            {"kind": "web", "ref": "https://example.com/the-method"},
            {"kind": "text", "text": "A tweet I want to answer: 'Pie charts are fine, actually.'", "role": "react"},
        ],
    )
    project = created["project"]
    assert project["status"] == "ready", project["error"]
    by_kind = {s["kind"]: s for s in project["sources"]}
    assert all(s["status"] == "ready" for s in by_kind.values())

    # Only the big folder is worth a model call; a tweet, a page and a small repo go to the writer as they are.
    assert digests(fake_llm) == 1
    assert by_kind["folder"]["files_read"] == ["README.md", "app.py"]
    assert by_kind["folder"]["skipped"] == {"looks like secrets": 1}
    assert by_kind["folder"]["summary"] and by_kind["github"]["label"] == "me/small-tool"
    assert by_kind["github"]["files_read"] == ["README.md", "src/app.py"]

    for task in ("post plan", "draft", "critique"):
        prompt = prompt_of(fake_llm, task)
        assert "<source_material>" in prompt, task
    plan = prompt_of(fake_llm, "post plan")
    assert "Write about it in the first person" in plan and "Compare it with mine" in plan
    assert "Pie charts are fine, actually." in plan and "A guide from example.com" in plan
    assert "Check every claim" in prompt_of(fake_llm, "critique")
    # The key in the folder never left the computer.
    assert "sk-abcdefghij" not in "".join(c["prompt"] for c in fake_llm.calls)


def test_regenerating_reads_again_but_digests_only_what_changed(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, folder: Path
) -> None:
    ready_persona(client, sample_docx)
    project = create(client, [{"kind": "folder", "ref": str(folder)}])["project"]
    assert digests(fake_llm) == 1

    job = client.post(f"/api/projects/{project['id']}/generate").json()
    assert job["status"] == "succeeded" and digests(fake_llm) == 1

    (folder / "NOTES.md").write_text("New material about bars. " * 30, encoding="utf-8")
    assert client.post(f"/api/projects/{project['id']}/generate").json()["status"] == "succeeded"
    assert digests(fake_llm) == 2
    assert "NOTES.md" in client.get(f"/api/projects/{project['id']}").json()["sources"][0]["files_read"]

    # Sending the source back unchanged (as the settings dialog does) keeps what was read.
    sent = [
        {k: v for k, v in s.items() if k in ("id", "kind", "ref", "text", "file_id", "role", "note")}
        for s in client.get(f"/api/projects/{project['id']}").json()["sources"]
    ]
    assert client.post(f"/api/projects/{project['id']}/generate", json={"sources": sent}).json()["status"] == "succeeded"
    assert digests(fake_llm) == 2


def test_a_tweak_keeps_the_source_in_view(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    project = create(client, [{"kind": "text", "text": "The fact to keep straight: bars beat pies."}])["project"]
    job = client.post(f"/api/projects/{project['id']}/tweak", json={"feedback": "Add a joke to the opening"}).json()
    assert job["status"] == "succeeded", job
    assert "bars beat pies" in prompt_of(fake_llm, "post tweak")


def test_a_source_that_cannot_be_read_stops_the_post_before_any_writing(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    created = create(client, [{"kind": "web", "ref": "https://unreadable.example/post"}])
    project = created["project"]
    assert client.get(f"/api/jobs/{created['job_id']}").json()["status"] == "failed"
    project = client.get(f"/api/projects/{project['id']}").json()
    assert project["status"] == "error" and "nothing was written" in project["error"]
    assert "paste its text or attach a screenshot" in project["error"]
    assert project["sources"][0]["status"] == "error" and project["sources"][0]["error"]
    assert "post plan" not in fake_llm.tasks()


def test_an_earlier_read_is_used_when_a_source_goes_missing(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, folder: Path
) -> None:
    ready_persona(client, sample_docx)
    project = create(client, [{"kind": "folder", "ref": str(folder)}])["project"]
    shutil.rmtree(folder)
    assert client.post(f"/api/projects/{project['id']}/generate").json()["status"] == "succeeded"
    source = client.get(f"/api/projects/{project['id']}").json()["sources"][0]
    assert source["status"] == "ready" and "what was read before is used" in source["warning"]
    assert digests(fake_llm) == 1


def test_sources_can_be_replaced_and_cleared(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    project = create(client, [{"kind": "text", "text": "First note about pies"}])["project"]
    pid = project["id"]
    # Leaving ``sources`` out keeps them; [] removes them.
    client.post(f"/api/projects/{pid}/generate", json={"prompt": "Why pies are lame, again"})
    assert len(client.get(f"/api/projects/{pid}").json()["sources"]) == 1
    client.post(f"/api/projects/{pid}/generate", json={"sources": []})
    assert client.get(f"/api/projects/{pid}").json()["sources"] == []
    plans = [c["prompt"] for c in fake_llm.calls if c["task"] == "post plan"]
    assert "First note about pies" in plans[0] and "First note about pies" in plans[1] and "<source_material>" not in plans[2]


def test_bad_sources_are_refused_and_no_post_is_left_behind(client: TestClient, sample_docx: bytes) -> None:
    ready_persona(client, sample_docx)
    for bad in (
        {"kind": "github", "ref": "https://gitlab.com/me/tool"},
        {"kind": "web", "ref": "not a url"},
        {"kind": "text", "text": ""},
        {"kind": "folder", "ref": ""},
        {"kind": "image", "file_id": "0" * 32},
    ):
        response = client.post("/api/projects", json={"prompt": "A post about it", "sources": [bad]})
        assert response.status_code == 422, bad
    assert client.get("/api/projects").json() == []
    too_many = [{"kind": "text", "text": f"note {i}"} for i in range(7)]
    assert client.post("/api/projects", json={"prompt": "A post about it", "sources": too_many}).status_code == 422


def test_preview_shows_what_would_be_read_without_calling_a_model(client: TestClient, fake_llm: FakeLLM, folder: Path) -> None:
    preview = client.post("/api/sources/preview", json={"kind": "folder", "ref": str(folder)})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["files_read"] == ["README.md", "app.py"] and body["skipped"] == {"looks like secrets": 1} and body["characters"] > 8000
    assert client.post("/api/sources/preview", json={"kind": "github", "ref": "https://github.com/me/tool"}).json()["label"] == "me/tool"
    assert client.post("/api/sources/preview", json={"kind": "folder", "ref": str(folder / "missing")}).status_code == 422
    assert client.post("/api/sources/preview", json={"kind": "web", "ref": "https://unreadable.example/x"}).status_code == 422
    assert fake_llm.calls == []


def test_a_screenshot_is_read_once_and_kept_with_the_post(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    uploaded = client.post("/api/source-files", files={"file": ("tweet.png", png_bytes(64, 40), "image/png")})
    assert uploaded.status_code == 201
    file_id = uploaded.json()["file_id"]
    assert client.post("/api/source-files", files={"file": ("tweet.txt", b"not a picture", "text/plain")}).status_code == 422

    project = create(client, [{"kind": "image", "file_id": file_id, "role": "react"}])["project"]
    assert project["status"] == "ready", project["error"]
    shot = next(c for c in fake_llm.calls if c["task"] == "source screenshot")
    assert shot["images"] == 1
    assert "Getting anyone to read the README is the hard part." in prompt_of(fake_llm, "post plan")

    # Regenerating does not look at the picture again.
    client.post(f"/api/projects/{project['id']}/generate")
    assert fake_llm.tasks().count("source screenshot") == 1


def test_a_screenshot_needs_a_connection_that_can_see(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    ready_persona(client, sample_docx)
    file_id = client.post("/api/source-files", files={"file": ("tweet.png", png_bytes(), "image/png")}).json()["file_id"]

    async def blind(**kwargs: Any) -> Any:
        if kwargs.get("images"):
            raise LLMImagesUnsupportedError()
        return await original(**kwargs)

    original = fake_llm.structured
    monkeypatch.setattr(fake_llm, "structured", blind)
    created = create(client, [{"kind": "image", "file_id": file_id}])
    project = client.get(f"/api/projects/{created['project']['id']}").json()
    assert project["status"] == "error" and "Paste the text of the screenshot" in project["error"]


def test_an_ab_test_writes_both_posts_from_the_same_sources(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    created = create(client, [{"kind": "text", "text": "The one fact both versions must use: pies have no axis."}], mode="ab")
    assert client.get(f"/api/jobs/{created['job_id']}").json()["status"] == "succeeded"
    plans = [c["prompt"] for c in fake_llm.calls if c["task"] == "post plan"]
    assert len(plans) == 2 and all("pies have no axis" in p for p in plans)
