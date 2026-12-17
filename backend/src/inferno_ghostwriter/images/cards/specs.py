"""What Claude picks for a code, terminal or prompt card: lines copied from the post, a few highlights and callouts.

A card never invents content: every line it shows is one of the post's own (``cards/check.py`` proves it before the
card is drawn). Claude chooses which block, which lines and what to point at; code owns the window, the type, the
syntax colours (from the post's scheme) and where every callout sits (``cards/render.py``).
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

CardKind = Literal["code", "terminal", "prompt"]
Role = Literal["system", "user", "assistant"]

MAX_LINES = 24
MIN_LINES = 3
MAX_HIGHLIGHTS = 4
MAX_CALLOUTS = 3
MAX_CALLOUT_WORDS = 8
MAX_PHRASES = 4
ELISION = ("...", "…")
"""A line that is only one of these stands for lines left out (drawn as a quiet gap marker, never checked)."""


def is_elision(line: str) -> bool:
    return line.strip() in ELISION


class CardCallout(BaseModel):
    line: int = Field(
        description="1-based index of the line it points at (for a prompt card: of the block). Must be a line shown on the card."
    )
    text: str = Field(description="The note, at most 8 words, in the author's words (a reason, not a restatement of the code).")
    phrase: str = Field("", description="Optional: the exact words on that line the note is about; the leader ends there.")


class PromptBlock(BaseModel):
    role: Role = Field(description="system, user or assistant: who says this part of the prompt.")
    text: str = Field(description="The words, copied from the post (line breaks kept). '...' may stand for a cut.")


class CardSpec(BaseModel):
    card: CardKind = Field(
        "code",
        description="code: a source file in an editor window. terminal: a shell session ($ commands and their output). "
        "prompt: an LLM prompt (system / user / assistant parts).",
    )
    title: str = Field(
        "",
        description="The window title: a file name for code ('train.py'), the shell for a terminal ('zsh'), what the "
        "prompt is for a prompt card ('System prompt').",
    )
    language: str = Field("", description="The code's language as a fence would name it: python, sql, bash, yaml, json...")
    lines: list[str] = Field(
        default_factory=list,
        description="The exact lines shown (3-24), copied character for character from one of the post's code blocks, in "
        "order. A single line '...' may stand for lines left out. Empty for a prompt card that uses blocks.",
    )
    highlights: list[int] = Field(
        default_factory=list,
        description="Up to 4 1-based indexes into lines (a prompt card: into blocks) of the lines the reader should see first.",
    )
    callouts: list[CardCallout] = Field(default_factory=list, description="Up to 3 short teaching notes, each pointing at one line.")
    blocks: list[PromptBlock] = Field(
        default_factory=list, description="For a prompt card: the prompt's parts in order (instead of lines)."
    )
    phrases: list[str] = Field(
        default_factory=list, description="For a prompt card: up to 4 exact phrases from the prompt to mark (the words doing the work)."
    )
    alt: str = Field("", description="Alt text: what the card shows, in one sentence.")

    @field_validator("lines", mode="before")
    @classmethod
    def _clip_lines(cls, value: Any) -> Any:
        if isinstance(value, list):
            out = [str(v).replace("\r", "").replace("\t", "    ") for v in value]
            return out[:MAX_LINES]
        return value

    @field_validator("highlights", mode="before")
    @classmethod
    def _clip_highlights(cls, value: Any) -> Any:
        if isinstance(value, list):
            seen: list[Any] = []
            for v in value:
                if v not in seen:
                    seen.append(v)
            return seen[:MAX_HIGHLIGHTS]
        return value

    @field_validator("callouts", mode="before")
    @classmethod
    def _clip_callouts(cls, value: Any) -> Any:
        return value[:MAX_CALLOUTS] if isinstance(value, list) else value

    @field_validator("phrases", mode="before")
    @classmethod
    def _clip_phrases(cls, value: Any) -> Any:
        return [p for p in value if str(p).strip()][:MAX_PHRASES] if isinstance(value, list) else value

    def prompt_blocks(self) -> list[PromptBlock]:
        """A prompt card's parts: its blocks, or its lines as one part (system when the title says so)."""
        if self.blocks:
            return self.blocks
        if not self.lines:
            return []
        role: Role = "system" if "system" in self.title.lower() else "user"
        return [PromptBlock(role=role, text="\n".join(self.lines))]

    def count(self) -> int:
        """How many things a highlight or callout index may point at: lines, or a prompt card's blocks."""
        return len(self.prompt_blocks()) if self.card == "prompt" else len(self.lines)


class CardDesign(BaseModel):
    """One body image drawn as a code, terminal or prompt card (code draws it from the post's own lines)."""

    card: CardSpec
    caption: str = Field(description="Caption in the author's style, without the credit.")
    block: int = Field(0, description="The index of the listed code block the card copies (0 when it copies a prompt from the prose).")
