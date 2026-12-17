"""Diagram templates for the relations the first nine could not show: a decision, a before/after, a loop, a
side-by-side comparison, a funnel and who-does-what lanes, plus the list layout for long step-by-step content.

Same rules as ``templates.py``: every string is fitted to its box before it is written, colors come only from the
scheme (``Colors``), and nothing here calls a model. The catalog (use-when lines, sizes) lives in ``templates.py``.
Templates whose height follows their content (a table grows by its rows) have a ``*_height`` function next to them.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence

from inferno_ghostwriter.images.diagrams.board import MARGIN, Board, Box, fmt, has_icon, pick, pill, style
from inferno_ghostwriter.images.diagrams.specs import (
    BeforeAfter,
    ComparisonTable,
    Cycle,
    DecisionTree,
    Funnel,
    Outcome,
    Pipeline,
    Swimlane,
    Timeline,
)
from inferno_ghostwriter.images.palettes import mix

TITLE_EXTRA = 94
"""How much lower the body starts when a diagram has a title (``board.frame``): content-sized boards grow by it."""


def _elbow(b: Board, x1: float, y1: float, x2: float, y2: float, color: str, width: float, *, mid: float) -> None:
    """A tree link: down from (x1, y1), sideways at ``mid``, down to (x2, y2), ending in an arrowhead."""
    if abs(x2 - x1) < 2:
        b.arrow(x1, y1, x2, y2, color, width)
        return
    d = 1.0 if x2 > x1 else -1.0
    r = max(2.0, min(16.0, abs(x2 - x1) / 2, mid - y1, (y2 - mid) / 2))
    b.path(
        f"M{x1:.1f},{y1:.1f} L{x1:.1f},{mid - r:.1f} Q{x1:.1f},{mid:.1f} {x1 + d * r:.1f},{mid:.1f} "
        f"L{x2 - d * r:.1f},{mid:.1f} Q{x2:.1f},{mid:.1f} {x2:.1f},{mid + r:.1f}",
        stroke=color,
        width=width,
    )
    b.arrow(x2, mid + r, x2, y2, color, width)


def _step_link(b: Board, x1: float, y1: float, x2: float, y2: float, color: str, width: float) -> None:
    """A lane link: right from (x1, y1), up or down in the gap, right into (x2, y2) with an arrowhead."""
    if abs(y2 - y1) < 2:
        b.arrow(x1, y1, x2, y2, color, width)
        return
    d = 1.0 if y2 > y1 else -1.0
    mx = x1 + (x2 - x1) * 0.36
    r = max(2.0, min(12.0, mx - x1, abs(y2 - y1) / 2))
    b.path(
        f"M{x1:.1f},{y1:.1f} L{mx - r:.1f},{y1:.1f} Q{mx:.1f},{y1:.1f} {mx:.1f},{y1 + d * r:.1f} "
        f"L{mx:.1f},{y2 - d * r:.1f} Q{mx:.1f},{y2:.1f} {mx + r:.1f},{y2:.1f}",
        stroke=color,
        width=width,
    )
    b.arrow(mx + r, y2, x2, y2, color, width)


# -- decision tree --------------------------------------------------------------------------------------------------


def decision_tree_height(s: DecisionTree) -> int:
    return (880 if any(br.children for br in s.branches) else 620) + (TITLE_EXTRA if s.title.strip() else 0)


def decision_tree(b: Board, s: DecisionTree, top: float) -> None:
    """A question on top, its answers as branches, each ending in an outcome card (or one follow-up question)."""
    c = b.colors
    deep = any(br.children for br in s.branches)
    leaves: list[Outcome] = [leaf for br in s.branches for leaf in (br.children or [br])]
    n = len(leaves)
    hi = pick(s.highlight, n)
    bottom = b.height - 84
    gap = 22.0
    cw = min(400.0, (b.width - 2 * MARGIN - (n - 1) * gap) / n)
    x0 = (b.width - (n * cw + (n - 1) * gap)) / 2
    root_h, ask_h = 96.0, 104.0
    levels = 2 if deep else 1
    leaf_h = min(250.0 if deep else 220.0, bottom - top - root_h - (ask_h if deep else 0) - levels * 96)
    space = (bottom - top - root_h - leaf_h - (ask_h if deep else 0)) / levels
    y_root, y_leaf = top, bottom - leaf_h
    y_ask = y_root + root_h + space
    cx = b.width / 2
    colors = c.seq(n)
    active = c.solid(colors[hi]) if hi is not None else ""

    def centre(first: int, count: int) -> float:
        return x0 + first * (cw + gap) + (count * cw + (count - 1) * gap) / 2

    # Links first (cards and answer pills sit on top of them).
    answers: list[tuple[float, float, str, bool]] = []
    cards: list[tuple[float, float, Outcome, int]] = []
    asks: list[tuple[float, float, str, bool]] = []
    k = 0
    for br in s.branches:
        count = max(1, len(br.children))
        bx = centre(k, count)
        on_path = hi is not None and k <= hi < k + count
        target = y_ask if br.children else y_leaf
        mid = y_root + root_h + space * 0.3
        _elbow(b, cx, y_root + root_h, bx, target - 4, active if on_path else c.faint, 5 if on_path else 3, mid=mid)
        answers.append((bx, mid + space * 0.7 * 0.42, br.answer, on_path))
        if br.children:
            asks.append((bx, min(count * cw + (count - 1) * gap, 460.0), br.label, on_path))
            for j, child in enumerate(br.children):
                lx = centre(k + j, 1)
                lit = hi == k + j
                mid2 = y_ask + ask_h + space * 0.3
                _elbow(b, bx, y_ask + ask_h, lx, y_leaf - 4, active if lit else c.faint, 5 if lit else 3, mid=mid2)
                answers.append((lx, mid2 + space * 0.7 * 0.42, child.answer, lit))
                cards.append((lx, y_leaf, child, k + j))
        else:
            cards.append((bx, y_leaf, br, k))
        k += count

    root = c.seq(3)[0]
    fitted = b.fit(s.question, 760, root_h - 28, style("heavy", c.on(root), 36, 1.08))
    rw = max(360.0, min(820.0, fitted.width + 96))
    b.rect((cx - rw / 2, y_root, rw, root_h), root, rx=root_h / 2, shadow="soft")
    b.text((cx - rw / 2 + 40, y_root + 12, rw - 80, root_h - 24), s.question, style("heavy", c.on(root), 36, 1.08))

    for bx, qw, label, on_path in asks:
        edge = active if on_path else c.solid(c.at(0.5))
        b.rect((bx - qw / 2, y_ask, qw, ask_h), c.card, rx=24, stroke=edge, stroke_width=4 if on_path else 3, shadow="lift")
        b.text((bx - qw / 2 + 24, y_ask + 12, qw - 48, ask_h - 24), label, style("bold", c.ink, 28, 1.1), group="asks")

    size, label_h = b.fit_many([leaf.label for leaf in leaves], cw - 48, 96, style("bold", c.ink, 30, 1.08))
    for lx, y, leaf, i in cards:
        lit = hi == i
        fill = colors[i] if lit else c.card
        ink = c.on(fill) if lit else c.ink
        x = lx - cw / 2
        b.rect((x, y, cw, leaf_h), fill, rx=22, shadow="soft")
        b.rect((x + 24, y + 22, 52, 7), c.on(fill) if lit else c.solid(colors[i]), rx=3.5)
        b.text((x + 24, y + 44, cw - 48, label_h), leaf.label, style("bold", ink, size, 1.08), align="left", valign="top")
        if leaf.note:
            ny = y + 44 + label_h + 10
            b.text(
                (x + 24, ny, cw - 48, y + leaf_h - 18 - ny),
                leaf.note,
                style("regular", mix(ink, fill, 0.15) if lit else c.muted, 23, 1.26),
                align="left",
                valign="top",
                group="note",
            )
        if lit:
            b.badge(x + cw - 8, y + 8, 24, ok=True, fill=c.solid(colors[i]))

    for ax, ay, answer, on_path in answers:
        if answer.strip():
            fill = active if on_path else c.card
            pill(
                b,
                ax,
                ay,
                answer,
                size=21,
                fill=fill,
                color=c.on(fill) if on_path else c.ink,
                stroke="" if on_path else c.edge,
                max_w=max(120.0, cw - 8),
                pad=16,
            )


# -- before / after ---------------------------------------------------------------------------------------------------


def before_after(b: Board, s: BeforeAfter, top: float) -> None:
    """Two panels: the old way muted on the left, the new way in color on the right, an arrow between them."""
    c = b.colors
    n = max(len(s.before.points), len(s.after.points))
    bottom = b.height - 80
    mid_w = 150.0
    pw = (b.width - 2 * MARGIN - mid_w) / 2
    y, ph = top + 4, bottom - top - 8
    xl, xr = float(MARGIN), MARGIN + pw + mid_w
    head = 96.0
    accent = c.at(0.62)
    solid = c.solid(accent)
    dull = mix(c.bg, c.card, 0.55)

    b.rect((xl, y, pw, ph), dull, rx=26, stroke=c.edge, stroke_width=2)
    b.rect((xr, y, pw, ph), c.card, rx=26, shadow="soft")
    b.rect((xr, y, pw, head), accent, rx=26)
    b.rect((xr, y + head - 30, pw, 30), accent)
    b.text((xl + 36, y + 16, pw - 130, head - 32), s.before.title, style("heavy", c.muted, 36, 1.05), align="left", group="heads")
    b.text((xr + 36, y + 16, pw - 130, head - 32), s.after.title, style("heavy", c.on(accent), 36, 1.05), align="left", group="heads")
    b.badge(xl + pw - 56, y + head / 2, 22, ok=False, fill=c.grey)
    b.badge(xr + pw - 56, y + head / 2, 22, ok=True, fill=c.seq(3)[0])
    b.line(xl + 30, y + head, xl + pw - 30, y + head, c.track, 3)

    rh = (ph - head - 16) / n
    tw = pw - 78 - 34
    for side, x, label_ink, note_ink in ((s.before, xl, c.muted, c.muted), (s.after, xr, c.ink, c.muted)):
        for i, point in enumerate(side.points[:n]):
            ry = y + head + 8 + i * rh
            if i:
                b.line(x + 30, ry, x + pw - 30, ry, c.track, 2)
            mark = c.grey if side is s.before else solid
            if not b.icon(point.icon, (x + 26, ry + rh / 2 - 20, 40, 40), c.solid(c.grey) if side is s.before else solid):
                b.circle(x + 46, ry + rh / 2, 10, mark)
            if point.note:
                b.text(
                    (x + 78, ry + 8, tw, rh * 0.44 - 8),
                    point.label,
                    style("bold", label_ink, 30, 1.05),
                    align="left",
                    valign="bottom",
                    group="labels",
                )
                b.text(
                    (x + 78, ry + rh * 0.44 + 4, tw, rh * 0.56 - 14),
                    point.note,
                    style("regular", note_ink, 24, 1.24),
                    align="left",
                    valign="top",
                    group="notes",
                )
            else:
                b.text((x + 78, ry + 8, tw, rh - 16), point.label, style("bold", label_ink, 30, 1.08), align="left", group="labels")

    cy = y + ph / 2
    b.arrow(xl + pw + 20, cy, xr - 16, cy, solid, 8)
    if s.change.strip():
        b.text((xl + pw + 6, cy - 112, mid_w - 12, 92), s.change, style("bold", c.ink, 23, 1.12), valign="bottom")


# -- cycle ----------------------------------------------------------------------------------------------------------


def _inside(x: float, y: float, box: Box, pad: float) -> bool:
    return box[0] - pad <= x <= box[0] + box[2] + pad and box[1] - pad <= y <= box[1] + box[3] + pad


def cycle(b: Board, s: Cycle, top: float) -> None:
    """Step cards around a ring, joined clockwise by arrows that close the loop; what the loop is sits in the middle."""
    c = b.colors
    n = len(s.steps)
    hi = pick(s.highlight, n)
    bottom = b.height - 76
    cw, ch = (372.0, 172.0) if n <= 4 else (322.0, 156.0)
    cx, cy = b.width / 2, top + (bottom - top) / 2 + 14
    rx = b.width / 2 - MARGIN - cw / 2 - 4
    ry = (bottom - top) / 2 - ch / 2 - 34
    colors = c.seq(n)

    def at(angle: float) -> tuple[float, float]:
        a = math.radians(angle)
        return cx + rx * math.sin(a), cy - ry * math.cos(a)

    points = [at(360 * i / n) for i in range(n)]
    boxes: list[Box] = [(px - cw / 2, py - ch / 2, cw, ch) for px, py in points]
    for i in range(n):
        a0, a1 = 360 * i / n, 360 * (i + 1) / n
        angles = [a0 + (a1 - a0) * k / 72 for k in range(73)]
        seen = [a for a in angles if not _inside(*at(a), boxes[i], 12) and not _inside(*at(a), boxes[(i + 1) % n], 12)]
        if len(seen) < 3:
            continue
        ink = c.solid(colors[i]) if not c.dark else colors[i]
        b.path("M" + " L".join(f"{x:.1f},{y:.1f}" for x, y in (at(a) for a in seen)), stroke=ink, width=6)
        a = seen[len(seen) // 2]
        (px, py), (qx, qy) = at(a - 0.6), at(a + 0.6)
        d = math.hypot(qx - px, qy - py) or 1
        ux, uy = (qx - px) / d, (qy - py) / d
        mx, my = at(a)
        tip = (mx + ux * 17, my + uy * 17)
        b.polygon(
            [tip, (mx - ux * 11 - uy * 14, my - uy * 11 + ux * 14), (mx - ux * 11 + uy * 14, my - uy * 11 - ux * 14)],
            ink,
            stroke=ink,
            width=3,
        )

    core = min(rx - cw / 2, ry - ch / 2) * 0.86
    if s.center.strip() and core > 60:
        b.circle(cx, cy, core, "url(#glow)")
        b.text((cx - core * 0.9, cy - 62, core * 1.8, 124), s.center, style("heavy", c.ink, 40, 1.08))

    inner = cw - 52
    # With icons the labels make room for one in the card's top-right corner; the notes keep the full width below it.
    label_w = inner - 58 if any(has_icon(st.icon) for st in s.steps) else inner
    size, label_h = b.fit_many([st.label for st in s.steps], label_w, 76, style("bold", c.ink, 30, 1.08))
    for i, (step, box) in enumerate(zip(s.steps, boxes, strict=True)):
        x, y = box[0], box[1]
        lit = hi == i
        fill = colors[i] if lit else c.card
        ink = c.on(fill) if lit else c.ink
        b.rect(box, fill, rx=24, shadow="soft")
        dot = c.card if lit else colors[i]
        b.circle(x + 50, y, 28, dot, stroke=c.bg, stroke_width=6)
        b.text((x + 28, y - 20, 44, 40), str(i + 1), style("heavy", c.solid(colors[i]) if lit else c.on(dot), 27))
        b.icon(step.icon, (x + cw - 26 - 46, y + 22, 46, 46), ink if lit else c.solid(colors[i]))
        b.text((x + 26, y + 40, label_w, label_h), step.label, style("bold", ink, size, 1.08), align="left", valign="top")
        if step.note:
            ny = max(y + 40 + label_h + 8, y + 74 if label_w < inner else 0)
            b.text(
                (x + 26, ny, inner, y + ch - 16 - ny),
                step.note,
                style("regular", mix(ink, fill, 0.15) if lit else c.muted, 23, 1.24),
                align="left",
                valign="top",
                group="note",
            )


# -- comparison table -------------------------------------------------------------------------------------------------

_ROW_H, _HEAD_H = 96.0, 112.0
_YES = {"yes", "y", "true", "✓", "✔"}
_NO = {"no", "n", "false", "✗", "✘", "x"}


def comparison_table_height(s: ComparisonTable) -> int:
    return round(56 + 8 + _HEAD_H + len(s.rows) * _ROW_H + 22 + 78) + (TITLE_EXTRA if s.title.strip() else 0)


def comparison_table(b: Board, s: ComparisonTable, top: float) -> None:
    """Options as columns, criteria as rows; yes/no cells become check and cross badges, the winning column is lifted."""
    c = b.colors
    k, n = len(s.options), len(s.rows)
    win = pick(s.winner, k)
    x0, w = float(MARGIN), b.width - 2.0 * MARGIN
    y0 = top + 8
    th = _HEAD_H + n * _ROW_H + 14
    lw = 330.0 if k <= 2 else 290.0 if k == 3 else 250.0
    colw = (w - lw - 20) / k
    accent = c.at(0.62)
    solid = c.solid(accent)

    b.rect((x0, y0, w, th), c.card, rx=28, shadow="soft")
    for i in range(n):
        y = y0 + _HEAD_H + i * _ROW_H
        if i % 2 == 0:
            b.rect((x0 + 14, y + 4, w - 28, _ROW_H - 8), mix(c.card, c.ink, 0.035 if not c.dark else 0.06), rx=16)
    if win is not None:
        wx = x0 + lw + win * colw
        b.rect(
            (wx + 4, y0 - 8, colw - 8, th + 16),
            c.tint(accent, 0.84 if not c.dark else 0.72),
            rx=22,
            stroke=solid,
            stroke_width=4,
            shadow="lift",
        )
        b.badge(wx + colw - 14, y0 - 2, 22, ok=True, fill=solid)
    for j, option in enumerate(s.options):
        cxl = x0 + lw + j * colw
        ink = solid if j == win else c.ink
        if win is not None and j == win and c.dark:
            ink = c.ink
        b.text((cxl + 20, y0 + 16, colw - 40, _HEAD_H - 34), option, style("heavy", ink, 32, 1.06), group="heads")
        if j != win:
            b.line(cxl + 22, y0 + _HEAD_H - 2, cxl + colw - 22, y0 + _HEAD_H - 2, c.track, 3)
    for i, row in enumerate(s.rows):
        y = y0 + _HEAD_H + i * _ROW_H
        b.text((x0 + 40, y + 12, lw - 60, _ROW_H - 24), row.label, style("bold", c.ink, 27, 1.1), align="left", group="rows")
        for j in range(k):
            value = row.cells[j].strip() if j < len(row.cells) else ""
            cxm = x0 + lw + (j + 0.5) * colw
            if value.lower() in _YES:
                b.badge(cxm, y + _ROW_H / 2, 21, ok=True, fill=solid)
            elif value.lower() in _NO:
                b.badge(cxm, y + _ROW_H / 2, 21, ok=False, fill=c.grey)
            elif value:
                strong = j == win or win is None
                b.text(
                    (cxm - colw / 2 + 22, y + 12, colw - 44, _ROW_H - 24),
                    value,
                    style("bold" if j == win else "regular", c.ink if strong else c.muted, 27, 1.1),
                    group="cells",
                )


# -- funnel -----------------------------------------------------------------------------------------------------------


def funnel(b: Board, s: Funnel, top: float) -> None:
    """Stacked bands that narrow by how many reach each stage; values, labels and what was kept sit to the right."""
    c = b.colors
    n = len(s.stages)
    bottom = b.height - 84
    gap = 10.0
    sh = (bottom - top - 10 - (n - 1) * gap) / n
    values = [st.value for st in s.stages]
    known = [v for v in values if v is not None]
    has = len(known) == n and known[0] > 0 and all(v >= 0 for v in known)
    keeps: list[float | None] = [None] * n
    if has:
        peak = max(known)
        widths = [max(0.16, v / peak) for v in known]
        for i in range(1, n):
            keeps[i] = known[i] / known[i - 1] if known[i - 1] > 0 else None
    else:
        widths = [1.0 - 0.68 * i / (n - 1) for i in range(n)]
    hi = pick(s.highlight, n)
    if hi is None and has:
        drops = [(k, i) for i, k in enumerate(keeps) if k is not None]
        hi = min(drops)[1] if drops else None
    # Without numbers there is no value column, so the funnel takes that room and the picture stays balanced.
    cx, half = (MARGIN + 290.0, 280.0) if has else (MARGIN + 350.0, 340.0)
    colors = c.seq(n, reverse=not c.dark)
    lx = cx + half + 64
    vx = lx + (184 if has else 0)
    lw = b.width - MARGIN - vx
    for i, stage in enumerate(s.stages):
        y0 = top + 5 + i * (sh + gap)
        tw = half * widths[i]
        bw = half * (widths[i + 1] if i < n - 1 else widths[i] * 0.84)
        bw = min(bw, tw)
        col = colors[i]
        shape = [(cx - tw, y0), (cx + tw, y0), (cx + bw, y0 + sh), (cx - bw, y0 + sh)]
        if hi == i:
            b.polygon(shape, col, stroke=c.card, width=6, shadow="lift")
        else:
            b.polygon(shape, col)
        yc = y0 + sh / 2
        b.line(cx + (tw + bw) / 2 + 14, yc, lx - 14, yc, c.faint, 3, dash="2 9")
        b.circle(cx + (tw + bw) / 2 + 4, yc, 6, c.solid(col))
        strong = c.solid(col)
        if has:
            keep = keeps[i]
            b.text(
                (lx, yc - (40 if keep is not None else 24), 170, 48),
                f"{fmt(known[i])}{s.unit}",
                style("heavy", strong, 40, 1.0),
                align="left",
                group="values",
            )
            if keep is not None:
                b.text(
                    (lx, yc + 10, 170, 28),
                    f"{keep:.0%} of previous",
                    style("bold" if hi == i else "regular", strong if hi == i else c.muted, 20),
                    align="left",
                    group="keeps",
                )
        ink = strong if hi == i else c.ink
        row = min(sh, 124.0)
        if stage.note:
            b.text(
                (vx, yc - row * 0.5, lw, row * 0.5),
                stage.label,
                style("bold", ink, 32, 1.05),
                align="left",
                valign="bottom",
                group="labels",
            )
            b.text(
                (vx, yc + 6, lw, row * 0.5 - 6), stage.note, style("regular", c.muted, 24, 1.2), align="left", valign="top", group="note"
            )
        else:
            b.text((vx, yc - row * 0.3, lw, row * 0.6), stage.label, style("bold", ink, 32, 1.05), align="left", group="labels")


# -- swimlane ---------------------------------------------------------------------------------------------------------

_LANE_H = 160.0


def swimlane_height(s: Swimlane) -> int:
    return round(56 + 8 + len(s.lanes) * _LANE_H + 82) + (TITLE_EXTRA if s.title.strip() else 0)


def swimlane(b: Board, s: Swimlane, top: float) -> None:
    """One lane per actor, steps left to right in order, each in the lane of who does it, joined by arrows."""
    c = b.colors
    lanes, n = len(s.lanes), len(s.steps)
    hi = pick(s.highlight, n)
    x0, w = float(MARGIN), b.width - 2.0 * MARGIN
    y0 = top + 8
    head = 186.0
    colw = (w - head - 12) / n
    iconned = any(has_icon(st.icon) for st in s.steps)
    cardw, cardh = min(colw - 44, 260.0), 124.0 if iconned else 104.0
    lane_cols = c.seq(lanes)
    for i, name in enumerate(s.lanes):
        ly = y0 + i * _LANE_H
        col = lane_cols[i]
        b.rect((x0, ly + 6, w, _LANE_H - 12), c.tint(col, 0.9 if not c.dark else 0.82), rx=20)
        b.rect((x0, ly + 6, 12, _LANE_H - 12), c.solid(col) if not c.dark else col, rx=6)
        b.text(
            (x0 + 32, ly + 18, head - 48, _LANE_H - 36),
            name,
            style("heavy", c.solid(col) if not c.dark else c.ink, 28, 1.08),
            align="left",
            group="lanes",
        )
    spots = []
    for i, step in enumerate(s.steps):
        lane = min(step.lane, lanes - 1)
        spots.append((x0 + head + (i + 0.5) * colw, y0 + lane * _LANE_H + _LANE_H / 2, lane))
    for (ax, ay, _), (bx, by, _) in itertools.pairwise(spots):
        _step_link(b, ax + cardw / 2 + 6, ay, bx - cardw / 2 - 6, by, c.muted, 4)
    for i, (step, (sx, sy, lane)) in enumerate(zip(s.steps, spots, strict=True)):
        col = lane_cols[lane]
        lit = hi == i
        fill = (c.solid(col) if not c.dark else col) if lit else c.card
        x, y = sx - cardw / 2, sy - cardh / 2
        b.rect((x, y, cardw, cardh), fill, rx=18, shadow="soft" if lit else "lift")
        dot = c.card if lit else (c.solid(col) if not c.dark else col)
        b.circle(x + 4, y + 4, 19, dot, stroke=c.tint(col, 0.9 if not c.dark else 0.82), stroke_width=4)
        b.text((x - 12, y - 10, 32, 28), str(i + 1), style("heavy", c.on(dot) if not lit else c.solid(col), 19))
        ink = c.on(fill) if lit else c.ink
        if iconned:  # the icon on top, centred, the label under it
            b.icon(step.icon, (sx - 19, y + 12, 38, 38), ink if lit else (c.solid(col) if not c.dark else col))
            b.text((x + 18, y + 54, cardw - 36, cardh - 62), step.label, style("bold", ink, 25, 1.1), group="steps")
        else:
            b.text((x + 18, y + 12, cardw - 36, cardh - 24), step.label, style("bold", ink, 25, 1.1), group="steps")


# -- list layout (pipeline, timeline) ---------------------------------------------------------------------------------

_LIST_ROW = 108.0


def _list_gap(edges: Sequence[str]) -> float:
    return 46.0 if any(e.strip() for e in edges) else 20.0


def _list_height(n: int, edges: Sequence[str], titled: bool) -> int:
    return round(56 + 10 + n * _LIST_ROW + (n - 1) * _list_gap(edges) + 80) + (TITLE_EXTRA if titled else 0)


def pipeline_list_height(s: Pipeline) -> int:
    return _list_height(len(s.steps), s.edge_labels[: len(s.steps) - 1], bool(s.title.strip()))


def timeline_list_height(s: Timeline) -> int:
    return _list_height(len(s.events), (), bool(s.title.strip()))


def _rows(
    b: Board,
    top: float,
    rows: Sequence[tuple[str, str, str]],
    hi: int | None,
    edges: Sequence[str],
    *,
    marker_w: float,
    icons: Sequence[str] = (),
) -> None:
    """Rows down a rail: a marker (a step number or a date) on the rail, then a wide card with the label and its note."""
    c = b.colors
    n = len(rows)
    gap = _list_gap(edges)
    colors = c.seq(n)
    rail = MARGIN + marker_w / 2
    x = MARGIN + marker_w + 26
    w = b.width - MARGIN - x
    y0 = top + 10
    centres = [y0 + i * (_LIST_ROW + gap) + _LIST_ROW / 2 for i in range(n)]
    b.line(rail, centres[0], rail, centres[-1], c.track, 8)
    noted = any(note for _, _, note in rows)
    shift = 66.0 if any(has_icon(i) for i in icons) else 0.0  # an icon before each label
    label_w = (min(380.0, w * 0.36) if noted else w - 68) - shift
    size, _ = b.fit_many([label for _, label, _ in rows], label_w, _LIST_ROW - 28, style("bold", c.ink, 32, 1.08))
    for i, (marker, label, note) in enumerate(rows):
        yc, col = centres[i], colors[i]
        y = yc - _LIST_ROW / 2
        lit = hi == i
        fill = col if lit else c.card
        ink = c.on(fill) if lit else c.ink
        b.rect((x, y, w, _LIST_ROW), fill, rx=22, shadow="soft")
        if not lit:
            b.rect((x, y + 18, 8, _LIST_ROW - 36), c.solid(col) if not c.dark else col, rx=4)
        if marker_w <= 100:
            b.circle(rail, yc, 30, col, stroke=c.bg, stroke_width=6)
            b.text((rail - 24, yc - 22, 48, 44), marker, style("heavy", c.on(col), 28))
        else:
            b.rect((MARGIN, yc - 27, marker_w, 54), col, rx=27, stroke=c.bg, stroke_width=6)
            b.text((MARGIN + 16, yc - 20, marker_w - 32, 40), marker, style("heavy", c.on(col), 26), group="markers")
        if i < len(icons):
            b.icon(icons[i], (x + 34, yc - 24, 48, 48), ink if lit else (c.solid(col) if not c.dark else col))
        b.text((x + 34 + shift, y + 14, label_w, _LIST_ROW - 28), label, style("bold", ink, size, 1.08), align="left")
        if note:
            nx = x + 34 + shift + label_w + 30
            b.text(
                (nx, y + 14, x + w - 30 - nx, _LIST_ROW - 28),
                note,
                style("regular", mix(ink, fill, 0.15) if lit else c.muted, 26, 1.26),
                align="left",
                group="note",
            )
        if i < n - 1 and i < len(edges) and edges[i].strip():
            ey = y + _LIST_ROW
            b.arrow(x + 46, ey + 8, x + 46, ey + gap - 6, c.faint, 4)
            b.text((x + 70, ey + 6, min(w - 100, 620.0), gap - 12), edges[i], style("bold", c.muted, 21), align="left", group="edges")


def pipeline_list(b: Board, s: Pipeline, top: float) -> None:
    """The steps as a numbered column: one wide row each, with room for a full note."""
    n = len(s.steps)
    rows = [(str(i + 1), st.label, st.note) for i, st in enumerate(s.steps)]
    _rows(b, top, rows, pick(s.highlight, n), s.edge_labels[: n - 1], marker_w=64, icons=[st.icon for st in s.steps])


def timeline_list(b: Board, s: Timeline, top: float) -> None:
    """The events as a dated column: each date on the rail, its event and note beside it."""
    rows = [(ev.when, ev.label, ev.note) for ev in s.events]
    _rows(b, top, rows, pick(s.highlight, len(rows)), (), marker_w=176, icons=[ev.icon for ev in s.events])


__all__ = [
    "TITLE_EXTRA",
    "before_after",
    "comparison_table",
    "comparison_table_height",
    "cycle",
    "decision_tree",
    "decision_tree_height",
    "funnel",
    "pipeline_list",
    "pipeline_list_height",
    "swimlane",
    "swimlane_height",
    "timeline_list",
    "timeline_list_height",
]
