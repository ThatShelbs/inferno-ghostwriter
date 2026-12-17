"""Who makes a body image: a code or prompt card from the post's own block, a chart recipe for an exact form, Python
chart code only while example code may run, and a slide layout placed by code."""

from __future__ import annotations

import asyncio
import json

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images import cards, charts
from inferno_ghostwriter.images.body import (
    CARD_PROVIDER,
    BodyRoom,
    chart_template,
    is_slide,
    settle_templates,
    slide_layout,
    way_to_draw,
)
from inferno_ghostwriter.images.pychart import PythonChart
from tests.unit.test_image_briefs import body_context

CODE_POST = (
    "# Backtests that do not lie\n\nSplit by time, with a gap:\n\n```python\nfrom sklearn.model_selection import TimeSeriesSplit\n"
    "splitter = TimeSeriesSplit(n_splits=5, gap=7)\nfor train_idx, test_idx in splitter.split(df):\n    fit(df.iloc[train_idx])\n```\n\n"
    "{{image:img2}}\n\nThe gap is the whole trick.\n"
)


def test_a_screenshot_slot_with_code_nearby_is_drawn_as_a_card_of_that_code() -> None:
    llm = FakeLLM()
    room = BodyRoom(llm, Settings())
    ctx = body_context(kind="screenshot", slot_id="img2", markdown=CODE_POST, context=CODE_POST)
    drawn = asyncio.run(room.draw({"kind": "screenshot", "concept": "the split", "template": "code_card"}, ctx, "", None))
    assert drawn.provider == CARD_PROVIDER and drawn.width == 1600 and drawn.height == 900
    card = cards.CardSpec.model_validate_json(drawn.spec)
    assert any("gap=7" in line for line in card.lines) and cards.problems(card, CODE_POST) == []
    assert [c["task"] for c in llm.calls] == ["card design"]


def test_a_card_with_no_code_nearby_falls_back_to_a_drawn_screen() -> None:
    llm = FakeLLM()
    room = BodyRoom(llm, Settings())
    ctx = body_context(kind="screenshot", slot_id="img2")
    drawn = asyncio.run(room.draw({"kind": "screenshot", "concept": "the settings page", "template": "code_card"}, ctx, "", None))
    assert drawn.provider != CARD_PROVIDER


def test_a_python_chart_waits_for_example_code_to_be_allowed() -> None:
    llm = FakeLLM()
    room = BodyRoom(llm, Settings())
    room.pychart = PythonChart(llm, Settings(), lambda: None)  # code may not run
    ctx = body_context(kind="chart")
    drawn = asyncio.run(room.draw({"kind": "chart", "concept": "where the traffic goes", "template": "python"}, ctx, "", None))
    assert drawn.provider == "vega-lite" and charts.recipe_of(drawn.spec) is None


def test_an_exact_form_picks_its_chart_recipe() -> None:
    assert chart_template("Lollipop chart") == "lollipop" and chart_template("a waterfall") == "waterfall"
    assert chart_template("Ridgeline plot") == ""
    ideas = [{"kind": "chart", "template": "ranked_bar"}, {"kind": "chart", "template": "python"}, {"kind": "chart", "template": "pie3d"}]
    settle_templates(ideas, {}, "Lollipop chart")
    assert [i["template"] for i in ideas] == ["lollipop", "python", ""]
    llm = FakeLLM()
    drawn = asyncio.run(BodyRoom(llm, Settings()).draw(None, body_context(kind="chart", form="Waterfall chart"), "", None))
    fill = charts.recipe_of(json.loads(drawn.spec))
    assert fill is not None and fill.recipe == "waterfall" and [c["task"] for c in llm.calls] == ["chart recipe"]


def test_slide_layouts_are_named_by_template() -> None:
    assert is_slide("slide") and is_slide("slide:key_points") and not is_slide("slides") and not is_slide("pipeline")
    assert slide_layout("slide:key_points", "diagram") == "key_points"
    assert slide_layout("slide:key_points", "icon") == ""  # not a layout for an icon image: placed freely
    assert slide_layout("slide:nope", "diagram") == "" and slide_layout("slide", "diagram") == ""
    assert way_to_draw("slide:icon_row", "icon") == {"kind": "icon", "template": "slide:icon_row"}
    assert way_to_draw("slide:key_points", "chart") == {"kind": "diagram", "template": "slide:key_points"}
    assert way_to_draw("diagram:flowchart", "chart") == {"kind": "diagram", "template": "flowchart"}
    assert way_to_draw("chart:slope", "diagram") == {"kind": "chart", "template": "slope"}
    assert way_to_draw("chart", "diagram") is None


def test_a_key_points_slide_is_placed_by_code() -> None:
    llm = FakeLLM()
    drawn = asyncio.run(
        BodyRoom(llm, Settings()).draw(
            {"kind": "diagram", "concept": "four habits", "template": "slide:key_points"}, body_context(), "", None
        )
    )
    assert drawn.provider == "claude-slide" and [c["task"] for c in llm.calls] == ["slide design"]
    assert "Fill the `key_points` layout" in llm.calls[0]["prompt"]


def _painting_settings(**shares: float) -> Settings:
    settings = Settings()
    for key, value in shares.items():
        setattr(settings.secondary.images, key, value)
    return settings


async def test_a_diagram_may_get_one_painted_infographic_beside_its_drawings() -> None:
    from tests.unit.test_image_briefs import DETAIL

    llm = FakeLLM()
    llm.painter = True
    room = BodyRoom(llm, _painting_settings(infographic_share=1.0))
    ctx = body_context(detail=DETAIL)
    ideas = await room.pitch(ctx, [], None)
    drawn, _ = await room.run(ideas, ctx, None)
    paints = [c for c in llm.calls if c["kind"] == "paint"]
    assert len(paints) == 1 and llm.tasks().count("diagram design") == 2
    # The brief quotes the parts and the claim as the only words, in the infographic look.
    assert '"Frame the question"' in paints[0]["prompt"] and DETAIL["claim"] in paints[0]["prompt"]
    assert "explainer infographic" in paints[0]["prompt"]
    assert drawn.provider in ("claude-diagram", "gpt-image")

    # None for a slot with an exact form, and none when the share is 0.
    for settings, context in (
        (_painting_settings(infographic_share=1.0), body_context(detail=DETAIL, form="Swimlane")),
        (_painting_settings(infographic_share=0.0), ctx),
    ):
        llm = FakeLLM()
        llm.painter = True
        room = BodyRoom(llm, settings)
        await room.run(await room.pitch(context, [], None), context, None)
        assert not [c for c in llm.calls if c["kind"] == "paint"]


async def test_icons_have_their_own_paint_share() -> None:
    llm = FakeLLM()
    llm.painter = True
    ctx = body_context(kind="icon")
    assert not await BodyRoom(llm, _painting_settings(icon_share=0.0, native_share=1.0)).paints(ctx)
    assert await BodyRoom(llm, _painting_settings(icon_share=1.0, native_share=0.0)).paints(ctx)
    assert await BodyRoom(llm, _painting_settings(icon_share=0.0, native_share=1.0)).paints(body_context(kind="illustration"))
