"""An in-body image designed as a slide, through the API: drawn as a slide on request, downloaded as PowerPoint and
SVG, its source edited by hand with no model call, edited by instruction, and offered as a way to draw a slot."""

from __future__ import annotations

import io
import json

from fastapi.testclient import TestClient

from inferno_ghostwriter.demo import FakeLLM
from tests.api.test_image_actions import calls_besides_sync, redraw
from tests.api.test_image_source import apply, assert_undo_restores, refused, source
from tests.api.test_remix import images, make_post


def as_slide(client: TestClient, project: dict, slot: str = "img2") -> dict:
    image = images(client, project)[slot]
    redraw(client, image, format="slide")
    return images(client, project)[slot]


def test_a_diagram_can_be_drawn_as_a_slide_and_downloaded_as_powerpoint(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    from pptx import Presentation

    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    assert not diagram["has_pptx"]
    assert client.get(f"/api/images/{diagram['id']}/pptx").status_code == 404
    ways = client.get("/api/image-formats", params={"room": "body", "kind": "diagram"}).json()
    assert "slide" in [w["id"] for w in ways]
    assert "slide" not in [w["id"] for w in client.get("/api/image-formats", params={"room": "body", "kind": "illustration"}).json()]

    fake_llm.calls.clear()
    slide = as_slide(client, project)
    # A picked way to draw it is drawn as it is: one design call.
    assert calls_besides_sync(fake_llm) == ["slide design"]
    assert slide["provider"] == "claude-slide" and slide["has_pptx"] and slide["has_svg"]
    assert slide["room"]["format"] == "slide" and slide["room"]["format_label"] == "Designed slide"
    assert slide["source"]["kind"] == "slide"

    response = client.get(f"/api/images/{slide['id']}/pptx")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.presentationml")
    assert 'filename="img2.pptx"' in response.headers["content-disposition"]
    deck = Presentation(io.BytesIO(response.content))
    assert len(deck.slides) == 1 and any(s.has_text_frame and "Raw logs" in s.text_frame.text for s in deck.slides[0].shapes)
    svg = client.get(f"/api/images/{slide['id']}/svg")
    assert svg.status_code == 200 and "Raw logs" in svg.text


def test_a_slides_source_is_edited_by_hand_with_no_model_call(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    before = as_slide(client, project)
    shown = source(client, before)
    assert shown["kind"] == "slide" and "Raw logs" in shown["text"]
    spec = json.loads(shown["text"])
    next(e for e in spec["elements"] if e["id"] == "l1")["text"] = "Click logs"
    fake_llm.calls.clear()
    edited = apply(client, before, json.dumps(spec))
    assert calls_besides_sync(fake_llm) == []
    assert "Click logs" in source(client, edited)["text"] and edited["provider"] == "claude-slide"
    assert "boxes" not in refused(client, edited, '{"elements": "boxes"}')
    assert_undo_restores(client, project, before, edited)


def test_an_edit_of_a_slide_changes_the_slide(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    slide = as_slide(client, project)
    fake_llm.calls.clear()
    job = client.post(f"/api/images/{slide['id']}/edit", json={"instruction": "Make the last step the focus"}).json()
    assert job["status"] == "succeeded", job
    assert calls_besides_sync(fake_llm)[0] == "slide edit"
    assert images(client, project)["img2"]["provider"] == "claude-slide"
