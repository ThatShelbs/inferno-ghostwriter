from __future__ import annotations

import random

from inferno_ghostwriter.images import casting, remix
from inferno_ghostwriter.images.figures import figure
from inferno_ghostwriter.images.memes.cast import Character, draw, kind_of


def test_default_mix_is_people_and_dogs() -> None:
    kinds = [casting.pick_kind(f"slot-{i}") for i in range(2000)]
    assert set(kinds) == {"person", "dog"}
    assert 0.71 < kinds.count("person") / len(kinds) < 0.79


def test_asked_for_kinds_win() -> None:
    assert casting.pick_kind("x", "ghost") == "ghost"
    assert casting.requested_kind(note="make it a ghost story") == "ghost"
    assert casting.requested_kind(tweak_ids=["robots"]) == "robot"
    assert casting.requested_kind(priorities={"cast:ghost": "prefer"}) == "ghost"
    assert casting.requested_kind(note="a plain note") == ""


def test_random_remix_cast_is_people_or_dogs() -> None:
    rng = random.Random(3)
    picks = [remix.choose_tweaks((remix.CAST,), rng=rng, count=1)[0].id for _ in range(400)]
    assert set(picks) == {"people", "dogs"}
    assert picks.count("people") > picks.count("dogs") * 2


def test_dog_is_drawn() -> None:
    assert kind_of("dog") == "dog" and kind_of("cat") == "person"
    assert "<path" in draw(Character("dog", "happy", "stand", label="calm_one"), 100, 200, 100).svg
    for pose in ("standing", "walking", "laptop", "looking_back"):
        assert figure("dog", pose, facing="left").svg
