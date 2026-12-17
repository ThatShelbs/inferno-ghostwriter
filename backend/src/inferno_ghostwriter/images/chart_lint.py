"""A free check of a drawn Vega-Lite chart: does a line run through one of its own labels?

Vega-Lite places a ``text`` mark where the spec says and cannot move it out of a line's way, so a value label at a
point, a callout or a legend can end up crossed by a line. Authors asked for exactly this to be cleaned up ("no
collisions", "the labels on the line"), and 4 of 27 of one author's freehand charts had it (LOOP.md, round 8). The
check reads the chart's scenegraph (``vl_convert.vegalite_to_scenegraph``, no model call): every text mark's box, from
its position, offset, alignment, baseline and font size (width estimated at 0.56 em per character), against every
segment of every line mark, in the same coordinates. It errs toward missing a crossing (layered groups it cannot place
are skipped), never toward inventing one.
"""

from __future__ import annotations

import itertools
import json
import logging
from typing import Any

import vl_convert as vlc

log = logging.getLogger(__name__)

Box = tuple[str, float, float, float, float]
Segment = tuple[tuple[float, float], tuple[float, float]]
# Box sides are pulled in this much, so a line that only grazes a label's edge does not count.
INSET = 1.0
CHAR_EM = 0.56
SAMPLES = 20


def _collect(node: Any, ox: float, oy: float, texts: list[Box], lines: list[Segment]) -> None:
    if isinstance(node, list):
        for item in node:
            _collect(item, ox, oy, texts, lines)
        return
    if not isinstance(node, dict):
        return
    marktype, role = node.get("marktype"), str(node.get("role", ""))
    if marktype == "group":
        for item in node.get("items", []):
            if isinstance(item, dict):
                _collect(item.get("items", []), ox + float(item.get("x") or 0), oy + float(item.get("y") or 0), texts, lines)
        return
    if marktype == "text" and role == "mark":
        for item in node.get("items", []):
            text = str(item.get("text") or "")
            if not text or item.get("x") is None or item.get("y") is None or item.get("angle"):
                continue
            size = float(item.get("fontSize") or 11)
            width = len(text) * size * CHAR_EM
            x = ox + float(item["x"]) + float(item.get("dx") or 0)
            y = oy + float(item["y"]) + float(item.get("dy") or 0)
            align, baseline = item.get("align") or "left", item.get("baseline") or "alphabetic"
            x0 = x - width if align == "right" else x - width / 2 if align == "center" else x
            y0 = y - size if baseline in ("bottom", "alphabetic") else y - size / 2 if baseline == "middle" else y
            texts.append((text, x0 + INSET, y0 + INSET, x0 + width - INSET, y0 + size - INSET))
        return
    if marktype == "line" and role == "mark":
        points = [
            (ox + float(i["x"]), oy + float(i["y"]))
            for i in node.get("items", [])
            if isinstance(i, dict) and i.get("x") is not None and i.get("y") is not None
        ]
        lines.extend(itertools.pairwise(points))
        return
    for key in ("root", "scenegraph", "items"):
        if key in node:
            _collect(node[key], ox, oy, texts, lines)


def _crosses(segment: Segment, box: Box) -> bool:
    (px, py), (qx, qy) = segment
    _, x0, y0, x1, y1 = box
    for step in range(SAMPLES + 1):
        t = step / SAMPLES
        x, y = px + (qx - px) * t, py + (qy - py) * t
        if x0 < x < x1 and y0 < y < y1:
            return True
    return False


def crossed_labels(spec: dict[str, Any]) -> list[str]:
    """The labels a line runs through, in the chart as drawn ([] when none, or when the scenegraph cannot be read)."""
    try:
        graph = vlc.vegalite_to_scenegraph(spec)
    except Exception as exc:  # noqa: BLE001 - a check that cannot run must never stop a chart from being drawn
        log.info("Chart scenegraph unavailable: %s", exc)
        return []
    if isinstance(graph, str):
        graph = json.loads(graph)
    texts: list[Box] = []
    lines: list[Segment] = []
    _collect(graph, 0.0, 0.0, texts, lines)
    if not lines:
        return []
    return list(dict.fromkeys(box[0] for box in texts if any(_crosses(seg, box) for seg in lines)))


def problems(spec: dict[str, Any]) -> list[str]:
    """One problem line per crossed label, worded for a targeted repair of the spec."""
    crossed = crossed_labels(spec)
    if not crossed:
        return []
    quoted = ", ".join(f'"{label}"' for label in crossed[:6])
    return [
        f"A line runs through these labels: {quoted}. Move each label off every line (offset it with dx/dy, put a "
        "line's label once at its end, or drop a label the reader does not need); keep the data and the rest as it is."
    ]
