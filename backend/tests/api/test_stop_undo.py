"""Stopping running work and stepping back and forth through a post's changes."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from inferno_ghostwriter.api import deps
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.jobs import JobContext, JobManager
from inferno_ghostwriter.services import Services
from tests.api.test_flow import create_persona, ready_post, upload


class Gate:
    """Holds the fake model at one kind of call, so a job can be stopped exactly there."""

    def __init__(self, llm: FakeLLM, monkeypatch: pytest.MonkeyPatch) -> None:
        self.task = ""
        self.reached = False
        self.cancelled = False
        for name in ("structured", "text"):
            monkeypatch.setattr(llm, name, self._held(getattr(llm, name)))

    def at(self, task: str) -> None:
        self.task, self.reached, self.cancelled = task, False, False

    def _held(self, real: Callable[..., Any]) -> Callable[..., Any]:
        async def call(**kwargs: Any) -> Any:
            if self.task and kwargs["task"] == self.task:
                self.reached = True
                try:
                    await asyncio.sleep(120)
                except asyncio.CancelledError:
                    self.cancelled = True
                    raise
            return await real(**kwargs)

        return call


@pytest.fixture
def gate(fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch) -> Gate:
    return Gate(fake_llm, monkeypatch)


@contextmanager
def background(services: Services) -> Iterator[None]:
    """Jobs run beside the requests, as in the real app (the fixtures finish them inside the request)."""
    services.jobs.inline = False
    try:
        yield
    finally:
        services.jobs.inline = True


def wait_until(done: Callable[[], bool], what: str) -> None:
    end = time.monotonic() + 60
    while not done():
        assert time.monotonic() < end, f"timed out waiting for {what}"
        time.sleep(0.02)


def stop_at(client: TestClient, services: Services, gate: Gate, task: str, start: Callable[[], Any]) -> dict:
    """Start a job, stop it while the model works on ``task``, and return how the job ended."""
    gate.at(task)
    with background(services):
        response = start()
        assert response.status_code in (200, 201, 202), response.text
        body = response.json()
        job_id = body.get("job_id") or body["id"]
        wait_until(lambda: gate.reached, task)
        stopped = client.post(f"/api/jobs/{job_id}/stop")
    gate.at("")
    assert stopped.status_code == 200, stopped.text
    out = stopped.json()
    assert out["status"] == "failed" and out["error"] == "Stopped." and out["result"] == {"stopped": True}
    return out


def content(project: dict) -> dict:
    """What the author sees of a post, for comparing before and after."""
    return {
        "markdown": project["markdown"],
        "title": project["title"],
        "subtitle": project["subtitle"],
        "status": project["status"],
        "images": [(i["slot_id"], i["position"], i["url"], i["caption"], i["status"]) for i in project["images"]],
        "references": [(r["slot_id"], r["url"], r["status"]) for r in project["references"]],
        "plan": {**project["plan"], "image_slots": sorted(project["plan"]["image_slots"], key=lambda s: s["slot_id"])},
    }


def test_undo_and_redo_walk_through_every_kind_of_change(client: TestClient, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    assert client.post(f"{url}/undo").status_code == 409 and client.post(f"{url}/redo").status_code == 409

    seen = [content(project)]

    def step(response: Any) -> None:
        assert response.status_code in (200, 201, 202), response.text
        seen.append(content(client.get(url).json()))
        assert seen[-1] != seen[-2]

    step(client.patch(url, json={"markdown": project["markdown"].replace("pie", "tart", 1) + "\n\nOne more line."}))
    step(client.patch(url, json={"title": "Bars Forever"}))
    step(client.post(f"{url}/tweak", json={"feedback": "Add a joke to the opening"}))
    diagram = next(i for i in project["images"] if i["slot_id"] == "img2")
    step(client.delete(f"/api/images/{diagram['id']}"))
    paragraph = next(p for p in seen[-1]["markdown"].split("\n\n") if len(p) > 80 and p[0].isalpha())
    step(client.post(f"{url}/images", json={"selection": paragraph}))
    now = client.get(url).json()
    assert [r["kind"] for r in now["revisions"]] == ["image", "image", "tweak", "title", "edit"]
    assert now["undone"] == []

    # All the way back, one change at a time, and forward again.
    for expected in reversed(seen[:-1]):
        out = client.post(f"{url}/undo").json()
        assert content(out) == expected
        assert all(client.get(i["url"]).status_code == 200 for i in out["images"])
    assert out["revisions"] == [] and len(out["undone"]) == 5
    assert client.post(f"{url}/undo").status_code == 409
    for expected in seen[1:]:
        assert content(client.post(f"{url}/redo").json()) == expected
    assert client.post(f"{url}/redo").status_code == 409

    # A new change ends the redo line.
    client.post(f"{url}/undo")
    client.patch(url, json={"title": "Another road"})
    assert client.get(url).json()["undone"] == []

    # Jumping to the oldest version reverses everything between, and one Undo comes back from the jump.
    before = client.get(url).json()
    jumped = client.post(f"{url}/revisions/{len(before['revisions']) - 1}/restore").json()
    assert content(jumped) == seen[0]
    assert content(client.post(f"{url}/undo").json()) == content(before)


def test_undo_and_redo_of_a_regeneration(client: TestClient, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    client.patch(url, json={"title": "Mine"})
    old = client.get(url).json()
    client.post(f"{url}/generate")
    new = client.get(url).json()
    assert [r["kind"] for r in new["revisions"]] == ["generate", "title"] and content(new) != content(old)

    back = client.post(f"{url}/undo").json()
    assert content(back) == content(old) and [r["kind"] for r in back["revisions"]] == ["title"]
    assert all(client.get(i["url"]).status_code == 200 for i in back["images"])
    again = client.post(f"{url}/redo").json()
    assert content(again) == content(new)
    # The version from before both changes: the jump reverses the regeneration as well.
    assert content(client.post(f"{url}/revisions/1/restore").json()) == content(project)
    assert content(client.post(f"{url}/undo").json()) == content(new)


def test_the_heading_in_the_text_renames_the_post(client: TestClient, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    body = project["markdown"].split("\n", 1)[1]
    out = client.patch(url, json={"markdown": f"# A Better Name\n{body}"}).json()
    assert out["title"] == "A Better Name" and len(out["revisions"]) == 1
    assert client.post(f"{url}/undo").json()["title"] == project["title"]


def test_stopping_a_regeneration_before_its_text_is_finished_keeps_the_old_post(
    client: TestClient, sample_docx: bytes, services: Services, gate: Gate
) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    client.patch(url, json={"title": "Mine"})
    before = client.get(url).json()

    for task in ("post plan", "draft", "reference plan"):  # the last one is after the new draft replaced the text
        stop_at(client, services, gate, task, lambda: client.post(f"{url}/generate"))
        after = client.get(url).json()
        assert content(after) == content(before), task
        assert after["revisions"] == before["revisions"] and after["error"] is None and after["active_job_id"] is None


def test_stopping_while_images_are_drawn_keeps_the_new_text(client: TestClient, sample_docx: bytes, services: Services, gate: Gate) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    stop_at(client, services, gate, "chart image design", lambda: client.post(f"{url}/generate"))
    after = client.get(url).json()
    assert after["status"] == "ready" and after["markdown"]
    chart = next(i for i in after["images"] if i["slot_id"] == "img3")
    assert chart["status"] == "error" and "Click Redraw" in chart["error"]
    assert not any(i["status"] == "pending" for i in after["images"])
    # The image can still be drawn, and the replaced post is one Undo away.
    assert client.post(f"/api/images/{chart['id']}/redraw", json={}).json()["status"] == "succeeded"
    assert content(client.post(f"{url}/undo").json()) == content(project)


def test_stopping_the_first_generation(client: TestClient, sample_docx: bytes, services: Services, gate: Gate) -> None:
    pid = create_persona(client)["id"]
    upload(client, pid, sample_docx)
    client.post(f"/api/personas/{pid}/voice-profile")
    new = {"prompt": "Pie charts", "dials": {"revision_passes": 0}}

    # Before there is any text: nothing was written, and it can be started again.
    job = stop_at(client, services, gate, "post plan", lambda: client.post("/api/projects", json=new))
    url = f"/api/projects/{job['project_id']}"
    out = client.get(url).json()
    assert out["status"] == "new" and out["markdown"] == "" and out["error"] is None
    assert client.post(f"{url}/generate").json()["status"] == "succeeded"
    assert client.get(url).json()["status"] == "ready"

    # After the first draft: the draft is a post the author can work on.
    job = stop_at(client, services, gate, "reference plan", lambda: client.post("/api/projects", json=new))
    out = client.get(f"/api/projects/{job['project_id']}").json()
    assert out["status"] == "ready" and out["markdown"].startswith("# ") and out["revisions"] == []
    assert out["images"] and {i["status"] for i in out["images"]} == {"error"}


def test_stopping_smaller_jobs_changes_nothing(client: TestClient, sample_docx: bytes, services: Services, gate: Gate) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    chart = next(i for i in project["images"] if i["slot_id"] == "img3")
    paragraph = next(p for p in project["markdown"].split("\n\n") if len(p) > 80 and p[0].isalpha())
    before = client.get(url).json()
    for task, start in (
        ("post tweak", lambda: client.post(f"{url}/tweak", json={"feedback": "Shorter"})),
        ("image placement", lambda: client.post(f"{url}/images", json={"selection": paragraph})),
        ("chart image design", lambda: client.post(f"/api/images/{chart['id']}/redraw", json={})),
        ("chart image design", lambda: client.post(f"{url}/images/redraw")),
    ):
        stop_at(client, services, gate, task, start)
        after = client.get(url).json()
        assert after["markdown"] == before["markdown"] and after["revisions"] == before["revisions"], task
        assert next(i for i in after["images"] if i["id"] == chart["id"])["url"] == chart["url"], task
        assert not any(i["status"] == "pending" for i in after["images"]), task
        assert client.get(f"{url}/image-jobs").json() == [], task


def test_stopping_a_chart_switch_half_way_puts_text_and_chart_back(
    client: TestClient, sample_docx: bytes, services: Services, gate: Gate
) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    chart = next(i for i in project["images"] if i["slot_id"] == "img3")
    services.settings.allow_code_execution = True
    real = client.post(f"{url}/chart-data", json={"mode": "real", "image_ids": [chart["id"]]}).json()
    assert real["status"] == "succeeded", real
    before = client.get(url).json()

    # The code block has already left the text when the new chart is drawn.
    switch = {"mode": "illustrative", "image_ids": [chart["id"]]}
    stop_at(client, services, gate, "chart image design", lambda: client.post(f"{url}/chart-data", json=switch))
    after = client.get(url).json()
    assert content(after) == content(before) and after["revisions"] == before["revisions"]
    image = next(i for i in after["images"] if i["id"] == chart["id"])
    assert image["kind"] == "hands_on_viz" and image["data_origin"] == "real"


def test_stopping_an_ab_test_can_be_tried_again(client: TestClient, sample_docx: bytes, services: Services, gate: Gate) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"

    def start() -> Any:
        response = client.post(f"{url}/ab-tests")
        assert response.status_code in (200, 201, 202), response.text
        return response

    gate.at("draft")
    with background(services):
        start()
        wait_until(lambda: gate.reached, "draft")
        job_id = client.get(url).json()["active_job_id"]
        assert client.post(f"/api/jobs/{job_id}/stop").json()["result"] == {"stopped": True}
    gate.at("")
    out = client.get(url).json()
    assert out["ab_test"]["status"] == "error" and "Stopped" in out["ab_test"]["error"]
    assert content(out) == content(project)


def test_what_can_be_stopped(client: TestClient, sample_docx: bytes, services: Services, gate: Gate) -> None:
    assert client.post("/api/jobs/nope/stop").status_code == 404
    pid = create_persona(client)["id"]
    upload(client, pid, sample_docx)
    voice = client.post(f"/api/personas/{pid}/voice-profile").json()
    assert client.post(f"/api/jobs/{voice['id']}/stop").status_code == 409
    # Too late to stop: it says how it ended.
    created = client.post("/api/projects", json={"prompt": "Pie charts", "dials": {"revision_passes": 0}}).json()
    done = client.post(f"/api/jobs/{created['job_id']}/stop").json()
    assert done["status"] == "succeeded"

    # Undo waits for the job that is changing the post.
    url = f"/api/projects/{created['project']['id']}"
    client.patch(url, json={"title": "Mine"})
    gate.at("post tweak")
    with background(services):
        job = client.post(f"{url}/tweak", json={"feedback": "Shorter"}).json()
        wait_until(lambda: gate.reached, "post tweak")
        assert client.post(f"{url}/undo").status_code == 409
        client.post(f"/api/jobs/{job['id']}/stop")
    assert client.post(f"{url}/undo").status_code == 200


async def test_a_job_stopped_before_its_first_step_still_ends(services: Services) -> None:
    jobs = JobManager(services.engine)

    async def never(_ctx: JobContext) -> None:
        raise AssertionError("ran")

    job = await jobs.start("tweak_post", never)
    stopped = await jobs.stop(job.id)
    assert stopped.status == "failed" and stopped.result == {"stopped": True}
    assert [event async for event in jobs.events(job.id)][-1]["data"]["status"] == "failed"


class _Request:
    def __init__(self, gone: bool) -> None:
        self.gone = gone

    async def is_disconnected(self) -> bool:
        return self.gone


async def test_a_rewrite_ends_when_the_page_stops_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(deps, "CONNECTED_CHECK_S", 0.01)
    finished = []

    async def work() -> str:
        await asyncio.sleep(0.05)
        finished.append(1)
        return "done"

    assert await deps.while_connected(_Request(False), work()) == "done"  # type: ignore[arg-type]
    with pytest.raises(HTTPException) as gone:
        await deps.while_connected(_Request(True), work())  # type: ignore[arg-type]
    assert gone.value.status_code == 499 and finished == [1]
