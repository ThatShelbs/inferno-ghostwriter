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
from inferno_ghostwriter.images.memes.compose import compose
from inferno_ghostwriter.images.memes.formats import PAINT_ONLY, build_spec, menu
from inferno_ghostwriter.images.memes.specs import MemeBuild
from inferno_ghostwriter.images.memes.text import STYLES, fit_text
from inferno_ghostwriter.images.story import clip_post

POST = MemeContext(title="Pie Charts Are Lame", markdown="# Pie Charts Are Lame\n\nUse bars.", voice_profile="", brief="Closing laugh")
ART = ArtDirection(visual_style="flat vector")


def render(format_id: str, **changes: Any) -> tuple[bytes, int, int]:
    fmt = get_format(format_id)
    assert fmt is not None
    build = MemeBuild.model_validate({**meme_build_payload(format_id), **changes})
    return compose(fmt, {t.slot: t for t in build.texts}, build.data)


@pytest.mark.parametrize("fmt", FORMATS, ids=lambda f: f.id)
def test_every_format_renders(fmt: Any) -> None:
    png, width, height = render(fmt.id)
    with Image.open(io.BytesIO(png)) as img:
        assert img.size == (width, height)
    if fmt.id != "spurious_correlation":
        assert (width, height) == fmt.size


def test_catalog_is_consistent() -> None:
    assert len(FORMATS) == 10 and len({f.id for f in (*FORMATS, *PAINT_ONLY)}) == 37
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


def test_a_format_with_people_in_it_is_never_composed_by_code() -> None:
    for fmt in PAINT_ONLY:
        build = MemeBuild.model_validate(meme_build_payload(fmt.id))
        with pytest.raises(ImageProviderError):
            compose(fmt, {t.slot: t for t in build.texts}, build.data)


def test_builds_stored_by_older_versions_still_load() -> None:
    old = {**meme_build_payload("terminal"), "cast": [{"role": "a", "kind": "robot"}], "panels": [], "art": [], "cast_defs": "<g/>"}
    assert MemeBuild.model_validate(old).texts


def test_brand_palette_recolors_chart_marks() -> None:
    fmt = get_format("joke_pie_3d")
    assert fmt is not None
    build = MemeBuild.model_validate(meme_build_payload("joke_pie_3d"))
    texts = {t.slot: t for t in build.texts}
    inferno, _, _ = compose(fmt, texts, build.data)
    branded, _, _ = compose(fmt, texts, build.data, palette=("#003366", "#00aa88", "#ffcc00"))
    assert inferno != branded


def test_plan_callbacks_feed_the_writers_room() -> None:
    plan = {"callbacks": [{"kind": "running_joke", "idea": "Pies are round because nobody stopped them", "payoff": "A pie stops itself"}]}
    assert plan_callbacks(plan) == "- Running joke: Pies are round because nobody stopped them (payoff: A pie stops itself)"
    assert plan_callbacks(None) == ""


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
        assert fmt is not None and fmt.family == "classic" and f"`{fmt_id}`" in menu(painted=True) and f"`{fmt_id}`" not in menu()
    right = get_format("right_right")
    assert right is not None and len(right.slots) == 4 and "Right?" in right.slots[3].hint
    p3 = right.slot("p3")
    assert p3 is not None and p3.optional


def test_the_room_learns_which_formats_this_author_keeps() -> None:
    """From the author's own memes: shown often but rarely kept is passed over; kept in most is liked. A nudge, not a ban."""
    from inferno_ghostwriter.images.memes import taste

    history = [
        *[("nope_yep", ["comic_strip_3", "nope_yep"]) for _ in range(3)],
        ("comic_strip_3", ["comic_strip_3"]),
        ("", ["comic_strip_3", "classic_caption"]),  # the author uploaded their own picture instead
    ]
    record = taste.read(history)
    assert record.liked == ("nope_yep",) and record.passed == ("comic_strip_3",)
    assert record.nudge("comic_strip_3") == -taste.PASSED_PENALTY and record.nudge("nope_yep") == taste.LIKED_BONUS
    assert record.nudge("venn") == 0 and not taste.read([("venn", ["venn"])])  # too little history says nothing
    line = taste.note(record, {"nope_yep": "Nope / Yep", "comic_strip_3": "Three-panel comic strip"})
    assert "usually keeps Nope / Yep" in line and "rarely keep Three-panel comic strip" in line
    assert taste.note(taste.FormatTaste(), {}) == ""
    # The card says it, so the nudge is never silent.
    shown = taste.shown_note({"liked": ["nope_yep"], "passed": ["comic_strip_3"]})
    assert shown.startswith("Its ideas favored formats you usually keep (Nope / Yep") and "rarely keep" in shown
    assert taste.shown_note(None) == "" and taste.shown_note({"liked": [], "passed": []}) == ""


async def test_the_pitch_room_hears_the_authors_taste_and_ranks_with_it() -> None:
    from inferno_ghostwriter.images.memes import taste

    llm = FakeLLM()
    maker = MemeMaker(llm, Settings())
    post = MemeContext(
        title="Pie charts",
        markdown=clip_post("# Pie charts\n\nPie charts are hard to read. Bars are easier."),
        voice_profile="",
        brief="",
        taste=taste.FormatTaste(liked=("nope_yep",), passed=("comic_strip_3",)),
    )
    state = await maker._ideate(post, None, [], None)
    prompt = next(c["prompt"] for c in llm.calls if c["task"] == "meme ideas")
    assert "rarely keep Three-panel comic strip" in prompt
    # The ranking: the same pitches score lower in a passed-over format and a little higher in a liked one.
    from inferno_ghostwriter.images.memes.specs import MemeConcept

    entries = state["concepts"]
    concepts = [MemeConcept.model_validate({k: v for k, v in e.items() if k in MemeConcept.model_fields}) for e in entries]
    plain = MemeMaker._scores(concepts, entries, None)
    nudged = MemeMaker._scores(concepts, entries, None, post.taste)
    for c, a, b in zip(concepts, plain, nudged, strict=True):
        assert b - a == post.taste.nudge(c.format)
    assert any(c.format != "comic_strip_3" for c in concepts)


async def test_the_format_menu_is_cached_once_per_medium_and_kept_out_of_the_prompt() -> None:
    from inferno_ghostwriter.images.memes import formats

    maker = MemeMaker(FakeLLM(), Settings())
    drawn, painted = maker._pitch_systems[False][0], maker._pitch_systems[True][0]
    assert drawn.cache and drawn.ttl == "1h" and drawn.text.startswith(maker.system[0].text)
    assert formats.menu() in drawn.text and formats.menu(painted=True) in painted.text
    assert formats.menu(painted=True) not in drawn.text  # paint-only formats only when GPT paints
    llm = FakeLLM()
    await MemeMaker(llm, Settings()).make("", POST, ART)
    pitch = next(c for c in llm.calls if c["task"] == "meme ideas")
    assert formats.menu() not in pitch["prompt"] and "listed in the system prompt under The meme formats" in pitch["prompt"]
    # The same system text for every post, so the second post reads it from the prompt cache.
    other = MemeMaker(FakeLLM(), Settings())
    assert other._pitch_systems[False][0].text == drawn.text


async def test_a_format_this_author_keeps_is_not_one_to_vary_away_from() -> None:
    from inferno_ghostwriter.images.memes import taste

    keeps = get_format("is_this_a")
    other = get_format("nope_yep")
    assert keeps is not None and other is not None
    post = replace(POST, recent_formats=(keeps.name, other.name), taste=taste.FormatTaste(liked=("is_this_a",)))
    llm = FakeLLM()
    await MemeMaker(llm, Settings()).make("", post, ART)
    prompt = next(c for c in llm.calls if c["task"] == "meme ideas")["prompt"]
    assert f"last memes used: {other.name}." in prompt and f"last memes used: {keeps.name}" not in prompt
