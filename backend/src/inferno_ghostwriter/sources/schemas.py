"""Structured outputs of reading a source."""

from __future__ import annotations

from pydantic import BaseModel, Field


class CodeSnippet(BaseModel):
    file: str = Field(description="The file (or notebook cell) the snippet comes from.")
    why: str = Field(description="Why a post about this source would show it.")
    code: str = Field(description="The code exactly as it appears in the source, character for character.")


class SourceDigest(BaseModel):
    """What a writer needs from a repo, folder, article or page: accurate, specific and quotable."""

    what_it_is: str = Field(description="What this is and what it is for, in two or three plain sentences.")
    how_it_works: str = Field(default="", description="How it works or is organized: the moving parts and how they fit.")
    key_points: list[str] = Field(description="The specific facts, features, steps, numbers and decisions worth writing about.")
    code_snippets: list[CodeSnippet] = Field(default_factory=list, description="Up to six short, telling pieces of real code.")
    quotes: list[str] = Field(default_factory=list, description="Up to five short lines worth quoting, copied exactly.")
    caveats: list[str] = Field(default_factory=list, description="Limits, rough edges or things the source does not say or do.")
    angles: list[str] = Field(default_factory=list, description="Up to four different stories a post could tell with this material.")


class ScreenshotReading(BaseModel):
    """A screenshot (a post, an article, a chart, a screen) read into text."""

    transcript: str = Field(description="Every word visible in the picture that matters, transcribed exactly, in reading order.")
    author: str = Field(default="", description="Who wrote or posted it (name and handle), if shown.")
    what_it_shows: str = Field(description="What the picture is: a post, a chart, a page, a chat, and the context it appears in.")
    details: list[str] = Field(default_factory=list, description="Numbers, reactions, dates or visual details worth knowing.")
