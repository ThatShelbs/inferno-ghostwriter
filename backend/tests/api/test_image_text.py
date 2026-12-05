"""Text follows images: a redraw fixes the sentences about the old picture, and a highlight can ask for a new image."""

from __future__ import annotations

import re
from typing import Any

import pytest
from fastapi.testclient import TestClient

from inferno_ghostwriter.db import ProjectImage
from inferno_ghostwriter.demo import DEMO_IMAGE_SYNC, DEMO_PLACEMENT_EDIT, DEMO_UPLOAD_SHOWS, FakeLLM, png_bytes
from inferno_ghostwriter.images import ImageService
from inferno_ghostwriter.services import Services
from tests.api.test_flow import ready_post


def _image(client: TestClient, project_id: int, kind: str) -> dict:
    return next(i for i in client.get(f"/api/projects/{project_id}").json()["images"] if i["kind"] == kind)


def test_changing_the_meme_format_fixes_the_text_around_it(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    meme = _image(client, project["id"], "meme")
    other = "nutrition_label" if meme["room"]["format"] != "nutrition_label" else "venn"
    fake_llm.calls.clear()

    job = client.post(f"/api/images/{meme['id']}/redraw", json={"format": other}).json()
    assert job["status"] == "succeeded", job
    assert job["result"]["text_edits"] == 1 and job["result"]["text_summary"]
    call = next(c for c in fake_llm.calls if c["task"] == "image text sync")
    assert "Format:" in call["prompt"] and "{{image:meme}}" in call["prompt"]

    after = client.get(url).json()
    assert DEMO_IMAGE_SYNC in after["markdown"] and "{{image:meme}}" in after["markdown"]
    assert after["revisions"][0]["kind"] == "image"
    # The change is one undo away.
    restored = client.post(f"{url}/revisions/0/restore").json()
    assert DEMO_IMAGE_SYNC not in restored["markdown"]


def test_a_plain_redraw_leaves_the_text_alone(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = ready_post(client, sample_docx)
    diagram = next(i for i in project["images"] if i["kind"] == "diagram")
    markdown, revisions = project["markdown"], len(project["revisions"])
    fake_llm.calls.clear()

    job = client.post(f"/api/images/{diagram['id']}/redraw", json={}).json()
    assert job["status"] == "succeeded", job
    assert job["result"]["text_edits"] == 0
    after = client.get(f"/api/projects/{project['id']}").json()
    assert after["markdown"] == markdown and len(after["revisions"]) == revisions


def test_a_failed_text_check_never_fails_the_redraw(client: TestClient, sample_docx: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    project = ready_post(client, sample_docx)
    meme = _image(client, project["id"], "meme")

    async def boom(**_: object) -> dict:
        raise RuntimeError("model fell over")

    monkeypatch.setattr("inferno_ghostwriter.api.projects.sync_text_to_images", boom)
    job = client.post(f"/api/images/{meme['id']}/redraw", json={"rethink": True}).json()
    assert job["status"] == "succeeded", job
    assert job["result"]["text_edits"] == 0 and "could not be checked" in job["result"]["text_error"]
    assert _image(client, project["id"], "meme")["status"] == "ready"


def test_highlight_to_add_an_image_after_its_paragraph(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    paragraph = next(
        p.strip()
        for p in project["markdown"].split("\n\n")
        if p.strip() and not p.lstrip().startswith(("#", "{{", "```", "-", ">", "|", "*"))
    )
    selection = paragraph.split(". ")[0]
    before_ids = {i["slot_id"] for i in project["images"]}

    job = client.post(f"{url}/images", json={"selection": selection, "instruction": "keep it simple"}).json()
    assert job["status"] == "succeeded", job
    result = job["result"]
    assert result["kind"] == "diagram" and result["slot_id"] not in before_ids and result["text_edits"] == 1
    assert "keep it simple" in next(c for c in fake_llm.calls if c["task"] == "image placement")["prompt"]

    after = client.get(url).json()
    tag = "{{image:" + result["slot_id"] + "}}"
    assert after["markdown"].count(tag) == 1
    # Right after the paragraph it belongs to, with the sentence that points at it, and ahead of the closing meme.
    assert paragraph + DEMO_PLACEMENT_EDIT + "\n\n" + tag in after["markdown"]
    assert after["markdown"].index(tag) < after["markdown"].index("{{image:meme}}")
    assert after["revisions"][0]["kind"] == "image"

    # The image is drawn, in reading order, and recorded in the plan so later edits keep it.
    order = re.findall(r"\{\{image:([^}]+)\}\}", after["markdown"])
    assert [i["slot_id"] for i in after["images"]] == order
    added = next(i for i in after["images"] if i["slot_id"] == result["slot_id"])
    assert added["status"] == "ready" and added["url"] and len([h for h in added["history"] if not h["runner_up"]]) == 1
    assert result["slot_id"] in {s["slot_id"] for s in after["plan"]["image_slots"]}
    tweak = client.post(f"{url}/tweak", json={"feedback": "Add a joke to the opening"}).json()
    assert tweak["status"] == "succeeded" and tag in client.get(url).json()["markdown"]

    # One undo takes the image's placeholder out of the text again.
    index = next(r["index"] for r in client.get(url).json()["revisions"] if r["kind"] == "image")
    undone = client.post(f"{url}/revisions/{index}/restore").json()
    assert tag not in undone["markdown"] and result["slot_id"] not in {i["slot_id"] for i in undone["images"]}
    assert result["slot_id"] not in {s["slot_id"] for s in undone["plan"]["image_slots"]}


def test_adding_an_image_needs_a_findable_highlight_and_an_idle_post(client: TestClient, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    assert client.post(f"{url}/images", json={"selection": "words that are nowhere in this post"}).status_code == 422
    assert client.post(f"{url}/images", json={"selection": ""}).status_code == 422
    assert client.post("/api/projects/9999/images", json={"selection": "x"}).status_code == 404


# -- every change to what an image shows is followed by the text ------------------------------------------------------


def _job(client: TestClient, job_id: str) -> dict:
    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "succeeded", job
    return job


def test_a_replaced_picture_is_read_and_the_text_follows(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    diagram = _image(client, project["id"], "diagram")
    fake_llm.calls.clear()

    response = client.post(f"/api/images/{diagram['id']}/upload", files={"file": ("mine.png", png_bytes(), "image/png")})
    assert response.status_code == 200, response.text
    shown = response.json()
    # The picture is on show at once; reading it and matching the text is a job.
    assert shown["provider"] == "upload" and shown["text_job_id"]
    job = _job(client, shown["text_job_id"])
    assert job["result"]["text_edits"] == 1
    assert fake_llm.tasks().count("image description") == 1 and fake_llm.tasks().count("image text sync") == 1
    call = next(c for c in fake_llm.calls if c["task"] == "image text sync")
    assert DEMO_UPLOAD_SHOWS in call["prompt"]
    after = _image(client, project["id"], "diagram")
    assert after["alt"] == "The author's own picture for this part of the post."
    assert DEMO_IMAGE_SYNC in client.get(url).json()["markdown"]


def test_a_picked_finalist_that_shows_another_idea_moves_the_text(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = ready_post(client, sample_docx)
    meme = _image(client, project["id"], "meme")
    other = next(i for i, f in enumerate(meme["finalists"]) if not f["current"])
    fake_llm.calls.clear()

    picked = client.post(f"/api/images/{meme['id']}/pick", json={"index": other}).json()
    assert picked["text_job_id"], picked
    _job(client, picked["text_job_id"])
    assert fake_llm.tasks().count("image text sync") == 1

    # Picking the one on show again changes nothing: no job, no call.
    current = next(i for i, f in enumerate(picked["finalists"]) if f["current"])
    fake_llm.calls.clear()
    again = client.post(f"/api/images/{meme['id']}/pick", json={"index": current}).json()
    assert again["text_job_id"] is None and fake_llm.calls == []


def test_retyped_words_are_followed_by_the_text(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = ready_post(client, sample_docx)
    meme = _image(client, project["id"], "meme")
    slot = meme["room"]["slots"][0]
    fake_llm.calls.clear()

    retyped = client.put(f"/api/images/{meme['id']}/words", json={"words": {slot["name"]: "A brand new line"}}).json()
    assert retyped["text_job_id"], retyped
    _job(client, retyped["text_job_id"])
    call = next(c for c in fake_llm.calls if c["task"] == "image text sync")
    assert "A brand new line" in call["prompt"].split("<post>")[0]


def test_restoring_a_version_moves_the_text_only_when_it_shows_something_else(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM
) -> None:
    project = ready_post(client, sample_docx)
    meme = _image(client, project["id"], "meme")
    other = "nutrition_label" if meme["room"]["format"] != "nutrition_label" else "venn"
    assert client.post(f"/api/images/{meme['id']}/redraw", json={"format": other}).json()["status"] == "succeeded"
    # The versions that were on show (Versions also keeps each run's runners-up).
    history = [h for h in _image(client, project["id"], "meme")["history"] if not h["runner_up"]]

    fake_llm.calls.clear()
    same = client.post(f"/api/images/{meme['id']}/revert", json={"index": history[-1]["index"]}).json()
    assert same["text_job_id"] is None and fake_llm.calls == []

    back = client.post(f"/api/images/{meme['id']}/revert", json={"index": history[-2]["index"]}).json()
    assert back["text_job_id"], back
    _job(client, back["text_job_id"])
    assert fake_llm.tasks().count("image text sync") == 1


def test_an_edit_that_changes_the_caption_checks_the_text(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = ready_post(client, sample_docx)
    diagram = _image(client, project["id"], "diagram")
    calls: list[list[tuple[str, str, str]]] = []

    async def spy(**kwargs: Any) -> dict:
        calls.append(kwargs["changes"])
        return {"text_edits": 0, "text_summary": ""}

    monkeypatch.setattr("inferno_ghostwriter.api.projects.sync_text_to_images", spy)
    original = ImageService.create

    async def recaptioned(self: ImageService, image_id: int, **kwargs: Any) -> ProjectImage:
        await original(self, image_id, **kwargs)
        return self._save(image_id, {"caption": "A brand new caption"}, record=False)

    monkeypatch.setattr(ImageService, "create", recaptioned)
    job = client.post(f"/api/images/{diagram['id']}/edit", json={"instruction": "Call it something else"}).json()
    assert job["status"] == "succeeded", job
    assert len(calls) == 1 and "A brand new caption" in calls[0][0][2]


def test_redraw_all_ignores_a_reworded_alt_text(client: TestClient, sample_docx: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    project = ready_post(client, sample_docx)
    calls: list[object] = []

    async def reworded(self: ImageService, image_id: int, **kwargs: Any) -> ProjectImage:
        before = self._get(image_id)
        # The same picture, with only its alt text reworded (what a plain redraw does).
        return self._save(image_id, {"alt": before.alt + " (reworded)"}, record=False)

    async def spy(**kwargs: Any) -> dict:
        calls.append(kwargs)
        return {"text_edits": 0, "text_summary": ""}

    monkeypatch.setattr(ImageService, "create", reworded)
    monkeypatch.setattr("inferno_ghostwriter.api.projects.sync_text_to_images", spy)
    job = client.post(f"/api/projects/{project['id']}/images/redraw").json()
    assert job["status"] == "succeeded", job
    assert calls == [] and job["result"]["text_edits"] == 0


def test_a_change_while_the_post_is_rewritten_says_the_text_was_not_checked(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = ready_post(client, sample_docx)
    meme = _image(client, project["id"], "meme")
    other = next(i for i, f in enumerate(meme["finalists"]) if not f["current"])
    monkeypatch.setattr(services.jobs, "active_for", lambda **_: [object()])
    fake_llm.calls.clear()
    picked = client.post(f"/api/images/{meme['id']}/pick", json={"index": other}).json()
    assert picked["text_job_id"] is None and "not checked" in picked["text_skipped"] and fake_llm.calls == []
