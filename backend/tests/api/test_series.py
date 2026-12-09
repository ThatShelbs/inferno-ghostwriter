"""Series: plan a whole series, write its parts (one after another or several at once), group posts, plan the next one."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from inferno_ghostwriter.db import Project, Series
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.llm.base import LLMLimitError
from inferno_ghostwriter.series.service import fail_interrupted
from inferno_ghostwriter.services import Services
from inferno_ghostwriter.writer import TEXT_JOBS
from tests.api.test_interview import ready_persona

# Small posts keep the fake runs quick.
LIGHT = {"image_count": 2, "target_words": 600, "revision_passes": 1, "reference_count": 0, "opening_style": "editorial"}


def plan_series(client: TestClient, parts: int = 3, kind: str = "progression", **extra: object) -> dict:
    created = client.post(
        "/api/series",
        json={"brief": "Data visualization from the ground up", "kind": kind, "part_count": parts, "dials": LIGHT, **extra},
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert client.get(f"/api/jobs/{body['job_id']}").json()["status"] == "succeeded"
    return client.get(f"/api/series/{body['series']['id']}").json()


def write_post(client: TestClient, prompt: str = "Notes on bar charts") -> int:
    created = client.post("/api/projects", json={"prompt": prompt, "dials": LIGHT}).json()
    assert client.get(f"/api/projects/{created['project']['id']}").json()["status"] == "ready"
    return int(created["project"]["id"])


def prompts(fake_llm: FakeLLM, task: str) -> list[str]:
    return [c["prompt"] for c in fake_llm.calls if c["task"] == task]


def test_plan_lays_out_parts_hidden_from_posts(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    series = plan_series(client, parts=3)
    assert series["title"] and series["description"] and series["bible"]["journey"]
    parts = series["parts"]
    assert [p["position"] for p in parts] == [1, 2, 3]
    assert all(p["state"] == "planned" for p in parts)
    assert parts[0]["plan"]["level"] == "101" and parts[0]["plan"]["covers"]
    # Planned parts start from the series' settings and their own education level.
    project = client.get(f"/api/projects/{parts[2]['project_id']}").json()
    assert project["dials"]["target_words"] == 600 and project["dials"]["education"] == "intermediate"
    assert project["series"]["position"] == 3 and project["series"]["count"] == 3 and project["series"]["prev_id"] == parts[1]["project_id"]
    # Nothing written yet: none of them is a post in the Posts list.
    assert client.get("/api/projects").json() == []
    assert "series outline" in fake_llm.tasks() and "post plan" not in fake_llm.tasks()
    listed = client.get("/api/series").json()
    assert listed[0]["planned"] == 3 and listed[0]["written"] == 0


def test_linear_write_builds_each_part_on_the_ones_before(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    series = plan_series(client, parts=2)
    job = client.post(f"/api/series/{series['id']}/write", json={"mode": "linear"}).json()
    assert job["status"] == "succeeded", job
    assert len(job["result"]["written"]) == 2 and job["result"]["remaining"] == []
    series = client.get(f"/api/series/{series['id']}").json()
    assert [p["state"] for p in series["parts"]] == ["written", "written"]
    assert series["parts"][0]["covered"]
    first = client.get(f"/api/projects/{series['parts'][0]['project_id']}").json()
    # Part 1 is written (and read for the series) before part 2 is planned; part 2 sees part 1's text and digest.
    tasks = fake_llm.tasks()
    assert tasks.index("series digest") < max(i for i, t in enumerate(tasks) if t == "post plan")
    second_plan, second_draft = prompts(fake_llm, "post plan")[1], prompts(fake_llm, "draft")[1]
    for prompt in (second_plan, second_draft):
        assert "<series>" in prompt and "part 2 of 2" in prompt and "(written)" in prompt
    assert "<previous_part>" in second_draft and first["title"] in second_draft
    assert "Series continuity" in prompts(fake_llm, "critique")[-1]
    # Both parts are posts now.
    assert len(client.get("/api/projects").json()) == 2


def test_parallel_write_works_from_the_outline(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    series = plan_series(client, parts=2, kind="recurring")
    assert series["build_mode"] == "parallel" and series["template"]["enabled"] is True
    assert [s["heading"] for s in series["template"]["sections"]] == ["The setup", "The build"]
    # Parallel parts are written at the same time: part 2 cannot read part 1, so it gets part 1's plan instead.
    original = fake_llm.structured
    seen: list[str] = []

    async def plan_spy(**kwargs: object) -> object:
        if kwargs.get("task") == "post plan":
            seen.append(str(kwargs["prompt"]))
            # Pretend part 1 is not finished when part 2 plans (as when both run at once).
            with Session(client.app.state.services.engine) as session:  # type: ignore[attr-defined]
                first = session.get(Project, series["parts"][0]["project_id"])
                assert first is not None
                if len(seen) == 2:
                    first.status = "generating"
                    session.add(first)
                    session.commit()
        return await original(**kwargs)  # type: ignore[arg-type]

    fake_llm.structured = plan_spy  # type: ignore[method-assign]
    job = client.post(f"/api/series/{series['id']}/write", json={"mode": "parallel"}).json()
    assert job["status"] == "succeeded", job
    assert "(planned, not written yet)" in seen[1] and "<previous_part>" not in seen[1]
    assert "Recurring template" in seen[1] and "The setup" in seen[1]


def test_linear_write_pauses_at_a_failure_and_resumes(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    series = plan_series(client, parts=3)
    original = fake_llm.text
    drafts = 0

    async def failing_second(**kwargs: object) -> str:
        nonlocal drafts
        if kwargs.get("task") == "draft":
            drafts += 1
            if drafts == 2:
                raise LLMLimitError("Usage limit reached.")
        return await original(**kwargs)  # type: ignore[arg-type]

    fake_llm.text = failing_second  # type: ignore[method-assign]
    job = client.post(f"/api/series/{series['id']}/write").json()
    assert job["status"] == "succeeded" and len(job["result"]["written"]) == 1
    assert len(job["result"]["remaining"]) == 2
    paused = client.get(f"/api/series/{series['id']}").json()
    assert paused["error"].startswith("Part 2 could not be written")
    assert [p["state"] for p in paused["parts"]] == ["written", "error", "planned"]
    # Resume: the rest is written, the failed part first.
    resumed = client.post(f"/api/series/{series['id']}/write").json()
    assert resumed["status"] == "succeeded" and len(resumed["result"]["written"]) == 2
    assert [p["state"] for p in client.get(f"/api/series/{series['id']}").json()["parts"]] == ["written"] * 3


def test_parallel_write_stops_starting_parts_after_a_usage_limit(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services
) -> None:
    ready_persona(client, sample_docx)
    series = plan_series(client, parts=3)
    services.settings.series_parallel = 1
    original = fake_llm.text

    async def limited(**kwargs: object) -> str:
        if kwargs.get("task") == "draft":
            raise LLMLimitError("Usage limit reached.")
        return await original(**kwargs)  # type: ignore[arg-type]

    fake_llm.text = limited  # type: ignore[method-assign]
    job = client.post(f"/api/series/{series['id']}/write", json={"mode": "parallel"}).json()
    # Nothing was written, so the job fails with the reason; the other parts were never started.
    assert job["status"] == "failed" and "Usage limit" in job["error"]
    assert sum(1 for t in fake_llm.tasks() if t == "post plan") == 1


def test_group_posts_into_a_series(client: TestClient, sample_docx: bytes) -> None:
    ready_persona(client, sample_docx)
    first, second = write_post(client), write_post(client, "Bar charts done right")
    created = client.post("/api/series", json={"project_ids": [second, first], "title": "Chart sins", "kind": "chapters"})
    assert created.status_code == 201, created.text
    series = created.json()["series"]
    assert series["title"] == "Chart sins" and [p["project_id"] for p in series["parts"]] == [second, first]
    assert series["look"]["enabled"] is False
    # In the Posts list with their place in the series.
    listed = {p["id"]: p for p in client.get("/api/projects").json()}
    assert listed[second]["series"]["position"] == 1 and listed[first]["series"]["position"] == 2
    # A post already in a series cannot join another; posts of two personas cannot share one.
    third = write_post(client, "Scatter plots, briefly")
    again = client.post("/api/series", json={"project_ids": [first, third]})
    assert again.status_code == 409
    # Reorder, then take one out: it stays a post of its own and the rest is renumbered.
    reordered = client.put(f"/api/series/{series['id']}/order", json={"project_ids": [first, second]}).json()
    assert [p["project_id"] for p in reordered["parts"]] == [first, second]
    assert client.put(f"/api/series/{series['id']}/order", json={"project_ids": [first]}).status_code == 422
    left = client.delete(f"/api/series/{series['id']}/parts/{first}").json()
    assert [(p["project_id"], p["position"]) for p in left["parts"]] == [(second, 1)]
    assert client.get(f"/api/projects/{first}").json()["series"] is None
    # Add it back at the end, then delete the series: written posts stay.
    added = client.post(f"/api/series/{series['id']}/parts", json={"project_id": first}).json()
    assert [p["project_id"] for p in added["parts"]] == [second, first]
    assert client.delete(f"/api/series/{series['id']}").status_code == 204
    assert client.get(f"/api/projects/{first}").json()["series"] is None
    assert len(client.get("/api/projects").json()) == 3


def test_grouping_needs_one_persona(client: TestClient, sample_docx: bytes) -> None:
    ready_persona(client, sample_docx)
    first = write_post(client)
    other = client.post("/api/personas", json={"name": "Other"}).json()
    with Session(client.app.state.services.engine) as session:  # type: ignore[attr-defined]
        row = session.get(Project, first)
        assert row is not None
        stray = Project(persona_id=other["id"], prompt="Another voice", title="Another voice", markdown="# Another voice\n\nText.")
        session.add(stray)
        session.commit()
        session.refresh(stray)
        stray_id = stray.id
    response = client.post("/api/series", json={"project_ids": [first, stray_id]})
    assert response.status_code == 422 and "one voice" in response.json()["detail"]


def test_next_post_starts_a_series_around_a_post(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    first = write_post(client)
    created = client.post(f"/api/projects/{first}/next", json={"note": "Go deeper on color"})
    assert created.status_code == 202, created.text
    body = created.json()
    assert client.get(f"/api/jobs/{body['job_id']}").json()["status"] == "succeeded"
    series = client.get(f"/api/series/{body['series_id']}").json()
    assert series["kind"] == "progression" and [p["project_id"] for p in series["parts"]] == [first, body["project_id"]]
    nxt = series["parts"][1]
    assert nxt["state"] == "planned" and nxt["title"] != "Planning the next part…" and nxt["plan"]["covers"]
    # The next part was planned from the first part's digest and with the author's note.
    planned = prompts(fake_llm, "series next part")[0]
    assert "Go deeper on color" in planned and "(written)" in planned
    assert "series_next" in TEXT_JOBS
    # The post page knows where it sits.
    project = client.get(f"/api/projects/{first}").json()
    assert project["series"]["next_id"] == body["project_id"]
    # Writing the planned part is the usual generate call.
    job = client.post(f"/api/projects/{body['project_id']}/generate").json()
    assert job["status"] == "succeeded"
    assert "<previous_part>" in prompts(fake_llm, "draft")[-1]


def test_edit_a_planned_part_and_add_one(client: TestClient, sample_docx: bytes) -> None:
    ready_persona(client, sample_docx)
    series = plan_series(client, parts=2)
    pid = series["parts"][1]["project_id"]
    plan = {**series["parts"][1]["plan"], "title": "Color, finally", "covers": ["Sequential scales", "Diverging scales"]}
    updated = client.patch(f"/api/series/{series['id']}/parts/{pid}", json={"plan": plan}).json()
    assert updated["parts"][1]["title"] == "Color, finally"
    project = client.get(f"/api/projects/{pid}").json()
    assert project["prompt"].startswith("Color, finally") and "- Diverging scales" in project["prompt"]
    added = client.post(f"/api/series/{series['id']}/parts", json={"plan": {"title": "Bonus round"}}).json()
    assert [p["title"] for p in added["parts"]][-1] == "Bonus round" and added["parts"][-1]["position"] == 3
    # Removing a planned part deletes it.
    left = client.delete(f"/api/series/{series['id']}/parts/{added['parts'][-1]['project_id']}").json()
    assert len(left["parts"]) == 2
    assert client.get(f"/api/projects/{added['parts'][-1]['project_id']}").status_code == 404


def test_series_look_pins_every_part(client: TestClient, sample_docx: bytes) -> None:
    ready_persona(client, sample_docx)
    series = plan_series(client, parts=2, look={"enabled": True, "ramp": "viridis", "surface": "white", "opening_style": "editorial"})
    pid = series["parts"][0]["project_id"]
    project = client.get(f"/api/projects/{pid}").json()
    assert project["brand_kit"]["ramp"] == "viridis" and project["brand_kit"]["surface"] == "white"
    assert project["dials"]["opening_style"] == "editorial"
    # A changed look reaches unwritten parts at once.
    look = {**series["look"], "ramp": "magma"}
    client.patch(f"/api/series/{series['id']}", json={"look": look})
    assert client.get(f"/api/projects/{pid}").json()["brand_kit"]["ramp"] == "magma"
    # Written parts are drawn in it.
    job = client.post(f"/api/projects/{pid}/generate").json()
    assert job["status"] == "succeeded"
    images = client.get(f"/api/projects/{pid}").json()["images"]
    hero = next(i for i in images if i["slot_id"] == "hero")
    assert hero["status"] == "ready"
    with Session(client.app.state.services.engine) as session:  # type: ignore[attr-defined]
        from inferno_ghostwriter.db import ProjectImage

        row = session.get(ProjectImage, hero["id"])
        assert row is not None and '"scheme": "magma:white"' in (row.spec or "").replace('":"', '": "')


def test_a_new_matching_look_picks_one_scheme(client: TestClient, sample_docx: bytes) -> None:
    ready_persona(client, sample_docx)
    series = plan_series(client, parts=2)
    assert series["look"]["enabled"] and series["look"]["ramp"] in ("inferno", "viridis", "magma")
    kits = [client.get(f"/api/projects/{p['project_id']}").json()["brand_kit"] for p in series["parts"]]
    assert kits[0]["ramp"] == kits[1]["ramp"] == series["look"]["ramp"]


def test_writing_needs_a_voice_profile(client: TestClient) -> None:
    client.post("/api/personas", json={"name": "New"})
    response = client.post("/api/series", json={"brief": "A series about charts"})
    assert response.status_code == 422


def test_startup_frees_a_stuck_series(services: Services, client: TestClient, sample_docx: bytes) -> None:
    pid = ready_persona(client, sample_docx)
    with Session(services.engine) as session:
        series = Series(persona_id=pid, title="Stuck", status="writing", job_id="gone")
        session.add(series)
        session.commit()
        session.refresh(series)
        part = Project(persona_id=pid, prompt="Part one", series_id=series.id, series_position=1, status="generating")
        session.add(part)
        session.commit()
        series_id, part_id = series.id, part.id
    fail_interrupted(services.engine)
    with Session(services.engine) as session:
        series = session.get(Series, series_id)
        part = session.get(Project, part_id)
        assert series is not None and series.status == "idle" and "restarted" in (series.error or "")
        assert part is not None and part.status == "error"


def test_persona_page_ignores_series_jobs(client: TestClient, sample_docx: bytes) -> None:
    pid = ready_persona(client, sample_docx)
    plan_series(client, parts=2)
    assert client.get(f"/api/personas/{pid}").json()["active_job_id"] is None


@pytest.mark.parametrize("kind", ["progression", "recurring", "chapters"])
def test_kinds_are_served(client: TestClient, kind: str) -> None:
    kinds = {k["id"]: k for k in client.get("/api/series/kinds").json()}
    assert kinds[kind]["label"] and kinds[kind]["hint"]


def test_a_busy_series_cannot_be_reordered_or_replanned(client: TestClient, sample_docx: bytes, monkeypatch: pytest.MonkeyPatch) -> None:
    ready_persona(client, sample_docx)
    series = plan_series(client, parts=2)
    ids = [p["project_id"] for p in series["parts"]]
    monkeypatch.setattr("inferno_ghostwriter.series.service.is_busy", lambda services, series: True)
    assert client.put(f"/api/series/{series['id']}/order", json={"project_ids": ids[::-1]}).status_code == 409
    assert client.post(f"/api/series/{series['id']}/outline", json={}).status_code == 409
    assert client.delete(f"/api/series/{series['id']}").status_code == 409
