"""The post's visual mix: suggested shapes that vary the set without overriding what a passage needs."""

from __future__ import annotations

from itertools import pairwise

from inferno_ghostwriter.images import mix
from inferno_ghostwriter.images.mix import Shape, SlotView


def _slots(*specs: tuple[str, str]) -> list[SlotView]:
    return [SlotView(f"img{i + 2}", kind, relation) for i, (kind, relation) in enumerate(specs)]


def test_the_relation_picks_the_first_fit() -> None:
    out = mix.suggest(_slots(("diagram", "decision")))
    assert out == {"img2": "diagram:decision_tree"}


def test_no_template_twice_and_no_same_family_neighbours() -> None:
    slots = _slots(*[("diagram", "sequence")] * 4)
    out = mix.suggest(slots, seed=1)
    keys = [out[s.slot_id] for s in slots]
    templated = [k for k in keys if ":" in k and k.startswith("diagram")]
    assert len(templated) == len(set(templated))
    families = [Shape.parse(k).family for k in keys]  # type: ignore[union-attr]
    assert all(a != b for a, b in pairwise(families))


def test_exact_forms_and_builds_on_are_left_alone() -> None:
    slots = [
        SlotView("img2", "chart", "quantity", form="Lollipop chart"),
        SlotView("img3", "diagram", "sequence", builds_on="img2"),
        SlotView("img4", "diagram", "sequence"),
    ]
    assert set(mix.suggest(slots)) == {"img4"}


def test_a_post_with_numbers_gets_a_chart() -> None:
    slots = _slots(("diagram", "comparison"), ("diagram", "sequence"), ("illustration", "cause"), ("diagram", "hierarchy"))
    text = "Latency fell 40%, cost dropped 3x, and recall rose to 92% after the switch."
    out = mix.suggest(slots, markdown=text)
    assert any(v.startswith("chart") for v in out.values())
    assert not any(v.startswith("chart") for v in mix.suggest(slots, markdown="No numbers here.").values())


def test_the_authors_priorities_weigh_in() -> None:
    slots = _slots(("diagram", "composition"))
    avoided = mix.suggest(slots, priorities={"shape:diagram": "avoid"})
    assert not avoided["img2"].startswith("diagram")
    preferred = mix.suggest(slots, priorities={"shape:slide": "prefer"})
    assert preferred["img2"] == "slide"


def test_described_and_matched_for_the_pitch() -> None:
    assert "decision tree" in mix.describe("diagram:decision_tree")
    note = mix.pitch_note("slide", ["diagram:pipeline", "chart"])
    assert "one designed presentation slide" in note and "ignore the suggestion" in note and "pipeline" in note
    assert mix.pitch_note("", []) == ""
    assert mix.matches("diagram:pipeline", "diagram", "pipeline") and not mix.matches("diagram:pipeline", "diagram", "cycle")
    assert mix.matches("slide", "icon", "slide") and mix.matches("chart", "chart", "")
    assert not mix.matches("chart", "chart", "slide")


def test_other_modules_can_offer_shapes() -> None:
    offer = lambda relation, kind: [Shape("chart", "waterfall")] if relation == "change" else []  # noqa: E731
    mix.register(offer)
    try:
        assert Shape("chart", "waterfall") in mix.options(SlotView("img2", "chart", "change"))
    finally:
        mix._EXTRA.remove(offer)


def test_the_suggested_shape_is_drawn_next_to_the_best_idea() -> None:
    from inferno_ghostwriter.images.body import mixed_order

    ideas = [
        {"kind": "diagram", "template": "pipeline"},
        {"kind": "diagram", "template": "cycle"},
        {"kind": "diagram", "template": "slide"},
        {"kind": "chart", "template": ""},
    ]
    assert mixed_order([0, 1, 2, 3], ideas, "slide") == [0, 2, 1, 3]
    assert mixed_order([0, 1, 2, 3], ideas, "chart") == [0, 1, 2, 3]  # fourth is too far down to move
    assert mixed_order([2, 0, 1, 3], ideas, "slide") == [2, 0, 1, 3]  # already the best
    assert mixed_order([0, 1, 2, 3], ideas, "") == [0, 1, 2, 3]
