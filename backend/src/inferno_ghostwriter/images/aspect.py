"""The shape an author may choose for one in-body image (Redraw options -> Shape).

Only in-body images take a shape: Claude SVG and Vega-Lite designs are asked for that canvas, and a GPT painting is
asked for the closest of the three shapes GPT paints (``raster.aspect``). The opening image and the closing meme are
laid out by code at fixed sizes, and a hands-on chart is whatever its code draws, so they keep their own shape. A
code-drawn diagram template has a fixed layout too: with a shape other than 16:9 the diagram is drawn freehand instead.
"""

from __future__ import annotations

import json
from typing import Any

# The canvas (width, height) each shape is designed on.
ASPECTS: dict[str, tuple[int, int]] = {
    "16:9": (1600, 900),
    "3:2": (1500, 1000),
    "1:1": (1200, 1200),
    "4:5": (1200, 1500),
}
DEFAULT = "16:9"
# The kinds whose shape the author may choose.
SHAPED_KINDS = ("illustration", "diagram", "chart", "screenshot", "icon")
# Vega-Lite's own width for a single chart view; the height follows the shape.
_CHART_WIDTH = 640
_MULTI_VIEW = ("facet", "concat", "hconcat", "vconcat", "repeat")


def canvas(aspect: str) -> tuple[int, int] | None:
    """The canvas for a chosen shape, or None when none was chosen (the kind's own shape)."""
    return ASPECTS.get(aspect)


def accepts(kind: str, freeform: bool = False) -> bool:
    """Whether the author may choose this kind's shape. Freeform lifts the opening image's 16:9 lock (a drawn opener
    then takes the shape; a code-laid-out one keeps its own)."""
    return kind in SHAPED_KINDS or (freeform and kind == "hero")


def instruction(aspect: str, kind: str) -> str:
    """The line a design prompt gets for a chosen shape ("" when none was chosen)."""
    size = canvas(aspect)
    if size is None:
        return ""
    width, height = size
    if kind == "chart":
        return (
            f"\nShape: the author chose a {aspect} chart. Set the top-level Vega-Lite `width` to {_CHART_WIDTH} and "
            f"`height` to {round(_CHART_WIDTH * height / width)}.\n"
        )
    return f'\nShape: the author chose {aspect}. Use exactly viewBox="0 0 {width} {height}" and compose for that shape.\n'


def fit_chart(vega_lite_json: str, aspect: str) -> str:
    """Make a single-view chart the chosen shape (a faceted or combined chart keeps the sizes it was given)."""
    size = canvas(aspect)
    if size is None:
        return vega_lite_json
    try:
        spec: Any = json.loads(vega_lite_json)
    except json.JSONDecodeError:
        return vega_lite_json
    if not isinstance(spec, dict) or any(key in spec for key in _MULTI_VIEW):
        return vega_lite_json
    width, height = size
    spec["width"], spec["height"] = _CHART_WIDTH, round(_CHART_WIDTH * height / width)
    return json.dumps(spec)
