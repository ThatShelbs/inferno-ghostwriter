"""The one image scheduler behind writing a post and Redraw all: the closing meme starts as soon as the opener knows
whether it is a meme, an image that builds on another waits for its new picture, and image cards can find the jobs
drawing them."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from inferno_ghostwriter.api.projects import image_jobs
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images.service import ImageService
from inferno_ghostwriter.services import Services
from tests.api.test_remix import images, make_post


def first(calls: list[dict[str, Any]], task: str, words: str) -> int:
    return next(k for k, c in enumerate(calls) if c.get("task") == task and words in c["prompt"])


def test_the_closing_meme_starts_before_the_opener_is_judged(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    # High humor on Auto: the opener could be a meme, so the closer must hear from it first. It hears right after the
    # opener ranks its pitches, not after the opener is drawn, judged and refined.
    make_post(client, sample_docx, humor=8)
    calls = fake_llm.calls
    closing = first(calls, "meme ideas", "closing meme")
    assert closing > first(calls, "image pitch judge", "opening image")
    assert closing < first(calls, "image sheet judge", "opening image")


def test_a_meme_opener_is_told_to_the_closer_before_it_is_drawn(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx, humor=8, opening_style="meme")
    assert images(client, project)["hero"]["room"]["format"] == "meme"
    closing = fake_llm.calls[first(fake_llm.calls, "meme ideas", "closing meme")]
    assert "meme sandwich" in closing["prompt"]


def test_redraw_all_draws_an_image_after_the_one_it_builds_on(
    client: TestClient, sample_docx: bytes, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = make_post(client, sample_docx)
    rows = images(client, project)
    base, later = rows["img2"], rows["img3"]
    assert client.post(f"/api/images/{later['id']}/build-on", json={"slot_id": "img2"}).json()["status"] == "succeeded"

    events: list[str] = []
    seen: list[list[int]] = []
    real = ImageService.create

    async def create(self: ImageService, image_id: int, **kwargs: Any) -> Any:
        events.append(f"start {image_id}")
        if image_id == base["id"]:
            await asyncio.sleep(0.05)  # the base is slow: the image built on it must still wait for it
            with Session(services.engine) as session:
                seen.append([i for job in image_jobs(project["id"], session, services) for i in job.image_ids])
        result = await real(self, image_id, **kwargs)
        events.append(f"end {image_id}")
        return result

    monkeypatch.setattr(ImageService, "create", create)
    job = client.post(f"/api/projects/{project['id']}/images/redraw", json={"fresh": False, "improve": False}).json()
    assert job["status"] == "succeeded", job
    assert events.index(f"start {later['id']}") > events.index(f"end {base['id']}")
    # While it ran, the run listed the images it had still to finish (so their cards show busy after a reload).
    assert base["id"] in seen[0] and later["id"] in seen[0]
    # Once it is done, nothing is listed.
    assert client.get(f"/api/projects/{project['id']}/image-jobs").json() == []
    assert client.get("/api/projects/999/image-jobs").status_code == 404


def test_a_single_image_job_reports_each_room_stage(client: TestClient, sample_docx: bytes, services: Services) -> None:
    project = make_post(client, sample_docx)
    chart = images(client, project)["img3"]
    job = client.post(f"/api/images/{chart['id']}/redraw", json={"rethink": True, "pitch": True}).json()
    assert job["status"] == "succeeded", job
    channel = services.jobs._channels[job["id"]]
    messages = [e["data"]["message"] for e in channel.events if e["type"] == "progress"]
    assert "Pitching ideas" in messages and "Judging" in messages
    assert any(m.startswith("Drawing ") and "candidate" in m for m in messages)
    fractions = [e["data"]["progress"] for e in channel.events if e["type"] == "progress"]
    assert fractions == sorted(fractions)
