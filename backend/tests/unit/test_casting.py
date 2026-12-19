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


def test_painted_cast_is_mostly_people_with_a_sprinkle_of_dogs_cats_and_robots() -> None:
    kinds = [casting.paint_kind(f"slot-{i}") for i in range(4000)]
    assert set(kinds) == {"person", "dog", "cat", "robot"}  # never a ghost unless asked
    assert 0.76 < kinds.count("person") / len(kinds) < 0.84
    for kind in ("dog", "cat", "robot"):
        assert 0.03 < kinds.count(kind) / len(kinds) < 0.11
    # Each redraw rolls again.
    with raster.paint_round(1):
        again = [casting.paint_kind(f"slot-{i}") for i in range(200)]
    assert again != kinds[:200]


def test_a_painted_ghost_cat_or_robot_only_when_asked() -> None:
    assert casting.requested_kind(note="make it a ghost story", painted=True) == "ghost"
    assert casting.requested_kind(note="a cat knocks it over", painted=True) == "cat"
    assert casting.requested_kind(tweak_ids=["robots"], painted=True) == "robot"
    assert casting.requested_kind(priorities={"cast:cats": "prefer"}, painted=True) == "cat"
    assert casting.paint_kind("x", "ghost") == "ghost"
    assert "ghost" in casting.cast_line("ghost") and "No real person" in casting.cast_line("person")
    # The figure library still draws only people and dogs.
    assert casting.requested_kind(note="a cat knocks it over") == "" and casting.pick_kind("x", "cat") in ("person", "dog")


def test_paintings_never_offer_a_ghost_unasked() -> None:
    from inferno_ghostwriter.images import medium
    from inferno_ghostwriter.images.memes.formats import PAINT_ONLY

    texts = {f"raster.LOOKS.{k}": f"{v.render} {v.rules}" for k, v in raster.LOOKS.items()}
    texts["raster.CHARACTERS"] = raster.CHARACTERS
    texts["medium"] = " ".join([medium.PAINTED_CAST, medium.opening_note(["editorial", "data_art", "cheat_sheet"]), medium.meme_note(True)])
    texts["medium.body"] = medium.body_note(True, "illustration")
    texts["casting.person"] = casting.cast_line("person")
    for f in PAINT_ONLY:
        texts[f"memes.formats.{f.id}"] = " ".join([f.name, f.when_to_use, f.recognizable, *f.signature])
    found = {where: text for where, text in texts.items() if re.search(r"\bghosts?\b", text, re.I)}
    assert found == {}


def test_a_famous_meme_is_a_homage_and_everything_else_keeps_our_own_cast() -> None:
    from inferno_ghostwriter.images import likeness, medium
    from inferno_ghostwriter.images.memes.generate import MemeMaker
    from inferno_ghostwriter.llm.secondary import PAINT_DIRECTIONS

    # One rule, worded once, wherever a famous meme is pitched or painted.
    assert casting.HOMAGE is likeness.HOMAGE and likeness.HOMAGE_MARK in likeness.HOMAGE
    assert likeness.HOMAGE in raster.MEME_HOMAGE_RULES and likeness.HOMAGE in medium.meme_note(True)
    from inferno_ghostwriter.config import Settings
    from inferno_ghostwriter.demo import FakeLLM

    assert likeness.HOMAGE in MemeMaker(FakeLLM(), Settings()).system[0].text
    assert "stylized cartoon" in PAINT_DIRECTIONS and "never photoreal" in PAINT_DIRECTIONS
    for text in (likeness.HOMAGE, raster.MEME_HOMAGE_RULES):
        assert "Never photoreal" in text and "never a traced copy" in text
    # Every other painting, and a meme with no famous original, keeps the rule it always had.
    assert likeness.OWN_CAST in raster.LOOKS["meme"].rules and not likeness.is_homage(raster.LOOKS["meme"].rules)
    assert not any(likeness.is_homage(f"{look.render} {look.rules}") for look in raster.LOOKS.values())
    assert "No real person" in casting.cast_line("person") and not likeness.is_homage(raster.CHARACTERS)
    # Who plays a homage: the original's own cast, unless the author asked for someone else to wear its clothes.
    assert "The original meme's own cast" in casting.homage_cast_line("person")
    assert "The original meme's own cast" in casting.homage_cast_line("dog", "dog")
    recast = casting.homage_cast_line("cat")
    assert recast.startswith("Recast") and "cat" in recast and "wardrobe" in recast


def test_old_ghost_and_robot_figures_still_draw() -> None:
    svg = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 100">'
        '<use href="#fig-ghost-laptop"/><use href="#fig-robot-shrug-left"/></svg>'
    )
    injected = inject(svg)
    assert 'id="fig-ghost-laptop"' in injected and 'id="fig-robot-shrug-left"' in injected


def test_an_edit_that_recasts_keeps_holding_and_quoted_words_do_not_count() -> None:
    """Real edits from authors' posts: a recast holds on the next redraw; removals and the picture's own words ask nothing."""
    from inferno_ghostwriter.images.memes.generate import ArtDirection, stored_painting

    asks = {
        "Turn this into a human character": "person",
        "Can we do a dog character": "dog",
        "The bottom is cut off, can we do a human character?": "person",
        "This one is fantastic, but turn the editor into a robot character.": "robot",
        "turn the robot into a human": "person",
        "No robots, make it a human": "person",
        "Remove the human completely, including the human hand, ensure the viz match the article": "",
        "Have a human score something by hand. Have the LLM Judge something.": "",
        "Make it more funny, like people who like pie charts 49%": "",
        # A "don't" rules the kind out and asks for nothing (found in the round 10 review).
        "Don't make it a dog": "",
        "Never turn it into a robot": "",
        "Avoid a dog character": "",
        "Make it a human instead of a robot": "person",
    }
    for edit, kind in asks.items():
        assert casting.requested_kind(edits=[edit], painted=True) == kind, edit
    # The newest edit wins; a pin or a note still beats any edit; code drawing never takes a robot.
    assert casting.requested_kind(edits=["Can we do a dog character", "Turn this into a human character"]) == "person"
    assert casting.requested_kind(edits=["Turn this into a human character"], note="dogs please") == "dog"
    assert casting.requested_kind(edits=["turn the editor into a robot character"]) == ""
    # A painted meme recast by an edit is briefed again for the new cast on its next redraw.
    state = {"painted": {"prompt": "A robot at a desk", "cast": "robot"}}
    art = ArtDirection(visual_style="", edits=("Just take this image but make it a human.",))
    assert stored_painting(state, art) == ("", "person")
    assert stored_painting({"painted": {"prompt": "p", "cast": "person"}}, art) == ("p", "person")


def test_quoted_words_in_an_edit_are_lettered_exactly() -> None:
    assert raster.quoted_words('Left circle: Bar Charts with Colors, "Just Because"') == ["Just Because"]
    assert raster.quoted_words('Two lines: "Build another pie chart." "Any other viz."') == ["Build another pie chart.", "Any other viz."]
    assert raster.quoted_words('With a tagline like, "No pies here." but funnier') == []
    assert raster.quoted_words('something like: bar charts with colors, "just because."') == []
    text, _ = raster.change_request("A meme.", note="Make the caption say \u201cShip it\u201d", current=b"png")
    assert "letter these exactly as quoted" in text and '"Ship it"' in text
    plain, _ = raster.change_request("A meme.", note="Make it brighter", current=b"png")
    assert "Lettering" not in plain


def test_labels_say_what_the_author_got() -> None:
    """Finalist and version labels name the idea and who made it, never the judge's tags or spell-check notes."""
    from inferno_ghostwriter.images.service import version_label

    assert raster.shown_label("Data art: A ring of sparks", raster.PROVIDER) == "Data art: A ring of sparks · painted by ChatGPT"
    assert raster.shown_label("Pipeline (in a row)", "claude-diagram") == "Pipeline (in a row)"
    assert len(raster.shown_label("word " * 80, "")) <= 140
    # A painting that fell back to code drawing is not called painted.
    from inferno_ghostwriter.llm.router import image_model

    with image_model("codex", "paint"):
        assert version_label(provider="claude-meme").endswith("drawn by code (ChatGPT could not paint it)")
        assert version_label(provider=raster.PROVIDER).endswith("painted by ChatGPT")
    assert version_label(provider=raster.PROVIDER) == "Redraw · painted by ChatGPT"
    assert version_label(provider="claude-svg") == "Redraw"
