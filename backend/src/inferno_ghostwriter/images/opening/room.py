"""The opening room: pitch concepts across styles, let an independent panel judge them, then build the winner.

1. **Pitch** (``OpeningIdeas``): six concepts across the styles that suit the post (four in one style when the author
   chose it). On Auto at least two are open visual metaphors and one is data art, so imaginative ideas always compete.
2. **Rank** (``judge.rank_pitches``): one judge call scores every concept (story fit, clarity, surprise) and may
   veto one; a concept whose ``anchor`` quote is not in the post ranks last.
3. **Research** (data styles only): the winning claim's numbers are looked up with web search.
4. **Build**: Claude SVG (visual metaphor and receipt; linted, snapped to the scheme), a
   data-art engine (``images/art``), a code template (cheat sheet,
   versus, big number, framework, chart) or the meme room. Every number a data opener prints must pass ``facts.check``.
   A fresh opener builds its best ``image_candidates`` concepts at once.
5. **Judge the pictures** (``judge.judge_sheet``): one vision call sees every candidate next to the author's
   reference images, says what each reads as, scores it and names one fix. The best ``image_finalists`` are rebuilt
   with their fix and offered to the author. Connections that cannot show Claude an image keep the pitch order.

Colors come from a ``Scheme`` (inferno, magma or viridis on white, gray or near-black; a brand palette wins), stored
on the image and rotated against the author's recent images.

A concept that cannot be built (no verifiable data, a drawing that fails twice) gives way to the next best one; the
last resort is a visual metaphor. Pitches and verdicts are kept on the image, so "New idea" and the ideas board move
between them with no new pitching or judging call.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
from collections.abc import Collection
from dataclasses import dataclass, field, replace
from typing import Any

from inferno_ghostwriter.config import Settings, fanout
from inferno_ghostwriter.images import art as art_engines
from inferno_ghostwriter.images import board, casting, houserules, medium, paint_refs, raster
from inferno_ghostwriter.images.art import DataArtSpec, render_art, tune
from inferno_ghostwriter.images.base import (
    REPAIR_MAX_TOKENS,
    Drawn,
    ImageProviderError,
    draw_with_retry,
    guest_pitches,
    repair_note,
    thumbnail_png,
)
from inferno_ghostwriter.images.judge import alt_from, judge_sheet, painted_kinds, rank_pitches, rejudge, skip_note, to_refine
from inferno_ghostwriter.images.lint import lint
from inferno_ghostwriter.images.memes import ArtDirection, MemeContext, MemeMaker, MemeResult
from inferno_ghostwriter.images.memes.generate import load_state as load_meme_state
from inferno_ghostwriter.images.opening import facts, templates
from inferno_ghostwriter.images.opening import taste as opening_taste
from inferno_ghostwriter.images.opening.canvas import SAFE_BOTTOM, SAFE_TOP
from inferno_ghostwriter.images.opening.specs import (
    OpeningBuild,
    OpeningConcept,
    OpeningIdeas,
)
from inferno_ghostwriter.images.opening.styles import AUTO, BY_ID, FALLBACK, STYLES, OpeningStyle, get_style
from inferno_ghostwriter.images.palettes import Scheme, brand_scheme, from_id, house_ramp, scheme
from inferno_ghostwriter.images.palettes import pick as pick_colors
from inferno_ghostwriter.images.references import ReferenceLibrary, load_png
from inferno_ghostwriter.images.remix import dimensions_for, edit_note, painted_edit_note, variation_for
from inferno_ghostwriter.images.render import svg_to_png
from inferno_ghostwriter.images.signals import JUDGING, PITCHING, REFINING, announce_opening, drawing, stage
from inferno_ghostwriter.images.specs import SvgSpec
from inferno_ghostwriter.images.story import IN_SYSTEM, anchored, clip_post, deal, post_block, with_post
from inferno_ghostwriter.llm import LLM, LLMError, SystemBlock
from inferno_ghostwriter.llm.base import Citation, LLMRefusalError, ResearchResult, UsageSink
from inferno_ghostwriter.prompts import raw, render

log = logging.getLogger(__name__)

STATE_VERSION = 1
AUTO_COUNT = 6
FIXED_COUNT = 4
# A judge score under this rules a concept out (fact checker and author only: a dull idea can still be true).
VETO = 5
# Concepts tried before falling back to a visual metaphor drawn from scratch.
MAX_BUILDS = 3
# Takes of one data-art piece that code draws for the judge (one model call sets the dials; the rest are free).
ART_VARIANTS = 3
JUDGES = ("scroller", "art_director", "fact_checker", "author")
NOT_AN_OPENING = "This image was made before opening styles existed; click New idea to pitch openings for it."
# Opening styles GPT may paint, each with its own roll (kind for the share, seed suffix): candidates of these styles
# are painted, the rest are built by code, so the judge can still compare a painting with a chart.
PAINT_ROLLS: tuple[tuple[str, raster.PaintKind, str], ...] = (
    ("editorial", "illustration", ""),
    ("data_art", "data_art", ":art"),
    ("cheat_sheet", "cheat_sheet", ":cheat"),
)
PAINTED_STYLES = tuple(style for style, _, _ in PAINT_ROLLS)
SPELL_CHECK = " (check every word is spelled exactly as quoted)"

SVG_RULES = {
    "editorial": (
        "An imaginative editorial illustration that acts out the post's central mechanism as one physical scene, in a clean "
        "flat-vector style with soft shadows and one focal point. Make the "
        "metaphor specific to this post; up to four short labels (one or two words each, from the post) are allowed only "
        "where they make the metaphor click, such as the buckets of a plinko board. No headline or title text."
    ),
    "receipt": (
        "An oversized, crisp mock of the one screen that proves the post's point: a code editor, a terminal, a prompt and "
        "its answer, a diff. Show 3-8 lines of the real content from the post at 34px or more (monospace "
        "'Consolas, Menlo, monospace' for code), realistic window chrome, and one highlighted line or result that is the "
        "hook. Fewer, bigger lines beat a full screen. No real product logos or brand marks."
    ),
}


# Data art is built only from data marks. A recognizable silhouette is welcome when the marks form it (a skyline of
# bars, a face of sparkles); a drawn object, a character, an icon or clip art is not.
# Never data art, however it is worded: drawn characters and ready-made pictures.
DRAWN_THINGS = re.compile(
    r"\b(icons?|logos?|clip[- ]?art|emojis?|stickers?|mascots?|cartoons?|photos?|photographs?|"
    r"people|person|man|woman|hands?|fingers?|ghosts?|dogs?|cats?)\b",
    re.IGNORECASE,
)
# Objects a pitch may name only as a shape the marks form, in the same sentence.
LITERAL_OBJECTS = re.compile(
    r"\b(coins?|dice|die|cards?|poker|flags?|cups?|mugs?|faces?|robots?|"
    r"laptops?|phones?|screens?|computers?|brains?|lightbulbs?|rockets?|trophy|gears?|clocks?|keys?|locks?|shields?|"
    r"flips?|flipping|tosses?|slot machines?|roulette|casino|buckets?|plinko|arrows?)\b",
    re.IGNORECASE,
)
DATA_MARKS = re.compile(
    r"\b(points?|dots?|sparkles?|particles?|bars?|lines?|curves?|waves?|nodes?|links?|slices?|slivers?|ribbons?|cells?|pixels?|"
    r"marks?|stars?|streams?|contours?|rings?|threads?|trails?|data)\b",
    re.IGNORECASE,
)
FORMED = re.compile(
    r"\b(made|built|formed|composed|drawn|traced|woven|assembled|sketched|outlined|form(?:s|ing)?|trac(?:e|es|ing)|"
    r"gather(?:s|ing)?|assembl(?:e|es|ing)|arrang(?:e|es|ed|ing)|resolv(?:e|es|ing)|shaped?|silhouettes?|outlines?|"
    r"constellations?|skylines?)\b",
    re.IGNORECASE,
)


def literal_objects(text: str) -> list[str]:
    """What a data-art pitch pictures that data art may not show: drawn characters, icons and clip art always, and any
    object that the same sentence does not build from data marks ('a face made of sparkles' is fine, 'a face' is not)."""
    found: list[str] = []
    for sentence in re.split(r"(?<=[.!?;])\s+|\n+", text):
        from_marks = bool(DATA_MARKS.search(sentence) and FORMED.search(sentence))
        words = [m.group(1) for m in DRAWN_THINGS.finditer(sentence)]
        if not from_marks:
            words += [m.group(1) for m in LITERAL_OBJECTS.finditer(sentence)]
        for word in words:
            if word.lower() not in found:
                found.append(word.lower())
    return found


@dataclass
class OpeningContext:
    """What the room knows about the post."""

    title: str
    markdown: str
    voice_profile: str
    # The planner's brief for this image (the hero slot's prompt); a changed brief means fresh pitches.
    brief: str
    # The author's own description of the post.
    post_brief: str = ""
    hook: str = ""
    titles: tuple[str, ...] = ()
    humor: int = 5
    # The chosen style id, or "auto"; ``eligible`` are the styles Auto may pitch, ``suggested`` the best fits first.
    style: str = AUTO
    note: str = ""
    suggested: tuple[str, ...] = ()
    eligible: tuple[str, ...] = ()
    # The post's formula, as one line for the room ("" when none is in force).
    formula: str = ""
    # Styles this author's last opening images used, newest first.
    recent_styles: tuple[str, ...] = ()
    # Which opening styles this author keeps and passes over (``opening/taste.py``); used in Auto mode only.
    taste: opening_taste.FormatTaste | None = None
    # Builds the opening meme's context (the image service knows the plan, callbacks and recent formats).
    meme_context: MemeContext | None = None
    # Color schemes ("ramp:surface") the author's latest images used, newest first.
    recent_schemes: tuple[str, ...] = ()
    # Seeds the angle cards; a new one each run keeps pitches fresh.
    seed: int | None = None


# The opening room returns the shared result type.
OpeningResult = Drawn


@dataclass
class _Built:
    png: bytes
    width: int
    height: int
    provider: str
    alt: str
    caption: str
    state: dict[str, Any] = field(default_factory=dict)
    # Other takes of the same concept that code drew with no model call (data art: another seed, another colour
    # treatment); the judge sees them beside this one.
    alternates: list[_Built] = field(default_factory=list)


def load_state(spec: str) -> dict[str, Any] | None:
    """The opening image's stored pitches, verdict and build; None for an older hero (a plain SVG)."""
    try:
        state = json.loads(spec) if spec else None
    except json.JSONDecodeError:
        return None
    return state if isinstance(state, dict) and state.get("room") == "opening" and state.get("version") == STATE_VERSION else None


def opening_meme_spec(spec: str) -> str | None:
    """The meme state inside an opening meme (so the meme tools work on it), else None."""
    state = load_state(spec)
    if state and state.get("style") == "meme" and load_meme_state(str(state.get("meme") or "")):
        return str(state["meme"])
    return None


def load_concepts(state: dict[str, Any]) -> list[OpeningConcept]:
    return [OpeningConcept.model_validate({"template": "", "content": "", "data_claim": "", **c}) for c in state.get("concepts", [])]


def total(entry: dict[str, Any]) -> tuple[int, int]:
    panel = entry.get("panel") or {}
    if "total" in panel:  # the seat panel: a weighted mean, 1-10, shown on the 4-40 scale of the old four judges
        # ``taste`` (Auto only, ``opening/taste.py``) moves the order; the board still shows the judge's own total.
        return round((float(panel["total"]) + float(panel.get("taste") or 0)) * 4), 0
    return sum(int(panel.get(j, 0)) for j in JUDGES), int(panel.get("scroller", 0))


def ruled_out(entry: dict[str, Any]) -> bool:
    panel = entry.get("panel") or {}
    if "vetoed" in panel:
        return bool(panel["vetoed"])
    return bool(panel) and (int(panel.get("fact_checker", 10)) < VETO or int(panel.get("author", 10)) < VETO)


def scheme_of(state: dict[str, Any] | None, palette: tuple[str, ...]) -> Scheme:
    """The colors an opener is drawn in: a brand palette first, then the stored scheme, then the house default."""
    if len(palette) >= 3 and house_ramp(palette) is None:
        return brand_scheme(palette)
    return from_id(str((state or {}).get("scheme") or "")) or scheme()


def ranking(state: dict[str, Any], skip: set[int] | None = None) -> list[int]:
    """Concept indexes best first: usable ones by panel total, ruled-out ones last."""
    entries = state.get("concepts", [])
    usable = [i for i, c in enumerate(entries) if i not in (skip or set()) and get_style(c.get("style"))]
    return sorted(usable, key=lambda i: (not ruled_out(entries[i]), *total(entries[i])), reverse=True)


def fit_of(state: dict[str, Any] | None) -> str:
    style = get_style((state or {}).get("style"))
    return style.thumbnail_fit if style else "cover"


def sources_of(state: dict[str, Any] | None) -> list[dict[str, str]]:
    build = (state or {}).get("build") or {}
    return [{"title": str(s.get("title", "")), "url": str(s.get("url", ""))} for s in build.get("sources") or [] if s.get("title")]


def _kept(state: dict[str, Any]) -> set[int]:
    """Board entries a new round must not push out: the one on show and the ones already drawn."""
    chosen = state.get("chosen")
    return {*state.get("tried", []), *([chosen] if isinstance(chosen, int) else [])}


def _remapped(state: dict[str, Any], entries: list[dict[str, Any]], mapping: dict[int, int]) -> dict[str, Any]:
    """The state on a merged board: stored indexes follow their pitches."""
    out = {**state, "concepts": entries, "tried": board.remap(state.get("tried", []), mapping)}
    out["chosen"] = board.remap_one(state.get("chosen"), mapping)
    review = state.get("review")
    if isinstance(review, dict) and review.get("candidates"):
        out["review"] = {**review, "candidates": board.remap(review["candidates"], mapping)}
    return out


def _style_menu(ids: list[str]) -> str:
    lines = []
    for style_id in ids:
        s = BY_ID[style_id]
        lines.append(f"- `{s.id}` ({s.label}): {s.when_to_use}")
    return "\n".join(lines)


def pick_builds(concepts: list[dict[str, Any]], order: list[int], count: int, painted: Collection[str] = ()) -> list[int]:
    """The concepts worth building, best first: one per style before a second of any (so the judge compares
    different kinds of picture), never one ruled out while others remain, and at most one meme. A meme is a whole
    writers' room of its own (the costliest build), so it is built only when the ranking put it first. After the best
    concept, styles GPT will paint (``painted``) come first: they are the ones that win."""
    pool = [i for i in order if not ruled_out(concepts[i])] or order
    pool = [i for k, i in enumerate(pool) if k == 0 or concepts[i].get("style") != "meme"] or pool
    pool = pool[:1] + sorted(pool[1:], key=lambda i: concepts[i].get("style") not in painted)
    picks: list[int] = []
    for distinct in (True, False):
        for i in pool:
            if len(picks) >= count:
                return picks
            style = concepts[i].get("style")
            taken = [concepts[j].get("style") for j in picks]
            if i in picks or (style == "meme" and "meme" in taken) or (distinct and style in taken):
                continue
            picks.append(i)
    return picks


def _concept_text(concept: OpeningConcept) -> str:
    parts = [
        f"Style: {BY_ID[concept.style].label}" if concept.style in BY_ID else "",
        f"Hook: {concept.hook}",
        f"Picture: {concept.concept}",
    ]
    if concept.content:
        parts.append(f"Content: {concept.content}")
    if concept.data_claim:
        parts.append(f"Data claim: {concept.data_claim}")
    if concept.reader_takeaway:
        parts.append(f"Reader takeaway: {concept.reader_takeaway}")
    return "\n".join(p for p in parts if p)


def art_alt(concept: OpeningConcept, reads_as: str = "") -> str:
    """Alt text for a piece of data art: what it is of (the concept) and, once judged, what it reads as."""
    idea = (concept.reader_takeaway or concept.concept).strip().rstrip(".")
    alt = f"Data art: {idea[:1].lower() + idea[1:]}." if idea else "Generative data art in the post's colors."
    seen = reads_as.strip().rstrip(".")
    if seen and seen.lower() not in alt.lower():
        alt += f" It reads as {seen[:1].lower() + seen[1:]}."
    return alt[:400]


def cheat_subject(title: str, build: OpeningBuild) -> str:
    """A painted cheat sheet's subject: every word quoted, in its place, and the grid the code template would use."""
    lines = [
        f"A one-page cheat sheet: the opening image and thumbnail of the blog post '{title}'. Letter exactly these words, "
        "each in its place:",
        f'- title: "{build.headline.strip()}"',
    ]
    if build.subhead.strip():
        lines.append(f'- subtitle: "{build.subhead.strip()}"')
    items = [i for i in build.items if i.label.strip()]
    for n, item in enumerate(items, 1):
        lines.append(f'- card {n} heading: "{item.label.strip()}"' + (f' / note: "{item.detail.strip()}"' if item.detail.strip() else ""))
    cols = templates.cheat_columns(len(items))
    rows = -(-len(items) // cols) if items else 1
    lines.append(f"Arrange the {len(items)} cards in {rows} row(s) of up to {cols}, numbered in reading order.")
    return "\n".join(lines)


def _quoted(build: OpeningBuild) -> str:
    words = [build.headline, build.subhead, *(x for i in build.items for x in (i.label, i.detail))]
    return "; ".join(f'"{w.strip()}"' for w in words if w.strip())


def _png_aspect_ok(width: int, height: int) -> bool:
    return abs(width / max(1, height) - 16 / 9) < 0.03


class OpeningRoom:
    def __init__(self, llm: LLM, settings: Settings, memes: MemeMaker) -> None:
        self.llm = llm
        self.settings = settings
        self.memes = memes
        # The post follows in its own cached block (``with_post``).
        self.system = [SystemBlock(raw("opening_system"), cache=True, ttl="1h")]
        self.references = ReferenceLibrary(settings.image_reference_dir)

    # -- public ------------------------------------------------------------------------

    async def make(
        self,
        spec: str,
        ctx: OpeningContext,
        art: ArtDirection,
        *,
        redraw: bool = False,
        rethink: bool = False,
        style: str | None = None,
        concept_index: int | None = None,
        meme_format: str | None = None,
        pitch: bool = False,
        usage: UsageSink | None = None,
    ) -> OpeningResult:
        """Make the opening image. ``style`` re-pitches in one style; ``concept_index`` builds that stored pitch;
        ``pitch`` pitches a new round. New rounds are added to the board (``images/board.py``), never swapped in.

        ``meme_format`` opens the post with a meme in that catalog format (the whole bank is open to an opener, as it
        is to the closer): the meme room pitches five jokes in it and draws the best, and the opening state keeps
        every earlier pitch on the board."""
        state = load_state(spec)
        index: int | None = None
        if meme_format is not None:
            if state is None or state.get("brief") != ctx.brief:
                state = {
                    "version": STATE_VERSION,
                    "room": "opening",
                    "brief": ctx.brief,
                    "mode": "meme",
                    "concepts": [],
                    "summary": "",
                    "chosen": None,
                    "tried": [],
                }
            # One board entry per meme format the author picked: picking the format again reuses it.
            index = next(
                (i for i, c in enumerate(state.get("concepts", [])) if c.get("style") == "meme" and c.get("meme_format") == meme_format),
                None,
            )
            if index is None:
                picked = OpeningConcept(
                    style="meme",
                    template="",
                    hook="A joke that sets up the problem this post solves.",
                    concept=f"A meme in a format you picked that sets up the tension of: {ctx.title}.",
                    content="",
                    data_claim="",
                )
                entry = {**picked.model_dump(), "panel": {}, "meme_format": meme_format}
                entries, mapping, _ = board.merge(state.get("concepts", []), [entry], keep=_kept(state))
                state = _remapped(state, entries, mapping)
                index = len(entries) - 1
        elif concept_index is not None:
            if state is None or not 0 <= concept_index < len(state.get("concepts", [])):
                raise ImageProviderError("That idea is no longer available. Click New idea for fresh pitches.")
            index = concept_index
        elif state is not None and state.get("brief") == ctx.brief and not style and not pitch and (redraw or rethink):
            tried = set(state.get("tried", []))
            order = ranking(state, tried) if rethink else [state["chosen"]] if isinstance(state.get("chosen"), int) else ranking(state)
            index = order[0] if order else None
            if index is None:
                # Every pitch has been used: pitch a new round that avoids them.
                state = await self._pitch_more(state, ctx, None, usage)
        elif state is not None and state.get("brief") == ctx.brief:
            state = await self._pitch_more(state, ctx, style if style in BY_ID else None, usage)
        else:
            state = await self._pitch(ctx, style if style in BY_ID else None, [], usage)
        assert state is not None

        order = ranking(state)
        new = set(state.pop("_new", None) or [])
        if new:
            # A new round: only its pitches compete (the earlier ones stay on the board).
            order = [i for i in order if i in new] or order
        if index is not None:
            order = [index, *(i for i in order if i != index)]
        self._announce(state, order, index, meme_format)
        tried = set(state.get("tried", []))
        state.pop("fallback_from", None)
        previous_scheme = str(state.get("scheme") or "")
        sch = pick_colors(
            art.palette,
            ctx.recent_schemes,
            ramp=art.ramp or None,
            surface=art.surface or None,
            avoid=[previous_scheme] if (redraw or rethink) and previous_scheme else (),
        )
        state["scheme"] = sch.id
        first_style = state["concepts"][order[0]]["style"] if order else FALLBACK
        built: _Built | None = None
        finalists: list[Drawn] = []
        # A fresh pitch (a new image, new pitches, another style) builds its best concepts at once and lets the judge
        # choose between the pictures; the best few become finalists.
        fresh = bool(state.pop("_fresh", False)) and concept_index is None and meme_format is None
        if fresh and len(order) > 1 and self.settings.image_candidates > 1:
            chosen_build = await self._build_and_choose(state, order, ctx, art, sch, tried, usage)
            if chosen_build is not None:
                i, built, finalists = chosen_build
                state["chosen"] = i
                # The panel preferred this concept; nothing failed, so it is not a stand-in.
                first_style = str(state["concepts"][i].get("style") or first_style)
                order = []
            else:
                # Those concepts were just tried and could not be built; go on with the rest.
                tried_now = set(state.get("tried_parallel", []))
                order = [i for i in order if i not in tried and i not in tried_now]
        plan = await self.paint_plan(ctx) if order else set()
        # A redraw's steer in the author's words reaches the drawing itself (it used to reach only pitches and paintings).
        steer = f"\nThe author asked for this in the redraw: {art.note.strip()}\n" if redraw and art.note.strip() else ""
        for attempt, i in enumerate(order[:MAX_BUILDS]):
            concept = load_concepts(state)[i]
            tried.add(i)
            built = await self._build(
                concept,
                state,
                ctx,
                art,
                sch,
                redraw=redraw and attempt == 0,
                usage=usage,
                meme_format=meme_format if attempt == 0 else None,
                fix=(self._edited_note(state, concept, art) if redraw and attempt == 0 and i == state.get("chosen") else "") + steer,
                keep_research=bool(art.edits),
                paint=concept.style in plan,
            )
            if built is not None:
                state["chosen"] = i
                break
        if built is None:
            # Nothing pitched could be built: a visual metaphor of the post's idea always can be.
            concept = OpeningConcept(
                style=FALLBACK,
                template="",
                hook="The post's central idea at a glance.",
                concept=f"An imaginative visual metaphor for: {ctx.title}. {ctx.hook}",
                content="",
                data_claim="",
            )
            built = await self._build(concept, state, ctx, art, sch, redraw=False, usage=usage)
            if built is None:
                raise ImageProviderError("The opening image could not be drawn. Click Redraw to try again.")
            state["chosen"] = None
        if built.state.get("style", FALLBACK) != first_style:
            state["fallback_from"] = first_style
        state["tried"] = sorted(tried)
        result = self._finish(state, built)
        result.finalists = finalists
        return result

    @staticmethod
    def _announce(state: dict[str, Any], order: list[int], index: int | None, meme_format: str | None) -> None:
        """Tell a waiting closing meme, right after ranking, whether this opener will be a meme (``images/signals.py``).

        The first concept that is not ruled out is the one built first (``pick_builds``); if it later cannot be built
        the opener falls back to another concept and the closer may have been told about a meme that never came."""
        entries = state.get("concepts") or []
        top = index if index is not None else next((i for i in order if not ruled_out(entries[i])), order[0] if order else None)
        entry = entries[top] if top is not None and 0 <= top < len(entries) else {}
        meme = meme_format is not None or entry.get("style") == "meme"
        premise = " ".join(str(entry.get(k) or "").strip() for k in ("concept", "hook")).strip()
        announce_opening(meme=meme, format=meme_format or str(entry.get("meme_format") or ""), premise=premise if meme else "")

    async def _build_and_choose(
        self,
        state: dict[str, Any],
        order: list[int],
        ctx: OpeningContext,
        art: ArtDirection,
        sch: Scheme,
        tried: set[int],
        usage: UsageSink | None,
    ) -> tuple[int, _Built, list[Drawn]] | None:
        """Build the best concepts at once, let the judge look at the pictures, refine the best and keep them as
        finalists; None if none could be built."""
        plan = await self.paint_plan(ctx)
        picks = pick_builds(state["concepts"], order, max(2, min(self.settings.image_candidates, fanout(self.settings).builds)), plan)
        concepts = load_concepts(state)
        scratch = [json.loads(json.dumps(state)) for _ in picks]
        options: list[list[Any]] = []
        # GPT paints the candidates whose style rolled painted (visual metaphors, data art, cheat sheets: each style has
        # its own share); code builds the rest, so a painting can still lose to a chart. A painted cheat sheet keeps its
        # code-drawn template as the fallback for words the judge says GPT got wrong.
        fallbacks: dict[int, _Built] = {}
        await drawing(len(picks))

        async def make_one(k: int, i: int) -> _Built | None:
            concept = concepts[i]
            if concept.style in plan:
                if concept.style == "cheat_sheet":
                    drawn = await self._build(concept, scratch[k], ctx, art, sch, redraw=False, usage=usage, for_painting=True)
                    if drawn is None:
                        return None
                    painted = await self._paint_cheat(concept, drawn, ctx, art, sch, usage=usage)
                    if painted is None:
                        return drawn
                    fallbacks[i] = drawn
                    return painted
                painted = await self._paint(concept, ctx, art, sch, usage=usage)
                if painted is not None:
                    return painted
            return await self._build(concepts[i], scratch[k], ctx, art, sch, redraw=False, usage=usage, art_variants=ART_VARIANTS)

        # No straggler grace here: candidates mix code builds (under a minute) with paintings (minutes), so a grace
        # clock started by a code build would cut every painting (see ``base.gather_with_grace``).
        results = await asyncio.gather(*(make_one(k, i) for k, i in enumerate(picks)))
        tried.update(picks)
        options = [[i, b, scratch[k]] for k, (i, b) in enumerate(zip(picks, results, strict=True)) if b is not None]
        if not options:
            return None
        # A data-art piece comes with other takes of itself (drawn in code): the judge sees them as candidates of their
        # own, listed after every concept's first take, so the order still stands when nobody can judge the pictures.
        takes = [1] * len(options)
        for o in list(options):
            for n, other in enumerate(o[1].alternates, start=2):
                options.append([o[0], other, json.loads(json.dumps(o[2]))])
                takes.append(n)
        keep = max(1, self.settings.image_finalists)
        labels = [
            # Blind: the style, never the maker (``judge`` module docstring).
            f"[{BY_ID[concepts[o[0]].style].label}] {concepts[o[0]].concept}"
            + (f" (take {take} of the same idea: another arrangement and colour treatment)" if take > 1 else "")
            + (
                SPELL_CHECK + ": " + _quoted(OpeningBuild.model_validate(o[1].state["build"]))
                if o[1].provider == raster.PROVIDER and o[1].state.get("build")
                else ""
            )
            for o, take in zip(options, takes, strict=True)
        ]
        refs, note = self._references([concepts[o[0]].style for o in options], [o[2] for o in options])
        if art.reference is not None:
            refs, note = [*refs, art.reference], (note + "; " if note else "") + "the last one is the author's style reference"
        await stage(*JUDGING)
        post = post_block(ctx.markdown)
        lines = [
            f"{label}\n   Meant to say: {concepts[o[0]].reader_takeaway or concepts[o[0]].concept}"
            for label, o in zip(labels, options, strict=True)
        ]
        sheet = await judge_sheet(
            self.llm,
            self.settings,
            context=self._panel_context(ctx),
            candidates=lines,
            # A painted cheat sheet is shown larger, so the judge can read every word.
            pngs=[thumbnail_png(o[1].png, 1200 if o[0] in fallbacks else 800) for o in options],
            references=refs,
            reference_note=note,
            kinds=painted_kinds([concepts[o[0]].style for o in options], [o[1].provider == raster.PROVIDER for o in options]),
            usage=usage,
            post=post,
            feed=True,
        )
        review: dict[str, Any]
        refined: set[int] = set()
        scores = list(sheet.scores) if sheet is not None else []
        reads = list(sheet.reads_as) if sheet is not None else []
        if sheet is not None:
            # The finalists show different ideas first: each concept's best take, then any other takes.
            order = sheet.order()
            best = [k for n, k in enumerate(order) if all(options[j][0] != options[k][0] for j in order[:n])]
            ranked = (best + [k for k in order if k not in best])[:keep]
            review = {"why": sheet.why, "candidates": list(dict.fromkeys(o[0] for o in options))}
            for k in reversed(order):  # a concept with several takes keeps its best take's reading
                state["concepts"][options[k][0]]["reads_as"] = sheet.reads_as[k]

            async def keep_better(k: int, before: _Built, fix_text: str) -> None:
                """One small look at both versions: the fix stays only if it helped; the kept one gets its own score."""
                second = await rejudge(
                    self.llm,
                    self.settings,
                    context=self._panel_context(ctx),
                    candidate=lines[k],
                    fix=fix_text,
                    before=before.png,
                    after=options[k][1].png,
                    usage=usage,
                    post=post,
                )
                if second is None:
                    refined.add(k)
                    return
                if second.keep_after:
                    refined.add(k)
                else:
                    options[k][1] = before
                scores[k] = second.score
                reads[k] = second.reads_as or reads[k]

            async def refine(k: int) -> None:
                i, current, scratch_state = options[k]
                fix_text = sheet.fixes[k]
                if not fix_text or concepts[i].style == "meme":  # a meme would need its own room to change
                    return
                if current.provider == raster.PROVIDER:
                    repainted = await self._paint(
                        concepts[i],
                        ctx,
                        art,
                        sch,
                        prompt=str(current.state.get("prompt") or ""),
                        note=fix_text,
                        current=current.png,
                        usage=usage,
                        build=OpeningBuild.model_validate(current.state["build"]) if current.state.get("build") else None,
                    )
                    if repainted is not None:
                        options[k][1] = repainted
                        await keep_better(k, current, fix_text)
                    return
                fix = (
                    "\nThe judge looked at the finished picture and asked for one change; keep everything else exactly as it "
                    f"is:\n<instruction>\n{fix_text}\n</instruction>\n" + self._current_note(current.state)
                )
                if current.state.get("art"):
                    scratch_state["art"] = current.state["art"]  # the dials the fix starts from
                again = await self._build(concepts[i], scratch_state, ctx, art, sch, redraw=False, usage=usage, fix=fix, keep_research=True)
                if again is not None:
                    options[k][1] = again
                    await keep_better(k, current, fix_text)

            refining = to_refine(sheet.scores, ranked, self.settings)
            if any(sheet.fixes[k] for k in refining):
                await stage(*REFINING)
            await asyncio.gather(*(refine(k) for k in refining))
            for k, o in enumerate(options):
                # Words GPT got wrong that its fix did not mend: the code-drawn cheat sheet has them exactly right.
                if o[0] in fallbacks and not sheet.words_ok(k) and k not in refined:
                    o[1] = fallbacks[o[0]]
        else:
            ranked = list(range(min(keep, len(options))))
            review = {"skipped": True, "note": skip_note()}
        state["review"] = review
        finalists: list[Drawn] = []
        for k in ranked:
            i, built, scratch_state = options[k]
            snapshot = json.loads(json.dumps(state))
            for key in ("research", "post_numbers"):
                if key in scratch_state:
                    snapshot[key] = scratch_state[key]
            snapshot["chosen"] = i
            if sheet is not None and sheet.reads_as[k] and concepts[i].style == "data_art":
                built.alt = art_alt(concepts[i], sheet.reads_as[k])  # what the judge saw, for screen readers
            drawn = self._finish(snapshot, built)
            # The author sees the style and the idea, not the judge's label (tags and spell-check instructions).
            style = BY_ID[concepts[i].style].label if concepts[i].style in BY_ID else ""
            idea = concepts[i].hook or concepts[i].concept
            drawn.label = raster.shown_label(f"{style}: {idea}" if style else idea, drawn.provider)
            drawn.score = round(scores[k], 2) if sheet is not None else None
            drawn.reads_as = reads[k] if sheet is not None else ""
            # The alt text says what the judge saw in the picture (a meme keeps its exact words after it).
            drawn.alt = alt_from(drawn.reads_as, drawn.alt, words=concepts[i].style == "meme")
            drawn.fix = sheet.fixes[k] if sheet is not None and k not in refined and concepts[i].style != "meme" else ""
            finalists.append(drawn)
        i, built, scratch_state = options[ranked[0]]
        if sheet is not None:
            built.alt = alt_from(reads[ranked[0]], built.alt, words=concepts[i].style == "meme")
        for key in ("research", "post_numbers"):
            if key in scratch_state:
                state[key] = scratch_state[key]
        return i, built, finalists if len(finalists) > 1 else []

    def _references(self, styles: list[str], states: list[dict[str, Any]]) -> tuple[list[bytes], str]:
        """The author's reference images for the styles in the running (the original meme for a meme)."""
        paths = []
        for style, st in zip(styles, states, strict=True):
            if style == "meme":
                inner = load_meme_state(str(st.get("meme") or "")) or {}
                found = self.references.for_meme(str(inner.get("format") or ""))
                if found:
                    paths.append(found)
            elif style == "data_art":
                paths += self.references.preferred("data_art", paint_refs.GLOW_EXEMPLARS, 2)
            elif style == "cheat_sheet":
                paths += self.references.preferred("cheatsheets", (paint_refs.CHEAT_EXEMPLAR,), 1)
            else:
                paths += self.references.for_category("diagram", 1)
        unique = list(dict.fromkeys(paths))[:4]
        return (load_png(unique, 512), "the author's examples of the quality and style to aim for") if unique else ([], "")

    @staticmethod
    def _current_note(built_state: dict[str, Any]) -> str:
        """The picture as built, for a change that must keep the rest of it."""
        if built_state.get("art"):
            return f"\nThe current settings to change:\n<current>\n{json.dumps(built_state['art'], indent=1)}\n</current>\n"
        if built_state.get("svg"):
            return f"\nThe current SVG to change:\n<current>\n{built_state['svg']}\n</current>\n"
        if built_state.get("build"):
            return f"\nThe current build to change:\n<current>\n{json.dumps(built_state['build'], indent=1)}\n</current>\n"
        return ""

    def _panel_context(self, ctx: OpeningContext) -> str:
        return (
            f"This is the opening image and thumbnail of a technical blog post.\nPost title: {ctx.title}\n"
            f"The post's hook: {ctx.hook or '(not planned)'}\nHumor level {ctx.humor}/10.\n"
            + (f"The author asked: {ctx.note}\n" if ctx.note else "")
            + "The post is in the system prompt."
        )

    async def edit(
        self,
        spec: str,
        instruction: str,
        ctx: OpeningContext,
        art: ArtDirection,
        *,
        usage: UsageSink | None = None,
        current: bytes | None = None,
    ) -> OpeningResult:
        """Change the current opening image as the author asks, keeping the rest (``current``: the picture, for a painting)."""
        state = load_state(spec)
        if state is None or not state.get("style"):
            raise ImageProviderError(NOT_AN_OPENING)
        style = BY_ID.get(state["style"]) or BY_ID[FALLBACK]
        note = (
            "\nThe author asked for this change; keep everything else exactly as it is:\n"
            f"<instruction>\n{instruction.strip()}\n</instruction>\n"
        )
        if style.builder == "meme":
            meme = await self.memes.edit(str(state.get("meme") or ""), instruction, art, usage=usage, current_png=current)
            return self._from_meme(state, meme)
        concept = self._chosen_concept(state)
        if state.get("medium") == "raster":
            painted = await self._paint(
                concept,
                ctx,
                art,
                scheme_of(state, art.palette),
                prompt=str(state.get("prompt") or ""),
                note=instruction,
                current=current,
                usage=usage,
                build=OpeningBuild.model_validate(state["build"]) if state.get("build") else None,
            )
            if painted is None:
                raise ImageProviderError(raster.failed("ChatGPT paints this picture", "Try again, or Redraw to let code draw the idea."))
            return self._finish(state, painted)
        if style.id == "editorial" and casting.requested_kind(edits=[instruction]) and not houserules.freeform():
            # The author asks for a person or an animal in a drawn scene: only a painting can show one well.
            painted = await self._paint(concept, ctx, art, scheme_of(state, art.palette), note=instruction, current=current, usage=usage)
            if painted is None:
                raise ImageProviderError(raster.nobody_drawn())
            return self._finish(state, painted)
        if state.get("art") and style.id == "data_art":
            note += f"\nThe current settings to edit:\n<current>\n{json.dumps(state['art'], indent=1)}\n</current>\n"
        elif style.builder == "svg":
            note += f"\nThe current SVG to edit:\n<current>\n{state.get('svg', '')}\n</current>\n"
        else:
            note += f"\nThe current build to edit:\n<current>\n{json.dumps(state.get('build') or {}, indent=1)}\n</current>\n"
        sch = scheme_of(state, art.palette)
        built = await self._build(concept, state, ctx, art, sch, redraw=False, usage=usage, fix=note, keep_research=True)
        if built is None:
            raise ImageProviderError("Claude's edit could not be drawn. Try rewording the instruction.")
        return self._finish(state, built)

    @staticmethod
    def _edited_note(state: dict[str, Any], concept: OpeningConcept, art: ArtDirection) -> str:
        """Tells a redraw of an edited opening image to keep the edits (the stored pitch alone would lose them)."""
        style = BY_ID.get(concept.style) or BY_ID[FALLBACK]
        if not art.edits or style.builder == "meme":  # an opening meme's own room reads the edits
            return ""
        if state.get("medium") == "raster":  # a painting's stored prompt is its brief: the edits alone say what to keep
            return painted_edit_note(art.edits)
        if state.get("art") and style.id == "data_art":
            return edit_note(art.edits, json.dumps(state["art"], indent=1), what="settings")
        if style.builder == "svg":
            return edit_note(art.edits, str(state.get("svg") or ""), what="svg") if state.get("svg") else ""
        build = state.get("build")
        return edit_note(art.edits, json.dumps(build, indent=1), what="build") if build else ""

    async def reword(
        self, spec: str, words: dict[str, str], art: ArtDirection, *, current_png: bytes | None = None, usage: UsageSink | None = None
    ) -> OpeningResult:
        """Retype the words of a code-drawn opening image and draw it again (no model call; numbers stay as they are).
        A painted cheat sheet is painted again with the new words, shown ``current_png`` so the rest stays."""
        state = load_state(spec)
        if state is None or not state.get("build"):
            raise ImageProviderError("Only cheat sheets, versus splits, big numbers, frameworks and charts have words to retype.")
        template = templates.get_template(str(state.get("template", "")))
        if template is None:
            raise ImageProviderError("This opening image has no words to retype.")
        build = templates.apply_words(OpeningBuild.model_validate(state["build"]), words)
        self._check_numbers(state, template, build, "New words")
        sch = scheme_of(state, art.palette)
        if state.get("medium") == "raster" and template.style == "cheat_sheet":
            note = "Replace the words with the ones quoted above, each in its place; keep the picture otherwise exactly as it is."
            ctx = OpeningContext(title="", markdown="", voice_profile="", brief=str(state.get("brief") or ""))
            painted = await self._paint(
                self._chosen_concept(state), ctx, art, sch, note=note, current=current_png, usage=usage, build=build
            )
            if painted is None:
                raise ImageProviderError(raster.failed("ChatGPT paints this picture", "Try again, or Redraw to let code draw the idea."))
            return self._finish(state, painted)
        return self._drawn_build(state, template, build, art)

    @staticmethod
    def _check_numbers(state: dict[str, Any], template: templates.Template, build: OpeningBuild, what: str) -> None:
        """A data opener never prints a number that was not researched, however its words were changed."""
        if not BY_ID[template.style].needs_data:
            return
        research = state.get("research") or {}
        problems = facts.check(
            build,
            research=str(research.get("text", "")),
            citations=[Citation(**c) for c in research.get("citations", [])],
            post=str(state.get("post_numbers", "")),
            steps=template.id == "waterfall",
            percent=build.unit.strip() == "%",
        )
        if problems:
            raise ImageProviderError(f"{what} cannot add numbers that were not researched: " + " ".join(problems[:2]))

    def _drawn_build(self, state: dict[str, Any], template: templates.Template, build: OpeningBuild, art: ArtDirection) -> OpeningResult:
        png, width, height = templates.draw(template, build, art.palette, scheme_of(state, art.palette))
        state["build"] = build.model_dump()
        caption = self._caption(build.caption, build)
        return OpeningResult(png, width, height, "claude-opening", json.dumps(state), build.alt, caption)

    def redraw_build(self, spec: str, build: OpeningBuild, art: ArtDirection) -> OpeningResult:
        """Draw a code-drawn opening image again from a build the author edited by hand (Source): no model call, and
        the same fact check as retyped words."""
        state = load_state(spec)
        template = templates.get_template(str((state or {}).get("template", "")))
        if state is None or template is None:
            raise ImageProviderError("This opening image has no layout to edit.")
        self._check_numbers(state, template, build, "An edited layout")
        return self._drawn_build(state, template, build, art)

    def with_meme(self, spec: str, meme: MemeResult) -> OpeningResult:
        """Store a changed opening meme (retyped words, another pitch) back into the opening state."""
        state = load_state(spec)
        if state is None:
            raise ImageProviderError(NOT_AN_OPENING)
        return self._from_meme(state, meme)

    # -- pitching and judging --------------------------------------------------------------

    def _styles_for(self, ctx: OpeningContext, only: str | None) -> list[str]:
        if only:
            return [only]
        if ctx.style in BY_ID:
            return [ctx.style]
        allowed = [s for s in (ctx.eligible or tuple(s.id for s in STYLES)) if s in BY_ID and ctx.humor >= BY_ID[s].min_humor]
        return allowed or [FALLBACK]

    async def _pitch(self, ctx: OpeningContext, only: str | None, exclude: list[str], usage: UsageSink | None) -> dict[str, Any]:
        await stage(*PITCHING)
        styles = self._styles_for(ctx, only)
        fixed = len(styles) == 1
        count = FIXED_COUNT if fixed else AUTO_COUNT
        suggested = [s for s in ctx.suggested if s in styles]
        mix_rule = (
            f"\nAll {count} concepts use the style `{styles[0]}`, each a different idea.\n"
            if fixed
            else (
                f"\nMix: at least two concepts are open visual metaphors (`editorial`) and at least one is `data_art`; the rest "
                f"use other styles, best fits for this post first: {', '.join(f'`{s}`' for s in suggested) or 'any'}.\n"
            )
        )
        # A style this author keeps is not one to vary away from (``opening/taste.py``).
        liked = set(ctx.taste.liked) if ctx.taste else set()
        recent = ", ".join(BY_ID[s].label for s in ctx.recent_styles if s in BY_ID and s not in liked)
        prompt = render(
            "opening_ideas",
            title=ctx.title,
            titles=("Other titles the author is considering: " + "; ".join(ctx.titles) + "\n") if ctx.titles else "",
            hook=ctx.hook or "(not planned)",
            image_brief=ctx.brief or "(none)",
            brief=ctx.post_brief.strip() or "(see the post)",
            humor=ctx.humor,
            formula=f"{ctx.formula}\n" if ctx.formula else "",
            note=f"The author's direction for this image: {ctx.note}\n" if ctx.note else "",
            styles=_style_menu(styles),
            templates=templates.menu(styles) or "(none of the chosen styles uses a template)",
            mix_rule=mix_rule,
            art_engines=(
                "   The data art engines:\n"
                + art_engines.engine_menu()
                + "\n   The silhouettes `constellation` can form:\n"
                + art_engines.masks.menu()
            )
            if "data_art" in styles
            else "",
            recent=(
                f"\nThis author's last opening images were: {recent}. Vary the look unless one of these is clearly best.\n"
                if recent and not fixed
                else ""
            )
            + ("" if fixed else opening_taste.note(ctx.taste))
            + (
                ""
                if fixed
                else "\n" + deal(ctx.markdown, seed=ctx.seed if ctx.seed is not None else random.randrange(1 << 30), humor=ctx.humor) + "\n"
            ),
            exclude=("\nThese ideas were already used; pitch different ones:\n" + "\n".join(f"- {e}" for e in exclude) + "\n")
            if exclude
            else "",
            post=IN_SYSTEM,
            count=count,
            medium=medium.opening_note(s for s in await self.paint_plan(ctx) if s in styles),
        )
        system = with_post(self.system, ctx.markdown)

        async def ask(note: str) -> OpeningIdeas:
            return await self.llm.structured(
                task="opening ideas",
                system=system,
                prompt=prompt + note,
                schema=OpeningIdeas,
                effort=self.settings.effort_opening_ideas,
                max_tokens=16000,
                usage=usage,
            )

        ideas = await ask("")
        concepts = self._clean(ideas.concepts, styles, fixed)
        problems = self._mix_problems(concepts, fixed, count)
        if problems:
            # One more pitch with the gaps quoted back; a second miss is accepted rather than failing the image.
            retry = self._clean(
                (
                    await ask("\n\nYour previous pitch had these problems; fix every one:\n" + "\n".join(f"- {p}" for p in problems))
                ).concepts,
                styles,
                fixed,
            )
            if len(self._mix_problems(retry, fixed, count)) < len(problems):
                concepts = retry
        if not concepts:
            raise ImageProviderError("Claude did not pitch any opening ideas. Click New idea to try again.")
        if self.settings.secondary.ideation:
            used = {c.concept.strip().casefold() for c in concepts}
            pitch = (
                prompt + "\n\nFor this guest round pitch two alternative concepts using the same style rules. "
                "Avoid these existing ideas:\n" + "\n".join(f"- {c.concept}" for c in concepts)
            )
            for guest in await guest_pitches(
                self.llm, self.settings, task="opening ideas", system=system, prompt=pitch, schema=OpeningIdeas, usage=usage
            ):
                for concept in self._clean(guest.concepts[:2], styles, fixed):
                    key = concept.concept.strip().casefold()
                    if not key or key in used:
                        continue
                    if concept.style == "data_art" and literal_objects(f"{concept.concept} {concept.content}"):
                        continue
                    used.add(key)
                    concepts.append(concept)
        entries = [c.model_dump() for c in concepts]
        for entry, concept in zip(entries, concepts, strict=True):
            entry["anchored"] = anchored(concept.anchor, ctx.markdown)
            entry["art_direction"] = medium.clip(concept.art_direction)
        summary = await self._judge(ctx, concepts, entries, usage)
        taste = None if fixed else ctx.taste
        if taste:  # Auto only: nudge the order toward the styles this author keeps, and say so on the card
            for entry in entries:
                if shift := opening_taste.nudge(taste, str(entry.get("style") or "")):
                    entry.setdefault("panel", {})["taste"] = shift
            # The board's "why" speaks for the pitch now on top, which the nudge may have changed.
            top = ranking({"concepts": entries})
            if top and (entries[top[0]].get("panel") or {}).get("note"):
                summary = str(entries[top[0]]["panel"]["note"])
        return {
            "_fresh": True,
            "version": STATE_VERSION,
            "room": "opening",
            "brief": ctx.brief,
            "mode": styles[0] if fixed else AUTO,
            "concepts": entries,
            "summary": summary,
            "chosen": None,
            "tried": [],
            **({"taste": {"liked": list(taste.liked), "passed": list(taste.passed)}} if taste else {}),
        }

    async def _pitch_more(self, state: dict[str, Any], ctx: OpeningContext, style: str | None, usage: UsageSink | None) -> dict[str, Any]:
        """Pitch a new round and add it to the board; earlier pitches keep their place, marks and scores."""
        old = list(state.get("concepts", []))
        fresh = await self._pitch(ctx, style, [str(c.get("concept") or "") for c in old], usage)
        entries, mapping, new = board.merge(old, fresh["concepts"], keep=_kept(state))
        merged = _remapped({**state, "mode": fresh["mode"], "summary": fresh["summary"], "_fresh": True}, entries, mapping)
        if "taste" in fresh:
            merged["taste"] = fresh["taste"]
        merged["_new"] = new
        return merged

    @staticmethod
    def _clean(concepts: list[OpeningConcept], styles: list[str], fixed: bool) -> list[OpeningConcept]:
        """Force a fixed style, drop styles not allowed, and give code-drawn styles a template they have."""
        out = []
        for concept in concepts:
            style_id = styles[0] if fixed else concept.style
            style = BY_ID.get(style_id)
            if style is None or style_id not in styles:
                continue
            template = concept.template if concept.template in style.templates else (style.templates[0] if style.templates else "")
            engine = concept.engine if style_id == "data_art" and concept.engine in art_engines.ENGINES else ""
            out.append(concept.model_copy(update={"style": style_id, "template": template, "engine": engine}))
        return out

    @staticmethod
    def _mix_problems(concepts: list[OpeningConcept], fixed: bool, count: int) -> list[str]:
        problems = []
        if len(concepts) < count:
            problems.append(f"Pitch {count} usable concepts (you gave {len(concepts)}).")
        if not fixed:
            if sum(c.style == "editorial" for c in concepts) < 2:
                problems.append("Include at least two open visual metaphors (`editorial`).")
            if not any(c.style == "data_art" for c in concepts):
                problems.append("Include at least one `data_art` concept.")
        for i, concept in enumerate(concepts):
            if concept.style == "data_art" and (objects := literal_objects(f"{concept.concept} {concept.content}")):
                problems.append(
                    f"Concept {i} (`data_art`) pictures {', '.join(objects[:4])}. Data art is built only from data marks (points, "
                    "bars, lines, waves, slices, sparkles): say which marks form each shape (a skyline of bars, a silhouette "
                    "traced in sparkles). Drawn objects, characters, icons and clip art belong in `editorial`."
                )
        return problems

    async def _judge(
        self, ctx: OpeningContext, concepts: list[OpeningConcept], entries: list[dict[str, Any]], usage: UsageSink | None
    ) -> str:
        """One judge call ranks the concepts; without an answer the pitch order stands. Unanchored concepts rank last."""
        result = await rank_pitches(
            self.llm,
            self.settings,
            context=self._panel_context(ctx),
            candidates=[_concept_text(c) for c in concepts],
            usage=usage,
            post=post_block(ctx.markdown),
        )
        for i, entry in enumerate(entries):
            if result is None:
                entry["panel"] = {"total": max(1, 6 - i), "vetoed": False, "note": "Not judged (the judge did not answer)."}
            else:
                entry["panel"] = result.entry(i)
            if not entry.get("anchored", True):
                entry["panel"]["vetoed"] = True
                entry["panel"]["note"] = ("Its quote is not in the post. " + str(entry["panel"].get("note") or "")).strip()
        if result is None:
            log.info("Opening judge did not answer; using pitch order")
            return ""
        best = result.best()
        return result.notes[best] if best is not None else ""

    # -- building ------------------------------------------------------------------------

    def _chosen_concept(self, state: dict[str, Any]) -> OpeningConcept:
        chosen = state.get("chosen")
        concepts = load_concepts(state)
        if isinstance(chosen, int) and 0 <= chosen < len(concepts):
            return concepts[chosen]
        return OpeningConcept(
            style=str(state.get("style") or FALLBACK),
            template=str(state.get("template") or ""),
            hook="",
            concept="",
            content="",
            data_claim="",
        )

    async def _build(
        self,
        concept: OpeningConcept,
        state: dict[str, Any],
        ctx: OpeningContext,
        art: ArtDirection,
        sch: Scheme | None = None,
        *,
        redraw: bool,
        usage: UsageSink | None,
        fix: str = "",
        keep_research: bool = False,
        meme_format: str | None = None,
        paint: bool = False,
        for_painting: bool = False,
        art_variants: int = 1,
    ) -> _Built | None:
        """Build one concept. ``paint`` (its style rolled painted) has GPT paint it, code building it only when that
        fails; ``for_painting`` asks a cheat sheet's words to suit a painting (fewer, shorter cards); ``art_variants``
        is how many takes of a data-art piece code draws for the judge."""
        style = BY_ID.get(concept.style) or BY_ID[FALLBACK]
        sch = sch or scheme_of(state, art.palette)
        if redraw and state.get("medium") == "raster" and style.id in PAINTED_STYLES:
            # A painted opener is painted again (with the redraw's twist and the author's edits); code draws it only if
            # painting is off. A cheat sheet is painted from its stored words, so retyped words survive.
            note = variation_for(art) + (painted_edit_note(art.edits) if art.edits else "")
            build = OpeningBuild.model_validate(state["build"]) if state.get("build") else None
            stored = "" if build is not None else str(state.get("prompt") or "")
            painted = await self._paint(concept, ctx, art, sch, prompt=stored, note=note, usage=usage, build=build)
            if painted is not None:
                return painted
        elif paint and style.id in PAINTED_STYLES:
            # A concept whose style rolled painted (a picked idea, the next idea, a redraw that rolled again).
            if style.id == "cheat_sheet":
                drawn = await self._build(concept, state, ctx, art, sch, redraw=redraw, usage=usage, fix=fix, for_painting=True)
                painted = await self._paint_cheat(concept, drawn, ctx, art, sch, usage=usage) if drawn is not None else None
                return painted or drawn
            painted = await self._paint(concept, ctx, art, sch, note=variation_for(art) if redraw else "", usage=usage)
            if painted is not None:
                return painted
        try:
            if style.builder == "meme":
                previous = str(state.get("meme") or "") if redraw and state.get("style") == "meme" and not meme_format else ""
                return await self._build_meme(concept, previous, ctx, art, usage, meme_format)
            if style.id == "data_art":
                return await self._build_art(
                    style, concept, state, ctx, art, sch, redraw=redraw, fix=fix, usage=usage, variants=art_variants
                )
            if style.builder == "svg":
                return await self._build_svg(style, concept, ctx, art, sch, redraw=redraw, fix=fix, usage=usage)
            return await self._build_template(
                style,
                concept,
                state,
                ctx,
                art,
                sch,
                redraw=redraw,
                fix=fix,
                keep_research=keep_research,
                usage=usage,
                painting=for_painting and style.id == "cheat_sheet",
            )
        except (ImageProviderError, LLMRefusalError) as exc:
            # This concept cannot be drawn (or researched); the next one gets its turn. Connection and credential
            # errors are not caught: they would fail every concept the same way.
            log.info("Opening %s could not be built: %s", style.id, exc)
            return None

    async def paint_plan(self, ctx: OpeningContext) -> set[str]:
        """The opening styles GPT paints for this image (each style's own roll; known before pitching)."""
        plan = set()
        for style_id, kind, suffix in PAINT_ROLLS:
            if await raster.use_native(self.llm, self.settings, f"opening:{ctx.title}{suffix}", kind):
                plan.add(style_id)
        return plan

    def _paint_brief(
        self, concept: OpeningConcept, ctx: OpeningContext, art: ArtDirection, sch: Scheme, build: OpeningBuild | None
    ) -> tuple[str, raster.Look, str, str]:
        """The painting brief for an opener concept, its house look, who plays the characters and the seed."""
        lead = f"The opening image and thumbnail of the blog post '{ctx.title}'." if ctx.title else "The opening image of a blog post."
        seed = f"opening:{ctx.title}:{concept.concept[:80]}"
        direction = concept.art_direction
        look: raster.Look
        if concept.style == "data_art":
            look = "glow"
            subject = f"{lead}\nData art built only from data marks; its idea: {concept.concept} {concept.content}".strip()
            if concept.engine in art_engines.TOPIC:
                subject += f"\nThe form the marks take: {art_engines.ENGINES[concept.engine]}"
        elif concept.style == "cheat_sheet" and build is not None:
            look, subject = "cheat_sheet", cheat_subject(ctx.title, build)
        else:
            look = raster.look_for("illustration", characters=casting.mentions_character(f"{concept.concept} {direction}"))
            subject = f"{lead}\nA visual metaphor: {concept.concept}"
            if concept.reader_takeaway:
                subject += f"\nWhat a reader should get at a glance: {concept.reader_takeaway}"
        kind = casting.paint_kind(seed, casting.requested_kind(cast=art.cast, note=f"{ctx.note} {art.note}", edits=art.edits))
        brief = raster.prompt_for(
            subject,
            shape=raster.aspect(1600, 900),
            look=look,
            scheme=sch,
            palette=art.palette,
            style=art.paint_style,
            motif=art.motif,
            taste=art.taste,
            cast=casting.cast_line(kind),
            art_direction=direction,
            extra=f"The author asked: {ctx.note}" if ctx.note else "",
        )
        return brief, look, kind, seed

    async def _paint(
        self,
        concept: OpeningConcept,
        ctx: OpeningContext,
        art: ArtDirection,
        sch: Scheme,
        *,
        prompt: str = "",
        note: str = "",
        current: bytes | None = None,
        usage: UsageSink | None,
        build: OpeningBuild | None = None,
    ) -> _Built | None:
        """A painted opener from GPT image generation, or None when painting is off or fails. ``prompt`` repaints a
        stored painting; ``note`` with ``current`` changes that picture, ``note`` alone is a redraw's twist; ``build``
        holds a cheat sheet's words (its brief is written from them)."""
        brief, look, kind, seed = self._paint_brief(concept, ctx, art, sch, build)
        base = prompt or brief
        library = paint_refs.for_painting(self.settings, look, cast_kind=kind, seed=seed)
        text, shown = raster.change_request(base, note=note, current=current, reference=art.reference, library=library, kept=art.edits)
        painted = await raster.paint(self.llm, text, attachments=shown, usage=usage)
        if painted is None:
            return None
        png, width, height = painted
        style = concept.style if concept.style in PAINTED_STYLES else FALLBACK
        state: dict[str, Any] = {"style": style, "template": "", "svg": None, "build": None, "medium": "raster", "prompt": base}
        if style == "cheat_sheet" and build is not None:
            state.update(template="cheat_grid", build=build.model_dump())
            return _Built(png, width, height, raster.PROVIDER, build.alt, self._caption(build.caption, build), state)
        alt = art_alt(concept) if style == "data_art" else concept.reader_takeaway or concept.concept
        return _Built(png, width, height, raster.PROVIDER, alt, "", state)

    async def _paint_cheat(
        self, concept: OpeningConcept, drawn: _Built, ctx: OpeningContext, art: ArtDirection, sch: Scheme, *, usage: UsageSink | None
    ) -> _Built | None:
        """GPT paints the cheat sheet whose words code just laid out (``drawn``, kept as the fallback); None if it fails."""
        if not drawn.state.get("build"):
            return None
        build = OpeningBuild.model_validate(drawn.state["build"])
        return await self._paint(concept.model_copy(update={"style": "cheat_sheet"}), ctx, art, sch, usage=usage, build=build)

    async def _build_art(
        self,
        style: OpeningStyle,
        concept: OpeningConcept,
        state: dict[str, Any],
        ctx: OpeningContext,
        art: ArtDirection,
        sch: Scheme,
        *,
        redraw: bool,
        fix: str,
        usage: UsageSink | None,
        variants: int = 1,
    ) -> _Built:
        """Data art from a code engine: Claude picks the engine and its dials (one small call), code draws it.
        ``variants`` above 1 also draws that many takes of the same settings in code (``alternates``), for the judge."""
        previous = state.get("art") if redraw else None
        variation = ""
        if previous:
            variation = (
                "This is a redraw. The previous settings were:\n"
                + json.dumps(previous)
                + "\nKeep what works, change the seed, and try one bolder dial (or another engine if it fits better).\n"
                + (variation_for(art, dimensions_for("hero", style.id)) or "")
            )
        # A judge's fix, an edit or a redraw critique speaks in pictures; code turns it into dial targets first.
        current = previous or state.get("art") or None
        improvements = art.improvement.improvements if art.improvement is not None and previous else []
        asked = "\n".join(part for part in (fix, *improvements) if part)
        changes = tune.dial_changes(asked, current) if current else {}
        prompt = render(
            "opening_build_art",
            title=ctx.title,
            concept=_concept_text(concept),
            variation=variation,
            fix=fix + tune.describe(changes, current),
            engines=art_engines.engine_menu(),
            shapes=art_engines.masks.menu(),
            pitched=(
                f"\nThe pitch named the engine `{concept.engine}`: use it unless the concept plainly needs another.\n"
                if concept.engine in art_engines.ENGINES and not current
                else ""
            ),
            post=IN_SYSTEM,
        )
        spec = await self.llm.structured(
            task="opening data art",
            system=with_post(self.system, ctx.markdown),
            prompt=prompt,
            schema=DataArtSpec,
            effort=self.settings.effort_images,
            max_tokens=4000,
            usage=usage,
        )
        spec = tune.enforce(spec, changes, current)
        if art_engines.engine_of(spec) == "constellation" and not spec.shape:
            # The silhouette is the whole point of this engine: one the concept names, never a default face.
            spec = spec.model_copy(update={"shape": art_engines.masks.for_text(f"{concept.concept} {concept.content}")})
        if previous and spec.seed == previous.get("seed"):
            spec = spec.model_copy(update={"seed": (spec.seed * 7919 + 13) % (2**31 - 1)})
        alt = art_alt(concept)

        def draw(take: DataArtSpec) -> _Built:
            png, width, height = svg_to_png(render_art(take, sch), width=1600)
            art_state = {"style": style.id, "template": "", "svg": None, "build": None, "art": take.model_dump()}
            return _Built(png, width, height, "claude-art", alt, "", art_state)

        # The extra takes cost no model call: the same engine and shape with another seed and colour treatment.
        first, *others = await asyncio.gather(*(asyncio.to_thread(draw, take) for take in art_engines.variants(spec, max(1, variants))))
        first.alternates = list(others)
        return first

    async def _build_svg(
        self,
        style: OpeningStyle,
        concept: OpeningConcept,
        ctx: OpeningContext,
        art: ArtDirection,
        sch: Scheme,
        *,
        redraw: bool,
        fix: str,
        usage: UsageSink | None,
    ) -> _Built:
        allowed = dimensions_for("hero", style.id)
        prompt = render(
            "opening_build_svg",
            style_label=style.label,
            style_rules=SVG_RULES.get(style.id, SVG_RULES[FALLBACK]),
            title=ctx.title,
            concept=_concept_text(concept),
            visual_style=art.visual_style,
            colors=sch.describe(),
            brand=art.brand,
            variation=(
                (variation_for(art, allowed) or "This is a redraw: keep the idea but give it a fresh composition and staging.")
                if redraw
                else ""
            ),
            fix=fix,
            image_guidance=art.image_guidance,
            post=IN_SYSTEM,
        )
        system = with_post(self.system, ctx.markdown)

        async def ask(note: str) -> SvgSpec:
            return await self.llm.structured(
                task=f"opening {style.id} drawing",
                system=system,
                prompt=prompt + note,
                schema=SvgSpec,
                effort=self.settings.effort_images,
                max_tokens=24000,
                usage=usage,
            )

        async def repair(made: SvgSpec, problems: str) -> SvgSpec:
            # A targeted repair of the SVG that failed its checks, not a new design.
            return await self.llm.structured(
                task=f"opening {style.id} drawing",
                system=system,
                prompt=repair_note(made.svg, problems, alt=made.alt, caption=made.caption),
                schema=SvgSpec,
                effort=self.settings.effort_images,
                max_tokens=REPAIR_MAX_TOKENS,
                usage=usage,
            )

        def draw(made: SvgSpec, last: bool) -> tuple[bytes, int, int]:
            # Free checks first (stray marks, dead references, text out of the crop band), and colors snapped to the scheme.
            # (The author's kept colors pass the snap; Freeform and an edit being drawn are not snapped: houserules.)
            colors = houserules.allowed(sch.allowed)
            report = lint(made.svg, size=(1600, 900), allowed_colors=colors, safe_band=(SAFE_TOP, SAFE_BOTTOM), what="the opening image")
            if report.problems and not last:
                raise ImageProviderError("\n".join(report.problems))
            made.svg = report.svg
            png, width, height = svg_to_png(made.svg, width=1600)
            if not _png_aspect_ok(width, height) and not houserules.freeform():  # Freeform lifts the 16:9 lock
                raise ImageProviderError("Use viewBox `0 0 1600 900`: the opening image must be 16:9.")
            return png, width, height

        made, (png, width, height) = await draw_with_retry(ask, draw, repair=repair)
        return _Built(
            png, width, height, "claude-svg", made.alt, made.caption, {"style": style.id, "template": "", "svg": made.svg, "build": None}
        )

    async def _build_template(
        self,
        style: OpeningStyle,
        concept: OpeningConcept,
        state: dict[str, Any],
        ctx: OpeningContext,
        art: ArtDirection,
        sch: Scheme,
        *,
        redraw: bool,
        fix: str,
        keep_research: bool,
        usage: UsageSink | None,
        painting: bool = False,
    ) -> _Built:
        template = templates.get_template(concept.template) or templates.get_template(style.templates[0])
        assert template is not None
        post_text = clip_post(ctx.markdown)  # what the system prompt shows (``post_block``), so the fact check matches
        research_text, citations = "", []
        if style.needs_data:
            stored = state.get("research") or {}
            if keep_research or (stored.get("claim") == concept.data_claim and stored.get("text")):
                research_text = str(stored.get("text", ""))
                citations = [Citation(**c) for c in stored.get("citations", [])]
            else:
                try:
                    result = await self.llm.research(
                        system=[SystemBlock(raw("reference_research_system"))],
                        prompt=render(
                            "opening_research",
                            title=ctx.title,
                            claim=concept.data_claim or concept.concept,
                            post=clip_post(ctx.markdown, 5000, tail=0),
                        ),
                        effort=self.settings.effort_research,
                        max_searches=self.settings.opening_max_searches,
                        usage=usage,
                    )
                except LLMError as exc:
                    # Without research the post's own numbers may still carry the chart; the fact check decides.
                    log.info("Opening research failed: %s", exc)
                    result = ResearchResult(text="", citations=[])
                research_text, citations = result.text, result.citations
            state["research"] = {
                "claim": concept.data_claim,
                "text": research_text,
                "citations": [{"url": c.url, "title": c.title, "cited_text": c.cited_text} for c in citations],
            }
        facts_block = ""
        if style.needs_data:
            cites = "\n".join(f"- [{c.title or c.url}]({c.url})" + (f': "{c.cited_text}"' if c.cited_text else "") for c in citations)
            facts_block = (
                "\nEvery number you print must appear in this research or in the post, exactly as found (no estimates, "
                "no rounding a range into a point). Source URLs must be ones listed here; for a number from the post, "
                "use the source title 'This post' and an empty URL. If the research did not find the numbers, use the "
                "post's own numbers or a different point the found numbers support.\n"
                f"<research>\n{research_text or '(nothing found)'}\n</research>\n<citations>\n{cites or '(none)'}\n</citations>\n"
            )

        prompt = render(
            "opening_build_template",
            data_word=" and data" if template.is_chart or style.needs_data else "",
            spec=templates.build_spec(template),
            title=ctx.title,
            concept=_concept_text(concept),
            variation=(
                (variation_for(art, (), kind="template") or "This is a redraw: keep the idea but find fresher, sharper wording.")
                if redraw
                else ""
            ),
            fix=fix
            + (
                "\nAn image model will paint this cheat sheet from your words and letter each one exactly: give 4-6 items, "
                "each label a few words and each detail at most 60 characters.\n"
                if painting
                else ""
            ),
            facts=facts_block,
            image_guidance=art.image_guidance,
            post=IN_SYSTEM,
        )
        system = with_post(self.system, ctx.markdown)

        async def ask(note: str) -> OpeningBuild:
            return await self.llm.structured(
                task=f"opening {template.id} build",
                system=system,
                prompt=prompt + note,
                schema=OpeningBuild,
                effort=self.settings.effort_images,
                max_tokens=16000,
                usage=usage,
            )

        def draw(build: OpeningBuild, last: bool) -> tuple[bytes, int, int]:
            blocking, wordy = templates.validate(template, build)
            if style.needs_data:
                blocking += facts.check(
                    build,
                    research=research_text,
                    citations=citations,
                    post=post_text,
                    steps=template.id == "waterfall",
                    percent=build.unit.strip() == "%",
                )
            if blocking or (wordy and not last):
                raise ImageProviderError("\n".join(blocking + wordy))
            return templates.draw(template, build, art.palette, sch)

        build, (png, width, height) = await draw_with_retry(ask, draw)
        extra = {"style": style.id, "template": template.id, "svg": None, "build": build.model_dump()}
        if style.needs_data:
            extra["post_numbers"] = " ".join(f"{n:g}" for n in sorted(facts.numbers_in(post_text)))
        return _Built(png, width, height, "claude-opening", build.alt, self._caption(build.caption, build), extra)

    async def _build_meme(
        self,
        concept: OpeningConcept,
        previous: str,
        ctx: OpeningContext,
        art: ArtDirection,
        usage: UsageSink | None,
        meme_format: str | None = None,
    ) -> _Built:
        """The meme room pitches and draws the opener from the winning premise; a redraw keeps its joke."""
        base = ctx.meme_context or MemeContext(
            title=ctx.title, markdown=ctx.markdown, voice_profile=ctx.voice_profile, brief="", humor=ctx.humor
        )
        meme_ctx = replace(base, brief=f"{concept.concept} ({concept.hook})", position="opening", opening="", joke="")
        meme = await self.memes.make(previous, meme_ctx, art, redraw=bool(previous), meme_format=meme_format, finalists=False, usage=usage)
        return _Built(
            meme.png,
            meme.width,
            meme.height,
            meme.provider,
            meme.alt,
            meme.caption,
            {"style": "meme", "template": "", "svg": None, "build": None, "meme": meme.spec}
            | ({"scheme": str(inner["scheme"])} if (inner := load_meme_state(meme.spec)) and inner.get("scheme") else {}),
        )

    # -- finish ------------------------------------------------------------------------------

    def _finish(self, state: dict[str, Any], built: _Built) -> OpeningResult:
        if "art" not in built.state:
            state.pop("art", None)
        if built.state.get("medium") != "raster":  # a painted opening meme keeps its painting in the meme state
            state.pop("medium", None)
            state.pop("prompt", None)
        state.update(built.state)
        return OpeningResult(built.png, built.width, built.height, built.provider, json.dumps(state), built.alt, built.caption)

    def _from_meme(self, state: dict[str, Any], meme: MemeResult) -> OpeningResult:
        state["meme"] = meme.spec
        state["style"] = "meme"
        return OpeningResult(meme.png, meme.width, meme.height, meme.provider, json.dumps(state), meme.alt, meme.caption)

    @staticmethod
    def _caption(caption: str, build: OpeningBuild) -> str:
        line = templates.source_line(build)
        caption = caption.strip()
        if line and "source" not in caption.lower():
            caption = f"{caption} {line}.".strip()
        return caption
