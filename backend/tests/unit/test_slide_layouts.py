"""Named slide layouts: Claude fills the words, code places the boxes, and the result is an ordinary slide spec."""

from __future__ import annotations

import io
import re
from typing import Any

import pytest
from PIL import Image

from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images import slides
from inferno_ghostwriter.images.palettes import scheme
from inferno_ghostwriter.images.slides import archetypes
from inferno_ghostwriter.images.slides.archetypes import LAYOUTS, SlideFillDesign, parse_fill, to_spec
from inferno_ghostwriter.images.slides.samples import LAYOUT_SAMPLES, kind_of
from inferno_ghostwriter.images.slides.slop import MARGIN, MAX_TEXTS, SIZED_LAYOUTS, words
from inferno_ghostwriter.images.slides.spec import SlideSpec, size_of
from inferno_ghostwriter.prompts import raw

LIGHT, DARK = scheme("inferno", "white"), scheme("viridis", "near_black")
CASES = [(name, canvas) for name in LAYOUT_SAMPLES for canvas in LAYOUTS[name].canvases]


def by_id(spec: SlideSpec) -> dict[str, Any]:
    return {e.id: e for e in spec.elements}


def texts(spec: SlideSpec) -> list[Any]:
    return [e for e in spec.elements if e.text.strip()]


def boxes_problems(found: list[str]) -> list[str]:
    return [line for line in found if "overlap" in line or "close to the edge" in line or "shrink" in line]


# -- every layout on every canvas it takes -------------------------------------------------------------------------------


def test_there_is_one_sample_per_layout_and_one_layout_per_placer() -> None:
    assert set(LAYOUT_SAMPLES) == set(LAYOUTS) == set(archetypes._PLACERS)
    assert set(LAYOUTS) >= SIZED_LAYOUTS


@pytest.mark.parametrize(("name", "canvas"), CASES)
def test_every_layout_places_a_clean_slide_on_every_canvas(name: str, canvas: str) -> None:
    spec = to_spec(LAYOUT_SAMPLES[name], canvas)
    assert spec.canvas == canvas
    cleaned, removed = slides.clean(spec)
    assert removed == []
    width, height = size_of(spec)
    margin = MARGIN * min(width, height)
    for e in spec.elements:
        if e.type != "connector":
            assert margin <= e.x and e.x + e.w <= width - margin, e.id
            assert margin <= e.y and e.y + e.h <= height - margin, e.id
    for sch in (LIGHT, DARK):
        laid = slides.layout(cleaned, sch)
        png, w, h = laid.png()
        assert (w, h) == (width, height) and Image.open(io.BytesIO(png)).size == (w, h)
    laid = slides.layout(cleaned, LIGHT)
    assert slides.problems(cleaned, laid, kind=kind_of(name), archetype=name) == []
    assert sum(e.focus for e in spec.elements) in (1, 2)
    assert len(texts(spec)) <= MAX_TEXTS


@pytest.mark.parametrize("name", list(LAYOUT_SAMPLES))
def test_placement_is_pure(name: str) -> None:
    assert to_spec(LAYOUT_SAMPLES[name]) == to_spec(parse_fill(LAYOUT_SAMPLES[name]))


@pytest.mark.parametrize("name", list(LAYOUT_SAMPLES))
def test_every_layout_builds_a_powerpoint_file(name: str) -> None:
    from pptx import Presentation

    spec = to_spec(LAYOUT_SAMPLES[name])
    deck = Presentation(io.BytesIO(slides.slide_pptx(slides.layout(spec, LIGHT))))
    assert len(deck.slides) == 1
    written = " ".join(s.text_frame.text for s in deck.slides[0].shapes if s.has_text_frame)
    for e in texts(spec):
        if e.type != "connector":
            assert e.text.split()[0] in written


def test_a_canvas_a_layout_does_not_take_falls_back_to_its_own() -> None:
    assert to_spec(LAYOUT_SAMPLES["key_points"], "banner").canvas == "16:9"
    assert to_spec(LAYOUT_SAMPLES["icon_row"]).canvas == "banner"
    assert to_spec(LAYOUT_SAMPLES["icon_row"], "4:5").canvas == "4:5"


# -- the focus is bigger than its peers ----------------------------------------------------------------------------------


def _area(e: Any) -> float:
    return e.w * e.h


@pytest.mark.parametrize(("name", "canvas"), CASES)
def test_the_focus_is_the_largest_of_its_peers(name: str, canvas: str) -> None:
    spec = to_spec(LAYOUT_SAMPLES[name], canvas)
    els = by_id(spec)
    sizes = slides.layout(spec, LIGHT).text_sizes()
    if name in ("key_points", "icon_row", "roadmap"):
        prefix = {"key_points": "p", "icon_row": "item", "roadmap": "step"}[name]
        suffix = {"key_points": "_icon", "icon_row": "_icon", "roadmap": ""}[name]
        peers = [e for i, e in els.items() if re.fullmatch(rf"{prefix}\d{suffix}", i)]
        if name == "key_points":  # the featured point's icon sits in the strong card
            card = next(e for e in spec.elements if e.id.endswith("_card"))
            assert card.focus and card.fill == "accent"
            focus = els[card.id.replace("_card", "_icon")]
        else:
            focus = next(e for e in peers if e.focus)
        assert len(peers) >= 3 or name == "icon_row"
        assert all(_area(focus) > _area(e) for e in peers if e is not focus)
        labels = {i: s for i, s in sizes.items() if i.endswith("_label")}
        focus_label = focus.id.replace("_icon", "") + "_label"
        assert all(labels[focus_label] > s for i, s in labels.items() if i != focus_label)
    elif name == "stat_trio":
        numbers = {i: s for i, s in sizes.items() if i.endswith("_number")}
        focus = next(e.id for e in spec.elements if e.focus and e.id.endswith("_number"))
        assert all(numbers[focus] > s for i, s in numbers.items() if i != focus)
    elif name == "old_vs_new":
        assert _area(els["new"]) > _area(els["old"]) and els["new_icon"].w > els["old_icon"].w
    elif name == "big_number":
        assert all(sizes["number"] > s for i, s in sizes.items() if i != "number")
    else:  # quote_takeaway: the quote is set larger than anything but its mark
        assert all(sizes["quote"] > s for i, s in sizes.items() if i not in ("quote", "mark"))


# -- edge cases --------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("count", [3, 4])
@pytest.mark.parametrize("canvas", ["16:9", "1:1", "4:5", "3:2"])
def test_key_points_with_three_or_four_points(count: int, canvas: str) -> None:
    fill = dict(LAYOUT_SAMPLES["key_points"], points=LAYOUT_SAMPLES["key_points"]["points"][:count])
    spec = to_spec(fill, canvas)
    assert len([e for e in spec.elements if e.id.endswith("_label")]) == count
    assert slides.problems(spec, slides.layout(spec, LIGHT), archetype="key_points") == []


@pytest.mark.parametrize("canvas", ["16:9", "1:1", "4:5", "3:2"])
@pytest.mark.parametrize("focus", [0, 3])
def test_long_labels_still_fit_without_collisions(canvas: str, focus: int) -> None:
    points = [
        {
            "icon": icon,
            "label": "Hand-label two hundred production answers",
            "body": "Before anyone writes a single judge prompt for them",
            "focus": i == focus,
        }
        for i, icon in enumerate(["tag", "search", "shuffle", "lock"])
    ]
    fill = {"layout": "key_points", "headline": "Our evaluation suite became trustworthy after four dull habits", "points": points}
    spec = to_spec(fill, canvas)
    found = slides.problems(spec, slides.layout(spec, LIGHT), archetype="key_points")
    assert boxes_problems(found) == []  # too many words is a fair complaint; collisions and cramped type are not
    assert any("words on the slide" in line for line in found)


@pytest.mark.parametrize("canvas", ["16:9", "1:1", "4:5", "banner"])
def test_long_numbers_and_labels_in_three_stats(canvas: str) -> None:
    fill = {
        "layout": "stat_trio",
        "stats": [
            {"number": "$1.24M", "label": "saved on inference in the first year"},
            {"number": "11.5 min", "label": "from merge to a deployed model", "focus": True},
            {"number": "99.95%", "label": "of requests answered inside the budget"},
        ],
    }
    spec = to_spec(fill, canvas)
    assert boxes_problems(slides.problems(spec, slides.layout(spec, LIGHT), archetype="stat_trio")) == []


def test_a_roadmap_keeps_the_notes_nearest_the_focus_within_nine_texts() -> None:
    steps = [{"label": f"Stage {c}", "note": f"What happens in stage {c}"} for c in "ABCDE"]
    steps[3]["focus"] = True
    spec = to_spec({"layout": "roadmap", "headline": "Stage D is where launches stall", "steps": steps})
    ids = {e.id for e in texts(spec)}
    assert len(ids) == MAX_TEXTS
    assert {"step4_note", "step3_note", "step5_note"} <= ids and "step1_note" not in ids


def test_old_vs_new_drops_the_headline_rather_than_go_past_nine_texts() -> None:
    full = dict(LAYOUT_SAMPLES["old_vs_new"], headline="One queue fixed the freshness problem")
    assert "headline" not in by_id(to_spec(full))
    two = dict(full, pairs=full["pairs"][:2])
    assert "headline" in by_id(to_spec(two))
    assert by_id(to_spec(full))["change"].text == "one queue"


def test_four_bars_carry_their_values_in_their_labels() -> None:
    spec = to_spec(LAYOUT_SAMPLES["big_number"])
    els = by_id(spec)
    assert els["bar4_label"].text == "Refunds · 9%" and els["bar4"].text == ""
    two = dict(LAYOUT_SAMPLES["big_number"], bars=LAYOUT_SAMPLES["big_number"]["bars"][:2])
    els = by_id(to_spec(two))
    assert els["bar1_label"].text == "Password resets" and els["bar1"].text == "71%"
    assert to_spec(LAYOUT_SAMPLES["big_number"]).data_is_illustrative


def test_big_number_without_bars_and_an_unknown_icon() -> None:
    spec = to_spec({"layout": "big_number", "number": "4.1", "unit": "x", "context": "more tickets closed per agent"})
    assert by_id(spec)["number"].text == "4.1x"
    assert slides.problems(spec, slides.layout(spec, LIGHT), archetype="big_number") == []
    fill = dict(LAYOUT_SAMPLES["key_points"])
    fill["points"] = [dict(p, icon="unicorn") if i == 1 else p for i, p in enumerate(fill["points"])]
    spec = to_spec(fill)
    assert "p2_icon" not in by_id(spec) and "p2_circle" not in by_id(spec)
    assert slides.clean(spec)[1] == []


def test_alt_text_is_written_when_the_fill_leaves_it_empty() -> None:
    fill = dict(LAYOUT_SAMPLES["roadmap"], alt="")
    assert "Shadow mode is highlighted" in to_spec(fill).alt


# -- the slop check knows which layouts vary sizes by design ---------------------------------------------------------------


def test_only_size_varying_layouts_skip_the_identical_cards_and_coverage_checks() -> None:
    cards = [
        {"id": f"c{i}", "type": "shape", "x": 100 + i * 360, "y": 100, "w": 320, "h": 700, "text": "A card with six words inside"}
        for i in range(4)
    ]
    spec = SlideSpec.model_validate({"canvas": "16:9", "elements": [*cards, {**cards[0], "id": "f", "focus": True, "text": ""}]})
    laid = slides.layout(spec, LIGHT)

    def flags(archetype: str) -> tuple[bool, bool]:
        found = slides.problems(spec, laid, archetype=archetype)
        return any("identical cards" in f for f in found), any("cover" in f for f in found)

    assert flags("") == (True, True)
    assert flags("big_number") == (True, True)  # its placement does not guarantee variety
    assert flags("key_points") == (False, False)
    # Every other check still applies to a layout.
    loud = SlideSpec.model_validate(
        {
            "canvas": "16:9",
            "elements": [
                {
                    "id": "t",
                    "type": "text",
                    "x": 200,
                    "y": 200,
                    "w": 900,
                    "h": 80,
                    "text": "Leverage seamless pipelines",
                    "role": "headline",
                }
            ],
        }
    )
    assert any("buzzword" in f for f in slides.problems(loud, slides.layout(loud, LIGHT), archetype="key_points"))


# -- what Claude sees ---------------------------------------------------------------------------------------------------------


def test_the_fill_schema_is_a_union_on_layout_and_every_sample_parses() -> None:
    schema = SlideFillDesign.model_json_schema()
    assert "fill" in schema["properties"] and "caption" in schema["required"]
    for name, data in LAYOUT_SAMPLES.items():
        assert parse_fill(data).layout == name
    with pytest.raises(ValueError):
        parse_fill({"layout": "key_points", "points": [{"icon": "tag", "label": "x", "body": "y"}]})  # fewer than 3


def test_menus_and_prompts_name_every_layout() -> None:
    menu = slides.layout_menu()
    system = raw("image_slide_system")
    for lay in LAYOUTS.values():
        assert f"`{lay.id}`" in menu and f"`{lay.id}`" in system
        assert lay.id in archetypes.guide(lay.id)
    assert "`icon_row`" in archetypes.menu("icon") and "`old_vs_new`" not in archetypes.menu("icon")
    needed = set(re.findall(r"(?<!\$)\$([A-Za-z_][A-Za-z0-9_]*)", raw("image_slide_fill")))
    slide = set(re.findall(r"(?<!\$)\$([A-Za-z_][A-Za-z0-9_]*)", raw("image_slide")))
    assert needed == slide | {"layout", "layout_guide"}
    assert set(re.findall(r"(?<!\$)\$([A-Za-z_][A-Za-z0-9_]*)", system)) == {"icons"}  # body.py renders it with icons only


def test_sample_words_fit_every_budget_they_are_drawn_in() -> None:
    for name, data in LAYOUT_SAMPLES.items():
        total = sum(words(e.text) for e in texts(to_spec(data)))
        assert total <= (18 if kind_of(name) == "icon" else 34), name


async def test_the_demo_fills_the_layout_the_prompt_names() -> None:
    llm = FakeLLM()
    for name in ("roadmap", "stat_trio"):
        made = await llm.structured(
            task="slide design",
            system=[],
            prompt=f"Design the image. Fill the `{name}` layout (rules).",
            schema=SlideFillDesign,
            effort="low",
        )
        assert isinstance(made, SlideFillDesign) and made.fill.layout == name
    made = await llm.structured(task="slide design", system=[], prompt="Design it.", schema=SlideFillDesign, effort="low")
    assert made.fill.layout == "key_points"
