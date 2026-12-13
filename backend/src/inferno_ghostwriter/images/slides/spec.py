"""What Claude lays out for an image designed as one presentation slide: a handful of elements on a fixed canvas.

Claude places every element the way it would on a slide (a box at x, y, w, h in canvas pixels, top-left origin) and
writes the words; code owns color (the post's scheme, by role), type (the bundled fonts, every string fitted to its
box), icons (``slides/icons.py``) and arrowheads. The same spec is drawn as the PNG (``slides/render.py``) and built
as an editable PowerPoint file (``slides/deck.py``), and the free slop check (``slides/slop.py``) reads it before
anything is judged.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from inferno_ghostwriter.images.aspect import ASPECTS

Canvas = Literal["16:9", "3:2", "1:1", "4:5", "banner"]
# Canvas sizes in pixels: the in-body shapes (``images/aspect.py``) plus a short banner for a row of icons.
CANVASES: dict[str, tuple[int, int]] = {**ASPECTS, "banner": (1600, 600)}

ElementType = Literal["text", "shape", "icon", "connector", "bar"]
Role = Literal["headline", "number", "label", "body", "note"]
ShapeKind = Literal["rect", "rounded", "pill", "circle", "ring", "chevron", "divider"]
Fill = Literal["accent", "soft", "outline", "muted", "none"]
Align = Literal["auto", "left", "center", "right"]


class SlideElement(BaseModel):
    id: str = Field(description="A short unique id ('s1', 'kpi', 'step2'); connectors name elements by it.")
    type: ElementType = Field(
        description="text: words alone. shape: a box, pill, circle, ring, chevron or divider line (may hold a few words). "
        "icon: one icon from the icon list. connector: a straight line or arrow between two elements. bar: a horizontal "
        "bar of a value (a track with its fill)."
    )
    x: float = Field(0, description="Left edge in canvas pixels (ignored for a connector).")
    y: float = Field(0, description="Top edge in canvas pixels (ignored for a connector).")
    w: float = Field(0, description="Width in canvas pixels (ignored for a connector).")
    h: float = Field(0, description="Height in canvas pixels (ignored for a connector).")
    text: str = Field(
        "",
        description="The words: a text element's text, a shape's label, a connector's 1-3 word label, a bar's value "
        "label ('42%'). Empty for none. Never a footer, page number, source line or logo.",
    )
    role: Role = Field(
        "label",
        description="How the words are set: headline (one per slide at most, an assertion, not a topic), number (a "
        "big figure), label (1-5 words, bold), body (one short sentence), note (a small aside).",
    )
    shape: ShapeKind = Field("rounded", description="For a shape: rect, rounded, pill, circle, ring, chevron or divider.")
    fill: Fill = Field(
        "soft",
        description="For a shape: accent (the strong color: the one thing to see), soft (a pale tint), outline (a card "
        "with a hairline), muted (neutral, set aside), none (invisible: only its words show).",
    )
    icon: str = Field("", description="For an icon: its name from the icon list.")
    start: str = Field("", description="For a connector: the id of the element it starts at.")
    end: str = Field("", description="For a connector: the id of the element it points to.")
    arrow: Literal["end", "both", "none"] = Field("end", description="For a connector: arrowheads.")
    dashed: bool = Field(False, description="For a connector: dashed (optional, planned, weak).")
    value: float | None = Field(None, description="For a bar: its value.")
    max: float | None = Field(None, description="For a bar: the value of a full track; empty = the largest bar on the slide.")
    align: Align = Field("auto", description="Text alignment: auto is centered in a shape and left-aligned elsewhere.")
    focus: bool = Field(False, description="True for the one element the reader should see first (drawn in the strong color).")


class SlideSpec(BaseModel):
    canvas: Canvas = Field("16:9", description="The slide's shape: 16:9 (1600x900), 3:2, 1:1, 4:5, or banner (1600x600, a row of icons).")
    elements: list[SlideElement] = Field(max_length=40, description="Everything on the slide, back to front.")
    data_is_illustrative: bool = Field(
        False, description="True when bars or numbers are made up to show the idea (not numbers the post gives)."
    )
    alt: str = Field("", description="Alt text: what the slide shows, in one sentence.")


class SlideDesign(BaseModel):
    """One body image designed as a slide (code draws it and builds the PowerPoint file)."""

    slide: SlideSpec
    caption: str = Field(description="Caption in the author's style, without the credit.")


def size_of(spec: SlideSpec) -> tuple[int, int]:
    return CANVASES.get(spec.canvas, CANVASES["16:9"])
