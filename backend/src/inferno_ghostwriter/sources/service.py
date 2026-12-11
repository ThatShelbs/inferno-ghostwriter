"""Read a post's sources, digest them, and hand the writer one block of material.

Reading is cheap and repeated on every generation (so a changed folder or page is noticed); the model is called only when
the material, the author's role or their note changed since the last digest. A source that cannot be read stops the
post before anything is written, unless an earlier read of it is on file: a post is never silently written without the
material the author asked for.
"""

from __future__ import annotations

import asyncio
import hashlib
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import urlsplit

from sqlalchemy import Engine
from sqlmodel import Session

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.db import Project, utcnow
from inferno_ghostwriter.llm import LLM
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.sources.digest import digest_material
from inferno_ghostwriter.sources.folder import clean_path, read_path
from inferno_ghostwriter.sources.format import format_source_material
from inferno_ghostwriter.sources.github import RepoCloner, parse_repo_url
from inferno_ghostwriter.sources.guard import redact
from inferno_ghostwriter.sources.image import adopt_upload, find_image, read_screenshot
from inferno_ghostwriter.sources.types import MAX_SOURCES, VERBATIM_CHARS, Limits, Material, SourceError
from inferno_ghostwriter.sources.web import WebSourceReader
from inferno_ghostwriter.storage import Storage

if TYPE_CHECKING:
    from inferno_ghostwriter.repos.reader import RepoReaders

KINDS = ("github", "folder", "web", "text", "image")
ROLES = ("auto", "mine", "about", "react")
# What carries over when the author re-sends a source they already added (same thing, so no new read is needed).
CACHED = (
    "label",
    "status",
    "error",
    "warning",
    "summary",
    "files_read",
    "skipped",
    "redacted",
    "fingerprint",
    "digest",
    "verbatim",
    "read_at",
    # A source made from a repository (see repos/): its figures, datasets, history and facts, and where it is kept.
    "snapshot",
    "figure_menu",
    "datasets",
    "history",
    "repo",
)
# A focused repository read (one notebook, say) up to this size goes to the writer whole instead of digested.
REPO_VERBATIM_CHARS = 30_000
MAX_FOCUS = 20


class Reporter(Protocol):
    async def progress(self, fraction: float, message: str) -> None: ...
    async def emit(self, event_type: str, data: Any) -> None: ...
    def add_usage(self, usage: dict[str, int]) -> None: ...


@dataclass
class SourceReaders:
    """The ways a source can be read; tests and demo mode swap in canned ones that never go online."""

    cloner: RepoCloner
    web: WebSourceReader
    # Kept checkouts and public facts for sources made from a repository (``repos``); None = those cannot be read.
    repos: RepoReaders | None = None


@dataclass
class SourceContext:
    engine: Engine
    llm: LLM
    settings: Settings
    readers: SourceReaders
    storage: Storage


# -- adding and validating sources ------------------------------------------------------------------


def _clip(text: str, size: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= size else text[: size - 1].rstrip() + "…"


def derive_label(kind: str, ref: str, text: str) -> str:
    if kind == "github":
        return parse_repo_url(ref).label
    if kind == "web":
        parts = urlsplit(ref)
        return _clip((parts.hostname or ref).removeprefix("www.") + parts.path.rstrip("/"), 80)
    if kind == "folder":
        path = clean_path(ref)
        return path.name or str(path)
    if kind == "text":
        return _clip(text, 50) or "Pasted text"
    return "Screenshot"


def _repo_fields(spec: dict[str, Any]) -> dict[str, Any]:
    """What a source made from a repository adds (``repos.reader``): its style, the paths it is about, the figures the
    author left out and whether to compare it with similar projects. A plain source has none."""
    from inferno_ghostwriter.repos.styles import style_of  # repos imports this package

    style = style_of(str(spec.get("style") or ""))
    if style is None:
        return {}
    focus = [str(p).strip().replace("\\", "/")[:300] for p in spec.get("focus") or [] if str(p).strip()]
    if any(".." in p.split("/") or p.startswith("/") for p in focus):
        raise SourceError("A path the post is about is outside the repository.")
    return {
        "style": style.id,
        "focus": list(dict.fromkeys(focus))[:MAX_FOCUS],
        "figures_off": [str(f)[:300] for f in spec.get("figures_off") or []][:200],
        "compare": bool(spec.get("compare", style.compare)),
    }


def _identity(source: dict[str, Any]) -> tuple[str, str, str, str]:
    return (str(source.get("kind", "")), str(source.get("ref", "")), str(source.get("text", "")), str(source.get("file_id", "")))


def normalize_sources(
    specs: list[dict[str, Any]], existing: list[dict[str, Any]], *, storage: Storage | None, project_id: int
) -> list[dict[str, Any]]:
    """What the author sent as the post's sources, validated and merged with what was already read.

    Raises ``SourceError`` with a message for the author. A source the author re-sends unchanged keeps its digest."""
    if len(specs) > MAX_SOURCES:
        raise SourceError(f"A post can use up to {MAX_SOURCES} sources.")
    before = {str(s.get("id")): s for s in existing}
    out: list[dict[str, Any]] = []
    for spec in specs:
        kind = str(spec.get("kind", ""))
        if kind not in KINDS:
            raise SourceError("That kind of source isn't supported.")
        ref = str(spec.get("ref", "")).strip()
        text = str(spec.get("text", "")).strip()
        file_id = str(spec.get("file_id", "")).strip()
        if kind == "github":
            parse_repo_url(ref)
        elif kind == "web":
            parts = urlsplit(ref)
            if parts.scheme not in ("http", "https") or not parts.netloc:
                raise SourceError("That doesn't look like a web address (it should start with http:// or https://).")
        elif kind == "folder":
            clean_path(ref)
            ref = str(clean_path(ref))
        elif kind == "text":
            ref, file_id = "", ""
            if len(text) < 3:
                raise SourceError("Pasted text can't be empty.")
        elif kind == "image" and (storage is None or not adopt_upload(storage, project_id, file_id)):
            raise SourceError("That screenshot is no longer available. Attach it again.")
        if kind != "text":
            text = ""
        if kind != "image":
            file_id = ""
        role = str(spec.get("role", "auto"))
        repo_fields = _repo_fields(spec) if kind in ("github", "folder") else {}
        item: dict[str, Any] = {
            "id": str(spec.get("id") or "") or uuid.uuid4().hex[:10],
            "kind": kind,
            "ref": ref,
            "text": text,
            "file_id": file_id,
            "role": role if role in ROLES else "auto",
            "note": str(spec.get("note", "")).strip()[:500],
            "label": derive_label(kind, ref, text),
            "status": "pending",
            **repo_fields,
        }
        previous = before.get(item["id"])
        if previous is not None and _identity(previous) == _identity(item):
            item.update({key: previous[key] for key in CACHED if key in previous})
        out.append(item)
    return out


# -- reading ------------------------------------------------------------------------------------------


async def read_material(
    source: dict[str, Any], ctx: SourceContext, brief: str, *, usage: UsageSink | None = None, vision: bool = True
) -> Material:
    """Read one source into text. Raises ``SourceError`` with a message for the author. ``vision`` False is a preview:
    no picture is read and no search is run."""
    kind, limits = source["kind"], Limits.from_settings(ctx.settings)
    if kind in ("github", "folder") and source.get("style"):
        if ctx.readers.repos is None:
            raise SourceError("Reading a repository for a repo post is not set up here.")
        from inferno_ghostwriter.repos.reader import read_repo_source  # repos imports this package

        return await read_repo_source(
            source,
            ctx.readers.repos,
            brief=brief,
            limits=limits,
            llm=ctx.llm if vision else None,
            settings=ctx.settings if vision else None,
            usage=usage,
        )
    if kind == "github":
        return await ctx.readers.cloner.read(source["ref"], brief, limits)
    if kind == "folder":
        return await asyncio.to_thread(read_path, clean_path(source["ref"]), brief, limits)
    if kind == "web":
        return await ctx.readers.web.read(source["ref"], limits)
    if kind == "text":
        text, redacted = redact(str(source["text"]))
        return Material(text=text, title=source.get("label", ""), redacted=redacted)
    path = find_image(ctx.storage, source.get("project_id"), str(source.get("file_id", "")))
    if path is None:
        raise SourceError("The screenshot file is missing. Attach it again.")
    if not vision:
        return Material(text="(a screenshot)", title="Screenshot")
    return await read_screenshot(llm=ctx.llm, settings=ctx.settings, path=path, brief=brief, note=source.get("note", ""), usage=usage)


def _fingerprint(material: Material, source: dict[str, Any]) -> str:
    digest = hashlib.sha256()
    for part in (material.text, source.get("role", ""), source.get("note", "")):
        digest.update(str(part).encode("utf-8"))
        digest.update(b"\0")
    return digest.hexdigest()


def _summary(source: dict[str, Any]) -> str:
    digest = source.get("digest")
    if digest:
        return _clip(str(digest.get("what_it_is", "")), 220)
    return _clip(str(source.get("verbatim", "")), 160)


def outline(sources: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """What the generation view shows for each source."""
    return [
        {
            "id": s.get("id"),
            "kind": s.get("kind"),
            "label": s.get("label"),
            "status": s.get("status"),
            "files": len(s.get("files_read") or []),
            "summary": s.get("summary", ""),
            "error": s.get("error", ""),
            "warning": s.get("warning", ""),
        }
        for s in sources
    ]


async def _prepare_one(source: dict[str, Any], ctx: SourceContext, brief: str, usage: UsageSink | None) -> dict[str, Any]:
    src = dict(source)
    cached = bool(src.get("digest") or src.get("verbatim"))
    try:
        if src["kind"] == "image":
            # A screenshot costs a vision call to read, so it is read again only if the picture or the note changed.
            path = find_image(ctx.storage, src.get("project_id"), str(src.get("file_id", "")))
            if path is None:
                raise SourceError("The screenshot file is missing. Attach it again.")
            key = hashlib.sha256(path.read_bytes() + str(src.get("note", "")).encode() + str(src.get("role", "")).encode()).hexdigest()
            if cached and src.get("fingerprint") == key:
                src.update(status="ready", error="", warning="")
                return src
        material = await read_material(src, ctx, brief, usage=usage)
    except SourceError as exc:
        if cached:
            src.update(status="ready", error="", warning=f"It couldn't be read again ({exc}) so what was read before is used.")
        else:
            src.update(status="error", error=str(exc), warning="")
        return src

    fingerprint = key if src["kind"] == "image" else _fingerprint(material, src)
    src.update({k: v for k, v in material.extras.items() if k != "label"})
    whole = REPO_VERBATIM_CHARS if src.get("style") and src.get("focus") else VERBATIM_CHARS
    if not (cached and src.get("fingerprint") == fingerprint):
        if len(material.text) <= whole:
            src.update(digest=None, verbatim=material.text)
        else:
            digest = await digest_material(
                llm=ctx.llm,
                settings=ctx.settings,
                material=material,
                label=src["label"],
                kind=src["kind"],
                role=src.get("role", "auto"),
                note=src.get("note", ""),
                brief=brief,
                usage=usage,
            )
            src.update(digest=digest.model_dump(), verbatim="")
    if material.title and src["kind"] in ("github", "web"):
        src["label"] = _clip(material.title, 80)
    src.update(
        status="ready",
        error="",
        warning="Some of it was cut to fit." if material.truncated else "",
        fingerprint=fingerprint,
        files_read=material.files_read[:200],
        skipped=material.skipped,
        redacted=material.redacted,
        read_at=datetime.now(UTC).isoformat(),
    )
    src["summary"] = _summary(src)
    return src


async def prepare_sources(*, ctx: SourceContext, project_id: int, reporter: Reporter) -> str:
    """Read and digest the post's sources; returns the ``<source_material>`` block ("" when it has none).

    Saves each source's status and digest on the project. Raises ``SourceError`` when a source cannot be read."""
    with Session(ctx.engine) as session:
        project = session.get(Project, project_id)
        if project is None:
            raise SourceError("Project not found.")
        sources = [{**s, "project_id": project_id} for s in project.sources or []]
        brief = project.prompt
    if not sources:
        return ""

    await reporter.progress(0.01, "Reading your sources")
    await reporter.emit("sources", {"sources": outline([{**s, "status": "pending"} for s in sources])})
    updated = list(await asyncio.gather(*(_prepare_one(s, ctx, brief, reporter.add_usage) for s in sources)))
    stored = [{k: v for k, v in s.items() if k != "project_id"} for s in updated]
    with Session(ctx.engine) as session:
        row = session.get(Project, project_id)
        if row is not None:
            row.sources = stored
            row.updated_at = utcnow()
            session.add(row)
            session.commit()
    await reporter.emit("sources", {"sources": outline(stored)})
    failed = [s for s in stored if s["status"] == "error"]
    if failed:
        details = " ".join(f"{s['label']}: {s['error']}" for s in failed)
        raise SourceError(f"Couldn't read {'a source' if len(failed) == 1 else 'some sources'}, so nothing was written. {details}")
    return format_source_material(stored)


async def preview_source(spec: dict[str, Any], ctx: SourceContext, brief: str = "") -> dict[str, Any]:
    """What reading this source would take in, with no model call: the files, what is skipped, how much text."""
    kind = str(spec.get("kind", ""))
    item = normalize_sources([spec], [], storage=ctx.storage, project_id=0)[0] if kind != "image" else {**spec}
    if kind == "image":
        if find_image(ctx.storage, None, str(spec.get("file_id", ""))) is None:
            raise SourceError("That screenshot is no longer available. Attach it again.")
        return {
            "kind": "image",
            "label": "Screenshot",
            "title": "",
            "files_read": [],
            "skipped": {},
            "redacted": 0,
            "characters": 0,
            "truncated": False,
        }
    material = await read_material(item, ctx, brief, vision=False)
    return {
        "kind": kind,
        "label": _clip(material.title, 80) or item["label"],
        "title": material.title,
        "files_read": material.files_read[:200],
        "skipped": material.skipped,
        "redacted": material.redacted,
        "characters": len(material.text),
        "truncated": material.truncated,
    }
