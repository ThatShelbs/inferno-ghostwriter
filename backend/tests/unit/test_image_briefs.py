"""What each in-body image must deliver (``images/briefs.py``), and how the room and the judge use it: the relation
picks the diagram template, candidates differ in kind and template, a code diagram is judged in its other layout too,
and a picture that misses its claim is rebuilt however polished it looks."""

from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import BaseModel

from inferno_ghostwriter.config import Settings, image_quality
from inferno_ghostwriter.demo import DRAFT, FakeLLM
from inferno_ghostwriter.images import briefs, houserules
from inferno_ghostwriter.images.body import BodyContext, BodyRoom, settle_templates, spread
from inferno_ghostwriter.images.briefs import RELATION_TEMPLATES, RELATIONS, SlotAsk
from inferno_ghostwriter.images.diagrams import TEMPLATES
from inferno_ghostwriter.images.judge import (
    CONCEPT_BAR,
    PitchScore,
    SheetScore,
    SheetVerdict,
    _pitch_total,
    judge_sheet,
    rank_pitches,
    rejudge,
    to_refine,
)
from inferno_ghostwriter.llm import LLMError
from tests.unit.test_image_room import _png

POST = "# Forecasts\n\nFirst we frame the question, then we pull the data and check every filter twice.\n\nValidation takes the longest.\n"
DETAIL = {
    "claim": "Validation takes the most time, not training.",
    "parts": ["Frame the question", "Pull the data", "Validate", "Ship"],
    "relation": "sequence",
    "anchor": "",
    "for": "A four-step loop",
}


def body_context(**changes: Any) -> BodyContext:
    base = BodyContext(
        kind="diagram",
        slot_id="img1",
        title="Pie Charts Are Lame",
        purpose="Show the four steps",
        brief="A four-step loop",
        visual_style="flat",
        brand="",
        image_guidance="",
        siblings="(none)",
        builds_on="",
        context=DRAFT[:2000],
        markdown=DRAFT,
    )
    return BodyContext(**{**base.__dict__, **changes})


# -- the brief read from the written post --------------------------------------------------------------------------


def test_a_detail_is_trimmed_and_a_made_up_anchor_or_relation_is_dropped() -> None:
    detail = briefs.clean(
        claim="  Framing   comes first. ",
        parts=["Frame", "Pull", "Frame", "", "  Check  twice "],
        relation="sequence",
        anchor="then we pull the data and check every filter twice",
        markdown=POST,
        brief="the planner's brief",
    )
    assert detail == {
        "claim": "Framing comes first.",
        "parts": ["Frame", "Pull", "Check twice"],
        "relation": "sequence",
        "anchor": "then we pull the data and check every filter twice",
        "for": "the planner's brief",
    }
    made_up = briefs.clean(claim="A point.", parts=[], relation="spiral", anchor="words that are nowhere in this post", markdown=POST)
    assert made_up["anchor"] == "" and made_up["relation"] == ""
    # Three words prove nothing, and a detail that says nothing is no detail.
    assert briefs.clean(claim="A point.", parts=[], relation="cycle", anchor="pull the data", markdown=POST)["anchor"] == ""
    assert briefs.clean(claim=" ", parts=[], relation="cycle", anchor="", markdown=POST) == {}


def test_a_detail_only_stands_while_the_brief_it_was_read_for_does() -> None:
    assert briefs.detail_for(DETAIL, "A four-step loop") == DETAIL
    assert briefs.detail_for(DETAIL, "The author rewrote this brief") == {}
    # Older images have none (a NULL column reads as None).
    assert briefs.detail_for(None, "x") == {} and briefs.detail_for({}, "") == {}


def test_the_prompt_block_names_the_claim_parts_relation_and_anchor() -> None:
    text = briefs.describe({**DETAIL, "anchor": "Validation takes the longest."}, templates=True)
    assert "Claim the picture must deliver: Validation takes the most time" in text
    assert "Frame the question; Pull the data; Validate; Ship" in text
    assert "sequence (steps or stages that happen in order)" in text
    assert "`pipeline`, `timeline`, `swimlane`" in text and '"Validation takes the longest."' in text
    assert "Diagram templates" not in briefs.describe(DETAIL) and briefs.describe({}) == "" and briefs.describe(None) == ""


def test_every_relation_maps_to_templates_that_show_it() -> None:
    assert set(RELATION_TEMPLATES) == set(RELATIONS) == set(briefs.RELATION_HINTS)
    for relation, fits in RELATION_TEMPLATES.items():
        assert fits and all(t in TEMPLATES and relation in TEMPLATES[t].fits for t in fits), relation
    # Every template can be reached from some relation, and each new template leads the relation it was built for.
    assert {t for fits in RELATION_TEMPLATES.values() for t in fits} == set(TEMPLATES)
    firsts = {relation: fits[0] for relation, fits in RELATION_TEMPLATES.items()}
    assert firsts == {
        "sequence": "pipeline",
        "hierarchy": "layer_stack",
        "comparison": "comparison_table",
        "cause": "pipeline",
        "decision": "decision_tree",
        "cycle": "cycle",
        "tradeoff": "matrix_2x2",
        "composition": "hub_spoke",
        "quantity": "radial_bars",
        "breakdown": "treemap",
        "flow": "sankey",
        "system": "architecture",
        "interaction": "sequence_diagram",
    }
    assert briefs.templates_for({"relation": "decision"}) == ("decision_tree", "matrix_2x2", "flowchart")
    # The system drawings come after the templates each relation already led with.
    assert RELATION_TEMPLATES["sequence"][:3] == ("pipeline", "timeline", "swimlane") and "flowchart" in RELATION_TEMPLATES["cycle"]
    assert RELATION_TEMPLATES["system"][:3] == ("architecture", "hub_spoke", "layer_stack")
    assert RELATION_TEMPLATES["interaction"][:2] == ("sequence_diagram", "swimlane")
    assert briefs.templates_for({"relation": ""}) == () and briefs.templates_for(None) == ()


async def test_one_call_reads_every_body_slot_and_a_failure_is_harmless() -> None:
    slots = [
        SlotAsk("hero", "hero", "Open", "A metaphor", "ctx"),
        SlotAsk("img1", "diagram", "Show the steps", "A flow", "ctx"),
        SlotAsk("img2", "chart", "Show the gap", "Bars", "ctx"),
        SlotAsk("img3", "hands_on_viz", "Run the code", "A plot", "ctx"),
    ]
    llm = FakeLLM()
    details = await briefs.refresh(llm, Settings(), title="Forecasts", markdown=POST, slots=slots)
    # Only images the body room draws: the opener, the meme and code-run charts have their own rooms.
    assert set(details) == {"img1", "img2"} and llm.tasks() == ["image briefs"]
    assert details["img1"]["relation"] == "sequence" and details["img2"]["relation"] == "quantity"
    assert details["img1"]["for"] == "A flow" and details["img1"]["claim"] and details["img1"]["parts"]
    call = llm.calls[0]
    assert call["effort"] == Settings().effort_image_briefs == "low"
    assert "### `img1` (diagram)" in call["prompt"] and "`hero`" not in call["prompt"]
    # The post rides in the cached system block, not in the prompt.
    assert POST.strip() not in call["prompt"] and any("Validation takes the longest" in b.text for b in call["system"])

    class Down(FakeLLM):
        async def structured(self, **kwargs: Any) -> Any:
            raise LLMError("down")

    assert await briefs.refresh(Down(), Settings(), title="t", markdown=POST, slots=slots) == {}
    # Nothing to read: no call at all.
    assert await briefs.refresh(llm, Settings(), title="t", markdown=POST, slots=slots[:1]) == {} and len(llm.calls) == 1


# -- the room ------------------------------------------------------------------------------------------------------


def test_the_relation_picks_the_template_for_a_diagram_idea_without_one() -> None:
    concepts: list[dict[str, Any]] = [
        {"kind": "diagram", "template": "pipeline"},
        {"kind": "diagram", "template": ""},
        {"kind": "diagram", "template": "spiral"},  # not a template: treated as none
        {"kind": "chart", "template": ""},
        {"kind": "diagram", "template": ""},
        {"kind": "diagram", "template": ""},
    ]
    settle_templates(concepts, {"relation": "sequence"})
    # Each takes the next template built for a sequence that no other idea uses; with none left it is designed as a
    # slide (a chart keeps its own way).
    assert [c["template"] for c in concepts] == ["pipeline", "timeline", "swimlane", "", "flowchart", "slide"]
    loose: list[dict[str, Any]] = [{"kind": "diagram", "template": "spiral"}, {"kind": "diagram", "template": "venn"}]
    settle_templates(loose, {})
    assert [c["template"] for c in loose] == ["slide", "venn"]
    # In Freeform the freehand drawing stays.
    with houserules.using(freeform=True):
        free: list[dict[str, Any]] = [{"kind": "diagram", "template": ""}]
        settle_templates(free, {})
    assert free[0]["template"] == ""


def test_candidates_are_spread_across_kinds_and_templates() -> None:
    concepts = [
        {"kind": "diagram", "template": "pipeline"},
        {"kind": "diagram", "template": "pipeline"},
        {"kind": "chart", "template": ""},
        {"kind": "diagram", "template": "timeline"},
    ]
    assert spread(concepts, [0, 1, 2, 3], 2) == [0, 2]
    assert spread(concepts, [0, 1, 2, 3], 3) == [0, 2, 3]
    # A second of the same only when nothing different is left; never more than asked or than there are.
    assert spread(concepts, [0, 1], 2) == [0, 1] and spread(concepts, [0, 1, 2, 3], 4) == [0, 2, 3, 1]
    assert spread(concepts, [], 2) == [] and spread(concepts, [1], 3) == [1]


async def test_the_room_is_told_the_claim_and_draws_different_structures() -> None:
    llm = FakeLLM()
    room = BodyRoom(llm, Settings())
    ctx = body_context(detail=DETAIL)
    ideas = await room.pitch(ctx, [], None)
    assert [c["template"] for c in ideas["concepts"]] == ["pipeline", "timeline", "swimlane", "flowchart"]
    pitch, ranking = llm.calls[0], llm.calls[1]
    assert "Claim the picture must deliver: Validation takes the most time" in pitch["prompt"]
    assert "Diagram templates built for that relation: `pipeline`, `timeline`, `swimlane`" in pitch["prompt"]
    assert ranking["task"] == "image pitch judge" and DETAIL["claim"] in ranking["prompt"]

    drawn, index = await room.run(ideas, ctx, None)
    # Two different templates are filled (one call each, as before), and each is also judged in its other layout,
    # which code draws from the same fill with no call.
    assert llm.tasks().count("diagram design") == 2 and "diagram image design" not in llm.tasks()
    fills = [c for c in llm.calls if c["task"] == "diagram design"]
    assert "Fill the `pipeline` diagram" in fills[0]["prompt"] and "Fill the `timeline` diagram" in fills[1]["prompt"]
    assert all(DETAIL["claim"] in c["prompt"] for c in fills)
    sheet = next(c for c in llm.calls if c["task"] == "image sheet judge")
    assert sheet["images"] == 4 and "Laid out as: Pipeline, as a list" in sheet["prompt"]
    assert DETAIL["claim"] in sheet["prompt"] and "`concept_fit` 1-10" in sheet["prompt"]
    assert llm.tasks().count("image sheet judge") == 1 and "image refine judge" not in llm.tasks()
    assert index == 0 and ideas["tried"] == [0, 1] and ideas["concepts"][0]["concept_fit"] == 8
    assert [f.layout for f in drawn.finalists] == ["Pipeline, in a row", "Pipeline, as a list", "Timeline, on a line"]
    assert "(Pipeline, as a list)" in drawn.finalists[1].label
    assert json.loads(drawn.finalists[1].spec)["layout"] == "list" and drawn.finalists[1].height > drawn.finalists[0].height


async def test_a_slot_drawn_straight_from_its_brief_uses_the_relations_template() -> None:
    llm = FakeLLM()
    room = BodyRoom(llm, Settings())
    cycle = {**DETAIL, "relation": "cycle"}
    drawn = await room.draw(None, body_context(detail=cycle), "", None)
    assert drawn.provider == "claude-diagram" and json.loads(drawn.spec)["template"] == "cycle"
    assert "A four-step loop" in llm.calls[0]["prompt"] and llm.tasks() == ["diagram design"]
    # Without a relation (an older image), or in a shape the templates do not have, it is designed as a slide.
    plain = await room.draw(None, body_context(), "", None)
    square = await room.draw(None, body_context(detail=cycle, aspect="1:1"), "", None)
    assert plain.provider == square.provider == "claude-slide"
    assert json.loads(square.spec)["canvas"] == "1:1" and (square.width, square.height) == (1200, 1200)
    assert "Claim the picture must deliver" in llm.calls[-1]["prompt"] and "Claim the picture" not in llm.calls[-2]["prompt"]


class MissesThePoint(FakeLLM):
    """The picture judge loves how the first picture looks (10) but says none delivers the claim (6)."""

    fit = 6

    async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
        if schema is SheetVerdict:
            self.calls.append({"kind": "structured", "task": task, "prompt": kwargs["prompt"], "images": len(kwargs.get("images") or [])})
            count = len(kwargs.get("images") or [])
            after = task == "image refine judge"
            return SheetVerdict(
                scores=[
                    SheetScore(
                        candidate=i,
                        reads_as=f"picture {i}",
                        score=10 if i == 0 or after else 8,
                        concept_fit=9 if after and i == 1 else self.fit,
                        fix="Highlight validation, not training.",
                    )
                    for i in range(count)
                ],
                why="It looks the best.",
            )
        return await super().structured(task=task, schema=schema, **kwargs)


@pytest.mark.usefixtures("judge_in_order")
async def test_a_polished_winner_that_misses_its_claim_is_rebuilt_with_the_fix() -> None:
    llm = MissesThePoint()
    room = BodyRoom(llm, Settings())
    ctx = body_context(detail=DETAIL)
    ideas = await room.pitch(ctx, [], None)
    drawn, _ = await room.run(ideas, ctx, None)
    # 10 for looks and 6 for the claim is 8.4: over the lean refine bar (8.0), so only the concept rule rebuilds it,
    # refilled in its own template with the judge's fix.
    assert llm.tasks().count("diagram design") == 3 and llm.tasks().count("image refine judge") == 1
    refill = [c for c in llm.calls if c["task"] == "diagram design"][-1]
    assert "Fill the `pipeline` diagram" in refill["prompt"] and "Highlight validation, not training." in refill["prompt"]
    # The second look said the rebuilt picture delivers the claim: it ships, with its own score.
    assert drawn.score == 9.6 and ideas["concepts"][0]["concept_fit"] == 9 and drawn.layout == "Pipeline, in a row"


# -- the judge -----------------------------------------------------------------------------------------------------


def _verdict(*rows: tuple[int, int]) -> SheetVerdict:
    return SheetVerdict(
        scores=[
            SheetScore(candidate=i, reads_as=f"picture {i}", score=score, concept_fit=fit, fix="Say the point")
            for i, (score, fit) in enumerate(rows)
        ],
        why="w",
    )


class Fixed(FakeLLM):
    def __init__(self, verdict: SheetVerdict) -> None:
        super().__init__()
        self.verdict = verdict

    async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
        if schema is SheetVerdict:
            self.calls.append({"kind": "structured", "task": task, "prompt": kwargs["prompt"]})
            return self.verdict
        return await super().structured(task=task, schema=schema, **kwargs)


@pytest.mark.usefixtures("judge_in_order")
async def test_concept_fit_is_forty_percent_for_pictures_that_teach() -> None:
    pngs = [_png("red"), _png("blue"), _png("green")]
    llm = Fixed(_verdict((9, 4), (7, 9), (9, 4)))
    names = ["a", "b", "c"]
    sheet = await judge_sheet(
        llm, Settings(), context="c", candidates=names, pngs=pngs, kinds=["diagram", "chart", "icon"], claim="Validation takes longest."
    )
    assert sheet is not None
    # The pretty diagram that misses its claim (9, 4) loses to the plainer chart that makes it (7, 9); an icon is not
    # a teaching picture, so its score stands and it is never rebuilt for missing a claim.
    assert [round(s, 2) for s in sheet.scores] == [7.0, 7.8, 9.0] and sheet.concept_fit == [4, 9, 0]
    assert sheet.order() == [2, 1, 0] and sheet.fit(1) == 9 and sheet.fit(7) == 0
    prompt = llm.calls[-1]["prompt"]
    assert "Validation takes longest." in prompt and f"below {CONCEPT_BAR}" in prompt and "right structure" in prompt

    # No claim, no blend: the judge is told to leave the field alone and whatever it returns is ignored.
    plain = await judge_sheet(llm, Settings(), context="c", candidates=names, pngs=pngs, kinds=["diagram", "chart", "icon"])
    assert plain is not None and plain.scores == [9.0, 7.0, 9.0] and plain.concept_fit == [0, 0, 0]
    assert "Leave `concept_fit` at 0." in llm.calls[-1]["prompt"]


def test_an_older_stored_score_without_concept_fit_still_loads() -> None:
    old = SheetScore.model_validate({"candidate": 0, "reads_as": "a loop", "score": 7, "fidelity": 0, "fix": ""})
    assert old.concept_fit == 0
    verdict = SheetVerdict.model_validate({"scores": [{"candidate": 0, "reads_as": "a loop", "score": 7}], "why": "w"})
    assert verdict.scores[0].concept_fit == 0 and verdict.scores[0].text_ok


async def test_a_judge_that_leaves_concept_fit_out_changes_nothing() -> None:
    llm = Fixed(SheetVerdict.model_validate({"scores": [{"candidate": 0, "reads_as": "a loop", "score": 7}], "why": "w"}))
    sheet = await judge_sheet(llm, Settings(), context="c", candidates=["a"], pngs=[_png("red")], kinds=["diagram"], claim="A point.")
    assert sheet is not None and sheet.scores == [7.0] and sheet.concept_fit == [0]
    assert to_refine(sheet.scores, sheet.order(), Settings(), sheet.concept_fit) == [0]  # 7.0 is under the lean bar anyway


def test_a_winner_below_the_concept_bar_is_always_refined() -> None:
    lean = Settings()
    # Lean refines a winner under 8.0. A 9.2 that delivers its claim ships as built; one that does not is rebuilt.
    assert to_refine([9.2, 6.0], [0, 1], lean) == [] and to_refine([9.2, 6.0], [0, 1], lean, [8, 3]) == []
    assert to_refine([9.2, 6.0], [0, 1], lean, [CONCEPT_BAR - 1, 9]) == [0]
    assert to_refine([9.2, 6.0], [0, 1], lean, [CONCEPT_BAR, 9]) == []
    # Unscored (0: no claim was given, or an older judge) is not a miss; only the winner is forced, and never twice.
    assert to_refine([9.2, 6.0], [0, 1], lean, [0, 2]) == [] and to_refine([7.0, 6.0], [0, 1], lean, [3, 3]) == [0]
    assert to_refine([9.2], [0], lean, []) == [] and to_refine([], [], lean, []) == []
    with image_quality("max"):
        # Max already refines the top three under its bar; a high-scoring winner that misses its claim joins them first.
        assert to_refine([11.5, 6.0, 5.0], [0, 1, 2], lean, [5, 9, 9]) == [0, 1, 2]


def test_diagram_and_chart_pitches_are_ranked_on_fit_and_clarity() -> None:
    right = PitchScore(candidate=0, story_fit=9, clarity=9, surprise=2, note="n")
    fresh = PitchScore(candidate=1, story_fit=6, clarity=6, surprise=10, note="n")
    assert round(_pitch_total(right, "diagram"), 2) == 8.3 and round(_pitch_total(fresh, "diagram"), 2) == 6.4
    assert _pitch_total(right, "chart") == _pitch_total(right, "diagram")
    # Everything else keeps the old weights (0.4 / 0.35 / 0.25), where surprise counts for more.
    assert round(_pitch_total(right, "illustration"), 2) == round(_pitch_total(right), 2) == 7.25
    assert round(_pitch_total(fresh, "meme"), 2) == 7.0


@pytest.mark.usefixtures("judge_in_order")
async def test_the_pitch_judge_weights_each_pitch_by_its_kind() -> None:
    class Split(FakeLLM):
        async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
            self.calls.append({"kind": "structured", "task": task, "prompt": kwargs["prompt"]})
            return schema.model_validate(
                {
                    "scores": [
                        {"candidate": 0, "story_fit": 6, "clarity": 6, "surprise": 10, "note": "fresh"},
                        {"candidate": 1, "story_fit": 9, "clarity": 8, "surprise": 1, "note": "right"},
                    ]
                }
            )

    llm = Split()
    as_diagrams = await rank_pitches(llm, Settings(), context="c", candidates=["a", "b"], kinds=["diagram", "diagram"], claim="A point.")
    as_art = await rank_pitches(llm, Settings(), context="c", candidates=["a", "b"])
    assert as_diagrams is not None and as_art is not None
    assert as_diagrams.order() == [1, 0] and as_art.order() == [0, 1]
    assert "A point." in llm.calls[0]["prompt"] and "claim this picture must deliver" not in llm.calls[1]["prompt"]


@pytest.mark.usefixtures("judge_in_order")
async def test_the_second_look_scores_the_claim_too() -> None:
    llm = Fixed(_verdict((8, 5), (8, 9)))
    second = await rejudge(
        llm,
        Settings(),
        context="c",
        candidate="A loop",
        fix="Say the point",
        before=_png("red"),
        after=_png("blue"),
        kind="diagram",
        claim="P.",
    )
    assert second is not None and second.keep_after and second.concept_fit == 9 and second.score == 8.4
