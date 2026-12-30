"""Is a rewritten passage at least as good as the one it replaces?

Every humanized passage is tried on a copy of the post and kept only when this check passes:

1. **Nothing broke** (``damage``): links, images, headings, code, quoted blocks and attributed quotes are all still there.
2. **No new tells**: the rewrite brings in no stock AI phrasing the original did not have.
3. **The detectors, in context**: each model scores the whole post before and after, and only the passage's own
   sentences (or paragraphs) are compared. A passage is never scored alone: it is too short for that, and a passage with
   no score is no evidence for either side.
4. **A close call** goes to Claude, blind: next to real paragraphs by the author, which version is closer? A tie keeps
   the rewrite, because the original was flagged and the rewrite is no worse.
"""

from __future__ import annotations

import hashlib
import logging
import re
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, Field

from inferno_ghostwriter.authenticity.heuristics import AuthorProfile, scan
from inferno_ghostwriter.authenticity.local_detector import CATALOG, Detector, DetectorInput, detector_input, get_detector
from inferno_ghostwriter.authenticity.locate import plain
from inferno_ghostwriter.authenticity.passages import anchor_passages, format_anchors
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.llm import LLM, LLMError, SystemBlock
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.prompts import raw, render

log = logging.getLogger(__name__)

# How far a passage's mean part score moves by chance (a comma moved, a sentence split): less than this is a tie.
MARGIN = {"light": 0.08, "curvature": 0.5, "classifier": 0.1}

_URL = re.compile(r"\]\(([^)\s]+)")
_IMAGE = re.compile(r"\{\{image:[^}]+\}\}")
_FENCE = re.compile(r"^[ \t]*(`{3,}|~{3,}).*?^[ \t]*\1[`~]*[ \t]*$", re.MULTILINE | re.DOTALL)
_HEADING = re.compile(r"^#{1,6} .*$", re.MULTILINE)
_QUOTED = re.compile(r"^>.*$", re.MULTILINE)


@dataclass
class Trial:
    """One rewrite on the table: the passage as it is and as it would be."""

    before: str
    after: str


@dataclass
class Verdict:
    ok: bool
    reason: str = ""  # why not, worded so the next attempt can act on it


class CloserVerdict(BaseModel):
    number: int = Field(description="The passage number.")
    closer: Literal["A", "B", "same"] = Field(description="The version closer to how the author writes; same if neither is.")
    reason: str = Field(description="What makes the other version less like the author, quoting a few of its words; empty for same.")


class CloserVerdicts(BaseModel):
    verdicts: list[CloserVerdict]


def damage(before: str, after: str, keep: Sequence[str] = ()) -> str:
    """What a rewrite broke or left out ("" when nothing): checked by code, because a prompt is not a guarantee."""
    if not after.strip():
        return "it deleted the passage instead of rewriting it"
    if sorted(_URL.findall(before)) != sorted(_URL.findall(after)):
        return "it dropped, changed or added a link"
    if _IMAGE.findall(before) != _IMAGE.findall(after):
        return "it moved or dropped an image"
    if [m.group(0) for m in _FENCE.finditer(before)] != [m.group(0) for m in _FENCE.finditer(after)]:
        return "it changed a code block"
    before_prose, after_prose = _FENCE.sub("", before), _FENCE.sub("", after)
    if _HEADING.findall(before_prose) != _HEADING.findall(after_prose):
        return "it changed a heading"
    if _QUOTED.findall(before_prose) != _QUOTED.findall(after_prose):
        return "it changed a quoted block"
    if any(k.strip() and k in before and k not in after for k in keep):
        return "it changed the words of an attributed quote"
    words, now = len(before.split()), len(after.split())
    if now > 2.5 * words + 40:
        return f"it grew from {words} to {now} words"
    if now < 0.3 * words:
        return f"it shrank from {words} to {now} words"
    return ""


def new_tells(before: str, after: str, profile: AuthorProfile) -> list[str]:
    """Stock AI phrasing the rewrite brought in."""
    had = {flag.reason for flag in scan(before, profile).flags}
    return [flag.reason for flag in scan(after, profile).flags if flag.reason not in had]


def _own_parts(passage: str, parts: Sequence[str], values: Sequence[float | None]) -> list[tuple[str, float]]:
    """The scored sentences or paragraphs of the post that belong to ``passage`` (or hold it, for part of one)."""
    text = plain(passage)
    found = []
    for part, value in zip(parts, values, strict=False):
        piece = plain(part)
        if value is not None and piece and (piece in text or text in piece):
            found.append((part, float(value)))
    return found


def _shift(trial: Trial, items: Sequence[DetectorInput], results: Sequence[dict[str, Any]]) -> tuple[float | None, bool, str]:
    """(how much more machine-like the rewrite reads, in margins; whether a trained model measured it; its worst part)."""
    total = weights = 0.0
    trained = False
    worst: tuple[float, str] = (0.0, "")
    for model in CATALOG:
        measured = []
        for passage, item, result in zip((trial.before, trial.after), items, results, strict=True):
            parts = item.sentences if model.part == "sentences" else item.paragraphs
            measured.append(_own_parts(passage, parts, (result.get(model.id) or {}).get(model.part) or []))
        old, new = measured
        if not old or not new:
            continue  # no score on one side is no evidence, not a perfect score
        change = (statistics.fmean(v for _, v in new) - statistics.fmean(v for _, v in old)) / MARGIN[model.id]
        total += model.weight * change
        weights += model.weight
        trained = trained or model.heavy
        part, value = max(new, key=lambda p: p[1])
        worst = max(worst, (value / MARGIN[model.id], part))
    return (total / weights if weights else None), trained, worst[1]


async def _closer(
    trials: Sequence[Trial], *, llm: LLM, settings: Settings, profile: AuthorProfile, usage: UsageSink | None
) -> list[Verdict]:
    """Claude's blind pick between the two versions of each passage. When it cannot be asked, a close call passes."""
    blocks: list[str] = []
    rewrite_is_a: list[bool] = []
    for number, trial in enumerate(trials, 1):
        first = int(hashlib.sha256((trial.before + trial.after).encode()).hexdigest()[:8], 16) % 2 == 0
        rewrite_is_a.append(first)
        a, b = (trial.after, trial.before) if first else (trial.before, trial.after)
        anchors = format_anchors(anchor_passages(trial.before, profile.passages, k=2, near_words=len(trial.before.split())))
        blocks.append(f'<passage number="{number}">\n{anchors}\n<A>\n{a}\n</A>\n<B>\n{b}\n</B>\n</passage>')
    try:
        found = await llm.structured(
            task="humanize compare",
            system=[SystemBlock(raw("closer_system"), cache=True)],
            prompt=render("closer", passages="\n\n".join(blocks), count=len(blocks)),
            schema=CloserVerdicts,
            effort=settings.effort_twin,
            usage=usage,
        )
    except LLMError as exc:
        log.warning("Could not compare the versions blind; keeping the close calls: %s", exc)
        return [Verdict(True) for _ in trials]
    by_number = {v.number: v for v in found.verdicts}
    out = []
    for number, first in enumerate(rewrite_is_a, 1):
        pick = by_number.get(number)
        if pick is None or pick.closer == "same" or (pick.closer == "A") == first:
            out.append(Verdict(True))
        else:
            out.append(Verdict(False, pick.reason.strip().rstrip(".") or "the original sounded more like the author"))
    return out


async def compare_edits(
    trials: Sequence[Trial],
    *,
    llm: LLM,
    settings: Settings,
    profile: AuthorProfile,
    before_post: str,
    after_post: str,
    keep: Sequence[str] = (),
    usage: UsageSink | None = None,
    detector: Detector | Literal["auto"] | None = "auto",
) -> list[Verdict]:
    """A verdict per rewrite. ``after_post`` is the copy with every trial in place; both posts are scored once."""
    verdicts: list[Verdict | None] = [None] * len(trials)
    for i, trial in enumerate(trials):
        if broken := damage(trial.before, trial.after, keep):
            verdicts[i] = Verdict(False, broken)
        elif tells := new_tells(trial.before, trial.after, profile):
            verdicts[i] = Verdict(False, f"it added {tells[0][0].lower()}{tells[0][1:]}")
    if all(verdicts):
        return [v for v in verdicts if v is not None]

    chosen = get_detector(settings) if detector == "auto" else detector
    items = [detector_input(before_post), detector_input(after_post)]
    results: list[dict[str, Any]] = [{}, {}]
    if chosen is not None:
        try:
            results = await chosen.score(items)
        except Exception as exc:  # noqa: BLE001 - the models are a bonus: without them Claude compares the versions
            log.warning("Detector models failed while comparing passages: %s", exc)
    can_ask = settings.ai_detection and bool(profile.passages)
    close: list[int] = []
    for i, trial in enumerate(trials):
        if verdicts[i] is not None:
            continue
        shift, trained, worst = _shift(trial, items, results)
        if shift is not None and shift < -1:
            verdicts[i] = Verdict(True)
        elif shift is not None and shift > 1 and (trained or not can_ask):
            verdicts[i] = Verdict(False, f"the detectors read it as more machine-made, above all “{' '.join(worst.split())[:200]}”")
        elif can_ask:  # a tie, or worse only to the light check, which is too rough to overrule a reader
            close.append(i)
        else:
            verdicts[i] = Verdict(True)
    if close:
        picks = await _closer([trials[i] for i in close], llm=llm, settings=settings, profile=profile, usage=usage)
        for i, verdict in zip(close, picks, strict=True):
            verdicts[i] = verdict
    return [v if v is not None else Verdict(True) for v in verdicts]
