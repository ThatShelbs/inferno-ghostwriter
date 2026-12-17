"""Visual roundups ("Top 10 data visualizations") and the exact form an image must take."""

from __future__ import annotations

import pytest

from inferno_ghostwriter.db import Persona
from inferno_ghostwriter.images import briefs
from inferno_ghostwriter.images.body import as_slide, form_template, settle_templates
from inferno_ghostwriter.writer import roundup
from inferno_ghostwriter.writer.dials import Dials, hands_on_decision, resolve
from inferno_ghostwriter.writer.handson_slots import settle_slots
from inferno_ghostwriter.writer.pipeline import normalize_slots
from inferno_ghostwriter.writer.schemas import ImageSlot


@pytest.mark.parametrize(
    ("brief", "count", "subject"),
    [
        ("Top 10 data visualizations every analyst should know", 10, "charts"),
        ("10 bar chart types and when to use them", 10, "charts"),
        ("5 ways to plot a distribution in Python", 5, "charts"),
        ("Seven diagrams every ML engineer should draw", 7, "diagrams"),
        ("Twelve charts that changed how I report", 12, "charts"),
    ],
)
def test_detects_a_roundup_from_a_number_and_a_visual(brief: str, count: int, subject: str) -> None:
    found = roundup.detect(brief)
    assert found is not None and found.count == count and found.subject == subject


@pytest.mark.parametrize(
    "brief",
    [
        "A post about churn models",
        "I spent 3 years building dashboards at a bank",
        "Why 3 percent of charts lie",
        "2 charts that matter",  # fewer than three examples is not a roundup
        "Top 50 visualizations of all time",  # more than fit in a post
    ],
)
def test_ignores_briefs_that_are_not_roundups(brief: str) -> None:
    assert roundup.detect(brief) is None


def test_a_listed_outline_names_the_examples() -> None:
    brief = (
        "Outline:\n- Lollipop chart: lighter than bars\n- Dumbbell chart - before vs after\n- Slope chart\n"
        "- Waterfall: what moved the total"
    )
    found = roundup.detect(brief)
    assert found is not None
    assert found.items == ("Lollipop chart", "Dumbbell chart", "Slope chart", "Waterfall") and found.count == 4


def test_image_count_has_room_for_every_example_and_the_ends() -> None:
    ten = roundup.Roundup(10, "charts")
    assert roundup.image_count(5, ten) == 12
    assert roundup.image_count(14, ten) == 14  # never fewer than the cadence gives
    assert roundup.image_count(5, roundup.Roundup(20, "charts")) == 22  # the image cap
    assert roundup.image_count(5, None) == 5
    assert "10 example charts" in roundup.reason(ten, 12)


def test_the_planner_can_raise_the_count_but_never_over_the_authors_choice() -> None:
    names = [f"Chart {i}" for i in range(11)]
    assert roundup.count_for_plan(12, names, chosen=False) == 13
    assert roundup.count_for_plan(6, names, chosen=True) == 6
    assert roundup.count_for_plan(8, [], chosen=False) == 8


def test_resolve_raises_the_automatic_count_and_says_why() -> None:
    auto = resolve(Dials(target_words=1500), Persona(name="Me"), "Top 10 data visualizations for analysts", default_revisions=1)
    assert auto.image_count == 12 and auto.visual_examples == 10 and not auto.image_count_chosen
    assert "10 example charts" in auto.image_count_reason
    chosen = resolve(Dials(image_count=4), Persona(name="Me"), "Top 10 data visualizations for analysts", default_revisions=1)
    assert chosen.image_count == 4 and chosen.image_count_chosen and not chosen.image_count_reason
    # The persona's usual count is a default, not this post's choice: a roundup still gets its room.
    persona = resolve(Dials(), Persona(name="Me", default_image_count=5), "10 bar chart types", default_revisions=1)
    assert persona.image_count == 12
    plain = resolve(Dials(target_words=1500), Persona(name="Me"), "Why our churn model drifted", default_revisions=1)
    assert plain.visual_examples == 0 and not plain.image_count_reason


def test_a_chart_roundup_draws_real_data_when_code_may_run() -> None:
    level, reason, blocked = hands_on_decision(
        "auto", "listicle", "Data Visualization", "x", code_runs=True, include_code="auto", chart_roundup=True
    )
    assert level == "lots" and "roundup" in reason and not blocked
    level, _, blocked = hands_on_decision(
        "auto", "listicle", "Data Visualization", "x", code_runs=False, include_code="auto", chart_roundup=True
    )
    assert level == "none" and blocked  # illustrative charts until "Run example code" is on
    assert hands_on_decision("auto", "listicle", "", "x", code_runs=True, include_code="no", chart_roundup=True)[0] == "none"


def _slot(slot_id: str, form: str = "") -> ImageSlot:
    return ImageSlot(slot_id=slot_id, kind="chart", section_index=0, purpose="p", brief="b", form=form)


def test_trimming_keeps_every_exact_form_slot() -> None:
    slots = [_slot("a"), _slot("b", "Lollipop chart"), _slot("c"), _slot("d", "Slope chart"), _slot("e")]
    kept = normalize_slots(slots, 4, 3)
    assert [s.form for s in kept[1:-1]] == ["Lollipop chart", "Slope chart"]


def test_hands_on_backstop_adds_a_picture_for_every_roundup_example() -> None:
    blocks = "\n\n".join(
        f"## Chart {i}\n\n```python\nimport matplotlib.pyplot as plt\nplt.plot([1, {i}])\nplt.show()\n```" for i in range(10)
    )
    hero = ImageSlot(slot_id="hero", kind="hero", section_index=-1, purpose="p", brief="b")
    meme = ImageSlot(slot_id="meme", kind="meme", section_index=9, purpose="p", brief="b")
    _, few = settle_slots(blocks, [hero, meme], "lots")
    _, all_ten = settle_slots(blocks, [hero, meme], "lots", extra=10)
    assert len(few) == 2 + 8 and len(all_ten) == 2 + 10


def test_briefs_keep_the_form_the_text_names() -> None:
    detail = briefs.clean(claim="", parts=[], relation="", anchor="", markdown="x", brief="b", form="  Sankey   diagram ")
    assert detail == {"form": "Sankey diagram", "for": "b"}
    assert briefs.detail_for(detail, "b") == detail
    assert briefs.form_of("Lollipop chart", {"form": "Bar chart"}) == "Lollipop chart"  # the planned form wins
    assert briefs.form_of("", {"form": "Bar chart"}) == "Bar chart"
    assert "Lollipop chart" in briefs.form_line("Lollipop chart") and briefs.form_line("") == ""


def test_an_exact_form_picks_its_template_or_none() -> None:
    assert form_template("Decision tree") == "decision_tree"
    assert form_template("a Venn diagram") == "venn"
    assert form_template("Sankey diagram") == "sankey"
    assert form_template("Chord diagram") == ""
    ideas = [{"kind": "diagram", "template": "pipeline"}, {"kind": "diagram", "template": ""}]
    settle_templates(ideas, {"relation": "sequence"}, "Decision tree")
    assert [i["template"] for i in ideas] == ["decision_tree", "decision_tree"]
    free = [{"kind": "diagram", "template": "pipeline"}]
    settle_templates(free, {"relation": "sequence"}, "Chord diagram")
    assert free[0]["template"] == ""
    # A form no template draws is drawn as that form, never turned into a slide.
    assert not as_slide("diagram", "", form="Chord diagram") and as_slide("diagram", "")


def test_the_showcase_demo_plans_a_roundup_too() -> None:
    from inferno_ghostwriter.demo import _structured_payload

    prompt = "This post walks through about 4 example charts (the brief lists: Lollipop chart; Slope chart)"
    plan = _structured_payload("ArticlePlan", prompt, is_showcase=True)
    assert len(plan["sections"]) == 4 and plan["visual_examples"][:2] == ["Lollipop chart", "Slope chart"]
