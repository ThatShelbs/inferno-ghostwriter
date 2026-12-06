"""Briefs are read from the written post: one call per generation, stored on the image rows, never fatal."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, select

from inferno_ghostwriter.db import ProjectImage
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images import briefs
from inferno_ghostwriter.images.kinds import BODY_KINDS
from inferno_ghostwriter.llm import LLMError
from inferno_ghostwriter.services import Services
from tests.api.test_remix import images, make_post


def rows(services: Services, project: dict) -> dict[str, ProjectImage]:
    with Session(services.engine) as session:
        found = session.exec(select(ProjectImage).where(ProjectImage.project_id == project["id"])).all()
    return {r.slot_id: r for r in found}


def test_a_new_post_reads_what_each_body_image_must_deliver(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services
) -> None:
    project = make_post(client, sample_docx)
    # One short call for the whole post, after the text is written and before any image is pitched.
    tasks = fake_llm.tasks()
    assert tasks.count("image briefs") == 1
    assert tasks.index("image briefs") < min(i for i, t in enumerate(tasks) if t.endswith("image ideas"))
    by = rows(services, project)
    body = [r for r in by.values() if r.kind in BODY_KINDS]
    assert body and all(r.brief_detail["claim"] and r.brief_detail["parts"] and r.brief_detail["for"] == r.prompt for r in body)
    # The opener and the closing meme have their own rooms and get none.
    assert not by["hero"].brief_detail and not by["meme"].brief_detail
    assert by["img2"].brief_detail["relation"] == "sequence"

    # Every step of the diagram's room worked from the claim: the pitch, the pitch judge, the fills and the picture judge.
    claim = by["img2"].brief_detail["claim"]
    pitch = next(c for c in fake_llm.calls if c["task"] == "diagram image ideas")
    assert f"Claim the picture must deliver: {claim}" in pitch["prompt"]
    fills = [c for c in fake_llm.calls if c["task"] == "diagram design"]
    assert fills and all(claim in c["prompt"] for c in fills)
    sheets = [c for c in fake_llm.calls if c["task"] == "image sheet judge" and "in-body diagram" in c["prompt"]]
    assert sheets and claim in sheets[0]["prompt"]
    diagram = images(client, project)["img2"]
    assert diagram["status"] == "ready" and diagram["provider"] == "claude-diagram"
    # The relation gave the freehand ideas a template: the diagram's finalists are code-drawn layouts, not one diagram twice.
    assert len(diagram["finalists"]) == 3


def test_a_brief_the_author_rewrites_is_not_contradicted_by_the_old_claim(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services
) -> None:
    project = make_post(client, sample_docx)
    row = rows(services, project)["img2"]
    assert briefs.detail_for(row.brief_detail, row.prompt)
    with Session(services.engine) as session:
        stored = session.get(ProjectImage, row.id)
        assert stored is not None
        stored.prompt = "Show the two teams and where the handoff breaks"
        session.add(stored)
        session.commit()
    fake_llm.calls.clear()
    job = client.post(f"/api/images/{row.id}/redraw", json={"rethink": True, "pitch": True}).json()
    assert job["status"] == "succeeded", job
    pitch = next(c for c in fake_llm.calls if c["task"] == "diagram image ideas")
    assert "Claim the picture must deliver" not in pitch["prompt"] and "where the handoff breaks" in pitch["prompt"]


def test_a_failed_briefs_call_never_fails_the_post(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = fake_llm.structured

    async def flaky(**kwargs: Any) -> Any:
        if kwargs.get("task") == "image briefs":
            fake_llm.calls.append({"kind": "structured", "task": "image briefs"})
            raise LLMError("The model is overloaded.")
        return await real(**kwargs)

    monkeypatch.setattr(fake_llm, "structured", flaky)
    project = make_post(client, sample_docx)
    assert project["status"] == "ready" and fake_llm.tasks().count("image briefs") == 1
    by = rows(services, project)
    # The planner's briefs stand: nothing stored, every image still drawn.
    assert all(not r.brief_detail for r in by.values()) and all(r.status == "ready" for r in by.values())
    pitch = next(c for c in fake_llm.calls if c["task"] == "diagram image ideas")
    assert "Claim the picture must deliver" not in pitch["prompt"]


def test_an_added_image_carries_what_its_passage_needs(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services
) -> None:
    project = make_post(client, sample_docx)
    paragraph = next(
        p.strip()
        for p in project["markdown"].split("\n\n")
        if p.strip() and not p.lstrip().startswith(("#", "{{", "```", "-", ">", "|", "*"))
    )
    fake_llm.calls.clear()
    job = client.post(f"/api/projects/{project['id']}/images", json={"selection": paragraph.split(". ")[0]}).json()
    assert job["status"] == "succeeded", job
    # The placement call already read the passage: no extra call for the brief.
    assert "image briefs" not in fake_llm.tasks() and fake_llm.tasks().count("image placement") == 1
    added = rows(services, project)[job["result"]["slot_id"]]
    assert added.brief_detail["relation"] == "sequence" and added.brief_detail["claim"] and added.brief_detail["for"] == added.prompt
    pitch = next(c for c in fake_llm.calls if c["task"] == "diagram image ideas")
    assert added.brief_detail["claim"] in pitch["prompt"]
