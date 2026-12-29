"""No picture is lost and changes chain: Versions keeps every picture with how it was made (runners-up and earlier
drafts included), a redraw's steer sticks like an edit, and Compare models draws one idea once per model."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlmodel import Session

from inferno_ghostwriter.db import ProjectImage
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.services import Services
from tests.api.test_flow import ready_post


def _image(client: TestClient, project_id: int, kind: str) -> dict:
    return next(i for i in client.get(f"/api/projects/{project_id}").json()["images"] if i["kind"] == kind)


def _row(services: Services, image_id: int) -> ProjectImage:
    with Session(services.engine) as session:
        row = session.get(ProjectImage, image_id)
        assert row is not None
        return row


def test_versions_keep_the_runners_up_and_say_how_each_was_made(client: TestClient, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    hero = _image(client, project["id"], "hero")
    finalists = hero["finalists"]
    # The finalists not put on show are versions too, so a picture the author liked is never lost.
    runners = [h for h in hero["history"] if h["runner_up"]]
    assert len(finalists) >= 2 and len(runners) == len(finalists) - 1
    assert hero["history"][0]["how"] == "First draft" and hero["history"][0]["current"]
    assert all(h["how"].startswith("Runner-up") for h in runners)

    # Showing another finalist adds no duplicate: that picture is already in Versions.
    picked = client.post(f"/api/images/{hero['id']}/pick", json={"index": 1}).json()
    assert len(picked["history"]) == len(hero["history"])
    assert sum(h["current"] for h in picked["history"]) == 1

    job = client.post(f"/api/images/{hero['id']}/edit", json={"instruction": "Make the title bigger"}).json()
    assert job["status"] == "succeeded", job
    job = client.post(f"/api/images/{hero['id']}/redraw", json={"note": "bolder", "improve": False}).json()
    assert job["status"] == "succeeded", job
    shown = [h["how"] for h in _image(client, project["id"], "hero")["history"] if not h["runner_up"]]
    assert shown[-2:] == ["Edit: Make the title bigger", "Redraw: bolder"]


def test_a_redraw_steer_sticks_and_the_next_edit_builds_on_it(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services
) -> None:
    project = ready_post(client, sample_docx)
    diagram = _image(client, project["id"], "diagram")
    job = client.post(f"/api/images/{diagram['id']}/redraw", json={"note": "fewer boxes", "improve": False}).json()
    assert job["status"] == "succeeded", job
    assert _row(services, diagram["id"]).edits == ["fewer boxes"]

    # An edit of that picture keeps the steer that made it; the next one keeps both.
    fake_llm.calls.clear()
    job = client.post(f"/api/images/{diagram['id']}/edit", json={"instruction": "Make the arrows orange"}).json()
    assert job["status"] == "succeeded", job
    assert _row(services, diagram["id"]).edits == ["fewer boxes", "Make the arrows orange"]

    # A plain redraw starts from the edited picture, not the original idea.
    fake_llm.calls.clear()
    job = client.post(f"/api/images/{diagram['id']}/redraw", json={"improve": False}).json()
    assert job["status"] == "succeeded", job
    prompts = " ".join(c["prompt"] for c in fake_llm.calls if c["task"] in ("diagram design", "diagram image design"))
    assert "Make the arrows orange" in prompts and "fewer boxes" in prompts

    # A new round of ideas starts over.
    job = client.post(f"/api/images/{diagram['id']}/redraw", json={"rethink": True, "pitch": True}).json()
    assert job["status"] == "succeeded", job
    assert _row(services, diagram["id"]).edits == []


def test_writing_the_post_again_keeps_every_earlier_picture(client: TestClient, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    before = {i["slot_id"]: i for i in project["images"]}
    job = client.post(f"{url}/generate").json()
    assert client.get(f"/api/jobs/{job['id']}").json()["status"] == "succeeded"
    after = client.get(url).json()["images"]
    for image in after:
        old = before.get(image["slot_id"])
        if old is None:
            continue
        earlier = [h for h in image["history"] if h["earlier_draft"]]
        # The versions drawn for the earlier draft come first, then the new draft's own pictures.
        assert len(earlier) == len(old["history"]) and not image["history"][-1]["earlier_draft"]
        assert client.get(earlier[0]["url"]).status_code == 200


def test_compare_models_draws_one_idea_once_per_model(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = ready_post(client, sample_docx)
    diagram = _image(client, project["id"], "diagram")
    fake_llm.calls.clear()
    job = client.post(
        f"/api/images/{diagram['id']}/redraw",
        json={"compare": [{"model": "claude", "medium": "draw"}, {"model": "auto", "medium": "auto"}]},
    ).json()
    assert job["status"] == "succeeded", job
    after = _image(client, project["id"], "diagram")
    # Side by side under the image, labelled by who made each one; no new ideas, no critique.
    assert [f["label"] for f in after["finalists"]] == ["Claude · drawn by code", "Auto"]
    assert after["finalists"][-1]["current"] and "image improvement plan" not in fake_llm.tasks()
    assert not {"diagram image ideas", "image pitch judge"} & set(fake_llm.tasks())
    shown = [h["how"] for h in after["history"] if not h["runner_up"]]
    assert shown[-2:] == ["Redraw · Claude · drawn by code", "Redraw"]

    # Two of the same is no comparison; a painted one needs ChatGPT signed in.
    same = client.post(f"/api/images/{diagram['id']}/redraw", json={"compare": [{"model": "claude"}, {"model": "claude"}]})
    assert same.status_code == 422
    paint = client.post(
        f"/api/images/{diagram['id']}/redraw", json={"compare": [{"model": "claude"}, {"model": "codex", "medium": "paint"}]}
    )
    assert paint.status_code == 422 and "ChatGPT" in paint.json()["detail"]


def test_a_comparison_where_every_model_fails_keeps_the_picture(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    from inferno_ghostwriter.llm import LLMError

    project = ready_post(client, sample_docx)
    diagram = _image(client, project["id"], "diagram")
    original = fake_llm.structured

    async def down(**kwargs):  # type: ignore[no-untyped-def]
        if kwargs["task"] in ("diagram design", "diagram image design"):
            raise LLMError("The model is down.")
        return await original(**kwargs)

    monkeypatch.setattr(fake_llm, "structured", down)
    job = client.post(
        f"/api/images/{diagram['id']}/redraw",
        json={"compare": [{"model": "claude", "medium": "draw"}, {"model": "auto", "medium": "auto"}]},
    ).json()
    assert job["status"] == "failed"
    after = _image(client, project["id"], "diagram")
    assert after["status"] == "ready" and after["url"] == diagram["url"] and after["error"]


def test_a_diagram_is_painted_on_request_and_a_chart_says_why_not(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services, monkeypatch
) -> None:  # type: ignore[no-untyped-def]
    project = ready_post(client, sample_docx)
    diagram = _image(client, project["id"], "diagram")
    assert diagram["paint_blocked"] == "" == diagram["ideas_paint_blocked"]

    class SignedIn:
        async def signed_in(self) -> bool:
            return True

    monkeypatch.setitem(services.secondary, "codex", SignedIn())
    fake_llm.painter = True
    fake_llm.calls.clear()
    url = f"/api/images/{diagram['id']}"
    paint = {"model": "codex", "medium": "paint"}

    # Compare: the same idea drawn and painted, side by side.
    job = client.post(f"{url}/redraw", json={"compare": [{"model": "claude", "medium": "draw"}, paint]}).json()
    assert job["status"] == "succeeded", job
    after = _image(client, project["id"], "diagram")
    assert [f["label"] for f in after["finalists"]] == ["Claude · drawn by code", "ChatGPT · painted"]
    assert after["provider"] == "gpt-image" and after["paint_blocked"] == ""
    sent = [c for c in fake_llm.calls if c["kind"] == "paint"]
    assert len(sent) == 1 and sent[0]["images"] == 1 and "lettered exactly as quoted" in sent[0]["prompt"]

    # A plain Redraw paints it again and reads its lettering again.
    fake_llm.calls.clear()
    job = client.post(f"{url}/redraw", json={"improve": False}).json()
    assert job["status"] == "succeeded", job
    assert len([c for c in fake_llm.calls if c["kind"] == "paint"]) == 1 and fake_llm.tasks().count("image sheet judge") == 1

    # An edit of the drawing with ChatGPT chosen paints the change over the picture on show.
    job = client.post(f"{url}/redraw", json={"model": "claude", "medium": "draw", "improve": False}).json()
    assert job["status"] == "succeeded", job
    assert _image(client, project["id"], "diagram")["provider"] != "gpt-image"
    job = client.post(f"{url}/edit", json={"instruction": "Make the arrows orange", **paint}).json()
    assert job["status"] == "succeeded", job
    assert _image(client, project["id"], "diagram")["provider"] == "gpt-image"

    # A chart is refused with the reason, before anything runs.
    with Session(services.engine) as session:
        row = session.get(ProjectImage, diagram["id"])
        assert row is not None
        row.kind = "chart"
        session.add(row)
        session.commit()
    for call, body in (("redraw", paint), ("edit", {"instruction": "Bigger", **paint})):
        with Session(services.engine) as session:
            row = session.get(ProjectImage, diagram["id"])
            assert row is not None
            row.provider = "vega-lite"
            session.add(row)
            session.commit()
        refused = client.post(f"{url}/{call}", json=body)
        assert refused.status_code == 422 and "Charts are drawn by code" in refused.json()["detail"]
