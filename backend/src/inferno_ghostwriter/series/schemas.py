"""What Claude returns for a series: the outline (with its bible), one part's digest, and the next part."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SeriesTerm(BaseModel):
    term: str = Field(description="A word or phrase the series uses with one fixed meaning.")
    meaning: str = Field(description="What it means in this series, in one short sentence.")


class SeriesJoke(BaseModel):
    joke: str = Field(description="The running joke or recurring bit, in a sentence.")
    introduce_in: int = Field(description="The part number (1 = first) that sets it up.")
    callbacks_in: list[int] = Field(default_factory=list, description="Part numbers that bring it back with a twist.")


class TemplateSection(BaseModel):
    heading: str = Field(description="The section's working heading (parts may reword it around their subject).")
    role: str = Field(description="What the section does for the reader, in one short sentence.")


class SeriesBible(BaseModel):
    """What every part shares, so parts written at the same time still read as one series."""

    journey: str = Field(description="Where the reader starts and where the last part leaves them, in two sentences.")
    shared_terms: list[SeriesTerm] = Field(default_factory=list, description="Up to 8 terms every part uses the same way.")
    running_jokes: list[SeriesJoke] = Field(default_factory=list, description="0-3 running jokes or recurring bits.")
    conventions: list[str] = Field(
        default_factory=list,
        description="Up to 6 habits every part keeps: a recurring dataset or example, how parts open or close, a sign-off.",
    )
    recurring_structure: list[TemplateSection] = Field(
        default_factory=list,
        description="The sections every part has, in order. Required for a recurring series; empty otherwise unless useful.",
    )


Education = Literal["beginner", "intermediate", "expert"]


class OutlinePart(BaseModel):
    title: str = Field(description="The part's working title, in the author's title style.")
    level: str = Field(default="", description="A level label for a progression (101, 102, 201); empty for other kinds.")
    subject: str = Field(default="", description="For a recurring series: this part's subject (the package, tool, case).")
    brief: str = Field(description="2-4 sentences: what this part teaches or argues and the reader it is for.")
    covers: list[str] = Field(description="3-6 specific things only this part covers.")
    avoids: list[str] = Field(
        default_factory=list,
        description="Topics this part must leave alone, each naming the part that owns it, e.g. 'Color scales (part 3)'.",
    )
    key_concepts: list[str] = Field(default_factory=list, description="1-3 ideas the reader should leave this part with.")
    callbacks: list[str] = Field(
        default_factory=list,
        description="Things this part brings back from earlier parts on purpose, each naming the part, e.g. 'the "
        "spaghetti chart from part 1, now fixed'.",
    )
    setups: list[str] = Field(default_factory=list, description="Things this part plants for a later part, naming the part.")
    examples: list[str] = Field(
        default_factory=list,
        description="Examples, datasets or stories reserved for this part, so no other part uses them.",
    )
    article_type: str = Field("auto", description="One id from the article types list, or 'auto'.")
    education: Education | None = Field(None, description="The part's education level; set it for a progression.")
    focus: list[str] = Field(
        default_factory=list,
        description="Only when a repository map is given: 1-4 of its paths this part is written from; empty otherwise.",
    )


class SeriesOutline(BaseModel):
    title: str = Field(description="The series title, short and specific, in the author's title style.")
    description: str = Field(description="The arc in 2-3 sentences: what the series does for the reader, part by part.")
    bible: SeriesBible
    parts: list[OutlinePart]


class PartDigest(BaseModel):
    """What a later part needs to know about one written part (so it builds on it and never repeats it)."""

    summary: str = Field(description="What the post does, in two or three sentences.")
    taught: list[str] = Field(description="The concepts, techniques and claims it teaches or argues, each specific.")
    key_terms: list[str] = Field(default_factory=list, description="Terms it defines or coins, each with its meaning.")
    examples: list[str] = Field(default_factory=list, description="The examples, datasets, code and stories it uses.")
    running_jokes: list[str] = Field(default_factory=list, description="Jokes, bits and callbacks it sets up or uses.")
    quotes: list[str] = Field(
        default_factory=list,
        description="Up to 5 quotations and memorable lines, copied exactly from the post, that a later part must not reuse.",
    )
    promises: list[str] = Field(
        default_factory=list,
        description="What it says a later part will cover, or questions it leaves open for later.",
    )


class NextPart(OutlinePart):
    why: str = Field(description="One sentence: why this is the right next part for the series so far.")
