"""The value diagrams: what one total is made of (``treemap``), how a population narrows step by step (``subset``) and
how amounts move from sources to destinations (``sankey``).

Claude writes the labels and the numbers; code owns the geometry (squarified cells, nested squares, stacked bands),
so every area and band width is proportional to its value. The layout functions (``treemap_cells``, ``subset_sides``,
``sankey_layout``) are pure geometry and tested on their own. Nothing here calls a model.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass, field

from inferno_ghostwriter.images.diagrams.board import BLACK, MARGIN, WHITE, Board, Box, fmt, pick, pill, style
from inferno_ghostwriter.images.diagrams.specs import Flow, Sankey, Subset, Treemap
from inferno_ghostwriter.images.palettes import mix

CURRENCY = ("$", "€", "£", "¥", "₹")


def amount(value: float, unit: str) -> str:
    """A value with its unit: a currency sign goes before the number ("$48,200"), anything else after ("91%", "12 ms")."""
    sign = unit.strip()
    if sign in CURRENCY:
        return f"-{sign}{fmt(-value)}" if value < 0 else f"{sign}{fmt(value)}"
    return f"{fmt(value)}{unit}"


def share(part: float, whole: float) -> str:
    """``part`` of ``whole`` as a short percentage ("26%", "0.4%", "<0.1%")."""
    if whole <= 0:
        return "0%"
    x = part / whole
    if x <= 0:
        return "0%"
    if x >= 0.0995:
        return f"{x:.0%}"
    if x >= 0.001:
        return f"{x * 100:.1f}%".replace(".0%", "%")
    return "<0.1%"


def strong(b: Board) -> str:
    """The one focus colour, the same strong ramp colour a slide's focus gets."""
    return b.colors.solid(b.colors.at(0.55))


# -- treemap ----------------------------------------------------------------------------------------------------------


def _worst(row: Sequence[float], short: float) -> float:
    total = sum(row)
    return max(max(short * short * a / (total * total), total * total / (short * short * a)) for a in row)


def squarify(values: Sequence[float], box: Box) -> list[Box]:
    """Squarified treemap cells (Bruls, Huizing and van Wijk) for ``values`` sorted largest first, tiling ``box`` with
    each cell's area proportional to its value."""
    x, y, w, h = box
    total = sum(values)
    if total <= 0 or w <= 0 or h <= 0:
        return [(x, y, 0.0, 0.0) for _ in values]
    rest = [v * w * h / total for v in values]
    out: list[Box] = []
    while rest:
        short = min(w, h)
        row = [rest[0]]
        while len(row) < len(rest) and _worst([*row, rest[len(row)]], short) <= _worst(row, short):
            row.append(rest[len(row)])
        size = sum(row)
        last = len(row) == len(rest)
        if w >= h:  # a column down the left side
            cw = w if last else size / h
            yy = y
            for a in row:
                ch = a / cw
                out.append((x, yy, cw, ch))
                yy += ch
            x, w = x + cw, w - cw
        else:  # a row along the top
            rh = h if last else size / w
            xx = x
            for a in row:
                rw = a / rh
                out.append((xx, y, rw, rh))
                xx += rw
            y, h = y + rh, h - rh
        rest = rest[len(row) :]
    return out


def treemap_cells(values: Sequence[float], box: Box) -> list[Box]:
    """One cell per value, in the order given (zero and negative values get an empty cell)."""
    order = sorted(range(len(values)), key=lambda i: -max(0.0, values[i]))
    cells = squarify([max(0.0, values[i]) for i in order], box)
    out: list[Box] = [(box[0], box[1], 0.0, 0.0)] * len(values)
    for i, cell in zip(order, cells, strict=True):
        out[i] = cell
    return out


TINY_W, TINY_H = 104.0, 62.0
"""A cell smaller than this carries only a number; its label sits in the key under the map."""


def treemap(b: Board, s: Treemap, top: float) -> None:
    """Squarified cells on a card, each sized by its value, with label, value and share inside; the highlight in the
    strong colour, the rest in ramp tints; parts too small to label get a number and a line in a key under the map."""
    c = b.colors
    n = len(s.parts)
    values = [max(0.0, p.value) for p in s.parts]
    total = sum(values)
    hi = pick(s.highlight, n)
    focus = strong(b)
    card: Box = (MARGIN, top, b.width - 2 * MARGIN, b.height - 76 - top)
    b.rect(card, c.card, rx=30, shadow="soft")
    x0, y0, cw, ch = card
    pad = 30.0
    head = 64.0
    # The whole on top: the sum big, what it is beside it.
    big = amount(total, s.unit)
    head_style = style("heavy", c.ink, 44, 1.0)
    fitted = b.fit(big, cw * 0.5, 54, head_style)
    b.text((x0 + pad, y0 + pad - 4, fitted.width + 4, 54), big, head_style, align="left")
    whole = s.whole.strip() or "in total"
    b.text(
        (x0 + pad + fitted.width + 20, y0 + pad + 4, cw - 2 * pad - fitted.width - 20, 44), whole, style("bold", c.muted, 28), align="left"
    )
    area: Box = (x0 + pad, y0 + pad + head, cw - 2 * pad, ch - 2 * pad - head)
    cells = treemap_cells(values, area)
    tiny = [i for i in range(n) if cells[i][2] < TINY_W or cells[i][3] < TINY_H]
    key_h = 58.0
    if tiny:  # make room for the key and lay the cells out again
        area = (area[0], area[1], area[2], area[3] - key_h)
        cells = treemap_cells(values, area)
        tiny = [i for i in range(n) if cells[i][2] < TINY_W or cells[i][3] < TINY_H]
    ranked = sorted((i for i in range(n) if i != hi), key=lambda i: -values[i])
    fills: dict[int, str] = {}
    for r, i in enumerate(ranked):
        t = r / max(1, len(ranked) - 1)
        fills[i] = c.tint(c.at(0.1 + 0.75 * t), (0.5 + 0.22 * t) if not c.dark else (0.42 + 0.2 * t))
    if hi is not None:
        fills[hi] = focus
    gap = 4.0
    tags: dict[int, int] = {i: k + 1 for k, i in enumerate(tiny)}
    for i, part in enumerate(s.parts):
        x, y, w, h = cells[i]
        if w <= 0 or h <= 0:
            continue
        box: Box = (x + gap, y + gap, w - 2 * gap, h - 2 * gap)
        fill = fills[i]
        b.rect(box, fill, rx=min(14.0, box[2] / 4, box[3] / 4), shadow="lift" if i == hi else "")
        ink = c.on(fill)
        soft = mix(WHITE, BLACK, 0.12) if ink == WHITE else mix(ink, WHITE, 0.3)  # quieter words: share, note
        bx, by, bw, bh = box
        figure = f"{amount(part.value, s.unit)} · {share(values[i], total)}"
        if i in tags:
            if bw >= 30 and bh >= 30:
                radius = min(15.0, bw / 2 - 3, bh / 2 - 3)
                b.circle(bx + bw / 2, by + bh / 2, radius, c.card)
                b.text((bx + bw / 2 - radius, by + bh / 2 - radius, 2 * radius, 2 * radius), str(tags[i]), style("heavy", c.ink, 20))
            continue
        if bw >= 240 and bh >= 170:
            label_style = style("bold", ink, 32, 1.08)
            lab = b.fit(part.label, bw - 44, 76, label_style)
            b.text((bx + 22, by + 20, bw - 44, 76), part.label, label_style, align="left", valign="top", group="tm-big")
            vy = by + 20 + lab.height + 8
            b.text((bx + 22, vy, bw - 44, 58), amount(part.value, s.unit), style("heavy", ink, 50, 1.0), align="left", group="tm-value")
            b.text((bx + 22, vy + 62, bw - 44, 30), f"{share(values[i], total)} of the total", style("bold", soft, 22), align="left")
            room = by + bh - 18 - (vy + 104)
            if part.note and room >= 52:
                b.text(
                    (bx + 22, by + bh - 18 - min(room, 92), bw - 44, min(room, 92)),
                    part.note,
                    style("regular", soft, 23, 1.22),
                    align="left",
                    valign="bottom",
                )
        elif bw >= 150 and bh >= 92:
            b.text((bx + 16, by + 14, bw - 32, bh - 28 - 34), part.label, style("bold", ink, 26, 1.08), align="left", valign="top")
            b.text((bx + 16, by + bh - 14 - 30, bw - 32, 30), figure, style("bold", soft, 21), align="left")
        else:
            b.text((bx + 10, by + 8, bw - 20, bh - 16 - 24), part.label, style("bold", ink, 20, 1.05), align="left", valign="top")
            b.text((bx + 10, by + bh - 8 - 22, bw - 20, 22), share(values[i], total), style("bold", soft, 18), align="left")
    if tiny:
        ky = area[1] + area[3] + 14
        kw = area[2] / max(len(tiny), 2)
        for k, i in enumerate(tiny):
            kx = area[0] + k * kw
            b.circle(kx + 16, ky + key_h / 2 - 4, 15, fills[i], stroke=c.edge, stroke_width=2)
            b.text((kx + 1, ky + key_h / 2 - 19, 30, 30), str(k + 1), style("heavy", c.on(fills[i]), 20))
            text = f"{s.parts[i].label} · {amount(s.parts[i].value, s.unit)} · {share(values[i], total)}"
            b.text((kx + 42, ky + 2, kw - 56, key_h - 12), text, style("bold", c.ink, 22, 1.05), align="left", group="tm-key")


# -- subset -----------------------------------------------------------------------------------------------------------


def kept_values(values: Sequence[float]) -> list[float]:
    """Each step's value, never more than the step before (a subset cannot outgrow its population) and never negative."""
    out: list[float] = []
    for v in values:
        v = max(0.0, v)
        out.append(min(v, out[-1]) if out else v)
    return out


def subset_sides(values: Sequence[float], size: float, *, step: float = 12.0) -> list[float]:
    """Side lengths of the nested squares: the first is ``size`` and each square's area is proportional to its value,
    except that every square stays at least ``step`` px wider than the next (and the last at least ``step``), so a
    subset of a fraction of a percent still shows as its own square."""
    kept = kept_values(values)
    start = kept[0] if kept and kept[0] > 0 else 0.0
    true = [size * math.sqrt(v / start) if start else size for v in kept]
    sides = [0.0] * len(true)
    for i in reversed(range(len(true))):
        least = step if i == len(true) - 1 else sides[i + 1] + step
        sides[i] = min(size, max(true[i], least))
    return sides


def subset_cuts(values: Sequence[float]) -> list[float | None]:
    """The share each step keeps of the one before (None for the first step)."""
    kept = kept_values(values)
    return [None] + [kept[i] / kept[i - 1] if kept[i - 1] > 0 else 0.0 for i in range(1, len(kept))]


def subset(b: Board, s: Subset, top: float) -> None:
    """Nested squares sharing one corner, each the area of what is left after a step, with a row per step on the right
    (value, share of the step before and of the start); the band the highlighted step cut away is the strong colour."""
    c = b.colors
    n = len(s.steps)
    kept = kept_values([st.value for st in s.steps])
    cuts = subset_cuts(kept)
    start = kept[0]
    hi = pick(s.highlight, n)
    if hi is None:
        hi = min(range(1, n), key=lambda i: cuts[i] or 0.0)
    focus = strong(b)
    bottom = b.height - 84
    size = min(bottom - top - 8, 600.0)
    sx = MARGIN + 24.0
    sides = subset_sides(kept, size)
    fills = [c.card] + [
        c.tint(c.at(0.1 + 0.5 * i / (n - 1)), (0.86 - 0.4 * i / (n - 1)) if not c.dark else (0.72 - 0.3 * i / (n - 1))) for i in range(1, n)
    ]
    cut_band = hi - 1 if hi > 0 else 0  # the square whose visible band is what the highlighted step removed
    for i, side in enumerate(sides):
        fill = focus if i == cut_band else fills[i]
        b.rect(
            (sx, bottom - side, side, side),
            fill,
            rx=6,
            stroke=c.edge if i == 0 and fill == c.card else c.card if i else "",
            stroke_width=4 if i else 2,
            shadow="soft" if i == 0 else "",
        )
    # What the highlighted step removed, on a pill in the band it cut away: across its top, or down its right-hand leg
    # when the top is too thin; left out when neither holds it.
    if hi > 0:
        text = f"{amount(kept[hi - 1] - kept[hi], s.unit)} cut"
        need = b.fit(text, 1000, 30, style("bold", focus, 22)).width + 50
        outer, inner = sides[hi - 1], sides[hi]
        spot = None
        if outer - inner >= 58 and outer - 24 >= need:
            spot = (sx + outer / 2, bottom - inner - (outer - inner) / 2)
        elif outer - inner >= need + 16 and inner >= 58:
            spot = (sx + (outer + inner) / 2, bottom - inner / 2)
        if spot is not None:
            pill(b, spot[0], spot[1], text, size=22, fill=c.card, color=c.solid(focus), max_w=need + 2)
    rx = sx + size + 110
    rw = b.width - MARGIN - rx
    row = (bottom - top) / n
    block = min(row - 16, 132.0)
    value_style = style("heavy", c.ink, 38, 1.0)
    vh = block * 0.36
    vw = max(b.fit(amount(v, s.unit), 400, vh, value_style).width for v in kept) + 24
    for i, st in enumerate(s.steps):
        yc = top + row * (i + 0.5)
        y0 = yc - block / 2 + (0 if st.note else block * 0.13)
        corner = (sx + sides[i], bottom - sides[i])
        dot = focus if i == hi else c.muted if i == 0 else c.solid(c.at(0.1 + 0.5 * i / (n - 1)))
        ly = y0 + block * 0.15
        b.line(corner[0], corner[1], rx - 22, ly, c.faint, 3, dash="2 9")
        b.circle(corner[0], corner[1], 8, dot, stroke=c.card, stroke_width=3)
        b.circle(rx - 16, ly, 6, dot)
        ink = c.solid(focus) if i == hi else c.ink
        b.text((rx, y0, rw, block * 0.3), st.label, style("bold", ink, 30, 1.05), align="left", group="sub-labels")
        vy = y0 + block * 0.32
        b.text((rx, vy, vw, vh), amount(kept[i], s.unit), style("heavy", ink, 38, 1.0), align="left", group="sub-values")
        cut = cuts[i]
        meta = (
            ["where it starts"]
            if cut is None
            else [f"{share(kept[i], kept[i - 1])} of the step before", f"{share(kept[i], start)} of the start"]
        )
        meta_style = style("bold" if i == hi else "regular", c.solid(focus) if i == hi else c.muted, 20, 1.0)
        for j, line in enumerate(meta):
            my = vy + (vh - len(meta) * vh * 0.46) / 2 + j * vh * 0.46
            b.text((rx + vw, my, rw - vw, vh * 0.46), line, meta_style, align="left", group="sub-meta")
        if st.note:
            b.text((rx, y0 + block * 0.72, rw, block * 0.28), st.note, style("regular", c.muted, 22), align="left", group="sub-notes")


# -- sankey -----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class SankeyBar:
    """One node as drawn: its index in ``nodes``, its column (0 = left, after empty columns are closed up) and its box."""

    node: int
    label: str
    column: int
    x: float
    y: float
    w: float
    h: float
    value: float


@dataclass(frozen=True)
class Band:
    """One flow as drawn: where it leaves its source bar (``sy0``-``sy1`` at ``sx``) and reaches its target (``ty0``-``ty1``)."""

    flow: int
    source: int
    target: int
    sx: float
    sy0: float
    sy1: float
    tx: float
    ty0: float
    ty1: float

    @property
    def width(self) -> float:
        return self.sy1 - self.sy0


@dataclass
class SankeyLayout:
    bars: list[SankeyBar] = field(default_factory=list)
    bands: list[Band] = field(default_factory=list)
    columns: int = 0
    scale: float = 0.0
    totals: list[float] = field(default_factory=list)

    def bar(self, node: int) -> SankeyBar:
        return next(b for b in self.bars if b.node == node)


def _find(labels: Sequence[str], name: str) -> int | None:
    """The node a flow names: the exact label first, then the same words ignoring case and spacing."""
    if name in labels:
        return labels.index(name)
    key = " ".join(name.split()).casefold()
    return next((i for i, label in enumerate(labels) if " ".join(label.split()).casefold() == key), None)


def sankey_links(s: Sankey) -> tuple[list[tuple[int, int, int]], dict[int, int]]:
    """The flows code can draw, as (flow, source node, target node), and each used node's column after empty columns
    are closed up. A flow is dropped when it names no node, carries nothing or does not go to the very next column."""
    labels = [n.label for n in s.nodes]
    links: list[tuple[int, int, int]] = []
    for f, flow in enumerate(s.flows):
        a, z = _find(labels, flow.source), _find(labels, flow.target)
        if a is None or z is None or a == z or flow.value <= 0 or s.nodes[z].column <= s.nodes[a].column:
            continue
        links.append((f, a, z))
    for _ in range(3):  # closing up columns can turn a skipping flow into a next-column one, or leave a node unused
        used = sorted({s.nodes[i].column for _, a, z in links for i in (a, z)})
        column = {i: used.index(s.nodes[i].column) for _, a, z in links for i in (a, z)}
        kept = [(f, a, z) for f, a, z in links if column[z] == column[a] + 1]
        if kept == links:
            return links, column
        links = kept
    used = sorted({s.nodes[i].column for _, a, z in links for i in (a, z)})
    return links, {i: used.index(s.nodes[i].column) for _, a, z in links for i in (a, z)}


def sankey_layout(s: Sankey, box: Box, *, bar_w: float = 24.0, gap: float = 30.0) -> SankeyLayout:
    """Node bars in columns across ``box`` (height by throughput, the larger of what comes in and what goes out, on one
    scale for every column) and one band per drawable flow, stacked top to bottom in the order of the other end."""
    links, column = sankey_links(s)
    if not links:
        return SankeyLayout()
    flows = s.flows
    inflow: dict[int, float] = {}
    outflow: dict[int, float] = {}
    for f, a, z in links:
        outflow[a] = outflow.get(a, 0.0) + flows[f].value
        inflow[z] = inflow.get(z, 0.0) + flows[f].value
    through = {i: max(inflow.get(i, 0.0), outflow.get(i, 0.0)) for i in column}
    k = max(column.values()) + 1
    members = [[i for i in range(len(s.nodes)) if column.get(i) == j] for j in range(k)]
    totals = [sum(through[i] for i in m) for m in members]
    x, y, w, h = box
    most = max(len(m) for m in members)
    scale = (h - gap * (most - 1)) / max(totals)
    bars: dict[int, SankeyBar] = {}
    for j, m in enumerate(members):
        bx = x + j * (w - bar_w) / (k - 1) if k > 1 else x
        height = totals[j] * scale + gap * (len(m) - 1)
        by = y + (h - height) / 2
        for i in m:
            bh = through[i] * scale
            bars[i] = SankeyBar(i, s.nodes[i].label, j, bx, by, bar_w, bh, through[i])
            by += bh + gap
    out_at = {i: bars[i].y for i in bars}
    in_at = {i: bars[i].y for i in bars}
    bands: dict[int, Band] = {}
    by_source = sorted(links, key=lambda link: (bars[link[1]].y, bars[link[2]].y))
    for f, a, _z in by_source:
        width = flows[f].value * scale
        bands[f] = Band(f, a, _z, bars[a].x + bar_w, out_at[a], out_at[a] + width, 0.0, 0.0, 0.0)
        out_at[a] += width
    for f, a, z in sorted(links, key=lambda link: (bars[link[2]].y, bars[link[1]].y)):
        width = flows[f].value * scale
        old = bands[f]
        bands[f] = Band(f, a, z, old.sx, old.sy0, old.sy1, bars[z].x, in_at[z], in_at[z] + width)
        in_at[z] += width
    ordered = sorted(bars.values(), key=lambda b: (b.column, b.y))
    return SankeyLayout(ordered, [bands[f] for f, _, _ in links], k, scale, totals)


def spread(centers: Sequence[float], height: float, lo: float, hi: float) -> list[float]:
    """Label centres moved apart just enough that blocks of ``height`` do not overlap, kept between ``lo`` and ``hi``."""
    out = list(centers)
    for i in range(len(out)):
        floor = lo + height / 2 if i == 0 else out[i - 1] + height
        out[i] = max(out[i], floor)
    for i in reversed(range(len(out))):
        ceiling = hi - height / 2 if i == len(out) - 1 else out[i + 1] - height
        out[i] = min(out[i], ceiling)
    return out


def _ribbon(band: Band) -> str:
    mx = (band.sx + band.tx) / 2
    return (
        f"M{band.sx:.1f},{band.sy0:.1f} C{mx:.1f},{band.sy0:.1f} {mx:.1f},{band.ty0:.1f} {band.tx:.1f},{band.ty0:.1f} "
        f"L{band.tx:.1f},{band.ty1:.1f} C{mx:.1f},{band.ty1:.1f} {mx:.1f},{band.sy1:.1f} {band.sx:.1f},{band.sy1:.1f} Z"
    )


def _along(band: Band, t: float) -> tuple[float, float]:
    """The centre line of a band at ``t`` (0 = source, 1 = target) on its cubic curve."""
    mx = (band.sx + band.tx) / 2
    u = 1 - t
    x = u**3 * band.sx + 3 * u * u * t * mx + 3 * u * t * t * mx + t**3 * band.tx
    ease = 3 * t * t - 2 * t**3
    sy, ty = (band.sy0 + band.sy1) / 2, (band.ty0 + band.ty1) / 2
    return x, sy + (ty - sy) * ease


SANKEY_LABEL_W = 250.0


def _overlaps(a: Box, z: Box) -> bool:
    return a[0] < z[0] + z[2] and z[0] < a[0] + a[2] and a[1] < z[1] + z[3] and z[1] < a[1] + a[3]


@dataclass(frozen=True)
class _NodeLabel:
    bar: SankeyBar
    box: Box  # the whole block: label on top, value under it
    align: str
    card: Box | None  # the pale card behind a middle column's label


def sankey(b: Board, s: Sankey, top: float) -> None:
    """Node bars in two or three columns joined by smooth bands as wide as the amounts they carry; node labels with
    their totals outside the bars, the highlighted flow in the strong colour with its value on a pill."""
    c = b.colors
    focus = strong(b)
    stages = [t.strip() for t in s.stages]
    header = 52.0 if any(stages) else 0.0
    bottom = b.height - 84
    box: Box = (MARGIN + SANKEY_LABEL_W, top + header + 10, b.width - 2 * MARGIN - 2 * SANKEY_LABEL_W, bottom - top - header - 10)
    lay = sankey_layout(s, box)
    if not lay.bars:
        return
    k = lay.columns
    hi = pick(s.highlight, len(s.flows))
    label_style = style("bold", c.ink, 26, 1.02)
    value_style = style("regular", c.muted, 20)

    def figure(bar: SankeyBar) -> str:
        if bar.value >= lay.totals[bar.column]:  # alone in its column: the share would only say 100%
            return amount(bar.value, s.unit)
        return f"{amount(bar.value, s.unit)} · {share(bar.value, lay.totals[bar.column])}"

    # Where each node's words go: outside on the left and right columns, on a card beside the bar in the middle one.
    labels: list[_NodeLabel] = []
    for j in range(k):
        col = [bar for bar in lay.bars if bar.column == j]
        block = min(74.0, (box[3] + 20) / len(col))
        centers = spread([bar.y + bar.h / 2 for bar in col], block, box[1] - 10, box[1] + box[3] + 10)
        for bar, cy in zip(col, centers, strict=True):
            lx: float
            lw: float
            if j == 0:
                lx, lw, align = MARGIN, bar.x - 18 - MARGIN, "right"
            elif j == k - 1:
                lx, lw, align = bar.x + bar.w + 18, b.width - MARGIN - (bar.x + bar.w + 18), "left"
            else:
                lx, lw, align = bar.x + bar.w + 14, (box[2] / (k - 1)) * 0.46, "left"
            spot: Box = (lx, cy - block / 2 + 2, lw, block - 4)
            card = None
            if 0 < j < k - 1:
                tw = max(b.fit(bar.label, lw, block * 0.56, label_style).width, b.fit(figure(bar), lw, block * 0.36, value_style).width)
                card = (lx - 8, spot[1], tw + 22, spot[3])
            labels.append(_NodeLabel(bar, spot, align, card))
    cards = [label.card for label in labels if label.card is not None]
    # Bars in deep ramp colours that stay clear of the focus colour, bands in pale tints of their source.
    tones = [c.at(t) for t in ((0.0, 0.2, 0.34) if k == 3 else (0.0, 0.3))[:k]]
    bar_color = {bar.node: tones[bar.column] for bar in lay.bars}
    for band in lay.bands:
        if band.flow != hi:
            b.path(_ribbon(band), fill=c.tint(bar_color[band.source], 0.7 if not c.dark else 0.55))
    for band in lay.bands:
        if band.flow == hi:
            b.path(_ribbon(band), fill=focus, shadow="lift")
    for bar in lay.bars:
        b.rect((bar.x, bar.y, bar.w, max(2.0, bar.h)), c.solid(bar_color[bar.node]), rx=min(6.0, bar.h / 2))
    for label in labels:
        if label.card is not None:
            b.rect(label.card, c.card, rx=10, opacity=0.92)
    # Words on bands: every labelled band thick enough to hold them, and the highlight always, on a pill slid along its
    # band to the first spot clear of the middle column's label cards.
    for band in lay.bands:
        flow: Flow = s.flows[band.flow]
        mx, my = _along(band, 0.5)
        if band.flow == hi:
            text = f"{flow.label.strip()} · {amount(flow.value, s.unit)}" if flow.label.strip() else amount(flow.value, s.unit)
            max_w = (band.tx - band.sx) * 0.8
            pw = min(max_w, b.fit(text, max_w - 44, 30, style("bold", focus, 22)).width + 46)
            for t in (0.5, 0.62, 0.38, 0.72, 0.28, 0.8):
                mx, my = _along(band, t)
                if not any(_overlaps((mx - pw / 2 - 6, my - 27, pw + 12, 54), card) for card in cards):
                    break
            pill(b, mx, my, text, size=22, fill=c.card, color=c.solid(focus), stroke=focus, max_w=max_w)
        elif flow.label.strip() and band.width >= 30:
            span = (band.tx - band.sx) * 0.5
            b.text((mx - span / 2, my - 14, span, 28), flow.label, style("bold", c.ink, 19), group="sk-bands")
    # Column headers.
    for j in range(min(k, len(stages))):
        if not stages[j]:
            continue
        bar = next(x for x in lay.bars if x.column == j)
        hs = style("bold", c.muted, 22)
        if j == 0:
            b.text((bar.x + bar.w - 260, top, 260, 36), stages[j].upper(), hs, align="right", group="sk-head")
        elif j == k - 1:
            b.text((bar.x, top, 260, 36), stages[j].upper(), hs, align="left", group="sk-head")
        else:
            b.text((bar.x + bar.w / 2 - 150, top, 300, 36), stages[j].upper(), hs, group="sk-head")
    involved = set(next(((band.source, band.target) for band in lay.bands if band.flow == hi), ()))
    for label in labels:
        bar = label.bar
        x, y, w, h = label.box
        ink = c.solid(focus) if bar.node in involved else c.ink
        lh = (h + 4) * 0.56
        b.text((x, y, w, lh), bar.label, style("bold", ink, 26, 1.02), align=label.align, valign="bottom", group=f"sk-label{bar.column}")
        b.text((x, y + lh + 2, w, (h + 4) * 0.36), figure(bar), value_style, align=label.align, valign="top", group="sk-values")
