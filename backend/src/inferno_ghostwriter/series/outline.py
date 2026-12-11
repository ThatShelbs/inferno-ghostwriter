"""Planning a series: the outline (parts with sharp, non-overlapping scopes) and the bible every part shares."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.llm import LLM, SystemBlock
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.prompts import raw, render
from inferno_ghostwriter.series.kinds import MAX_PARTS, kind_of
from inferno_ghostwriter.series.schemas import NextPart, OutlinePart, SeriesOutline
from inferno_ghostwriter.writer import formulas

LIST_MAX = 8


def author_blocks(author: str) -> list[SystemBlock]:
    """The stable system prefix of every series call for one author (cached: the author plans and edits minutes apart)."""
    return [
        SystemBlock(raw("series_system")),
        SystemBlock("# The author\n\n" + (author.strip() or "_No voice profile yet._"), cache=True, ttl="1h"),
    ]


def article_types() -> str:
    return ", ".join(t.id for t in formulas.ARTICLE_TYPES)


def settings_text(dials: Mapping[str, Any]) -> str:
    """The series' shared settings, as the planner reads them (anything unset is left to the author's usual way)."""
    labels = {
        "topic": "Topic area",
        "audience": "Audience",
        "target_words": "Length per part (words)",
        "education": "Education level",
        "humor": "Humor (0-10, 5 = the author's usual)",
        "platform": "Platform",
        "include_code": "Code snippets",
        "article_type": "Article type",
        "opener": "Opener",
        "body": "Body structure",
        "closer": "Closer",
    }
    lines = [f"- {label}: {dials[key]}" for key, label in labels.items() if dials.get(key) not in (None, "", "auto")]
    return "\n".join(lines) or "- The author's usual settings."


def _clean_list(items: Sequence[Any]) -> list[str]:
    return [" ".join(str(i).split()) for i in items if str(i).strip()][:LIST_MAX]


def clean_part[Part: OutlinePart](part: Part) -> Part:
    return part.model_copy(
        update={
            "title": " ".join(part.title.split()).strip(' "'),
            "level": part.level.strip()[:12],
            "subject": part.subject.strip()[:80],
            "brief": part.brief.strip(),
            "covers": _clean_list(part.covers),
            "avoids": _clean_list(part.avoids),
            "key_concepts": _clean_list(part.key_concepts),
            "callbacks": _clean_list(part.callbacks),
            "setups": _clean_list(part.setups),
            "examples": _clean_list(part.examples),
            "focus": _clean_list(part.focus)[:4],
            "article_type": formulas.known("article_type", part.article_type),
        }
    )


def normalize_outline(outline: SeriesOutline, part_count: int, *, limit: int = MAX_PARTS) -> SeriesOutline:
    """At most ``part_count`` parts (and never more than ``limit``), none without a title, article types from the catalog."""
    parts = [clean_part(p) for p in outline.parts]
    parts = [p for p in parts if p.title][: max(1, min(part_count, limit))]
    return outline.model_copy(update={"title": " ".join(outline.title.split()).strip(' "'), "parts": parts})


def part_brief(part: Mapping[str, Any]) -> str:
    """A planned part as the brief its post is written from: title first, then what it is and what it covers."""
    lines = [str(part.get("title") or "").strip()]
    if brief := str(part.get("brief") or "").strip():
        lines += ["", brief]
    if covers := part.get("covers"):
        lines += ["", "Covers:", *(f"- {c}" for c in covers)]
    return "\n".join(lines).strip()


def written_note(digests: Sequence[tuple[str, Mapping[str, Any]]]) -> str:
    """Parts already written (title and digest): the outline plans the rest around them."""
    if not digests:
        return ""
    lines = ["", "These parts are already written, in order; plan only the parts that come after them, and never repeat them:"]
    for i, (title, digest) in enumerate(digests, 1):
        lines.append(f'{i}. "{title}": {digest.get("summary", "")}')
        if taught := digest.get("taught"):
            lines.append("   Taught: " + "; ".join(str(t) for t in taught))
    return "\n".join(lines) + "\n"


async def plan_outline(
    *,
    llm: LLM,
    settings: Settings,
    author: str,
    brief: str,
    kind: str,
    part_count: int,
    dials: Mapping[str, Any],
    template_note: str = "",
    written: Sequence[tuple[str, Mapping[str, Any]]] = (),
    portfolio: str = "",
    note: str = "",
    repo: str = "",
    limit: int = MAX_PARTS,
    usage: UsageSink | None = None,
) -> SeriesOutline:
    """``repo`` is what the planner is told about the repository a series is made from (``repos.series``)."""
    series_kind = kind_of(kind)
    result = await llm.structured(
        task="series outline",
        system=author_blocks(author),
        prompt=render(
            "series_outline",
            brief=brief.strip(),
            kind_label=series_kind.label,
            kind_guide=series_kind.outline_guide,
            part_count=part_count,
            settings=settings_text(dials),
            template_note=template_note,
            written=written_note(written),
            portfolio=f"\nThe author's existing posts (do not repeat them; a part may build on one):\n{portfolio}\n" if portfolio else "",
            note=f"\nThe author adds: {note.strip()}\n" if note.strip() else "",
            repo=repo,
            article_types=article_types(),
        ),
        schema=SeriesOutline,
        effort=settings.effort_series_outline,
        max_tokens=16000,
        usage=usage,
    )
    return normalize_outline(result, part_count, limit=limit)


async def plan_next(
    *,
    llm: LLM,
    settings: Settings,
    author: str,
    kind: str,
    position: int,
    series_block: str,
    note: str = "",
    usage: UsageSink | None = None,
) -> NextPart:
    series_kind = kind_of(kind)
    result = await llm.structured(
        task="series next part",
        system=author_blocks(author),
        prompt=render(
            "series_next",
            position=position,
            kind_label=series_kind.label,
            kind_guide=series_kind.outline_guide,
            series=series_block,
            note=f"\nThe author wants: {note.strip()}\n" if note.strip() else "",
            article_types=article_types(),
        ),
        schema=NextPart,
        effort=settings.effort_series_outline,
        max_tokens=8000,
        usage=usage,
    )
    return clean_part(result)
