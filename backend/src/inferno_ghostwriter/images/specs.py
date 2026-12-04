"""Structured outputs Claude returns when designing each image."""

from __future__ import annotations

from pydantic import BaseModel, Field


class SvgSpec(BaseModel):
    svg: str = Field(description="A complete, self-contained <svg> document with a viewBox.")
    alt: str = Field(description="Alt text describing the image for screen readers.")
    caption: str = Field(description="Caption in the author's style, without the credit.")


class SvgMemeSpec(SvgSpec):
    top_text: str = Field(description="Short top caption (or empty).")
    bottom_text: str = Field(description="Punchline bottom caption.")


class ChartSpec(BaseModel):
    vega_lite_json: str = Field(description="A complete Vega-Lite v5 spec as a JSON string with inline data values.")
    alt: str
    caption: str
    data_is_illustrative: bool = Field(description="True when the values are illustrative rather than real data.")


class ImageDescription(BaseModel):
    """What the author's own picture shows, read from the picture (so the post's text can follow the change)."""

    shows: str = Field(
        description="Two or three plain sentences on what the picture shows: its kind (chart, diagram, screenshot, photo, meme), "
        "its subject, and every label, number or word in it that a sentence of the post could refer to."
    )
    alt: str = Field(description="Alt text for screen readers: one sentence describing the picture.")


class HandsOnFix(BaseModel):
    """A corrected version of a post's example code (it failed to run, or the author asked for a change)."""

    code: str = Field(description="The complete corrected Python script: the whole block, not a diff. No Markdown fences.")
    what_changed: str = Field(description="One plain sentence on what you changed and why.")
