"""Draw a slide spec in the post's colors: the SVG behind the PNG, and the marks the PowerPoint file is built from.

``layout`` turns every element into marks (boxes, lines, icons, text) on a ``diagrams.board.Board``, so slides share
the diagrams' measured type: every string is fitted to its box in the bundled fonts, never overflowing. Colors are
roles, not hex: the one focus in the ramp's strong color, the rest in tints and neutrals of the same scheme, which is
what keeps a slide from turning into a rainbow of boxes.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from inferno_ghostwriter.images.diagrams.board import Board, Colors, Placed, style
from inferno_ghostwriter.images.palettes import Scheme
from inferno_ghostwriter.images.slides.icons import icon_group, known
from inferno_ghostwriter.images.slides.spec import SlideElement, SlideSpec, size_of

Box = tuple[float, float, float, float]

# How each role is set: font, largest size, the smallest size that still reads in a blog column (px on a 1600-wide
# canvas, shown at about 700 px). Text pushed below its floor means too many words for its box (``slop.problems``).
ROLES: dict[str, tuple[str, int, int]] = {
    "headline": ("heavy", 64, 40),
    "number": ("heavy", 168, 64),
    "label": ("bold", 36, 24),
    "body": ("regular", 30, 22),
    "note": ("regular", 25, 20),
}
CONNECTOR_W = 4.0
LABEL_BOX = (300.0, 44.0)


@dataclass
class Mark:
    """One drawn thing, in the order it is drawn: what the PowerPoint builder places (``slides/deck.py``)."""

    kind: str  # shape | line | icon | text | backdrop
    element: str  # the id of the element it belongs to
    box: Box = (0, 0, 0, 0)
    shape: str = ""  # rect | rounded | pill | circle | ring | chevron | divider
    fill: str = ""
    stroke: str = ""
    stroke_width: float = 0
    radius: float = 0
    points: tuple[float, float, float, float] = (0, 0, 0, 0)  # a line: x1, y1, x2, y2
    heads: tuple[bool, bool] = (False, False)  # a line's arrowheads at its start and end
    dashed: bool = False
    icon: str = ""
    text: int = -1  # a text mark: the index of its string on the board (``Board.placed``)
    role: str = ""
    align: str = "left"
    valign: str = "top"


@dataclass
class Laid:
    spec: SlideSpec
    board: Board
    marks: list[Mark] = field(default_factory=list)
    _svg: str = ""

    @property
    def width(self) -> int:
        return self.board.width

    @property
    def height(self) -> int:
        return self.board.height

    @property
    def colors(self) -> Colors:
        return self.board.colors

    def svg(self) -> str:
        if not self._svg:
            self._svg = self.board.svg()  # fits every string (``Board.placed``)
        return self._svg

    def png(self) -> tuple[bytes, int, int]:
        from inferno_ghostwriter.images.render import svg_to_png

        return svg_to_png(self.svg(), width=self.width, background=self.colors.bg)

    def placed(self, mark: Mark) -> Placed | None:
        """How a text mark's string was fitted (after ``svg``)."""
        self.svg()
        return self.board.placed[mark.text] if 0 <= mark.text < len(self.board.placed) else None

    def text_sizes(self) -> dict[str, int]:
        """The size each element's words were set at, by element id (the smallest when one has several)."""
        sizes: dict[str, int] = {}
        for mark in self.marks:
            if mark.kind == "text" and (placed := self.placed(mark)) is not None:
                sizes[mark.element] = min(placed.fitted.size, sizes.get(mark.element, placed.fitted.size))
        return sizes


def box_of(e: SlideElement) -> Box:
    return (e.x, e.y, max(0.0, e.w), max(0.0, e.h))


def center(box: Box) -> tuple[float, float]:
    return box[0] + box[2] / 2, box[1] + box[3] / 2


def edge_point(box: Box, toward: tuple[float, float], *, round_shape: bool = False, gap: float = 10) -> tuple[float, float]:
    """Where a line from the box's center toward ``toward`` leaves the box (its ellipse for a round shape), plus a gap."""
    cx, cy = center(box)
    dx, dy = toward[0] - cx, toward[1] - cy
    if abs(dx) < 1e-6 and abs(dy) < 1e-6:
        return cx, cy
    hw, hh = max(1.0, box[2] / 2), max(1.0, box[3] / 2)
    if round_shape:
        t = 1 / math.sqrt((dx / hw) ** 2 + (dy / hh) ** 2)
    else:
        t = min(hw / abs(dx) if dx else math.inf, hh / abs(dy) if dy else math.inf)
    length = math.hypot(dx, dy)
    t += gap / length
    return cx + dx * t, cy + dy * t


class _Painter:
    def __init__(self, spec: SlideSpec, scheme: Scheme) -> None:
        width, height = size_of(spec)
        self.spec = spec
        self.c = Colors(scheme)
        self.board = Board(self.c, height, width)
        self.laid = Laid(spec, self.board)
        self.by_id = {e.id: e for e in spec.elements}
        values = [e.value for e in spec.elements if e.type == "bar" and e.value is not None]
        self.bar_max = max([abs(v) for v in values] or [1.0]) or 1.0

    # -- colors ------------------------------------------------------------------------------------------------------

    @property
    def strong(self) -> str:
        return self.c.solid(self.c.at(0.55))

    def fill_of(self, e: SlideElement) -> tuple[str, str]:
        """(fill, stroke) of a shape by its role; the focus is always the strong color."""
        c = self.c
        fill = "accent" if e.focus and e.fill != "none" else e.fill
        if e.shape == "ring":
            return "", self.strong if e.focus else c.solid(c.at(0.45))
        return {
            "accent": (self.strong, ""),
            "soft": (c.tint(c.at(0.55), 0.86 if not c.dark else 0.8), ""),
            "outline": (c.card, c.edge),
            "muted": (c.track, ""),
            "none": ("", ""),
        }[fill]

    def ink_on(self, fill: str) -> str:
        return self.c.on(fill) if fill else self.c.ink

    # -- marks -------------------------------------------------------------------------------------------------------

    def add(self, mark: Mark) -> None:
        self.laid.marks.append(mark)

    def words(self, e: SlideElement, box: Box, *, color: str, align: str, valign: str, role: str | None = None) -> None:
        if not e.text.strip():
            return
        role = role or e.role
        font, top, _ = ROLES.get(role, ROLES["label"])
        index = len(self.board._pending)
        self.board.text(box, e.text, style(font, color, top, 1.12 if role in ("headline", "number") else 1.2), align=align, valign=valign)
        self.add(Mark("text", e.id, box=box, text=index, role=role, align=align, valign=valign))

    def shape(self, e: SlideElement) -> None:
        x, y, w, h = box_of(e)
        fill, stroke = self.fill_of(e)
        c = self.c
        if e.shape == "divider":
            color = self.strong if e.focus else c.edge
            pts = (x, y + h / 2, x + w, y + h / 2) if w >= h else (x + w / 2, y, x + w / 2, y + h)
            self.board.line(*pts, color, 3)
            self.add(Mark("line", e.id, points=pts, stroke=color, stroke_width=3, shape="divider"))
            return
        radius = 0.0
        if e.shape == "circle":
            r = min(w, h) / 2
            box: Box = (x + w / 2 - r, y + h / 2 - r, 2 * r, 2 * r)
            if fill:
                self.board.circle(x + w / 2, y + h / 2, r, fill, stroke=stroke, stroke_width=2 if stroke else 0)
        elif e.shape == "ring":
            r = min(w, h) / 2 - 4
            box = (x + w / 2 - r, y + h / 2 - r, 2 * r, 2 * r)
            self.board.circle(x + w / 2, y + h / 2, r, "none", stroke=stroke, stroke_width=8)
        elif e.shape == "chevron":
            box = (x, y, w, h)
            notch = min(h * 0.42, w * 0.3)
            outline = [(x, y), (x + w - notch, y), (x + w, y + h / 2), (x + w - notch, y + h), (x, y + h), (x + notch, y + h / 2)]
            if fill:
                self.board.polygon(outline, fill, stroke=stroke, width=2 if stroke else 0)
        else:
            box = (x, y, w, h)
            radius = {"rect": 0.0, "pill": h / 2, "rounded": min(22.0, min(w, h) * 0.14)}.get(e.shape, 0.0)
            if fill:
                self.board.rect(box, fill, rx=radius, stroke=stroke, stroke_width=2 if stroke else 0)
        width = 8 if e.shape == "ring" else 2 if stroke else 0
        self.add(Mark("shape", e.id, box=box, shape=e.shape, fill=fill, stroke=stroke, stroke_width=width, radius=radius))
        if e.text.strip():
            pad = max(14.0, min(34.0, min(box[2], box[3]) * 0.12))
            inner = (box[0] + pad, box[1] + pad * 0.6, box[2] - 2 * pad, box[3] - 1.2 * pad)
            if e.shape == "chevron":
                notch = min(box[3] * 0.42, box[2] * 0.3)
                inner = (box[0] + notch + 6, inner[1], box[2] - 2 * notch - 12, inner[3])
            if e.shape in ("circle", "ring"):  # the square inside the circle
                side = box[2] * 0.72
                inner = (box[0] + (box[2] - side) / 2, box[1] + (box[3] - side) / 2, side, side)
            align = "center" if e.align == "auto" else e.align
            color = self.ink_on(fill) if e.shape != "ring" else self.c.ink
            self.words(e, inner, color=color, align=align, valign="center")

    def text(self, e: SlideElement) -> None:
        c = self.c
        color = {
            "note": c.muted,
            "number": self.strong if e.focus else c.ink,
        }.get(e.role, self.strong if e.focus and e.role == "label" else c.ink)
        holder = self.holder(box_of(e))
        if holder is not None and (fill := self.fill_of(holder)[0]) == self.strong:
            color = self.ink_on(fill)  # words on the strong color are set in white (or ink) to read on it
        align = "left" if e.align == "auto" else e.align
        self.words(e, box_of(e), color=color, align=align, valign="top")

    def icon(self, e: SlideElement) -> None:
        if not known(e.icon):
            return
        x, y, w, h = box_of(e)
        side = min(w, h)
        box = (x + (w - side) / 2, y + (h - side) / 2, side, side)
        color = self.strong if e.focus else self.c.solid(self.c.at(0.4))
        holder = self.holder(box)
        if holder is not None and (holder.fill == "accent" or holder.focus):
            color = self.c.on(self.strong)  # an icon on the strong color is drawn in white (or ink)
        self.board.add(icon_group(e.icon, box[0], box[1], side, color))
        self.add(Mark("icon", e.id, box=box, icon=e.icon, stroke=color))

    def bar(self, e: SlideElement) -> None:
        c = self.c
        x, y, w, h = box_of(e)
        full = e.max if e.max and e.max > 0 else self.bar_max
        share = max(0.0, min(1.0, abs(e.value or 0) / full))
        radius = min(h / 2, 12.0)
        self.board.rect((x, y, w, h), c.track, rx=radius)
        self.add(Mark("shape", e.id, box=(x, y, w, h), shape="rounded", fill=c.track, radius=radius))
        fill = self.strong if e.focus else c.tint(c.at(0.55), 0.55 if not c.dark else 0.5)
        filled = (x, y, max(h, w * share) if share else 0, h)
        if share:
            self.board.rect(filled, fill, rx=radius)
            self.add(Mark("shape", e.id, box=filled, shape="rounded", fill=fill, radius=radius))
        if e.text.strip():
            room = w - filled[2]
            if room >= max(140.0, h * 2.4):
                box = (x + filled[2] + 14, y, room - 18, h)
                self.words(e, box, color=self.strong if e.focus else c.ink, align="left", valign="center", role="label")
            else:
                box = (x + 14, y, max(10.0, filled[2] - 28), h)
                self.words(e, box, color=self.ink_on(fill), align="right", valign="center", role="label")

    def connector(self, e: SlideElement) -> None:
        a, b = self.by_id.get(e.start), self.by_id.get(e.end)
        if a is None or b is None or a.type == "connector" or b.type == "connector":
            return
        ba, bb = self._drawn_box(a), self._drawn_box(b)
        x1, y1 = edge_point(ba, center(bb), round_shape=a.shape in ("circle", "ring") and a.type == "shape")
        x2, y2 = edge_point(bb, center(ba), round_shape=b.shape in ("circle", "ring") and b.type == "shape")
        color = self.strong if e.focus else self.c.faint
        heads = (e.arrow == "both", e.arrow in ("end", "both"))
        self._line(x1, y1, x2, y2, color, heads, e.dashed)
        self.add(Mark("line", e.id, points=(x1, y1, x2, y2), stroke=color, stroke_width=CONNECTOR_W, heads=heads, dashed=e.dashed))
        if e.text.strip():
            mx, my = (x1 + x2) / 2, (y1 + y2) / 2
            w, h = LABEL_BOX
            fitted = self.board.fit(e.text, w - 24, h - 8, style("regular", self.c.muted, ROLES["note"][1]))
            w = min(w, fitted.width + 28)
            box = (mx - w / 2, my - h / 2, w, h)
            self.board.rect(box, self.c.bg, rx=h / 2)
            self.add(Mark("backdrop", e.id, box=box, shape="pill", fill=self.c.bg, radius=h / 2))
            self.words(e, (box[0] + 12, box[1] + 4, w - 24, h - 8), color=self.c.muted, align="center", valign="center", role="note")

    def holder(self, box: Box) -> SlideElement | None:
        """The filled shape a box sits inside (the smallest one), if any."""
        x, y, w, h = box
        inside = [
            e
            for e in self.spec.elements
            if e.type == "shape" and e.fill != "none" and e.shape not in ("divider", "ring")
            and e.x - 4 <= x and e.y - 4 <= y and x + w <= e.x + e.w + 4 and y + h <= e.y + e.h + 4
        ]  # fmt: skip
        return min(inside, key=lambda e: e.w * e.h) if inside else None

    def _drawn_box(self, e: SlideElement) -> Box:
        x, y, w, h = box_of(e)
        if e.type == "icon" or (e.type == "shape" and e.shape in ("circle", "ring")):
            side = min(w, h)
            return (x + (w - side) / 2, y + (h - side) / 2, side, side)
        return (x, y, w, h)

    def _line(self, x1: float, y1: float, x2: float, y2: float, color: str, heads: tuple[bool, bool], dashed: bool) -> None:
        head = CONNECTOR_W * 3.4
        angle = math.atan2(y2 - y1, x2 - x1)
        # Stop the shaft short of each arrowhead so its round cap does not poke through the point.
        sx = x1 + (head * 0.8 * math.cos(angle) if heads[0] else 0)
        sy = y1 + (head * 0.8 * math.sin(angle) if heads[0] else 0)
        ex = x2 - (head * 0.8 * math.cos(angle) if heads[1] else 0)
        ey = y2 - (head * 0.8 * math.sin(angle) if heads[1] else 0)
        self.board.line(sx, sy, ex, ey, color, CONNECTOR_W, dash="10 10" if dashed else "")
        tips = [(x2, y2, angle)] if heads[1] else []
        tips += [(x1, y1, angle + math.pi)] if heads[0] else []
        for tip_x, tip_y, a in tips:
            left = (tip_x - head * math.cos(a) + head * 0.62 * math.sin(a), tip_y - head * math.sin(a) - head * 0.62 * math.cos(a))
            right = (tip_x - head * math.cos(a) - head * 0.62 * math.sin(a), tip_y - head * math.sin(a) + head * 0.62 * math.cos(a))
            self.board.polygon([(tip_x, tip_y), left, right], color, stroke=color, width=CONNECTOR_W * 0.5)

    def paint(self) -> Laid:
        # Back to front as listed, except that connectors go under everything they join and words go on top (the
        # board writes every string last).
        for e in self.spec.elements:
            if e.type == "connector":
                self.connector(e)
        for e in self.spec.elements:
            {"shape": self.shape, "text": self.text, "icon": self.icon, "bar": self.bar}.get(e.type, lambda _e: None)(e)
        return self.laid


def layout(spec: SlideSpec, scheme: Scheme) -> Laid:
    """Every element of ``spec`` drawn as marks in ``scheme``'s colors (text is fitted when the SVG is written)."""
    return _Painter(spec, scheme).paint()


def render_slide_svg(spec: SlideSpec, scheme: Scheme) -> str:
    return layout(spec, scheme).svg()


def render_slide_png(spec: SlideSpec, scheme: Scheme) -> tuple[bytes, int, int]:
    return layout(spec, scheme).png()
