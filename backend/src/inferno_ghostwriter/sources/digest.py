"""Condense one source into a digest the writer can build on (one model call; short sources skip it)."""

from __future__ import annotations

import re

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.llm import LLM, SystemBlock
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.prompts import raw, render
from inferno_ghostwriter.sources.schemas import SourceDigest
from inferno_ghostwriter.sources.types import Material

ROLE_NOTES = {
    "mine": "The author built or wrote this themselves.",
    "about": "The author is writing about this (it is not theirs) and wants to explain it well.",
    "react": "The author is reacting to this and wants to respond to it.",
    "auto": "",
}


def _squash(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def verified(digest: SourceDigest, material: str) -> SourceDigest:
    """Drop code snippets and quotes that are not really in the source: a post must never print code the source lacks."""
    haystack = _squash(material)
    snippets = [s for s in digest.code_snippets if _squash(s.code) and _squash(s.code) in haystack]
    quotes = [q for q in digest.quotes if _squash(q).strip("\"'“”") and _squash(q).strip("\"'“”") in haystack]
    return digest.model_copy(update={"code_snippets": snippets[:6], "quotes": quotes[:5]})


async def digest_material(
    *,
    llm: LLM,
    settings: Settings,
    material: Material,
    label: str,
    kind: str,
    role: str,
    note: str,
    brief: str,
    usage: UsageSink | None = None,
) -> SourceDigest:
    result = await llm.structured(
        task="source digest",
        system=[SystemBlock(raw("source_system"))],
        prompt=render(
            "source_digest",
            brief=brief,
            label=label,
            kind=kind,
            role_note=ROLE_NOTES.get(role, ""),
            note=f"The author says: {note}" if note else "",
            material=material.text,
        ),
        schema=SourceDigest,
        effort=settings.effort_sources,
        max_tokens=8000,
        usage=usage,
    )
    return verified(result, material.text)
