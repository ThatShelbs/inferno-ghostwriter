from __future__ import annotations

import random
import re
from pathlib import Path

import inferno_ghostwriter
from inferno_ghostwriter.images import casting, medium, raster, remix
from inferno_ghostwriter.images.memes.formats import FAMILIES, FORMATS

PROMPTS = Path(inferno_ghostwriter.__file__).parent / "prompts"
_RETIRED = re.compile(r"\bghosts?\b", re.I)


def test_asked_for_kinds_win() -> None:
    assert casting.paint_kind("x", "dog") == "dog" and casting.paint_kind("x", "person") == "person"
    assert casting.requested_kind(note="make it about a puppy") == "dog"
    assert casting.requested_kind(tweak_ids=["people"]) == "person"
    assert casting.requested_kind(note="a plain note") == ""


def test_a_redraw_never_recasts_a_picture_unless_the_author_pins_it() -> None:
    allowed = (remix.PALETTE, remix.CAST, remix.STAGING, remix.MEDIUM)
    for n in range(300):
        chosen = remix.choose_tweaks(allowed, rng=random.Random(n), count=4)
        assert remix.CAST not in {t.dimension for t in chosen}
    pinned = remix.choose_tweaks(allowed, pinned={remix.CAST: "robots"})
    assert ("cast", "robots") in {(t.dimension, t.id) for t in pinned}


def test_code_is_never_told_how_to_draw_a_person_or_a_creature() -> None:
    """People and creatures are painted or not shown: every drawing prompt says so and no menu offers one."""
    from inferno_ghostwriter.db import Persona
    from inferno_ghostwriter.images import houserules
    from inferno_ghostwriter.images.service import brand_guidance

    texts = {f"prompts/{p.name}": p.read_text(encoding="utf-8") for p in PROMPTS.glob("*.md")}
    gone = re.compile(r"figure library|character kit|fig-|cast_defs|\bthe kit\b|simple figures|`panels`", re.I)
    assert {name for name, text in texts.items() if gone.search(text)} == set()
    assert "no people" in medium.NO_CHARACTERS and "Never draw people" in texts["prompts/image_system.md"]
    assert "never shows people" in texts["prompts/opening_system.md"]
    # Each drawing call hears it through the brand guidance, whatever the author's style says; Freeform lifts it.
    persona = Persona(name="A", visual_style="a robot mascot in every picture")
    assert medium.NO_CHARACTERS in brand_guidance(None, persona)[1]
    with houserules.using(freeform=True):
        assert medium.NO_CHARACTERS not in brand_guidance(None, persona)[1]
    # The pitch rooms hear it too when code will draw, and only then.
    assert "No people" in medium.opening_note([]) and "no people" in medium.body_note(False, "illustration")
    assert "no people" not in medium.body_note(True, "illustration").lower()
    # What code draws in the meme room has nobody in it.
    assert {f.family for f in FORMATS} == {"chart", "artifact"}


def test_nothing_that_makes_images_offers_a_ghost() -> None:
    texts: dict[str, str] = {f"prompts/{p.name}": p.read_text(encoding="utf-8") for p in PROMPTS.glob("*.md")}
    texts["memes.formats.FAMILIES"] = " ".join(FAMILIES.values())
    for f in FORMATS:
        texts[f"memes.formats.{f.id}"] = " ".join([f.name, f.when_to_use, f.recognizable, *f.signature, *(s.hint for s in f.slots)])
    texts["remix.cast"] = " ".join(f"{t.id} {t.label} {t.direction}" for t in remix.TWEAKS if t.dimension == remix.CAST)
    assert len(texts) > 40
    found = {where: _RETIRED.findall(text) for where, text in texts.items() if _RETIRED.search(text)}
    assert found == {}


def test_painted_cast_is_people_and_now_and_then_a_robot_never_an_animal() -> None:
    kinds = [casting.paint_kind(f"slot-{i}") for i in range(4000)]
    assert set(kinds) == {"person", "robot"}  # never a dog, a cat or a ghost unless asked
    assert 0.91 < kinds.count("person") / len(kinds) < 0.97
    for text in (medium.PAINTED_CAST, raster.CHARACTERS):
        assert "person" in text or "people" in text
        assert not re.search(r"\b(dogs?|cats?)\b", text)
    # Each redraw rolls again.
    with raster.paint_round(1):
        again = [casting.paint_kind(f"slot-{i}") for i in range(200)]
    assert again != kinds[:200]


def test_a_painted_ghost_cat_or_robot_only_when_asked() -> None:
    assert casting.requested_kind(note="make it a ghost story") == "ghost"
    assert casting.requested_kind(note="a cat knocks it over") == "cat"
    assert casting.requested_kind(tweak_ids=["robots"]) == "robot"
    assert casting.paint_kind("x", "ghost") == "ghost"
    assert "ghost" in casting.cast_line("ghost") and "No real person" in casting.cast_line("person")


def test_naming_a_meme_never_recasts_it() -> None:
    """An author ticked Yelling at the cat with other formats, and every meme of the round was painted with cats: the
    app had written the format's name into the note, and the note was read as asking for one."""
    from inferno_ghostwriter.images import priorities
    from inferno_ghostwriter.images.memes.formats import ALL_FORMATS
    from inferno_ghostwriter.images.memes.generate import ArtDirection, paint_cast

    by_id = {f.id: f for f in ALL_FORMATS}
    cat, clown, drake, fine = (by_id[i] for i in ("yelling_at_cat", "clown_mask", "nope_yep", "this_is_fine"))

    def cast(fmt: object, note: str = "", edits: tuple[str, ...] = ()) -> str:
        return paint_cast(fmt, "a joke", ArtDirection(visual_style="", note=note, edits=edits))  # type: ignore[arg-type]

    ticked = "Pitch only in these formats: Yelling at the cat (ChatGPT), Putting on the clown mask (ChatGPT)"
    riff = 'More ideas like this one, each a different take: "Turn the cat into a judge; it knows" (A dog (big) replaces him)'
    for note in (ticked, f"{ticked}; Funnier; Bolder", riff, f"{riff}; {ticked}", "do the yelling cat one", "Do a yelling at the cat meme"):
        for fmt in (cat, clown, drake):
            assert cast(fmt, note) == "person", (fmt.id, note)
        assert cast(fine, note) == "dog", note
        assert casting.requested_kind(note=note) == "", note
    # No format's name brings in an animal or a robot, ticked, typed or set as a priority.
    for f in ALL_FORMATS:
        for note in (
            f"Pitch only in these formats: {f.name}, Venn diagram",
            f"Do a {f.name} meme",
            priorities.note({f"meme:{f.id}": "prefer"}),
        ):
            assert casting.requested_kind(note=note) in ("", "person"), (f.id, note)  # "One person digging" asks for people
    # The author's own words after the names still count.
    assert cast(clown, f"{ticked}; Make everyone dogs") == "dog"
    assert cast(fine, f"{ticked}; Keep any characters as humans.") == "person"
    # Naming the cat that is already in the picture is about that cat; only recasting everybody recasts.
    about_the_cat = (
        "Make the cat more smug",
        "make the cat a tabby",
        "replace the salad next to the cat",
        "grumpier cat",
        "make the cat a dog",
    )
    for text in about_the_cat:
        assert cast(cat, text) == "person" and cast(cat, edits=(text,)) == "person", text
    for text in ("make everyone cats", "turn the women into cats", "Make them all cats"):
        assert cast(cat, text) == "cat" and cast(cat, edits=(text,)) == "cat", text
    # A famous meme's note must ask for a recast; mentioning an animal is not enough.
    assert cast(drake, "the joke is about herding cats at work") == "person"
    assert cast(drake, "make it a dog") == "dog" and cast(drake, "dogs please") == "dog" and cast(fine, "make them people") == "person"


def test_an_edit_about_the_cat_never_recasts_the_next_redraw() -> None:
    from inferno_ghostwriter.images.memes.generate import ArtDirection, stored_painting

    state = {"format": "yelling_at_cat", "painted": {"prompt": "p", "cast": "person"}}
    assert stored_painting(state, ArtDirection(visual_style="", edits=("make the cat a tabby",))) == ("p", "person")
    assert stored_painting(state, ArtDirection(visual_style="", edits=("turn the women into cats",))) == ("", "cat")


def test_paintings_never_offer_a_ghost_unasked() -> None:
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
    from inferno_ghostwriter.images import likeness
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
        assert casting.requested_kind(edits=[edit]) == kind, edit
    # The newest edit wins; a pin or a note still beats any edit.
    assert casting.requested_kind(edits=["Can we do a dog character", "Turn this into a human character"]) == "person"
    assert casting.requested_kind(edits=["Turn this into a human character"], note="dogs please") == "dog"
    assert casting.requested_kind(edits=["Add a dog next to the desk"]) == "dog"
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
