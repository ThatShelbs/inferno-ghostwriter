"""The ways a body image can be made, through the API: a slide layout, a code-drawn diagram template and a chart type
picked under *Ways to draw it*, each drawn as it is with one design call, and the chart a recipe that keeps its fill
(recolor and Source rebuild it; a hand edit makes it the author's own chart)."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images import charts
from tests.api.test_image_actions import calls_besides_sync, redraw
from tests.api.test_image_source import apply, source
from tests.api.test_remix import images, make_post


def ways(client: TestClient, kind: str) -> dict[str, dict]:
    return {w["id"]: w for w in client.get("/api/image-formats", params={"room": "body", "kind": kind}).json()}


def test_slide_layouts_diagram_templates_and_chart_types_are_ways_to_draw_a_diagram(client: TestClient) -> None:
    offered = ways(client, "diagram")
    for way in ("slide:key_points", "slide:roadmap", "diagram:flowchart", "diagram:architecture", "diagram:sankey", "chart:waterfall"):
        assert way in offered, way
    assert offered["slide:key_points"]["group"] == "Slide layouts" and offered["diagram:flowchart"]["group"] == "Diagram templates"
    # A screenshot is never offered a chart or a slide; an illustration is offered no slide layouts.
    assert not any(w.startswith(("chart:", "slide:", "diagram:")) for w in ways(client, "screenshot"))
    assert not any(w.startswith("slide:") for w in ways(client, "illustration"))


def test_a_slide_layout_is_drawn_as_it_is(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    image = images(client, project)["img2"]
    fake_llm.calls.clear()
    redraw(client, image, format="slide:roadmap")
    slide = images(client, project)["img2"]
    assert calls_besides_sync(fake_llm) == ["slide design"]
    assert slide["provider"] == "claude-slide" and slide["has_pptx"] and slide["source"]["kind"] == "slide"
    assert client.post(f"/api/images/{image['id']}/redraw", json={"format": "slide:no_such_layout"}).status_code == 422


def test_a_diagram_template_is_drawn_as_it_is(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    image = images(client, project)["img2"]
    fake_llm.calls.clear()
    redraw(client, image, format="diagram:flowchart")
    drawn = images(client, project)["img2"]
    assert calls_besides_sync(fake_llm) == ["diagram design"]
    assert drawn["provider"] == "claude-diagram" and json.loads(source(client, drawn)["text"])["template"] == "flowchart"


def test_a_chart_type_is_a_recipe_chart_that_recolors_and_edits_by_its_fill(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM
) -> None:
    project = make_post(client, sample_docx)
    image = images(client, project)["img2"]
    fake_llm.calls.clear()
    redraw(client, image, format="chart:waterfall")
    chart = images(client, project)["img2"]
    assert calls_besides_sync(fake_llm) == ["chart recipe"]
    assert chart["provider"] == "vega-lite" and chart["kind_label"]
    shown = source(client, chart)
    assert shown["kind"] == "vega"
    spec = json.loads(shown["text"])
    fill = charts.recipe_of(spec)
    assert fill is not None and fill.recipe == "waterfall"

    # The same source again (what a new palette does) is built again from its fill, with no model call.
    fake_llm.calls.clear()
    same = apply(client, chart, shown["text"])
    assert calls_besides_sync(fake_llm) == [] and charts.recipe_of(json.loads(source(client, same)["text"])) is not None

    # An edit changes the fill and code builds the chart again.
    job = client.post(f"/api/images/{chart['id']}/edit", json={"instruction": "Highlight the last step"}).json()
    assert job["status"] == "succeeded", job
    assert "chart recipe edit" in calls_besides_sync(fake_llm)

    # A hand edit is the author's own chart from then on: no recipe left to rebuild it from.
    current = images(client, project)["img2"]
    hand = json.loads(source(client, current)["text"])
    hand["title"] = "My own title"
    edited = apply(client, current, json.dumps(hand))
    assert charts.recipe_of(json.loads(source(client, edited)["text"])) is None
