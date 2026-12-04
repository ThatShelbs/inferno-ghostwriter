from __future__ import annotations

import random
import re
from pathlib import Path

import inferno_ghostwriter
from inferno_ghostwriter.images import casting, raster, remix
from inferno_ghostwriter.images.figures import STYLES, catalog_text, figure, inject
from inferno_ghostwriter.images.figures.dog import STANDING
from inferno_ghostwriter.images.memes.cast import Character, draw, kind_of
from inferno_ghostwriter.images.memes.cast import menu as cast_menu
from inferno_ghostwriter.images.memes.formats import CAST, FAMILIES, FORMATS

PROMPTS = Path(inferno_ghostwriter.__file__).parent / "prompts"
_RETIRED = re.compile(r"\b(ghosts?|robots?)\b", re.I)


def test_default_mix_is_people_and_dogs() -> None:
    kinds = [casting.pick_kind(f"slot-{i}") for i in range(2000)]
    assert set(kinds) == {"person", "dog"}
    assert 0.71 < kinds.count("person") / len(kinds) < 0.79


def test_asked_for_kinds_win() -> None:
    assert casting.pick_kind("x", "dog") == "dog" and casting.pick_kind("x", "person") == "person"
    assert casting.requested_kind(note="make it about a puppy") == "dog"
    assert casting.requested_kind(tweak_ids=["people"]) == "person"
    assert casting.requested_kind(priorities={"cast:dogs": "prefer"}) == "dog"
    assert casting.requested_kind(note="a plain note") == ""


def test_retired_kinds_are_never_cast() -> None:
    # Older asks (a ghost or robot note, pin or saved priority) fall back to the people-or-dog roll, without error.
    assert casting.requested_kind(note="make it a ghost story") == ""
    assert casting.requested_kind(tweak_ids=["robots", "ghost"]) == ""
    assert casting.requested_kind(priorities={"cast:ghost": "prefer", "cast:robots": "prefer"}) == ""
    assert casting.pick_kind("x", "ghost") in ("person", "dog")
    assert kind_of("ghost") == "person" and kind_of("robot") == "person"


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


def test_the_dog_stands_on_four_legs() -> None:
    # Standing poses draw four legs ending in four paws on the ground: a dog, not a legless bell with a snout.
    for pose in STANDING:
        svg = figure("dog", pose).svg
        assert svg.count('rx="5" ry="3"') >= 3, pose  # paws (a pointing dog lifts one)
    assert figure("dog", "standing").svg.count('rx="5" ry="3"') == 4


def test_nothing_that_makes_images_offers_a_ghost_or_robot() -> None:
    """Characters are people or dogs. Only the data-art ban on literal objects (opening/room.py) may name them."""
    texts: dict[str, str] = {f"prompts/{p.name}": p.read_text(encoding="utf-8") for p in PROMPTS.glob("*.md")}
    texts["raster.RULES"] = raster.RULES
    texts["raster.MEME_RULES"] = raster.MEME_RULES
    texts["figures.catalog_text"] = catalog_text()
    texts["figures.STYLES"] = " ".join(STYLES.values())
    texts["memes.cast.menu"] = cast_menu()
    texts["memes.formats.CAST"] = CAST
    texts["memes.formats.FAMILIES"] = " ".join(FAMILIES.values())
    for f in FORMATS:
        parts = [f.name, f.when_to_use, f.recognizable, *f.signature]
        parts += [s.hint for s in f.slots] + [r.brief for r in f.regions]
        texts[f"memes.formats.{f.id}"] = " ".join(parts)
    texts["remix.cast"] = " ".join(f"{t.id} {t.label} {t.direction}" for t in remix.TWEAKS if t.dimension == remix.CAST)
    assert len(texts) > 40
    found = {where: _RETIRED.findall(text) for where, text in texts.items() if _RETIRED.search(text)}
    assert found == {}


def test_old_ghost_and_robot_figures_still_draw() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
        '<use href="#fig-ghost-laptop"/><use href="#fig-robot-shrug-left"/></svg>'
    )
    injected = inject(svg)
    assert 'id="fig-ghost-laptop"' in injected and 'id="fig-robot-shrug-left"' in injected
