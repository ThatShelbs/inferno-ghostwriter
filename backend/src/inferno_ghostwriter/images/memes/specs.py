"""Structured outputs for the meme room: the pitches (ideas) and a built meme."""

from __future__ import annotations

from pydantic import BaseModel, Field

from inferno_ghostwriter.images.medium import ART_DIRECTION


class MemeText(BaseModel):
    slot: str = Field(description="Text slot name from the format spec.")
    text: str = Field(description="The words for this slot (empty to leave an optional slot blank).")
    speaker: str = Field(description="Comics only: who says it, 'left', 'right' or 'center'. Empty otherwise.")


class ConceptScores(BaseModel):
    relevance: int = Field(description="Tied to a specific idea, moment or term in this post. 1-5.")
    recognizability: int = Field(description="Reads as the format instantly, in under 5 seconds. 1-5.")
    surprise: int = Field(description="The twist is unexpected yet obviously true. 1-5.")
    clarity: int = Field(description="Gets the joke without reading the post twice. 1-5.")
    voice_fit: int = Field(description="Sounds like the author's own sense of humor. 1-5.")
    standalone: int = Field(description="Still funny shared on its own, without the article. 1-5.")


class MemeDatum(BaseModel):
    label: str = Field(description="Category, slice or x value.")
    value: float
    series: str = Field(description="Series name for multi-series charts; empty otherwise.")


class MemeConcept(BaseModel):
    format: str = Field(description="A format id from the menu.")
    premise: str = Field(description="The joke in one sentence.")
    callback: str = Field(description="The moment, term or running gag in the post this pays off.")
    texts: list[MemeText] = Field(description="Final words for every text slot of the format.")
    data: list[MemeDatum] = Field(description="Chart data, only for formats whose menu entry asks for it; empty list otherwise.")
    caption: str = Field(description="A short caption to sit under the image, in the author's style. Never repeats the meme's words.")
    anchor: str = Field(
        default="",
        description="The exact words (5-15, copied verbatim) from the post this joke riffs on, so it serves a real moment.",
    )
    staging: list[str] = Field(
        default_factory=list,
        description=(
            "Comic formats only: one line per panel, in order: wide shot or close-up, who is in it and where they stand, "
            "each one's pose and face. The same characters in every panel. Empty list otherwise."
        ),
    )
    remix: str = Field(
        default="",
        description=(
            "Famous formats only: the ONE change from the original that ties it to this post (the setting themed to the "
            "post, one prop swapped, a costume detail), within the format's remix rules; '' to play it exactly as the "
            "original. Never who looks where, the panel order or the emotional arc."
        ),
    )
    art_direction: str = Field(default="", description=ART_DIRECTION)
    scores: ConceptScores


class MemeIdeas(BaseModel):
    angles: list[str] = Field(
        default_factory=list, description="About 12 one-line raw comedy angles found in the post, written before the concepts."
    )
    concepts: list[MemeConcept] = Field(description="Distinct concepts (as many as asked), at least three format families.")
    chosen: int = Field(description="Index of the strongest concept.")
    why: str = Field(description="One sentence on why the chosen concept wins.")


class MemeBuild(BaseModel):
    """A meme's final content. Builds stored before code stopped drawing characters carry more (a cast, art regions);
    those fields are ignored."""

    texts: list[MemeText] = Field(description="Final words for every text slot.")
    data: list[MemeDatum] = Field(default_factory=list, description="Chart data for chart formats; empty list otherwise.")
    alt: str = Field(description="Alt text: what the image shows, including every word in it.")
    caption: str = Field(description="Caption in the author's style, without the credit.")
    staging: list[str] = Field(default_factory=list, description="Comic formats: how each panel is staged; empty list otherwise.")
