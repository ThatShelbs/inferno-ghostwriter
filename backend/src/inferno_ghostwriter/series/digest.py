"""One part's digest: what a later part must know so it builds on it and never repeats it.

One low-effort call per text version, cached on ``Project.series_digest`` with the sha256 of the markdown it was read
from (like ``sources/digest``), so an unchanged part is never read twice and an edited one is read again."""

from __future__ import annotations

import hashlib
import re
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.db import Project
from inferno_ghostwriter.llm import LLM, SystemBlock
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.prompts import raw, render
from inferno_ghostwriter.series.schemas import PartDigest

# The part is read whole up to this many characters (a 3,000-word post is about 18,000).
DIGEST_CHARS = 40_000
PLACEHOLDER = re.compile(r"\{\{image:[^}]*\}\}")


def text_hash(markdown: str) -> str:
    return hashlib.sha256(markdown.encode("utf-8")).hexdigest()


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().strip("\"'“”").strip()


def verified(digest: PartDigest, markdown: str) -> PartDigest:
    """Drop quotes that are not really in the post: a later part is told never to reuse them, word for word."""
    haystack = _squash(markdown)
    quotes = [q for q in digest.quotes if (s := _squash(q)) and s in haystack]
    return digest.model_copy(update={"quotes": quotes[:5]})


def is_written(project: Project) -> bool:
    """A part counts as written once its post is finished (a part still being written has half a draft on file)."""
    return project.status == "ready" and bool(project.markdown.strip())


def cached(project: Project) -> dict[str, Any] | None:
    """The stored digest when it was read from the post's current text, else None."""
    digest = project.series_digest or {}
    if digest and digest.get("hash") == text_hash(project.markdown):
        return digest
    return None


async def digest_part(*, llm: LLM, settings: Settings, title: str, markdown: str, usage: UsageSink | None = None) -> PartDigest:
    text = PLACEHOLDER.sub("", markdown)
    if len(text) > DIGEST_CHARS:
        text = text[:DIGEST_CHARS].rstrip() + "\n\n[... the rest of the post is omitted ...]"
    result = await llm.structured(
        task="series digest",
        system=[SystemBlock(raw("series_system"))],
        prompt=render("series_digest", title=title, markdown=text),
        schema=PartDigest,
        effort=settings.effort_series_digest,
        max_tokens=8000,
        usage=usage,
    )
    return verified(result, markdown)


async def ensure_digest(
    engine: Engine, llm: LLM, settings: Settings, project_id: int, *, usage: UsageSink | None = None
) -> dict[str, Any] | None:
    """The part's digest, read (and stored) only when its text changed since the last one. None for an unwritten part."""
    with Session(engine) as session:
        project = session.get(Project, project_id)
        if project is None or not is_written(project):
            return None
        if (digest := cached(project)) is not None:
            return digest
        title, markdown = project.title, project.markdown
    result = await digest_part(llm=llm, settings=settings, title=title, markdown=markdown, usage=usage)
    stored = {"hash": text_hash(markdown), **result.model_dump()}
    with Session(engine) as session:
        project = session.get(Project, project_id)
        # Saved only when the text is still the one that was read (the author may have edited it meanwhile).
        if project is not None and project.markdown == markdown:
            project.series_digest = stored
            session.add(project)
            session.commit()
    return stored
