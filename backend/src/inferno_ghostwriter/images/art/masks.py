"""Silhouette masks for the ``constellation`` engine: shapes that points and sparkles gather into.

A mask is geometry only: closed outlines (the silhouette, which also say what is inside it), open inner strokes
(the features that make it readable) and a few hot spots (where the light concentrates). It is never drawn as an
icon. The engine samples points along the strokes and inside the outlines and draws only those marks, so the
subject of a post shows up as a shape made of data and nothing else.

Coordinates are a unit square, x and y in -1..1 with y down; every mask fits inside it.
"""

from __future__ import annotations

import itertools
import math
import random
import re
from dataclasses import dataclass

Point = tuple[float, float]
Poly = tuple[Point, ...]


@dataclass(frozen=True)
class Mask:
    id: str
    label: str
    """What it is and which subjects it suits, as the prompt's shape menu reads it."""
    outlines: tuple[Poly, ...]
    """Closed polygons: the silhouette. A point inside any of them is inside the mask."""
    strokes: tuple[Poly, ...] = ()
    """Open inner lines: the features (a mouth, a filament, meridians) that make the silhouette readable."""
    hot: tuple[tuple[float, float, float], ...] = ()
    """(x, y, radius) spots where the brightest points cluster (eyes, a window, the pivot)."""


# -- geometry helpers ---------------------------------------------------------------------------------------------


def _ellipse(cx: float, cy: float, rx: float, ry: float, n: int = 48, a0: float = 0.0, a1: float = math.tau) -> Poly:
    closed = abs((a1 - a0) - math.tau) < 1e-9
    steps = n if closed else n + 1
    return tuple((cx + rx * math.cos(a0 + (a1 - a0) * i / n), cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(steps))


def _circle(cx: float, cy: float, r: float, n: int = 40) -> Poly:
    return _ellipse(cx, cy, r, r, n)


def _rrect(x0: float, y0: float, x1: float, y1: float, r: float, n: int = 6) -> Poly:
    pts: list[Point] = []
    for cx, cy, start in ((x1 - r, y0 + r, -math.pi / 2), (x1 - r, y1 - r, 0.0), (x0 + r, y1 - r, math.pi / 2), (x0 + r, y0 + r, math.pi)):
        pts += [(cx + r * math.cos(start + math.pi / 2 * i / n), cy + r * math.sin(start + math.pi / 2 * i / n)) for i in range(n + 1)]
    return tuple(pts)


def _rot(poly: Poly, degrees: float, cx: float = 0.0, cy: float = 0.0) -> Poly:
    c, s = math.cos(math.radians(degrees)), math.sin(math.radians(degrees))
    return tuple((cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c) for x, y in poly)


def _rot_hot(hot: tuple[tuple[float, float, float], ...], degrees: float) -> tuple[tuple[float, float, float], ...]:
    return tuple((*_rot(((x, y),), degrees)[0], r) for x, y, r in hot)


def _wave(x0: float, y0: float, x1: float, y1: float, amp: float, cycles: float, n: int = 24) -> Poly:
    """A wavy line from one point to another."""
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / length, dx / length
    out = []
    for i in range(n + 1):
        t = i / n
        w = amp * math.sin(t * cycles * math.tau) * math.sin(t * math.pi) ** 0.5
        out.append((x0 + dx * t + nx * w, y0 + dy * t + ny * w))
    return tuple(out)


# -- the masks -----------------------------------------------------------------------------------------------------


def _robot_face() -> Mask:
    head = _rrect(-0.72, -0.5, 0.72, 0.78, 0.24)
    ears = (_rrect(-0.9, -0.02, -0.72, 0.36, 0.05, 2), _rrect(0.72, -0.02, 0.9, 0.36, 0.05, 2))
    bulb = _circle(0.0, -0.88, 0.085, 14)
    eyes = (_circle(-0.33, 0.0, 0.2, 26), _circle(0.33, 0.0, 0.2, 26))
    # the mouth is a small bar chart: seven ticks of uneven height, like an equaliser
    heights = (0.07, 0.13, 0.09, 0.16, 0.1, 0.14, 0.06)
    mouth = tuple(((-0.36 + 0.12 * i, 0.5 - h), (-0.36 + 0.12 * i, 0.5 + h)) for i, h in enumerate(heights))
    antenna = ((0.0, -0.5), (0.0, -0.8))
    brow = ((-0.56, -0.3), (0.56, -0.3))
    return Mask(
        "robot_face",
        "a friendly machine's face: a rounded head, two round eyes, an antenna, a bar-chart mouth (AI, models, agents, automation)",
        (head, *ears, bulb),
        (*eyes, *mouth, antenna, brow),
        ((-0.33, 0.0, 0.17), (0.33, 0.0, 0.17), (0.0, -0.88, 0.08)),
    )


def _brain() -> Mask:
    # side view: a bumpy dome, flatter underneath, a small cerebellum and a stem at the back
    dome: list[Point] = []
    n = 72
    for i in range(n):
        a = math.tau * i / n
        bump = 1 + 0.055 * math.sin(9 * a + 0.6) + 0.03 * math.sin(17 * a)
        rx, ry = 0.9 * bump, (0.66 if math.sin(a) < 0 else 0.5) * bump
        dome.append((-0.04 + rx * math.cos(a), -0.12 + ry * math.sin(a)))
    cerebellum = _ellipse(0.5, 0.42, 0.3, 0.2, 22)
    stem = ((0.12, 0.3), (0.34, 0.34), (0.3, 0.9), (0.1, 0.9))
    folds = (
        _wave(-0.8, -0.1, -0.2, -0.62, 0.09, 2.5),
        _wave(-0.55, 0.22, 0.1, -0.66, 0.1, 3.0),
        _wave(-0.2, 0.3, 0.45, -0.6, 0.1, 3.0),
        _wave(0.12, 0.3, 0.72, -0.38, 0.08, 2.5),
        _wave(-0.7, 0.18, 0.0, 0.3, 0.06, 3.0),
        _wave(0.3, 0.02, 0.82, -0.02, 0.06, 2.0),
    )
    return Mask(
        "brain",
        "a brain in profile with its folds (learning, reasoning, neural networks, memory, cognition)",
        (tuple(dome), cerebellum, stem),
        folds,
        ((-0.35, -0.28, 0.1), (0.2, -0.4, 0.1), (0.48, -0.08, 0.09), (-0.1, 0.05, 0.08)),
    )


def _rocket() -> Mask:
    side: list[Point] = [(0.0, -0.98)]
    for i in range(1, 9):
        t = i / 8
        side.append((0.3 * math.sin(t * math.pi / 2) ** 0.8, -0.98 + 0.62 * t))
    body = (*side, (0.3, 0.42), (-0.3, 0.42), *[(-x, y) for x, y in reversed(side[1:])])
    fin_r = ((0.3, 0.02), (0.66, 0.6), (0.3, 0.46))
    fin_l = tuple((-x, y) for x, y in fin_r)
    window = _circle(0.0, -0.3, 0.13, 18)
    flames = (
        _wave(-0.18, 0.46, -0.06, 0.92, 0.05, 1.5, 12),
        _wave(0.0, 0.46, 0.0, 1.0, 0.04, 2.0, 12),
        _wave(0.18, 0.46, 0.06, 0.92, 0.05, 1.5, 12),
    )
    band = ((-0.3, 0.2), (0.3, 0.2))
    tilt = 38.0
    return Mask(
        "rocket",
        "a rocket climbing at an angle with its exhaust trail (launches, growth, speed, shipping, scale-ups)",
        tuple(_rot(p, tilt) for p in (body, fin_r, fin_l)),
        tuple(_rot(p, tilt) for p in (window, *flames, band)),
        _rot_hot(((0.0, -0.3, 0.11), (0.0, 0.62, 0.14)), tilt),
    )


def _magnifier() -> Mask:
    cx, cy, r = -0.2, -0.2, 0.62
    lens = _circle(cx, cy, r, 56)
    a = math.radians(45)
    hx, hy = cx + r * math.cos(a), cy + r * math.sin(a)
    w = 0.1
    handle = _rot(((0.0, -w), (0.62, -w), (0.62, w), (0.0, w)), 45.0)
    handle = tuple((x + hx, y + hy) for x, y in handle)
    rim = _circle(cx, cy, r * 0.86, 44)
    # what the glass has found: a tiny rising bar chart
    bars = tuple(
        ((cx - 0.3 + 0.15 * i, cy + 0.26), (cx - 0.3 + 0.15 * i, cy + 0.26 - h)) for i, h in enumerate((0.16, 0.3, 0.22, 0.44, 0.58))
    )
    return Mask(
        "magnifier",
        "a magnifying glass over a small rising chart (analysis, search, debugging, evaluation, finding the signal)",
        (lens, handle),
        (rim, *bars),
        ((cx + 0.3, cy - 0.32, 0.1), (cx, cy, 0.12)),
    )


def _tree() -> Mask:
    trunk = ((-0.13, 0.95), (-0.07, 0.3), (0.07, 0.3), (0.13, 0.95))
    canopy = (
        _circle(0.0, -0.3, 0.5, 34),
        _circle(-0.52, -0.02, 0.36, 26),
        _circle(0.52, -0.02, 0.36, 26),
        _circle(-0.36, -0.5, 0.36, 26),
        _circle(0.36, -0.5, 0.36, 26),
        _circle(0.0, -0.66, 0.3, 22),
        _circle(-0.24, 0.16, 0.3, 22),
        _circle(0.24, 0.16, 0.3, 22),
    )
    branches: list[Poly] = []
    leaves: list[tuple[float, float, float]] = []

    def grow(x: float, y: float, angle: float, length: float, depth: int) -> None:
        x2, y2 = x + math.cos(angle) * length, y + math.sin(angle) * length
        branches.append(((x, y), (x2, y2)))
        if depth == 0:
            leaves.append((x2, y2, 0.05))
            return
        for turn in (-0.62, 0.62):
            grow(x2, y2, angle + turn * (1.0 if depth > 1 else 0.7), length * 0.74, depth - 1)

    grow(0.0, 0.5, -math.pi / 2, 0.4, 3)
    return Mask(
        "tree",
        "a tree whose branches split in two again and again (decision trees, forests, hierarchies, growth, branching logic)",
        (trunk, *canopy),
        tuple(branches),
        tuple(leaves),
    )


def _balance() -> Mask:
    tilt = 0.09
    left, right = (-0.74, -0.52 + tilt), (0.74, -0.52 - tilt)
    base = ((-0.34, 0.92), (-0.2, 0.74), (0.2, 0.74), (0.34, 0.92))
    pillar = ((-0.035, 0.74), (-0.035, -0.6), (0.035, -0.6), (0.035, 0.74))

    def pan(x: float, y: float) -> tuple[Poly, tuple[Poly, ...]]:
        drop = 0.62
        bowl = (*_ellipse(x, y + drop, 0.3, 0.2, 18, 0.0, math.pi), (x - 0.3, y + drop))
        strings = (((x, y), (x - 0.28, y + drop)), ((x, y), (x + 0.28, y + drop)))
        return bowl, strings

    bowl_l, strings_l = pan(*left)
    bowl_r, strings_r = pan(*right)
    beam = (left, (0.0, -0.56), right)
    return Mask(
        "balance",
        "a pair of scales, one pan a little lower (trade-offs, fairness, A/B tests, bias and variance, cost against quality)",
        (base, pillar, bowl_l, bowl_r, _circle(0.0, -0.6, 0.07, 14)),
        (beam, *strings_l, *strings_r),
        ((0.0, -0.6, 0.07), (left[0], left[1] + 0.66, 0.14), (right[0], right[1] + 0.66, 0.1)),
    )


def _funnel() -> Mask:
    body = ((-0.92, -0.78), (0.92, -0.78), (0.2, 0.22), (0.2, 0.9), (-0.2, 0.9), (-0.2, 0.22))
    stages = []
    for y in (-0.5, -0.22, 0.04):
        half = 0.2 + (0.92 - 0.2) * (0.22 - y) / 1.0
        stages.append(((-half, y), (half, y)))
    rim = _ellipse(0.0, -0.78, 0.92, 0.09, 36)
    return Mask(
        "funnel",
        "a funnel with stages narrowing to a single stream (conversion, filtering, pipelines, feature selection, many into few)",
        (body,),
        (*stages, rim),
        ((0.0, 0.84, 0.12), (0.0, 0.3, 0.09)),
    )


def _globe() -> Mask:
    r = 0.88
    meridians = tuple(_ellipse(0.0, 0.0, r * k, r, 40) for k in (0.3, 0.66))
    parallels = []
    for lat in (-0.6, -0.25, 0.25, 0.6):
        half = r * math.cos(math.asin(lat))
        y = r * lat
        parallels.append(tuple((-half + 2 * half * i / 24, y + 0.07 * math.sin(math.pi * i / 24)) for i in range(25)))
    equator = tuple((-r + 2 * r * i / 30, 0.09 * math.sin(math.pi * i / 30)) for i in range(31))
    axis = ((0.0, -r), (0.0, r))
    return Mask(
        "globe",
        "a globe of meridians and parallels with a few lit places (global scale, the web, geography, distributed systems)",
        (_circle(0.0, 0.0, r, 64),),
        (*meridians, *parallels, equator, axis),
        ((-0.36, -0.32, 0.07), (0.3, 0.14, 0.07), (0.5, -0.4, 0.06), (-0.12, 0.5, 0.06)),
    )


def _lightbulb() -> Mask:
    cy, r = -0.28, 0.62
    a0, a1 = math.radians(118), math.radians(422)  # the glass: a circle open at the bottom where the neck joins
    glass = [(r * math.cos(a0 + (a1 - a0) * i / 44), cy + r * math.sin(a0 + (a1 - a0) * i / 44)) for i in range(45)]
    outline = (*glass, (0.25, 0.5), (0.25, 0.8), (0.12, 0.94), (-0.12, 0.94), (-0.25, 0.8), (-0.25, 0.5))
    threads = tuple(((-0.25, y), (0.25, y + 0.05)) for y in (0.56, 0.66, 0.76))
    filament = ((-0.15, 0.48), (-0.2, -0.08), (-0.07, -0.3), (0.0, -0.08), (0.07, -0.3), (0.2, -0.08), (0.15, 0.48))
    rays = []
    for deg in (-150, -120, -90, -60, -30):
        a = math.radians(deg)
        rays.append(((r * 1.16 * math.cos(a), cy + r * 1.16 * math.sin(a)), (r * 1.42 * math.cos(a), cy + r * 1.42 * math.sin(a))))
    return Mask(
        "lightbulb",
        "a light bulb with its filament lit and rays coming off it (ideas, insight, an aha moment, explainers)",
        (tuple(outline),),
        (*threads, filament, *rays),
        ((0.0, -0.2, 0.2),),
    )


def _heart() -> Mask:
    pts = []
    n = 64
    for i in range(n):
        t = math.tau * i / n
        x = 16 * math.sin(t) ** 3
        y = -(13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t))
        pts.append((x / 17.5, (y - 2.2) / 17.5))
    pulse = (
        (-0.86, 0.0),
        (-0.42, 0.0),
        (-0.3, -0.12),
        (-0.18, 0.0),
        (-0.06, 0.0),
        (0.04, -0.52),
        (0.16, 0.4),
        (0.26, 0.0),
        (0.44, 0.0),
        (0.54, -0.1),
        (0.64, 0.0),
        (0.86, 0.0),
    )
    return Mask(
        "heart",
        "a heart with a pulse line across it (health data, monitoring, what users love, retention, the core of a system)",
        (tuple(pts),),
        (pulse,),
        ((0.04, -0.5, 0.09), (0.16, 0.38, 0.07)),
    )


FIT = 0.98
"""Half the side of the square every mask's geometry stays inside."""


def _fitted(mask: Mask) -> Mask:
    """``mask`` centred and scaled down just enough to sit inside the unit square (unchanged when it already does)."""
    xs = [x for poly in (*mask.outlines, *mask.strokes) for x, _ in poly]
    ys = [y for poly in (*mask.outlines, *mask.strokes) for _, y in poly]
    if max(abs(v) for v in (*xs, *ys)) <= FIT:
        return mask
    dx, dy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    k = min(1.0, FIT / max((max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2))

    def move(poly: Poly) -> Poly:
        return tuple(((x - dx) * k, (y - dy) * k) for x, y in poly)

    return Mask(
        mask.id,
        mask.label,
        tuple(move(p) for p in mask.outlines),
        tuple(move(p) for p in mask.strokes),
        tuple(((x - dx) * k, (y - dy) * k, r * k) for x, y, r in mask.hot),
    )


MASKS: dict[str, Mask] = {
    m.id: m
    for m in map(
        _fitted,
        (
            _robot_face(),
            _brain(),
            _rocket(),
            _magnifier(),
            _tree(),
            _balance(),
            _funnel(),
            _globe(),
            _lightbulb(),
            _heart(),
        ),
    )
}
DEFAULT = "robot_face"


def get(mask_id: str) -> Mask:
    """The mask for ``mask_id`` (the default one for '' or anything unknown)."""
    return MASKS.get(mask_id) or MASKS[DEFAULT]


def menu() -> str:
    """The shapes as the prompt reads them."""
    return "\n".join(f"- `{m.id}`: {m.label}." for m in MASKS.values())


# Words in a concept that name a silhouette, most specific first (a pitch that names none gets the light bulb: an idea).
_HINTS: tuple[tuple[str, str], ...] = (
    ("rocket", r"rockets?|launch\w*|lift[- ]?off"),
    ("magnifier", r"magnif\w+|lens|search\w*|inspect\w*|debug\w*"),
    ("balance", r"balance|scales|trade[- ]?offs?|fairness|versus"),
    ("funnel", r"funnels?|filter\w*|narrow\w*"),
    ("globe", r"globes?|world\w*|planet|global\w*"),
    ("heart", r"hearts?|pulse|heartbeat"),
    ("tree", r"trees?|forests?|branch\w*"),
    ("brain", r"brains?|neural|neurons?|cognit\w+|memory"),
    ("robot_face", r"robots?|machine'?s? face|face|agents?|assistants?|chatbots?|ai|llms?"),
    ("lightbulb", r"light ?bulbs?|bulbs?|ideas?|insights?"),
)


def for_text(text: str) -> str:
    """The silhouette a concept's words name, for a piece whose spec named none."""
    for mask_id, words in _HINTS:
        if re.search(rf"\b(?:{words})\b", text, re.IGNORECASE):
            return mask_id
    return "lightbulb"


# -- sampling --------------------------------------------------------------------------------------------------------


def _inside_poly(poly: Poly, x: float, y: float) -> bool:
    hit = False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            hit = not hit
        j = i
    return hit


def inside(mask: Mask, x: float, y: float) -> bool:
    """Whether a point is inside the silhouette."""
    return any(_inside_poly(poly, x, y) for poly in mask.outlines)


def along(poly: Poly, spacing: float, *, closed: bool = False) -> list[Point]:
    """Points every ``spacing`` along a polyline (its own corners included, so the shape keeps its angles)."""
    pts = list(poly) + ([poly[0]] if closed and poly else [])
    out: list[Point] = []
    carry = 0.0
    for (x0, y0), (x1, y1) in itertools.pairwise(pts):
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg <= 0:
            continue
        d = carry
        while d < seg:
            out.append((x0 + (x1 - x0) * d / seg, y0 + (y1 - y0) * d / seg))
            d += spacing
        carry = d - seg
    if pts and not closed:
        out.append(pts[-1])
    return out


def edge_points(mask: Mask, spacing: float) -> list[Point]:
    """Evenly spaced points along the silhouette, where it borders the outside (edges buried inside another outline
    are left out, so overlapping parts read as one shape)."""
    out: list[Point] = []
    for poly in mask.outlines:
        others = [p for p in mask.outlines if p is not poly]
        for x, y in along(poly, spacing, closed=True):
            if not any(_inside_poly(o, x, y) for o in others):
                out.append((x, y))
    return out


def stroke_points(mask: Mask, spacing: float) -> list[list[Point]]:
    """Evenly spaced points along each inner stroke."""
    return [along(poly, spacing) for poly in mask.strokes]


def fill_points(mask: Mask, count: int, rng: random.Random) -> list[Point]:
    """``count`` random points inside the silhouette."""
    out: list[Point] = []
    tries = 0
    while len(out) < count and tries < count * 40:
        tries += 1
        x, y = rng.uniform(-1, 1), rng.uniform(-1, 1)
        if inside(mask, x, y):
            out.append((x, y))
    return out
