"""What the writer of one part is told about the rest of the series: the ``<series>`` block in the plan and draft prompts,
and what the editor checks the draft against.

Every earlier part is given as a short digest (or, when not written yet, as what the outline asked of it), the part
just before this one in fuller form (when written), and later parts only by title and scope, so this part builds on
what came before, revisits jokes and ideas on purpose, and never repeats a quote, example or explanation by accident."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.db import Project, Series
from inferno_ghostwriter.llm import LLM
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.series.digest import ensure_digest, is_written
from inferno_ghostwriter.series.kinds import kind_of

# The previous part in fuller form: about 2,000 words, cut by code (no model call).
EXCERPT_CHARS = 12_000
CODE_LINES = 12
PLACEHOLDER_LINE = re.compile(r"^\s*\{\{image:[^}]*\}\}\s*$")
DIGEST_AT_ONCE = 3


@dataclass
class PartView:
    """One other part of the series as this part's writer sees it."""

    position: int
    title: str
    written: bool
    part: dict[str, Any] = field(default_factory=dict)
    digest: dict[str, Any] = field(default_factory=dict)
    markdown: str = ""


@dataclass
class SeriesView:
    title: str
    description: str
    kind: str
    count: int
    position: int
    part: dict[str, Any]
    bible: dict[str, Any] = field(default_factory=dict)
    template: dict[str, Any] = field(default_factory=dict)
    earlier: list[PartView] = field(default_factory=list)
    later: list[PartView] = field(default_factory=list)


# -- formatting (pure) -------------------------------------------------------------------------------------------------


def _bullets(items: Sequence[Any], prefix: str = "- ") -> list[str]:
    return [f"{prefix}{str(item).strip()}" for item in items if str(item).strip()]


def _shorten_code(markdown: str) -> str:
    out: list[str] = []
    block: list[str] | None = None
    for line in markdown.splitlines():
        if line.lstrip().startswith("```"):
            if block is None:
                block = [line]
                continue
            hidden = len(block) - 1 - CODE_LINES
            out += block[: CODE_LINES + 1] if hidden > 0 else block
            if hidden > 0:
                out.append(f"# ... ({hidden} more lines)")
            out.append(line)
            block = None
            continue
        if block is not None:
            block.append(line)
        elif not PLACEHOLDER_LINE.match(line):
            out.append(line)
    if block is not None:
        out += block
    return "\n".join(out)


def _paragraphs(text: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]


def previous_excerpt(markdown: str, limit: int = EXCERPT_CHARS) -> str:
    """The part before this one, cut by code: no image placeholders, long code shortened, and when still too long the
    headings with each section's first and last paragraph (the closing kept whole)."""
    text = _shorten_code(markdown).strip()
    if len(text) <= limit:
        return text
    sections = re.split(r"(?m)^(?=## )", text)
    kept: list[str] = []
    for i, section in enumerate(sections):
        paragraphs = _paragraphs(section)
        if i == len(sections) - 1 or len(paragraphs) <= 3:
            kept.append("\n\n".join(paragraphs))
            continue
        heading = paragraphs[0] if paragraphs[0].startswith("#") else ""
        body = paragraphs[1:] if heading else paragraphs
        kept.append("\n\n".join([p for p in (heading, body[0], "[...]", body[-1]) if p]))
    text = "\n\n".join(k for k in kept if k)
    if len(text) > limit:
        text = text[:limit].rstrip() + "\n\n[... the rest of the post is omitted ...]"
    return text


def _part_line(view: PartView) -> str:
    part = view.part
    label = " ".join(x for x in (f"Part {view.position}", str(part.get("level") or "")) if x)
    return f'{label}: "{view.title or part.get("title") or "Untitled"}"'


def _digest_lines(view: PartView) -> list[str]:
    d = view.digest
    lines = [_part_line(view) + " (written)"]
    if d.get("summary"):
        lines.append(f"  What it did: {d['summary']}")
    for label, key in (
        ("Taught", "taught"),
        ("Terms", "key_terms"),
        ("Examples used", "examples"),
        ("Jokes and bits", "running_jokes"),
        ("Promised for later", "promises"),
    ):
        if items := [str(x).strip() for x in d.get(key) or [] if str(x).strip()]:
            lines.append(f"  {label}: " + "; ".join(items))
    if quotes := [str(q).strip() for q in d.get("quotes") or [] if str(q).strip()]:
        lines.append("  Lines already used (never reuse them word for word): " + " | ".join(f'"{q}"' for q in quotes))
    return lines


def _planned_lines(view: PartView) -> list[str]:
    part = view.part
    lines = [_part_line(view) + " (planned, not written yet)"]
    if part.get("brief"):
        lines.append(f"  Plan: {part['brief']}")
    if covers := part.get("covers"):
        lines.append("  Will cover: " + "; ".join(str(c) for c in covers))
    if examples := part.get("examples"):
        lines.append("  Examples reserved for it: " + "; ".join(str(c) for c in examples))
    return lines


def _job_lines(position: int, part: Mapping[str, Any]) -> list[str]:
    lines = []
    for label, key in (
        ("Level", "level"),
        ("Subject", "subject"),
    ):
        if value := str(part.get(key) or "").strip():
            lines.append(f"{label}: {value}")
    for label, key in (
        ("Covers (only this part does)", "covers"),
        ("Leave alone (another part owns it)", "avoids"),
        ("Key concepts to land", "key_concepts"),
        ("Bring back on purpose from earlier parts", "callbacks"),
        ("Set up for later parts", "setups"),
        ("Examples reserved for this part", "examples"),
    ):
        if items := _bullets(part.get(key) or [], "  - "):
            lines += [f"{label}:", *items]
    return lines


def _template_lines(template: Mapping[str, Any], earlier: Sequence[PartView]) -> list[str]:
    if not template.get("enabled"):
        return []
    sections = [s for s in template.get("sections") or [] if str(s.get("heading") or "").strip()]
    lines: list[str] = []
    if sections:
        lines.append("Recurring template: every part has these sections, in this order (reword a heading around this part's")
        lines.append("subject if you like, but keep its job):")
        lines += [f"  {i}. {s['heading']}" + (f": {s['role']}" if s.get("role") else "") for i, s in enumerate(sections, 1)]
    if notes := str(template.get("notes") or "").strip():
        lines.append(f"Template notes: {notes}")
    first = next((p for p in earlier if p.written and p.markdown), None)
    if first is not None:
        headings = [line[3:].strip() for line in first.markdown.splitlines() if line.startswith("## ")]
        if headings:
            lines.append(f"Part {first.position}'s actual headings, for the same rhythm: " + " | ".join(headings[:12]))
    return lines


def _bible_lines(bible: Mapping[str, Any], position: int) -> list[str]:
    lines: list[str] = []
    if journey := str(bible.get("journey") or "").strip():
        lines.append(f"The journey: {journey}")
    if terms := [t for t in bible.get("shared_terms") or [] if t.get("term")]:
        lines.append("Shared terms (use these words with these meanings):")
        lines += [f"  - {t['term']}: {t.get('meaning', '')}" for t in terms]
    if conventions := _bullets(bible.get("conventions") or [], "  - "):
        lines += ["Conventions every part keeps:", *conventions]
    jokes = []
    for joke in bible.get("running_jokes") or []:
        text = str(joke.get("joke") or "").strip()
        if not text:
            continue
        if joke.get("introduce_in") == position:
            jokes.append(f"  - Set up here: {text}")
        elif position in (joke.get("callbacks_in") or []):
            jokes.append(f"  - Call back here with a twist (set up in part {joke.get('introduce_in')}): {text}")
    if jokes:
        lines += ["Running jokes for this part:", *jokes]
    return lines


def format_series_material(view: SeriesView) -> str:
    """The ``<series>`` block for the plan and draft prompts."""
    kind = kind_of(view.kind)
    lines = [
        "",
        "<series>",
        f'This post is part {view.position} of {view.count} in the series "{view.title}" ({kind.label.lower()}: {kind.hint})',
    ]
    if view.description.strip():
        lines.append(f"The series: {view.description.strip()}")
    lines += ["", kind.writer_guide]
    if bible := _bible_lines(view.bible, view.position):
        lines += ["", *bible]
    if template := _template_lines(view.template, view.earlier):
        lines += ["", *template]
    if job := _job_lines(view.position, view.part):
        lines += ["", "This part's job:", *job]
    if view.earlier:
        lines += [
            "",
            "Earlier parts. Build on them: refer back in a line (with the part's title) instead of explaining again, keep "
            "their promises, and never reuse their quotes, examples, stories or jokes except as the planned callbacks "
            "above (a callback adds a twist; it never repeats the line).",
        ]
        for earlier in view.earlier:
            lines += _digest_lines(earlier) if earlier.written and earlier.digest else _planned_lines(earlier)
    previous = view.earlier[-1] if view.earlier else None
    if previous is not None and previous.written and previous.markdown:
        lines += [
            "",
            "The part just before this one, for continuity (tone, threads, where it left the reader; do not copy it):",
            "<previous_part>",
            previous_excerpt(previous.markdown),
            "</previous_part>",
        ]
    if view.later:
        lines += ["", "Later parts (leave their material to them; the closing may tease the next one):"]
        for later in view.later:
            covers = "; ".join(str(c) for c in later.part.get("covers") or [])
            lines.append(_part_line(later) + (f": {covers}" if covers else ""))
    lines += ["</series>", ""]
    return "\n".join(lines)


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().strip("\"'“”").strip().casefold()


def repeated_lines(draft: str, earlier: Sequence[PartView]) -> list[str]:
    """Quotes and lines from earlier parts that the draft repeats word for word (free: no model call)."""
    haystack = _squash(draft)
    found = []
    for view in earlier:
        for quote in view.digest.get("quotes") or []:
            squashed = _squash(str(quote))
            if len(squashed) >= 20 and squashed in haystack:
                found.append(f'"{str(quote).strip()}" (part {view.position})')
    return found


def series_check(view: SeriesView) -> Callable[[str], str]:
    """What the editor checks a draft of this part against (the ``$series_check`` block)."""
    kind = kind_of(view.kind)
    material = format_series_material(view)

    def check(draft: str) -> str:
        lines = [
            "",
            "Series continuity (count misses in `callbacks` and `structure`, and say how to fix each): this post is part "
            f"{view.position} of {view.count} of a series. {kind.critique_guide} Also flag explanations of what earlier "
            "parts already taught, quotes, examples, stories or jokes reused from earlier parts that are not planned "
            "callbacks, planned callbacks and setups that are missing, and material that belongs to another part.",
        ]
        if repeats := repeated_lines(draft, view.earlier):
            lines.append("Lines this draft repeats word for word from earlier parts (rewrite every one): " + "; ".join(repeats))
        lines.append(material)
        return "\n".join(lines)

    return check


# -- loading ------------------------------------------------------------------------------------------------------------


def parts_query(series_id: int) -> Any:
    """A series' parts in order (never the hidden posts of an A/B test)."""
    return (
        select(Project)
        .where(Project.series_id == series_id, col(Project.variant).is_(None))
        .order_by(col(Project.series_position), col(Project.id))
    )


async def load_view(engine: Engine, llm: LLM, settings: Settings, project: Project, *, usage: UsageSink | None = None) -> SeriesView | None:
    """This part's view of its series (earlier written parts digested first, a few at a time). None outside a series."""
    if project.series_id is None:
        return None
    with Session(engine, expire_on_commit=False) as session:
        series = session.get(Series, project.series_id)
        if series is None:
            return None
        parts = list(session.exec(parts_query(project.series_id)))
    # An A/B variant stands in for its host: same place in the series.
    others = [p for p in parts if p.id != project.id and p.series_position != project.series_position]
    earlier_rows = [p for p in others if p.series_position < project.series_position]
    later_rows = [p for p in others if p.series_position > project.series_position]
    gate = asyncio.Semaphore(DIGEST_AT_ONCE)

    async def digest(row: Project) -> dict[str, Any]:
        assert row.id is not None
        async with gate:
            return await ensure_digest(engine, llm, settings, row.id, usage=usage) or {}

    digests = await asyncio.gather(*(digest(p) for p in earlier_rows if is_written(p)))
    by_id = dict(zip([p.id for p in earlier_rows if is_written(p)], digests, strict=True))

    def view(row: Project) -> PartView:
        written = is_written(row)
        return PartView(
            position=row.series_position,
            title=row.title,
            written=written,
            part=dict(row.series_part or {}),
            digest=by_id.get(row.id, {}) if written else {},
            markdown=row.markdown if written else "",
        )

    return SeriesView(
        title=series.title,
        description=series.description,
        kind=series.kind,
        count=max(len(parts), project.series_position),
        position=project.series_position,
        part=dict(project.series_part or {}),
        bible=dict(series.bible or {}),
        template=dict(series.template or {}),
        earlier=[view(p) for p in earlier_rows],
        later=[view(p) for p in later_rows],
    )


async def series_context(
    engine: Engine, llm: LLM, settings: Settings, project: Project, *, usage: UsageSink | None = None
) -> tuple[str, Callable[[str], str] | None]:
    """The ``<series>`` block and the editor's check for this post ("" and None when it is not in a series)."""
    view = await load_view(engine, llm, settings, project, usage=usage)
    if view is None:
        return "", None
    return format_series_material(view), series_check(view)
