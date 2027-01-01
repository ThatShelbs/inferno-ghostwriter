"""The meme room: pitch jokes, make the best, let the judge compare them, and keep the best three.

1. **Pitch** (``MemeIdeas``): six or more concepts with final words, each quoting the passage it riffs on, shaped by
   seeded angle cards (``images/story.py``) so two runs differ.
2. **Rank** (``judge.rank_pitches``): one call scores the pitches as text and may punch up the winner's words.
3. **Make**: a pitch with people in it (``formats.PAINT_ONLY``: famous formats, comics, the caption meme) is painted
   whole by GPT, words included; a joke chart or artifact (``formats.FORMATS``) is drawn by code from the pitch with no
   model call. Code never draws a character: a joke that cannot be painted gives way to one code draws well, and when
   there is none the room pitches again for code (``_drawable``).
4. **Judge** (``judge.judge_sheet``): one vision call sees every candidate next to the original meme from the author's
   reference library, says what each reads as, checks the lettering, scores it and names one fix.
5. **Refine and offer**: the best get their fix (one call each, at once; a misspelled winner always does) and
   ``image_finalists`` are kept; the author swaps between them with no model call.

**The scene bible** (``scenes.py``) is what keeps a famous format recognizable. The writers get why each format works
and how far a remix may go (and name their one ``remix``); the painter gets the original's whole scene, its internet
name and, from the reference library, the original itself, and paints its cast as a stylized cartoon homage
(``images/likeness.py``); the judge scores fidelity against the same scene, with or without a reference picture. A
famous format keeps its original's cast (``FIXED_CAST``). If the painter turns a homage brief down, one more painting
is tried from the description alone (no name, no original attached).

The meme's ``spec`` is a JSON state holding the pitches, the build and the scheme (plus ``painted`` for a painting), so
a redraw, *New idea* and edits never start from zero.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, TypedDict

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.images import board, casting, likeness, medium, paint_refs, raster
from inferno_ghostwriter.images.base import Drawn, ImageProviderError, draw_with_retry, gather_with_grace, guest_pitches, thumbnail_png
from inferno_ghostwriter.images.judge import Ranking, alt_from, judge_sheet, painted_kinds, rank_pitches, rejudge, skip_note, to_refine
from inferno_ghostwriter.images.memes import scenes
from inferno_ghostwriter.images.memes.compose import compose, scheme_for
from inferno_ghostwriter.images.memes.formats import (
    ALL_FORMATS,
    CODE_FAMILIES,
    FAMILIES,
    FAMOUS_FAMILIES,
    MemeFormat,
    build_spec,
    get_format,
    menu,
    paint_name,
)
from inferno_ghostwriter.images.memes.settings import configure as configure_settings
from inferno_ghostwriter.images.memes.specs import MemeBuild, MemeConcept, MemeDatum, MemeIdeas, MemeText
from inferno_ghostwriter.images.memes.taste import FormatTaste
from inferno_ghostwriter.images.memes.taste import note as taste_note
from inferno_ghostwriter.images.palettes import Scheme, from_id
from inferno_ghostwriter.images.palettes import pick as pick_colors
from inferno_ghostwriter.images.references import ReferenceLibrary, load_png
from inferno_ghostwriter.images.remix import ImprovementPlan, Tweak, variation_for
from inferno_ghostwriter.images.signals import JUDGING, PITCHING, REFINING, drawing, stage
from inferno_ghostwriter.images.story import IN_SYSTEM, anchored, deal, post_block, with_post
from inferno_ghostwriter.llm import LLM, SystemBlock
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.prompts import render

log = logging.getLogger(__name__)

STATE_VERSION = 2
MIN_PITCHES = 6
MADE_UP = "(data: entirely made up)"
PAINTED_BY = "Memes with people in them are painted by ChatGPT"
OLD_MEME = "This meme was made by an older version; click New idea to make one that can be edited."

HUMOR_GUIDE = {
    range(0, 3): "Dry and gentle: a wry chart joke, Venn or artifact; one quiet twist, nothing absurd.",
    range(3, 6): "Clever and relatable: one clean twist on something every practitioner has lived through.",
    range(6, 9): "Playful: famous formats, comics and puns are all welcome.",
    range(9, 11): "Go big: absurd escalation, shameless puns, callbacks to the post's running gags.",
}

# Formats whose original fixes who plays them (the scene bible's ``lead``): a famous format keeps its original's
# cast, so nothing is rolled for it. Comics and the caption meme are not here and roll the house cast.
FIXED_CAST = dict(scenes.PINNED_CAST)
# A homage brief that fails faster than this (seconds) was turned down, not timed out, and is worth one more try from
# the description alone; a painting that used up the painter's time limit is not painted twice.
RETRY_WITHIN = 300.0

Built = tuple[MemeBuild, bytes, int, int]
# A painting: what was drawn, the brief to store and who plays the main character.
Painted = tuple[Built, str, str]


@dataclass
class MemeContext:
    """What the meme room knows about the post."""

    title: str
    markdown: str
    voice_profile: str
    brief: str
    joke: str = ""
    callbacks: str = ""
    humor: int = 5
    # Formats this author's last memes used, newest first: the room avoids repeating them.
    recent_formats: tuple[str, ...] = ()
    # The post's formula as the room should read it (``writer.formulas.meme_note``); "" when none is in force.
    formula: str = ""
    # "closing" (the last image) or "opening" (the first image and thumbnail, see ``images.opening``).
    position: str = "closing"
    # For a closing meme when the post also opens with one (a meme sandwich): the opener's format and premise.
    opening: str = ""
    # Color schemes ("ramp:surface") this author's latest images used, newest first: a new one rotates away from them.
    recent_schemes: tuple[str, ...] = ()
    # The author's steer for this run ("more like the original", "about the deployment bit").
    note: str = ""
    # Seeds the angle cards; a new one each run keeps pitches fresh.
    seed: int | None = None
    # Which formats this author keeps and passes over, from their own memes (``memes/taste.py``).
    taste: FormatTaste = field(default_factory=FormatTaste)


def position_guide(post: MemeContext) -> str:
    """What the room is pitching: the closer, the closer of a meme sandwich, or the opener."""
    if post.position == "opening":
        return (
            "Pitch the opening meme for this post: the first thing a reader sees, and the post's thumbnail. It sets up the "
            "tension, pain or question the post resolves, so it must land for someone who has not read the post yet: no "
            "spoilers and no callbacks to things the post explains later. Favor formats that still read as a wide thumbnail. "
            "The post closes with its own meme, so save the big payoff for the ending."
        )
    if post.position == "body":
        return (
            "Pitch a meme for the middle of this post. It sits beside a passage that the brief describes, so it must "
            "land for a reader who has just read that passage and make the point of that passage funnier or clearer, "
            "without giving away the ending. The post still closes with its own meme."
        )
    if post.opening:
        return (
            "Pitch the closing meme for this post. The post also opens with a meme, so this is a meme sandwich. The opener: "
            f"{post.opening}. Use a different format family from the opener and never repeat its joke; the best closer pays "
            "it off (a bookend) now that the reader has the whole story."
        )
    return "Pitch the closing meme for this post."


@dataclass
class ArtDirection:
    """How the drawings should look."""

    visual_style: str
    brand: str = ""
    image_guidance: str = ""
    palette: tuple[str, ...] = ()
    # A redraw's critique and twists (see images/remix.py), and the cast it asks for ("" = the house cast).
    improvement: ImprovementPlan | None = None
    tweaks: tuple[Tweak, ...] = ()
    cast: str = ""
    # The author's edit instructions for the image being redrawn: when set, a redraw builds on the edited picture.
    edits: tuple[str, ...] = ()
    # The author's steer for this redraw, in their words.
    note: str = ""
    # A style reference the author attached ("make it like this"), as PNG bytes.
    reference: bytes | None = None
    # For GPT paintings: the author's or brand kit's own visual style ("" = the house look, never a house default), the
    # brand kit's recurring motif and the author's own words about images (their voice profile's Images section).
    paint_style: str = ""
    motif: str = ""
    taste: str = ""
    # A house scheme the post (or its series) pins: every image is drawn in this ramp and on this surface ("" = rotate).
    ramp: str = ""
    surface: str = ""


# The meme room returns the shared result type.
MemeResult = Drawn


def humor_guide(level: int) -> str:
    return next(text for span, text in HUMOR_GUIDE.items() if max(0, min(10, level)) in span)


def voice_section(voice_profile: str, heading: str) -> str:
    """The body of the voice profile's ``## <heading>...`` section ('' when there is none)."""
    match = re.search(rf"^##\s+{heading}.*?$(.*?)(?=^##\s|\Z)", voice_profile, flags=re.MULTILINE | re.DOTALL)
    return match.group(1).strip() if match else ""


def plan_callbacks(plan: dict[str, Any] | None) -> str:
    """The plan's running jokes and key concepts: the best raw material for a closing callback."""
    lines = []
    for item in (plan or {}).get("callbacks") or []:
        if isinstance(item, dict) and item.get("idea"):
            kind = "Running joke" if item.get("kind") == "running_joke" else "Key concept"
            payoff = f" (payoff: {item['payoff']})" if item.get("payoff") else ""
            lines.append(f"- {kind}: {item['idea']}{payoff}")
    return "\n".join(lines)


def load_state(spec: str) -> dict[str, Any] | None:
    """The meme's stored concepts and build, or None for older memes (plain SVG + captions)."""
    try:
        state = json.loads(spec) if spec else None
    except json.JSONDecodeError:
        return None
    return state if isinstance(state, dict) and state.get("version") == STATE_VERSION else None


def load_concepts(state: dict[str, Any]) -> list[MemeConcept]:
    """The stored pitches (older ones lack chart data, a caption or an anchor and get empty ones)."""
    return [MemeConcept.model_validate({"data": [], "caption": "", **c}) for c in state.get("concepts", [])]


def total(concept: MemeConcept) -> tuple[int, int]:
    s = concept.scores
    return (s.relevance + s.recognizability + s.surprise + s.clarity + s.voice_fit + s.standalone, s.relevance + s.clarity)


def panel_scores(state: dict[str, Any], count: int) -> list[float] | None:
    """The judge's score per stored concept (a joke it ruled out scores far below the rest), or None."""
    scores = (state.get("panel") or {}).get("scores")
    return [float(x) for x in scores] if isinstance(scores, list) and len(scores) == count else None


def ranking(state: dict[str, Any], skip: set[int] | None = None) -> list[int]:
    concepts = load_concepts(state)
    panel = panel_scores(state, len(concepts))
    usable = [i for i, c in enumerate(concepts) if i not in (skip or set()) and get_format(c.format)]
    return sorted(usable, key=lambda i: ((panel[i] if panel else 0), total(concepts[i])), reverse=True)


def punched_up(fmt: MemeFormat, concept: MemeConcept, punch: list[MemeText]) -> list[MemeText] | None:
    """The judge's sharper words, when they cover every required slot and fit every limit; else None."""
    words = {t.slot: t.text.strip() for t in punch}
    old = {t.slot: t for t in concept.texts}
    texts = []
    for slot in fmt.slots:
        text = words.get(slot.name, "")
        if not text and not slot.optional:
            return None
        if len(text) > slot.max_chars:
            return None
        if text:
            texts.append(MemeText(slot=slot.name, text=text, speaker=old[slot.name].speaker if slot.name in old else ""))
    return texts


def validate(fmt: MemeFormat, build: MemeBuild) -> tuple[list[str], list[str]]:
    """(blocking problems, style problems). Overlong text still renders (it is shrunk to fit) but reads worse."""
    texts = {t.slot: t.text.strip() for t in build.texts}
    blocking, style = [], []
    for slot in fmt.slots:
        text = texts.get(slot.name, "")
        if not text and not slot.optional:
            blocking.append(f"Text slot `{slot.name}` is empty.")
        elif len(text) > slot.max_chars * 1.25:
            style.append(f"Text slot `{slot.name}` has {len(text)} characters; the limit is {slot.max_chars}.")
    if fmt.id in ("joke_pie_3d", "joke_pie", "joke_bar") and sum(1 for d in build.data if d.value > 0) < 2:
        blocking.append("The chart needs 2-6 entries with positive values in `data`.")
    if fmt.id == "spurious_correlation" and len({d.series for d in build.data}) < 2:
        blocking.append("The correlation chart needs two series ('a' and 'b') in `data`.")
    return blocking, style


def scheme_of(state: dict[str, Any] | None, palette: tuple[str, ...]) -> Scheme:
    """The colors a meme is drawn in: a brand palette first, then the stored scheme, then the house default."""
    return scheme_for(palette, from_id(str((state or {}).get("scheme") or "")))


def pick_scheme(post: MemeContext, palette: tuple[str, ...], avoid: str = "", *, ramp: str = "", surface: str = "") -> Scheme:
    """A new meme's colors: the brand palette, else the post's pinned scheme, else a ramp and surface the author's latest
    images did not use."""
    return pick_colors(palette, post.recent_schemes, ramp=ramp or None, surface=surface or None, avoid=[avoid] if avoid else ())


def render_build(fmt: MemeFormat, build: MemeBuild, palette: tuple[str, ...] = (), sch: Scheme | None = None) -> tuple[bytes, int, int]:
    return compose(fmt, {t.slot: t for t in build.texts}, build.data, palette=palette, sch=sch)


def alt_text(fmt: MemeFormat, texts: list[MemeText], data: list[MemeDatum]) -> str:
    """Alt text written from the meme's own parts, so it is always right: the format, what it looks like and every word."""
    words = " / ".join(t.text.strip() for t in texts if t.text.strip())
    chart = "; ".join(f"{d.label}: {d.value:g}" for d in data)
    looks = f" {fmt.recognizable}" if fmt.family in FAMOUS_FAMILIES else ""
    return f"{fmt.name} meme.{looks} Text: {words}." + (f" Data: {chart}." if chart else "")


def concept_build(fmt: MemeFormat, concept: MemeConcept) -> MemeBuild:
    """A pitch already has its words, data, staging and caption."""
    return MemeBuild(
        texts=concept.texts,
        data=concept.data,
        alt=alt_text(fmt, concept.texts, concept.data),
        caption=concept.caption,
        staging=concept.staging,
    )


# At most this many painted candidates per meme (each is one GPT image generation).
MAX_PAINTED = 3
MISSPELLED = "Letter every word exactly as the brief quotes it: some words in the picture are misspelled or garbled."
# Said of a generated meme, never naming the maker (the judge is blind, see ``judge``): its words must be checked.
WORDS_CHECK = " (check every word is spelled exactly as quoted)"


def paint_failed(what: str = "") -> str:
    """The author's message when a meme with people in it could not be painted: why, and what works now."""
    return raster.failed(what or PAINTED_BY, "Redraw to try again, or pick a chart or artifact joke under Ideas.")


class _OriginalCast(TypedDict):
    homage: bool
    present: frozenset[str]


def _original_cast(format_id: str) -> _OriginalCast:
    """What ``casting.requested_kind`` must know about a format: whether its cast is a famous original's, and which
    animals besides its lead that original already has (the cat of Yelling at the cat)."""
    scene = scenes.scene_for(format_id)
    if scene is None or format_id not in FIXED_CAST:
        return {"homage": False, "present": frozenset()}
    animals = casting.animals_in(" ".join(f"{p.role} {p.who}" for p in scene.players))
    return {"homage": True, "present": animals - {FIXED_CAST[format_id]}}


def paint_cast(fmt: MemeFormat, premise: str, art: ArtDirection | None) -> str:
    """Who plays a painted meme's main character: what the author asked for, else the original's own cast for a famous
    format (``FIXED_CAST``), else the house cast's roll for a comic or a caption meme (people, now and then a robot; an
    animal or a ghost only when asked)."""
    ask = casting.requested_kind(
        cast=art.cast if art else "",
        note=art.note if art else "",
        tweak_ids=[t.id for t in (art.tweaks if art else ()) if t.dimension == "cast"],
        edits=art.edits if art else (),
        **_original_cast(fmt.id),
    )
    if not ask and fmt.id in FIXED_CAST:
        return FIXED_CAST[fmt.id]
    return casting.paint_kind(f"meme:{fmt.id}:{premise}", ask)


def _who(fmt: MemeFormat, build: MemeBuild) -> str:
    """How every role is staged, beat by beat, without saying who plays it (the cast line does): a comic's own staging
    lines, else the original's scene (``scenes.staging``). "" for a pitch that leaves it to its art direction."""
    if lines := [line.strip() for line in build.staging if line.strip()]:
        return "\n".join(f"- Panel {n}: {line}" for n, line in enumerate(lines, 1))
    scene = scenes.scene_for(fmt.id)
    return "\n".join(scenes.staging(scene)) if scene is not None and scene.staged else ""


def _lettering(fmt: MemeFormat, build: MemeBuild) -> str:
    """Every word of the meme, quoted, with its place (and for a comic, who says it)."""
    texts = {t.slot: t for t in build.texts}
    lines = []
    for slot in fmt.slots:
        text = texts.get(slot.name)
        if text is None or not text.text.strip():
            continue
        side = text.speaker.strip().lower()
        said = f", said by the character on the {side}" if slot.bubble and side in ("left", "right") else ""
        lines.append(f'- {slot.name} ({slot.hint.rstrip(".")}{said}): "{text.text.strip()}"')
    return "\n".join(lines)


def paints_homage(fmt: MemeFormat) -> bool:
    """Whether a painting of this format is a homage of a famous original (its cast is the original's)."""
    return fmt.id in FIXED_CAST


def paint_prompt(
    fmt: MemeFormat,
    build: MemeBuild,
    *,
    title: str = "",
    sch: Scheme | None,
    art: ArtDirection,
    concept: MemeConcept | None = None,
    cast_kind: str = "person",
    named: bool = True,
) -> str:
    """The painting brief for a whole meme: the format as the internet knows it, the original's scene from the scene
    bible (setting, light, who is in it, every beat's camera and staging), the joke and its one remix, and every word
    quoted exactly in its place.

    A famous format is painted as a homage of its original's cast (``likeness.HOMAGE``). ``named=False`` is the
    description-only brief tried when the painter turns that down: the same scene with no meme name, no source and
    our own cast."""
    words = _lettering(fmt, build)
    who = _who(fmt, build)
    scene = scenes.scene_for(fmt.id)
    staged = scene is not None and scene.staged
    homage = named and paints_homage(fmt)
    original = scenes.look(fmt.id, named=named) if staged else ""
    remix = concept.remix.strip() if concept else ""
    subject = (
        f"A meme in the '{paint_name(fmt, named=named)}' format"
        + (f", for a technical blog post titled '{title}'" if title else "")
        + (
            f". It must read at a glance as the original, used exactly the way the internet uses it.\n{original}"
            if staged
            else f". The format, used exactly the way the internet uses it: {fmt.recognizable}"
        )
        + (f"\nWhat must read: {'; '.join(fmt.signature)}." if fmt.signature and not staged else "")
        + (f"\nWho does what, beat by beat:\n{who}" if who else "")
        + (f"\n{scenes.guard(fmt.id)}\n{scenes.SCENE_WINS}" if staged else "")
        + (f"\nThe joke: {concept.premise}" if concept and concept.premise else "")
        + (f" (it pays off: {concept.callback})" if concept and concept.callback else "")
        + (f"\nThe remix, the one change from the original: {remix}" if remix else "")
        + f"\nThe words, each in its place in the format, lettered exactly:\n{words}"
    )
    width, height = fmt.size
    lead = FIXED_CAST.get(fmt.id, "person")
    return raster.prompt_for(
        subject,
        shape=raster.aspect(width, height),
        look="meme",
        scheme=sch,
        palette=art.palette,
        style=art.paint_style,
        motif=art.motif,
        taste=art.taste,
        cast=casting.homage_cast_line(cast_kind, lead) if homage else casting.cast_line(cast_kind),
        art_direction=concept.art_direction if concept else "",
        rules=raster.MEME_HOMAGE_RULES if homage else "",
    )


@dataclass
class _Candidate:
    index: int
    concept: MemeConcept
    fmt: MemeFormat
    built: Built
    reads_as: str = ""
    score: float | None = None
    fix: str = ""
    extra: dict[str, Any] = field(default_factory=dict)
    # The painting prompt when GPT painted this candidate ("" when code drew it), and who plays its main character.
    prompt: str = ""
    cast: str = ""


class MemeMaker:
    def __init__(self, llm: LLM, settings: Settings) -> None:
        self.llm = llm
        self.settings = settings
        self.system = [SystemBlock(render("meme_system", homage=likeness.HOMAGE), cache=True, ttl="1h")]
        # The pitch rooms also carry the whole format menu (21-27 kB, the same for every post) in that cached block, one
        # per medium (painting opens the formats with people in them), instead of re-sending it in every pitch prompt.
        self._pitch_systems = {
            painted: [SystemBlock(self.system[0].text + "\n\n## The meme formats\n" + menu(None, painted=painted), cache=True, ttl="1h")]
            for painted in (False, True)
        }
        self.references = ReferenceLibrary(settings.image_reference_dir)
        configure_settings(settings.image_reference_dir)

    async def make(
        self,
        spec: str,
        post: MemeContext,
        art: ArtDirection,
        *,
        redraw: bool = False,
        rethink: bool = False,
        meme_format: str | None = None,
        concept_index: int | None = None,
        finalists: bool = True,
        pitch: bool = False,
        usage: UsageSink | None = None,
    ) -> MemeResult:
        """Make the meme.

        A fresh meme, a rethink that ran out of pitches, or another ``meme_format`` pitches again and runs the whole
        room (make, judge, refine, finalists); ``finalists=False`` makes only the best pitch (used for an opening meme,
        which the opening room judges). ``concept_index`` makes that stored pitch; a redraw makes the same joke again;
        ``pitch`` pitches a new round. New rounds are added to the board (``images/board.py``), never swapped in.

        What the author asked for (a format, a pitch, the same joke again) is made or fails with the reason, so the
        picture on show stays; only a joke the room chose itself may give way to one code can draw."""
        state = load_state(spec)
        explicit = get_format(meme_format) if meme_format else None
        online = await raster.can_paint(self.llm)
        if explicit is not None and explicit.paint_only and not online:
            raise ImageProviderError(paint_failed(f"Only ChatGPT paints the {explicit.name!r} meme"))
        # Known before pitching (a stable roll), so the writers' room knows whether GPT will paint the meme.
        will_paint = explicit.paint_only if explicit is not None else await self._will_paint(post)
        index: int | None = None
        same = False
        if concept_index is not None:
            if state is None or not 0 <= concept_index < len(state.get("concepts", [])):
                raise ImageProviderError("That idea is no longer available. Click New idea for fresh pitches.")
            index = concept_index
        elif state is not None and state.get("brief") == post.brief and not meme_format and not pitch and (redraw or rethink):
            if rethink:
                formats = [str(c.get("format", "")) for c in state.get("concepts", [])]
                order = [i for i in ranking(state, set(state.get("tried", []))) if online or not _paint_only(formats[i])]
            else:
                order = ranking(state)
                same = bool(order)
                if state.get("chosen") in order:
                    order = [state["chosen"]]
            index = order[0] if order else None
        if index is None:
            if state is not None and state.get("brief") == post.brief:
                state = await self._ideate_more(state, post, meme_format, usage, painted=will_paint)
            else:
                state = await self._ideate(post, meme_format, [], usage, painted=will_paint)
        assert state is not None
        new = list(state.pop("_new", None) or [])

        state.pop("fallback_from", None)
        state.pop("review", None)
        previous_scheme = str(state.get("scheme") or "")
        sch = pick_scheme(post, art.palette, avoid=previous_scheme if (redraw or rethink) else "", ramp=art.ramp, surface=art.surface)
        state["scheme"] = sch.id
        if index is None and finalists:
            return await self._run(state, post, art, sch, usage, among=new, painted=will_paint, only=explicit)

        chosen_by_room = index is None and explicit is None
        if index is None:
            order = ranking(state)
            index = next(iter([i for i in order if i in set(new)] or order), None)
        concepts = load_concepts(state)
        fmt = get_format(concepts[index].format) if index is not None else None
        if index is None or fmt is None:
            raise ImageProviderError("No meme idea could be made. Click New idea for fresh pitches.")
        concept = concepts[index]
        # A redraw of an edited meme keeps the edits: its current words are the starting point.
        current = state.get("build") if art.edits and same else None
        build = MemeBuild.model_validate(current) if current else concept_build(fmt, concept)
        twist = self._remix_instruction(art) if same and (art.improvement or art.tweaks or art.note or art.cast) else ""
        state["tried"] = sorted({*state.get("tried", []), index})
        if fmt.paint_only:
            prompt, kind = stored_painting(state, art) if same else ("", "")
            painting = await self._paint(
                fmt, build, post.title, sch, art, concept=concept, prompt=prompt, cast_kind=kind, note=twist, usage=usage
            )
            if painting is not None:
                state["chosen"] = index
                return self._finish(state, fmt, painting[0], art, painted=painting[1], painted_cast=painting[2])
        elif (built := self._draw(fmt, build, art, sch)) is not None:
            if twist:  # the redraw's critique and twist reach a code-drawn meme through its words and data
                built = await self._revise(fmt, built[0], twist, art, usage, sch) or built
            state["chosen"] = index
            return self._finish(state, fmt, built, art)
        if chosen_by_room:
            for other in ranking(state, {index}):
                other_fmt = get_format(concepts[other].format)
                built = self._draw(other_fmt, concept_build(other_fmt, concepts[other]), art, sch) if other_fmt else None
                if other_fmt is not None and built is not None:
                    state.update(chosen=other, tried=sorted({*state["tried"], other}), fallback_from=fmt.id)
                    return self._finish(state, other_fmt, built, art)
        raise ImageProviderError(paint_failed() if fmt.paint_only else "This idea could not be drawn. Pick another one under Ideas.")

    @staticmethod
    def _paint_seed(post: MemeContext) -> str:
        return f"meme:{post.position}:{post.title}"

    async def _will_paint(self, post: MemeContext) -> bool:
        """Whether the room pitches memes GPT paints (signed in, and the meme share's roll says so)."""
        return await raster.use_native(self.llm, self.settings, self._paint_seed(post), "meme")

    async def _paint(
        self,
        fmt: MemeFormat,
        build: MemeBuild,
        title: str,
        sch: Scheme | None,
        art: ArtDirection,
        *,
        concept: MemeConcept | None = None,
        prompt: str = "",
        cast_kind: str = "",
        note: str = "",
        current: bytes | None = None,
        usage: UsageSink | None,
    ) -> Painted | None:
        """GPT paints the whole meme from ``build`` (or from a stored ``prompt``); returns what was painted, the prompt
        to store and who plays the main character, or None when painting is off or fails. ``note`` with ``current``
        changes that picture; otherwise GPT also sees the format's setting and the house style sheets, and with a brief
        that names its original the original meme itself (its composition, never its pixels or words).

        A homage brief the painter turns down gets one more try from the description alone: no meme name, no original
        attached, our own cast. A refusal cannot be told from
        another failure, except by the clock: a painting that ran out of time (``RETRY_WITHIN``) is not tried again."""
        kind = cast_kind or paint_cast(fmt, concept.premise if concept else build.alt, art)
        base = prompt or paint_prompt(fmt, build, title=title, sch=sch, art=art, concept=concept, cast_kind=kind)

        async def attempt(brief: str) -> tuple[bytes, int, int] | None:
            library = paint_refs.for_painting(
                self.settings, "meme", cast_kind=kind, meme_format=fmt.id, composition=scenes.names_original(brief)
            )
            text, shown = raster.change_request(brief, note=note, current=current, reference=art.reference, library=library, kept=art.edits)
            return await raster.paint(self.llm, text, attachments=shown, usage=usage)

        started = time.monotonic()
        painted = await attempt(base)
        quick = time.monotonic() - started < RETRY_WITHIN
        if painted is None and quick and likeness.is_homage(base) and await raster.can_paint(self.llm):
            log.info("Meme %s: the homage brief was not painted; trying the description alone.", fmt.id)
            base = paint_prompt(fmt, build, title=title, sch=sch, art=art, concept=concept, cast_kind=kind, named=False)
            painted = await attempt(base)
        if painted is None:
            return None
        png, width, height = painted
        return (build, png, width, height), base, kind

    async def _run(
        self,
        state: dict[str, Any],
        post: MemeContext,
        art: ArtDirection,
        sch: Scheme,
        usage: UsageSink | None,
        *,
        among: list[int] | None = None,
        painted: bool = False,
        only: MemeFormat | None = None,
    ) -> MemeResult:
        """Make the best pitches, let the judge compare them with the originals, refine the best and keep them.

        ``among`` limits the candidates to those pitches (a new round added to the board). With ``painted`` (decided
        before pitching) GPT paints the best pitches with people in them, and code adds its best chart or artifact joke
        only when the pitch judge put it ahead of every one of those. When no painting comes back, code's own jokes stand
        in (a new round of them if the board has none), unless the author asked for this format (``only``)."""
        concepts = load_concepts(state)
        limit = max(1, self.settings.image_candidates)
        order = ranking(state)
        if among:
            order = [i for i in order if i in set(among)] or order
        drawn: list[_Candidate] = []
        fits = [i for i in order if _paint_only(concepts[i].format) and any(t.text.strip() for t in concepts[i].texts)]
        if fits and painted:
            chosen = fits[: min(limit, MAX_PAINTED)]
            ahead = order[: order.index(chosen[0])]
            await drawing(len(chosen) + bool(ahead))
            made = await gather_with_grace(
                [
                    self._paint(f, concept_build(f, concepts[i]), post.title, sch, art, concept=concepts[i], usage=usage)
                    for i in chosen
                    if (f := get_format(concepts[i].format)) is not None
                ]
            )
            for i, one in zip(chosen, made, strict=True):
                f = get_format(concepts[i].format)
                if one is not None and f is not None:
                    drawn.append(_Candidate(i, concepts[i], f, one[0], prompt=one[1], cast=one[2]))
            if drawn:
                drawn += self._drawable(concepts, ahead, art, sch, 1)
            elif only is not None:
                raise ImageProviderError(paint_failed(f"Only ChatGPT paints the {only.name!r} meme"))
            else:
                state["fallback_from"] = concepts[chosen[0]].format
        else:
            await drawing(min(len(order), limit) or 1)
        if not drawn:
            drawn = self._drawable(concepts, order, art, sch, limit)
        if not drawn and only is None:
            log.info("No pitch could be made; pitching jokes that code draws.")
            state = await self._ideate_more(state, post, None, usage, painted=False)
            concepts, fresh = load_concepts(state), set(state.pop("_new", None) or [])
            drawn = self._drawable(concepts, [i for i in ranking(state) if i in fresh], art, sch, limit)
        if not drawn:
            message = paint_failed() if fits and painted else "No meme idea could be made. Click New idea for fresh pitches."
            raise ImageProviderError(message)

        keep = max(1, self.settings.image_finalists)
        refs, ref_note = self._meme_references([c.fmt.id for c in drawn])
        if art.reference is not None:
            refs, ref_note = [*refs, art.reference], (ref_note + "; " if ref_note else "") + "the last one is the author's style reference"
        await stage(*JUDGING)
        shared = post_block(post.markdown)
        lines = [
            f"[{c.fmt.name}] {c.concept.premise}"
            + (f" (remix asked for: {c.concept.remix.strip()})" if c.concept.remix.strip() else "")
            + (WORDS_CHECK if c.prompt else "")
            for c in drawn
        ]
        names = {c.fmt.id: c.fmt.name for c in drawn}
        sheet = await judge_sheet(
            self.llm,
            self.settings,
            context=self._context(post),
            candidates=lines,
            pngs=[thumbnail_png(c.built[1]) for c in drawn],
            references=refs,
            reference_note=ref_note,
            kinds=painted_kinds(["meme"] * len(drawn), [bool(c.prompt) for c in drawn]),
            usage=usage,
            post=shared,
            checklist=scenes.checklist([c.fmt.id for c in drawn], names),
        )
        if sheet is not None:
            for k, cand in enumerate(drawn):
                cand.score, cand.reads_as, cand.fix = round(sheet.scores[k], 2), sheet.reads_as[k], sheet.fixes[k]
            # A painting with a misspelled word never outranks one that is spelled right.
            order = sorted(sheet.order(), key=lambda k: bool(drawn[k].prompt) and not sheet.words_ok(k))[:keep]
            best = [drawn[k] for k in order]
            state["review"] = {"why": sheet.why, "candidates": [c.index for c in drawn], "fidelity": list(sheet.fidelity)}

            async def keep_better(cand: _Candidate, before: Built) -> None:
                """One small look at both versions, beside the original: the fix stays only if it helped (a fix that made
                it less like its original did not); the kept one gets its own score."""
                own_refs, own_note = self._meme_references([cand.fmt.id])
                second = await rejudge(
                    self.llm,
                    self.settings,
                    context=self._context(post),
                    candidate=lines[drawn.index(cand)],
                    fix=cand.fix,
                    before=before[1],
                    after=cand.built[1],
                    usage=usage,
                    post=shared,
                    references=own_refs,
                    reference_note=own_note,
                    checklist=scenes.checklist([cand.fmt.id], names),
                )
                if second is None:
                    return
                if not second.keep_after:
                    cand.built = before
                    cand.extra.pop("refined", None)
                cand.score, cand.reads_as = second.score, second.reads_as or cand.reads_as

            async def refine(cand: _Candidate) -> None:
                before = cand.built
                await improve(cand)
                if cand.built is not before:
                    await keep_better(cand, before)

            async def improve(cand: _Candidate) -> None:
                if cand.fix and cand.prompt:
                    again = await self._paint(
                        cand.fmt,
                        cand.built[0],
                        post.title,
                        sch,
                        art,
                        concept=cand.concept,
                        prompt=cand.prompt,
                        cast_kind=cand.cast,
                        note=cand.fix,
                        current=cand.built[1],
                        usage=usage,
                    )
                    if again is not None:
                        cand.built = again[0]
                        cand.extra["refined"] = cand.fix
                    return
                if cand.fix:
                    fixed = await self._revise(cand.fmt, cand.built[0], cand.fix, art, usage, sch)
                    if fixed is not None:
                        cand.built = fixed
                        cand.extra["refined"] = cand.fix

            refining = to_refine(sheet.scores, order, self.settings)
            top = order[0]
            if drawn[top].prompt and not sheet.words_ok(top):  # every painting is misspelled: the winner is lettered again
                drawn[top].fix = f"{MISSPELLED} {drawn[top].fix}".strip()
                refining = list(dict.fromkeys([top, *refining]))
            if any(drawn[k].fix for k in refining):
                await stage(*REFINING)
            await asyncio.gather(*(refine(drawn[k]) for k in refining))
        else:
            best = drawn[:keep]
            state["review"] = {"skipped": True, "note": skip_note()}
        for cand in drawn:
            if cand.reads_as:
                state["concepts"][cand.index]["reads_as"] = cand.reads_as
        state["tried"] = sorted({*state.get("tried", []), *(c.index for c in best)})
        results = []
        for cand in best:
            snapshot = json.loads(json.dumps(state))
            snapshot["chosen"] = cand.index
            result = self._finish(snapshot, cand.fmt, cand.built, art, painted=cand.prompt, painted_cast=cand.cast)
            label = raster.shown_label(f"{cand.fmt.name}: {cand.concept.premise}", raster.PROVIDER if cand.prompt else "")
            result.label, result.score, result.reads_as = label, cand.score, cand.reads_as
            # The alt text says what the judge saw in the picture, then the meme's exact words.
            result.alt = alt_from(cand.reads_as, result.alt, words=True)
            result.fix = "" if cand.extra.get("refined") else cand.fix
            results.append(result)
        main = results[0]
        main.finalists = results if len(results) > 1 else []
        return main

    def _meme_references(self, format_ids: list[str]) -> tuple[list[bytes], str]:
        paths: list[Path] = []
        names: list[str] = []
        for fid in dict.fromkeys(format_ids):
            path = self.references.for_meme(fid)
            fmt = get_format(fid)
            if path is not None and fmt is not None and len(paths) < 4:
                paths.append(path)
                names.append(fmt.name)
        if not paths:
            return [], ""
        return load_png(paths, 768), "the original memes, in order: " + "; ".join(names)

    @staticmethod
    def _remix_instruction(art: ArtDirection) -> str:
        lines = [variation_for(art) or "This is a redraw: make it land harder."]
        if art.cast:
            lines.append(f"Recast it: {art.cast}")
        if art.note:
            lines.append(f"The author asked: {art.note}")
        lines.append("Keep the joke and the format; tighten the words only where it helps.")
        return "\n".join(lines)

    async def edit(
        self, spec: str, instruction: str, art: ArtDirection, *, usage: UsageSink | None = None, current_png: bytes | None = None
    ) -> MemeResult:
        """Change the current meme as the author asks ("make the cat look more smug"), keeping the rest: GPT changes a
        painted meme (shown ``current_png``), Claude the words and data of a chart or artifact joke. A meme with people
        that an older version drew by code is painted instead, from its words, with the change asked for."""
        state = load_state(spec)
        fmt = get_format(str((state or {}).get("format", "")))
        if state is None or fmt is None or not state.get("build"):
            raise ImageProviderError(OLD_MEME)
        current = MemeBuild.model_validate(state["build"])
        sch = scheme_of(state, art.palette)
        if fmt.paint_only:
            prompt, kind = stored_painting(state)
            again = await self._paint(
                fmt,
                current,
                "",
                sch,
                art,
                concept=chosen_concept(state),
                prompt=prompt,
                cast_kind=kind or casting.requested_kind(edits=[instruction], **_original_cast(fmt.id)),
                note=instruction,
                current=current_png if prompt else None,
                usage=usage,
            )
            if again is None:
                raise ImageProviderError(paint_failed("ChatGPT paints this meme"))
            return self._finish(state, fmt, again[0], art, painted=again[1], painted_cast=again[2])
        built = await self._revise(fmt, current, instruction, art, usage, sch)
        if built is None:
            raise ImageProviderError("Claude's edit could not be drawn. Try rewording the instruction.")
        return self._finish(state, fmt, built, art)

    async def reword(
        self, spec: str, words: dict[str, str], art: ArtDirection, *, current_png: bytes | None = None, usage: UsageSink | None = None
    ) -> MemeResult:
        """Set the meme's words as the author typed them and draw it again: no model call for a code-drawn meme, while
        GPT paints a painted one again with the new words (shown ``current_png``, so the rest stays)."""
        state = load_state(spec)
        fmt = get_format(str((state or {}).get("format", "")))
        if state is None or fmt is None or not state.get("build"):
            raise ImageProviderError(OLD_MEME)
        current = MemeBuild.model_validate(state["build"])
        old = {t.slot: t for t in current.texts}
        texts = [
            MemeText(
                slot=s.name,
                text=words.get(s.name, old[s.name].text if s.name in old else "").strip(),
                speaker=old[s.name].speaker if s.name in old else "",
            )
            for s in fmt.slots
        ]
        build = current.model_copy(update={"texts": texts, "alt": alt_text(fmt, texts, current.data)})
        blocking, _ = validate(fmt, build)
        if blocking:
            raise ImageProviderError(" ".join(blocking))
        sch = scheme_of(state, art.palette)
        if fmt.paint_only:
            # The words are part of the painting: paint it again with the new words quoted, keeping everything else.
            old_prompt, kind = stored_painting(state)
            concept = chosen_concept(state)
            prompt = paint_prompt(fmt, build, sch=sch, art=art, concept=concept, cast_kind=kind or "person") if old_prompt else ""
            note = "Replace the words with the ones quoted above, each in its place; keep the picture otherwise exactly as it is."
            again = await self._paint(
                fmt,
                build,
                "",
                sch,
                art,
                concept=concept,
                prompt=prompt,
                cast_kind=kind,
                note=note if old_prompt else "",
                current=current_png if old_prompt else None,
                usage=usage,
            )
            if again is None:
                raise ImageProviderError(paint_failed("ChatGPT paints this meme, words included"))
            return self._finish(state, fmt, again[0], art, painted=again[1], painted_cast=again[2])
        png, width, height = render_build(fmt, build, art.palette, sch)
        return self._finish(state, fmt, (build, png, width, height), art)

    def _finish(
        self,
        state: dict[str, Any],
        fmt: MemeFormat,
        built: Built,
        art: ArtDirection,
        *,
        painted: str = "",
        painted_cast: str = "",
    ) -> MemeResult:
        """The meme result; ``painted`` is the painting prompt when GPT painted ``built`` ("" when code drew it) and
        ``painted_cast`` who plays its main character."""
        build, png, width, height = built
        caption = build.caption.strip()
        if fmt.family == "chart" and build.data and not re.search(r"made up|illustrative|fake", caption, re.IGNORECASE):
            caption = f"{caption} {MADE_UP}".strip()
        state.update(format=fmt.id, build=build.model_dump())
        # The chosen pitch keeps the final words, so a redraw or the ideas board never brings back an older wording.
        chosen, pitches = state.get("chosen"), state.get("concepts", [])
        if isinstance(chosen, int) and 0 <= chosen < len(pitches) and pitches[chosen].get("format") == fmt.id:
            pitches[chosen]["texts"] = [t.model_dump() for t in build.texts if t.text.strip()]
        if painted:
            state["painted"] = {"prompt": painted, **({"cast": painted_cast} if painted_cast else {})}
        else:
            state.pop("painted", None)
        provider = raster.PROVIDER if painted else "vega-lite" if fmt.id == "spurious_correlation" else "claude-meme"
        return Drawn(png, width, height, provider, json.dumps(state), build.alt, caption)

    async def _ideate(
        self, post: MemeContext, only: str | None, exclude: list[str], usage: UsageSink | None, *, painted: bool = False
    ) -> dict[str, Any]:
        """Pitch a round. ``painted`` (GPT will paint the meme) opens the paint-only formats and asks for art direction."""
        await stage(*PITCHING)
        avoid = "\n".join(f"- {p}" for p in exclude)
        # A format this author keeps is not one to vary away from (``memes/taste.py``), as in the opening room.
        liked = set(post.taste.liked) if post.taste else set()
        names = {f.id: f.name for f in ALL_FORMATS}
        recent = ", ".join(n for n in post.recent_formats if n not in {names.get(i, i) for i in liked})
        opening = post.position == "opening"
        count = max(MIN_PITCHES, self.settings.image_candidates)
        seed = post.seed if post.seed is not None else random.randrange(1 << 30)
        # The angle cards only ask for families this round's menu offers.
        families = {f: label for f, label in FAMILIES.items() if painted or f in CODE_FAMILIES}
        prompt = render(
            "meme_ideas",
            position_guide=position_guide(post),
            title=post.title,
            joke=post.joke or "(none given)",
            callbacks=post.callbacks or "(none planned)",
            brief=post.brief
            or ("A joke that sets up the problem this post solves." if opening else "A funny, relevant joke that lands the ending."),
            humor=post.humor,
            humor_guide=humor_guide(post.humor),
            formula=f"\n{post.formula}\n" if post.formula else "",
            humor_section=voice_section(post.voice_profile, "Humor") or "(not described: use dry, specific, good-natured humor)",
            # The post (its ending word for word, where callbacks pay off) is in the cached system prompt.
            post=IN_SYSTEM,
            menu=MENU_IN_SYSTEM,
            medium=medium.meme_note(painted),
            mix=medium.meme_mix(painted, post.humor),
            count=count,
            cards="" if only else deal(post.markdown, seed=seed, families=families, humor=post.humor),
            note=f"\nThe author's direction for this meme: {post.note}\n" if post.note else "",
            constraint=f"\nOnly use the format `{only}`: all {count} concepts must use it, each with a different joke.\n" if only else "",
            exclude=f"\nThese premises were already used; pitch different jokes:\n{avoid}\n" if exclude else "",
            recent=(
                f"\nThis author's last memes used: {recent}. Readers notice a repeated format, so prefer other formats "
                "unless one of these is clearly the funniest fit.\n"
                if recent and not only
                else ""
            )
            + ("" if only else taste_note(post.taste, {f.id: f.name for f in ALL_FORMATS})),
        )
        system = with_post(self._pitch_systems[painted], post.markdown)
        ideas = await self.llm.structured(
            task="meme ideas",
            system=system,
            prompt=prompt,
            schema=MemeIdeas,
            effort=self.settings.effort_meme_ideas,
            max_tokens=20000,
            usage=usage,
        )
        concepts = [c.model_copy(update={"format": only}) for c in ideas.concepts] if only else list(ideas.concepts)
        concepts = [_for_medium(c, painted) for c in concepts if painted or not _paint_only(c.format)]
        if not concepts:
            raise ImageProviderError("Claude did not pitch any meme ideas. Click New idea to try again.")
        if self.settings.secondary.ideation:
            used = {c.premise.strip().casefold() for c in concepts}
            pitch = (
                prompt + "\n\nFor this guest round pitch two alternative jokes. Keep the format constraint if present. "
                "Avoid these existing premises:\n" + "\n".join(f"- {c.premise}" for c in concepts)
            )
            for guest in await guest_pitches(
                self.llm, self.settings, task="meme ideas", system=system, prompt=pitch, schema=MemeIdeas, usage=usage
            ):
                for concept in guest.concepts[:2]:
                    key = concept.premise.strip().casefold()
                    if (
                        key
                        and key not in used
                        and get_format(only or concept.format)
                        and (painted or not _paint_only(only or concept.format))
                    ):
                        used.add(key)
                        concepts.append(_for_medium(concept.model_copy(update={"format": only}) if only else concept, painted))
        state: dict[str, Any] = {"version": STATE_VERSION, "brief": post.brief, "tried": [], "seed": seed}
        ranking_ = await rank_pitches(
            self.llm,
            self.settings,
            context=self._context(post),
            candidates=self._pitch_lines(concepts),
            punch_up=True,
            usage=usage,
            post=post_block(post.markdown),
        )
        entries = [c.model_dump() for c in concepts]
        for i, concept in enumerate(concepts):
            entries[i]["anchored"] = anchored(concept.anchor, post.markdown)
        scores = self._scores(concepts, entries, ranking_, post.taste)
        chosen = max(range(len(concepts)), key=lambda i: (scores[i], total(concepts[i])))
        words = None
        fmt = get_format(concepts[chosen].format)
        if ranking_ is not None and ranking_.punch_for == chosen and fmt is not None and ranking_.punch_up:
            words = punched_up(fmt, concepts[chosen], [MemeText(slot=w.slot, text=w.text, speaker="") for w in ranking_.punch_up])
        if words is not None:
            entries[chosen]["texts"] = [w.model_dump() for w in words]
        state["panel"] = {
            "scores": scores,
            "notes": [ranking_.notes[i] if ranking_ else "" for i in range(len(concepts))],
            "vetoed": sorted(ranking_.vetoed) if ranking_ else [],
            "punched_up": words is not None,
        }
        why = ranking_.notes[chosen] if ranking_ and ranking_.notes[chosen] else ideas.why
        state.update(concepts=entries, chosen=chosen, why=why)
        if post.taste:  # said on the card, so the nudge is never silent
            state["taste"] = {"liked": list(post.taste.liked), "passed": list(post.taste.passed)}
        return state

    async def _ideate_more(
        self, state: dict[str, Any], post: MemeContext, only: str | None, usage: UsageSink | None, *, painted: bool = False
    ) -> dict[str, Any]:
        """Pitch a new round and add it to the board; earlier pitches keep their place, marks and scores."""
        old = list(state.get("concepts", []))
        fresh = await self._ideate(post, only, [str(c.get("premise") or "") for c in old], usage, painted=painted)
        chosen = state.get("chosen")
        keep = {*state.get("tried", []), *([chosen] if isinstance(chosen, int) else [])}
        entries, mapping, new = board.merge(old, fresh["concepts"], keep=keep)
        survivors = sorted(mapping, key=mapping.__getitem__)
        old_panel, new_panel = state.get("panel") or {}, fresh.get("panel") or {}
        old_scores = panel_scores(state, len(old)) or [0.0] * len(old)
        old_notes = [*(str(n) for n in old_panel.get("notes") or []), *[""] * len(old)]
        offset = len(survivors)
        return {
            **state,
            "seed": fresh.get("seed"),
            "why": fresh.get("why", ""),
            "concepts": entries,
            "tried": board.remap(state.get("tried", []), mapping),
            "chosen": board.remap_one(chosen, mapping),
            "panel": {
                "scores": [old_scores[i] for i in survivors] + list(new_panel.get("scores") or [0.0] * len(new)),
                "notes": [old_notes[i] for i in survivors] + [str(n) for n in new_panel.get("notes") or [""] * len(new)],
                "vetoed": board.remap(old_panel.get("vetoed") or [], mapping) + [offset + int(v) for v in new_panel.get("vetoed") or []],
                "punched_up": bool(new_panel.get("punched_up")),
            },
            "_new": new,
        }

    @staticmethod
    def _scores(
        concepts: list[MemeConcept], entries: list[dict[str, Any]], ranking_: Ranking | None, taste: FormatTaste | None = None
    ) -> list[float]:
        """One score per pitch: the judge's (writers' own as a stand-in), with vetoed and unanchored pitches last, nudged
        by the formats this author keeps or passes over (``memes/taste.py``)."""
        scores = []
        for i, concept in enumerate(concepts):
            score = ranking_.totals[i] if ranking_ else total(concept)[0] / 3
            if taste is not None:
                score += taste.nudge(concept.format)
            if ranking_ and i in ranking_.vetoed:
                score -= 100
            if not entries[i]["anchored"]:
                score -= 50
            if not get_format(concept.format):
                score -= 200
            scores.append(round(score, 2))
        return scores

    def _pitch_lines(self, concepts: list[MemeConcept]) -> list[str]:
        lines = []
        for c in concepts:
            fmt = get_format(c.format)
            words = " | ".join(f"{t.slot}: {t.text}" for t in c.texts if t.text.strip())
            data = "; ".join(f"{d.label}: {d.value:g}" for d in c.data)
            lines.append(
                f"[{fmt.name if fmt else c.format}] {c.premise}\n   Riffs on: {c.anchor or c.callback}\n   Words: {words}"
                + (f"\n   Remix of the original: {c.remix.strip()}" if c.remix.strip() else "")
                + (f"\n   Chart data: {data}" if data else "")
                + (f"\n   Format limits: {', '.join(f'{sl.name} <= {sl.max_chars}' for sl in fmt.slots)}" if fmt else "")
            )
        return lines

    def _context(self, post: MemeContext) -> str:
        humor = voice_section(post.voice_profile, "Humor") or "(dry, specific, good-natured)"
        return (
            f"{position_guide(post)}\n\nPost title: {post.title}\nHumor level {post.humor}/10: {humor_guide(post.humor)}\n"
            f"The author's sense of humor:\n<humor>\n{humor}\n</humor>\n"
            + (f"The author asked: {post.note}\n" if post.note else "")
            + (
                "The post is in the system prompt; this meme opens it."
                if post.position == "opening"
                else "The post is in the system prompt."
            )
        )

    @staticmethod
    def _draw(fmt: MemeFormat, build: MemeBuild, art: ArtDirection, sch: Scheme | None) -> Built | None:
        """A chart or artifact joke drawn by code; None when it is not ready to draw, or has people in it."""
        if fmt.paint_only or validate(fmt, build)[0]:
            return None
        try:
            return (build, *render_build(fmt, build, art.palette, sch))
        except ImageProviderError:
            return None

    def _drawable(self, concepts: list[MemeConcept], order: list[int], art: ArtDirection, sch: Scheme, limit: int) -> list[_Candidate]:
        """The best pitches code can draw, at most ``limit``, in rank order."""
        out: list[_Candidate] = []
        for i in order:
            fmt = get_format(concepts[i].format)
            built = self._draw(fmt, concept_build(fmt, concepts[i]), art, sch) if fmt else None
            if fmt is not None and built is not None:
                out.append(_Candidate(i, concepts[i], fmt, built))
            if len(out) >= limit:
                break
        return out

    async def _revise(
        self, fmt: MemeFormat, current: MemeBuild, instruction: str, art: ArtDirection, usage: UsageSink | None, sch: Scheme | None = None
    ) -> Built | None:
        """Change a built meme's words and data as asked, keeping the rest; None when the change could not be drawn."""
        prompt = render(
            "meme_edit",
            instruction=instruction.strip(),
            spec=build_spec(fmt),
            current=current.model_dump_json(indent=1),
            brand=art.brand,
        )

        async def ask(note: str) -> MemeBuild:
            return await self.llm.structured(
                task=f"meme edit ({fmt.id})",
                system=self.system,
                prompt=prompt + note,
                schema=MemeBuild,
                effort=self.settings.effort_images,
                max_tokens=16000,
                usage=usage,
            )

        def draw(build: MemeBuild, last: bool) -> tuple[bytes, int, int]:
            blocking, style = validate(fmt, build)
            if blocking or (style and not last):
                raise ImageProviderError("\n".join(blocking + style))
            return render_build(fmt, build, art.palette, sch)

        try:
            build, (png, width, height) = await draw_with_retry(ask, draw)
        except ImageProviderError as exc:
            log.info("Meme %s edit could not be drawn: %s", fmt.id, exc)
            return None
        return build, png, width, height


MENU_IN_SYSTEM = "(listed in the system prompt under The meme formats)"


def _paint_only(format_id: str) -> bool:
    fmt = get_format(format_id)
    return fmt is not None and fmt.paint_only


def _for_medium(concept: MemeConcept, painted: bool) -> MemeConcept:
    """A pitch's art direction is kept (short) only when GPT will paint the meme."""
    return concept.model_copy(update={"art_direction": medium.clip(concept.art_direction) if painted else ""})


def chosen_concept(state: dict[str, Any]) -> MemeConcept | None:
    """The pitch on show, or None."""
    chosen, concepts = state.get("chosen"), load_concepts(state)
    return concepts[chosen] if isinstance(chosen, int) and 0 <= chosen < len(concepts) else None


def stored_painting(state: dict[str, Any], art: ArtDirection | None = None) -> tuple[str, str]:
    """A painted meme's stored brief and cast. When a redraw asks for another cast the brief is written again ("")."""
    stored = state.get("painted")
    painted: dict[str, Any] = stored if isinstance(stored, dict) else {}
    ask = ""
    if art is not None:
        ask = casting.requested_kind(cast=art.cast, tweak_ids=[t.id for t in art.tweaks if t.dimension == "cast"])
        # An edit that recast it ("make it a human") holds on the next redraw: the brief is written again for that cast.
        edited = casting.requested_kind(edits=art.edits, **_original_cast(str(state.get("format") or "")))
        if not ask and edited and edited != painted.get("cast"):
            ask = edited
    if ask:
        return "", ask
    return str(painted.get("prompt") or ""), str(painted.get("cast") or "")
