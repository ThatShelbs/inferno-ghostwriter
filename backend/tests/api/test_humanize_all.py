"""Humanize all: one job over every flagged passage, saved as one change the author can undo."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from inferno_ghostwriter.authenticity.compare import Verdict
from inferno_ghostwriter.db import Project
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.services import Services
from inferno_ghostwriter.writer import section, sweep
from tests.api.test_interview import ready_persona


@pytest.fixture
def post(client: TestClient, sample_docx: bytes) -> dict[str, Any]:
    ready_persona(client, sample_docx)
    created = client.post("/api/projects", json={"prompt": "Why pie charts are lame"}).json()
    return dict(client.get(f"/api/projects/{created['project']['id']}").json())


def test_the_sweep_saves_one_undoable_change(client: TestClient, post: dict[str, Any], fake_llm: FakeLLM) -> None:
    url = f"/api/projects/{post['id']}"
    images = [(i["slot_id"], i["url"]) for i in post["images"]]
    fake_llm.calls.clear()
    job = client.post(f"{url}/humanize").json()
    assert job["status"] == "succeeded" and job["kind"] == "humanize_post", job
    result = job["result"]
    after = client.get(url).json()
    assert result["score_after"] >= result["score_before"] and after["authenticity"]["score"] == result["score_after"]
    assert set(fake_llm.tasks()) <= {"humanize", "humanize compare", "twin test", "ai detection"}
    assert [(i["slot_id"], i["url"]) for i in after["images"]] == images
    assert result["changed"], "the demo post always has something to humanize"
    assert after["markdown"] != post["markdown"] and all(c["before"] != c["after"] for c in result["changes"])
    assert len(after["revisions"]) == len(post["revisions"]) + 1 and after["revisions"][0]["kind"] == "humanize"
    assert client.post(f"{url}/revisions/0/restore").json()["markdown"] == post["markdown"]


def test_a_newer_text_is_never_overwritten(
    client: TestClient, post: dict[str, Any], services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = sweep.humanize

    async def edited_meanwhile(**kwargs: Any) -> Any:
        with Session(services.engine) as session:
            row = session.get(Project, post["id"])
            assert row is not None
            row.markdown += "\nMy own last line.\n"
            session.add(row)
            session.commit()
        return await real(**kwargs)

    monkeypatch.setattr(sweep, "humanize", edited_meanwhile)
    job = client.post(f"/api/projects/{post['id']}/humanize").json()
    assert job["status"] == "failed" and "newer text was kept" in job["error"]
    assert client.get(f"/api/projects/{post['id']}").json()["markdown"].endswith("My own last line.\n")


def test_one_passage_is_tried_again_with_the_reason(
    client: TestClient, post: dict[str, Any], fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch
) -> None:
    verdicts = [Verdict(False, "it added a tidy summary"), Verdict(True)]

    async def judged(*_: Any, **__: Any) -> list[Verdict]:
        return [verdicts.pop(0)]

    monkeypatch.setattr(section, "compare_edits", judged)
    passage = next(line for line in post["markdown"].splitlines() if line and not line.startswith(("#", "*", "{{")))
    fake_llm.calls.clear()
    response = client.post(f"/api/projects/{post['id']}/rewrite", json={"selection": passage, "action": "humanize"})
    assert response.status_code == 200, response.text
    prompts = [c["prompt"] for c in fake_llm.calls if c["task"] == "passage humanize"]
    assert len(prompts) == 2 and "tidy summary" not in prompts[0] and "it added a tidy summary" in prompts[1]
