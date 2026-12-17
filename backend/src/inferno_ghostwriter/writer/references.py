"""References: real sources, quotes, social posts, resources and related articles worked into a finished post.

A later pass, like the images: once the text is final, Claude plans where references would strengthen it,
researches each one on the web, and weaves them in with small find/replace edits in the author's voice.
Nothing is invented: every URL must come from the search's citations and every quote must appear word for
word in the research, or that one reference fails (with a Redraw button) and the post goes on without it.

The post stays plain Markdown. Each ``ProjectReference`` row remembers the text it replaced (``original``)
and the text it put there (``inserted``), so one reference can be redrawn, reverted or removed on its own.
"""

from __future__ import annotations

import asyncio
import dataclasses
import logging
import math
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from sqlalchemy import Engine
from sqlmodel import Session, col, delete, select

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.db import Persona, Project, ProjectReference, Sample, utcnow
from inferno_ghostwriter.jobs import JobContext
from inferno_ghostwriter.llm import LLM, Citation, LLMError, ResearchResult, SystemBlock
from inferno_ghostwriter.prompts import raw, render
from inferno_ghostwriter.voice import current_voice_profile, format_exemplars, select_exemplars
from inferno_ghostwriter.voice.lessons import format_lessons
from inferno_ghostwriter.voice.playbook import format_playbook
from inferno_ghostwriter.writer import books
from inferno_ghostwriter.writer.closing import MIN_LIST, ClosingPlan, closing_block, closing_plan, seed_for
from inferno_ghostwriter.writer.dials import REFERENCE_KINDS, Dials, ResolvedDials, auto_reference_count, resolve
from inferno_ghostwriter.writer.links import LinkChecker
from inferno_ghostwriter.writer.own_posts import (
    OwnLinks,
    keep_own,
    known_pages,
    menu_block,
    own_links,
    pages_research,
    site_block,
)
from inferno_ghostwriter.writer.pages import Page, PageReader, PageReadError
from inferno_ghostwriter.writer.pipeline import Reporter, WriterError, measure, split_title, writer_system
from inferno_ghostwriter.writer.revisions import push_revision
from inferno_ghostwriter.writer.schemas import ReferenceEdit, ReferenceEdits, ReferencePlan, ReferenceSlot
from inferno_ghostwriter.writer.tweak import finish_text, locate
from inferno_ghostwriter.writer.voices import VOICE_KINDS, VoiceContext, avoid_list, bench, context_for, mentions, plan_block, same_person

log = logging.getLogger(__name__)

KIND_LABEL = {
    "source": "source",
    "quote": "quote",
    "social_post": "social post",
    "resource": "resource",
    "related_article": "related article",
    "book": "book",
    "own_post": "post of yours",
}
KIND_WANT = {
    "source": "a reputable source (a paper, official documentation, a well-known report, book or benchmark) that backs up "
    "this claim or explains this concept",
    "quote": "a sharp, verifiable quote that sharpens this point (from a book, talk, interview, paper or essay), with who said it; "
    "an apt, less-quoted voice beats the most famous line on the topic",
    "social_post": "a public post (X/Twitter, Bluesky, Threads, LinkedIn or Mastodon) by a recognized voice in this field that makes "
    "or illustrates this point: the post's own URL, the author and handle, and the exact words",
    "resource": "a hands-on resource the reader can use next: a tutorial, a Python package (its docs, PyPI or repository page) or a "
    "YouTube video",
    "related_article": "a closely related article or blog post the reader would enjoy next",
    "book": "a book that this post quotes or that is central to its subject (never a loosely related one): the publisher's own "
    "page for the book first; only when the publisher has no page for it, its Amazon page",
    "own_post": "one of the author's own earlier posts that this passage connects to, which a reader would follow to go deeper",
}
# Placements each kind may use; the first is the fallback.
PLACEMENTS = {
    "source": ("inline",),
    "quote": ("blockquote", "inline"),
    "social_post": ("blockquote", "inline"),
    "resource": ("go_deeper", "inline"),
    "related_article": ("go_deeper", "inline"),
    "book": ("go_deeper", "inline"),
    "own_post": ("go_deeper", "inline"),
}
MAX_GO_DEEPER = 6
MAX_BOOKS = 2
# References a paragraph may hold (their anchors never overlap, and only one is a blockquote).
PER_PARAGRAPH = 2
# Slots woven by one call; more are woven by parallel calls over the same text.
WEAVE_BATCH = 10
# Code-planned list items search for these, in turn, so they do not all find the same page.
PAD_ANGLES = (
    ("related_article", "in-depth article"),
    ("resource", "hands-on tutorial"),
    ("related_article", "practitioner write-up"),
    ("resource", "video or conference talk"),
    ("related_article", "case study"),
    ("resource", "open-source tool or package"),
)
DEFAULT_GO_DEEPER_HEADING = "Go deeper"
STALE_PENDING = "Stopped before this reference was found. Click Redraw to try again."

LINK_RE = re.compile(r"\]\((https?://[^)\s]+)\)")
_QUOTED_RE = re.compile(r"[\"“]([^\"”]{8,})[\"”]")
_QUOTE_CHARS = str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "—": "-", "–": "-"})


@dataclass
class PlannedReference:
    slot_id: str
    kind: str
    placement: str
    # Exact text from the post for inline and blockquote; empty for go_deeper.
    anchor: str
    purpose: str
    query: str
    # Quotes and social posts: who to look for first, people to look at when that fails, and people never to use.
    speaker_hint: str = ""
    bench: list[str] = field(default_factory=list)
    avoid_speakers: list[str] = field(default_factory=list)
    # The author named the person: only their words will do.
    strict_speaker: bool = False


@dataclass
class WovenReference:
    planned: PlannedReference
    status: str = "pending"
    error: str | None = None
    url: str = ""
    title: str = ""
    speaker: str = ""
    quote: str = ""
    original: str = ""
    inserted: str = ""
    heading: str = ""
    tried: list[str] = field(default_factory=list)


# -- text helpers ------------------------------------------------------------------------


def norm_url(url: str) -> str:
    parts = urlsplit(url.strip())
    host = parts.netloc.lower().removeprefix("www.")
    return urlunsplit((parts.scheme.lower(), host, parts.path.rstrip("/"), parts.query, ""))


def _norm_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text.translate(_QUOTE_CHARS)).strip().lower()
    return text.strip(" \"'.,;:!?-")


def links_in(text: str) -> list[str]:
    return LINK_RE.findall(text)


def research_block(result: ResearchResult) -> str:
    sources = "\n".join(f"- [{c.title or c.url}]({c.url})" for c in result.citations)
    return f"<research>\n{result.text.strip()}\n\nSources:\n{sources}\n</research>"


def page_research(page: Page) -> ResearchResult:
    """A page the author pasted, shaped like search research so the usual checks apply: its address is the one allowed link."""
    text = "\n\n".join(part for part in (page.title, page.description, page.text) if part)
    return ResearchResult(text=text, citations=[Citation(url=page.url, title=page.title or page.url, cited_text=page.text)])


def quote_in_research(quote: str, result: ResearchResult) -> bool:
    """The quote's words (ignoring case, curly quotes and spacing) appear in the research or a cited passage."""
    needle = _norm_text(quote)
    if len(needle) < 4:
        return False
    haystack = _norm_text(" ".join([result.text, *(c.cited_text for c in result.citations)]))
    return needle in haystack


def _paragraph_bounds(markdown: str, start: int, end: int) -> tuple[int, int]:
    before = markdown.rfind("\n\n", 0, start)
    after = markdown.find("\n\n", end)
    return (0 if before < 0 else before + 2), (len(markdown) if after < 0 else after)


def _blocked_lines(markdown: str) -> set[int]:
    """Line numbers no reference may anchor in: the title block, headings, code, image placeholders."""
    blocked: set[int] = set()
    in_code = False
    seen_title = False
    for i, line in enumerate(markdown.split("\n")):
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code = not in_code
            blocked.add(i)
            continue
        if in_code or stripped.startswith(("#", "{{", "|")):
            blocked.add(i)
        if stripped.startswith("# "):
            seen_title = True
        elif seen_title and i < 6 and stripped.startswith(("*", "_")) and stripped.endswith(("*", "_")):
            blocked.add(i)  # the subtitle
    return blocked


def _line_of(markdown: str, index: int) -> int:
    return markdown.count("\n", 0, index)


# -- planning ----------------------------------------------------------------------------


def plan_references(
    plan: ReferencePlan,
    markdown: str,
    *,
    count: int,
    kinds: list[str],
    start_index: int = 1,
    taken: list[str] | None = None,
    closing: ClosingPlan | None = None,
    topic: str = "",
    title: str = "",
    listed_before: int = 0,
) -> list[PlannedReference]:
    """Keep the plan's slots that can really be placed: allowed kinds, a varied mix, real anchors that never overlap.

    A paragraph holds at most ``PER_PARAGRAPH`` references (one blockquote at most). With a ``closing`` plan, code makes
    sure the post ends as planned: the list gets the planned number of items and the author's own posts their slots,
    adding search-only list slots itself when the planner came up short. Without one, nothing is added.
    """
    allowed = [k for k in kinds if k in REFERENCE_KINDS]
    if count <= 0 or not allowed:
        return []
    per_kind_cap = max(2, math.ceil(count / len(allowed)))
    caps = {"book": MAX_BOOKS, "own_post": closing.own_slots if closing else 1}
    blocked = _blocked_lines(markdown)
    # Paragraph start -> the spans already used in it, and whether each is a blockquote.
    used: dict[int, list[tuple[int, int, bool]]] = {}
    for text in taken or []:
        span = locate(markdown, text)
        if span:
            used.setdefault(_paragraph_bounds(markdown, *span)[0], []).append((*span, "\n>" in text))
    per_kind: Counter[str] = Counter()
    inline: list[tuple[int, PlannedReference]] = []
    listed: list[PlannedReference] = []

    def planned_from(slot: ReferenceSlot, placement: str, anchor: str) -> PlannedReference:
        return PlannedReference(
            slot_id="",
            kind=slot.kind,
            placement=placement,
            anchor=anchor,
            purpose=slot.purpose.strip(),
            query=slot.query.strip(),
            speaker_hint=" ".join(slot.speaker.split())[:80] if slot.kind in VOICE_KINDS else "",
        )

    for slot in plan.slots:
        kind = slot.kind
        if kind not in allowed or per_kind[kind] >= caps.get(kind, per_kind_cap):
            continue
        placement = slot.placement if slot.placement in PLACEMENTS[kind] else PLACEMENTS[kind][0]
        if placement != "go_deeper":
            span = locate(markdown, slot.anchor)
            fits = False
            if span is not None:
                lines = range(_line_of(markdown, span[0]), _line_of(markdown, span[1]) + 1)
                paragraph = _paragraph_bounds(markdown, *span)
                # A blockquote goes after the anchor's paragraph, so its anchor runs to the paragraph's end.
                start, end = span[0], paragraph[1] if placement == "blockquote" else span[1]
                spans = used.get(paragraph[0], [])
                fits = (
                    not any(line in blocked for line in lines)
                    and len(spans) < PER_PARAGRAPH
                    and not any(start < b_end and b_start < end for b_start, b_end, _ in spans)
                    and not (placement == "blockquote" and any(quoted for *_, quoted in spans))
                )
            if span is None or not fits:
                if "go_deeper" not in PLACEMENTS[kind]:
                    continue
                placement = "go_deeper"
            else:
                used.setdefault(paragraph[0], []).append((start, end, placement == "blockquote"))
                per_kind[kind] += 1
                inline.append((start, planned_from(slot, placement, markdown[start:end])))
                continue
        if len(listed) >= MAX_GO_DEEPER:
            continue
        per_kind[kind] += 1
        listed.append(planned_from(slot, "go_deeper", ""))

    if closing is not None:
        listed = _settle_list(listed, closing, allowed, per_kind, topic=topic, title=title)
    list_target = min(closing.list_size, count) if closing else 0
    # The list gets its planned items first; inline references fill the rest, and spare list items fill what they leave.
    n_list = min(len(listed), max(list_target, count - len(inline)))
    if closing is not None and n_list > 0 and n_list + listed_before < MIN_LIST:
        n_list = 0  # a list of one or two links reads as an afterthought: keep the references inline instead
    n_inline = min(len(inline), count - n_list)
    kept_inline = [p for _, p in sorted(inline[:n_inline], key=lambda pair: pair[0])]
    out = [*kept_inline, *listed[:n_list]]
    for i, p in enumerate(out):
        p.slot_id = f"r{start_index + i}"
    return out


def _settle_list(
    listed: list[PlannedReference], closing: ClosingPlan, allowed: Sequence[str], per_kind: Counter[str], *, topic: str, title: str
) -> list[PlannedReference]:
    """The author's own posts first, then the planned list, padded by code to the planned length."""
    # An own post with no sentence to sit in goes in the list, so only when there is one.
    own_missing = max(0, closing.own_slots - per_kind["own_post"]) if "own_post" in allowed and closing.list_size else 0
    added_own = [
        PlannedReference(
            slot_id="",
            kind="own_post",
            placement="go_deeper",
            anchor="",
            purpose="One of the author's own earlier posts that a reader of this one would enjoy next",
            query=" ".join(part for part in (topic, title) if part),
        )
        for _ in range(own_missing)
    ]
    ordered = [*added_own, *(p for p in listed if p.kind == "own_post"), *(p for p in listed if p.kind != "own_post")]
    angles = [(kind, angle) for kind, angle in PAD_ANGLES if kind in allowed]
    i = 0
    while angles and len(ordered) < min(closing.list_size, MAX_GO_DEEPER):
        kind, angle = angles[i % len(angles)]
        i += 1
        ordered.append(
            PlannedReference(
                slot_id="",
                kind=kind,
                placement="go_deeper",
                anchor="",
                purpose=f"Something for the reader to explore next ({angle}), covering {closing.flavor}",
                query=" ".join(part for part in (topic, title, angle) if part),
            )
        )
    return ordered[: max(MAX_GO_DEEPER, closing.own_slots)]


def _existing_text(rows: list[ProjectReference]) -> str:
    if not rows:
        return ""
    lines = "\n".join(f"- {KIND_LABEL.get(r.kind, r.kind)}: {r.title or r.url} ({r.url})" for r in rows)
    return f"\nAlready in the post (do not repeat these, and anchor nothing in the sentences that cite them):\n{lines}\n"


# -- research ----------------------------------------------------------------------------


def who_block(planned: PlannedReference) -> str:
    """The research prompt's lines on whose words to look for (quotes and social posts only)."""
    if planned.kind not in VOICE_KINDS:
        return ""
    lines: list[str] = []
    if planned.speaker_hint and planned.strict_speaker:
        lines.append(f"Only something {planned.speaker_hint} said or posted will do. If you can't verify any, report nothing.")
    elif planned.speaker_hint:
        lines.append(f"Look first for something {planned.speaker_hint} said or posted that fits this passage.")
        if planned.bench:
            lines.append("If you can't verify one, try another fitting voice, for example: " + "; ".join(planned.bench) + ".")
    elif planned.bench:
        lines.append("Good people to look at (anyone else who fits is welcome): " + "; ".join(planned.bench) + ".")
    else:
        lines.append("Prefer an apt, less-quoted voice over the most famous line on the topic.")
    if planned.avoid_speakers:
        lines.append("Do not use anything by: " + "; ".join(planned.avoid_speakers) + ".")
    return "\n" + "\n".join(lines) + "\n"


def speaker_problem(planned: PlannedReference, speaker: str, taken: list[str]) -> str | None:
    """A woven quote or post by someone the author ruled out, already quoted in this post, or not the person asked for."""
    if planned.kind not in VOICE_KINDS or not speaker:
        if planned.strict_speaker and planned.kind in VOICE_KINDS:
            return f"Couldn't verify words by {planned.speaker_hint} for this spot. Try again, or pick someone else."
        return None
    label = KIND_LABEL[planned.kind]
    if planned.strict_speaker and not same_person(speaker, planned.speaker_hint):
        return f"Couldn't verify words by {planned.speaker_hint} for this spot. Try again, or pick someone else."
    if mentions(speaker, taken):
        return f"This post already quotes {speaker}, so this {label} was left out. Click Redraw for someone else."
    if mentions(speaker, planned.avoid_speakers) and not same_person(speaker, planned.speaker_hint):
        return f"The {label} was by {speaker}, who is on the avoid list, so it was left out. Click Redraw to try again."
    return None


async def research_reference(
    *,
    llm: LLM,
    settings: Settings,
    links: LinkChecker,
    planned: PlannedReference,
    title: str,
    avoid: list[str],
    usage: Any = None,
    own: OwnLinks | None = None,
) -> ResearchResult:
    """Web research for one reference; citations already tried, or whose page is gone, are dropped.

    An ``own_post`` draws on the author's known pages (no web call) and a search kept to their own sites.
    """
    if planned.kind == "own_post":
        return await _research_own(
            llm=llm, settings=settings, links=links, planned=planned, title=title, avoid=avoid, usage=usage, own=own or OwnLinks()
        )
    return await _search(llm=llm, settings=settings, links=links, planned=planned, title=title, avoid=avoid, usage=usage)


async def _research_own(
    *,
    llm: LLM,
    settings: Settings,
    links: LinkChecker,
    planned: PlannedReference,
    title: str,
    avoid: list[str],
    usage: Any,
    own: OwnLinks,
) -> ResearchResult:
    pages = known_pages(own, query=" ".join((planned.purpose, planned.anchor, planned.query)), avoid=avoid)
    known = pages_research(pages) if pages else ResearchResult(text="", citations=[])
    if not own.sites:
        return known
    found = await _search(
        llm=llm,
        settings=settings,
        links=links,
        planned=planned,
        title=title,
        avoid=[*avoid, *(p.url for p in pages)],
        usage=usage,
        who=site_block(own.sites),
        keep=lambda result: keep_own(result, own.sites),
    )
    seen = {norm_url(c.url) for c in known.citations}
    citations = [*known.citations, *(c for c in found.citations if norm_url(c.url) not in seen)]
    return ResearchResult(text="\n\n".join(t for t in (known.text, found.text) if t.strip()), citations=citations)


async def _search(
    *,
    llm: LLM,
    settings: Settings,
    links: LinkChecker,
    planned: PlannedReference,
    title: str,
    avoid: list[str],
    usage: Any,
    who: str | None = None,
    keep: Callable[[ResearchResult], ResearchResult] | None = None,
) -> ResearchResult:
    avoid = list(avoid)
    result = ResearchResult(text="", citations=[])
    for _ in range(2):
        result = await llm.research(
            system=[SystemBlock(raw("reference_research_system"))],
            prompt=render(
                "reference_research",
                want=KIND_WANT[planned.kind],
                kind=planned.kind,
                title=title,
                purpose=planned.purpose or "(not given)",
                query=planned.query or "(your choice)",
                who=who_block(planned) if who is None else who,
                passage=planned.anchor or "(the end of the post: something for the reader to explore next)",
                avoid=", ".join(avoid) or "(none)",
            ),
            effort=settings.effort_references,
            max_searches=max(1, settings.reference_max_searches),
            usage=usage,
        )
        if keep is not None:
            result = keep(result)
        skip = {norm_url(u) for u in avoid}
        citations = [c for c in result.citations if norm_url(c.url) not in skip]
        dead = await links.dead([c.url for c in citations]) if citations and settings.check_reference_links else set()
        live = [c for c in citations if c.url not in dead]
        result = ResearchResult(text=result.text, citations=live)
        if live or not dead:
            break
        # Every link it found is gone: one more search that avoids them.
        avoid.extend(dead)
    return result


# -- weaving -----------------------------------------------------------------------------


def _slot_block(planned: PlannedReference, research: ResearchResult) -> str:
    return (
        f'<slot id="{planned.slot_id}" kind="{planned.kind}" placement="{planned.placement}">\n'
        f"Anchor: {planned.anchor or '(none: go_deeper)'}\n"
        f"Purpose: {planned.purpose or '(not given)'}\n"
        f"{research_block(research)}\n</slot>"
    )


async def weave(
    *,
    llm: LLM,
    settings: Settings,
    system: list[SystemBlock],
    markdown: str,
    dials: ResolvedDials,
    slots: list[tuple[PlannedReference, ResearchResult]],
    usage: Any = None,
) -> ReferenceEdits:
    return await llm.structured(
        task="reference weave",
        system=system,
        prompt=render(
            "reference_weave",
            platform=dials.platform,
            platform_guide=dials.platform_guide,
            slots="\n\n".join(_slot_block(p, r) for p, r in slots),
            markdown=markdown,
        ),
        schema=ReferenceEdits,
        effort=settings.effort_references,
        max_tokens=32000,
        usage=usage,
    )


def check_edit(planned: PlannedReference, edit: ReferenceEdit, research: ResearchResult) -> tuple[str | None, dict[str, str]]:
    """Validate one woven reference against its research. Returns (error, cleaned fields)."""
    label = KIND_LABEL.get(planned.kind, "reference")
    replace = re.sub(r"\n{3,}", "\n\n", edit.replace.strip())
    if not replace:
        return f"Couldn't find a verifiable {label} for this spot. Click Redraw to try again.", {}
    if planned.placement == "go_deeper":
        replace = "- " + " ".join(replace.split()).lstrip("-*• ").strip()
    elif len(replace) > len(planned.anchor) + 900:
        return f"The {label} changed too much of the post, so it was left out. Click Redraw to try again.", {}
    before = {norm_url(u) for u in links_in(planned.anchor)}
    new_urls = [u for u in links_in(replace) if norm_url(u) not in before]
    if not new_urls:
        return f"Claude didn't link the {label}, so it was left out. Click Redraw to try again.", {}
    allowed = {norm_url(c.url): c for c in research.citations}
    if any(norm_url(u) not in allowed for u in new_urls):
        return f"Claude linked a page the search didn't find, so the {label} was left out. Click Redraw to try again.", {}
    url = next((u for u in new_urls if norm_url(u) == norm_url(edit.url)), new_urls[0])
    quote = edit.quote.strip().strip('"“”')
    if not quote and planned.kind == "quote":
        match = _QUOTED_RE.search(replace)
        quote = match.group(1) if match else ""
    if planned.kind == "quote" and not quote:
        return "Claude didn't quote anyone, so the quote was left out. Click Redraw to try again.", {}
    if quote and not quote_in_research(quote, research):
        return f"Couldn't verify the exact words of that {label}, so it was left out. Click Redraw to try again.", {}
    if quote and _norm_text(quote) not in _norm_text(replace):
        return f"The {label} in the post doesn't match the words found, so it was left out. Click Redraw to try again.", {}
    citation = allowed[norm_url(url)]
    title = edit.title.strip() or citation.title or url
    return None, {"replace": replace, "url": url, "title": title[:300], "speaker": edit.speaker.strip()[:200], "quote": quote}


def finish_book_link(kind: str, edit: ReferenceEdit, fields: dict[str, str], *, tag: str, pasted: bool = False) -> dict[str, str]:
    """A book link (checked by ``check_edit`` first) gets its final address and a true affiliate label."""
    url = fields["url"]
    if not books.is_book_link(kind, url, edit.book_link):
        return fields
    new_url = books.final_url(url, tag=tag, pasted=pasted)
    return {**fields, "url": new_url, "replace": books.label_book_link(fields["replace"], url, new_url)}


async def weave_batches(
    *,
    llm: LLM,
    settings: Settings,
    system: list[SystemBlock],
    markdown: str,
    dials: ResolvedDials,
    slots: list[tuple[PlannedReference, ResearchResult]],
    usage: Any = None,
) -> tuple[str, dict[str, ReferenceEdit | str]]:
    """Weave many slots with parallel calls of at most ``WEAVE_BATCH`` over the same text (anchors never overlap).

    Returns the list heading and, per slot id, its edit or the error message of the call that failed.
    """
    batches = [slots[i : i + WEAVE_BATCH] for i in range(0, len(slots), WEAVE_BATCH)]

    async def one(batch: list[tuple[PlannedReference, ResearchResult]]) -> ReferenceEdits | LLMError:
        try:
            return await weave(llm=llm, settings=settings, system=system, markdown=markdown, dials=dials, slots=batch, usage=usage)
        except LLMError as exc:
            return exc

    results = await asyncio.gather(*(one(b) for b in batches))
    heading = ""
    out: dict[str, ReferenceEdit | str] = {}
    for batch, result in zip(batches, results, strict=True):
        if isinstance(result, LLMError):
            for p, _ in batch:
                out[p.slot_id] = f"Couldn't work this reference into the post ({result}). Click Redraw to try again."
            continue
        heading = heading or " ".join(result.go_deeper_heading.split()).strip("# ")
        ids = {p.slot_id for p, _ in batch}
        for edit in result.edits:
            if edit.slot in ids and edit.slot not in out:
                out[edit.slot] = edit
    return heading, out


def add_go_deeper(markdown: str, heading: str, line: str) -> str:
    """Add one line to the post's "Go deeper" list, creating the list before the closing meme if needed."""
    lines = markdown.rstrip("\n").split("\n")
    heading_line = f"## {heading}"
    if heading_line in lines:
        i = lines.index(heading_line) + 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        while i < len(lines) and lines[i].startswith("- "):
            i += 1
        if i > 0 and not lines[i - 1].startswith("- "):
            lines[i:i] = [line, ""]
        else:
            lines[i:i] = [line]
    else:
        meme = next((i for i, text in enumerate(lines) if text.strip() == "{{image:meme}}"), len(lines))
        lines[meme:meme] = ["", heading_line, "", line, ""]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def remove_go_deeper(markdown: str, heading: str, line: str) -> str:
    lines = markdown.rstrip("\n").split("\n")
    if line in lines:
        lines.remove(line)
    heading_line = f"## {heading}"
    if heading_line in lines:
        i = lines.index(heading_line) + 1
        while i < len(lines) and not lines[i].strip():
            i += 1
        if i >= len(lines) or not lines[i].startswith("- "):
            lines.remove(heading_line)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip() + "\n"


def in_post(row: ProjectReference, markdown: str) -> bool:
    if not row.inserted:
        return False
    if row.placement == "go_deeper":
        return row.inserted in markdown.split("\n")
    return row.inserted in markdown


def place(markdown: str, woven: WovenReference, replace: str, heading: str) -> tuple[str, str] | None:
    """Put one checked reference into the post. Returns (markdown, original text) or None if its anchor is gone."""
    if woven.planned.placement == "go_deeper":
        return add_go_deeper(markdown, heading, replace), ""
    span = locate(markdown, woven.planned.anchor)
    if span is None:
        return None
    start, end = span
    return markdown[:start] + replace + markdown[end:], markdown[start:end]


def _history_entry(ref: WovenReference | ProjectReference) -> dict[str, Any]:
    kind = ref.planned.kind if isinstance(ref, WovenReference) else ref.kind
    return {
        "kind": kind,
        "url": ref.url,
        "title": ref.title,
        "speaker": ref.speaker,
        "quote": ref.quote,
        "inserted": ref.inserted,
        "created_at": utcnow().isoformat(),
    }


async def weave_references(
    *,
    llm: LLM,
    settings: Settings,
    links: LinkChecker,
    system: list[SystemBlock],
    markdown: str,
    title: str,
    dials: ResolvedDials,
    image_plan: dict[str, Any] | None,
    reporter: Reporter,
    count: int,
    kinds: list[str],
    existing: list[ProjectReference] | None = None,
    start_index: int = 1,
    progress: tuple[float, float] = (0.62, 0.68),
    voices: VoiceContext | None = None,
    own: OwnLinks | None = None,
    affiliate_tag: str = "",
    closing: ClosingPlan | None = None,
) -> tuple[str, list[WovenReference]]:
    """Plan, research and weave ``count`` new references into ``markdown``. Never raises for one bad reference.

    ``voices`` steers who quotes and social posts draw on (see ``writer.voices``); None = no favourites, blocks or history.
    ``own`` is where the author's own posts live (no own posts are linked without it); ``affiliate_tag`` is their Amazon
    Associates tag for book links; ``closing`` how the post ends (rolled by ``writer.closing`` when not given).
    """
    existing = existing or []
    kinds = [k for k in kinds if k != "own_post" or own]
    if count <= 0 or not kinds:
        return markdown, []
    voices = voices or VoiceContext()
    taken = [r.speaker for r in existing if r.speaker]
    listed_before = sum(1 for r in existing if r.placement == "go_deeper")
    if closing is None:
        closing = closing_plan(count=count, kinds=kinds, has_own=bool(own), seed=seed_for(title, markdown))
    closing = dataclasses.replace(
        closing,
        list_size=max(0, closing.list_size - listed_before) if listed_before < MIN_LIST else 0,
        own_slots=max(0, closing.own_slots - sum(1 for r in existing if r.kind == "own_post")),
    )
    if kinds == ["own_post"]:
        closing = dataclasses.replace(closing, own_slots=count)  # the author asked for nothing else
    elif not closing.own_slots:
        kinds = [k for k in kinds if k != "own_post"]  # not this time: the planner is not offered it
    lo, hi = progress
    await reporter.progress(lo, "Finding sources, quotes and resources to back up the post")
    plan = await llm.structured(
        task="reference plan",
        system=system,
        prompt=render(
            "reference_plan",
            count=count,
            kinds=", ".join(kinds),
            existing=_existing_text(existing),
            voices=plan_block(topic=dials.topic, text=markdown, kinds=kinds, context=voices),
            closing=closing_block(closing, kinds, listed=listed_before),
            own_posts=menu_block(own) if "own_post" in kinds else "",
            topic=dials.topic,
            audience=dials.audience or "the author's usual readers",
            education=dials.education,
            platform=dials.platform,
            markdown=markdown,
        ),
        schema=ReferencePlan,
        effort=settings.effort_references,
        usage=reporter.add_usage,
    )
    planned = plan_references(
        plan,
        markdown,
        count=count,
        kinds=kinds,
        start_index=start_index,
        taken=[r.inserted for r in existing if r.inserted],
        closing=closing,
        topic=dials.topic,
        title=title,
        listed_before=listed_before,
    )
    if not planned:
        return markdown, []
    avoid_people = avoid_list(voices, taken)
    for p in planned:
        if p.kind in VOICE_KINDS:
            if mentions(p.speaker_hint, avoid_people):
                p.speaker_hint = ""  # the planner picked someone the author ruled out or quoted lately
            others = [q.speaker_hint for q in planned if q is not p and q.speaker_hint]
            p.bench = bench(topic=dials.topic, text=markdown, kind=p.kind, context=voices, size=6, exclude=[*avoid_people, *others])
            p.avoid_speakers = [*avoid_people, *(n for n in others if not same_person(n, p.speaker_hint))]
    woven = [WovenReference(planned=p) for p in planned]
    avoid = [r.url for r in existing if r.url]
    linked = {norm_url(u) for u in links_in(markdown)}
    heading = next((r.anchor for r in existing if r.placement == "go_deeper" and r.anchor), "")

    semaphore = asyncio.Semaphore(max(1, settings.reference_parallel))

    async def round_of(refs: list[WovenReference], step: tuple[float, float]) -> None:
        """Research, weave, check and place ``refs``; each one ends ready or with its own error."""
        nonlocal markdown, heading
        a, b = step
        done = 0
        researched: dict[str, ResearchResult] = {}

        async def look_up(ref: WovenReference) -> None:
            nonlocal done
            label = KIND_LABEL[ref.planned.kind]
            result: ResearchResult | None = None
            try:
                async with semaphore:
                    result = await research_reference(
                        llm=llm,
                        settings=settings,
                        links=links,
                        planned=ref.planned,
                        title=title,
                        avoid=[*avoid, *ref.tried],
                        usage=reporter.add_usage,
                        own=own,
                    )
            except LLMError as exc:
                ref.status, ref.error = "error", f"The search for a {label} failed ({exc}). Click Redraw to try again."
            except Exception as exc:  # one reference must never fail the post
                log.exception("Reference research failed")
                ref.status, ref.error = "error", f"The search for a {label} failed ({type(exc).__name__}). Click Redraw to try again."
            if result is not None:
                ref.tried = [*dict.fromkeys([*ref.tried, *(c.url for c in result.citations)])]
                if result.citations:
                    researched[ref.planned.slot_id] = result
                else:
                    ref.status, ref.error = "error", f"Couldn't find a verifiable {label} for this spot. Click Redraw to try again."
            done += 1
            await reporter.progress(a + (b - a) * 0.8 * done / len(refs), f"Researched {done} of {len(refs)} references")

        await asyncio.gather(*(look_up(r) for r in refs))
        ready = [r for r in refs if r.planned.slot_id in researched]
        if not ready:
            return
        await reporter.progress(a + (b - a) * 0.85, "Working the references into the post")
        found_heading, edits = await weave_batches(
            llm=llm,
            settings=settings,
            system=system,
            markdown=markdown,
            dials=dials,
            slots=[(r.planned, researched[r.planned.slot_id]) for r in ready],
            usage=reporter.add_usage,
        )
        heading = heading or found_heading or DEFAULT_GO_DEEPER_HEADING
        for ref in ready:
            edit = edits.get(ref.planned.slot_id)
            label = KIND_LABEL[ref.planned.kind]
            if edit is None:
                ref.status, ref.error = "error", f"Claude didn't work the {label} in. Click Redraw to try again."
                continue
            if isinstance(edit, str):
                ref.status, ref.error = "error", edit
                continue
            error, fields = check_edit(ref.planned, edit, researched[ref.planned.slot_id])
            if not error:
                error = speaker_problem(ref.planned, fields["speaker"], taken)
            if not error:
                fields = finish_book_link(ref.planned.kind, edit, fields, tag=affiliate_tag)
                if norm_url(fields["url"]) in linked:
                    error = f"The post already links that page, so this {label} was left out. Click Redraw for another."
            if error:
                ref.status, ref.error = "error", error
                continue
            placed = place(markdown, ref, fields["replace"], heading)
            if placed is None:
                ref.status = "error"
                ref.error = f"The sentence for this {label} changed before it could be placed. Click Redraw to try again."
                continue
            markdown, ref.original = placed
            ref.inserted, ref.url, ref.title, ref.speaker, ref.quote = (
                fields["replace"],
                fields["url"],
                fields["title"],
                fields["speaker"],
                fields["quote"],
            )
            linked.add(norm_url(ref.url))
            ref.heading = heading if ref.planned.placement == "go_deeper" else ""
            ref.status, ref.error = "ready", None
            if ref.speaker and ref.planned.kind in VOICE_KINDS:
                taken.append(ref.speaker)
        markdown = finish_text(markdown, image_plan)
        for ref in ready:
            if ref.status == "ready" and not in_text(ref, markdown):
                ref.status, ref.error = "error", "This reference was lost while tidying the post. Click Redraw to put it back."

    await round_of(woven, (lo, lo + (hi - lo) * 0.8))
    # A closing list of one or two links reads as an afterthought: its failed items get one more try.
    want = min(closing.list_size, max(0, MIN_LIST - listed_before))
    listed = [r for r in woven if r.planned.placement == "go_deeper"]
    short = want - sum(1 for r in listed if r.status == "ready")
    retry = [r for r in listed if r.status == "error"][: max(0, short)]
    if short > 0 and retry:
        for ref in retry:
            ref.status, ref.error = "pending", None
        await round_of(retry, (lo + (hi - lo) * 0.8, hi))
    count_ready = sum(1 for r in woven if r.status == "ready")
    await reporter.emit("references", {"ready": count_ready, "total": len(woven)})
    await reporter.progress(hi, f"Added {count_ready} of {len(woven)} references")
    return markdown, woven


def in_text(ref: WovenReference, markdown: str) -> bool:
    return ref.inserted in markdown.split("\n") if ref.planned.placement == "go_deeper" else ref.inserted in markdown


def to_rows(project_id: int, woven: list[WovenReference], *, position: int = 0) -> list[ProjectReference]:
    rows = []
    for i, ref in enumerate(woven):
        p = ref.planned
        rows.append(
            ProjectReference(
                project_id=project_id,
                slot_id=p.slot_id,
                position=position + i,
                kind=p.kind,
                placement=p.placement,
                anchor=ref.heading if p.placement == "go_deeper" else p.anchor,
                purpose=p.purpose,
                query=p.query,
                url=ref.url,
                title=ref.title,
                speaker=ref.speaker,
                quote=ref.quote,
                # Never placed (it failed): the anchor is still the text a redraw works on.
                original=(ref.original or p.anchor) if p.placement != "go_deeper" else "",
                inserted=ref.inserted,
                status=ref.status,
                error=ref.error,
                tried_urls=[*dict.fromkeys([*ref.tried, *([ref.url] if ref.url else [])])],
                history=[_history_entry(ref)] if ref.status == "ready" else [],
            )
        )
    return rows


# -- persistence ---------------------------------------------------------------------------


def project_references(session: Session, project_id: int) -> list[ProjectReference]:
    return list(
        session.exec(select(ProjectReference).where(ProjectReference.project_id == project_id).order_by(col(ProjectReference.position)))
    )


def delete_references(session: Session, project_ids: list[int]) -> None:
    session.exec(delete(ProjectReference).where(col(ProjectReference.project_id).in_(project_ids)))  # type: ignore[call-overload]


def replace_references(engine: Engine, project_id: int, woven: list[WovenReference]) -> None:
    with Session(engine) as session:
        delete_references(session, [project_id])
        session.add_all(to_rows(project_id, woven))
        session.commit()


def fail_pending(engine: Engine) -> int:
    """References still "pending" at startup lost their job in a previous run."""
    with Session(engine) as session:
        rows = list(session.exec(select(ProjectReference).where(ProjectReference.status == "pending")))
        for row in rows:
            row.status, row.error = "error", STALE_PENDING
            session.add(row)
        session.commit()
        return len(rows)


def _slot_number(slot_id: str) -> int:
    match = re.fullmatch(r"r(\d+)", slot_id)
    return int(match.group(1)) if match else 0


@dataclass
class _Context:
    project: Project
    persona: Persona
    system: list[SystemBlock]
    dials: ResolvedDials
    baseline: dict[str, Any]
    own: OwnLinks = field(default_factory=OwnLinks)

    @property
    def affiliate_tag(self) -> str:
        return self.persona.amazon_affiliate_tag or ""


def _load(engine: Engine, settings: Settings, project_id: int) -> _Context:
    with Session(engine, expire_on_commit=False) as session:
        project = session.get(Project, project_id)
        if project is None:
            raise WriterError("Project not found.")
        persona = session.get(Persona, project.persona_id)
        voice_profile = current_voice_profile(session, project.persona_id)
        samples = list(session.exec(select(Sample).where(Sample.persona_id == project.persona_id)))
    if persona is None:
        raise WriterError("The project's persona no longer exists.")
    if voice_profile is None:
        raise WriterError("This persona has no voice profile yet.")
    if not project.markdown:
        raise WriterError("Generate the post before adding references.")
    system = writer_system(
        voice_profile.markdown,
        format_exemplars(select_exemplars(project.prompt, samples)),
        format_lessons(persona.edit_lessons),
        format_playbook(persona.playbook),
    )
    dials = resolve(Dials(**(project.dials or {})), persona, project.prompt, default_revisions=settings.revision_passes)
    own = own_links(engine, persona, query=f"{project.title}\n{project.markdown}", exclude_title=project.title)
    return _Context(project, persona, system, dials, voice_profile.baseline_stylometrics, own)


def _save_text(session: Session, project: Project, markdown: str, label: str, baseline: dict[str, Any]) -> None:
    push_revision(project, label, "reference")
    project.markdown = markdown
    title, subtitle = split_title(markdown)
    project.title, project.subtitle = title or project.title, subtitle or project.subtitle
    project.fidelity = measure(markdown, baseline)
    project.updated_at = utcnow()
    session.add(project)


# -- jobs and actions ------------------------------------------------------------------------


async def enrich_post(
    *,
    engine: Engine,
    llm: LLM,
    settings: Settings,
    links: LinkChecker,
    project_id: int,
    count: int | None,
    kinds: list[str] | None,
    ctx: JobContext,
) -> dict[str, Any]:
    """Add references to an existing post (an older one, or one written with references turned off)."""
    c = _load(engine, settings, project_id)
    with Session(engine) as session:
        rows = project_references(session, project_id)
    present = [r for r in rows if r.status == "ready" and in_post(r, c.project.markdown)]
    if count is None:
        target = c.dials.reference_count or auto_reference_count(c.dials.target_words)
        count = max(1, target - len(present))
    use_kinds: list[str] = [k for k in REFERENCE_KINDS if k in (kinds or c.dials.reference_kinds or REFERENCE_KINDS)]
    markdown, woven = await weave_references(
        llm=llm,
        settings=settings,
        links=links,
        system=c.system,
        markdown=c.project.markdown,
        title=c.project.title,
        dials=c.dials,
        image_plan=c.project.plan,
        reporter=ctx,
        count=count,
        kinds=use_kinds,
        existing=present,
        start_index=max((_slot_number(r.slot_id) for r in rows), default=0) + 1,
        progress=(0.05, 0.95),
        voices=context_for(engine, c.persona, project_id, note=c.dials.reference_note),
        own=c.own,
        affiliate_tag=c.affiliate_tag,
    )
    added = sum(1 for r in woven if r.status == "ready")
    with Session(engine) as session:
        project = session.get(Project, project_id)
        if project is None:
            raise WriterError("Project not found.")
        if project.markdown != c.project.markdown:
            raise WriterError("The post changed while references were being added. Try again.")
        if added:
            _save_text(session, project, markdown, f"Added {added} reference{'s' if added != 1 else ''}", c.baseline)
        session.add_all(to_rows(project_id, woven, position=max((r.position for r in rows), default=-1) + 1))
        session.commit()
    if not added:
        raise WriterError("Couldn't find verifiable references for this post. Try again, or pick different kinds.")
    await ctx.progress(1.0, f"Added {added} reference{'s' if added != 1 else ''}")
    return {"project_id": project_id, "added": added}


async def redraw_reference(
    *,
    engine: Engine,
    llm: LLM,
    settings: Settings,
    links: LinkChecker,
    reference_id: int,
    kind: str | None,
    ctx: JobContext,
    pages: PageReader | None = None,
    speaker: str | None = None,
    other_speaker: bool = False,
) -> dict[str, Any]:
    """Find a different reference for the same spot (optionally of another kind) and swap it into the text.

    For a quote or social post, ``speaker`` asks for that person's words only, and ``other_speaker`` for anyone but the
    people this reference has quoted so far. A link the author pasted themselves is never swapped for another: the page
    is read again and worked in afresh.
    """
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(ProjectReference, reference_id)
        if row is None:
            raise WriterError("Reference not found.")
    c = _load(engine, settings, row.project_id)
    markdown = c.project.markdown
    new_kind = kind or row.kind
    if new_kind not in REFERENCE_KINDS:
        raise WriterError(f"Unknown reference kind {new_kind!r}.")
    if new_kind == "own_post" and not c.own:
        raise WriterError("Add your blog or profile address on the persona page so the app can find your own posts.")
    placement = row.placement
    if placement == "go_deeper" and "go_deeper" not in PLACEMENTS[new_kind]:
        raise WriterError(f"A {KIND_LABEL[new_kind]} needs a sentence to back up, and this reference sits in the list at the end.")
    if placement not in PLACEMENTS[new_kind]:
        placement = "inline"
    present = in_post(row, markdown)
    if placement != "go_deeper" and not present and locate(markdown, row.original) is None:
        raise WriterError("The passage this reference belonged to has changed. Remove it, or add a new reference.")
    label = KIND_LABEL[new_kind]

    speaker = " ".join((speaker or "").split())[:80]
    planned = PlannedReference(
        slot_id=row.slot_id,
        kind=new_kind,
        placement=placement,
        anchor=row.original if placement != "go_deeper" else "",
        purpose=row.purpose,
        # A new person needs a new search; the same kind otherwise keeps the plan's query.
        query=row.query if new_kind == row.kind and not speaker and not other_speaker else "",
    )
    with Session(engine) as session:
        others = [r.speaker for r in project_references(session, row.project_id) if r.id != row.id and r.speaker]
    if new_kind in VOICE_KINDS:
        voices = context_for(engine, c.persona, row.project_id, note=c.dials.reference_note)
        past = [str(e.get("speaker", "")) for e in row.history if e.get("speaker")] + ([row.speaker] if row.speaker else [])
        avoid = avoid_list(voices, [*others, *(past if other_speaker else [])])
        if speaker:
            avoid = [n for n in avoid if not same_person(n, speaker)]
        planned.speaker_hint, planned.strict_speaker = speaker, bool(speaker)
        planned.avoid_speakers = avoid
        if not speaker:
            planned.bench = bench(topic=c.dials.topic, text=markdown, kind=new_kind, context=voices, size=6, exclude=avoid)
    # The model sees the post as it was before this reference, so the new one replaces it rather than stacking on it.
    if present and placement != "go_deeper":
        base = markdown.replace(row.inserted, row.original, 1)
    elif present:
        base = remove_go_deeper(markdown, row.anchor, row.inserted)
    else:
        base = markdown

    def fail(message: str) -> WriterError:
        with Session(engine) as session:
            fresh = session.get(ProjectReference, reference_id)
            if fresh is not None and fresh.status != "ready":
                fresh.error = message
                session.add(fresh)
                session.commit()
        return WriterError(message)

    if row.user_supplied:
        await ctx.progress(0.1, "Reading your link again")
        if pages is None:
            raise fail("This app can't read web pages right now.")
        try:
            research = page_research(await pages.read(row.url))
        except PageReadError as exc:
            raise fail(str(exc)) from exc
    else:
        await ctx.progress(0.1, f"Looking for a {label} by {speaker}" if speaker else f"Looking for a different {label}")
        research = await research_reference(
            llm=llm,
            settings=settings,
            links=links,
            planned=planned,
            title=c.project.title,
            avoid=[*row.tried_urls, row.url],
            usage=ctx.add_usage,
            own=c.own,
        )

    if not research.citations:
        raise fail(f"Couldn't find another verifiable {label} for this spot. Try again, or switch the kind.")
    await ctx.progress(0.6, f"Working the new {label} into the post")
    edits = await weave(
        llm=llm, settings=settings, system=c.system, markdown=base, dials=c.dials, slots=[(planned, research)], usage=ctx.add_usage
    )
    edit = next((e for e in edits.edits if e.slot == row.slot_id), edits.edits[0] if edits.edits else None)
    if edit is None:
        raise fail(f"Claude didn't work a new {label} in. Try again.")
    error, fields = check_edit(planned, edit, research)
    if not error and not row.user_supplied:
        error = speaker_problem(planned, fields["speaker"], others)
    if error:
        raise fail(error)
    fields = finish_book_link(new_kind, edit, fields, tag=c.affiliate_tag, pasted=row.user_supplied)

    replace = fields["replace"]
    heading = row.anchor if placement == "go_deeper" and row.anchor else DEFAULT_GO_DEEPER_HEADING
    if present:
        new_markdown = markdown.replace(row.inserted, replace, 1)
        original = row.original
    else:
        woven = WovenReference(planned=planned)
        placed = place(markdown, woven, replace, heading)
        if placed is None:
            raise fail("The passage this reference belonged to has changed. Remove it, or add a new reference.")
        new_markdown, original = placed
    new_markdown = finish_text(new_markdown, c.project.plan)

    with Session(engine) as session:
        project = session.get(Project, row.project_id)
        fresh = session.get(ProjectReference, reference_id)
        if project is None or fresh is None:
            raise WriterError("The post or reference no longer exists.")
        if project.markdown != markdown:
            raise WriterError("The post changed while the reference was being redrawn. Try again.")
        _save_text(session, project, new_markdown, f"Redrew {label}: {fields['title']}", c.baseline)
        fresh.kind, fresh.placement = new_kind, placement
        fresh.url, fresh.title, fresh.speaker, fresh.quote = fields["url"], fields["title"], fields["speaker"], fields["quote"]
        fresh.inserted, fresh.original = replace, original
        if placement == "go_deeper":
            fresh.anchor = heading
        fresh.status, fresh.error = "ready", None
        fresh.tried_urls = [*dict.fromkeys([*fresh.tried_urls, *(c.url for c in research.citations), fields["url"]])]
        fresh.history = [*fresh.history, _history_entry(fresh)]
        session.add(fresh)
        session.commit()
    await ctx.progress(1.0, f"New {label} added")
    return {"reference_id": reference_id, "project_id": row.project_id}


def remove_reference(session: Session, row: ProjectReference, project: Project, baseline: dict[str, Any] | None) -> None:
    """Take a reference out of the post (its sentence goes back to how it read before) and forget it."""
    if in_post(row, project.markdown):
        if row.placement == "go_deeper":
            markdown = remove_go_deeper(project.markdown, row.anchor, row.inserted)
        else:
            markdown = project.markdown.replace(row.inserted, row.original, 1)
        markdown = finish_text(markdown, project.plan)
        _save_text(session, project, markdown, f"Removed {KIND_LABEL.get(row.kind, 'reference')}: {row.title}", baseline or {})
    session.delete(row)


def revert_reference(session: Session, row: ProjectReference, project: Project, index: int, baseline: dict[str, Any] | None) -> None:
    """Swap an earlier version of this reference back into the post."""
    if not 0 <= index < len(row.history):
        raise IndexError(index)
    if not in_post(row, project.markdown):
        raise WriterError("This reference is no longer in the post, so there is nothing to swap. Redraw it instead.")
    entry = row.history[index]
    inserted = str(entry.get("inserted", ""))
    if not inserted:
        raise WriterError("That version has no text to restore.")
    markdown = finish_text(project.markdown.replace(row.inserted, inserted, 1), project.plan)
    _save_text(session, project, markdown, f"Restored reference: {entry.get('title', '')}", baseline or {})
    row.kind = str(entry.get("kind", row.kind))
    row.url, row.title = str(entry.get("url", "")), str(entry.get("title", ""))
    row.speaker, row.quote = str(entry.get("speaker", "")), str(entry.get("quote", ""))
    row.inserted = inserted
    session.add(row)
