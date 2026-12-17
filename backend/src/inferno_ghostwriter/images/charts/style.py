"""The house look of a recipe chart: colors from the post's scheme, Inter type measured before it is placed, and the
layout arithmetic (title block, label axis, room for direct labels) that lets every recipe precompute its geometry.

Vega-Lite does not count marks outside the plot when it fits a chart to its size, so every direct label that sits
past a bar end, a line end or below the plot gets its room here, measured with the same font files Vega draws with.
"""

from __future__ import annotations

import contextlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import cache, cached_property
from typing import Any

import vl_convert as vlc

from inferno_ghostwriter.images.charts.specs import ChartRecipe
from inferno_ghostwriter.images.diagrams.board import Colors
from inferno_ghostwriter.images.memes.text import load_font
from inferno_ghostwriter.images.opening.charts import fmt_value, nice_ticks
from inferno_ghostwriter.images.palettes import Scheme, mix
from inferno_ghostwriter.images.render import FONT_DIR, ILLUSTRATIVE

# vega_to_png renders at scale 2, so a 1600x900 canvas is an 800x450 Vega-Lite chart.
SCALE = 2
FONT = "Inter"
# Type sizes at an 800-unit-wide chart (1600 px); every size scales with the chart's width so a square or portrait
# chart reads the same once a post column shrinks it.
TITLE, SUBTITLE, LABEL, VALUE, SMALL, NOTE = 23.0, 14.5, 14.0, 14.0, 12.5, 13.5

_fonts_registered = False


def register_fonts() -> None:
    """Teach the chart engine the bundled Inter files, so charts look the same on every machine (once per process)."""
    global _fonts_registered
    if not _fonts_registered:
        # A missing font only changes the look, never the chart.
        with contextlib.suppress(Exception):
            vlc.register_font_directory(str(FONT_DIR))
        _fonts_registered = True


# -- text -------------------------------------------------------------------------------------------------------------

_ROLE = {400: "regular", 700: "bold", 900: "heavy"}
_MEASURE_AT = 8


@cache
def text_width(text: str, size: float, weight: int = 400) -> float:
    """The width of ``text`` set in Inter at ``size`` (Vega units), measured with the bundled font."""
    if not text:
        return 0.0
    font = load_font(_ROLE.get(weight, "regular"), max(1, round(size * _MEASURE_AT)))
    return float(font.getlength(text)) / _MEASURE_AT


def wrap(text: str, size: float, weight: int, width: float, max_lines: int = 2) -> list[str]:
    """Break ``text`` into lines no wider than ``width``; the last line takes what is left (ellipsis when it overflows)."""
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    line = words[0]
    for word in words[1:]:
        if text_width(f"{line} {word}", size, weight) <= width:
            line = f"{line} {word}"
        else:
            lines.append(line)
            line = word
    lines.append(line)
    if len(lines) > max_lines:
        kept = lines[: max_lines - 1]
        rest = " ".join(lines[max_lines - 1 :])
        while rest and text_width(rest + "…", size, weight) > width:
            rest = rest[:-1].rstrip()
        lines = [*kept, rest + "…"]
    return lines


def widest(lines: Iterable[str], size: float, weight: int = 400) -> float:
    return max((text_width(line, size, weight) for line in lines), default=0.0)


_TIGHT_UNITS = ("k", "K", "M", "B", "x", "×", "pp")


def fmt(value: float, unit: str = "", *, signed: bool = False) -> str:
    """A number as the chart prints it: "42%", "118 ms", "$1.65", "128k", "+12"."""
    unit = unit.strip()
    if unit in _TIGHT_UNITS:
        if value == 0:
            return "0"
        return fmt_value(value, "", signed=signed) + unit
    if unit.startswith(("$", "€", "£")) and not float(value).is_integer() and abs(value) < 100:
        sign = "+" if signed and value > 0 else "-" if value < 0 else ""
        return f"{sign}{unit[0]}{abs(value):,.2f}{unit[1:]}"
    return fmt_value(value, unit, signed=signed)


def js(value: Any) -> str:
    """A Python value as a Vega expression literal."""
    return json.dumps(value, ensure_ascii=False)


def norm(text: str) -> str:
    return " ".join(text.split()).casefold()


# -- colors -----------------------------------------------------------------------------------------------------------


@dataclass
class Look:
    """Every color a recipe uses, from the post's scheme: one strong color for the focus, quiet neighbors for the rest."""

    scheme: Scheme
    c: Colors = field(init=False)

    def __post_init__(self) -> None:
        self.c = Colors(self.scheme)

    @property
    def dark(self) -> bool:
        return self.scheme.dark

    @property
    def bg(self) -> str:
        return self.scheme.bg

    @property
    def ink(self) -> str:
        return self.c.ink

    @cached_property
    def muted(self) -> str:
        """Secondary text: axis labels, the values of quiet marks."""
        return mix(self.ink, self.bg, 0.34)

    @cached_property
    def faint(self) -> str:
        return mix(self.ink, self.bg, 0.55)

    @cached_property
    def grid(self) -> str:
        return mix(self.bg, self.ink, 0.1 if self.dark else 0.085)

    @cached_property
    def rule(self) -> str:
        """Baselines and axis domains."""
        return mix(self.bg, self.ink, 0.34 if self.dark else 0.3)

    @cached_property
    def strong(self) -> str:
        """The one color the eye goes to first."""
        return self.c.solid(self.c.at(0.55))

    @cached_property
    def quiet(self) -> str:
        """Marks that are context, not the point: a gray with a breath of the ramp."""
        base = mix(self.bg, self.ink, 0.3 if self.dark else 0.2)
        return mix(base, self.c.at(0.4), 0.1)

    @cached_property
    def quiet_line(self) -> str:
        """Context lines need a touch more weight than context bars to read."""
        return mix(self.bg, self.ink, 0.42 if self.dark else 0.32)

    @cached_property
    def deep(self) -> str:
        """Totals and anchors: the deep end of the ramp."""
        return self.c.solid(self.c.at(0.08))

    @cached_property
    def contrast(self) -> str:
        """The other side of a diverging chart: the far end of the ramp from the strong color."""
        return self.c.solid(self.c.at(0.12 if self.scheme.ramp_id != "viridis" else 0.16))

    def wash(self, color: str, t: float = 0.55) -> str:
        """``color`` faded toward the background (the same mark, out of focus)."""
        return mix(color, self.bg, t)

    def series(self, n: int) -> list[str]:
        """``n`` distinct ramp colors for groups, the strong color first."""
        if n <= 1:
            return [self.strong]
        stops = [0.55, 0.1, 0.85, 0.32, 0.7, 0.2, 0.95, 0.45, 0.62, 0.02]
        return [self.c.solid(self.c.at(t)) for t in stops[:n]] if n <= len(stops) else self.c.seq(n)

    def ordered(self, n: int) -> list[str]:
        """``n`` ramp colors in ramp order, for groups that have an order (segments of a whole, survey answers)."""
        if n <= 1:
            return [self.strong]
        return [self.c.solid(self.c.at(0.04 + 0.86 * i / (n - 1))) for i in range(n)]

    def grays(self, n: int) -> list[str]:
        """``n`` quiet colors from light to darker, for the parts around a highlighted one."""
        if n <= 0:
            return []
        lo, hi = (0.14, 0.5) if not self.dark else (0.22, 0.56)
        return [mix(mix(self.bg, self.ink, lo + (hi - lo) * i / max(1, n - 1)), self.c.at(0.4), 0.1) for i in range(n)]

    def on(self, fill: str) -> str:
        return self.c.on(fill)


# -- the frame --------------------------------------------------------------------------------------------------------


@dataclass
class Frame:
    """The chart's size in Vega units and the padding around the plot."""

    width: float
    height: float
    left: float = 0.0
    right: float = 0.0
    top: float = 0.0
    bottom: float = 0.0
    # What the plot gives up inside the padding: axes and legends on each side, and the title block on top.
    axis_left: float = 0.0
    axis_bottom: float = 0.0
    axis_top: float = 0.0
    title_h: float = 0.0

    @property
    def fs(self) -> float:
        return self.width / 800

    def size(self, base: float) -> float:
        return round(base * self.fs, 2)

    @property
    def base_pad(self) -> float:
        return round(22 * self.fs, 1)

    def reserve(self, title_h: float, left: float = 0.0, bottom: float = 0.0, top: float = 0.0) -> tuple[float, float]:
        """Set aside room for the title and the axes; returns the plot's width and height."""
        self.title_h, self.axis_left, self.axis_bottom, self.axis_top = title_h, left, bottom, top
        return self.plot

    @property
    def plot(self) -> tuple[float, float]:
        return (
            max(40.0, self.width - self.left - self.right - self.axis_left),
            max(40.0, self.height - self.top - self.bottom - self.title_h - self.axis_top - self.axis_bottom),
        )

    def padding(self) -> dict[str, float]:
        """Vega padding around the plot: everything outside it (title, axes, direct labels) is drawn in here."""
        width, height = self.plot
        left = round(self.left + self.axis_left, 1)
        top = round(self.top + self.title_h + self.axis_top, 1)
        return {
            "left": left,
            "top": top,
            "right": round(self.width - left - round(width, 1), 1),
            "bottom": round(self.height - top - round(height, 1), 1),
        }


def frame(width: int, height: int) -> Frame:
    pad = round(22 * (width / SCALE) / 800, 1)
    return Frame(width / SCALE, height / SCALE, pad, pad, pad, pad)


# -- the title block --------------------------------------------------------------------------------------------------


@dataclass
class Title:
    spec: dict[str, Any] | None
    height: float


def title_block(fill: ChartRecipe, look: Look, fr: Frame, extra: Sequence[str] = ()) -> Title:
    """The headline, the subtitle and the Illustrative label, wrapped to the chart's width; ``height`` is what they
    take above the plot."""
    inner = fr.width - 2 * fr.base_pad
    t_size, s_size = fr.size(TITLE), fr.size(SUBTITLE)
    title_lines = wrap(fill.title.strip(), t_size, 900, inner, 2) if fill.title.strip() else []
    sub_lines: list[str] = []
    for text in (fill.subtitle, *extra):
        if text.strip():
            sub_lines += wrap(text.strip(), s_size, 400, inner, 2)
    if fill.data_is_illustrative and not any("illustrative" in line.lower() for line in [*title_lines, *sub_lines]):
        sub_lines.append(ILLUSTRATIVE)
    if not title_lines and not sub_lines:
        return Title(None, 0.0)
    t_lh, s_lh = round(t_size * 1.18, 2), round(s_size * 1.38, 2)
    gap, offset = fr.size(5), fr.size(18)
    spec: dict[str, Any] = {
        "text": title_lines or [""],
        "anchor": "start",
        "frame": "bounds",
        "font": FONT,
        "fontSize": t_size,
        "fontWeight": 900,
        "lineHeight": t_lh,
        "color": look.ink,
        "offset": offset,
        "subtitleFont": FONT,
        "subtitleFontSize": s_size,
        "subtitleFontWeight": 400,
        "subtitleLineHeight": s_lh,
        "subtitleColor": look.muted,
        "subtitlePadding": gap,
    }
    if sub_lines:
        spec["subtitle"] = sub_lines
    height = len(title_lines) * t_lh + (gap + len(sub_lines) * s_lh if sub_lines else 0) + offset
    return Title(spec, height)


# -- axes and room ----------------------------------------------------------------------------------------------------


def label_lines(labels: Sequence[str], size: float, weight_of: dict[str, int], width: float, max_lines: int = 2) -> dict[str, list[str]]:
    return {label: wrap(label, size, weight_of.get(label, 400), width, max_lines) for label in labels}


def label_expr(lines: dict[str, list[str]]) -> str | None:
    """A labelExpr that writes wrapped labels on several lines (None when every label fits on one)."""
    multi = {k: v for k, v in lines.items() if len(v) > 1 or v != [k]}
    if not multi:
        return None
    return f"({js(multi)})[datum.value] || datum.value"


def in_list(names: Iterable[str]) -> str:
    return f"indexof({js(list(names))}, datum.value) >= 0"


def band_axis(labels: Sequence[str], focus: set[str], look: Look, fr: Frame, *, max_frac: float = 0.3) -> tuple[dict[str, Any], float]:
    """A row-label axis (no line, no ticks; the focus rows in bold ink) and the width it takes."""
    size = fr.size(LABEL)
    weights = {label: 700 if label in focus else 400 for label in labels}
    lines = label_lines(labels, size, weights, fr.width * max_frac)
    pad = fr.size(10)
    width = max(widest(v, size, weights[k]) for k, v in lines.items()) + pad + 2
    axis: dict[str, Any] = {
        "title": None,
        "domain": False,
        "ticks": False,
        "grid": False,
        "labelPadding": pad,
        "labelFont": FONT,
        "labelFontSize": size,
        "labelLimit": fr.width * max_frac + 40,
        "labelLineHeight": round(size * 1.15, 2),
        "labelColor": {"condition": {"test": in_list(focus), "value": look.ink}, "value": mix(look.ink, look.bg, 0.15)},
        "labelFontWeight": {"condition": {"test": in_list(focus), "value": 700}, "value": 400},
    }
    expr = label_expr(lines)
    if expr:
        axis["labelExpr"] = expr
    return axis, width


def band_padding(n: int, plot: float, max_band: float, fill: float = 0.72) -> dict[str, float]:
    """Band paddings so a row is ``fill`` of its step, but never thicker than ``max_band``."""
    step = plot / max(1, n)
    band = min(step * fill, max_band)
    inner = max(0.08, min(0.9, 1 - band / step))
    return {"paddingInner": round(inner, 3), "paddingOuter": round(inner / 2, 3)}


def fit_domain(lo: float, hi: float, needs: Iterable[tuple[float, str, float]], plot: float) -> tuple[float, float]:
    """Widen [lo, hi] until each (value, side, px) has ``px`` of room on its ``side`` ("right" or "left") of the value."""
    needs = list(needs)
    if hi <= lo:
        hi = lo + 1
    for _ in range(40):
        moved = False
        for value, side, px in needs:
            room = plot - px
            if room <= plot * 0.25:
                room = plot * 0.25
            if side == "right":
                want = lo + (value - lo) * plot / room
                if want > hi + 1e-9:
                    hi, moved = want, True
            else:
                want = hi - (hi - value) * plot / room
                if want < lo - 1e-9:
                    lo, moved = want, True
        if not moved:
            break
    return lo, hi


def value_ticks(lo: float, hi: float, count: int = 4) -> list[float]:
    return [t for t in nice_ticks(lo, hi, count) if lo - 1e-9 <= t <= hi + 1e-9]


def tick_key(value: float) -> str:
    """How Vega writes a number as text (``datum.value + ''``)."""
    if float(value).is_integer():
        return str(int(value))
    return repr(float(value))


def value_axis(
    ticks: Sequence[float], unit: str, look: Look, fr: Frame, *, grid: bool = True, title: str = ""
) -> tuple[dict[str, Any], float]:
    """A quiet value axis: the given ticks with house number formats, light gridlines, no line, no ticks."""
    size = fr.size(SMALL)
    texts = {tick_key(t): fmt(t, unit) for t in ticks}
    axis: dict[str, Any] = {
        "values": list(ticks),
        "labelExpr": f"({js(texts)})[datum.value + ''] || datum.label",
        "domain": False,
        "ticks": False,
        "grid": grid,
        "gridColor": look.grid,
        "gridWidth": 1,
        "labelColor": look.muted,
        "labelFont": FONT,
        "labelFontSize": size,
        "labelPadding": fr.size(6),
        "title": title or None,
        "titleColor": look.muted,
        "titleFont": FONT,
        "titleFontSize": size,
        "titleFontWeight": 400,
    }
    width = widest(texts.values(), size) + fr.size(6) + (size * 1.6 if title else 0)
    return axis, width


def config(look: Look, fr: Frame) -> dict[str, Any]:
    return {
        "font": FONT,
        "view": {"stroke": None},
        "background": look.bg,
        "axis": {
            "labelFont": FONT,
            "titleFont": FONT,
            "labelColor": look.muted,
            "titleColor": look.muted,
            "domainColor": look.rule,
            "tickColor": look.rule,
            "gridColor": look.grid,
            "labelFontSize": fr.size(SMALL),
            "titleFontSize": fr.size(SMALL),
            "titleFontWeight": 400,
        },
        "legend": {
            "labelFont": FONT,
            "titleFont": FONT,
            "labelColor": look.ink,
            "labelFontSize": fr.size(SMALL),
            "titleColor": look.muted,
        },
        "header": {"labelFont": FONT, "titleFont": FONT},
        "text": {"font": FONT},
        "title": {"font": FONT, "color": look.ink, "anchor": "start"},
    }


def text_mark(fr: Frame, size: float = VALUE, weight: int = 400, **extra: Any) -> dict[str, Any]:
    return {"type": "text", "font": FONT, "fontSize": fr.size(size), "fontWeight": weight, **extra}


def assemble(
    fill: ChartRecipe,
    look: Look,
    fr: Frame,
    title: Title,
    rows: list[dict[str, Any]],
    body: dict[str, Any],
    *,
    canvas: tuple[int, int],
    fit: bool = True,
) -> dict[str, Any]:
    """The finished Vega-Lite spec: the rows inline (label, series, value and note first, so a CSV of them reads well),
    the house config, and the fill in ``usermeta`` so code can rebuild it in other colors or another shape."""
    spec: dict[str, Any] = {"$schema": "https://vega.github.io/schema/vega-lite/v5.json"}
    padding = fr.padding()
    if fit:
        # Every size is decided here (the size includes the padding, where titles, axes and direct labels sit), so the
        # picture is exactly the canvas: Vega's own fitting would shrink the plot for labels it already has room for.
        spec.update({"width": round(fr.width, 1), "height": round(fr.height, 1), "autosize": {"type": "none", "contains": "padding"}})
    else:
        spec["autosize"] = {"type": "pad"}
        padding = {"left": fr.left, "right": fr.right, "top": fr.top, "bottom": fr.bottom}
    spec["padding"] = padding
    spec["background"] = look.bg
    shift = round(fr.base_pad - padding["left"], 1) if fit else 0.0
    if title.spec is not None:
        spec["title"] = {**title.spec, "frame": "group", "dx": shift} if fit else title.spec
    for layer in body.get("layer", []):
        if layer.get("name") == "footnote":
            layer["mark"]["x"] = shift
        # A legend on top starts where the title starts, in the band reserved above the plot.
        legend = (layer.get("encoding", {}).get("color") or {}).get("legend")
        if fit and isinstance(legend, dict) and legend.get("orient") == "top":
            legend.update({"orient": "none", "legendX": shift, "legendY": -round(fr.axis_top - fr.size(4), 1)})
    spec["data"] = {"values": rows}
    spec.update(body)
    spec["config"] = config(look, fr)
    spec["usermeta"] = {"recipe": fill.model_dump(mode="json"), "canvas": list(canvas), "scheme": look.scheme.id}
    return spec


def base_row(d: Any) -> dict[str, Any]:
    return {"label": d.label.strip(), "series": d.series.strip(), "value": d.value, "note": d.note.strip()}
