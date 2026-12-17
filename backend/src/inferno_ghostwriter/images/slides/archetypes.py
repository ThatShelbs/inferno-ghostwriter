"""Named slide layouts: Claude fills in the words, icons and numbers; code places every box.

Free placement (``spec.SlideSpec``: every element a box Claude positions) can draw anything, and is also why so many
slides land on the same few weak looks. A layout is the other way in: Claude picks one of a handful of designs a good
presentation designer reaches for (key points with one featured, a big number, three stats, the old way against the
new, a pull quote, a roadmap, a row of icons) and fills a small typed spec (``SlideFill``); ``to_spec`` places the
boxes in code and returns an ordinary ``SlideSpec``, so the drawing, the slop check, the PowerPoint file, Edit and
Source all work on it unchanged.

Every layout features one item (bigger, in the strong color), keeps its parts on one grid and leaves air. Boxes are
sized by measuring the words in the bundled fonts, so type is set at its role's size (quieter items a step smaller on
purpose) instead of shrinking to fit. Placement is pure: the same fill on the same canvas gives the same slide.
Element ids name what they hold (``p2_label``, ``stat1_number``) so the slop check's findings read against the fill.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Annotated, Any, Literal

from PIL import Image, ImageDraw
from pydantic import BaseModel, Field, TypeAdapter

from inferno_ghostwriter.images.diagrams.board import MIN_TEXT, fmt, style
from inferno_ghostwriter.images.memes.text import Fitted, fit_text
from inferno_ghostwriter.images.slides.icons import known
from inferno_ghostwriter.images.slides.render import ROLES
from inferno_ghostwriter.images.slides.slop import MAX_TEXTS, SIZED_LAYOUTS
from inferno_ghostwriter.images.slides.spec import CANVASES, SlideSpec

LayoutId = Literal["key_points", "big_number", "stat_trio", "old_vs_new", "quote_takeaway", "roadmap", "icon_row"]

ICON_HELP = "An icon name from the icon list that shows this item's meaning (not decoration)."
FOCUS_HELP = "True for the one item the reader should see first; it is drawn bigger and in the strong color."


# -- what Claude fills ---------------------------------------------------------------------------------------------------


class KeyPoint(BaseModel):
    icon: str = Field(description=ICON_HELP)
    label: str = Field(description="The point in 1-5 words, in the post's own terms.")
    body: str = Field(description="One short line that makes the point concrete (4-9 words), no full stop needed.")
    focus: bool = Field(False, description=FOCUS_HELP)


class KeyPointsFill(BaseModel):
    layout: Literal["key_points"] = "key_points"
    headline: str = Field("", description="Optional: the claim the points add up to (an assertion, at most 8 words). Empty for none.")
    points: list[KeyPoint] = Field(min_length=3, max_length=4, description="3 or 4 points; mark one as the focus.")
    alt: str = Field("", description="Alt text: what the slide shows, in one sentence.")


class SupportBar(BaseModel):
    label: str = Field(description="What this bar measures, 1-3 words.")
    value: float = Field(description="Its value.")
    display: str = Field("", description="How the value is written on the bar ('62%'); empty = the value as a number.")
    focus: bool = Field(False, description="True for the bar the big number is about (at most one).")


class BigNumberFill(BaseModel):
    layout: Literal["big_number"] = "big_number"
    headline: str = Field("", description="Optional claim above it (at most 8 words); usually leave it empty.")
    number: str = Field(description="The number itself, as it should read: '62', '3.4', '$1.2M', '11'.")
    unit: str = Field("", description="Its unit: '%', 'x', 'min', 'hours'; empty for none.")
    context: str = Field(description="One line saying what the number counts (5-12 words), lower case start is fine.")
    bars: list[SupportBar] = Field(
        default_factory=list, max_length=4, description="Optional: up to 4 bars that put the number in context (a breakdown)."
    )
    bar_max: float | None = Field(None, description="The value of a full bar (100 for percentages); empty = the largest bar.")
    data_is_illustrative: bool = Field(False, description="True when the numbers are made up to show the idea, not the post's.")
    alt: str = Field("", description="Alt text: what the slide shows, in one sentence.")


class Stat(BaseModel):
    number: str = Field(description="The figure with its unit, at most 6 characters if you can: '11 min', '0', '$40', '3.2x'.")
    label: str = Field(description="What it counts, 2-6 words.")
    focus: bool = Field(False, description=FOCUS_HELP)


class StatTrioFill(BaseModel):
    layout: Literal["stat_trio"] = "stat_trio"
    headline: str = Field("", description="Optional claim the three numbers prove (at most 8 words). Empty for none.")
    stats: list[Stat] = Field(min_length=3, max_length=3, description="Exactly three numbers; mark the one that matters as focus.")
    data_is_illustrative: bool = Field(False, description="True when the numbers are made up to show the idea, not the post's.")
    alt: str = Field("", description="Alt text: what the slide shows, in one sentence.")


class Pair(BaseModel):
    old: str = Field(description="How it was, 2-5 words.")
    new: str = Field(description="How it is now, on the same point, 2-6 words.")


class OldVsNewFill(BaseModel):
    layout: Literal["old_vs_new"] = "old_vs_new"
    headline: str = Field(
        "",
        description="Optional claim (at most 8 words). Shown only when there is room: with 3 pairs and a change label it is "
        "left off (nine pieces of text at most).",
    )
    old_label: str = Field(description="Name of the old way, 1-3 words.")
    new_label: str = Field(description="Name of the new way, 1-3 words.")
    pairs: list[Pair] = Field(min_length=2, max_length=3, description="2 or 3 matching points: the same aspect, old vs new.")
    change: str = Field("", description="Optional: what changed, 1-3 words, written on the arrow between them.")
    old_icon: str = Field("", description="Optional icon for the old way; empty = a cross.")
    new_icon: str = Field("", description="Optional icon for the new way; empty = a check.")
    alt: str = Field("", description="Alt text: what the slide shows, in one sentence.")


class QuoteTakeawayFill(BaseModel):
    layout: Literal["quote_takeaway"] = "quote_takeaway"
    quote: str = Field(description="A short quote the post itself contains, word for word (at most 12 words), no quote marks.")
    attribution: str = Field("", description="Who said it, as the post names them (a few words); empty for none.")
    takeaway: str = Field(description="What the reader should do or think because of it, one line (5-12 words).")
    icon: str = Field("", description="Optional icon for the takeaway; empty = a light bulb.")
    alt: str = Field("", description="Alt text: what the slide shows, in one sentence.")


class Step(BaseModel):
    label: str = Field(description="The step, 1-3 words.")
    note: str = Field("", description="A short note under it (3-7 words); empty for none.")
    focus: bool = Field(False, description=FOCUS_HELP)


class RoadmapFill(BaseModel):
    layout: Literal["roadmap"] = "roadmap"
    headline: str = Field("", description="Optional claim about the path (at most 8 words). Empty for none.")
    steps: list[Step] = Field(
        min_length=3,
        max_length=5,
        description="3-5 steps in order; mark one as focus. With 5 steps (or 4 and a headline) only the notes nearest the "
        "focus are shown: nine pieces of text at most.",
    )
    alt: str = Field("", description="Alt text: what the slide shows, in one sentence.")


class IconItem(BaseModel):
    icon: str = Field(description=ICON_HELP)
    label: str = Field(description="1-3 words.")
    focus: bool = Field(False, description=FOCUS_HELP)


class IconRowFill(BaseModel):
    layout: Literal["icon_row"] = "icon_row"
    headline: str = Field("", description="Optional claim (at most 8 words); usually empty for an icon image.")
    items: list[IconItem] = Field(min_length=2, max_length=4, description="2-4 icons with a label each; one is the focus.")
    alt: str = Field("", description="Alt text: what the slide shows, in one sentence.")


SlideFill = Annotated[
    KeyPointsFill | BigNumberFill | StatTrioFill | OldVsNewFill | QuoteTakeawayFill | RoadmapFill | IconRowFill,
    Field(discriminator="layout"),
]
FILL_ADAPTER: TypeAdapter[SlideFill] = TypeAdapter(SlideFill)


class SlideFillDesign(BaseModel):
    """One body image designed as a slide from a named layout (code places the boxes and draws it)."""

    fill: SlideFill
    caption: str = Field(description="Caption in the author's style, without the credit.")


def parse_fill(data: object) -> SlideFill:
    """A fill from a dict (or JSON string), validated against its layout."""
    if isinstance(data, str | bytes):
        return FILL_ADAPTER.validate_json(data)
    return FILL_ADAPTER.validate_python(data)


# -- the catalog ----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Layout:
    id: str
    name: str
    use_when: str
    kinds: tuple[str, ...]
    canvases: tuple[str, ...]
    default_canvas: str = "16:9"

    @property
    def sizes_vary(self) -> bool:
        """Whether code placement guarantees size variety (the slop check then skips identical cards and coverage)."""
        return self.id in SIZED_LAYOUTS


_SHAPES = ("16:9", "3:2", "1:1", "4:5")
LAYOUTS: dict[str, Layout] = {
    lay.id: lay
    for lay in (
        Layout(
            "key_points",
            "Key points",
            "a section's 3 or 4 points in one view (a summary slide): one point featured in a large card, the rest quieter beside it",
            ("diagram",),
            _SHAPES,
        ),
        Layout(
            "big_number",
            "Big number",
            "one number is the point; optional bars (up to 4) break it down",
            ("chart", "diagram"),
            (*_SHAPES, "banner"),
        ),
        Layout(
            "stat_trio",
            "Three stats",
            "three numbers that together make the case, one of them the headline figure",
            ("chart", "diagram"),
            (*_SHAPES, "banner"),
        ),
        Layout(
            "old_vs_new",
            "Old way vs new way",
            "a before/after or a replaced practice: 2-3 matching points, the old side small and grey, the new side large",
            ("diagram",),
            _SHAPES,
        ),
        Layout(
            "quote_takeaway",
            "Quote and takeaway",
            "a short line the post quotes carries the section; pair it with what the reader should do about it",
            ("diagram",),
            _SHAPES,
        ),
        Layout(
            "roadmap",
            "Roadmap",
            "3-5 steps or stages in order, one of them the one that matters (the slow, risky or new one)",
            ("diagram",),
            _SHAPES,
        ),
        Layout(
            "icon_row",
            "Icon row",
            "2-4 concepts named by an icon and a word or two; for an icon image",
            ("icon", "diagram"),
            ("banner", *_SHAPES),
            "banner",
        ),
    )
}


def layouts_for(kind: str) -> list[Layout]:
    return [lay for lay in LAYOUTS.values() if kind in lay.kinds]


def menu(kind: str = "") -> str:
    """The layout list for a prompt: one line each (id, name, when to use it, which kinds)."""
    rows = layouts_for(kind) if kind else list(LAYOUTS.values())
    return "\n".join(f"- `{lay.id}` ({lay.name}): {lay.use_when}. For {', '.join(lay.kinds)} images." for lay in rows)


def guide(layout: str) -> str:
    """What the fill prompt says about one layout (``$layout_guide``)."""
    lay = LAYOUTS.get(layout) or LAYOUTS["key_points"]
    return f"`{lay.id}` ({lay.name}): {lay.use_when}. {_GUIDES[lay.id]}"


_GUIDES = {
    "key_points": "Mark the point that matters most as focus: it gets the big card. Keep every label 1-5 words and every "
    "body line under ten words; with 4 points and a headline the whole slide must stay near 34 words.",
    "big_number": "The number must be one the post gives (or set data_is_illustrative). Bars are optional; when you give "
    "them, they share one scale and the bar the number is about is the focus.",
    "stat_trio": "Three figures the post gives, each with a 2-6 word label; the focus is drawn largest.",
    "old_vs_new": "Pairs line up row by row, so each pair is the same aspect (cost, speed, failure mode). The new way is "
    "the focus by design; the change label says what made the difference.",
    "quote_takeaway": "Quote the post word for word; never invent a quote or a speaker. The takeaway is your line, in the author's voice.",
    "roadmap": "Steps in order, labels 1-3 words; mark the step the post dwells on as focus.",
    "icon_row": "Each icon must say its label's meaning; one item is the focus.",
}


# -- measuring -------------------------------------------------------------------------------------------------------------

_DRAW = ImageDraw.Draw(Image.new("RGB", (1, 1)))
_SPACING = {"headline": 1.12, "number": 1.12}
# The quieter items' type: a step below the role's full size, so the focus reads first.
QUIET = {"label": 30, "number": 104}


def measure(text: str, role: str, width: float, size: int = 0) -> Fitted:
    """How ``text`` sets in a box ``width`` wide at ``size`` (default: the role's full size), the way the renderer
    fits it (``render.ROLES``, the bundled fonts)."""
    font, top, _ = ROLES[role]
    s = style(font, "#000000", min(size or top, top), _SPACING.get(role, 1.2))
    return fit_text(_DRAW, " ".join(text.split()), max(1, int(width)), 100_000, s, min_size=MIN_TEXT)


@dataclass
class _Slide:
    """The boxes of one slide as they are placed."""

    canvas: str
    elements: list[dict[str, Any]] = field(default_factory=list)

    @property
    def W(self) -> float:
        return CANVASES[self.canvas][0]

    @property
    def H(self) -> float:
        return CANVASES[self.canvas][1]

    @property
    def wide(self) -> bool:
        return self.W > self.H * 1.2

    @property
    def my(self) -> float:
        return max(64.0, round(min(self.W, self.H) * 0.09))

    @property
    def mx(self) -> float:
        return max(self.my, round(self.W * 0.075))

    @property
    def cw(self) -> float:
        return self.W - 2 * self.mx

    def add(self, id_: str, type_: str, x: float, y: float, w: float, h: float, **more: Any) -> dict[str, Any]:
        element = {"id": id_, "type": type_, "x": round(x, 1), "y": round(y, 1), "w": round(w, 1), "h": round(h, 1), **more}
        self.elements.append(element)
        return element

    def text(
        self,
        id_: str,
        x: float,
        y: float,
        w: float,
        text: str,
        role: str,
        *,
        size: int = 0,
        align: str = "left",
        focus: bool = False,
        tight: bool = False,
    ) -> tuple[float, float]:
        """A text box at (x, y), ``w`` wide (narrowed to the words when ``tight``), as tall as the words set at
        ``size``; returns its (width, height). Nothing is added for empty text."""
        if not text.strip():
            return 0.0, 0.0
        fitted = measure(text, role, w, size)
        h = fitted.height + 4
        if tight:
            narrow = min(w, fitted.width + 10)
            x += {"center": (w - narrow) / 2, "right": w - narrow}.get(align, 0)
            w = narrow
        self.add(id_, "text", x, y, w, h, text=" ".join(text.split()), role=role, align=align, focus=focus)
        return w, h

    def shape(
        self, id_: str, x: float, y: float, w: float, h: float, *, shape: str = "rounded", fill: str = "soft", focus: bool = False
    ) -> None:
        self.add(id_, "shape", x, y, w, h, shape=shape, fill=fill, focus=focus)

    def icon(self, id_: str, x: float, y: float, size: float, name: str, *, focus: bool = False) -> bool:
        if not known(name):
            return False
        self.add(id_, "icon", x, y, size, size, icon=name, focus=focus)
        return True

    def divider(self, id_: str, x: float, y: float, w: float, h: float) -> None:
        self.add(id_, "shape", x, y, w, h, shape="divider", fill="none")

    def headline(self, text: str, share: float = 0.82) -> float:
        """The claim at the top left (if any); returns where the content below it starts."""
        if not text.strip():
            return self.my
        width = self.cw * (share if self.wide else 1.0)
        size = 64 if len(measure(text, "headline", width).lines) <= 2 else 52
        _, h = self.text("headline", self.mx, self.my, width, text, "headline", size=size)
        return self.my + h + self.H * (0.07 if self.wide else 0.05)


def _place(top: float, avail: float, h: float) -> float:
    """Where a block ``h`` tall starts in the space below ``top``: a little above the middle (the optical center)."""
    return top + max(0.0, (avail - h) * 0.42)


def _focus(flags: list[bool], default: int = 0) -> int:
    return next((i for i, f in enumerate(flags) if f), default)


def _height(text: str, role: str, width: float, size: int = 0) -> float:
    return measure(text, role, width, size).height + 4 if text.strip() else 0.0


# -- key points -----------------------------------------------------------------------------------------------------------


def _key_points(f: KeyPointsFill, s: _Slide) -> None:
    points = f.points[:4]
    k = _focus([p.focus for p in points])
    rest = [(i, p) for i, p in enumerate(points) if i != k]
    top = s.headline(f.headline)
    avail = s.H - s.my - top
    x0, cw = s.mx, s.cw
    feat = points[k]
    n = max(1, len(rest))

    if s.wide:
        fw = cw * 0.4
        gap = cw * 0.075
        sx, sw = x0 + fw + gap, cw - fw - gap
        cs = min(s.H * 0.12, avail / n * 0.56)
        tx = sx + cs * 1.42
        tw = sx + sw - tx
        needs = [_height(p.label, "label", tw, QUIET["label"]) + 8 + _height(p.body, "note", tw) for _, p in rest]
        need = max(max(needs), cs)
        rh = max(min(avail / n, s.H * 0.25), need * 1.5)
        if rh * n > avail:  # long words: give up air before anything else
            rh = max(avail / n, need + 24)
        p_ = fw * 0.11
        isz = min(160.0, fw * 0.3)
        lab_h = _height(feat.label, "label", fw - 2 * p_)
        body_h = _height(feat.body, "body", fw - 2 * p_)
        words_h = p_ * 1.2 + lab_h + 12 + body_h + p_
        if rh * n < p_ + isz + words_h:  # a smaller icon before a card taller than its neighbours
            isz = max(72.0, min(isz, max(avail, rh * n) - p_ - words_h))
        fh = max(rh * n, p_ + isz + words_h)
        rh = fh / n
        by = _place(top, avail, fh)
        # The featured point: a large card in the strong color, its icon at the top, its words at the bottom.
        s.shape(f"p{k + 1}_card", x0, by, fw, fh, fill="accent", focus=True)
        s.icon(f"p{k + 1}_icon", x0 + p_, by + p_, isz, feat.icon)
        ty = by + fh - p_ - body_h - 12 - lab_h
        s.text(f"p{k + 1}_label", x0 + p_, ty, fw - 2 * p_, feat.label, "label")
        s.text(f"p{k + 1}_body", x0 + p_, ty + lab_h + 12, fw - 2 * p_, feat.body, "body")
        # The others: quiet rows, an icon in a pale circle and two lines of words, hairlines between them.
        for row, (i, p) in enumerate(rest):
            ry = by + row * rh
            _quiet_row(s, i, p, sx, ry, sw, rh, cs, tx, tw)
            if row:
                s.divider(f"rule{row}", sx, ry - 1, sw, 2)
        return

    p_ = cw * 0.065
    isz = min(150.0, cw * 0.16)
    tx = x0 + p_ + isz + p_ * 0.9
    tw = x0 + cw - p_ - tx
    lab_h = _height(feat.label, "label", tw)
    body_h = _height(feat.body, "body", tw)
    fh = max(isz, lab_h + 12 + body_h) + 2 * p_
    gap = s.H * 0.05
    cs = min(s.W * 0.095, 110.0)
    rtx = x0 + cs * 1.42
    rtw = x0 + cw - rtx
    needs = [_height(p.label, "label", rtw, QUIET["label"]) + 8 + _height(p.body, "note", rtw) for _, p in rest]
    region = avail - fh - gap
    need = max(max(needs), cs)
    rh = max(min(region / n, s.H * 0.17), need * 1.45)
    if rh * n > region:
        rh = max(region / n, need + 24)
    block = fh + gap + rh * n
    by = _place(top, avail, block)
    s.shape(f"p{k + 1}_card", x0, by, cw, fh, fill="accent", focus=True)
    s.icon(f"p{k + 1}_icon", x0 + p_, by + (fh - isz) / 2, isz, feat.icon)
    ty = by + (fh - lab_h - 12 - body_h) / 2
    s.text(f"p{k + 1}_label", tx, ty, tw, feat.label, "label")
    s.text(f"p{k + 1}_body", tx, ty + lab_h + 12, tw, feat.body, "body")
    for row, (i, p) in enumerate(rest):
        ry = by + fh + gap + row * rh
        _quiet_row(s, i, p, x0, ry, cw, rh, cs, rtx, rtw)
        if row:
            s.divider(f"rule{row}", x0, ry - 1, cw, 2)


def _quiet_row(s: _Slide, i: int, p: KeyPoint, x: float, y: float, w: float, h: float, cs: float, tx: float, tw: float) -> None:
    if known(p.icon):
        cy = y + (h - cs) / 2
        s.shape(f"p{i + 1}_circle", x, cy, cs, cs, shape="circle", fill="soft")
        side = cs * 0.54
        s.icon(f"p{i + 1}_icon", x + (cs - side) / 2, cy + (cs - side) / 2, side, p.icon)
    lab_h = _height(p.label, "label", tw, QUIET["label"])
    body_h = _height(p.body, "note", tw)
    ty = y + (h - lab_h - (8 + body_h if body_h else 0)) / 2
    s.text(f"p{i + 1}_label", tx, ty, tw, p.label, "label", size=QUIET["label"], tight=True)
    s.text(f"p{i + 1}_body", tx, ty + lab_h + 8, tw, p.body, "note", tight=True)


# -- big number -----------------------------------------------------------------------------------------------------------


def number_text(number: str, unit: str) -> str:
    number, unit = number.strip(), unit.strip()
    if not unit:
        return number
    return f"{number} {unit}" if unit[0].isalpha() and len(unit) > 1 else f"{number}{unit}"


def _values_on_bars(f: BigNumberFill) -> bool:
    """Whether every bar can carry its value as its own text within nine pieces of text; when not, each value joins
    its bar's label ("Refunds · 9%"), so no bar loses its number."""
    return 2 + bool(f.headline.strip()) + 2 * len(f.bars) <= MAX_TEXTS


def _bars(s: _Slide, f: BigNumberFill, x: float, y: float, w: float, *, beside: bool) -> float:
    """The supporting bars from ``y``; returns their total height (measure with ``y`` = 0 first)."""
    on_bars = _values_on_bars(f)
    bh = max(36.0, min(56.0, s.H * 0.06))
    gap = s.H * (0.035 if beside else 0.04)
    cy = y
    labels = []
    for bar in f.bars:
        value = bar.display.strip() or fmt(bar.value)
        labels.append(bar.label.strip() if on_bars else f"{bar.label.strip()} \u00b7 {value}")
    # Beside the bars, the label column is as wide as the longest label (up to half the width), so none wraps.
    widest = max((measure(t, "label", w, QUIET["label"]).width for t in labels), default=0)
    lab_w = min(w * 0.5, widest + 40) if beside else w
    for j, bar in enumerate(f.bars):
        value = bar.display.strip() or fmt(bar.value)
        label = labels[j]
        text = value if on_bars else ""
        lab_h = _height(label, "label", lab_w - 20, QUIET["label"])
        if beside:
            row = max(bh, lab_h)
            s.text(f"bar{j + 1}_label", x, cy + (row - lab_h) / 2, lab_w - 20, label, "label", size=QUIET["label"], tight=True)
            s.add(
                f"bar{j + 1}",
                "bar",
                x + lab_w,
                cy + (row - bh) / 2,
                w - lab_w,
                bh,
                value=bar.value,
                max=f.bar_max,
                text=text,
                focus=bar.focus,
            )
        else:
            row = lab_h + 10 + bh
            s.text(f"bar{j + 1}_label", x, cy, w - 20, label, "label", size=QUIET["label"], tight=True)
            s.add(f"bar{j + 1}", "bar", x, cy + lab_h + 10, w, bh, value=bar.value, max=f.bar_max, text=text, focus=bar.focus)
        cy += row + gap
    return cy - gap - y if f.bars else 0.0


def _big_number(f: BigNumberFill, s: _Slide) -> None:
    big = number_text(f.number, f.unit)
    top = s.headline(f.headline)
    avail = s.H - s.my - top
    x0, cw = s.mx, s.cw
    if not f.bars:
        # The number and what it counts side by side (stacked on a tall canvas), split by a hairline.
        if s.wide:
            nw = measure(big, "number", cw * 0.48).width + 10
            num_h = _height(big, "number", nw)
            gap = cw * 0.05
            cx = x0 + nw + 2 * gap
            ctx_w = min(cw * 0.46, x0 + cw - cx)
            ctx_h = _height(f.context, "body", ctx_w)
            h = max(num_h, ctx_h)
            y = _place(top, avail, h)
            s.text("number", x0, y + (h - num_h) / 2, nw, big, "number", focus=True)
            s.divider("rule", x0 + nw + gap - 1, y + h * 0.1, 2, h * 0.8)
            s.text("context", cx, y + (h - ctx_h) / 2, ctx_w, f.context, "body", tight=True)
            return
        num_h = _height(big, "number", cw)
        ctx_h = _height(f.context, "body", cw * 0.8)
        h = num_h + 24 + ctx_h
        y = _place(top, avail, h)
        s.text("number", x0, y, cw, big, "number", focus=True, tight=True)
        s.text("context", x0, y + num_h + 24, cw * 0.8, f.context, "body", tight=True)
        return
    if s.wide:
        lw = cw * (0.36 if s.canvas == "banner" else 0.4)
        gap = cw * 0.08
        rx, rw = x0 + lw + gap, cw - lw - gap
        num_h = _height(big, "number", lw)
        ctx_h = _height(f.context, "body", lw * 0.94)
        left = num_h + 16 + ctx_h
        beside = s.canvas == "banner"
        right = _bars(_Slide(s.canvas), f, 0, 0, rw, beside=beside)
        mid = top + avail * 0.46
        s.text("number", x0, mid - left / 2, lw, big, "number", focus=True, tight=True)
        s.text("context", x0, mid - left / 2 + num_h + 16, lw * 0.94, f.context, "body", tight=True)
        _bars(s, f, rx, mid - right / 2, rw, beside=beside)
        return
    num_h = _height(big, "number", cw * 0.9)
    ctx_h = _height(f.context, "body", cw * 0.86)
    right = _bars(_Slide(s.canvas), f, 0, 0, cw, beside=False)
    gap = s.H * 0.07
    h = num_h + 16 + ctx_h + gap + right
    y = _place(top, avail, h)
    s.text("number", x0, y, cw * 0.9, big, "number", focus=True, tight=True)
    s.text("context", x0, y + num_h + 16, cw * 0.86, f.context, "body", tight=True)
    _bars(s, f, x0, y + num_h + 16 + ctx_h + gap, cw, beside=False)


# -- three stats ----------------------------------------------------------------------------------------------------------


def _stat_trio(f: StatTrioFill, s: _Slide) -> None:
    stats = f.stats[:3]
    k = _focus([st.focus for st in stats])
    top = s.headline(f.headline)
    avail = s.H - s.my - top
    x0, cw = s.mx, s.cw
    big = 150 if s.canvas == "banner" else 168
    small = 92 if s.canvas == "banner" else QUIET["number"]
    if s.wide:
        gap = cw * 0.06
        weights = [1.45 if i == k else 1.0 for i in range(len(stats))]
        unit = (cw - gap * (len(stats) - 1)) / sum(weights)
        widths = [unit * wt for wt in weights]
        nums = [_height(st.number, "number", widths[i], big if i == k else small) for i, st in enumerate(stats)]
        labs = [_height(st.label, "label", widths[i] * 0.92, 0 if i == k else QUIET["label"]) for i, st in enumerate(stats)]
        base = max(nums)
        h = base + 14 + max(labs)
        y = _place(top, avail, h)
        x = x0
        for i, st in enumerate(stats):
            size = big if i == k else small
            s.text(f"stat{i + 1}_number", x, y + base - nums[i], widths[i], st.number, "number", size=size, focus=i == k, tight=True)
            s.text(
                f"stat{i + 1}_label",
                x,
                y + base + 14,
                widths[i] * 0.92,
                st.label,
                "label",
                size=0 if i == k else QUIET["label"],
                tight=True,
            )
            x += widths[i]
            if i < len(stats) - 1:
                s.divider(f"rule{i + 1}", x + gap / 2 - 1, y + base - min(nums), 2, h - base + min(nums))
                x += gap
        return
    # Tall: the focus figure on top, the other two side by side under a hairline.
    others = [i for i in range(len(stats)) if i != k]
    num_h = _height(stats[k].number, "number", cw, big)
    lab_h = _height(stats[k].label, "label", cw * 0.8)
    gap = s.H * 0.06
    colw = (cw - cw * 0.08) / 2
    nums = [_height(stats[i].number, "number", colw, small) for i in others]
    labs = [_height(stats[i].label, "label", colw * 0.92, QUIET["label"]) for i in others]
    lower = max(nums) + 12 + max(labs)
    h = num_h + 12 + lab_h + gap + lower
    y = _place(top, avail, h)
    s.text(f"stat{k + 1}_number", x0, y, cw, stats[k].number, "number", size=big, focus=True, tight=True)
    s.text(f"stat{k + 1}_label", x0, y + num_h + 12, cw * 0.8, stats[k].label, "label", tight=True)
    ly = y + num_h + 12 + lab_h + gap
    s.divider("rule1", x0, ly - gap / 2 - 1, cw, 2)
    for col, i in enumerate(others):
        x = x0 + col * (colw + cw * 0.08)
        s.text(f"stat{i + 1}_number", x, ly + max(nums) - nums[col], colw, stats[i].number, "number", size=small, tight=True)
        s.text(f"stat{i + 1}_label", x, ly + max(nums) + 12, colw * 0.92, stats[i].label, "label", size=QUIET["label"], tight=True)


# -- old way vs new way ---------------------------------------------------------------------------------------------------


def _old_vs_new(f: OldVsNewFill, s: _Slide) -> None:
    pairs = f.pairs[:3]
    texts = 2 + 2 * len(pairs) + bool(f.change.strip()) + bool(f.headline.strip())
    top = s.headline(f.headline if texts <= MAX_TEXTS else "")
    avail = s.H - s.my - top
    x0, cw = s.mx, s.cw
    old_icon = f.old_icon if known(f.old_icon) else "cross"
    new_icon = f.new_icon if known(f.new_icon) else "check"
    change_w = measure(f.change, "note", 300).width + 40 if f.change.strip() else 0.0

    def panel(prefix: str, x: float, y: float, w: float, pad: float, isz: float, label: str, icon: str, new: bool) -> tuple[float, float]:
        """Header (icon + name) of one side at (x, y); returns (header height, text x)."""
        lab_size = 0 if new else QUIET["label"]
        lw = w - 2 * pad - isz - 20
        lab_h = _height(label, "label", lw, lab_size)
        hh = max(isz, lab_h)
        s.icon(f"{prefix}_icon", x + pad, y + (hh - isz) / 2, isz, icon, focus=new)
        s.text(f"{prefix}_label", x + pad + isz + 20, y + (hh - lab_h) / 2, lw, label, "label", size=lab_size, focus=new, tight=True)
        return hh, x + pad

    if s.wide:
        gap = max(cw * 0.12, change_w + 70)
        ow = (cw - gap) * 0.4
        nw = cw - gap - ow
        ox, nx = x0, x0 + ow + gap
        po, pn = ow * 0.1, nw * 0.08
        io, inn = 56.0, 88.0
        rows = [max(_height(p.old, "note", ow - 2 * po), _height(p.new, "body", nw - 2 * pn)) for p in pairs]
        rg, hg = 22.0, 34.0
        ho = max(io, _height(f.old_label, "label", ow - 2 * po - io - 20, QUIET["label"]))
        hn = max(inn, _height(f.new_label, "label", nw - 2 * pn - inn - 20))
        body = sum(rows) + rg * (len(rows) - 1)
        nh = pn + hn + hg + body + pn
        ny = _place(top, avail, nh)
        rows_top = ny + pn + hn + hg
        oy = rows_top - hg - ho - po
        oh = nh - 2 * (oy - ny)
        s.shape("old", ox, oy, ow, oh, fill="muted")
        s.shape("new", nx, ny, nw, nh, fill="soft")
        panel("old", ox, oy + po, ow, po, io, f.old_label, old_icon, False)
        panel("new", nx, ny + pn, nw, pn, inn, f.new_label, new_icon, True)
        ry = rows_top
        for j, (p, rh) in enumerate(zip(pairs, rows, strict=True)):
            s.text(f"old{j + 1}", ox + po, ry, ow - 2 * po, p.old, "note", tight=True)
            s.text(f"new{j + 1}", nx + pn, ry, nw - 2 * pn, p.new, "body", tight=True)
            ry += rh + rg
    else:
        ow, nw = cw * 0.68, cw
        po, pn = ow * 0.07, nw * 0.07
        io, inn = 52.0, 80.0
        ho = max(io, _height(f.old_label, "label", ow - 2 * po - io - 20, QUIET["label"]))
        hn = max(inn, _height(f.new_label, "label", nw - 2 * pn - inn - 20))
        olds = [_height(p.old, "note", ow - 2 * po) for p in pairs]
        news = [_height(p.new, "body", nw - 2 * pn) for p in pairs]
        rg, hg = 16.0, 26.0
        oh = po + ho + hg + sum(olds) + rg * (len(olds) - 1) + po
        nh = pn + hn + hg + sum(news) + 20 * (len(news) - 1) + pn
        gap = max(s.H * 0.08, 96.0)
        h = oh + gap + nh
        oy = _place(top, avail, h)
        ox = x0 + (cw - ow) / 2
        ny = oy + oh + gap
        s.shape("old", ox, oy, ow, oh, fill="muted")
        s.shape("new", x0, ny, nw, nh, fill="soft")
        panel("old", ox, oy + po, ow, po, io, f.old_label, old_icon, False)
        panel("new", x0, ny + pn, nw, pn, inn, f.new_label, new_icon, True)
        ry = oy + po + ho + hg
        for j, (p, rh) in enumerate(zip(pairs, olds, strict=True)):
            s.text(f"old{j + 1}", ox + po, ry, ow - 2 * po, p.old, "note", tight=True)
            ry += rh + rg
        ry = ny + pn + hn + hg
        for j, (p, rh) in enumerate(zip(pairs, news, strict=True)):
            s.text(f"new{j + 1}", x0 + pn, ry, nw - 2 * pn, p.new, "body", tight=True)
            ry += rh + 20
    s.add("change", "connector", 0, 0, 0, 0, start="old", end="new", text=f.change.strip(), role="note", arrow="end")


# -- quote and takeaway ---------------------------------------------------------------------------------------------------

MARK = "“"


def _quote_takeaway(f: QuoteTakeawayFill, s: _Slide) -> None:
    top = s.my
    avail = s.H - 2 * s.my
    x0, cw = s.mx, s.cw
    quote = f.quote.strip().strip("\"'“”")
    attribution = f.attribution.strip().lstrip("-–— ")
    attribution = f"— {attribution}" if attribution else ""
    icon = f.icon if known(f.icon) else "bulb"
    mark_w = 120.0
    if s.wide:
        qx = x0 + mark_w + 20
        qw = cw * 0.6 - mark_w - 20
        q_h = _height(quote, "headline", qw)
        a_h = _height(attribution, "note", qw)
        left = q_h + (24 + a_h if a_h else 0)
        cardw = cw * 0.31
        cx = x0 + cw - cardw
        p_ = cardw * 0.13
        isz = 76.0
        t_h = _height(f.takeaway, "body", cardw - 2 * p_)
        ch = p_ + isz + 26 + t_h + p_
        mid = top + avail * 0.46
        qy = mid - left / 2
        s.text("mark", x0, qy - 18, mark_w, MARK, "number", focus=True, tight=True)
        s.text("quote", qx, qy, qw, quote, "headline", tight=True)
        s.text("attribution", qx, qy + q_h + 24, qw, attribution, "note", tight=True)
        cy = mid - ch / 2
        s.shape("card", cx, cy, cardw, ch, fill="soft")
        s.icon("takeaway_icon", cx + p_, cy + p_, isz, icon)
        s.text("takeaway", cx + p_, cy + p_ + isz + 26, cardw - 2 * p_, f.takeaway, "body", tight=True)
        return
    qx = x0 + mark_w * 0.8 + 16
    qw = x0 + cw - qx
    q_h = _height(quote, "headline", qw)
    a_h = _height(attribution, "note", qw)
    p_ = cw * 0.07
    isz = 72.0
    tw = cw - 2 * p_ - isz - 28
    t_h = _height(f.takeaway, "body", tw)
    ch = max(isz, t_h) + 2 * p_
    gap = s.H * 0.08
    h = q_h + (24 + a_h if a_h else 0) + gap + ch
    y = _place(top, avail, h)
    s.text("mark", x0, y - 18, mark_w * 0.8, MARK, "number", focus=True, tight=True)
    s.text("quote", qx, y, qw, quote, "headline", tight=True)
    s.text("attribution", qx, y + q_h + 24, qw, attribution, "note", tight=True)
    cy = y + q_h + (24 + a_h if a_h else 0) + gap
    s.shape("card", x0, cy, cw, ch, fill="soft")
    s.icon("takeaway_icon", x0 + p_, cy + (ch - isz) / 2, isz, icon)
    s.text("takeaway", x0 + p_ + isz + 28, cy + (ch - t_h) / 2, tw, f.takeaway, "body", tight=True)


# -- roadmap --------------------------------------------------------------------------------------------------------------


def _shown_notes(steps: list[Step], k: int, room: int) -> set[int]:
    """Which steps keep their note when only ``room`` fit: the focus first, then the nearest to it."""
    with_notes = sorted((i for i, st in enumerate(steps) if st.note.strip()), key=lambda i: (abs(i - k), i))
    return set(with_notes[: max(0, room)])


def _roadmap(f: RoadmapFill, s: _Slide) -> None:
    steps = f.steps[:5]
    k = _focus([st.focus for st in steps])
    top = s.headline(f.headline)
    room = MAX_TEXTS - len(steps) - bool(f.headline.strip())
    notes = _shown_notes(steps, k, room)
    avail = s.H - s.my - top
    x0, cw = s.mx, s.cw
    n = len(steps)
    if s.wide:
        gap = cw * 0.02
        w = (cw - gap * (n - 1)) / n
        ch = max(44.0, s.H * 0.075)
        fch = ch * 1.4
        inset = min(ch * 0.42, w * 0.3) * 0.7
        tw = w - inset - 8
        labs = [_height(st.label, "label", tw, 0 if i == k else QUIET["label"]) for i, st in enumerate(steps)]
        nts = [_height(st.note, "body" if i == k else "note", tw) if i in notes else 0.0 for i, st in enumerate(steps)]
        below = max(lab + (10 + nt if nt else 0) for lab, nt in zip(labs, nts, strict=True))
        h = fch + 30 + below
        y = _place(top, avail, h)
        mid = y + fch / 2
        for i, st in enumerate(steps):
            x = x0 + i * (w + gap)
            hh = fch if i == k else ch
            s.shape(f"step{i + 1}", x, mid - hh / 2, w, hh, shape="chevron", fill="accent" if i == k else "soft", focus=i == k)
            ty = y + fch + 30
            size = 0 if i == k else QUIET["label"]
            s.text(f"step{i + 1}_label", x + inset, ty, tw, st.label, "label", size=size, focus=i == k, tight=True)
            if i in notes:
                s.text(f"step{i + 1}_note", x + inset, ty + labs[i] + 10, tw, st.note, "body" if i == k else "note", tight=True)
        return
    # Tall: a timeline down the left, the focus dot larger and in the strong color.
    big, small = 72.0, 44.0
    tx = x0 + big + 40
    tw = x0 + cw - tx
    labs = [_height(st.label, "label", tw, 0 if i == k else QUIET["label"]) for i, st in enumerate(steps)]
    nts = [_height(st.note, "body" if i == k else "note", tw) if i in notes else 0.0 for i, st in enumerate(steps)]
    rows = [max(big if i == k else small, lab + (8 + nt if nt else 0)) for i, (lab, nt) in enumerate(zip(labs, nts, strict=True))]
    gap = max(s.H * 0.04, min(s.H * 0.07, (avail - sum(rows)) / max(1, n - 1) * 0.5))
    h = sum(rows) + gap * (n - 1)
    y = _place(top, avail, h)
    for i, st in enumerate(steps):
        d = big if i == k else small
        text_h = labs[i] + (8 + nts[i] if nts[i] else 0)
        cy = y + rows[i] / 2
        s.shape(f"step{i + 1}", x0 + (big - d) / 2, cy - d / 2, d, d, shape="circle" if i == k else "ring", fill="accent", focus=i == k)
        ty = cy - text_h / 2
        size = 0 if i == k else QUIET["label"]
        s.text(f"step{i + 1}_label", tx, ty, tw, st.label, "label", size=size, focus=i == k, tight=True)
        if i in notes:
            s.text(f"step{i + 1}_note", tx, ty + labs[i] + 8, tw, st.note, "body" if i == k else "note", tight=True)
        if i:
            s.add(f"link{i}", "connector", 0, 0, 0, 0, start=f"step{i}", end=f"step{i + 1}", arrow="none")
        y += rows[i] + gap


# -- icon row -------------------------------------------------------------------------------------------------------------


def _icon_row(f: IconRowFill, s: _Slide) -> None:
    items = f.items[:4]
    k = _focus([it.focus for it in items])
    top = s.headline(f.headline)
    avail = s.H - s.my - top
    x0, cw = s.mx, s.cw
    n = len(items)
    # One row; on a tall canvas four items sit in a 2 x 2 grid and fewer in one column.
    cols = n if s.canvas != "4:5" else 2 if n == 4 else 1
    rows = -(-n // cols)
    colw = cw / cols
    row_gap = s.H * 0.06
    isz = min(colw * 0.42, (avail - row_gap * (rows - 1)) / rows * 0.36, 170.0)
    ring = isz * 1.5
    lab_w = colw - 30
    labs = [_height(it.label, "label", lab_w, 0 if i == k else 32) for i, it in enumerate(items)]
    rh = ring + 30 + max(labs)
    h = rows * rh + row_gap * (rows - 1)
    y0 = _place(top, avail, h)
    for i, it in enumerate(items):
        col, row = i % cols, i // cols
        cx = x0 + colw * (col + 0.5)
        cy = y0 + row * (rh + row_gap) + ring / 2
        if i == k:
            s.shape(f"item{i + 1}_circle", cx - ring / 2, cy - ring / 2, ring, ring, shape="circle", fill="soft")
        side = isz if i == k else isz * 0.8
        s.icon(f"item{i + 1}_icon", cx - side / 2, cy - side / 2, side, it.icon, focus=i == k)
        size = 0 if i == k else 32
        s.text(
            f"item{i + 1}_label",
            cx - lab_w / 2,
            cy + ring / 2 + 30,
            lab_w,
            it.label,
            "label",
            size=size,
            align="center",
            focus=i == k,
            tight=True,
        )


# -- the way in ------------------------------------------------------------------------------------------------------------

_PLACERS: dict[str, Any] = {
    "key_points": _key_points,
    "big_number": _big_number,
    "stat_trio": _stat_trio,
    "old_vs_new": _old_vs_new,
    "quote_takeaway": _quote_takeaway,
    "roadmap": _roadmap,
    "icon_row": _icon_row,
}


def canvas_for(layout: str, canvas: str = "") -> str:
    """The canvas a layout is drawn on: the one asked for when the layout supports it, else its own default."""
    lay = LAYOUTS.get(layout) or LAYOUTS["key_points"]
    return canvas if canvas in lay.canvases else lay.default_canvas


def alt_for(fill: SlideFill) -> str:
    """Alt text from the fill when Claude left it empty."""
    if fill.alt.strip():
        return fill.alt.strip()
    if isinstance(fill, KeyPointsFill):
        k = _focus([p.focus for p in fill.points])
        return f"{len(fill.points)} points: " + ", ".join(p.label for p in fill.points) + f"; {fill.points[k].label} is featured."
    if isinstance(fill, BigNumberFill):
        return f"{number_text(fill.number, fill.unit)} {fill.context}".strip()
    if isinstance(fill, StatTrioFill):
        return "Three figures: " + "; ".join(f"{st.number} {st.label}" for st in fill.stats) + "."
    if isinstance(fill, OldVsNewFill):
        return f"{fill.old_label} beside {fill.new_label}, point by point; {fill.new_label} is highlighted."
    if isinstance(fill, QuoteTakeawayFill):
        return f"A quote, “{fill.quote.strip()}”, with the takeaway: {fill.takeaway.strip()}"
    if isinstance(fill, RoadmapFill):
        k = _focus([st.focus for st in fill.steps])
        return f"{len(fill.steps)} steps: " + ", ".join(st.label for st in fill.steps) + f"; {fill.steps[k].label} is highlighted."
    k = _focus([it.focus for it in fill.items])
    return "Icons for " + ", ".join(it.label for it in fill.items) + f"; {fill.items[k].label} is highlighted."


def to_spec(fill: SlideFill | dict[str, Any], canvas: str = "") -> SlideSpec:
    """The slide a fill describes, every box placed by code on ``canvas`` (a layout that does not support the canvas
    asked for uses its own default: ``canvas_for``). Pure: no model call, the same fill always gives the same slide."""
    if isinstance(fill, dict):
        fill = parse_fill(fill)
    s = _Slide(canvas_for(fill.layout, canvas))
    _PLACERS[fill.layout](fill, s)
    illustrative = bool(getattr(fill, "data_is_illustrative", False))
    return SlideSpec.model_validate(
        {"canvas": s.canvas, "elements": s.elements, "data_is_illustrative": illustrative, "alt": alt_for(fill)}
    )


__all__ = [
    "FILL_ADAPTER",
    "LAYOUTS",
    "BigNumberFill",
    "IconRowFill",
    "KeyPointsFill",
    "Layout",
    "OldVsNewFill",
    "QuoteTakeawayFill",
    "RoadmapFill",
    "SlideFill",
    "SlideFillDesign",
    "StatTrioFill",
    "alt_for",
    "canvas_for",
    "guide",
    "layouts_for",
    "menu",
    "parse_fill",
    "to_spec",
]
