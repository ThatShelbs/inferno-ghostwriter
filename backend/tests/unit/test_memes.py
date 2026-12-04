from __future__ import annotations

import io
import json
from dataclasses import replace
from typing import Any

import pytest
from PIL import Image, ImageDraw

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import FakeLLM, meme_build_payload
from inferno_ghostwriter.images import ImageProviderError
from inferno_ghostwriter.images.memes import FORMATS, ArtDirection, MemeContext, MemeMaker, get_format, load_state, plan_callbacks
from inferno_ghostwriter.images.memes.compose import compose, region_svg
from inferno_ghostwriter.images.memes.formats import FALLBACK, ArtRegion, build_spec, menu
from inferno_ghostwriter.images.memes.generate import clip_post
from inferno_ghostwriter.images.memes.specs import MemeBuild, MemeText
from inferno_ghostwriter.images.memes.stagings import COMICS, STAGINGS
from inferno_ghostwriter.images.memes.text import STYLES, fit_text

POST = MemeContext(title="Pie Charts Are Lame", markdown="# Pie Charts Are Lame\n\nUse bars.", voice_profile="", brief="Closing laugh")
ART = ArtDirection(visual_style="flat vector")


def render(format_id: str, **changes: Any) -> tuple[bytes, int, int]:
    fmt = get_format(format_id)
    assert fmt is not None
    build = MemeBuild.model_validate({**meme_build_payload(format_id), **changes})
    return compose(fmt, {t.slot: t for t in build.texts}, {a.region: a.svg for a in build.art}, build.cast_defs, build.data)


@pytest.mark.parametrize("fmt", FORMATS, ids=lambda f: f.id)
def test_every_format_renders(fmt: Any) -> None:
    png, width, height = render(fmt.id)
    with Image.open(io.BytesIO(png)) as img:
        assert img.size == (width, height)
    if fmt.id != "spurious_correlation":
        assert (width, height) == fmt.size


def test_catalog_is_consistent() -> None:
    assert len(FORMATS) == 29 and len({f.id for f in FORMATS}) == 29
    for fmt in FORMATS:
        names = [s.name for s in fmt.slots]
        assert len(names) == len(set(names)), fmt.id
        assert all(name in names for group in fmt.groups for name in group), fmt.id
        assert f"`{fmt.id}`" in menu() and f"Format `{fmt.id}`" in build_spec(fmt)
    assert "`venn`" in menu("venn") and "`nope_yep`" not in menu("venn")


def test_text_is_fitted_inside_its_box() -> None:
    draw = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    long_text = "An unreasonably long caption that keeps going " * 6
    fitted = fit_text(draw, long_text, 300, 120, STYLES["dark"])
    assert fitted.width <= 300 and fitted.height <= 120
    # Short text grows to fill the box, and whole words are kept when any size allows it.
    big = fit_text(draw, "Truncated y-axis", 340, 250, STYLES["dark"])
    assert big.size > 40 and not big.broke and all(line in ("Truncated", "y-axis", "Truncated y-axis") for line in big.lines)


def test_region_ids_are_made_unique_and_scripts_never_survive() -> None:
    region = ArtRegion("p1", (0, 0, 100, 100), "")
    svg = region_svg(region, '<defs><linearGradient id="g"/></defs><rect fill="url(#g)"/><use href="#ghost"/><script>x()</script>')
    assert 'id="r-p1-g"' in svg and "url(#r-p1-g)" in svg and 'href="#ghost"' in svg
    # An older meme with freehand art regions still composes safely (scripts and handlers never survive).
    legacy = replace(FALLBACK, regions=(ArtRegion("scene", (0, 0, 1080, 1080), ""),), staged=False)
    texts = {"bottom": MemeText(slot="bottom", text="Bottom", speaker="")}
    png, _, _ = compose(legacy, texts, {"scene": '<rect width="10" height="10" onclick="x()"/><script>alert(1)</script>'})
    assert png.startswith(b"\x89PNG")
    # A slip a browser would forgive (a bare ampersand, an unclosed tag) is repaired, not sent back to Claude.
    repaired, _, _ = compose(legacy, texts, {"scene": '<g><rect width="9" height="9" fill="red"/><title>R&D</title>'})
    assert repaired.startswith(b"\x89PNG")
    with pytest.raises(ImageProviderError):
        compose(legacy, texts, {"scene": "I could not draw this."})


def test_brand_palette_recolors_chart_marks() -> None:
    fmt = get_format("joke_pie_3d")
    assert fmt is not None
    build = MemeBuild.model_validate(meme_build_payload("joke_pie_3d"))
    texts = {t.slot: t for t in build.texts}
    inferno, _, _ = compose(fmt, texts, {}, "", build.data)
    branded, _, _ = compose(fmt, texts, {}, "", build.data, palette=("#003366", "#00aa88", "#ffcc00"))
    assert inferno != branded


def test_plan_callbacks_feed_the_writers_room() -> None:
    plan = {"callbacks": [{"kind": "running_joke", "idea": "Pies are round because nobody stopped them", "payoff": "A pie stops itself"}]}
    assert plan_callbacks(plan) == "- Running joke: Pies are round because nobody stopped them (payoff: A pie stops itself)"
    assert plan_callbacks(None) == ""


def test_every_staged_format_declares_its_signature_and_renders_without_art() -> None:
    staged = [f for f in FORMATS if f.staged]
    assert {"right_right", "this_is_fine", "this_is_fine_2", "expanding_brain", "panik_kalm_panik", "running_away_balloon"} <= {
        f.id for f in staged
    }
    for fmt in staged:
        assert not fmt.regions, fmt.id
        assert fmt.signature or fmt.family == "comic", fmt.id
        assert fmt.id in STAGINGS or fmt.id in COMICS, fmt.id
        assert "Drawn from the kit" in menu(fmt.id)
    right = get_format("right_right")
    assert right is not None and "blank stare" in " ".join(right.signature) and "Cast roles: `confident`" in menu("right_right")


def test_a_long_post_keeps_its_ending_for_the_writers_room() -> None:
    post = "Opening line. " + "middle " * 6000 + "The pie stops itself."
    clipped = clip_post(post + "\n\n{{image:meme}}")
    assert len(clipped) < 10200 and clipped.startswith("Opening line.") and clipped.endswith("The pie stops itself.")
    assert "the ending, word for word" in clipped and "{{image" not in clipped
    assert clip_post("Short post.") == "Short post."


async def test_the_room_is_told_which_formats_the_author_just_used() -> None:
    llm = FakeLLM()
    recent = MemeContext(**{**POST.__dict__, "recent_formats": ("Venn diagram", "Terminal session")})
    await MemeMaker(llm, Settings()).make("", recent, ART)
    assert "last memes used: Venn diagram, Terminal session" in llm.calls[0]["prompt"]


async def test_a_new_brief_or_format_starts_a_fresh_pitch() -> None:
    llm = FakeLLM()
    maker = MemeMaker(llm, Settings())
    first = await maker.make("", POST, ART)
    changed = MemeContext(**{**POST.__dict__, "brief": "Make it about donuts"})
    await maker.make(first.spec, changed, ART, rethink=True)
    assert llm.tasks().count("meme ideas") == 2

    venn = await maker.make(first.spec, POST, ART, meme_format="venn")
    state = load_state(venn.spec)
    old = json.loads(first.spec)["concepts"]
    # The round in the new format joins the board after the earlier jokes, which keep their places.
    assert state and state["format"] == "venn" and state["concepts"][: len(old)] == old
    assert {c["format"] for c in state["concepts"][len(old) :]} == {"venn"}
    assert len(state["panel"]["scores"]) == len(state["concepts"]) and state["concepts"][state["chosen"]]["format"] == "venn"
    assert "Only use the format `venn`" in [c for c in llm.calls if c["task"] == "meme ideas"][-1]["prompt"]


async def test_editing_a_meme_keeps_its_format_and_joke() -> None:
    llm = FakeLLM()
    maker = MemeMaker(llm, Settings())
    first = await maker.make("", POST, ART, meme_format="terminal")
    edited = await maker.edit(first.spec, "Make the last line angrier", ART)
    state = load_state(edited.spec)
    assert state and state["format"] == "terminal" and state["concepts"] == json.loads(first.spec)["concepts"]
    assert "Make the last line angrier" in llm.calls[-1]["prompt"] and "meme edit (terminal)" in llm.tasks()
    with pytest.raises(ImageProviderError):
        await maker.edit(json.dumps({"svg": "<svg/>", "top": "a", "bottom": "b"}), "Bigger", ART)


def test_the_classic_right_right_format_and_other_new_classics_are_offered() -> None:
    for fmt_id in ("right_right", "always_has_been", "change_my_mind", "shocked_strip", "is_this_a", "panik_kalm_panik"):
        fmt = get_format(fmt_id)
        assert fmt is not None and fmt.family == "classic" and f"`{fmt_id}`" in menu()
    right = get_format("right_right")
    assert right is not None and len(right.slots) == 4 and "Right?" in right.slots[3].hint
    p3 = right.slot("p3")
    assert p3 is not None and p3.optional


def test_the_cast_vocabulary_keeps_older_picks_working() -> None:
    from inferno_ghostwriter.images.kit.props import default_stage
    from inferno_ghostwriter.images.memes.cast import EXPRESSIONS, KINDS, POSES, Character, draw, kind_of
    from inferno_ghostwriter.images.memes.cast import menu as cast_menu
    from inferno_ghostwriter.images.memes.generate import _kit_menu
    from inferno_ghostwriter.images.memes.stagings import stage_art

    assert KINDS == ("person", "dog")
    assert kind_of("cat") == "person" and kind_of("dog") == "dog" and kind_of("ghost") == "person" and kind_of("alien") == "person"
    assert kind_of("robot") == "person"
    text = cast_menu()
    assert all(f"`{k}`" in text for k in (*KINDS, *EXPRESSIONS, *POSES))
    assert text in _kit_menu() and "Backdrops:" in _kit_menu()
    # Every expression and pose draws for every kind, including a stored dog with an old accessory and hand prop.
    for i, expression in enumerate(EXPRESSIONS):
        for kind in (*KINDS, "cat"):
            pose = list(POSES)[i % len(POSES)]
            assert "<use " in draw(Character(kind, expression, pose, "left", "bowler", "mug", i), 100, 300, 200).svg
    # A stored meme state that cast the dog and old poses still stages.
    fmt = get_format("this_is_fine")
    assert fmt is not None
    art = stage_art(fmt, {}, {"calm_one": {"kind": "dog", "expression": "content", "accessory": "bowler"}}, default_stage())
    assert "fig-dog" in art
    comic = get_format("comic_strip_3")
    assert comic is not None
    panels = [{"backdrop": "office", "characters": [{"kind": "cat", "expression": "love", "pose": "sit_type", "prop": "wrench"}]}]
    assert "fig-line" in stage_art(comic, {}, {}, default_stage(), panels)


def test_two_buttons_shows_the_sweating_mans_face_and_a_matching_arm() -> None:
    from inferno_ghostwriter.images.kit.props import default_stage
    from inferno_ghostwriter.images.memes.cast import ROLE_LOOKS
    from inferno_ghostwriter.images.memes.stagings import stage_art

    fmt = get_format("two_buttons")
    assert fmt is not None
    art = stage_art(fmt, {}, {}, default_stage())
    blue = ROLE_LOOKS["sweater"].shirt
    assert art.count(blue) >= 2  # the man's shirt and the cuff of the arm reaching for the buttons
    assert "fig-line-nervous" in art and "-left" in art  # facing left: the cloth hand is on the far side of his face
