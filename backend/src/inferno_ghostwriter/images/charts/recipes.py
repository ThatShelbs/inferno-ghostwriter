"""Chart recipes: twelve editorial chart forms Claude fills with rows, built by code into polished Vega-Lite.

A recipe is a shortcut, not a cage: when a chart idea is exactly one of these forms, Claude fills a small
``ChartRecipe`` and :func:`build` writes the Vega-Lite spec, with the geometry precomputed in Python (stack offsets,
waterfall steps, waffle cells, label positions that never collide) instead of fragile Vega transforms. The result is
plain Vega-Lite with inline ``data.values`` (the original label / series / value / note columns first, so a CSV of
them reads well) and the fill in ``usermeta.recipe``, so every path that handles a Vega-Lite chart keeps working and
:func:`rebuild` can draw it again in other colors or another shape with no model call.
"""

from __future__ import annotations

import itertools
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import vl_convert as vlc

from inferno_ghostwriter.images.base import ImageProviderError
from inferno_ghostwriter.images.charts.specs import ChartRecipe
from inferno_ghostwriter.images.charts.style import (
    LABEL,
    NOTE,
    SMALL,
    VALUE,
    Frame,
    Look,
    Title,
    assemble,
    band_axis,
    band_padding,
    base_row,
    fit_domain,
    fmt,
    frame,
    in_list,
    js,
    label_expr,
    label_lines,
    norm,
    register_fonts,
    text_mark,
    text_width,
    title_block,
    value_axis,
    value_ticks,
    widest,
    wrap,
)
from inferno_ghostwriter.images.opening.charts import nice_ticks, spread
from inferno_ghostwriter.images.palettes import Scheme, mix, sample

DEFAULT_CANVAS = (1600, 900)
POINT_PAD = 0.12  # a line chart's x padding, in steps

Builder = Callable[[ChartRecipe, Look, Frame, tuple[int, int]], dict[str, Any]]


@dataclass(frozen=True)
class Recipe:
    id: str
    name: str
    use_when: str
    shape: str  # how label / series / value are used
    builder: Builder

    def build(self, fill: ChartRecipe, scheme: Scheme, width: int = DEFAULT_CANVAS[0], height: int = DEFAULT_CANVAS[1]) -> dict[str, Any]:
        return build(fill.model_copy(update={"recipe": self.id}), scheme, width, height)

    def line(self) -> str:
        return f"- `{self.id}` ({self.name}): {self.use_when} Data: {self.shape}"


# -- reading the fill ---------------------------------------------------------------------------------------------------


def _labels(fill: ChartRecipe) -> list[str]:
    return list(dict.fromkeys(d.label.strip() for d in fill.data if d.label.strip()))


def _series(fill: ChartRecipe) -> list[str]:
    return list(dict.fromkeys(d.series.strip() for d in fill.data if d.series.strip()))


def _table(fill: ChartRecipe) -> dict[tuple[str, str], float]:
    out: dict[tuple[str, str], float] = {}
    for d in fill.data:
        out.setdefault((d.label.strip(), d.series.strip()), d.value)
    return out


def _one_per_label(fill: ChartRecipe) -> list[tuple[str, float]]:
    """One value per label: the first row for it (a recipe with one value per label ignores extra series)."""
    seen: dict[str, float] = {}
    for d in fill.data:
        if d.label.strip():
            seen.setdefault(d.label.strip(), d.value)
    return list(seen.items())


def _focus(fill: ChartRecipe, names: list[str]) -> list[str]:
    wanted = {norm(h) for h in fill.highlight if h.strip()}
    return [n for n in names if norm(n) in wanted]


def _rows_for(fill: ChartRecipe, extra: Callable[[Any], dict[str, Any]]) -> list[dict[str, Any]]:
    return [{**base_row(d), **extra(d)} for d in fill.data]


def _key(label: str, series: str = "") -> tuple[str, str]:
    return label.strip(), series.strip()


# -- shared pieces --------------------------------------------------------------------------------------------------------


def _color(field: str = "color") -> dict[str, Any]:
    return {"field": field, "type": "nominal", "scale": None, "legend": None}


def _footnote(fill: ChartRecipe, look: Look, fr: Frame, below: float) -> tuple[dict[str, Any] | None, float]:
    """The annotation as one line (or two) under the plot, when a recipe has no natural spot for a callout. Returns the
    layer and the height to reserve below the plot."""
    text = fill.annotation.strip()
    if not text:
        return None, 0.0
    size = fr.size(NOTE)
    lines = wrap(text, size, 700, fr.width - fr.left - fr.right, 2)
    gap = fr.size(12)
    layer = {
        "name": "footnote",
        "data": {"values": [{"note": "\n".join(lines)}]},
        "mark": text_mark(
            fr,
            NOTE,
            700,
            align="left",
            baseline="top",
            lineBreak="\n",
            lineHeight=round(size * 1.3, 2),
            color=look.ink,
            y={"expr": f"height + {round(below + gap, 1)}"},
        ),
        "encoding": {"text": {"field": "note", "type": "nominal"}},
    }
    return layer, gap + len(lines) * size * 1.3


def _legend(look: Look, fr: Frame, symbol: str = "square") -> dict[str, Any]:
    return {
        "orient": "top",
        "direction": "horizontal",
        "title": None,
        "symbolType": symbol,
        "symbolSize": round((fr.size(11)) ** 2, 1),
        "symbolStrokeWidth": 0,
        "labelFontSize": fr.size(SMALL),
        "labelColor": look.ink,
        "columnPadding": fr.size(16),
        "padding": 0,
        "offset": fr.size(12),
        "symbolOpacity": 1,
    }


LEGEND_H = 30.0  # what a one-line legend takes above the plot, at an 800-unit chart


def _band_y(labels: list[str], axis: dict[str, Any], padding: dict[str, float]) -> dict[str, Any]:
    return {"field": "label", "type": "nominal", "sort": labels, "scale": {"domain": labels, **padding}, "axis": axis}


def _x(lo: float, hi: float, field: str = "value") -> dict[str, Any]:
    return {"field": field, "type": "quantitative", "scale": {"domain": [lo, hi], "nice": False, "zero": False}, "axis": None}


def _zero_rule(look: Look, fr: Frame, channel: str = "x") -> dict[str, Any]:
    return {
        "data": {"values": [{"zero": 0}]},
        "mark": {"type": "rule", "color": look.rule, "strokeWidth": fr.size(1.2)},
        "encoding": {channel: {"field": "zero", "type": "quantitative", "axis": None}},
    }


def _plot(fr: Frame, title: Title, axis_w: float = 0.0, axis_h: float = 0.0, *, top: float = 0.0) -> tuple[float, float]:
    """The plot's width and height once padding, the title block and the axes (left, bottom, top) are taken out."""
    return fr.reserve(title.height, axis_w, axis_h, top)


# -- ranked bar and lollipop ------------------------------------------------------------------------------------------


def _ranked(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int], lollipop: bool) -> dict[str, Any]:
    items = _one_per_label(fill)
    if fill.sort != "given":
        items.sort(key=lambda kv: kv[1], reverse=True)
    labels = [label for label, _ in items]
    focus = _focus(fill, labels) or [max(items, key=lambda kv: kv[1])[0]]
    title = title_block(fill, look, fr)
    axis, axis_w = band_axis(labels, set(focus), look, fr)
    plot_w, _ = _plot(fr, title, axis_w)
    note_row = next((label for label, v in items if label in focus and v >= 0), None) if fill.annotation.strip() else None
    note_lines = wrap(fill.annotation.strip(), fr.size(NOTE), 400, plot_w * 0.36, 3) if note_row else []
    foot, foot_h = (None, 0.0) if note_row or not fill.annotation.strip() else _footnote(fill, look, fr, 0.0)
    fr.bottom += foot_h
    _, plot_h = _plot(fr, title, axis_w)
    radius = fr.size(6.5) if lollipop else 0.0
    gap = fr.size(7) + radius
    value_size = fr.size(VALUE)
    texts = {label: fmt(v, fill.unit) for label, v in items}
    note_dx = gap + max((text_width(texts[note_row], value_size, 700) if note_row else 0.0), 0.0) + fr.size(14)
    needs = [
        (
            v,
            "right" if v >= 0 else "left",
            gap
            + text_width(texts[label], value_size, 700)
            + (note_dx - gap + widest(note_lines, fr.size(NOTE)) if label == note_row else 0),
        )
        for label, v in items
    ]
    values = [v for _, v in items]
    lo, hi = fit_domain(min(0.0, *values), max(0.0, *values), needs, plot_w)
    rows: list[dict[str, Any]] = []
    for rank, (label, v) in enumerate(items):
        on = label in focus
        rows.append(
            {
                "label": label,
                "series": "",
                "value": v,
                "note": next((d.note for d in fill.data if d.label.strip() == label and d.note), ""),
                "rank": rank + 1,
                "value_text": texts[label],
                "focus": on,
                "color": look.strong if on else look.quiet,
                "text_color": look.ink if on else look.muted,
            }
        )
    y = _band_y(labels, axis, band_padding(len(labels), plot_h, fr.size(30), 0.7 if not lollipop else 0.5))
    y_bare = y
    x = _x(lo, hi)
    layers: list[dict[str, Any]] = [_zero_rule(look, fr)]
    if lollipop:
        layers += [
            {"mark": {"type": "rule", "strokeWidth": fr.size(2.4)}, "encoding": {"y": y, "x": x, "x2": {"datum": 0}, "color": _color()}},
            {
                "mark": {"type": "point", "filled": True, "opacity": 1, "size": round((2 * radius) ** 2, 1)},
                "encoding": {"y": y_bare, "x": x, "color": _color()},
            },
        ]
    else:
        layers.append(
            {
                "mark": {"type": "bar", "cornerRadiusEnd": fr.size(3)},
                "encoding": {"y": y, "x": x, "x2": {"datum": 0}, "color": _color()},
            }
        )
    for test, align, dx in (("datum.value >= 0", "left", gap), ("datum.value < 0", "right", -gap)):
        for weight, focus_test in ((700, "datum.focus"), (400, "!datum.focus")):
            layers.append(
                {
                    "transform": [{"filter": f"({test}) && {focus_test}"}],
                    "mark": text_mark(fr, VALUE, weight, align=align, baseline="middle", dx=round(dx, 2)),
                    "encoding": {"y": y_bare, "x": x, "text": {"field": "value_text"}, "color": _color("text_color")},
                }
            )
    if note_row:
        size = fr.size(NOTE)
        layers.append(
            {
                "data": {"values": [{"label": note_row, "value": dict(items)[note_row], "ann": "\n".join(note_lines)}]},
                "mark": text_mark(
                    fr,
                    NOTE,
                    400,
                    align="left",
                    baseline="middle",
                    dx=round(note_dx, 2),
                    dy=-round((len(note_lines) - 1) * size * 1.25 / 2, 2),  # Vega anchors the first line
                    lineBreak="\n",
                    lineHeight=round(size * 1.25, 2),
                    color=look.muted,
                ),
                "encoding": {"y": y_bare, "x": x, "text": {"field": "ann"}},
            }
        )
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers}, canvas=canvas)


def ranked_bar(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    return _ranked(fill, look, fr, canvas, lollipop=False)


def lollipop(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    return _ranked(fill, look, fr, canvas, lollipop=True)


# -- line with end labels and one callout ----------------------------------------------------------------------------


def _y_range(values: list[float], *, zero_share: float = 0.4) -> tuple[float, float, list[float]]:
    """A value axis for lines: from zero when the data sits near it, else hugging the data between the nearest
    round ticks (no empty band under the lowest line)."""
    vmin, vmax = min(values), max(values)
    lo, hi = vmin, vmax
    if lo >= 0 and lo <= zero_share * hi:
        lo = 0.0
    elif hi <= 0 and hi >= zero_share * lo:
        hi = 0.0
    else:
        pad = (hi - lo) * 0.08 or abs(hi) * 0.1 or 1.0
        lo -= pad if lo != 0 else 0
        hi += pad if hi != 0 else 0
    full = nice_ticks(lo, hi, 4)
    lo_d = min(0.0, full[0]) if lo == 0 else max((t for t in full if t <= vmin + 1e-9), default=full[0])
    hi_d = min((t for t in full if t >= vmax), default=full[-1])
    ticks = [t for t in full if lo_d - 1e-9 <= t <= hi_d + 1e-9]
    return lo_d, hi_d, ticks


def _x_shown(xs: list[str], size: float, plot_w: float, fr: Frame) -> list[str]:
    room = plot_w / max(1, len(xs))
    need = widest(xs, size) + fr.size(14)
    if need <= room:
        return xs
    step = math.ceil(need / room)
    shown = xs[::step]
    if xs[-1] not in shown:
        if len(shown) > 1 and (len(xs) - 1) - xs.index(shown[-1]) < step:
            shown = shown[:-1]
        shown.append(xs[-1])
    return shown


def line_annotated(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    xs = _labels(fill)
    names = _series(fill) or [""]
    table = _table(fill)
    focus_series = _focus(fill, [n for n in names if n])
    focus_labels = _focus(fill, xs)
    if len(names) == 1:
        colors = {names[0]: look.strong}
        main = names[0]
    elif focus_series:
        colors = {n: look.strong if n in focus_series else look.quiet_line for n in names}
        main = focus_series[0]
    elif len(names) <= 4:
        colors = dict(zip(names, look.series(len(names)), strict=True))
        main = names[0]
    else:
        colors = {n: look.strong if i == 0 else look.quiet_line for i, n in enumerate(names)}
        main = names[0]
    emphasized = set(focus_series) or ({main} if len(names) == 1 or len(names) > 4 else set(names))
    values = [v for (_, s), v in table.items() if s in names or (s == "" and names == [""])]
    lo, hi, ticks = _y_range(values)
    title = title_block(fill, look, fr)
    small, value_size = fr.size(SMALL), fr.size(VALUE)
    # Direct labels at each line's end instead of a legend.
    ends: list[dict[str, Any]] = []
    for name in names:
        present = [x for x in xs if (x, name) in table]
        if not present:
            continue
        last = present[-1]
        v = table[(last, name)]
        text = f"{name}  {fmt(v, fill.unit)}" if name else fmt(v, fill.unit)
        ends.append(
            {"label": last, "series": name, "value": v, "text": text, "color": look.c.solid(colors[name]), "focus": name in emphasized}
        )
    end_w = max((text_width(e["text"], value_size, 700 if e["focus"] else 400) for e in ends), default=0.0)
    fr.right += end_w + fr.size(12)
    y_axis, axis_w = value_axis(ticks, fill.unit, look, fr, title=fill.y_title)
    axis_h = small * 1.3 + fr.size(8) + (small * 1.6 if fill.x_title else 0)
    plot_w, plot_h = _plot(fr, title, axis_w, axis_h)

    def to_px(v: float) -> float:
        return plot_h * (1 - (v - lo) / (hi - lo))

    def to_v(px: float) -> float:
        return lo + (1 - px / plot_h) * (hi - lo)

    placed = spread([to_px(e["value"]) for e in ends], value_size * 1.3, value_size * 0.6, plot_h - value_size * 0.6)
    for e, px in zip(ends, placed, strict=True):
        e["ly"] = round(to_v(px), 6)
    # The callout: a point's own note first, else the annotation on the highlighted x (or the main line's peak).
    callout: tuple[str, str, str] | None = None
    noted = sorted((d for d in fill.data if d.note.strip()), key=lambda d: d.series.strip() != main)
    if noted:
        callout = (noted[0].label.strip(), noted[0].series.strip(), noted[0].note.strip())
    elif fill.annotation.strip():
        main_points = [x for x in xs if (x, main) in table]
        at = next((x for x in focus_labels if (x, main) in table), None)
        if at is None and main_points:
            at = max(main_points, key=lambda x: table[(x, main)])
        if at is not None:
            callout = (at, main, fill.annotation.strip())
    foot = None
    if noted and fill.annotation.strip():
        foot, foot_h = _footnote(fill, look, fr, axis_h)
        fr.bottom += foot_h
        plot_w, plot_h = _plot(fr, title, axis_w, axis_h)
    rows = _rows_for(
        fill,
        lambda d: {
            "color": colors.get(d.series.strip(), look.quiet_line),
            "focus": d.series.strip() in emphasized,
            "value_text": fmt(d.value, fill.unit),
        },
    )
    shown = _x_shown(xs, small, plot_w, fr)
    x = {
        "field": "label",
        "type": "ordinal",
        "sort": xs,
        "scale": {"type": "point", "domain": xs, "padding": POINT_PAD},
        "axis": {
            "values": shown,
            "labelAngle": 0,
            "domain": True,
            "domainColor": look.rule,
            "ticks": False,
            "grid": False,
            "labelPadding": fr.size(8),
            "labelColor": look.muted,
            "labelFontSize": small,
            "labelOverlap": False,
            "title": fill.x_title or None,
        },
    }
    x_bare = x
    y = {"field": "value", "type": "quantitative", "scale": {"domain": [lo, hi], "nice": False, "zero": False}, "axis": y_axis}
    y_bare = y
    quiet_w, focus_w = fr.size(2.0), fr.size(3.4) if len(emphasized) < len(names) or len(names) == 1 else fr.size(2.8)
    layers: list[dict[str, Any]] = []
    for test, width in (("!datum.focus", quiet_w), ("datum.focus", focus_w)):
        layers.append(
            {
                "transform": [{"filter": test}],
                "mark": {"type": "line", "strokeWidth": width, "strokeCap": "round", "strokeJoin": "round"},
                "encoding": {"x": x, "y": y, "detail": {"field": "series"}, "color": _color()},
            }
        )
    layers.append(
        {
            "data": {"values": ends},
            "mark": {"type": "point", "filled": True, "opacity": 1, "size": round(fr.size(9) ** 2, 1)},
            "encoding": {"x": x_bare, "y": y_bare, "color": _color()},
        }
    )
    for weight, test in ((700, "datum.focus"), (400, "!datum.focus")):
        layers.append(
            {
                "data": {"values": ends},
                "transform": [{"filter": test}],
                "mark": text_mark(fr, VALUE, weight, align="left", baseline="middle", dx=fr.size(10)),
                "encoding": {"x": x_bare, "y": {**y_bare, "field": "ly"}, "text": {"field": "text"}, "color": _color()},
            }
        )
    if callout is not None and (callout[0], callout[1]) in table:
        at, series, text = callout
        v = table[(at, series)]
        size = fr.size(NOTE)
        lines = wrap(text, size, 700, plot_w * 0.3, 3)
        box = (widest(lines, size, 700), len(lines) * size * 1.25)
        step = plot_w / (len(xs) - 1 + 2 * POINT_PAD) if len(xs) > 1 else plot_w
        polylines = [
            [(step * (POINT_PAD + i), to_px(table[(xx, name)])) for i, xx in enumerate(xs) if (xx, name) in table] for name in names
        ]
        target = (step * (POINT_PAD + xs.index(at)), to_px(v))
        above, align, lead = _place_callout(target, box, polylines, (plot_w, plot_h), fr)
        px = target[1]
        start = px - fr.size(9) if above else px + fr.size(9)
        end = px - lead if above else px + lead
        layers += [
            {
                "data": {"values": [{"label": at, "value": v}]},
                "mark": {
                    "type": "point",
                    "filled": False,
                    "stroke": look.ink,
                    "strokeWidth": fr.size(1.6),
                    "size": round(fr.size(18) ** 2, 1),
                },
                "encoding": {"x": x_bare, "y": y_bare},
            },
            {
                "data": {"values": [{"label": at, "a": to_v(start), "b": to_v(end)}]},
                "mark": {"type": "rule", "color": look.ink, "strokeWidth": fr.size(1.2)},
                "encoding": {"x": x_bare, "y": {**y_bare, "field": "a"}, "y2": {"field": "b"}},
            },
            {
                "data": {"values": [{"label": at, "at": to_v(end - fr.size(4) if above else end + fr.size(4)), "text": "\n".join(lines)}]},
                "mark": text_mark(
                    fr,
                    NOTE,
                    700,
                    align=align,
                    baseline="bottom" if above else "top",
                    lineBreak="\n",
                    lineHeight=round(size * 1.25, 2),
                    color=look.ink,
                    dx=fr.size(6) if align == "right" else fr.size(-6) if align == "left" else 0,
                    dy=-round((len(lines) - 1) * size * 1.25, 2) if above else 0,  # Vega anchors the first line
                ),
                "encoding": {"x": x_bare, "y": {**y_bare, "field": "at"}, "text": {"field": "text"}},
            },
        ]
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers}, canvas=canvas)


def _crossing(box: tuple[float, float, float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    """How much of the segment a-b runs through the box (sampled), in px."""
    x0, y0, x1, y1 = box
    length = math.hypot(b[0] - a[0], b[1] - a[1])
    steps = max(2, int(length / 4))
    inside = sum(
        1 for k in range(steps + 1) if x0 <= a[0] + (b[0] - a[0]) * k / steps <= x1 and y0 <= a[1] + (b[1] - a[1]) * k / steps <= y1
    )
    return length * inside / (steps + 1)


def _place_callout(
    target: tuple[float, float],
    box: tuple[float, float],
    lines: list[list[tuple[float, float]]],
    plot: tuple[float, float],
    fr: Frame,
) -> tuple[bool, str, float]:
    """Where a callout's text goes around its point (above or below, which side of the leader, how long a leader):
    the spot that crosses the fewest lines and stays inside the plot."""
    tx, ty = target
    w, h = box
    margin = fr.size(6)
    best: tuple[float, bool, str, float] | None = None
    for lead in (fr.size(30), fr.size(56), fr.size(84)):
        for above in (True, False):
            for align in ("left", "right", "center"):
                x0 = {"left": tx - margin, "right": tx + margin - w, "center": tx - w / 2}[align]
                y0 = ty - lead - h if above else ty + lead
                rect = (x0 - margin, y0 - margin, x0 + w + margin, y0 + h + margin)
                score = sum(_crossing(rect, a, b) for line in lines for a, b in itertools.pairwise(line))
                outside = max(0.0, -rect[0]) + max(0.0, rect[2] - plot[0]) + max(0.0, -rect[1]) + max(0.0, rect[3] - plot[1])
                score += outside * 20 + lead * 0.05 + (0 if above else 1) + (0 if align == "left" else 0.5)
                if best is None or score < best[0]:
                    best = (score, above, align, lead)
    assert best is not None
    return best[1], best[2], best[3]


# -- slope ----------------------------------------------------------------------------------------------------------


def slope(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    periods = _series(fill)[:2]
    table = _table(fill)
    pairs = [
        (label, table[(label, periods[0])], table[(label, periods[1])])
        for label in _labels(fill)
        if (label, periods[0]) in table and (label, periods[1]) in table
    ]
    if fill.sort == "value":
        pairs.sort(key=lambda p: p[2], reverse=True)
    names = [p[0] for p in pairs]
    focus = _focus(fill, names) or [max(pairs, key=lambda p: abs(p[2] - p[1]))[0]]
    title = title_block(fill, look, fr)
    value_size = fr.size(VALUE)
    short = {n: wrap(n, value_size, 700, fr.width * 0.22, 1)[0] for n in names}
    left = {n: f"{short[n]}  {fmt(a, fill.unit)}" for n, a, _ in pairs}
    right = {n: f"{fmt(b, fill.unit)}  {short[n]}" for n, _, b in pairs}
    fr.left += max(text_width(t, value_size, 700) for t in left.values()) + fr.size(14)
    fr.right += max(text_width(t, value_size, 700) for t in right.values()) + fr.size(14)
    header = fr.size(LABEL) * 1.3 + fr.size(12)
    foot, foot_h = _footnote(fill, look, fr, 0.0)
    fr.bottom += foot_h
    fr.top += header
    _, plot_h = _plot(fr, title)
    values = [v for _, a, b in pairs for v in (a, b)]
    lo, hi = min(values), max(values)
    pad = (hi - lo) * 0.04 or abs(hi) * 0.1 or 1.0
    lo, hi = lo - pad, hi + pad

    def to_px(v: float) -> float:
        return plot_h * (1 - (v - lo) / (hi - lo))

    def to_v(px: float) -> float:
        return lo + (1 - px / plot_h) * (hi - lo)

    gap = value_size * 1.32
    lys = [spread([to_px(p[1] if side == 0 else p[2]) for p in pairs], gap, value_size * 0.5, plot_h - value_size * 0.5) for side in (0, 1)]
    rows: list[dict[str, Any]] = []
    for i, (name, a, b) in enumerate(pairs):
        on = name in focus
        for side, (period, v) in enumerate(((periods[0], a), (periods[1], b))):
            rows.append(
                {
                    "label": name,
                    "series": period,
                    "value": v,
                    "note": next((d.note for d in fill.data if d.label.strip() == name and d.series.strip() == period and d.note), ""),
                    "x": side,
                    "ly": round(to_v(lys[side][i]), 6),
                    "text": left[name] if side == 0 else right[name],
                    "focus": on,
                    "color": look.strong if on else look.quiet_line,
                    "text_color": look.ink if on else look.muted,
                }
            )
    x = {"field": "x", "type": "quantitative", "scale": {"domain": [0, 1], "nice": False, "zero": False}, "axis": None}
    y = {"field": "value", "type": "quantitative", "scale": {"domain": [lo, hi], "nice": False, "zero": False}, "axis": None}
    layers: list[dict[str, Any]] = [
        {
            "data": {"values": [{"x": 0}, {"x": 1}]},
            "mark": {"type": "rule", "color": look.grid, "strokeWidth": fr.size(1.6)},
            "encoding": {"x": x},
        },
        {
            "data": {"values": [{"x": 0, "t": periods[0]}, {"x": 1, "t": periods[1]}]},
            "mark": text_mark(fr, LABEL, 700, baseline="bottom", y=-fr.size(12), color=look.ink),
            "encoding": {"x": x, "text": {"field": "t"}},
        },
    ]
    for test, width in (("!datum.focus", fr.size(2.0)), ("datum.focus", fr.size(3.6))):
        layers += [
            {
                "transform": [{"filter": test}],
                "mark": {"type": "line", "strokeWidth": width, "strokeCap": "round"},
                "encoding": {"x": x, "y": y, "detail": {"field": "label"}, "color": _color()},
            },
            {
                "transform": [{"filter": test}],
                "mark": {
                    "type": "point",
                    "filled": True,
                    "opacity": 1,
                    "size": round(fr.size(8 if test == "!datum.focus" else 10) ** 2, 1),
                },
                "encoding": {"x": x, "y": y, "color": _color()},
            },
        ]
    for side, align, dx in ((0, "right", -fr.size(12)), (1, "left", fr.size(12))):
        for weight, test in ((700, "datum.focus"), (400, "!datum.focus")):
            layers.append(
                {
                    "transform": [{"filter": f"datum.x == {side} && {test}"}],
                    "mark": text_mark(fr, VALUE, weight, align=align, baseline="middle", dx=dx),
                    "encoding": {"x": x, "y": {**y, "field": "ly"}, "text": {"field": "text"}, "color": _color("text_color")},
                }
            )
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers}, canvas=canvas)


# -- dumbbell -------------------------------------------------------------------------------------------------------


def dumbbell(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    first, second = _series(fill)[:2]
    table = _table(fill)
    pairs = [
        (label, table[(label, first)], table[(label, second)])
        for label in _labels(fill)
        if (label, first) in table and (label, second) in table
    ]
    if fill.sort != "given":
        pairs.sort(key=lambda p: p[2], reverse=True)
    labels = [p[0] for p in pairs]
    focus = _focus(fill, labels)
    title = title_block(fill, look, fr)
    legend_h = fr.size(LEGEND_H)
    axis, axis_w = band_axis(labels, set(focus), look, fr)
    foot, foot_h = _footnote(fill, look, fr, 0.0)
    fr.bottom += foot_h
    plot_w, _plot_h = _plot(fr, title, axis_w, top=legend_h)
    radius = fr.size(6.5)
    value_size = fr.size(VALUE)
    gap = radius + fr.size(6)
    values = [v for _, a, b in pairs for v in (a, b)]
    lo, hi = min(values), max(values)
    if lo >= 0 and lo <= 0.45 * hi:
        lo = 0.0
    else:
        lo -= (hi - lo) * 0.04
    hi += (hi - lo) * 0.02
    texts = {(n, s): fmt(table[(n, s)], fill.unit) for n in labels for s in (first, second)}
    needs = []
    for name, a, b in pairs:
        low_s, high_s = (first, second) if a <= b else (second, first)
        needs += [
            (min(a, b), "left", gap + text_width(texts[(name, low_s)], value_size, 700 if low_s == second else 400)),
            (max(a, b), "right", gap + text_width(texts[(name, high_s)], value_size, 700 if high_s == second else 400)),
        ]
    lo, hi = fit_domain(lo, hi, needs, plot_w)
    c0, c1 = look.quiet_line, look.strong
    rows: list[dict[str, Any]] = []
    for name, a, b in pairs:
        on = not focus or name in focus
        for series, v, other in ((first, a, b), (second, b, a)):
            rows.append(
                {
                    "label": name,
                    "series": series,
                    "value": v,
                    "note": next((d.note for d in fill.data if d.label.strip() == name and d.series.strip() == series and d.note), ""),
                    "side": "left" if v < other or (v == other and series == first) else "right",
                    "lead": series == second,
                    "value_text": texts[(name, series)],
                    "opacity": 1.0 if on else 0.45,
                    "text_color": (look.ink if series == second else look.muted) if on else look.faint,
                }
            )
    gaps = [
        {
            "label": name,
            "a": min(a, b),
            "b": max(a, b),
            "color": (mix(look.strong, look.bg, 0.5) if focus else mix(look.strong, look.bg, 0.6))
            if not focus or name in focus
            else look.grid,
        }
        for name, a, b in pairs
    ]
    y = _band_y(labels, axis, {"paddingInner": 0.0, "paddingOuter": 0.3})
    y_bare = y
    x = _x(lo, hi)
    color = {
        "field": "series",
        "type": "nominal",
        "scale": {"domain": [first, second], "range": [c0, c1]},
        "legend": _legend(look, fr, "circle"),
    }
    layers: list[dict[str, Any]] = [
        {
            "data": {"values": [{"label": n} for n in labels]},
            "mark": {"type": "rule", "color": look.grid, "strokeWidth": fr.size(1)},
            "encoding": {"y": y, "x": {"datum": lo, "type": "quantitative", "axis": None}, "x2": {"datum": hi}},
        },
        {
            "data": {"values": gaps},
            "mark": {"type": "rule", "strokeWidth": fr.size(5), "strokeCap": "round"},
            "encoding": {"y": y_bare, "x": {**x, "field": "a"}, "x2": {"field": "b"}, "color": _color()},
        },
        {
            "mark": {"type": "point", "filled": True, "size": round((2 * radius) ** 2, 1)},
            "encoding": {"y": y_bare, "x": x, "color": color, "opacity": {"field": "opacity", "type": "quantitative", "scale": None}},
        },
    ]
    for side, align, dx in (("left", "right", -gap), ("right", "left", gap)):
        for weight, test in ((700, "datum.lead"), (400, "!datum.lead")):
            layers.append(
                {
                    "transform": [{"filter": f"datum.side == '{side}' && {test}"}],
                    "mark": text_mark(fr, VALUE, weight, align=align, baseline="middle", dx=round(dx, 2)),
                    "encoding": {"y": y_bare, "x": x, "text": {"field": "value_text"}, "color": _color("text_color")},
                }
            )
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers, "resolve": {"scale": {"color": "independent"}}}, canvas=canvas)


# -- 100% stacked -------------------------------------------------------------------------------------------------------


def _share_text(share: float) -> str:
    if share <= 0:
        return ""
    if share < 1:
        return "<1%"
    return f"{round(share)}%"


def stacked_100(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    labels, parts = _labels(fill), _series(fill)
    table = _table(fill)
    totals = {label: sum(max(0.0, table.get((label, s), 0.0)) for s in parts) or 1.0 for label in labels}
    shares = {(label, s): max(0.0, table.get((label, s), 0.0)) / totals[label] * 100 for label in labels for s in parts}
    focus_parts = _focus(fill, parts)
    focus_rows = _focus(fill, labels)
    if fill.sort == "value" or (fill.sort == "auto" and focus_parts):
        key = focus_parts[0] if focus_parts else parts[0]
        labels.sort(key=lambda label: shares[(label, key)], reverse=True)
    if focus_parts:
        grays = iter(look.grays(len(parts) - len(focus_parts))[::-1])
        colors = {s: look.strong if s in focus_parts else next(grays) for s in parts}
    else:
        colors = dict(zip(parts, look.ordered(len(parts)), strict=True))
    title = title_block(fill, look, fr)
    axis, axis_w = band_axis(labels, set(focus_rows), look, fr)
    foot, foot_h = _footnote(fill, look, fr, 0.0)
    fr.bottom += foot_h
    legend_h = fr.size(LEGEND_H)
    plot_w, plot_h = _plot(fr, title, axis_w, top=legend_h)
    value_size = fr.size(VALUE)
    rows: list[dict[str, Any]] = []
    for label in labels:
        start = 0.0
        for s in parts:
            if (label, s) not in table:
                continue
            share = shares[(label, s)]
            text = _share_text(share)
            room = share / 100 * plot_w
            rows.append(
                {
                    "label": label,
                    "series": s,
                    "value": table[(label, s)],
                    "note": next((d.note for d in fill.data if d.label.strip() == label and d.series.strip() == s and d.note), ""),
                    "share": round(share, 4),
                    "start": round(start, 4),
                    "end": round(start + share, 4),
                    "mid": round(start + share / 2, 4),
                    "share_text": text,
                    "show": bool(text) and room >= text_width(text, value_size, 700) + fr.size(10),
                    "text_color": look.on(colors[s]),
                }
            )
            start += share
    y = _band_y(labels, axis, band_padding(len(labels), plot_h, fr.size(40), 0.68))
    y_bare = y
    x = {"field": "start", "type": "quantitative", "scale": {"domain": [0, 100], "nice": False}, "axis": None}
    layers: list[dict[str, Any]] = [
        {
            "mark": {"type": "bar", "stroke": look.bg, "strokeWidth": fr.size(1.5)},
            "encoding": {
                "y": y,
                "x": x,
                "x2": {"field": "end"},
                "color": {
                    "field": "series",
                    "type": "nominal",
                    "scale": {"domain": parts, "range": [colors[s] for s in parts]},
                    "legend": _legend(look, fr),
                },
            },
        },
        {
            "transform": [{"filter": "datum.show"}],
            "mark": text_mark(fr, VALUE, 700, align="center", baseline="middle"),
            "encoding": {"y": y_bare, "x": {**x, "field": "mid"}, "text": {"field": "share_text"}, "color": _color("text_color")},
        },
    ]
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers, "resolve": {"scale": {"color": "independent"}}}, canvas=canvas)


# -- diverging --------------------------------------------------------------------------------------------------------


def diverging(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    parts = _series(fill)
    if len(parts) <= 1:
        return _diverging_single(fill, look, fr, canvas)
    labels = _labels(fill)
    table = _table(fill)
    negative = [s for s in parts if sum(table.get((label, s), 0.0) for label in labels) < 0]
    positive = [s for s in parts if s not in negative]
    net = {label: sum(table.get((label, s), 0.0) for s in parts) for label in labels}
    if fill.sort != "given":
        labels.sort(key=lambda label: net[label], reverse=True)
    focus = _focus(fill, labels)
    # Stronger the further from zero: the outermost answer on each side in full color.
    colors: dict[str, str] = {}
    for side, base in ((negative[::-1], look.contrast), (positive, look.strong)):
        for i, s in enumerate(side):
            colors[s] = base if i == len(side) - 1 else mix(base, look.bg, 0.5 - 0.35 * i / max(1, len(side) - 1))
    title = title_block(fill, look, fr)
    axis, axis_w = band_axis(labels, set(focus), look, fr)
    foot, foot_h = _footnote(fill, look, fr, 0.0)
    fr.bottom += foot_h
    legend_h = fr.size(LEGEND_H)
    plot_w, plot_h = _plot(fr, title, axis_w, top=legend_h)
    value_size = fr.size(VALUE)
    rows: list[dict[str, Any]] = []
    lo = hi = 0.0
    for label in labels:
        cursor = 0.0
        for s in negative[::-1]:
            v = table.get((label, s), 0.0)
            rows.append({"label": label, "series": s, "value": v, "note": "", "start": cursor, "end": cursor - abs(v)})
            cursor -= abs(v)
        lo = min(lo, cursor)
        cursor = 0.0
        for s in positive:
            v = table.get((label, s), 0.0)
            rows.append({"label": label, "series": s, "value": v, "note": "", "start": cursor, "end": cursor + abs(v)})
            cursor += abs(v)
        hi = max(hi, cursor)
    span = (hi - lo) or 1.0
    lo, hi = lo - span * 0.02, hi + span * 0.02
    for row in rows:
        width = abs(row["end"] - row["start"]) / (hi - lo) * plot_w
        text = fmt(abs(row["value"]), fill.unit)
        fill_color = colors[row["series"]]
        dim = bool(focus) and row["label"] not in focus
        row.update(
            {
                "note": next(
                    (d.note for d in fill.data if d.label.strip() == row["label"] and d.series.strip() == row["series"] and d.note), ""
                ),
                "mid": (row["start"] + row["end"]) / 2,
                "value_text": text,
                "show": width >= text_width(text, value_size, 700) + fr.size(10),
                "opacity": 0.35 if dim else 1.0,
                "text_color": look.muted if dim else look.on(fill_color),
            }
        )
    order = [*negative, *positive]
    y = _band_y(labels, axis, band_padding(len(labels), plot_h, fr.size(34), 0.7))
    y_bare = y
    x = {"field": "start", "type": "quantitative", "scale": {"domain": [lo, hi], "nice": False, "zero": False}, "axis": None}
    layers: list[dict[str, Any]] = [
        {
            "mark": {"type": "bar", "stroke": look.bg, "strokeWidth": fr.size(1.2)},
            "encoding": {
                "y": y,
                "x": x,
                "x2": {"field": "end"},
                "color": {
                    "field": "series",
                    "type": "nominal",
                    "scale": {"domain": order, "range": [colors[s] for s in order]},
                    "legend": _legend(look, fr),
                },
                "opacity": {"field": "opacity", "type": "quantitative", "scale": None},
            },
        },
        {
            "transform": [{"filter": "datum.show"}],
            "mark": text_mark(fr, VALUE, 700, align="center", baseline="middle"),
            "encoding": {
                "y": y_bare,
                "x": {**x, "field": "mid"},
                "text": {"field": "value_text"},
                "color": _color("text_color"),
            },
        },
        _zero_rule(look, fr) | {"mark": {"type": "rule", "color": look.ink, "strokeWidth": fr.size(1.4)}},
    ]
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers, "resolve": {"scale": {"color": "independent"}}}, canvas=canvas)


def _diverging_single(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    items = _one_per_label(fill)
    if fill.sort != "given":
        items.sort(key=lambda kv: kv[1], reverse=True)
    labels = [label for label, _ in items]
    focus = _focus(fill, labels)
    title = title_block(fill, look, fr)
    axis, axis_w = band_axis(labels, set(focus), look, fr)
    foot, foot_h = _footnote(fill, look, fr, 0.0)
    fr.bottom += foot_h
    plot_w, plot_h = _plot(fr, title, axis_w)
    value_size = fr.size(VALUE)
    gap = fr.size(7)
    texts = {label: fmt(v, fill.unit, signed=True) for label, v in items}
    values = [v for _, v in items]
    lo, hi = fit_domain(
        min(0.0, *values),
        max(0.0, *values),
        [(v, "right" if v >= 0 else "left", gap + text_width(texts[label], value_size, 700)) for label, v in items],
        plot_w,
    )
    rows = []
    for label, v in items:
        base = look.strong if v >= 0 else look.contrast
        dim = bool(focus) and label not in focus
        rows.append(
            {
                "label": label,
                "series": "",
                "value": v,
                "note": next((d.note for d in fill.data if d.label.strip() == label and d.note), ""),
                "value_text": texts[label],
                "color": look.wash(base, 0.6) if dim else base,
                "text_color": look.muted if dim else look.ink,
            }
        )
    y = _band_y(labels, axis, band_padding(len(labels), plot_h, fr.size(30), 0.7))
    y_bare = y
    x = _x(lo, hi)
    layers: list[dict[str, Any]] = [
        {"mark": {"type": "bar", "cornerRadiusEnd": fr.size(3)}, "encoding": {"y": y, "x": x, "x2": {"datum": 0}, "color": _color()}},
        _zero_rule(look, fr) | {"mark": {"type": "rule", "color": look.ink, "strokeWidth": fr.size(1.4)}},
    ]
    for test, align, dx in (("datum.value >= 0", "left", gap), ("datum.value < 0", "right", -gap)):
        layers.append(
            {
                "transform": [{"filter": test}],
                "mark": text_mark(fr, VALUE, 700, align=align, baseline="middle", dx=dx),
                "encoding": {"y": y_bare, "x": x, "text": {"field": "value_text"}, "color": _color("text_color")},
            }
        )
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers}, canvas=canvas)


# -- small multiples ------------------------------------------------------------------------------------------------


def _grid(n: int, width: float, height: float) -> tuple[int, int]:
    """Columns and rows for ``n`` panels whose cells come closest to 1.6:1 on this canvas."""
    best = (1, n)
    score = math.inf
    for cols in range(1, n + 1):
        rows = math.ceil(n / cols)
        ratio = (width / cols) / (height / rows)
        s = abs(math.log(ratio / 1.6)) + 0.15 * (cols * rows - n)
        if s < score:
            best, score = (cols, rows), s
    return best


def small_multiples(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    xs = _labels(fill)
    panels = _series(fill)
    table = _table(fill)
    if fill.sort == "value":
        final = {p: next((table[(x, p)] for x in reversed(xs) if (x, p) in table), 0.0) for p in panels}
        panels.sort(key=lambda p: final[p], reverse=True)
    focus = _focus(fill, panels)
    title = title_block(fill, look, fr, extra=(fill.annotation,))
    values = [v for (x, p), v in table.items() if p in panels]
    lo, hi, ticks = _y_range(values, zero_share=0.5)
    ticks = [t for t in ticks if lo - 1e-9 <= t <= hi + 1e-9]
    if len(ticks) > 4:
        ticks = ticks[::2]
    y_axis, axis_w = value_axis(ticks, fill.unit, look, fr, title=fill.y_title)
    cols, n_rows = _grid(len(panels), fr.width - fr.left - fr.right, fr.height - fr.top - fr.bottom - title.height)
    small = fr.size(SMALL)
    spacing = fr.size(22)
    header_h = fr.size(LABEL) * 1.25 + fr.size(6)
    x_axis_h = small * 1.3 + fr.size(6)
    value_size = fr.size(SMALL)
    end_w = max(text_width(fmt(v, fill.unit), value_size, 700) for v in values) + fr.size(8)
    cell_w = (fr.width - fr.left - fr.right - axis_w - spacing * (cols - 1)) / cols - end_w
    cell_h = (fr.height - fr.top - fr.bottom - title.height - n_rows * (header_h + x_axis_h) - spacing * (n_rows - 1)) / n_rows
    cell_w, cell_h = max(60.0, cell_w), max(40.0, cell_h)
    any_focus = bool(focus)
    line_color = {p: (look.strong if p in focus else look.quiet_line) if any_focus else look.strong for p in panels}
    rows = _rows_for(fill, lambda d: {"color": line_color.get(d.series.strip(), look.quiet_line), "value_text": fmt(d.value, fill.unit)})
    for row in rows:
        row["area"] = mix(row["color"], look.bg, 0.82 if row["color"] == look.strong else 0.75)
    first, last = xs[0], xs[-1]
    x = {
        "field": "label",
        "type": "ordinal",
        "sort": xs,
        "scale": {"type": "point", "domain": xs, "padding": 0},
        "axis": {
            "values": [first, last] if first != last else [first],
            "labelAngle": 0,
            "labelAlign": {"condition": {"test": f"datum.value === {js(first)}", "value": "left"}, "value": "right"},
            "domain": True,
            "domainColor": look.rule,
            "ticks": False,
            "grid": False,
            "labelPadding": fr.size(6),
            "labelColor": look.muted,
            "labelFontSize": small,
            "title": None,
        },
    }
    x_bare = x
    y = {"field": "value", "type": "quantitative", "scale": {"domain": [lo, hi], "nice": False, "zero": False}, "axis": y_axis}
    y_bare = y
    layer: list[dict[str, Any]] = [
        {"mark": {"type": "area", "opacity": 1}, "encoding": {"x": x, "y": y, "y2": {"datum": lo}, "color": _color("area")}},
        {
            "mark": {"type": "line", "strokeWidth": fr.size(2.6), "strokeCap": "round"},
            "encoding": {"x": x_bare, "y": y_bare, "color": _color()},
        },
    ]
    # Each panel's end dot and value read from the panel's own rows (facet data must be one table).
    last_x = {p: next((x for x in reversed(xs) if (x, p) in table), None) for p in panels}
    for row in rows:
        row["is_end"] = last_x.get(row["series"]) == row["label"]
        row["end_color"] = look.c.solid(row["color"])
    end_layers: list[dict[str, Any]] = [
        {
            "transform": [{"filter": "datum.is_end"}],
            "mark": {"type": "point", "filled": True, "opacity": 1, "size": round(fr.size(8) ** 2, 1)},
            "encoding": {"x": x_bare, "y": y_bare, "color": _color("end_color")},
        },
        {
            "transform": [{"filter": "datum.is_end"}],
            "mark": text_mark(fr, SMALL, 700, align="left", baseline="middle", dx=fr.size(7)),
            "encoding": {"x": x_bare, "y": y_bare, "text": {"field": "value_text"}, "color": _color("end_color")},
        },
    ]
    header = {
        "title": None,
        "labelFont": "Inter",
        "labelFontSize": fr.size(LABEL),
        "labelFontWeight": 700,
        "labelColor": {"condition": {"test": in_list(focus), "value": look.ink}, "value": look.ink} if focus else look.ink,
        "labelAnchor": "start",
        "labelAlign": "left",
        "labelPadding": fr.size(6),
        "labelLimit": cell_w + end_w,
    }
    body = {
        "facet": {"field": "series", "type": "nominal", "sort": panels, "header": header},
        "columns": cols,
        "spacing": {"row": spacing, "column": spacing + end_w},
        "spec": {"width": round(cell_w, 1), "height": round(cell_h, 1), "layer": layer + end_layers},
        "resolve": {"scale": {"y": "shared", "x": "shared"}},
    }
    spec = assemble(fill, look, fr, title, rows, body, canvas=canvas, fit=False)
    return _settle(spec, (fr.width, fr.height), cols, n_rows)


def _rendered_size(spec: dict[str, Any]) -> tuple[float, float] | None:
    try:
        svg = vlc.vegalite_to_svg(spec)
    except Exception:  # noqa: BLE001 - sizing is best effort; the chart still draws
        return None
    head = re.search(r'<svg[^>]*\swidth="([\d.]+)"[^>]*\sheight="([\d.]+)"', svg)
    return (float(head.group(1)), float(head.group(2))) if head else None


def _settle(spec: dict[str, Any], target: tuple[float, float], cols: int, rows: int) -> dict[str, Any]:
    """Resize a faceted chart's cells until the whole picture is the canvas (Vega sizes a grid from its parts, so
    the parts are adjusted by what the first draft measures; what rounding leaves over goes into the padding)."""
    inner = spec["spec"]
    size = _rendered_size(spec)
    if size is None:
        return spec
    inner["width"] = round(max(40.0, inner["width"] + (target[0] - size[0]) / cols), 2)
    inner["height"] = round(max(30.0, inner["height"] + (target[1] - size[1]) / rows), 2)
    size = _rendered_size(spec)
    if size is not None:
        pad = spec["padding"]
        pad["right"] = round(max(0.0, pad["right"] + target[0] - size[0]), 2)
        pad["bottom"] = round(max(0.0, pad["bottom"] + target[1] - size[1]), 2)
    return spec


# -- heatmap --------------------------------------------------------------------------------------------------------


def heatmap(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    labels, cols = _labels(fill), _series(fill)
    table = _table(fill)
    if fill.sort == "value":
        mean = {label: sum(table.get((label, c), 0.0) for c in cols) / max(1, len(cols)) for label in labels}
        labels.sort(key=lambda label: mean[label], reverse=True)
    focus_rows, focus_cols = _focus(fill, labels), _focus(fill, cols)
    title = title_block(fill, look, fr)
    axis, axis_w = band_axis(labels, set(focus_rows), look, fr, max_frac=0.26)
    foot, foot_h = _footnote(fill, look, fr, 0.0)
    fr.bottom += foot_h
    small = fr.size(SMALL)
    plot_w0, _ = _plot(fr, title, axis_w)
    col_w = plot_w0 / max(1, len(cols))
    col_lines = label_lines(cols, small, {c: 700 if c in focus_cols else 400 for c in cols}, col_w * 0.92)
    x_axis_h = max(len(v) for v in col_lines.values()) * small * 1.2 + fr.size(8)
    plot_w, plot_h = _plot(fr, title, axis_w, top=x_axis_h)
    cell_w, cell_h = plot_w / len(cols), plot_h / len(labels)
    values = [v for (label, c), v in table.items() if c in cols]
    lo, hi = min(values), max(values)
    stops = (look.c.tint(look.c.at(0.92), 0.72), look.c.at(0.6), look.c.solid(look.c.at(0.06)))
    texts = {k: fmt(v, fill.unit) for k, v in table.items()}
    size = fr.size(VALUE)
    longest = max(text_width(t, size, 700) for t in texts.values())
    while size > fr.size(9) and (longest > cell_w * 0.84 or size * 1.2 > cell_h * 0.8):
        size -= 0.5
        longest = max(text_width(t, size, 700) for t in texts.values())
    show = longest <= cell_w * 0.9 and size * 1.1 <= cell_h
    rows = []
    for d in fill.data:
        key = _key(d.label, d.series)
        if key[1] not in cols:
            continue
        t = (d.value - lo) / (hi - lo) if hi > lo else 0.6
        color = sample(stops, t)
        outline = (key[0] in focus_rows or not focus_rows) and (key[1] in focus_cols or not focus_cols) and bool(focus_rows or focus_cols)
        rows.append(
            {
                **base_row(d),
                "value_text": texts[key],
                "color": color,
                "text_color": look.on(color),
                "outline": bool(outline and (focus_rows and focus_cols)),
            }
        )
    y = _band_y(labels, axis, {"paddingInner": 0.0, "paddingOuter": 0.0})
    x_axis: dict[str, Any] = {
        "orient": "top",
        "title": fill.x_title or None,
        "domain": False,
        "ticks": False,
        "labelAngle": 0,
        "labelPadding": fr.size(8),
        "labelFontSize": small,
        "labelLineHeight": round(small * 1.15, 2),
        "labelColor": {"condition": {"test": in_list(focus_cols), "value": look.ink}, "value": look.muted},
        "labelFontWeight": {"condition": {"test": in_list(focus_cols), "value": 700}, "value": 400},
        "labelLimit": col_w,
    }
    expr = label_expr(col_lines)
    if expr:
        x_axis["labelExpr"] = expr
    x = {
        "field": "series",
        "type": "nominal",
        "sort": cols,
        "scale": {"domain": cols, "paddingInner": 0, "paddingOuter": 0},
        "axis": x_axis,
    }
    layers: list[dict[str, Any]] = [
        {
            "mark": {"type": "rect", "stroke": look.bg, "strokeWidth": fr.size(2)},
            "encoding": {"y": y, "x": x, "color": _color()},
        }
    ]
    if any(r["outline"] for r in rows):
        layers.append(
            {
                "transform": [{"filter": "datum.outline"}],
                "mark": {"type": "rect", "fill": None, "fillOpacity": 0, "stroke": look.ink, "strokeWidth": fr.size(2.5)},
                "encoding": {"y": y, "x": x},
            }
        )
    if show:
        layers.append(
            {
                "mark": {"type": "text", "font": "Inter", "fontSize": round(size, 2), "fontWeight": 700, "baseline": "middle"},
                "encoding": {"y": y, "x": x, "text": {"field": "value_text"}, "color": _color("text_color")},
            }
        )
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers}, canvas=canvas)


# -- bullet ---------------------------------------------------------------------------------------------------------


def _is_target(series: str) -> bool:
    return norm(series) in ("target", "goal", "benchmark")


def bullet(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    actual: dict[str, float] = {}
    target: dict[str, float] = {}
    for d in fill.data:
        label = d.label.strip()
        (target if _is_target(d.series) else actual).setdefault(label, d.value)
    labels = [label for label in _labels(fill) if label in actual]
    if fill.sort == "value":
        labels.sort(key=lambda label: actual[label], reverse=True)
    focus = _focus(fill, labels)
    title = title_block(fill, look, fr)
    axis, axis_w = band_axis(labels, set(focus), look, fr)
    foot, foot_h = _footnote(fill, look, fr, 0.0)
    fr.bottom += foot_h
    plot_w, plot_h = _plot(fr, title, axis_w)
    n = len(labels)
    padding = {"paddingInner": 0.45, "paddingOuter": 0.6}
    step = plot_h / (n - padding["paddingInner"] + 2 * padding["paddingOuter"])
    band = min(step * (1 - padding["paddingInner"]), fr.size(34))
    value_size = fr.size(VALUE)
    gap = fr.size(9)
    texts = {label: fmt(actual[label], fill.unit) for label in labels}
    reach = {label: max(actual[label], target.get(label, actual[label])) for label in labels}
    top = max(reach.values())
    hi = top * 1.04 if top > 0 else 1.0
    lo, hi = fit_domain(0.0, hi, [(reach[label], "right", gap + text_width(texts[label], value_size, 700)) for label in labels], plot_w)
    rows = []
    for label in labels:
        on = label in focus or not focus
        rows.append(
            {
                "label": label,
                "series": "",
                "value": actual[label],
                "note": next((d.note for d in fill.data if d.label.strip() == label and d.note), ""),
                "target": target.get(label),
                "reach": reach[label],
                "value_text": texts[label],
                "met": label in target and actual[label] >= target[label],
                "color": look.strong if on else look.quiet_line,
                "text_color": look.ink if on else look.muted,
            }
        )
    y = _band_y(labels, axis, padding)
    y_bare = y
    x = _x(lo, hi)
    targets = [{"label": label, "target": target[label]} for label in labels if label in target]
    layers: list[dict[str, Any]] = [
        {
            "data": {"values": [{"label": label} for label in labels]},
            "mark": {"type": "bar", "color": look.grid, "cornerRadius": fr.size(2)},
            "encoding": {
                "y": y,
                "x": {"datum": 0, "type": "quantitative", "scale": {"domain": [lo, hi], "nice": False, "zero": False}, "axis": None},
                "x2": {"datum": top},
            },
        },
        {
            "mark": {"type": "bar", "height": {"band": 0.5}, "cornerRadiusEnd": fr.size(2)},
            "encoding": {"y": y_bare, "x": x, "x2": {"datum": 0}, "color": _color()},
        },
    ]
    if targets:
        layers += [
            {
                "data": {"values": targets},
                "mark": {"type": "tick", "color": look.ink, "thickness": fr.size(3), "size": round(band * 0.95, 1)},
                "encoding": {"y": y_bare, "x": {**x, "field": "target"}},
            },
            {
                "data": {"values": targets[:1]},
                "mark": text_mark(
                    fr, SMALL, 400, align="center", baseline="bottom", dy=-round(band * 0.5 + fr.size(4), 1), color=look.muted
                ),
                "encoding": {"y": y_bare, "x": {**x, "field": "target"}, "text": {"value": "Target"}},
            },
        ]
    layers.append(
        {
            "mark": text_mark(fr, VALUE, 700, align="left", baseline="middle", dx=gap),
            "encoding": {"y": y_bare, "x": {**x, "field": "reach"}, "text": {"field": "value_text"}, "color": _color("text_color")},
        }
    )
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers}, canvas=canvas)


# -- waterfall ------------------------------------------------------------------------------------------------------


def _is_total(series: str) -> bool:
    return norm(series) in ("total", "subtotal", "start", "end")


def waterfall_steps(fill: ChartRecipe) -> list[dict[str, Any]]:
    """Each row's bar: a total runs from zero to the running sum (the first total sets it), a step from the running sum
    by its value. A later total is always drawn at the running sum, so the end always equals start plus the steps."""
    running = 0.0
    steps = []
    for i, d in enumerate(fill.data):
        total = _is_total(d.series)
        if total:
            level = d.value if i == 0 else running
            start, end = 0.0, level
        else:
            start, end = running, running + d.value
        running = end
        steps.append({**base_row(d), "kind": "total" if total else "up" if d.value >= 0 else "down", "start": start, "end": end})
    return steps


def waterfall(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    steps = waterfall_steps(fill)
    labels = list(dict.fromkeys(s["label"] for s in steps))
    if len(labels) < len(steps):  # repeated labels would share a bar: make them unique
        seen: dict[str, int] = {}
        for s in steps:
            seen[s["label"]] = seen.get(s["label"], 0) + 1
            if seen[s["label"]] > 1:
                s["label"] = f"{s['label']} ({seen[s['label']]})"
        labels = [s["label"] for s in steps]
    focus = _focus(fill, labels)
    title = title_block(fill, look, fr)
    small, value_size = fr.size(SMALL), fr.size(VALUE)
    levels = [v for s in steps for v in (s["start"], s["end"])]
    lo, hi = min(0.0, *levels), max(0.0, *levels)
    ticks = value_ticks(lo, hi, 4)
    y_axis, axis_w = value_axis(ticks, fill.unit, look, fr, title=fill.y_title)
    plot_w0, _ = _plot(fr, title, axis_w)
    step_w = plot_w0 / len(labels)
    x_lines = label_lines(labels, small, {label: 700 if label in focus else 400 for label in labels}, step_w * 0.94, 3)
    axis_h = max(len(v) for v in x_lines.values()) * small * 1.2 + fr.size(10)
    foot, foot_h = _footnote(fill, look, fr, axis_h)
    fr.bottom += foot_h
    _plot_w, plot_h = _plot(fr, title, axis_w, axis_h)
    room = (value_size * 1.5) / plot_h
    span = (hi - lo) or 1.0
    span_total = span / (1 - 2 * room)
    hi_d = hi + (span_total * room if any(max(s["start"], s["end"]) >= hi - 1e-9 for s in steps) else span_total * room * 0.5)
    lo_d = lo - (span_total * room if lo < 0 else 0.0)
    # Totals deep, rises strong, cuts quiet; with a highlight only the highlighted steps are strong.
    colors = {"total": look.deep, "up": look.strong if not focus else mix(look.strong, look.bg, 0.55), "down": look.quiet_line}
    rows = []
    for s in steps:
        dim = False
        base = look.strong if s["label"] in focus and s["kind"] != "total" else colors[s["kind"]]
        amount = s["end"] - s["start"]
        text = fmt(s["end"], fill.unit) if s["kind"] == "total" else fmt(amount, fill.unit, signed=True)
        rows.append(
            {
                **s,
                "top": max(s["start"], s["end"]),
                "bottom": min(s["start"], s["end"]),
                "value_text": text,
                "color": look.wash(base, 0.55) if dim else base,
                "text_color": look.muted if dim else look.ink,
                "above": s["kind"] != "down",
            }
        )
    connectors = [{"label": a["label"], "next": b["label"], "level": a["end"]} for a, b in itertools.pairwise(steps)]
    x_axis: dict[str, Any] = {
        "title": fill.x_title or None,
        "labelAngle": 0,
        "domain": False,
        "ticks": False,
        "labelPadding": fr.size(8),
        "labelFontSize": small,
        "labelLineHeight": round(small * 1.15, 2),
        "labelColor": {"condition": {"test": in_list(focus), "value": look.ink}, "value": look.muted},
        "labelFontWeight": {"condition": {"test": in_list(focus), "value": 700}, "value": 400},
        "labelLimit": step_w,
    }
    expr = label_expr(x_lines)
    if expr:
        x_axis["labelExpr"] = expr
    x = {
        "field": "label",
        "type": "nominal",
        "sort": labels,
        "scale": {"domain": labels, "paddingInner": 0.28, "paddingOuter": 0.14},
        "axis": x_axis,
    }
    x_bare = x
    y = {"field": "start", "type": "quantitative", "scale": {"domain": [lo_d, hi_d], "nice": False, "zero": False}, "axis": y_axis}
    y_bare = y
    layers: list[dict[str, Any]] = [
        {
            "data": {"values": connectors},
            "mark": {"type": "rule", "color": look.faint, "strokeWidth": fr.size(1.2), "strokeDash": [fr.size(3), fr.size(3)]},
            "encoding": {"x": x_bare, "x2": {"field": "next"}, "y": {**y_bare, "field": "level"}},
        },
        {"mark": {"type": "bar", "cornerRadius": fr.size(2)}, "encoding": {"x": x, "y": y, "y2": {"field": "end"}, "color": _color()}},
    ]
    if lo_d < 0:
        layers.append(_zero_rule(look, fr, "y"))
    for test, field, baseline, dy in (("datum.above", "top", "bottom", -fr.size(6)), ("!datum.above", "bottom", "top", fr.size(6))):
        layers.append(
            {
                "transform": [{"filter": test}],
                "mark": text_mark(fr, VALUE, 700, align="center", baseline=baseline, dy=dy),
                "encoding": {"x": x_bare, "y": {**y_bare, "field": field}, "text": {"field": "value_text"}, "color": _color("text_color")},
            }
        )
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers}, canvas=canvas)


# -- waffle ---------------------------------------------------------------------------------------------------------


def waffle_counts(values: list[float]) -> list[int]:
    """Whole squares out of 100 for each share (largest remainder, so they always sum to 100)."""
    positive = [max(0.0, v) for v in values]
    total = sum(positive)
    if total <= 0:
        return [0 for _ in values]
    exact = [v / total * 100 for v in positive]
    counts = [math.floor(e) for e in exact]
    for i in sorted(range(len(exact)), key=lambda i: exact[i] - counts[i], reverse=True)[: 100 - sum(counts)]:
        counts[i] += 1
    return counts


def waffle(fill: ChartRecipe, look: Look, fr: Frame, canvas: tuple[int, int]) -> dict[str, Any]:
    items = _one_per_label(fill)
    if fill.sort != "given":
        items.sort(key=lambda kv: kv[1], reverse=True)
    labels = [label for label, _ in items]
    counts = waffle_counts([v for _, v in items])
    focus = _focus(fill, labels)
    if focus:
        grays = iter(look.grays(len(labels) - len(focus))[::-1])
        colors = {label: look.strong if label in focus else next(grays) for label in labels}
    else:
        colors = dict(zip(labels, look.ordered(len(labels)), strict=True))
    title = title_block(fill, look, fr)
    foot, foot_h = _footnote(fill, look, fr, 0.0)
    fr.bottom += foot_h
    plot_w, plot_h = _plot(fr, title)
    share_size, label_size = fr.size(22), fr.size(LABEL)
    shares = [f"{c}%" for c in counts]
    share_w = widest(shares, share_size, 900)
    label_w = min(widest(labels, label_size, 400), fr.width * 0.34)
    legend_w = fr.size(20) + share_w + fr.size(10) + label_w
    row_px = max(share_size * 1.5, label_size * 2.6)
    # The grid takes the full height when the legend fits beside it, else the legend goes underneath.
    unit = plot_h / 10
    side = 10 * unit + fr.size(28) + legend_w <= plot_w
    if not side:
        legend_h = len(labels) * row_px
        unit = min(plot_w / 10, (plot_h - legend_h - fr.size(16)) / 10)
    # Column by column, top to bottom, so each part is one block read left to right.
    cells: list[dict[str, Any]] = []
    for label, count in zip(labels, counts, strict=True):
        for _ in range(count):
            col, row = divmod(len(cells), 10)
            cells.append({"label": label, "col": col, "row": row, "color": colors[label]})
    gap = 0.12
    for cell in cells:
        cell.update(
            {"x": cell["col"] + gap / 2, "x2": cell["col"] + 1 - gap / 2, "y": cell["row"] + gap / 2, "y2": cell["row"] + 1 - gap / 2}
        )
    x_max = plot_w / unit
    y_max = plot_h / unit
    legend: list[dict[str, Any]] = []
    if side:
        x0 = 10 + fr.size(28) / unit
        block = len(labels) * row_px / unit
        y0 = max(0.0, (10 - block) / 2)
        for i, (label, share) in enumerate(zip(labels, shares, strict=True)):
            legend.append({"label": label, "share_text": share, "x": x0, "y": y0 + (i + 0.5) * row_px / unit, "color": colors[label]})
    else:
        y0 = 10 + fr.size(16) / unit
        for i, (label, share) in enumerate(zip(labels, shares, strict=True)):
            legend.append({"label": label, "share_text": share, "x": 0.0, "y": y0 + (i + 0.5) * row_px / unit, "color": colors[label]})
    for entry in legend:
        entry["text_color"] = look.ink if not focus or entry["label"] in focus else look.muted
        entry["label_text"] = wrap(entry["label"], label_size, 400, label_w, 1)[0]
    rows = [
        {"label": label, "series": "", "value": v, "note": "", "share": c, "share_text": f"{c}%", "color": colors[label]}
        for (label, v), c in zip(items, counts, strict=True)
    ]
    x = {"field": "x", "type": "quantitative", "scale": {"domain": [0, x_max], "nice": False, "zero": False}, "axis": None}
    y = {"field": "y", "type": "quantitative", "scale": {"domain": [0, y_max], "nice": False, "zero": False, "reverse": True}, "axis": None}
    layers: list[dict[str, Any]] = [
        {
            "data": {"values": cells},
            "mark": {"type": "rect", "cornerRadius": fr.size(1.5)},
            "encoding": {"x": x, "x2": {"field": "x2"}, "y": y, "y2": {"field": "y2"}, "color": _color()},
        },
        {
            "data": {"values": legend},
            "mark": {"type": "point", "shape": "square", "filled": True, "opacity": 1, "size": round(fr.size(14) ** 2, 1)},
            "encoding": {"x": x, "y": y, "color": _color()},
        },
        {
            "data": {"values": legend},
            "mark": text_mark(fr, 22, 900, align="left", baseline="middle", dx=fr.size(16)),
            "encoding": {"x": x, "y": y, "text": {"field": "share_text"}, "color": _color("text_color")},
        },
        {
            "data": {"values": legend},
            "mark": text_mark(fr, LABEL, 400, align="left", baseline="middle", dx=round(fr.size(16) + share_w + fr.size(10), 1)),
            "encoding": {"x": x, "y": y, "text": {"field": "label_text"}, "color": _color("text_color")},
        },
    ]
    if foot:
        layers.append(foot)
    return assemble(fill, look, fr, title, rows, {"layer": layers}, canvas=canvas)


# -- the registry -----------------------------------------------------------------------------------------------------

RECIPES: dict[str, Recipe] = {
    r.id: r
    for r in (
        Recipe(
            "ranked_bar",
            "Ranked bars",
            "compare one number across 3-12 things and say which leads (latency by provider, accuracy by model).",
            "one row per label (label = the thing, value = its number); series empty.",
            ranked_bar,
        ),
        Recipe(
            "lollipop",
            "Lollipop",
            "the same as ranked bars when there are many items (8-20) or the values sit close together.",
            "one row per label; series empty.",
            lollipop,
        ),
        Recipe(
            "line_annotated",
            "Annotated line",
            "a trend over time or steps, one to five lines, with one moment worth calling out.",
            "label = the x position in order (a date, a version, an epoch), series = the line, value = y. Put a "
            "`note` on the one point to call out, or name its label in `highlight` with an `annotation`.",
            line_annotated,
        ),
        Recipe(
            "slope",
            "Slope",
            "how 3-10 things changed between exactly two moments (before vs after, 2023 vs 2025).",
            "two rows per label (label = the thing), series = the two moments (the earlier one first), value = the number.",
            slope,
        ),
        Recipe(
            "dumbbell",
            "Dumbbell",
            "the gap between two values for each of 3-12 things (baseline vs fine-tuned, list price vs paid).",
            "two rows per label, series = the two conditions (the reference first, the one the post is about second).",
            dumbbell,
        ),
        Recipe(
            "stacked_100",
            "100% stacked bars",
            "how a whole splits into 2-5 parts for each of 2-8 groups (share of time spent, mix of request types).",
            "label = the group (a bar), series = the part, value = its amount (code turns them into shares).",
            stacked_100,
        ),
        Recipe(
            "diverging",
            "Diverging bars",
            "values that go both ways around zero (survey agree vs disagree, gains vs losses, before/after deltas).",
            "one signed value per label; or for a survey, series = each answer with disagreeing answers as negative "
            "values, listed from the most negative to the most positive.",
            diverging,
        ),
        Recipe(
            "small_multiples",
            "Small multiples",
            "the same trend for 3-9 things side by side, when one chart with every line would tangle.",
            "label = the x position in order, series = the panel, value = y (every panel uses the same x labels).",
            small_multiples,
        ),
        Recipe(
            "heatmap",
            "Heatmap",
            "a grid of numbers where the pattern matters more than any one cell (model x task scores, hour x day).",
            "label = the row, series = the column, value = the cell (fill every cell; at most 60).",
            heatmap,
        ),
        Recipe(
            "bullet",
            "Bullet",
            "actual vs target for 2-8 metrics or teams (SLOs, budget vs spend, eval score vs bar).",
            'per label one row with the actual value (series empty) and one row with series "target".',
            bullet,
        ),
        Recipe(
            "waterfall",
            "Waterfall",
            "how a starting number becomes an ending one through additions and cuts (token cost per step, a budget, a funnel of changes).",
            'rows in order: the start with series "total", then each change as a signed value (series empty), then '
            'the end with series "total" (code draws it at the running sum).',
            waterfall,
        ),
        Recipe(
            "waffle",
            "Waffle",
            "one whole split into 2-6 parts when the share itself is the story (3 in 10 runs fail, where the hours go).",
            "one row per part (label = the part, value = its amount or percent; code rounds to 100 squares).",
            waffle,
        ),
    )
}


def menu() -> str:
    """The recipe menu for a prompt, one line per recipe."""
    return "\n".join(r.line() for r in RECIPES.values())


def recipe_line(recipe_id: str) -> str:
    """The prompt's `$recipe_line` for one recipe: what it is, when to use it and its data shape."""
    r = RECIPES[recipe_id]
    return f"`{r.id}`: {r.name}. Use when {r.use_when} Data shape: {r.shape} Set `chart.recipe` to `{r.id}`."


def problems(fill: ChartRecipe) -> list[str]:
    """What stops this fill from being drawn as its recipe (empty when it can be drawn). Quoted to Claude for a retry."""
    labels, series = _labels(fill), _series(fill)
    table = _table(fill)
    out: list[str] = []
    r = fill.recipe
    if not labels:
        return ["Every row needs a `label`."]
    if r in ("ranked_bar", "lollipop", "diverging", "waffle") and r != "diverging" and len(labels) < 2:
        out.append(f"A {RECIPES[r].name.lower()} chart needs at least two labels.")
    if r == "line_annotated" and len(labels) < 2:
        out.append("A line needs at least two x positions (labels), in order.")
    if r in ("slope", "dumbbell"):
        if len(series) < 2:
            out.append(f"A {r} chart needs two series (the two moments or conditions), each label having a value for both.")
        elif not any((label, series[0]) in table and (label, series[1]) in table for label in labels):
            out.append(f"No label has a value for both `{series[0]}` and `{series[1]}`.")
    if r == "stacked_100":
        if not series:
            out.append("A 100% stacked chart needs a `series` per part.")
        elif any(d.value < 0 for d in fill.data):
            out.append("A 100% stacked chart needs amounts of zero or more.")
        elif any(sum(max(0.0, table.get((label, s), 0.0)) for s in series) <= 0 for label in labels):
            out.append("Every group of a 100% stacked chart needs a positive total.")
    if r == "small_multiples":
        if not 2 <= len(series) <= 12:
            out.append("Small multiples need 2-12 panels (series).")
        elif len(labels) < 2:
            out.append("Each panel needs at least two x positions (labels).")
    if r == "heatmap" and (len(series) < 2 or len(labels) < 2):
        out.append("A heatmap needs at least two rows (labels) and two columns (series).")
    if r == "bullet":
        actual = [d for d in fill.data if not _is_target(d.series)]
        if not actual:
            out.append('A bullet chart needs the actual values (series empty) next to the rows with series "target".')
        elif not any(_is_target(d.series) for d in fill.data):
            out.append('A bullet chart needs at least one row with series "target".')
    if r == "waterfall" and len(fill.data) < 2:
        out.append("A waterfall needs a start and at least one change.")
    if r == "waffle":
        if any(d.value < 0 for d in fill.data):
            out.append("A waffle needs amounts of zero or more.")
        elif sum(v for _, v in _one_per_label(fill)) <= 0:
            out.append("A waffle needs a positive total.")
        if len(labels) > 8:
            out.append("A waffle reads with at most 8 parts; merge the small ones into 'Other'.")
    return out


# -- build, read back, rebuild ----------------------------------------------------------------------------------------


def build(fill: ChartRecipe, scheme: Scheme, width: int = DEFAULT_CANVAS[0], height: int = DEFAULT_CANVAS[1]) -> dict[str, Any]:
    """The Vega-Lite spec for a filled recipe on a ``width`` x ``height`` px canvas (rendered at ``vega_to_png``'s
    scale 2). Raises :class:`ImageProviderError` with the reasons when the fill does not fit its recipe."""
    register_fonts()
    recipe = RECIPES.get(fill.recipe)
    if recipe is None:
        raise ImageProviderError(f"Unknown chart recipe `{fill.recipe}`; use one of: {', '.join(RECIPES)}.")
    found = problems(fill)
    if found:
        raise ImageProviderError("\n".join(found))
    look = Look(scheme)
    fr = frame(width, height)
    return recipe.builder(fill, look, fr, (width, height))


def recipe_of(spec: dict[str, Any] | str | None) -> ChartRecipe | None:
    """The recipe fill stored in a Vega-Lite spec's ``usermeta`` (None for a freehand chart or anything unreadable)."""
    if isinstance(spec, str):
        try:
            spec = json.loads(spec)
        except (TypeError, ValueError):
            return None
    if not isinstance(spec, dict):
        return None
    meta = spec.get("usermeta")
    fill = meta.get("recipe") if isinstance(meta, dict) else None
    if not isinstance(fill, dict):
        return None
    try:
        return ChartRecipe.model_validate(fill)
    except ValueError:
        return None


def canvas_of(spec: dict[str, Any] | str | None) -> tuple[int, int] | None:
    """The canvas a recipe chart was built for (from ``usermeta``)."""
    if isinstance(spec, str):
        try:
            spec = json.loads(spec)
        except (TypeError, ValueError):
            return None
    meta = spec.get("usermeta") if isinstance(spec, dict) else None
    size = meta.get("canvas") if isinstance(meta, dict) else None
    if isinstance(size, list) and len(size) == 2 and all(isinstance(v, int | float) and v > 0 for v in size):
        return int(size[0]), int(size[1])
    return None


def rebuild(spec: dict[str, Any] | str, scheme: Scheme, width: int | None = None, height: int | None = None) -> dict[str, Any] | None:
    """A recipe chart built again from its stored fill: new colors, or a new shape when ``width``/``height`` are given
    (else the canvas it was built for). None when the spec is not a recipe chart."""
    fill = recipe_of(spec)
    if fill is None:
        return None
    size = (width, height) if width and height else canvas_of(spec) or DEFAULT_CANVAS
    return build(fill, scheme, int(size[0]), int(size[1]))


__all__ = [
    "RECIPES",
    "Recipe",
    "build",
    "canvas_of",
    "menu",
    "problems",
    "rebuild",
    "recipe_line",
    "recipe_of",
    "waffle_counts",
    "waterfall_steps",
]
