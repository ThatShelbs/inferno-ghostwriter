"""Who makes a body image: a code or prompt card from the post's own block, a chart recipe for an exact form, Python
chart code only while example code may run, and a slide layout placed by code."""

from __future__ import annotations

import asyncio
import json
from typing import Any

import pytest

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


class _WeakJudge(FakeLLM):
    """Scores every first-round picture 3 and prefers the second picture in a before/after look."""

    async def structured(self, **kwargs: Any) -> Any:
        made = await super().structured(**kwargs)
        if kwargs["task"] == "image sheet judge":
            for s in made.scores:
                s.score, s.concept_fit, s.teaches = 3, 3, 3
        if kwargs["task"] == "image refine judge":
            for s in made.scores:
                s.score = 9 if s.candidate == 1 else 2
        return made


@pytest.mark.usefixtures("judge_in_order")
async def test_a_weak_winner_is_swapped_for_a_different_kind_of_picture_once() -> None:
    from tests.unit.test_image_briefs import DETAIL

    llm = _WeakJudge()
    room = BodyRoom(llm, Settings())
    ctx = body_context(detail=DETAIL)
    ideas = await room.pitch(ctx, [], None)
    drawn_shapes = [(c["kind"], c["template"]) for c in ideas["concepts"]]
    drawn, index = await room.run(ideas, ctx, None)
    # The two drawn first are kept as finalists behind the swap, which is a shape not drawn before.
    assert drawn.score > 8 and drawn_shapes[index] not in drawn_shapes[:2]
    # One more design and one before/after look (the demo judge asks for no fix, so nothing was refined first).
    assert llm.tasks().count("diagram design") == 3 and llm.tasks().count("image refine judge") == 1

    # A strong winner is never swapped (the usual budget holds).
    llm2 = FakeLLM()
    room2 = BodyRoom(llm2, Settings())
    await room2.run(await room2.pitch(ctx, [], None), ctx, None)
    assert llm2.tasks().count("diagram design") == 2


async def test_the_authors_priorities_can_rule_a_maker_out() -> None:
    from inferno_ghostwriter.images import priorities

    ids = {t.id for t in priorities.catalog()}
    assert {"shape:diagram", "shape:diagram:flowchart", "shape:slide:key_points", "maker:paint", "maker:python"} <= ids
    llm = FakeLLM()
    llm.painter = True
    room = BodyRoom(llm, _painting_settings(native_share=1.0, icon_share=1.0))
    assert await room.paints(body_context(kind="illustration"))
    assert not await room.paints(body_context(kind="illustration", makers_avoided=("paint",)))
    # Without recipes, a chart that named one is designed freely.
    drawn = await BodyRoom(FakeLLM(), Settings()).draw(
        {"kind": "chart", "concept": "c", "template": "slope"}, body_context(kind="chart", makers_avoided=("recipe",)), "", None
    )
    assert drawn.provider == "vega-lite" and charts.recipe_of(drawn.spec) is None


class _BadSpelling(FakeLLM):
    """The judge finds wrong lettering in the first ``bad`` pictures it reads."""

    def __init__(self, bad: int) -> None:
        super().__init__()
        self.painter, self.bad = True, bad

    async def structured(self, **kwargs: Any) -> Any:
        made = await super().structured(**kwargs)
        if kwargs["task"] == "image sheet judge" and self.bad:
            self.bad -= 1
            for s in made.scores:
                s.text_ok = False
        return made


FLOW_IDEA = {"kind": "diagram", "concept": "a loop of four checks", "template": "pipeline"}


def _paints(llm: FakeLLM) -> list[dict[str, Any]]:
    return [c for c in llm.calls if c["kind"] == "paint"]


async def test_a_diagram_is_painted_when_the_author_asks_and_its_words_are_checked() -> None:
    from inferno_ghostwriter.images.body import OnShow
    from inferno_ghostwriter.llm.router import image_model

    # Without the ask a redrawn diagram is a drawing, whatever the infographic share.
    llm = _BadSpelling(0)
    room = BodyRoom(llm, _painting_settings(infographic_share=1.0))
    assert (await room.draw_one(FLOW_IDEA, body_context(), "", None)).provider == "claude-diagram" and not _paints(llm)

    # Asked for, the diagram on show is attached and its words are quoted; right words need one look.
    ctx = body_context(on_show=OnShow(b"png", ("Pull data", "Validate"), "bolder"))
    with image_model("codex", "paint"):
        drawn = await room.draw_one(FLOW_IDEA, ctx, "code-only note", None)
    assert drawn.provider == "gpt-image" and drawn.score is not None
    (sent,) = _paints(llm)
    assert sent["images"] == 1 and '"Pull data"; "Validate"' in sent["prompt"]
    assert "bolder" in sent["prompt"] and "code-only note" not in sent["prompt"]

    # A misspelled one is painted again once.
    llm = _BadSpelling(1)
    with image_model("codex", "paint"):
        drawn = await BodyRoom(llm, Settings()).draw_one(FLOW_IDEA, body_context(), "", None)
    assert drawn.provider == "gpt-image" and len(_paints(llm)) == 2 and "Correct the lettering" in _paints(llm)[1]["prompt"]


async def test_a_painted_diagram_that_stays_misspelled_gives_way_to_the_drawing() -> None:
    from inferno_ghostwriter.images import raster
    from inferno_ghostwriter.llm.router import image_model

    llm = _BadSpelling(2)
    with image_model("codex", "paint"), raster.paint_misses() as misses:
        drawn = await BodyRoom(llm, Settings()).draw_one(FLOW_IDEA, body_context(), "", None)
    assert drawn.provider == "claude-diagram" and [d.provider for d in drawn.finalists] == ["claude-diagram", "gpt-image"]
    assert misses and "misspelled" in misses[0]


async def test_a_new_round_asked_to_be_painted_paints_only_ideas_without_numbers() -> None:
    from inferno_ghostwriter.llm.router import image_model

    llm = _BadSpelling(0)
    room = BodyRoom(llm, Settings())
    with image_model("codex", "paint"):
        ideas = await room.pitch(body_context(), [], None)
        assert "painted by an image model (GPT) as an explainer infographic" in llm.calls[0]["prompt"]
        ideas["concepts"] = [{**FLOW_IDEA, "template": t} for t in ("treemap", "pipeline", "sankey", "cycle")]
        drawn, index = await room.run(ideas, body_context(), None)
        assert drawn.provider == "gpt-image" and index in (1, 3) and len(_paints(llm)) == 2
        # Nothing with numbers, no chart and nothing built on another image is ever painted.
        for ctx, idea in (
            (body_context(), {**FLOW_IDEA, "template": "sankey"}),
            (body_context(), {**FLOW_IDEA, "kind": "chart"}),
            (body_context(builds_on="img0"), FLOW_IDEA),
            (body_context(kind="chart"), FLOW_IDEA),
        ):
            assert not await room.paints_on_request(ctx, idea)


def test_why_an_image_cannot_be_painted_and_which_words_it_shows() -> None:
    from inferno_ghostwriter.db import ProjectImage
    from inferno_ghostwriter.images import paint_rules

    def row(kind: str, provider: str = "", spec: Any = None, **more: Any) -> ProjectImage:
        return ProjectImage(project_id=1, slot_id="img1", kind=kind, provider=provider, spec=json.dumps(spec or {}), **more)

    funnel = {"template": "funnel", "stages": [{"label": "Visits", "value": 90}]}
    slide = {"canvas": "16:9", "elements": [{"id": "a", "type": "text", "text": "One idea", "role": "headline"}]}
    assert "Charts" in paint_rules.refusal(row("chart")) and paint_rules.refusal(row("screenshot"))
    assert paint_rules.refusal(row("diagram", "claude-diagram", funnel)) == paint_rules.NUMBERS
    assert paint_rules.slot_refusal(row("diagram", "claude-diagram", funnel)) == ""  # another idea may be painted
    assert paint_rules.refusal(row("diagram", "claude-diagram", {**funnel, "stages": [{"label": "Visits"}]})) == ""
    assert paint_rules.refusal(row("diagram", "claude-slide", slide)) == ""
    bar = {**slide, "elements": [{"id": "b", "type": "bar", "text": "42%"}]}
    assert paint_rules.refusal(row("diagram", "claude-slide", bar)) == paint_rules.NUMBERS
    assert paint_rules.refusal(row("diagram", builds_on="img0")) == paint_rules.BUILDS_ON
    assert paint_rules.refusal(row("diagram", "vega-lite")) == paint_rules.KIND_REASONS["chart"]
    assert paint_rules.refusal(row("illustration")) == "" == paint_rules.refusal(row("hero"))

    flow = {
        "template": "flowchart", "title": "Ship it", "alt": "not shown", "highlight": "n1",
        "nodes": [{"id": "n1", "label": "Tests  pass?", "shape": "decision", "icon": "check"}],
        "edges": [{"from_id": "n1", "to_id": "n2", "label": "yes"}],
    }  # fmt: skip
    assert paint_rules.words_of("claude-diagram", json.dumps(flow)) == ("Ship it", "Tests pass?", "yes")
    assert paint_rules.words_of("claude-slide", json.dumps(slide)) == ("One idea",)
