"""Diagram templates for systems and flows: an architecture (zones of components and the links between them), a
branching flowchart (steps, decisions and loops) and a sequence diagram (who calls whom, in order).

Same rules as ``templates.py`` and ``flows.py``: every string is fitted to its box before it is written, colors come only
from the scheme (``Colors``), and nothing here calls a model. Layout is computed by pure functions first (``*_layout``),
so a board's height is known before anything is drawn and the tests can check the geometry: no two cards overlap and
every connector starts and ends on the edges of the boxes it joins.
"""

from __future__ import annotations

import itertools
import math
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field

from inferno_ghostwriter.images.diagrams.board import MARGIN, Board, Box, has_icon, pick, style
from inferno_ghostwriter.images.diagrams.specs import Architecture, Flowchart, FlowNode, SequenceDiagram
from inferno_ghostwriter.images.palettes import mix

W = 1400
TITLE_EXTRA = 94
"""How much lower the body starts when a diagram has a title (``board.frame``)."""
BOTTOM = 84
"""Room under the drawing for the credit line."""

Point = tuple[float, float]


def _top(title: str) -> float:
    return 56.0 + (TITLE_EXTRA if title.strip() else 0)


# -- shared drawing helpers ---------------------------------------------------------------------------------------------


def _clean(points: Sequence[Point]) -> list[Point]:
    """The polyline without repeated points or straight-through middle points."""
    out: list[Point] = []
    for p in points:
        if out and abs(p[0] - out[-1][0]) < 0.5 and abs(p[1] - out[-1][1]) < 0.5:
            continue
        if len(out) >= 2:
            (ax, ay), (bx, by) = out[-2], out[-1]
            if abs((bx - ax) * (p[1] - ay) - (by - ay) * (p[0] - ax)) < 0.5:
                out[-1] = p
                continue
        out.append(p)
    return out


def _rounded(points: Sequence[Point], radius: float) -> str:
    """SVG path data for a polyline whose corners are rounded."""
    pts = list(points)
    d = f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"
    for i in range(1, len(pts) - 1):
        (px, py), (x, y), (nx, ny) = pts[i - 1], pts[i], pts[i + 1]
        a, b = math.hypot(x - px, y - py), math.hypot(nx - x, ny - y)
        r = min(radius, a / 2, b / 2)
        if r < 0.5:
            d += f" L{x:.1f},{y:.1f}"
            continue
        sx, sy = x - (x - px) / a * r, y - (y - py) / a * r
        ex, ey = x + (nx - x) / b * r, y + (ny - y) / b * r
        d += f" L{sx:.1f},{sy:.1f} Q{x:.1f},{y:.1f} {ex:.1f},{ey:.1f}"
    d += f" L{pts[-1][0]:.1f},{pts[-1][1]:.1f}"
    return d


def connector(b: Board, points: Sequence[Point], color: str, width: float, *, dash: str = "", head: bool = True) -> None:
    """An orthogonal connector with rounded corners through ``points``, ending in a drawn arrowhead at the last point."""
    pts = _clean(points)
    if len(pts) < 2:
        return
    size = width * 3.4
    (px, py), (x, y) = pts[-2], pts[-1]
    length = math.hypot(x - px, y - py) or 1.0
    ux, uy = (x - px) / length, (y - py) / length
    if head:
        pts[-1] = (x - ux * size * 0.8, y - uy * size * 0.8)
    extra = f' stroke-dasharray="{dash}"' if dash else ""
    b.add(
        f'<path d="{_rounded(pts, 16)}" fill="none" stroke="{color}" stroke-width="{width:g}" stroke-linecap="round" '
        f'stroke-linejoin="round"{extra}/>'
    )
    if head:
        left = (x - size * ux + size * 0.62 * uy, y - size * uy - size * 0.62 * ux)
        right = (x - size * ux - size * 0.62 * uy, y - size * uy + size * 0.62 * ux)
        b.polygon([(x, y), left, right], color, stroke=color, width=width * 0.5)


def chip(b: Board, cx: float, cy: float, text: str, *, fill: str, ink: str, stroke: str = "", max_w: float = 220, size: int = 20) -> Box:
    """A small rounded label on a connector: its words fitted in up to two lines, sized to them, centered on (cx, cy)."""
    pad, vpad = 12.0, 6.0
    s = style("bold", ink, size, 1.1)
    fitted = b.fit(text, max_w - 2 * pad, size * 2.5, s)
    w, h = fitted.width + 2 * pad + 2, fitted.height + 2 * vpad + 2
    box = (cx - w / 2, cy - h / 2, w, h)
    b.rect(box, fill, rx=min(h / 2, 15.0), stroke=stroke, stroke_width=2 if stroke else 0)
    b.text((box[0] + pad, box[1] + vpad, w - 2 * pad, h - 2 * vpad), text, style("bold", ink, fitted.size, 1.1))
    return box


def chip_size(b: Board, text: str, *, max_w: float = 220, size: int = 20) -> tuple[float, float]:
    fitted = b.fit(text, max_w - 24, size * 2.5, style("bold", "#000000", size, 1.1))
    return fitted.width + 26, fitted.height + 14


def card_text(
    b: Board,
    box: Box,
    label: str,
    note: str,
    icon: str,
    *,
    ink: str,
    note_ink: str,
    icon_ink: str,
    label_size: int = 25,
    note_size: int = 19,
    group: str = "",
    align: str = "left",
) -> None:
    """A card's inside: an icon on the left (when it has one), the label, and the note under it."""
    x, y, w, h = box
    pad = 18.0
    tx, tw = x + pad, w - 2 * pad
    if has_icon(icon) and w < 200:  # very narrow: the icon heads the card, the words take the full width under it
        b.icon(icon, (x + pad, y + 12, 30, 30), icon_ink)
        card_text(
            b,
            (x, y + 36, w, h - 36),
            label,
            note,
            "",
            ink=ink,
            note_ink=note_ink,
            icon_ink=icon_ink,
            label_size=label_size,
            note_size=note_size,
            group=group,
            align=align,
        )
        return
    if has_icon(icon) and note.strip() and w < 250:  # narrow: the icon leads the label's line, the note takes the full width
        side = 34.0
        b.icon(icon, (x + pad, y + 13, side, side), icon_ink)
        b.text((tx + side + 10, y + 6, tw - side - 10, 56), label, style("bold", ink, label_size, 1.05), align=align, group=f"{group}label")
        b.text(
            (tx, y + 64, tw, h - 72),
            note,
            style("regular", note_ink, note_size, 1.15),
            align=align,
            valign="top",
            group=f"{group}note",
        )
        return
    if has_icon(icon):
        side = min(46.0, h - 24, w * 0.24)
        b.icon(icon, (x + pad, y + (h - side) / 2, side, side), icon_ink)
        tx, tw = x + pad + side + 14, w - 2 * pad - side - 14
    label_style = style("bold", ink, label_size, 1.08)
    if note.strip():
        # The label takes the lines it needs (at most about 60% of the card), the note the rest; the pair is centred.
        note_style = style("regular", note_ink, note_size, 1.15)
        lf = b.fit(label, tw, (h - 20) * 0.6, label_style)
        nf = b.fit(note, tw, h - 24 - lf.height, note_style)
        y0 = max(y + 10, y + (h - lf.height - 4 - nf.height) / 2)
        b.text((tx, y0, tw, lf.height + 1), label, label_style, align=align, valign="top", group=f"{group}label")
        b.text(
            (tx, y0 + lf.height + 4, tw, y + h - 10 - (y0 + lf.height + 4)),
            note,
            note_style,
            align=align,
            valign="top",
            group=f"{group}note",
        )
    else:
        b.text((tx, y + 10, tw, h - 20), label, label_style, align=align, group=f"{group}label")


def overlaps(a: Box, b: Box, pad: float = 0) -> bool:
    return a[0] < b[0] + b[2] + pad and b[0] < a[0] + a[2] + pad and a[1] < b[1] + b[3] + pad and b[1] < a[1] + a[3] + pad


def _spread(n: int, centre: float, span: float, step: float) -> list[float]:
    """``n`` positions centred on ``centre``, ``step`` apart but never wider than ``span``."""
    if n <= 1:
        return [centre] * n
    gap = min(step, span / (n - 1))
    return [centre + (j - (n - 1) / 2) * gap for j in range(n)]


# -- architecture -------------------------------------------------------------------------------------------------------


@dataclass
class ArchLink:
    """One drawn link: its route, its label, where the label sits and how it looks."""

    index: int
    src: str
    dst: str
    points: list[Point]
    label: str
    dashed: bool
    on_path: bool
    kind: str  # "gutter" | "straight" | "stack" | "side" | "channel"
    label_at: Point
    label_w: float
    gutter: int | None = None


@dataclass
class ArchLayout:
    height: int
    zones: list[Box]
    head_h: float
    cards: dict[str, Box]
    zone_of: dict[str, int]
    links: list[ArchLink] = field(default_factory=list)
    path: list[str] = field(default_factory=list)


def _arch_dims(s: Architecture) -> tuple[float, float, float, float, float]:
    """(gutter, zone pad, header height, card height, card gap)."""
    k = len(s.zones)
    gutter = 150.0 if k == 2 else 132.0 if k == 3 else 100.0
    pad = 22.0 if k < 4 else 14.0
    head_h = 124.0 if any(z.note.strip() for z in s.zones) else 84.0
    noted = any(comp.note.strip() for z in s.zones for comp in z.components)
    card_w = (W - 2 * MARGIN - (k - 1) * gutter) / k - 2 * pad
    card_h = (104.0 if card_w >= 300 else 124.0) if noted else 80.0
    return gutter, pad, head_h, card_h, 48.0


def architecture_layout(s: Architecture, top: float | None = None) -> ArchLayout:
    """Where every zone, card and link goes. Pure: no board, no colors."""
    top = _top(s.title) if top is None else top
    k = len(s.zones)
    gutter, pad, head_h, card_h, gap = _arch_dims(s)
    zone_w = (W - 2 * MARGIN - (k - 1) * gutter) / k
    most = max(len(z.components) for z in s.zones)
    if most == 1:  # one card per zone: a roomier card, so the picture is not a thin strip
        card_h += 32
    # The zones are at least this tall, so a small system still reads as boxes on a page rather than a banner.
    content = max(most * card_h + (most - 1) * gap, 210.0)
    y0 = top + 4
    zone_h = head_h + content + 30
    zones: list[Box] = [(MARGIN + i * (zone_w + gutter), y0, zone_w, zone_h) for i in range(k)]
    cards: dict[str, Box] = {}
    zone_of: dict[str, int] = {}
    order: dict[str, int] = {}
    for zi, zone in enumerate(s.zones):
        n = len(zone.components)
        block = n * card_h + (n - 1) * gap
        cy = y0 + head_h + (content - block) / 2
        for ci, comp in enumerate(zone.components):
            key = comp.id.strip()
            if not key or key in cards:
                continue
            cards[key] = (zones[zi][0] + pad, cy + ci * (card_h + gap), zone_w - 2 * pad, card_h)
            zone_of[key] = zi
            order[key] = ci

    path = [p.strip() for p in s.highlight_path if p.strip() in cards]
    pairs = {frozenset(pair) for pair in itertools.pairwise(path) if pair[0] != pair[1]}
    seen: set[tuple[str, str]] = set()
    valid = []
    for i, link in enumerate(s.links):
        a, z = link.from_id.strip(), link.to_id.strip()
        if a not in cards or z not in cards or a == z or (a, z) in seen:
            continue
        seen.add((a, z))
        valid.append((i, a, z, link))

    def kind_of(a: str, z: str) -> str:
        za, zz = zone_of[a], zone_of[z]
        if za == zz:
            return "stack" if abs(order[a] - order[z]) == 1 else "side"
        return "gutter" if abs(za - zz) == 1 else "channel"

    # Ports: where each link leaves or enters a card's left or right edge, spread along the edge in the order of the
    # other end's height, so links leaving one card do not cross each other.
    def side_gutter(zi: int) -> tuple[int, str]:
        """The gutter a zone's same-zone loops use: the one on its right, or on its left for the last zone."""
        return (zi + 1, "right") if zi < k - 1 else (zi, "left")

    ends: dict[tuple[str, str], list[tuple[float, int, str]]] = defaultdict(list)  # (card, side) -> (other y, link, end)
    kinds: dict[int, str] = {}
    channel_y = y0 + zone_h + 30
    for i, a, z, _ in valid:
        kind = kinds[i] = kind_of(a, z)
        if kind == "stack":
            continue
        if kind == "side":
            _, side = side_gutter(zone_of[a])
            ends[(a, side)].append((cards[z][1], i, "src"))
            ends[(z, side)].append((cards[a][1], i, "dst"))
            continue
        right = zone_of[z] > zone_of[a]
        other_a = cards[z][1] + card_h / 2 if kind == "gutter" else channel_y
        other_z = cards[a][1] + card_h / 2 if kind == "gutter" else channel_y
        ends[(a, "right" if right else "left")].append((other_a, i, "src"))
        ends[(z, "left" if right else "right")].append((other_z, i, "dst"))
    port: dict[tuple[int, str], Point] = {}
    for (key, side), items in ends.items():
        x, y, w, h = cards[key]
        items.sort()
        ys = _spread(len(items), y + h / 2, h - 30, 26)
        for (_, i, end), py in zip(items, ys, strict=True):
            port[(i, end)] = (x + w if side == "right" else x, py)

    # Lanes: each link that runs up or down a gutter gets its own x there.
    lanes: dict[int, list[tuple[float, int, str]]] = defaultdict(list)  # gutter -> (sort key, link, which vertical)
    channel_links = [i for i, *_ in valid if kinds[i] == "channel"]
    for i, a, z, _ in valid:
        kind = kinds[i]
        if kind == "gutter":
            (_, ya), (_, yz) = port[(i, "src")], port[(i, "dst")]
            if abs(ya - yz) > 2:
                lanes[max(zone_of[a], zone_of[z])].append((min(ya, yz), i, "mid"))
        elif kind == "side":
            g, _ = side_gutter(zone_of[a])
            lanes[g].append((min(cards[a][1], cards[z][1]), i, "mid"))
        elif kind == "channel":
            right = zone_of[z] > zone_of[a]
            ga = zone_of[a] + 1 if right else zone_of[a]
            gz = zone_of[z] if right else zone_of[z] + 1
            lanes[ga].append((port[(i, "src")][1], i, "src"))
            lanes[gz].append((port[(i, "dst")][1], i, "dst"))
    lane_x: dict[tuple[int, str], float] = {}
    gutter_of: dict[int, int] = {}
    for g, items in lanes.items():
        left_edge = zones[g - 1][0] + zones[g - 1][2]
        items.sort()
        xs = _spread(len(items), left_edge + gutter / 2, gutter - 44, 22)
        for (_, i, which), lx in zip(items, xs, strict=True):
            lane_x[(i, which)] = lx
            gutter_of.setdefault(i, g)
    chan_ys = {i: channel_y + j * 24 for j, i in enumerate(channel_links)}

    links: list[ArchLink] = []
    gutter_label_w = gutter + 2 * pad - 14
    for i, a, z, link in valid:
        kind = kinds[i]
        on_path = frozenset((a, z)) in pairs
        ax, ay, aw, ah = cards[a]
        _, zy, _, zh = cards[z]
        gut: int | None = gutter_of.get(i)
        if kind == "stack":
            down = zy > ay
            both = any(kinds[j] == "stack" and {sa, sz} == {a, z} and j != i for j, sa, sz, _ in valid)
            cx = ax + aw * (0.3 if not both else 0.22 if down else 0.38)
            y1, y2 = (ay + ah, zy) if down else (ay, zy + zh)
            points = [(cx, y1), (cx, y2)]
            label_at = (ax + aw * 0.38 + 16, (y1 + y2) / 2)
            label_w = aw * 0.62 - 24
        elif kind == "side":
            (sx, sy), (ex, ey) = port[(i, "src")], port[(i, "dst")]
            lx = lane_x[(i, "mid")]
            points = [(sx, sy), (lx, sy), (lx, ey), (ex, ey)]
            label_at = (_gutter_centre(zones, gut, gutter), (sy + ey) / 2)
            label_w = gutter_label_w
        elif kind == "gutter":
            (sx, sy), (ex, ey) = port[(i, "src")], port[(i, "dst")]
            if abs(sy - ey) <= 2:
                kind = "straight"
                points = [(sx, sy), (ex, sy)]
                label_at = ((sx + ex) / 2, sy)
                gut = max(zone_of[a], zone_of[z])
            else:
                lx = lane_x[(i, "mid")]
                points = [(sx, sy), (lx, sy), (lx, ey), (ex, ey)]
                label_at = (_gutter_centre(zones, gut, gutter), (sy + ey) / 2)
            label_w = gutter_label_w
        else:  # channel: down a gutter, along under the zones, up another gutter
            (sx, sy), (ex, ey) = port[(i, "src")], port[(i, "dst")]
            l1, l2, cy = lane_x[(i, "src")], lane_x[(i, "dst")], chan_ys[i]
            points = [(sx, sy), (l1, sy), (l1, cy), (l2, cy), (l2, ey), (ex, ey)]
            label_at = ((l1 + l2) / 2, cy)
            label_w = min(300.0, abs(l2 - l1) - 40)
            gut = None
        links.append(ArchLink(i, a, z, points, link.label.strip(), link.dashed, on_path, kind, label_at, label_w, gut))

    height = round(channel_y + (len(channel_links) * 24 + 26 if channel_links else -30) + BOTTOM)
    return ArchLayout(height, zones, head_h, cards, zone_of, links, path)


def _gutter_centre(zones: list[Box], g: int | None, gutter: float) -> float:
    if g is None or g <= 0:
        return zones[0][0] + zones[0][2] + gutter / 2
    return zones[g - 1][0] + zones[g - 1][2] + gutter / 2


def architecture_height(s: Architecture) -> int:
    return architecture_layout(s).height


def architecture(b: Board, s: Architecture, top: float) -> None:
    """Zones as tinted columns left to right, components as cards stacked in them, links routed between card edges
    through the gaps (and under the zones when they skip one); the highlighted path drawn solid in the strong color."""
    c = b.colors
    lay = architecture_layout(s, top)
    k = len(s.zones)
    zone_cols = c.seq(k)
    strong = c.solid(c.at(0.62))
    for zi, (zone, box) in enumerate(zip(s.zones, lay.zones, strict=True)):
        col = zone_cols[zi]
        tint = c.tint(col, 0.9 if not c.dark else 0.84)
        b.rect(box, tint, rx=26)
        x, y, w, _ = box
        head_ink = c.solid(col) if not c.dark else c.ink
        b.rect((x + 24, y + 22, 40, 6), c.solid(col) if not c.dark else col, rx=3)
        if zone.note.strip():
            b.text((x + 24, y + 34, w - 48, 34), zone.label, style("heavy", head_ink, 26, 1.0), align="left", group="zones")
            b.text((x + 24, y + 70, w - 48, 46), zone.note, style("regular", c.muted, 19, 1.15), align="left", valign="top", group="znotes")
        else:
            b.text((x + 24, y + 32, w - 48, 34), zone.label, style("heavy", head_ink, 26, 1.0), align="left", group="zones")

    # Quiet links first, the highlighted path on top of them.
    quiet = c.muted if not c.dark else mix(c.ink, c.bg, 0.45)
    for link in sorted(lay.links, key=lambda li: li.on_path):
        color = strong if link.on_path else quiet
        connector(b, link.points, color, 5 if link.on_path else 3.5, dash="10 9" if link.dashed else "")

    step_of = {key: n + 1 for n, key in enumerate(lay.path)}
    for zi, zone in enumerate(s.zones):
        col = zone_cols[zi]
        for comp in zone.components:
            key = comp.id.strip()
            card = lay.cards.get(key)
            if card is None or lay.zone_of.get(key) != zi:
                continue
            lit = key in step_of
            if lit:
                b.rect(card, c.card, rx=18, stroke=strong, stroke_width=4, shadow="lift")
            else:
                b.rect(card, c.card, rx=18, stroke=c.edge, stroke_width=2, shadow="lift")
            card_text(
                b,
                card,
                comp.label,
                comp.note,
                comp.icon,
                ink=c.ink,
                note_ink=c.muted,
                icon_ink=strong if lit else (c.solid(col) if not c.dark else col),
                group="arch",
            )

    # Labels on the links, kept apart where several share a gutter.
    placed: list[Box] = []
    for link in sorted(lay.links, key=lambda li: (li.label_at[1], li.index)):
        if not link.label:
            continue
        w, h = chip_size(b, link.label, max_w=link.label_w, size=19)
        cx, cy = link.label_at
        if link.kind == "stack":
            cx += w / 2
        box = (cx - w / 2, cy - h / 2, w, h)
        for _ in range(12):
            hit = next((p for p in placed if overlaps(box, p, 4)), None)
            if hit is None:
                break
            cy = hit[1] + hit[3] + 4 + h / 2
            box = (cx - w / 2, cy - h / 2, w, h)
        placed.append(box)
        fill = strong if link.on_path else c.card
        chip(
            b,
            cx,
            cy,
            link.label,
            fill=fill,
            ink=c.on(fill) if link.on_path else c.ink,
            stroke="" if link.on_path else c.edge,
            max_w=link.label_w,
            size=19,
        )
    for key, n in step_of.items():  # the path's order, on each card's top-left corner
        x, y, _, _ = lay.cards[key]
        b.circle(x + 2, y + 2, 17, strong, stroke=c.bg, stroke_width=4)
        b.text((x - 14, y - 12, 32, 28), str(n), style("heavy", c.on(strong), 19))


# -- flowchart ----------------------------------------------------------------------------------------------------------


@dataclass
class FlowEdgeRoute:
    src: str
    dst: str
    points: list[Point]
    label: str
    label_at: Point
    back: bool


@dataclass
class FlowLayout:
    height: int
    direction: str  # "right" | "down"
    boxes: dict[str, Box]
    layer: dict[str, int]
    edges: list[FlowEdgeRoute]
    layers: int


RIGHT_MAX = 5
"""The most layers a left-to-right flowchart holds before its cards get too narrow; more are drawn top down."""
RIGHT_AUTO = 5
"""The most layers drawn left to right when the fill does not say: past that the cards get narrower than their words."""


def _chip_w(text: str) -> float:
    """About how wide a connector label is (for placing it before anything is measured)."""
    return min(170.0, 26 + 11.5 * len(text))


def flow_direction(s: Flowchart) -> str:
    """'right' or 'down': as asked (across the page only up to ``RIGHT_MAX`` layers), else left to right for
    ``RIGHT_AUTO`` layers or fewer and top down for more."""
    layers = _flow_graph(s)[3]
    if s.direction == "down" or (s.direction == "right" and layers <= RIGHT_MAX):
        return s.direction
    return "right" if layers <= RIGHT_AUTO else "down"


def _flow_graph(s: Flowchart) -> tuple[list[FlowNode], list[tuple[str, str, str]], set[int], int, dict[str, int]]:
    """(nodes, edges as (from, to, label), indexes of back edges, number of layers, layer of each node)."""
    nodes: list[FlowNode] = []
    ids: set[str] = set()
    for given in s.nodes:
        key = given.id.strip()
        if key and key not in ids:
            ids.add(key)
            nodes.append(given)
    edges: list[tuple[str, str, str]] = []
    seen: set[tuple[str, str]] = set()
    for e in s.edges:
        a, z = e.from_id.strip(), e.to_id.strip()
        if a in ids and z in ids and a != z and (a, z) not in seen:
            seen.add((a, z))
            edges.append((a, z, e.label.strip()))
    order = {n.id.strip(): i for i, n in enumerate(nodes)}
    outs: dict[str, list[int]] = defaultdict(list)
    indeg: dict[str, int] = defaultdict(int)
    for k, (a, z, _) in enumerate(edges):
        outs[a].append(k)
        indeg[z] += 1
    starts = [n.id.strip() for n in nodes if n.shape == "start"] or [n.id.strip() for n in nodes if not indeg[n.id.strip()]]
    roots = starts + [n.id.strip() for n in nodes]
    # Back edges: the edges a depth-first walk from the starts finds pointing at a node still on its path (the loops).
    state: dict[str, int] = {}
    back: set[int] = set()
    for root in roots:
        if root in state:
            continue
        stack: list[tuple[str, int]] = [(root, 0)]
        state[root] = 1
        while stack:
            node, pos = stack[-1]
            if pos < len(outs[node]):
                stack[-1] = (node, pos + 1)
                k = outs[node][pos]
                nxt = edges[k][1]
                if state.get(nxt) == 1:
                    back.add(k)
                elif nxt not in state:
                    state[nxt] = 1
                    stack.append((nxt, 0))
            else:
                state[node] = 2
                stack.pop()
    # Longest-path layers over the forward edges (Kahn's order, ties by the order the nodes were given).
    fwd_in: dict[str, int] = defaultdict(int)
    for k, (_, z, _) in enumerate(edges):
        if k not in back:
            fwd_in[z] += 1
    layer = {key: 0 for key in order}
    ready = sorted((key for key in order if not fwd_in[key]), key=order.__getitem__)
    while ready:
        node = ready.pop(0)
        for k in outs[node]:
            if k in back:
                continue
            nxt = edges[k][1]
            layer[nxt] = max(layer[nxt], layer[node] + 1)
            fwd_in[nxt] -= 1
            if not fwd_in[nxt]:
                ready.append(nxt)
                ready.sort(key=order.__getitem__)
    return nodes, edges, back, max(layer.values()) + 1, layer


def _flow_dims(s: Flowchart, direction: str, layers: int, widest: float, loops: int) -> dict[str, float]:
    noted = any(n.note.strip() for n in s.nodes if n.shape == "step")
    labelled = any(e.label.strip() for e in s.edges)
    if not loops:
        loop_room = 0.0
    elif direction == "down":  # loops run down the right: room for their lanes and a label centred on one
        loop_room = (150.0 if labelled else 70.0) + 26 * (loops - 1)
    else:  # loops run along the bottom
        loop_room = (84.0 if labelled else 64.0) + 26 * (loops - 1)
    if direction == "down":
        gap = 80.0 if layers <= 6 else 64.0 if layers <= 8 else 56.0
        h = 100.0 if noted else 80.0
        avail = W - 2 * MARGIN - loop_room
        w = min(300.0, (avail - (widest - 1) * 44) / max(1.0, widest))
        return {"main_gap": gap, "cross_gap": 44.0, "w": w, "h": h, "loop_room": loop_room}
    gap = (112.0 if layers <= 4 else 96.0) if labelled else 72.0
    w = min(300.0, (W - 2 * MARGIN - (layers - 1) * gap) / layers)
    iconned = any(has_icon(n.icon) for n in s.nodes if n.shape == "step")
    h = (118.0 if w >= 200 else 150.0 if iconned else 128.0) if noted else (92.0 if w >= 200 or not iconned else 116.0)
    return {"main_gap": gap, "cross_gap": 40.0, "w": w, "h": h, "loop_room": loop_room}


def flowchart_layout(s: Flowchart, top: float | None = None, direction: str | None = None) -> FlowLayout:
    """Layers by longest path from the starts, order inside each layer by barycentres (fewer crossings), loops routed
    around the outside. Coordinates are worked out along the flow (``u``) and across it (``v``), then turned into x/y."""
    top = _top(s.title) if top is None else top
    direction = direction or flow_direction(s)
    nodes, edges, back, n_layers, layer = _flow_graph(s)
    shape = {n.id.strip(): n.shape for n in nodes}
    order = {n.id.strip(): i for i, n in enumerate(nodes)}

    # Dummy points carry an edge that skips layers through the layers between, so it can route around the nodes there.
    chains: dict[int, list[str]] = {}
    rows: list[list[str]] = [[] for _ in range(n_layers)]
    for key in sorted(order, key=order.__getitem__):
        rows[layer[key]].append(key)
    for k, (a, z, _) in enumerate(edges):
        if k in back:
            continue
        chain = [a]
        for lv in range(layer[a] + 1, layer[z]):
            dummy = f"~{k}:{lv}"
            rows[lv].append(dummy)
            chain.append(dummy)
        chains[k] = [*chain, z]
    preds: dict[str, list[str]] = defaultdict(list)
    succs: dict[str, list[str]] = defaultdict(list)
    for chain in chains.values():
        for p, q in itertools.pairwise(chain):
            succs[p].append(q)
            preds[q].append(p)
    # A node a loop leaves or enters stays at the outer end of its layer (the side the loops run along); the rest are
    # ordered by the mean position of their neighbours, sweeping down and up, which removes most crossings.
    looped = {edges[k][0] for k in back} | {edges[k][1] for k in back}

    def ordered(row: list[str], near_row: list[str], links_of: dict[str, list[str]]) -> list[str]:
        near = {key: i for i, key in enumerate(near_row)}
        here = {key: i for i, key in enumerate(row)}

        def bary(key: str) -> tuple[bool, float]:
            links = links_of[key]
            return key in looped, sum(near[p] for p in links) / len(links) if links else float(here[key])

        return sorted(row, key=bary)

    for row in rows:
        row.sort(key=lambda key: key in looped)
    for _ in range(4):
        for lv in range(1, n_layers):
            rows[lv] = ordered(rows[lv], rows[lv - 1], preds)
        for lv in range(n_layers - 2, -1, -1):
            rows[lv] = ordered(rows[lv], rows[lv + 1], succs)

    widest = max(sum(1.0 if not key.startswith("~") else 0.35 for key in row) for row in rows)
    d = _flow_dims(s, direction, n_layers, widest, len(back))
    w, h = d["w"], d["h"]

    def size(key: str) -> tuple[float, float]:
        """(width, height) of a node; a skip-layer dummy has no size."""
        if key.startswith("~"):
            return 0.0, 0.0
        kind = shape[key]
        if kind == "decision":
            return (w, max(h, 104.0)) if direction == "down" else (w, max(h, 128.0))
        if kind in ("start", "end"):
            return (w * 0.8, h * 0.74) if direction == "down" else (w * 0.94, h * 0.74)
        return w, h

    down = direction == "down"

    def main_len(key: str) -> float:
        sw, sh = size(key)
        return sh if down else sw

    def cross_len(key: str) -> float:
        sw, sh = size(key)
        return sw if down else sh

    dummy_slot = 30.0
    # Along the flow: each layer as long as its longest node.
    lengths = [max([main_len(key) for key in row] + [0.0]) for row in rows]
    gap = d["main_gap"]
    total_main = sum(lengths) + gap * (n_layers - 1)
    u0 = (top + 10) if down else (MARGIN + (W - 2 * MARGIN - total_main) / 2)
    starts_u = []
    u = u0
    for length in lengths:
        starts_u.append(u)
        u += length + gap
    centre_u = [su + length / 2 for su, length in zip(starts_u, lengths, strict=True)]
    # Across the flow: each layer centred.
    spans = []
    for row in rows:
        items = [cross_len(key) if not key.startswith("~") else dummy_slot for key in row]
        spans.append(sum(items) + d["cross_gap"] * max(0, len(items) - 1))
    widest_span = max(spans)
    if not down:  # a short flow across the page still gets a page's height, centred in it, not a thin strip
        widest_span = max(widest_span, 300.0)
    centre_v = MARGIN + (W - 2 * MARGIN - d["loop_room"]) / 2 if down else top + 10 + widest_span / 2
    v_of: dict[str, float] = {}
    for row, span in zip(rows, spans, strict=True):
        v = centre_v - span / 2
        for key in row:
            length = cross_len(key) if not key.startswith("~") else dummy_slot
            v_of[key] = v + length / 2
            v += length + d["cross_gap"]

    def to_xy(p: Point) -> Point:
        return (p[1], p[0]) if down else p

    boxes: dict[str, Box] = {}
    for key, lv in layer.items():
        sw, sh = size(key)
        cu, cv = centre_u[lv], v_of[key]
        cx, cy = to_xy((cu, cv))
        boxes[key] = (cx - sw / 2, cy - sh / 2, sw, sh)

    def half_main(key: str) -> float:
        return main_len(key) / 2

    # Forward edges: out of a node's far side (a decision may also leave from a side corner), into the next one's
    # near side; ports spread when several edges share a side.
    outs: dict[str, list[int]] = defaultdict(list)
    ins: dict[str, list[int]] = defaultdict(list)
    for k, chain in chains.items():
        outs[chain[0]].append(k)
        ins[chain[-1]].append(k)
    # A decision's answers leave from different corners: the one most straight ahead from the far corner, the others
    # from the side corners (the outer one is kept for loops when a loop meets the diamond).
    exit_kind: dict[int, str] = {}
    for key, ks in outs.items():
        if shape[key] != "decision" or len(ks) < 2:
            continue
        cv, half = v_of[key], cross_len(key) / 2
        corners = [(name, cv + off) for name, off in (("min", -half), ("far", 0.0), ("max", half)) if not (name == "max" and key in looped)]
        ks = sorted(ks, key=lambda k: v_of[chains[k][1]])
        if len(ks) > len(corners):  # more answers than corners: the extra ones share the far corner
            for k in ks:
                exit_kind[k] = "far"
            continue
        # The corners in order, matched to the answers in order of where they go, as close to straight as possible.
        best = min(
            itertools.combinations(corners, len(ks)),
            key=lambda pick: sum(abs(pos - v_of[chains[k][1]]) for (_, pos), k in zip(pick, ks, strict=True)),
        )
        for (name, _), k in zip(best, ks, strict=True):
            exit_kind[k] = name
    exit_v: dict[int, float] = {}
    for key, ks in outs.items():
        far = sorted((k for k in ks if exit_kind.get(k, "far") == "far"), key=lambda k: v_of[chains[k][1]])
        span = cross_len(key) - 40
        step = 0.0 if shape[key] == "decision" else 34.0
        for k, v in zip(far, _spread(len(far), v_of[key], span, step), strict=True):
            exit_v[k] = v
    entry_v: dict[int, float] = {}
    for key, ks in ins.items():
        ks = sorted(ks, key=lambda k: v_of[chains[k][-2]])
        span = cross_len(key) - 40 if shape[key] != "decision" else 0.0
        for k, v in zip(ks, _spread(len(ks), v_of[key], span, 34.0), strict=True):
            entry_v[k] = v
    # Each edge that turns in a gap gets its own place along the gap, so turns do not run on top of each other.
    turns: dict[int, list[int]] = defaultdict(list)
    for k, chain in chains.items():
        turns[layer[chain[0]]].append(k)
    turn_at: dict[int, float] = {}
    for lv, ks in turns.items():
        ks.sort(key=lambda k: (bool(edges[k][2]), v_of[chains[k][0]]))
        start, length = starts_u[lv] + lengths[lv], gap
        for j, k in enumerate(ks):
            t = 0.5 if len(ks) == 1 else 0.38 + 0.3 * j / (len(ks) - 1)
            turn_at[k] = start + length * (t if not edges[k][2] else max(t, 0.62 if down else 0.72))

    routes: list[FlowEdgeRoute] = []
    for k, chain in chains.items():
        a, z, label = edges[k]
        la = layer[a]
        kind = exit_kind.get(k, "far")
        cu = centre_u[la]
        pts: list[Point]
        if kind == "far":
            ev = exit_v.get(k, v_of[a])
            pts = [(cu + half_main(a), ev)]
            label_at = (cu + half_main(a) + (26.0 if down else _chip_w(label) / 2 + 10), ev)
        else:
            sign = -1 if kind == "min" else 1
            ev = v_of[a] + sign * cross_len(a) / 2
            pts = [(cu, ev)]
            target_v = entry_v[k] if len(chain) == 2 else v_of[chain[1]]
            # Straight out of the corner to the next point when it lies beyond the corner; else a short step out first
            # (a turn back across the diamond would cut it), then along the gap.
            pts.append((cu, target_v if sign * (target_v - ev) > 20 else ev + sign * 30))
            label_at = (cu, ev + sign * (_chip_w(label) / 2 + 12 if down else 30.0))
        cur_v = pts[-1][1]
        for step_i, key in enumerate(chain[1:], start=1):
            lv = layer[a] + step_i
            last = key == z
            nv = entry_v[k] if last else v_of[key]
            if abs(nv - cur_v) > 1:
                tu = turn_at[k] if step_i == 1 else starts_u[lv] - gap / 2
                pts += [(tu, cur_v), (tu, nv)]
                cur_v = nv
            if last:
                pts.append((centre_u[lv] - half_main(z), cur_v))
            else:
                pts.append((starts_u[lv] + lengths[lv] + gap * 0.3, cur_v))
        pts = _clean(pts)
        if kind == "far" and shape[a] != "decision" and len(pts) >= 4:
            # Several edges leave a card's far side close together: a label sits on its edge's run along the gap.
            (_, v1), (_, v2) = pts[1], pts[2]
            if abs(v2 - v1) > (_chip_w(label) + 16 if down else 60):
                label_at = (pts[1][0], (v1 + v2) / 2)
        routes.append(FlowEdgeRoute(a, z, [to_xy(p) for p in pts], label, to_xy(label_at), back=False))

    # Loops back: out of the node's outer side, along a lane outside every node, into the target's outer side.
    outer = max(v + cross_len(key) / 2 for key, v in v_of.items() if not key.startswith("~"))
    # The shortest loop runs closest to the nodes, so loops nest instead of crossing.
    for j, k in enumerate(sorted(back, key=lambda k: (layer[edges[k][0]] - layer[edges[k][1]], k))):
        a, z, label = edges[k]
        lane = outer + 46 + 26 * j
        sa = centre_u[layer[a]] + (8 if j % 2 and shape[a] != "decision" else 0)
        sz = centre_u[layer[z]] - (8 if j % 2 and shape[z] != "decision" else 0)
        pts = [(sa, v_of[a] + cross_len(a) / 2), (sa, lane), (sz, lane), (sz, v_of[z] + cross_len(z) / 2)]
        label_at = ((sa + sz) / 2, lane)
        routes.append(FlowEdgeRoute(a, z, [to_xy(p) for p in pts], label, to_xy(label_at), back=True))

    loops = d["loop_room"] if back else 0.0
    height = starts_u[-1] + lengths[-1] + BOTTOM + 6 if down else top + 10 + widest_span + loops + BOTTOM
    return FlowLayout(round(height), direction, boxes, dict(layer), routes, n_layers)


def flowchart_height(s: Flowchart) -> int:
    return flowchart_layout(s).height


def flowchart(b: Board, s: Flowchart, top: float) -> None:
    """Steps as cards, decisions as diamonds, start and end as pills; arrows follow the flow, loops run around the
    outside and the answers sit on the edges that leave a decision."""
    c = b.colors
    lay = flowchart_layout(s, top)
    nodes, *_ = _flow_graph(s)
    colors = c.seq(max(2, lay.layers))
    hi = s.highlight.strip()
    quiet = c.muted if not c.dark else mix(c.ink, c.bg, 0.4)
    for e in sorted(lay.edges, key=lambda e: e.back):
        connector(b, e.points, quiet, 4, dash="11 9" if e.back else "")
    deep = c.seq(3)[0]
    for node in nodes:
        key = node.id.strip()
        x, y, w, h = lay.boxes[key]
        col = colors[lay.layer[key]]
        lit = key == hi
        if node.shape == "decision":
            fill = col if lit else c.tint(col, 0.84 if not c.dark else 0.74)
            ink = c.on(fill) if lit else (c.solid(col) if not c.dark else c.ink)
            diamond = [(x + w / 2, y), (x + w, y + h / 2), (x + w / 2, y + h), (x, y + h / 2)]
            b.polygon(diamond, fill, stroke=c.solid(col) if not lit else fill, width=3, shadow="soft" if lit else "")
            b.text((x + w * 0.21, y + h * 0.24, w * 0.58, h * 0.52), node.label, style("bold", ink, 24, 1.05), group="decisions")
        elif node.shape in ("start", "end"):
            filled = node.shape == "start" or lit
            fill = (col if lit else deep) if filled else c.card
            ink = c.on(fill) if filled else c.ink
            b.rect((x, y, w, h), fill, rx=h / 2, stroke="" if filled else deep, stroke_width=4, shadow="lift")
            b.text((x + h * 0.3, y + 8, w - h * 0.6, h - 16), node.label, style("heavy", ink, 25, 1.05), group="ends")
        else:
            fill = col if lit else c.card
            ink = c.on(fill) if lit else c.ink
            b.rect((x, y, w, h), fill, rx=20, shadow="soft")
            if not lit:
                b.rect((x, y + 18, 7, h - 36), c.solid(col) if not c.dark else col, rx=3.5)
            card_text(
                b,
                (x + 4, y, w - 4, h),
                node.label,
                node.note,
                node.icon,
                ink=ink,
                note_ink=mix(ink, fill, 0.18) if lit else c.muted,
                icon_ink=ink if lit else (c.solid(col) if not c.dark else col),
                group="steps",
            )
    for e in lay.edges:
        if e.label:
            cx, cy = e.label_at
            chip(b, cx, cy, e.label, fill=c.card, ink=c.ink, stroke=c.edge, max_w=170 if lay.direction == "down" else 150, size=19)


# -- sequence diagram ---------------------------------------------------------------------------------------------------

_HEAD_H = 82.0
_ROW = 86.0
_SELF_EXTRA = 34.0


@dataclass
class SeqLayout:
    height: int
    heads: list[Box]
    lifelines: list[float]
    life_top: float
    life_bottom: float
    rows: list[tuple[int, int, float]]  # (from actor, to actor, y) per drawn message; -1 when it could not be read
    colw: float


def actor_index(ref: int | str, labels: Sequence[str]) -> int:
    """An actor reference (an index or a label) as an index, or -1."""
    if isinstance(ref, int):
        return ref if 0 <= ref < len(labels) else -1
    text = ref.strip()
    if text.isdigit():
        return int(text) if int(text) < len(labels) else -1
    lowered = [label.strip().lower() for label in labels]
    return lowered.index(text.lower()) if text.lower() in lowered else -1


def sequence_layout(s: SequenceDiagram, top: float | None = None) -> SeqLayout:
    top = _top(s.title) if top is None else top
    n = len(s.actors)
    colw = (W - 2 * MARGIN) / n
    xs = [MARGIN + (i + 0.5) * colw for i in range(n)]
    hw = min(colw - 34, 270.0)
    heads: list[Box] = [(x - hw / 2, top + 4, hw, _HEAD_H) for x in xs]
    labels = [a.label for a in s.actors]
    y = top + 4 + _HEAD_H + 74
    rows: list[tuple[int, int, float]] = []
    for m in s.messages:
        a, z = actor_index(m.from_id, labels), actor_index(m.to_id, labels)
        rows.append((a, z, y))
        if a >= 0 and z >= 0:
            y += _ROW + (_SELF_EXTRA if a == z else 0)
    life_bottom = max(y - _ROW + 52, top + 4 + _HEAD_H + 100)
    return SeqLayout(round(life_bottom + BOTTOM), heads, xs, top + 4 + _HEAD_H, life_bottom, rows, colw)


def sequence_height(s: SequenceDiagram) -> int:
    return sequence_layout(s).height


def sequence_diagram(b: Board, s: SequenceDiagram, top: float) -> None:
    """Actors as header cards over dashed lifelines; numbered messages top to bottom, replies dashed, a call to itself
    as a small loop; the highlighted message drawn in the strong color."""
    c = b.colors
    lay = sequence_layout(s, top)
    n = len(s.actors)
    cols = c.seq(n)
    strong = c.solid(c.at(0.62))
    hi = pick(s.highlight, len(s.messages))
    for x in lay.lifelines:
        b.line(x, lay.life_top + 8, x, lay.life_bottom, c.faint, 3, dash="2 10")
        b.circle(x, lay.life_bottom + 4, 6, c.faint)
    for i, (actor, box) in enumerate(zip(s.actors, lay.heads, strict=True)):
        col = cols[i]
        b.rect(box, c.card, rx=20, shadow="soft")
        b.rect((box[0] + 24, box[1], box[2] - 48, 7), c.solid(col) if not c.dark else col, rx=3.5)
        inner = (box[0] + 6, box[1] + 6, box[2] - 12, box[3] - 10)
        has = has_icon(actor.icon)
        card_text(
            b,
            inner,
            actor.label,
            "",
            actor.icon,
            ink=c.ink,
            note_ink=c.muted,
            icon_ink=c.solid(col) if not c.dark else col,
            label_size=26,
            group="actors",
            align="left" if has else "center",
        )
    number = 0
    for i, (m, (a, z, y)) in enumerate(zip(s.messages, lay.rows, strict=True)):
        if a < 0 or z < 0:
            continue
        number += 1
        lit = hi == i
        color = strong if lit else (c.muted if not c.dark else mix(c.ink, c.bg, 0.3))
        width = 5.0 if lit else 3.5
        dash = "10 8" if m.reply else ""
        xa, xz = lay.lifelines[a], lay.lifelines[z]
        label_style = style("bold", c.solid(strong) if lit else c.ink, 22, 1.1)
        if a == z:
            sign = -1 if a == n - 1 and n > 1 else 1
            loop = 74.0
            pts = [(xa, y), (xa + sign * loop, y), (xa + sign * loop, y + _SELF_EXTRA), (xa + sign * 6, y + _SELF_EXTRA)]
            connector(b, pts, color, width, dash=dash)
            room = lay.colw - loop - 46
            lx = xa + sign * (loop + 18) if sign > 0 else xa - loop - 18 - room
            b.text((lx, y - 8, room, 52), m.label, label_style, align="left" if sign > 0 else "right", group="msgs")
            bx = xa + sign * 26
        else:
            sign = 1 if xz > xa else -1
            connector(b, [(xa + sign * 4, y), (xz - sign * 6, y)], color, width, dash=dash)
            span = abs(xz - xa)
            # The words sit above the arrow, clear of the number badge at its start.
            box = (xa + 46, y - 56, span - 58, 46) if sign > 0 else (xz + 12, y - 56, span - 58, 46)
            fitted = b.fit(m.label, box[2], box[3], label_style)
            # A patch of the surface behind the words, so a lifeline they cross does not run through them.
            mid = box[0] + box[2] / 2
            b.rect((mid - fitted.width / 2 - 8, y - 10 - fitted.height - 2, fitted.width + 16, fitted.height + 4), c.bg, rx=6)
            b.text(box, m.label, label_style, valign="bottom", group="msgs")
            bx = xa + sign * 26
        badge = strong if lit else c.card
        b.circle(bx, y, 16, badge, stroke=strong if lit else color, stroke_width=3)
        b.text((bx - 14, y - 12, 28, 24), str(number), style("heavy", c.on(badge) if lit else c.ink, 18))


__all__ = [
    "ArchLayout",
    "ArchLink",
    "FlowEdgeRoute",
    "FlowLayout",
    "SeqLayout",
    "actor_index",
    "architecture",
    "architecture_height",
    "architecture_layout",
    "chip",
    "connector",
    "flow_direction",
    "flowchart",
    "flowchart_height",
    "flowchart_layout",
    "overlaps",
    "sequence_diagram",
    "sequence_height",
    "sequence_layout",
]
