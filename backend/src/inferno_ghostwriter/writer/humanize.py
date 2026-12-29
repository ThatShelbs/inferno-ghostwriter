"""Humanize: rewrite only what reads as machine-written, and keep only the rewrites that pass their check.

The post is checked (``authenticity.analyze``) and every flagged sentence is traced to its paragraph, which becomes a
target. Claude returns find/replace edits for the targets, written next to the author's closest real paragraphs. Each
edit is tried on a copy of the post and judged on its own (``authenticity.compare``): a good one stays, a bad one is
dropped and its target tried again next round, told why. The post is checked again after every round, and the
best-scoring version is the one returned, so the score never ends up lower than it started.

``humanize_post`` runs this while a post is written (``Settings.humanize_rounds``); ``writer/sweep.py`` runs it over a
finished post when the author asks for all of it at once.
"""

from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Any

from inferno_ghostwriter.authenticity import AuthorProfile, analyze
from inferno_ghostwriter.authenticity.compare import Trial, compare_edits
from inferno_ghostwriter.authenticity.locate import find_source
from inferno_ghostwriter.authenticity.passages import Passage, anchor_passages, format_anchors
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.llm import LLM, LLMError, SystemBlock
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.prompts import render
from inferno_ghostwriter.writer.schemas import PostEdits, TextEdit

log = logging.getLogger(__name__)

MAX_TARGETS = 10
BATCH = 8  # targets per call: more than this and the last ones get less care
MAX_TRIES = 3  # per passage
GOOD_ENOUGH = 88  # while writing: no humanize round when the post already scores this well
TARGET_SOURCES = ("detector", "twin", "judge", "texture", "scan")

_LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
_FENCE = re.compile(r"^\s*(?:```|~~~)")


@dataclass
class Target:
    """A paragraph (or list item) of the post with the flagged sentences in it."""

    text: str
    start: int
    whys: list[str]
    last_try: str = ""  # the rewrite that was turned down, and why
    last_reason: str = ""


@dataclass
class Attempt:
    tries: int = 0
    text: str = ""
    reason: str = ""


@dataclass
class Humanized:
    markdown: str
    before: dict[str, Any]
    report: dict[str, Any]
    changes: list[dict[str, str]] = field(default_factory=list)  # {"before", "after"} for each passage that changed
    left: list[dict[str, str]] = field(default_factory=list)  # {"quote", "reason"} for each target no rewrite beat
    error: str = ""  # why Claude could not be asked, when it could not


def _block(markdown: str, start: int, end: int) -> tuple[int, int] | None:
    """The paragraph (or single list item) around a span; None when it is not prose the humanizer may touch."""
    fences = sum(1 for line in markdown[:start].split("\n")[:-1] if _FENCE.match(line))
    if fences % 2:
        return None  # inside a code block
    top = markdown.rfind("\n\n", 0, start)
    top = 0 if top < 0 else top + 2
    bottom = markdown.find("\n\n", end)
    bottom = len(markdown.rstrip()) if bottom < 0 else bottom
    if any(_LIST_ITEM.match(line) for line in markdown[top:bottom].split("\n")):
        top = markdown.rfind("\n", 0, start) + 1
        line_end = markdown.find("\n", end)
        bottom = len(markdown) if line_end < 0 else line_end
        if marker := _LIST_ITEM.match(markdown[top:bottom]):
            top += marker.end()
    while top < bottom and markdown[top].isspace():
        top += 1
    text = markdown[top:bottom]
    if not text.strip() or text.startswith(("#", ">", "|", "{{", "![", "```", "~~~")):
        return None
    if "\n```" in text or "\n{{image:" in text or "\n>" in text or "\n#" in text:
        return start, end  # prose glued to structure: only the flagged sentence itself
    return top, bottom


def targets(flagged: Sequence[dict[str, Any]], markdown: str, limit: int = MAX_TARGETS) -> list[Target]:
    """The paragraphs worth rewriting: most telling flags first when there are too many, then in reading order."""
    ranked = [f for f in flagged if f.get("source") in TARGET_SOURCES and str(f.get("quote", "")).strip()]
    ranked.sort(key=lambda f: TARGET_SOURCES.index(f["source"]))
    found: dict[int, Target] = {}
    for flag in ranked:
        quote = str(flag["quote"]).strip()
        span = find_source(markdown, quote)
        block = _block(markdown, *span) if span else None
        if block is None:
            continue
        start, end = block
        text = markdown[start:end]
        why = str(flag.get("reason") or "reads as machine-written").strip()
        note = why if quote == text else f"“{' '.join(quote.split())}”: {why}"
        if start in found:
            if note not in found[start].whys:
                found[start].whys.append(note)
        elif len(found) < limit and not any(t.start < end and start < t.start + len(t.text) for t in found.values()):
            found[start] = Target(text, start, [note])
    return sorted(found.values(), key=lambda t: t.start)


def format_targets(found: Sequence[Target], passages: list[Passage]) -> str:
    blocks: list[str] = []
    used: set[str] = set()
    for number, target in enumerate(found, 1):
        lines = [f'<target number="{number}">\n{target.text}\n</target>']
        lines.append(f'<why target="{number}">\n' + "\n".join(f"- {why}" for why in target.whys) + "\n</why>")
        if target.last_try:
            lines.append(f'<last_try target="{number}" turned_down="{target.last_reason}">\n{target.last_try}\n</last_try>')
        anchors = anchor_passages(target.text, passages, k=1, exclude=used, near_words=len(target.text.split()))
        used.update(a.text for a in anchors)
        if anchors:
            lines.append(format_anchors(anchors))
        blocks.append("\n".join(lines))
    return "\n\n".join(blocks)


def format_habits(report: dict[str, Any]) -> str:
    """Where the whole post drifts from the author's habits, so the edits pull it back together."""
    gaps = [g for g in ((report.get("texture") or {}).get("gaps") or []) if g.get("penalty", 0) > 0]
    signals = [s for s in report.get("signals") or [] if s.get("penalty", 0) > 0]
    lines = [f"- {g['label']}: {g['detail']}" for g in [*gaps, *signals]]
    if not lines:
        return ""
    return (
        "\nAcross the whole post, these habits differ from the author's. Let the edits move them the right way:\n" + "\n".join(lines) + "\n"
    )


@dataclass
class _Edit:
    start: int
    end: int
    replace: str
    target: Target


def _place(markdown: str, edits: Sequence[TextEdit], found: Sequence[Target]) -> list[_Edit]:
    """The edits that land inside a target, first come first served; anything else Claude changed is ignored."""
    placed: list[_Edit] = []
    for edit in edits:
        for target in found:
            span = find_source(target.text, edit.find)
            if span is None:
                continue
            start, end = target.start + span[0], target.start + span[1]
            if edit.replace.strip() == markdown[start:end].strip():
                break
            if not any(p.start < end and start < p.end for p in placed):
                placed.append(_Edit(start, end, edit.replace.strip(), target))
            break
    return sorted(placed, key=lambda e: e.start)


def _apply(markdown: str, edits: Sequence[_Edit]) -> str:
    for edit in sorted(edits, key=lambda e: e.start, reverse=True):
        markdown = markdown[: edit.start] + edit.replace + markdown[edit.end :]
    return markdown


async def humanize(
    *,
    llm: LLM,
    settings: Settings,
    system: list[SystemBlock],
    markdown: str,
    voice_profile: str,
    profile: AuthorProfile,
    finish: Callable[[str], str],
    rounds: int,
    limit: int = MAX_TARGETS,
    good_enough: int | None = None,
    flagged: Sequence[dict[str, Any]] = (),
    keep: Sequence[str] = (),
    refuse: Callable[[str, str], str] | None = None,
    usage: UsageSink | None = None,
    on_round: Callable[[int, int], Awaitable[Any]] | None = None,
) -> Humanized:
    """Up to ``rounds`` rounds of checked edits; the best-scoring version wins, and a tie goes to the later one.

    ``flagged``: passages an earlier report named, on top of what the fresh check finds. ``keep``: words that must
    survive (attributed quotes). ``refuse(before, after)``: a reason to turn an edit down that only the caller knows.
    """

    async def check(text: str, previous: dict[str, Any] | None = None) -> dict[str, Any]:
        return await analyze(
            llm=llm,
            settings=settings,
            markdown=text,
            voice_profile=voice_profile,
            profile=profile,
            use_judge=settings.ai_detection,
            usage=usage,
            previous=previous,
        )

    async def ask(batch: Sequence[Target], text: str, habits: str) -> list[TextEdit]:
        result = await llm.structured(
            task="humanize",
            system=system,
            prompt=render("humanize", targets=format_targets(batch, profile.passages), post=text, habits=habits),
            schema=PostEdits,
            effort=settings.effort_critique,
            max_tokens=32000,
            usage=usage,
        )
        return list(result.edits)

    current = markdown
    report = await check(markdown)
    best = Humanized(markdown=markdown, before=report, report=report)
    changes: list[dict[str, str]] = []
    attempts: dict[str, Attempt] = {}
    error = ""
    for round_number in range(max(0, rounds)):
        if good_enough is not None and report["score"] >= good_enough:
            break
        pool = [*report.get("flagged", []), *flagged]
        found = [t for t in targets(pool, current, limit) if attempts.get(t.text, Attempt()).tries < MAX_TRIES]
        if not found:
            break
        for target in found:
            if earlier := attempts.get(target.text):
                target.last_try, target.last_reason = earlier.text, earlier.reason
        if on_round is not None:
            await on_round(round_number, len(found))
        habits = format_habits(report)
        batches = [found[i : i + BATCH] for i in range(0, len(found), BATCH)]
        answers = await asyncio.gather(*(ask(batch, current, habits) for batch in batches), return_exceptions=True)
        edits: list[TextEdit] = []
        for answer in answers:
            if isinstance(answer, LLMError):
                log.warning("A humanize call failed; keeping those passages: %s", answer)
                error = str(answer)
            elif isinstance(answer, BaseException):
                raise answer
            else:
                edits.extend(answer)
        if all(isinstance(answer, BaseException) for answer in answers):
            break
        placed = _place(current, edits, found)
        verdicts = await compare_edits(
            [Trial(current[e.start : e.end], e.replace) for e in placed],
            llm=llm,
            settings=settings,
            profile=profile,
            before_post=current,
            after_post=_apply(current, placed),
            keep=keep,
            usage=usage,
        )
        accepted: list[_Edit] = []
        turned_down: dict[str, Attempt] = {}
        for edit, verdict in zip(placed, verdicts, strict=True):
            reason = verdict.reason
            if verdict.ok and refuse is not None:
                reason = refuse(current, _apply(current, [edit]))
            if reason:
                turned_down[edit.target.text] = Attempt(text=edit.replace, reason=reason.replace('"', "'"))
            else:
                accepted.append(edit)
        improved = {e.target.text for e in accepted}
        for target in found:
            if target.text in improved:
                continue  # it reads differently now: the next check decides whether it is still a target
            attempt = attempts.setdefault(target.text, Attempt())
            attempt.tries += 1
            if target.text in turned_down:
                attempt.text, attempt.reason = turned_down[target.text].text, turned_down[target.text].reason
            elif not attempt.reason:
                attempt.reason = "Claude found nothing there to improve"
        if not accepted:
            continue
        changes = [*changes, *({"before": current[e.start : e.end], "after": e.replace} for e in accepted)]
        current = finish(_apply(current, accepted))
        report = await check(current, report)
        if report["score"] >= best.report["score"]:
            best = Humanized(markdown=current, before=best.before, report=report, changes=list(changes))
    best.error = error
    best.left = [{"quote": text, "reason": a.reason} for text, a in attempts.items() if text in best.markdown]
    return best


async def humanize_post(
    *,
    llm: LLM,
    settings: Settings,
    system: list[SystemBlock],
    markdown: str,
    voice_profile: str,
    profile: AuthorProfile,
    finish: Callable[[str], str],
    usage: UsageSink | None = None,
    on_round: Callable[[int, int], Awaitable[Any]] | None = None,
) -> tuple[str, dict[str, Any] | None]:
    """The humanize step of writing a post; returns the best text and its report (None if never checked)."""
    if settings.humanize_rounds <= 0:
        return markdown, None
    result = await humanize(
        llm=llm,
        settings=settings,
        system=system,
        markdown=markdown,
        voice_profile=voice_profile,
        profile=profile,
        finish=finish,
        rounds=settings.humanize_rounds,
        good_enough=GOOD_ENOUGH,
        usage=usage,
        on_round=on_round,
    )
    return result.markdown, result.report
