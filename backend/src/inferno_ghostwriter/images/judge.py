"""The judge for every image: one call ranks the pitched ideas, one vision call ranks the drawn candidates.

1. ``rank_pitches`` scores every pitch as text (story fit, clarity at a glance, surprise) and may veto one that is
   false, off-topic or cannot be drawn well. For memes it may also punch up the winner's words.
2. ``judge_sheet`` looks at every drawn candidate at once (one image each, in order), together with the author's own
   reference images when the library has a match (``images/references.py``): "does this read as the original meme",
   "does this meet this bar". It says in one sentence what each picture shows to a stranger, scores it and gives one
   concrete fix. The best few are refined with their fix and shown to the author as finalists. A single picture is
   judged too (nothing ships unscored), and the opener's sheet adds a feed-size strip so legibility as a thumbnail counts.
3. ``rejudge`` checks a refined picture against the one before its fix (one small vision call) and keeps the better,
   with its real score: a fix that made things worse is dropped.

A picture that teaches (a diagram, an illustration, a chart) is also scored on ``concept_fit``: does what it reads as
deliver the claim the text needs from it (``images/briefs.py``)? That score is 40% of its total, and a winner below
``CONCEPT_BAR`` is always refined with the judge's fix, however polished it looks.

What the judge says a picture shows (``reads_as``) is the alt text of the picture that ships (``alt_from``): it was
written by looking at the picture, not from the idea it was meant to be.

Every call can carry the post's cached system block (``story.post_block``), the same text the rooms send, so the
judge reads the post from the prompt cache instead of from its prompt.

Both calls are blind and shuffled: candidates are never labelled with the model that made them (a picture is judged
on what it shows, so no maker is favoured or penalised for its name), and they are shown in an order seeded from
their content (``shown_order``) rather than pitch order, so the pitch judge's favourite is not always "candidate 0".
Ties still fall back to pitch order. ``rejudge`` is blind too: it does not say which version carries its own fix.

Optional judges contribute to the score. Claude's judgment has the larger share and controls vetoes and fixes.
Neither call ever fails an image: on an error (or a connection that cannot send pictures) the pitch order stands.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import random
from collections.abc import Sequence
from contextvars import ContextVar
from dataclasses import dataclass, field

from pydantic import BaseModel, Field

from inferno_ghostwriter.config import Settings, fanout
from inferno_ghostwriter.images import houserules
from inferno_ghostwriter.images.base import feed_strip, thumbnail_png
from inferno_ghostwriter.llm import LLM, LLMError, SystemBlock
from inferno_ghostwriter.llm.base import LLMImagesUnsupportedError, T, UsageSink
from inferno_ghostwriter.llm.router import lead_provider
from inferno_ghostwriter.llm.secondary import MODEL_IDS
from inferno_ghostwriter.prompts import raw, render

log = logging.getLogger(__name__)

MODELS = {"opus": "claude-opus-5-5", "sonnet": "claude-sonnet-5-5", "haiku": "claude-haiku-5-5"}

CRUDE_FIGURES = (
    "A crude or stiff person or animal (a circle head on a blob body, stick limbs, dot eyes, a mannequin pose) makes any "
    "picture look amateur: score it 3 or lower and ask in `fix` for the scene without it."
)
# What a strong picture of each kind does, beyond the general bar; ``judge_sheet`` adds the lines for the kinds it is
# shown (opening style ids and in-body kinds share this table).
KIND_CRITERIA: dict[str, str] = {
    "diagram": (
        "Diagrams: first ask whether this is the right structure for the idea (a loop drawn as a loop, a choice as a "
        "tree, a comparison side by side; steps in a row for something that is not a sequence is the wrong picture, "
        "however tidy), then whether a skim reader who reads nothing else learns the point from the picture alone. "
        "After that: a clear hierarchy (one highlighted item the eye finds first, then the rest), the takeaway visible "
        "on the picture itself, and the right density: 4-6 parts each with a specific note teaches; three bare boxes or "
        "a wall of tiny text does not. Parallel labels; arrows and links that say what moves."
    ),
    "data_art": (
        "Data art: striking at thumbnail size (judge it as a 300 px feed image), one focal structure or accent that pulls "
        "the eye, rich colour (a muddy or one-hue piece scores low), and a shape built from data marks (bars, slices, waves, "
        "points, sparkles) that hints at the post's subject: a skyline of bars or a silhouette made of sparkles is a "
        "strength. A pretty texture with no focus scores low; so does a drawn object, a character, an icon or clip art."
    ),
    "chart": "Charts: one message readable in three seconds, the key series or bar emphasized, honest axes, no chartjunk.",
    "editorial": "Visual metaphors: one physical scene that acts out the post's mechanism, one focal point, no headline text. "
    + CRUDE_FIGURES,
    "illustration": (
        "Illustrations: one clear subject that adds to the paragraph, not decoration; no clutter around it. Up to four "
        "short callouts that name what the reader is looking at help; a paragraph of text in the picture does not. " + CRUDE_FIGURES
    ),
    "meme": "Memes: reads instantly as its format, the punchline legible at a glance, about this post, actually funny.",
    "icon": "Icons: one bold subject readable at 64 px, a consistent stroke and fill, no tiny detail, no letters.",
    "cheat_sheet": (
        "Cheat sheets: every word matches the quoted words exactly (name any misspelled, missing, duplicated or invented "
        "word in `fix`, and set `text_ok` false), a clear grid and hierarchy, scannable in ten seconds."
    ),
    # Added for any candidate designed as a slide (``body.slide_kinds``), whatever its kind.
    "slide": (
        "Slides: judge it as a slide a top presentation designer would hand over, turned into a picture: one idea, one "
        "focus the eye finds first, sizes that follow importance, at least half the canvas empty, words a skimmer reads "
        "in five seconds. Score machine-made tells low and name the worst in `fix`: a footer, page number, logo or "
        "source line; a title bar or topic headline ('Overview'); bullet lists; a grid of identical text cards; "
        "everything centered and mirrored for no reason; decorative icons beside every word; slogans, buzzwords, "
        "'not just X, but Y'; text crammed small."
    ),
    # Added to a sheet with any generated picture (``painted_kinds``). Worded for every candidate, never naming a maker:
    # a rule aimed at "pictures generated by GPT" told the judge who made what and penalised paintings alone.
    "painted": (
        "Every candidate, however it was made: penalise rendering artifacts hard: garbled, misspelled or invented "
        "lettering, extra or melted fingers and limbs, warped faces, duplicated characters, fake logos or watermarks, a "
        "photoreal likeness of a real person (a famous meme's stylized cartoon homage of its original cast is intended, "
        "and is not a fault). Set `text_ok` false when its words differ from the quoted ones."
    ),
}


# Kinds whose job is to teach one idea: their score is blended with ``concept_fit``, and pitches for the two that
# are all structure (a diagram, a chart) are ranked on fit and clarity before surprise.
CONCEPT_KINDS = frozenset({"diagram", "illustration", "chart"})
STRUCTURE_KINDS = frozenset({"diagram", "chart"})
CONCEPT_BAR = 7
"""A winner whose ``concept_fit`` is below this is always rebuilt with the judge's fix."""


def painted_kinds(kinds: Sequence[str], painted: Sequence[bool]) -> list[str]:
    """The sheet's kinds plus ``painted`` when any candidate was generated by GPT (its artifacts are judged too)."""
    return [*kinds, "painted"] if any(painted) else list(kinds)


def criteria_for(kinds: Sequence[str]) -> str:
    """The kind-specific criteria for the kinds on the sheet ('' when none has any). A Freeform image (the author
    turned the house style rules off) is judged without them, except the checks on GPT's lettering and artifacts."""
    if houserules.freeform():
        painted = f"- {KIND_CRITERIA['painted']}\n" if "painted" in kinds else ""
        return f"{houserules.FREEFORM_JUDGE}\n{painted}"
    lines = list(dict.fromkeys(KIND_CRITERIA[k] for k in kinds if k in KIND_CRITERIA))
    if not lines:
        return ""
    return "Judge each candidate by its kind too:\n" + "\n".join(f"- {line}" for line in lines) + "\n"


class SlotWords(BaseModel):
    slot: str
    text: str


class PitchScore(BaseModel):
    candidate: int = Field(description="Index of the pitch, from 0.")
    story_fit: int = Field(description="1-10: is it about THIS post's point, so a reader of the post nods?")
    clarity: int = Field(description="1-10: does a stranger get it in three seconds at phone size?")
    surprise: int = Field(description="1-10: is it fresh, funny or striking rather than the obvious picture?")
    veto: bool = Field(False, description="True only if it is false, off-topic, mean, or cannot be drawn well in its format.")
    note: str = Field(description="One line: the strongest point, then the biggest risk.")


class PitchRanking(BaseModel):
    scores: list[PitchScore] = Field(description="One entry per pitch, in order.")
    punch_up: list[SlotWords] = Field(
        default_factory=list, description="Memes only: sharper final words for your top pitch, every slot. Empty otherwise."
    )
    punch_for: int = Field(-1, description="The pitch the punch-up is for; -1 if none.")


class SheetScore(BaseModel):
    candidate: int = Field(description="Index of the candidate picture, from 0.")
    reads_as: str = Field(description="One sentence: what this picture says to a stranger scrolling past.")
    score: int = Field(
        description="1-10 by the levels in your instructions: 9-10 send it to a friend, 7-8 lands with one small fix, 5-6 the "
        "point must be worked out or one visible flaw, 3-4 misses the point or a clear fault, 1-2 broken or off-topic."
    )
    fidelity: int = Field(0, description="1-10 how faithfully it reads as the reference/original format; 0 when there is none.")
    concept_fit: int = Field(
        0,
        description="1-10: does what the picture reads as deliver the claim it is there to make? 0 when no claim is given.",
    )
    teaches: int = Field(
        0,
        description="1-10: does a skimmer learn more from this picture than from the paragraph alone (a structure, a "
        "comparison, a number made visible)? 0 when no claim is given.",
    )
    fix: str = Field("", description="One concrete change that would most lift it (a word, a position, a color, a cut). '' if none.")
    text_ok: bool = Field(
        True,
        description="False only when the lettering differs from the words it was meant to show (misspelled, missing or invented).",
    )


class SheetVerdict(BaseModel):
    scores: list[SheetScore] = Field(description="One entry per candidate, in order.")
    why: str = Field(description="One sentence on why the best one wins, naming it by its idea.")


@dataclass
class Ranking:
    totals: list[float]
    notes: list[str]
    vetoed: set[int] = field(default_factory=set)
    punch_up: list[SlotWords] = field(default_factory=list)
    punch_for: int = -1

    def order(self) -> list[int]:
        return sorted(range(len(self.totals)), key=lambda i: (i not in self.vetoed, self.totals[i]), reverse=True)

    def best(self) -> int | None:
        order = self.order()
        return order[0] if order else None

    def entry(self, i: int) -> dict[str, object]:
        """What one pitch stores about its judging (shown on the ideas board)."""
        return {"total": round(self.totals[i], 2), "vetoed": i in self.vetoed, "note": self.notes[i]}


@dataclass
class Sheet:
    scores: list[float]
    reads_as: list[str]
    fixes: list[str]
    fidelity: list[int]
    why: str = ""
    # False where the judge saw lettering that differs from the quoted words (a painted cheat sheet or meme).
    text_ok: list[bool] = field(default_factory=list)
    # 1-10 per candidate: does it deliver the claim it is there to make; 0 where the judge was given none.
    concept_fit: list[int] = field(default_factory=list)

    def words_ok(self, k: int) -> bool:
        return self.text_ok[k] if 0 <= k < len(self.text_ok) else True

    def fit(self, k: int) -> int:
        return self.concept_fit[k] if 0 <= k < len(self.concept_fit) else 0

    def order(self) -> list[int]:
        return sorted(range(len(self.scores)), key=lambda i: self.scores[i], reverse=True)


# Why the last judging call in this task gave no verdict (``skip_note``): the rooms store it, the card shows it.
# Past tense: the note stays with the picture it describes. Only a new round of ideas runs the judge again (a plain
# Redraw, a picked idea or the next idea draws one picture with no comparison).
NO_EYES = (
    "No signed-in model could look at the pictures (Claude Code cannot be shown them), so the best-ranked idea was "
    "shown without being compared or fixed. Sign in to ChatGPT in Settings, then pitch new ideas to have them judged."
)
NO_ANSWER = (
    "The picture judge did not answer, so the best-ranked idea was shown without being compared. Pitch new ideas "
    "(Ideas) to have them judged."
)
_skip: ContextVar[str] = ContextVar("judge_skip", default="")


def skip_note() -> str:
    """Why the last judging call in this task returned no verdict: no model could see the pictures, or none answered.
    A room calls it right after ``judge_sheet`` returned None (in-body images had no record of this at all; openers and
    memes always blamed the connection, LOOP.md, loop 2 round 7)."""
    return _skip.get() or NO_ANSWER


def shown_order(count: int, *keys: str | bytes) -> list[int]:
    """The order candidates are shown to a judge: ``shown[p]`` is the original index of the candidate shown at
    position ``p``. Seeded from the candidates themselves (``keys``), so a sheet is always shown the same way (a rerun
    is reproducible) while the pitch judge's favourite lands anywhere: an LLM judge favours what it reads first."""
    digest = hashlib.sha256()
    for key in keys:
        digest.update(key if isinstance(key, bytes) else key.encode("utf-8"))
        digest.update(b"\0")
    order = list(range(count))
    random.Random(digest.digest()).shuffle(order)
    return order


def _numbered(items: Sequence[str], shown: Sequence[int]) -> str:
    return "\n".join(f"{p}. {items[i]}" for p, i in enumerate(shown))


def _model(spec: str) -> tuple[str | None, str]:
    model, _, effort = spec.partition(":")
    return (MODELS.get(model, model) if model else None), (effort or "medium")


SYSTEM = [SystemBlock(raw("image_judge_system"), cache=True, ttl="1h")]
# The width a feed shows a thumbnail at, for the opener's legibility check.
FEED_WIDTH = 300


async def _review(
    llm: LLM,
    settings: Settings,
    *,
    task: str,
    prompt: str,
    schema: type[T],
    usage: UsageSink | None,
    images: list[bytes] | None = None,
    post: SystemBlock | None = None,
) -> tuple[T | None, list[T]]:
    model, effort = _model(settings.image_judge)
    system = [*SYSTEM, post] if post is not None else SYSTEM
    _skip.set("")  # a reason from an earlier image in this task must not describe this one

    blind: list[bool] = []

    async def ask(model_id: str | None, reasoning: str) -> T | None:
        try:
            return await llm.structured(
                task=task,
                system=system,
                prompt=prompt,
                schema=schema,
                effort=reasoning,
                max_tokens=8000,
                usage=usage,
                images=images,
                model=model_id,
            )
        except LLMImagesUnsupportedError:
            blind.append(True)
            return None
        except LLMError as exc:
            log.info("%s failed on %s: %s", task, model_id or "Claude", exc)
            blind.append(False)
            return None

    # When image routing already sends the lead judgment to an optional model, it does not vote twice.
    lead = await lead_provider(llm, task, images)
    guests = [
        MODEL_IDS[provider]
        for provider in dict.fromkeys(settings.secondary.judges)
        if (not images or provider == "codex") and MODEL_IDS[provider] != model and provider != lead
    ]
    if not guests:
        primary, extra = await ask(model, effort), []
    else:
        primary, *extra = await asyncio.gather(ask(model, effort), *(ask(model_id, "medium") for model_id in guests))
    answered = [verdict for verdict in extra if verdict is not None]
    if primary is None and not answered:
        _skip.set(NO_EYES if blind and all(blind) else NO_ANSWER)
    return primary, answered


def to_refine(scores: Sequence[float], ranked: Sequence[int], settings: Settings, concept_fit: Sequence[int] = ()) -> list[int]:
    """The judge's best candidates worth another build with its fix: the top ``image_refine``, and only those
    scoring below ``image_refine_below`` (a picture that already works is shown as built). A winner that misses its
    claim (``concept_fit`` below ``CONCEPT_BAR``) is always among them: a polished picture of the wrong idea is the
    failure readers notice."""
    fan = fanout(settings)
    picks = [k for k in ranked[: max(0, fan.refine)] if scores[k] < fan.refine_below]
    if ranked and ranked[0] not in picks and ranked[0] < len(concept_fit) and 0 < concept_fit[ranked[0]] < CONCEPT_BAR:
        picks.insert(0, ranked[0])
    return picks


def _blend(primary: float | None, guests: list[float], default: float) -> float:
    if not guests:
        return primary if primary is not None else default
    extra = sum(guests) / len(guests)
    return (2 * primary + extra) / 3 if primary is not None else extra


def _pitch_total(score: PitchScore, kind: str = "") -> float:
    fit, clarity, surprise = [max(1, min(10, value)) for value in (score.story_fit, score.clarity, score.surprise)]
    if kind in STRUCTURE_KINDS:  # a diagram or chart has to be right and readable; novelty is a tiebreak
        return fit * 0.5 + clarity * 0.4 + surprise * 0.1
    return fit * 0.4 + clarity * 0.35 + surprise * 0.25


async def rank_pitches(
    llm: LLM,
    settings: Settings,
    *,
    context: str,
    candidates: Sequence[str],
    punch_up: bool = False,
    usage: UsageSink | None = None,
    post: SystemBlock | None = None,
    kinds: Sequence[str] = (),
    claim: str = "",
) -> Ranking | None:
    """Score pitches, preserving Claude's veto and copy decisions. ``kinds`` (one per pitch) weights a diagram or
    chart pitch on fit and clarity; ``claim`` is what the written text needs the picture to deliver."""
    if not candidates:
        return None

    def kind(i: int) -> str:
        return kinds[i] if i < len(kinds) else ""

    shown = shown_order(len(candidates), *candidates)
    verdict, guests = await _review(
        llm,
        settings,
        task="image pitch judge",
        prompt=render(
            "image_judge_pitches",
            context=context,
            candidates=_numbered(candidates, shown),
            count=len(candidates),
            punch_up=(
                "\nThese are memes: for your top pitch, also write sharper final words for every slot as `punch_up` "
                "(same slots, within each limit) and set `punch_for` to its index.\n"
                if punch_up
                else ""
            )
            + (
                f"\nThe claim this picture must deliver (read from the finished post): {claim}\n`story_fit` is how well a "
                "pitch delivers exactly that; a pitch that shows something next to it scores low however good it looks.\n"
                if claim
                else ""
            ),
        ),
        schema=PitchRanking,
        usage=usage,
        post=post,
    )
    # The judges answer by shown position; everything below works in the rooms' own order.
    by = {shown[s.candidate]: s for s in verdict.scores if 0 <= s.candidate < len(candidates)} if verdict else {}
    extra = [{shown[s.candidate]: s for s in guest.scores if 0 <= s.candidate < len(candidates)} for guest in guests]
    extra = [row for row in extra if len(row) == len(candidates)]
    if not by and not extra:
        return None
    totals, notes, vetoed = [], [], set()
    for i in range(len(candidates)):
        s = by.get(i)
        totals.append(_blend(_pitch_total(s, kind(i)) if s else None, [_pitch_total(row[i], kind(i)) for row in extra], 5.0))
        notes.append(s.note.strip() if s else next((row[i].note.strip() for row in extra if row[i].note.strip()), ""))
        if s and s.veto:
            vetoed.add(i)
    punch_for = verdict.punch_for if verdict and punch_up else -1
    return Ranking(
        totals,
        notes,
        vetoed,
        verdict.punch_up if verdict and punch_up else [],
        shown[punch_for] if 0 <= punch_for < len(candidates) else -1,
    )


async def judge_sheet(
    llm: LLM,
    settings: Settings,
    *,
    context: str,
    candidates: Sequence[str],
    pngs: Sequence[bytes],
    references: Sequence[bytes] = (),
    reference_note: str = "",
    kinds: Sequence[str] = (),
    usage: UsageSink | None = None,
    post: SystemBlock | None = None,
    feed: bool = False,
    task: str = "image sheet judge",
    checklist: str = "",
    claim: str = "",
) -> Sheet | None:
    """Look at every drawn candidate at once (one is judged too); None when pictures cannot be sent or the judge did
    not answer. ``feed`` adds one strip of every candidate at feed size, so a picture that only reads large loses.

    ``kinds`` (an opening style id or in-body kind per candidate) adds what a strong picture of each kind does.
    ``checklist`` (memes: the originals' scenes, ``memes.scenes.checklist``) has the judge score fidelity against the
    written scene, so a famous format is checked even when the library holds no picture of its original.
    ``claim`` is the one thing the picture is there to say: the judge scores ``concept_fit`` against it, which is
    40% of the total for a diagram, illustration or chart candidate."""
    if not pngs or len(pngs) != len(candidates):
        _skip.set("")
        return None
    order = shown_order(len(pngs), *candidates, *pngs)
    pngs = [pngs[i] for i in order]
    refs = list(references)
    shown = (
        f"The first {len(refs)} attached image(s) are REFERENCES ({reference_note or 'the quality bar'}); they are not candidates. "
        f"The next {len(pngs)} images are the candidates in order (candidate 0 first)."
        if refs
        else f"The {len(pngs)} attached images are the candidates in order (candidate 0 first)."
    )
    strip: list[bytes] = []
    if feed:
        try:
            strip = [feed_strip(list(pngs), FEED_WIDTH)]
        except (OSError, ValueError):  # a picture Pillow cannot read is still judged at full size
            strip = []
    if strip:
        shown += (
            f" The last image shows the same {len(pngs)} candidate(s) side by side at feed size ({FEED_WIDTH}px wide each, "
            "left to right in order): this is how most readers first see it, so a picture whose words or idea do not read "
            "at that size scores lower."
        )
    verdict, guests = await _review(
        llm,
        settings,
        task=task,
        prompt=render(
            "image_judge_sheet",
            context=context,
            candidates=_numbered(candidates, order),
            shown=shown,
            fidelity=_fidelity(checklist, originals=bool(refs) and reference_note.startswith("the original")),
            count=len(pngs),
            criteria=criteria_for(kinds),
            concept=(
                f"The claim each picture must deliver (read from the finished post): {claim}\nScore `concept_fit` 1-10: "
                "compare your own `reads_as` with that claim. 9-10 a stranger gets exactly this point from the picture "
                "alone; 6-7 the right subject but the point has to be worked out; 1-4 it shows something else, or the "
                f"wrong structure for the idea. When `concept_fit` is below {CONCEPT_BAR}, `fix` must be the change that "
                "makes the picture deliver the claim (what to show, label or emphasize), not a polish note.\nScore "
                "`teaches` 1-10: what a skimmer learns from the picture that the paragraph alone does not give them. 9-10 "
                "a structure, comparison or number made visible that would take a paragraph to explain; 5-6 it repeats "
                "the paragraph as a picture; 1-3 decoration.\n"
                if claim
                else "Leave `concept_fit` at 0.\n"
            ),
        ),
        schema=SheetVerdict,
        usage=usage,
        images=[*refs, *pngs, *strip],
        post=post,
    )
    # The judges answer by shown position; the sheet is returned in the rooms' own order.
    by = {order[s.candidate]: s for s in verdict.scores if 0 <= s.candidate < len(pngs)} if verdict else {}
    extra = [{order[s.candidate]: s for s in guest.scores if 0 <= s.candidate < len(pngs)} for guest in guests]
    complete = [(guest, row) for guest, row in zip(guests, extra, strict=True) if len(row) == len(pngs)]
    if not by and not complete:
        return None
    lead = verdict if by else complete[0][0]

    def score(item: SheetScore, kind: str) -> float:
        base = float(max(1, min(10, item.score)))
        fit = max(0, min(10, item.concept_fit)) if claim and kind in CONCEPT_KINDS else 0
        teaches = max(0, min(10, item.teaches)) if fit else 0
        if fit and teaches:  # polish counts for less than making the point and teaching something the text does not
            return base * 0.5 + fit * 0.3 + teaches * 0.2
        if fit:  # a picture that teaches: polish counts for less than making the point
            return base * 0.6 + fit * 0.4
        fid = max(0, min(10, item.fidelity))
        return base * 0.6 + fid * 0.4 if fid else base

    scores, reads, fixes, fidelity, text_ok, concept_fit = [], [], [], [], [], []
    for i in range(len(pngs)):
        s = by.get(i)
        kind = kinds[i] if i < len(kinds) else ""
        text_ok.append(s.text_ok if s else True)
        scores.append(_blend(score(s, kind) if s else None, [score(row[i], kind) for _, row in complete], 4.0))
        display = s or (complete[0][1][i] if complete else None)
        reads.append(display.reads_as.strip() if display else "")
        fixes.append(s.fix.strip() if s else "")
        fidelity.append(max(0, min(10, display.fidelity)) if display else 0)
        concept_fit.append(max(0, min(10, display.concept_fit)) if display and claim and kind in CONCEPT_KINDS else 0)
    return Sheet(scores, reads, fixes, fidelity, lead.why.strip() if lead else "", text_ok, concept_fit)


def _fidelity(checklist: str, *, originals: bool) -> str:
    """How the sheet judge scores fidelity: against the originals' written scenes, their pictures, both or neither."""
    if checklist:
        return (
            "Score `fidelity` 1-10 for every candidate whose format is listed below: does it read instantly as its original "
            "meme? Check it against the original's scene"
            + (" and the reference picture of the original" if originals else "")
            + ": the setting, the camera, who stands where, which way each body and gaze points, the wardrobe and props, "
            "the face each beat needs, and where the words sit. A candidate that misses something its scene says it must "
            "show scores 4 or less, and its `fix` names the worst miss in words a restaging can act on (a pose, a face, a "
            "prop, a camera distance). A remix the pitch asked for is not a miss. Leave `fidelity` at 0 for a candidate "
            "whose format is not listed.\n"
            f"<originals>\n{checklist}\n</originals>\n"
        )
    if originals:
        return (
            "Score `fidelity`: does each candidate read instantly as the referenced original (layout, poses, who looks "
            "where, signature colors, where the words sit)? A meme that does not read as its original fails.\n"
        )
    return "Leave `fidelity` at 0 unless a reference is the original format.\n"


@dataclass
class Rejudged:
    """The judge's second look at a refined picture: whether the fix helped, and the kept picture's real verdict."""

    keep_after: bool
    score: float
    reads_as: str
    fix: str
    concept_fit: int = 0


async def rejudge(
    llm: LLM,
    settings: Settings,
    *,
    context: str,
    candidate: str,
    fix: str,
    before: bytes,
    after: bytes,
    usage: UsageSink | None = None,
    post: SystemBlock | None = None,
    references: Sequence[bytes] = (),
    reference_note: str = "",
    checklist: str = "",
    kind: str = "",
    claim: str = "",
) -> Rejudged | None:
    """Judge a refined picture against the one before the fix in one small vision call (two candidates) and say
    which to keep, with its own score; None when the judge cannot look (then the refined picture stands, as before).
    A tie keeps the refined one: the judge asked for that change.

    Blind: the judge is not told which version is which or what was changed (``fix`` stays for the caller's records),
    and ``judge_sheet`` shuffles the two. Told "1 is after the change you asked for", a judge grades its own advice.

    A meme passes its original along (``references``, ``checklist``), so a fix that made the picture prettier but
    less like its original is not kept."""
    sheet = await judge_sheet(
        llm,
        settings,
        context=f"{context}\n\nBoth candidates are versions of the same idea. Judge each picture on its own.",
        candidates=[candidate, candidate],
        pngs=[thumbnail_png(before), thumbnail_png(after)],
        references=references,
        reference_note=reference_note,
        usage=usage,
        post=post,
        task="image refine judge",
        checklist=checklist,
        kinds=[kind, kind] if kind else (),
        claim=claim,
    )
    if sheet is None:
        return None
    k = 1 if sheet.scores[1] >= sheet.scores[0] else 0
    return Rejudged(k == 1, round(sheet.scores[k], 2), sheet.reads_as[k], sheet.fixes[k], sheet.fit(k))


def alt_from(reads_as: str, fallback: str, *, words: bool = False) -> str:
    """Alt text for a judged picture: what the judge saw in it (written for a stranger, from the picture itself),
    else ``fallback`` (the designer's alt or the pitch's intent). With ``words`` (a meme), the exact words and data
    from the fallback (``"... Text: ..."``, see ``memes.generate.alt_text``) stay after it: a screen reader needs them."""
    seen = reads_as.strip()
    if not seen:
        return fallback
    at = fallback.find(" Text: ") if words else -1
    return f"{seen} {fallback[at + 1 :].strip()}" if at >= 0 else seen
