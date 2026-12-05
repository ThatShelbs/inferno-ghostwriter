"""Shared drawing helpers for the data-art engines: the art palette, filters and a small SVG builder.

Every color an engine writes comes from :class:`ArtPalette`, which only knows two ramps (the scheme's own and a
second one, each sampled at fixed steps), the background and the background's far end, so a finished piece can never
leave its palette.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import cached_property

from inferno_ghostwriter.images import palettes
from inferno_ghostwriter.images.art.specs import DataArtSpec
from inferno_ghostwriter.images.palettes import Scheme

STEPS = 40
"""The ramp is sampled at ``STEPS + 1`` fixed points; engines snap to them."""

W, H = 1600, 900


def band(width: int = W, height: int = H) -> tuple[float, float]:
    """The centre 5:2 crop band's top and bottom (the part every crop keeps)."""
    h = min(height, width * 2 / 5)
    return (height - h) / 2, (height + h) / 2


MIN_CONTRAST = (1.35, 1.7)
"""A ramp colour must stand at least this far (WCAG ratio) from a dark and from a light background to be used."""
COLOUR_MODES = ("ramp", "duo", "plasma", "turbo")


@dataclass(frozen=True)
class ArtPalette:
    """The colors a piece may use: a main ramp and a second ramp at fixed steps, the background and its far end.

    ``colour`` says where the two ramps come from: ``ramp`` is the scheme's one ramp (the calm, single-family look),
    ``duo`` adds the scheme's partner ramp (:attr:`Scheme.partner`: cool against warm) for the secondary structure
    and the accent, and ``plasma`` / ``turbo`` draw the piece in a multi-hue ramp that only data art has
    (``palettes.ART_RAMPS``). A brand scheme is always ``ramp``: the author's palette wins.
    """

    scheme: Scheme
    colour: str = "duo"

    @property
    def mode(self) -> str:
        if self.scheme.ramp_id not in palettes.RAMPS:
            return "ramp"
        return self.colour if self.colour in COLOUR_MODES else "duo"

    @property
    def dark(self) -> bool:
        return self.scheme.dark

    @property
    def bg(self) -> str:
        return self.scheme.bg

    @property
    def bg2(self) -> str:
        return self.scheme.bg2

    @cached_property
    def main(self) -> tuple[str, ...]:
        """The ramp the piece is mostly drawn in."""
        return palettes.ART_RAMPS.get(self.mode) or self.scheme.ramp

    @cached_property
    def second(self) -> tuple[str, ...]:
        """The ramp of the secondary structure: the partner in ``duo``, a cool counterweight to plasma, else the main."""
        if self.mode == "duo":
            return self.scheme.partner
        if self.mode == "plasma":
            return palettes.RAMPS["viridis"]
        return self.main

    def ramp(self, t: float) -> str:
        """The main ramp at ``t`` (0 dark end, 1 light end), snapped to a fixed step."""
        return palettes.sample(self.main, round(clamp(t) * STEPS) / STEPS)

    def ramp2(self, t: float) -> str:
        """The second ramp at ``t``, snapped to a fixed step."""
        return palettes.sample(self.second, round(clamp(t) * STEPS) / STEPS)

    def tone(self, u: float) -> str:
        """The main ramp's visible part at ``u`` (0 = quiet, 1 = most vivid on this background)."""
        lo, hi = self.span
        return self.ramp(lo + (hi - lo) * clamp(u))

    def tone2(self, u: float) -> str:
        """The second ramp's visible part at ``u`` (0 = quiet, 1 = most vivid on this background)."""
        lo, hi = self.span2
        return self.ramp2(lo + (hi - lo) * clamp(u))

    def hue(self, u: float) -> str:
        """A closed loop of colour for wheels and categories: up the main ramp, back down the second, no seam.

        With a partner ramp that is a whole colour wheel in the house palettes (inferno's violet, red, orange and
        yellow into viridis's green, teal and blue, back to violet)."""
        u = u % 1.0
        return self.tone(u * 2) if u < 0.5 else self.tone2((1 - u) * 2)

    def series(self, i: int, n: int) -> str:
        """Colour ``i`` of ``n`` categories, spread round :meth:`hue` so neighbours differ."""
        return self.hue(0.14 + (i + 0.5) / max(1, n) * (0.72 if self.second != self.main else 0.36))

    @cached_property
    def span(self) -> tuple[float, float]:
        """The main ramp's range that reads on the background (its whole length where the colours stand off it)."""
        return self._visible(self.main)

    @cached_property
    def span2(self) -> tuple[float, float]:
        return self._visible(self.second)

    def _visible(self, ramp: tuple[str, ...]) -> tuple[float, float]:
        floor = MIN_CONTRAST[0 if self.dark else 1]
        seen = [i for i in range(STEPS + 1) if palettes.contrast(palettes.sample(ramp, i / STEPS), self.bg) >= floor]
        if len(seen) < STEPS // 3:  # a ramp that hardly reads here (a pale brand palette on white): use all of it
            return 0.0, 1.0
        return seen[0] / STEPS, seen[-1] / STEPS

    def glow(self) -> str:
        """The main ramp's most vivid colour: highlights, hot cores, the light a piece is lit by."""
        if not self.dark:
            return self.tone(1.0)
        return max((self.tone(k / 20) for k in range(21)), key=palettes.luminance)

    def core(self) -> str:
        """The hottest point of a highlight: white on a dark ground, the ramp's deepest tone on a light one."""
        return "#ffffff" if self.dark else self.tone(0.0)

    @cached_property
    def _accent(self) -> str:
        if self.second == self.main:
            return self.glow()
        mains = [self.tone(k / 8) for k in range(9)]
        # The second-ramp colour furthest from everything the main ramp shows, that still stands off the background.
        options = [self.tone2(k / 10) for k in range(3, 11)]
        options = [c for c in options if palettes.contrast(c, self.bg) >= (5.0 if self.dark else 2.2)] or [self.tone2(0.7)]
        return max(options, key=lambda c: min(palettes.distance(c, m) for m in mains))

    def accent(self) -> str:
        """The one colour that breaks the pattern: a true contrast from the second ramp (teal against inferno's
        oranges, orange against viridis's greens); with a single ramp it is the glow colour."""
        return self._accent

    def colors(self) -> set[str]:
        """Every color this palette can write (tests check pieces against it)."""
        out = {palettes.sample(ramp, i / STEPS).lower() for ramp in (self.main, self.second) for i in range(STEPS + 1)}
        out |= {self.bg.lower(), self.bg2.lower(), "#ffffff", "#000000"}
        return out


def palette_for(params: DataArtSpec, scheme: Scheme, default: str = "duo") -> ArtPalette:
    """The palette a piece is drawn in: its ``colour`` dial, or the engine's ``default`` on ``auto``."""
    return ArtPalette(scheme, default if params.colour == "auto" else params.colour)


# -- SVG building ---------------------------------------------------------------------------------------------------


def f(v: float) -> str:
    """A coordinate with one decimal (keeps the SVG small)."""
    s = f"{v:.1f}"
    return s[:-2] if s.endswith(".0") else s


def pts(points: Iterable[tuple[float, float]]) -> str:
    return " ".join(f"{f(x)},{f(y)}" for x, y in points)


def path_d(points: Sequence[tuple[float, float]], *, smooth: bool = True, closed: bool = False) -> str:
    """A path through ``points``: straight segments, or Catmull-Rom curves converted to cubic Beziers."""
    if len(points) < 2:
        return ""
    if not smooth or len(points) < 3:
        d = f"M{f(points[0][0])},{f(points[0][1])}L" + pts(points[1:])
        return d + ("Z" if closed else "")
    out = [f"M{f(points[0][0])},{f(points[0][1])}"]
    n = len(points)
    for i in range(n - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1, p2 = points[i], points[i + 1]
        p3 = points[i + 2] if i + 2 < n else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        out.append(f"C{f(c1[0])},{f(c1[1])} {f(c2[0])},{f(c2[1])} {f(p2[0])},{f(p2[1])}")
    return "".join(out) + ("Z" if closed else "")


def sparkle(x: float, y: float, size: float, color: str, opacity: float = 1.0) -> str:
    """A four-point sparkle (a star-shaped data mark) centred on a point."""
    s, k = size, size * 0.16
    d = (
        f"M{f(x)},{f(y - s)}Q{f(x + k)},{f(y - k)} {f(x + s)},{f(y)}Q{f(x + k)},{f(y + k)} {f(x)},{f(y + s)}"
        f"Q{f(x - k)},{f(y + k)} {f(x - s)},{f(y)}Q{f(x - k)},{f(y - k)} {f(x)},{f(y - s)}Z"
    )
    return f'<path d="{d}" fill="{color}" opacity="{opacity:.2f}"/>'


def cubic(
    p0: tuple[float, float], p1: tuple[float, float], p2: tuple[float, float], p3: tuple[float, float], t: float
) -> tuple[float, float]:
    """A point on a cubic Bezier."""
    u = 1 - t
    a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
    return a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]


@dataclass
class Svg:
    """A tiny SVG document builder: defs plus layered groups."""

    width: int = W
    height: int = H
    defs: list[str] = field(default_factory=list)
    body: list[str] = field(default_factory=list)
    _ids: set[str] = field(default_factory=set)

    def blur(self, std: float, *, name: str | None = None) -> str:
        """A plain Gaussian blur filter (depth of field); returns its id."""
        fid = name or f"b{f(std).replace('.', '_')}"
        if fid not in self._ids:
            self._ids.add(fid)
            self.defs.append(
                f'<filter id="{fid}" x="-50%" y="-50%" width="200%" height="200%" color-interpolation-filters="sRGB">'
                f'<feGaussianBlur stdDeviation="{f(std)}"/></filter>'
            )
        return fid

    def glow(self, std: float, *, strength: float = 1.0, name: str | None = None) -> str:
        """A bloom filter: the shape over its own blurred halo; returns its id."""
        fid = name or f"g{f(std).replace('.', '_')}_{f(strength).replace('.', '_')}"
        if fid not in self._ids:
            self._ids.add(fid)
            self.defs.append(
                f'<filter id="{fid}" x="-50%" y="-50%" width="200%" height="200%" color-interpolation-filters="sRGB">'
                f'<feGaussianBlur in="SourceGraphic" stdDeviation="{f(std * 2.4)}" result="wide"/>'
                f'<feGaussianBlur in="SourceGraphic" stdDeviation="{f(std)}" result="near"/>'
                f'<feComponentTransfer in="wide" result="wide2"><feFuncA type="linear" slope="{f(strength)}"/></feComponentTransfer>'
                '<feMerge><feMergeNode in="wide2"/><feMergeNode in="near"/><feMergeNode in="SourceGraphic"/></feMerge>'
                "</filter>"
            )
        return fid

    def linear(self, gid: str, stops: Sequence[tuple[float, str, float]], *, x1=0.0, y1=0.0, x2=0.0, y2=1.0) -> str:
        self.defs.append(
            f'<linearGradient id="{gid}" x1="{f(x1)}" y1="{f(y1)}" x2="{f(x2)}" y2="{f(y2)}">'
            + "".join(f'<stop offset="{f(o)}" stop-color="{c}" stop-opacity="{op:.2f}"/>' for o, c, op in stops)
            + "</linearGradient>"
        )
        return gid

    def radial(self, gid: str, stops: Sequence[tuple[float, str, float]], *, cx=0.5, cy=0.5, r=0.5) -> str:
        self.defs.append(
            f'<radialGradient id="{gid}" cx="{cx:.3f}" cy="{cy:.3f}" r="{r:.3f}">'
            + "".join(f'<stop offset="{o:.3f}" stop-color="{c}" stop-opacity="{op:.2f}"/>' for o, c, op in stops)
            + "</radialGradient>"
        )
        return gid

    def add(self, *parts: str) -> None:
        self.body.extend(parts)

    def group(self, parts: Iterable[str], *, filter_id: str | None = None, opacity: float | None = None, extra: str = "") -> None:
        items = list(parts)
        if not items:
            return
        attrs = ""
        if filter_id:
            attrs += f' filter="url(#{filter_id})"'
        if opacity is not None:
            attrs += f' opacity="{opacity:.2f}"'
        if extra:
            attrs += " " + extra
        self.body.append(f"<g{attrs}>" + "".join(items) + "</g>")

    def render(self) -> str:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {self.width} {self.height}" '
            f'width="{self.width}" height="{self.height}">'
            f"<defs>{''.join(self.defs)}</defs>{''.join(self.body)}</svg>"
        )


def backdrop(svg: Svg, pal: ArtPalette, *, cx: float = 0.5, cy: float = 0.5, tint: float = 0.0, tint_t: float = 0.1) -> None:
    """The background: the surface, a soft vignette to its far end and an optional glow of ramp color."""
    svg.add(f'<rect width="{svg.width}" height="{svg.height}" fill="{pal.bg}"/>')
    svg.radial("vignette", [(0.0, pal.bg, 0.0), (0.55, pal.bg, 0.0), (1.0, pal.bg2, 0.9 if pal.dark else 0.6)], cx=cx, cy=cy, r=0.85)
    svg.add(f'<rect width="{svg.width}" height="{svg.height}" fill="url(#vignette)"/>')
    if tint > 0:
        svg.radial("tint", [(0.0, pal.tone(tint_t), tint), (1.0, pal.tone(tint_t), 0.0)], cx=cx, cy=cy, r=0.6)
        svg.add(f'<rect width="{svg.width}" height="{svg.height}" fill="url(#tint)"/>')


def focus_x(focus: float, width: int = W, lo: float = 0.15, hi: float = 0.85) -> float:
    """Where the focal structure sits across the frame for a ``focus`` dial of 0..1 (wide on purpose: an
    off-centre focus is often the striking choice)."""
    return width * lerp(lo, hi, clamp(focus))


def spotlight(pal: ArtPalette, focus: float, contrast: float, width: int = W, height: int = H) -> str:
    """An overlay that lights the focus and lets the edges fall into the background, ``contrast`` strong.

    Returned as SVG (its own ``<defs>`` plus two rects) to append over a finished piece; '' when contrast is ~0."""
    if contrast < 0.03:
        return ""
    cx = focus_x(focus, width) / width
    edge = "#000000" if pal.dark else pal.bg
    fall = contrast * (0.85 if pal.dark else 0.7)
    lit = contrast * (0.2 if pal.dark else 0.08)
    inner = lerp(0.55, 0.2, contrast)
    glow = pal.glow()
    return (
        "<defs>"
        f'<radialGradient id="spot_fall" cx="{cx:.3f}" cy="0.5" r="0.78">'
        f'<stop offset="0" stop-color="{edge}" stop-opacity="0"/><stop offset="{inner:.2f}" stop-color="{edge}" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="{edge}" stop-opacity="{fall:.2f}"/></radialGradient>'
        f'<radialGradient id="spot_lit" cx="{cx:.3f}" cy="0.5" r="0.32">'
        f'<stop offset="0" stop-color="{glow}" stop-opacity="{lit:.2f}"/><stop offset="1" stop-color="{glow}" stop-opacity="0"/>'
        "</radialGradient></defs>"
        f'<rect width="{width}" height="{height}" fill="url(#spot_fall)"/>'
        f'<rect width="{width}" height="{height}" fill="url(#spot_lit)"/>'
    )


# -- maths ----------------------------------------------------------------------------------------------------------


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def smoothstep(t: float) -> float:
    t = clamp(t)
    return t * t * (3 - 2 * t)


class Noise:
    """Smooth 2D value noise from summed random sines (deterministic per rng, no numpy)."""

    def __init__(self, rng: random.Random, octaves: int = 4, scale: float = 1.0) -> None:
        self.waves = []
        for i in range(octaves):
            freq = scale * (1.6**i)
            for _ in range(2):
                ang = rng.uniform(0, math.tau)
                self.waves.append((math.cos(ang) * freq, math.sin(ang) * freq, rng.uniform(0, math.tau), 1 / (1.7**i)))
        self.norm = sum(w[3] for w in self.waves)

    def __call__(self, x: float, y: float) -> float:
        return sum(a * math.sin(kx * x + ky * y + p) for kx, ky, p, a in self.waves) / self.norm
