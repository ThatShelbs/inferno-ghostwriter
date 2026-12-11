"""Shared types for reading the material a post is about."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from inferno_ghostwriter.config import Settings

MAX_SOURCES = 6
# A source this short (a tweet, a pasted note) is handed to the writer as it is; longer ones are digested first.
VERBATIM_CHARS = 8000


class SourceError(Exception):
    """A source could not be read; the message is shown to the author."""


@dataclass(frozen=True)
class Limits:
    max_files: int = 60
    max_chars: int = 60_000
    max_file_chars: int = 12_000

    @classmethod
    def from_settings(cls, settings: Settings) -> Limits:
        return cls(settings.source_max_files, settings.source_max_chars, settings.source_max_file_chars)


@dataclass
class Material:
    """What was read from one source: text for the digest, and exactly which files it came from."""

    text: str
    title: str = ""
    files_read: list[str] = field(default_factory=list)
    skipped: dict[str, int] = field(default_factory=dict)
    # Values that looked like keys or tokens and were blanked before anything left this computer.
    redacted: int = 0
    truncated: bool = False
    # What a repository read adds besides text (see ``repos.reader``): its figures, datasets and facts.
    extras: dict[str, Any] = field(default_factory=dict)
