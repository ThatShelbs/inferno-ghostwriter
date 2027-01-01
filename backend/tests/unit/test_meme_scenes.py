"""The scene bible: what each meme format's original shows, and who is told (writers, painter, code specs, judge)."""

from __future__ import annotations

import re
from dataclasses import replace

import pytest

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import DEMO_MEME_TEXTS, FakeLLM, meme_ideas_payload
from inferno_ghostwriter.images import casting
from inferno_ghostwriter.images.memes import ArtDirection, MemeContext, MemeMaker, scenes
from inferno_ghostwriter.images.memes.formats import (
    ALL_FORMATS,
    FAMOUS_FAMILIES,
    FORMATS,
    PAINT_ONLY,
    build_spec,
    get_format,
    menu,
    paint_name,
)
from inferno_ghostwriter.images.memes.generate import FIXED_CAST, concept_build, paint_cast, paint_prompt, paints_homage
from inferno_ghostwriter.images.memes.specs import MemeConcept, MemeIdeas
from inferno_ghostwriter.images.references import MEME_REFERENCES

POST = MemeContext(title="Pie Charts Are Lame", markdown="# Pie Charts Are Lame\n\nUse bars.", voice_profile="", brief="Closing laugh")
ART = ArtDirection(visual_style="flat vector")

# Formats that recreate one famous picture: every one needs its whole scene.
FAMOUS = [f for f in PAINT_ONLY if f.family in (*FAMOUS_FAMILIES, "caption") and f.id != "classic_caption"]
# Pictures of things only (the brain ladder, the iceberg, the tower): staged, with nobody to dress.
NO_PLAYERS = {"expanding_brain", *(fid for fid, lead in scenes.PINNED_CAST.items() if lead == "nobody")}


def pitch(format_id: str) -> MemeConcept:
    """The demo room's first pitch in one format."""
    return MemeConcept.model_validate(meme_ideas_payload(f"Only use the format `{format_id}`")["concepts"][0])


JOKE_LOGIC_ONLY = [f for f in ALL_FORMATS if f.family in ("chart", "artifact", "comic")]


def _text(scene: scenes.FormatScene) -> str:
    parts = [scene.internet_name, scene.why_it_works, scene.may_change, scene.must_keep, scene.source, scene.setting, scene.light]
    parts += [f"{p.role} {p.who} {p.props}" for p in scene.players]
    for beat in scene.beats:
        parts += [beat.name, beat.camera, beat.words, *(f"{role} {what}" for role, what in beat.action)]
    return " ".join([*parts, *scene.common_failures])


def test_every_format_has_a_scene() -> None:
    assert set(scenes.SCENES) == {f.id for f in ALL_FORMATS}
    for fmt in ALL_FORMATS:
        scene = scenes.scene_for(fmt.id)
        assert scene is not None and scene.internet_name, fmt.id
        # Every format says why its joke works and what a remix may and may not touch.
        assert len(scene.why_it_works) > 40 and scene.may_change and scene.must_keep, fmt.id
    assert scenes.scene_for("no_such_format") is None and scenes.writers("no_such_format") == "" and scenes.brief("no_such_format") == ""


@pytest.mark.parametrize("fmt", FAMOUS, ids=lambda f: f.id)
def test_a_famous_format_describes_its_whole_original(fmt: object) -> None:
    scene = scenes.SCENES[fmt.id]  # type: ignore[attr-defined]
    assert scene.staged and scene.source and scene.setting and scene.light and scene.common_failures
    assert scene.players or fmt.id in NO_PLAYERS  # type: ignore[attr-defined]
    roles = {p.role for p in scene.players}
    assert any(len(p.who) > 60 for p in scene.players) or not roles  # wardrobe, hair and build, not a one-word label
    staged_roles: set[str] = set()
    for beat in scene.beats:
        assert beat.name and beat.camera and beat.action, beat.name
        for role, what in beat.action:
            assert len(what) > 15, (beat.name, role)  # where, which way, pose and face; a prop may say less
            staged_roles.add(role)
    if roles:
        assert staged_roles == roles  # nobody is introduced and left out of the staging, nobody appears unannounced
    assert any(beat.words for beat in scene.beats)  # where the words sit


def test_charts_artifacts_and_comics_carry_only_their_joke_logic() -> None:
    for fmt in JOKE_LOGIC_ONLY:
        scene = scenes.SCENES[fmt.id]
        assert not scene.staged and not scene.lead, fmt.id
        assert scenes.brief(fmt.id) == "" and scenes.look(fmt.id) == "" and scenes.writers(fmt.id), fmt.id


def test_scenes_never_offer_a_retired_character_and_keep_the_originals_props() -> None:
    retired = re.compile(r"\b(ghosts?|robots?)\b", re.I)
    for format_id, scene in scenes.SCENES.items():
        assert not retired.search(_text(scene)), format_id
    # A meme stays true to its original: the astronauts hold their pistols, the shooter aims at his target.
    for format_id in ("always_has_been", "always_has_been_double"):
        astronauts = scenes.SCENES[format_id]
        assert "a silver pistol" in _text(astronauts) and "holding a pistol on" in astronauts.must_keep
        assert "never a weapon" not in _text(astronauts)
    shooter = scenes.SCENES["olympic_shooter"]
    assert "a target out of frame" in shooter.must_keep and "aiming at the viewer or at each other" in shooter.common_failures


def test_the_writers_menu_says_why_each_format_works_and_how_it_may_be_remixed() -> None:
    text = menu(painted=True)
    for fmt in ALL_FORMATS:
        scene = scenes.SCENES[fmt.id]
        assert scene.why_it_works in text and scene.may_change in text and scene.must_keep in text, fmt.id
    line = next(row for row in menu(painted=True).splitlines() if row.startswith("- `distracted`"))
    assert " Why it works: " in line and " Remix: you may change " in line and "; always keep " in line
    # A pitch can say its one remix, and the demo room does for the famous formats.
    assert "remix" in MemeConcept.model_fields
    ideas = MemeIdeas.model_validate(meme_ideas_payload("Only use the format `nope_yep`"))
    assert all(c.remix for c in ideas.concepts)
    assert not any(c.remix for c in MemeIdeas.model_validate(meme_ideas_payload("Only use the format `venn`")).concepts)


async def test_the_room_pitches_with_the_scene_bible_and_shows_the_remix_to_the_judge() -> None:
    llm = FakeLLM()
    llm.painter = True
    maker = MemeMaker(llm, Settings())
    await maker.make("", POST, ART, meme_format="nope_yep")
    ideas = next(c for c in llm.calls if c["task"] == "meme ideas")
    # The format menu (with each original's "Why it works") rides in the cached system block, not in every prompt.
    system = "".join(block.text for block in ideas["system"])
    assert "Why it works:" in system and "Why it works:" not in ideas["prompt"] and "give `remix`" in ideas["prompt"]
    assert "may carry ONE change from its original" in maker.system[0].text and casting.HOMAGE in maker.system[0].text
    pitches = next(c for c in llm.calls if c["task"] == "image pitch judge")
    assert "Remix of the original: A tiny bar chart is stitched on the jacket." in pitches["prompt"]
    sheet = next(c for c in llm.calls if c["task"] == "image sheet judge")
    assert "(remix asked for: A tiny bar chart is stitched on the jacket.)" in sheet["prompt"]
    assert "'Drake Hotline Bling' meme. It must show:" in sheet["prompt"]


def test_code_specs_carry_the_joke_logic_and_the_remix_rule() -> None:
    for fmt in FORMATS:
        spec, scene = build_spec(fmt), scenes.SCENES[fmt.id]
        assert f"Why it works: {scene.why_it_works}" in spec and f"always keep {scene.must_keep}" in spec


def test_a_painting_is_named_as_the_internet_knows_it() -> None:
    names = {f.id: paint_name(f) for f in ALL_FORMATS}
    assert names["nope_yep"] == "Drake Hotline Bling" and names["distracted"] == "Distracted Boyfriend"
    assert names["blinking"] == "Blinking White Guy" and names["this_is_fine"] == "This Is Fine"
    # The description-only brief keeps the catalog's own neutral name.
    for fmt in FAMOUS:
        assert paint_name(fmt, named=False) != scenes.SCENES[fmt.id].internet_name or fmt.name == scenes.SCENES[fmt.id].internet_name


def test_the_judges_checklist_names_each_format_once() -> None:
    text = scenes.checklist(["nope_yep", "nope_yep", "venn", "distracted"], {"nope_yep": "Nope / Yep"})
    assert text.count("[Nope / Yep] is the 'Drake Hotline Bling' meme. It must show:") == 1
    assert "'Distracted Boyfriend' meme" in text and "It fails when:" in text and "Venn" not in text
    assert scenes.checklist(["venn", "terminal"]) == "" and scenes.checklist([]) == ""


def test_a_famous_format_keeps_its_originals_cast() -> None:
    assert FIXED_CAST == scenes.PINNED_CAST
    assert FIXED_CAST["this_is_fine"] == "dog" and FIXED_CAST["this_is_fine_2"] == "dog"
    people = {fid for fid, kind in FIXED_CAST.items() if kind == "person"}
    assert {
        "nope_yep",
        "distracted",
        "pointing_twins",
        "two_buttons",
        "right_right",
        "change_my_mind",
        "blinking",
        "hide_the_pain",
    } <= people
    assert set(FIXED_CAST.values()) <= {"person", "dog", "cat", "creature", "nobody"}
    # Comics, the caption meme and the brain ladder have no cast to keep: the house roll still plays them.
    for format_id in ("comic_strip_3", "comic_grid_4", "classic_caption", "expanding_brain"):
        fmt = get_format(format_id)
        assert fmt is not None and format_id not in FIXED_CAST and not paints_homage(fmt)

    # No roll for a classic, whatever the joke: GPT paints the original's cast.
    drake = get_format("nope_yep")
    fine = get_format("this_is_fine")
    assert drake is not None and fine is not None
    for n in range(40):
        assert paint_cast(drake, f"joke {n}", None) == "person" and paint_cast(fine, f"joke {n}", None) == "dog"
    # The author can still ask for someone else.
    asked = ArtDirection(visual_style="x", note="make it a dog")
    assert paint_cast(drake, "joke", asked) == "dog"


def test_a_meme_of_animals_or_things_is_never_cast_with_people() -> None:
    def characters(format_id: str, *, named: bool = True, ask: str = "") -> str:
        fmt = get_format(format_id)
        assert fmt is not None
        art, idea = ArtDirection(visual_style="x", note=ask), pitch(format_id)
        kind = paint_cast(fmt, idea.premise, art)
        brief = paint_prompt(fmt, concept_build(fmt, idea), sch=None, art=art, concept=idea, cast_kind=kind, named=named)
        return brief.split("Characters:")[1].split("\n")[0]

    assert FIXED_CAST["dinosaur_comet"] == "creature" and FIXED_CAST["iceberg"] == "nobody"
    assert "The original meme's own cast" in characters("dinosaur_comet")
    # The description-only retry keeps the dinosaurs too, instead of asking for the house's cartoon people.
    assert "Exactly the animals" in characters("dinosaur_comet", named=False)
    assert "Nobody: no people" in characters("iceberg") and "Nobody: no people" in characters("iceberg", named=False)
    # The author can still ask for someone.
    assert "Recast" in characters("dinosaur_comet", ask="make them people")
    assert "one small onlooker, a cartoon cat" in characters("iceberg", ask="add a cat")


def test_the_office_and_linkedin_favorites_are_offered_only_when_painting() -> None:
    work = [f for f in ALL_FORMATS if f.family == "work"]
    assert len(work) == 29 and all(f.paint_only and f.fit_tags and f.signature for f in work)
    assert {"dinosaur_comet", "olympic_shooter", "same_picture", "trade_offer"} <= {f.id for f in work}
    assert "Office and LinkedIn favorites" in menu(painted=True) and "Office and LinkedIn favorites" not in menu()
    for fmt in work:
        words = DEMO_MEME_TEXTS[fmt.id]
        assert set(words) == {s.name for s in fmt.slots}, fmt.id
        assert all(len(words[s.name]) <= s.max_chars and (words[s.name] or s.optional) for s in fmt.slots), fmt.id
        assert fmt.id in MEME_REFERENCES, fmt.id


async def test_a_round_drawn_by_code_is_dealt_only_families_it_can_draw() -> None:
    for seed in range(12):
        llm = FakeLLM()
        await MemeMaker(llm, Settings()).make("", replace(POST, seed=seed), ART)
        card = next(row for row in llm.calls[0]["prompt"].splitlines() if row.startswith("- Family card"))
        assert "`chart`" in card and "`artifact`" in card and not re.search("`(classic|work|comic|caption)`", card)


def test_this_is_fine_is_painted_as_the_dog_it_is() -> None:
    fmt = get_format("this_is_fine")
    assert fmt is not None
    idea = pitch("this_is_fine")
    brief = paint_prompt(fmt, concept_build(fmt, idea), sch=None, art=ART, concept=idea, cast_kind="dog")
    assert "a cartoon dog" in brief and "Characters: The original meme's own cast" in brief
    assert "a person" not in brief.split("Characters:")[1].split("\n")[0]
    # An asked-for recast replaces who plays it, in the original's clothes and poses.
    recast = paint_prompt(fmt, concept_build(fmt, idea), sch=None, art=ART, concept=idea, cast_kind="cat")
    assert "Characters: Recast" in recast


@pytest.mark.parametrize("fmt", PAINT_ONLY, ids=lambda f: f.id)
def test_every_paintable_format_gets_a_brief_with_staging_for_every_role(fmt: object) -> None:
    format_id = fmt.id  # type: ignore[attr-defined]
    assert format_id in DEMO_MEME_TEXTS or fmt.paint_only or format_id.startswith("comic_")  # type: ignore[attr-defined]
    idea = pitch(format_id)
    kind = paint_cast(fmt, idea.premise, ART)  # type: ignore[arg-type]
    brief = paint_prompt(fmt, concept_build(fmt, idea), title="T", sch=None, art=ART, concept=idea, cast_kind=kind)  # type: ignore[arg-type]
    assert "Who does what, beat by beat:\n- " in brief and "The words, each in its place" in brief
    scene = scenes.SCENES[format_id]
    if scene.staged:
        for player in scene.players:
            assert player.who in brief, player.role
        for beat in scene.beats:
            assert f"- {beat.name} ({beat.camera})" in brief
        assert scene.must_keep in brief and scenes.SCENE_WINS in brief
        # The description-only brief keeps the whole scene and drops the name and the source.
        plain = paint_prompt(fmt, concept_build(fmt, idea), title="T", sch=None, art=ART, concept=idea, cast_kind=kind, named=False)  # type: ignore[arg-type]
        assert scenes.NAMED_MARK not in plain and scene.source not in plain and scene.setting in plain
        if scene.internet_name != fmt.name:  # type: ignore[attr-defined]
            assert f"'{scene.internet_name}'" not in plain


def test_code_drawn_and_paint_only_formats_are_all_covered() -> None:
    assert len(FORMATS) == 10 and len(PAINT_ONLY) == 57 and len(scenes.SCENES) == 67
    assert sum(1 for s in scenes.SCENES.values() if s.staged) == len(FAMOUS) + 1  # plus the caption meme's loose scene
