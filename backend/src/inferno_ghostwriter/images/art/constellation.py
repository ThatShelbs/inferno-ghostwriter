"""constellation: streams of sparkles gather into a silhouette (``masks``): a shape made only of points and lines."""

from __future__ import annotations

import math
import random

from inferno_ghostwriter.images.art import masks
from inferno_ghostwriter.images.art.canvas import Svg, backdrop, band, clamp, cubic, f, lerp, palette_for, sparkle
from inferno_ghostwriter.images.art.specs import DataArtSpec
from inferno_ghostwriter.images.palettes import Scheme


def constellation(params: DataArtSpec, scheme: Scheme, seed: int, width: int = 1600, height: int = 900) -> str:
    rng = random.Random(seed)
    pal = palette_for(params, scheme)
    top, bottom = band(width, height)
    svg = Svg(width, height)
    mask = masks.get(params.shape)
    cx = width * lerp(0.3, 0.7, params.focus)
    cy = (top + bottom) / 2
    scale = (bottom - top) / 2 * 0.96
    backdrop(svg, pal, cx=cx / width, cy=cy / height, tint=0.42 if pal.dark else 0.1, tint_t=0.35)
    wobble = lerp(0.004, 0.016, params.energy)

    def px(p: tuple[float, float], jitter: float = 0.0) -> tuple[float, float]:
        return cx + (p[0] + rng.gauss(0, jitter)) * scale, cy + (p[1] + rng.gauss(0, jitter)) * scale

    def warm(y: float) -> str:
        """The silhouette's colour story: the hot end of the ramp at the top, deepening toward the bottom."""
        hi, lo = (1.0, 0.3) if pal.dark else (0.8, 0.05)
        return pal.tone(clamp(lerp(hi, lo, (y - (cy - scale)) / (2 * scale)) + rng.uniform(-0.06, 0.06)))

    # the far field: a sky of faint points in the partner colours, thinning near the shape
    sky = []
    for _ in range(int(lerp(160, 420, params.density))):
        x, y = rng.uniform(0, width), rng.uniform(0, height)
        if math.hypot(x - cx, y - cy) < scale * 0.9:
            continue
        sky.append(
            f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(rng.uniform(0.6, 2.4))}" fill="{pal.tone2(rng.uniform(0.35, 1.0))}" '
            f'opacity="{rng.uniform(0.2, 0.8):.2f}"/>'
        )
    svg.group(sky, filter_id=svg.glow(1.2, strength=0.8))

    edge = masks.edge_points(mask, lerp(0.05, 0.028, params.density))
    # streams: dotted trails that leave the frame's sides and land on the silhouette, brightening as they arrive
    trails: list[str] = []
    dots: list[str] = []
    for _ in range(int(lerp(16, 46, params.density))):
        end = px(rng.choice(edge))
        side = -1 if end[0] < cx else 1
        if rng.random() < 0.18:
            side = -side
        x0 = -30.0 if side < 0 else width + 30.0
        y0 = clamp(end[1] + rng.gauss(0, height * 0.28), -40, height + 40)
        bend = rng.uniform(-0.35, 0.35) * height * lerp(0.4, 1.0, params.energy)
        p0, p3 = (x0, y0), end
        p1 = (lerp(x0, end[0], 0.35), y0 + bend)
        p2 = (lerp(x0, end[0], 0.75), end[1] - bend * 0.3)
        color = pal.tone2(rng.uniform(0.5, 1.0)) if rng.random() < 0.6 else pal.tone(rng.uniform(0.5, 1.0))
        d = f"M{f(p0[0])},{f(p0[1])}C{f(p1[0])},{f(p1[1])} {f(p2[0])},{f(p2[1])} {f(p3[0])},{f(p3[1])}"
        trails.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="0.8" stroke-opacity="0.22"/>')
        t = rng.uniform(0.02, 0.1)
        while t < 1.0:
            x, y = cubic(p0, p1, p2, p3, t)
            dots.append(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(lerp(0.8, 2.8, t))}" fill="{color}" opacity="{lerp(0.2, 0.95, t):.2f}"/>')
            t += rng.uniform(0.012, 0.05) * lerp(1.6, 0.6, t)
    svg.group(trails)
    svg.group(dots, filter_id=svg.glow(1.6, strength=0.9))

    # a soft halo of the whole shape, so the silhouette still reads at thumbnail size
    halo = []
    for poly in mask.outlines:
        d = "M" + "L".join(f"{f(cx + x * scale)},{f(cy + y * scale)}" for x, y in poly) + "Z"
        halo.append(
            f'<path d="{d}" fill="{pal.tone(0.7)}" fill-opacity="{0.09 if pal.dark else 0.06:.2f}" '
            f'stroke="{pal.tone(0.85)}" stroke-width="5" stroke-opacity="0.55"/>'
        )
    svg.group(halo, filter_id=svg.blur(14.0), opacity=1.0 if pal.dark else 0.7)

    # inside: a mesh of points, each linked to its nearest neighbours (a network living in the shape)
    inner = [px(p) for p in masks.fill_points(mask, int(lerp(90, 300, params.density)), rng)]
    links: list[str] = []
    nodes: list[str] = []
    pairs: set[tuple[int, int]] = set()
    for i, (x, y) in enumerate(inner):
        near = sorted(range(len(inner)), key=lambda j: (inner[j][0] - x) ** 2 + (inner[j][1] - y) ** 2)[1:3]
        pairs.update((min(i, j), max(i, j)) for j in near)
    for i, j in sorted(pairs):
        links.append(
            f'<line x1="{f(inner[i][0])}" y1="{f(inner[i][1])}" x2="{f(inner[j][0])}" y2="{f(inner[j][1])}" stroke="{pal.tone2(0.8)}" '
            f'stroke-width="0.8" stroke-opacity="0.34"/>'
        )
    for x, y in inner:
        nodes.append(
            f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(rng.uniform(1.0, 2.8))}" fill="{pal.tone2(rng.uniform(0.6, 1.0))}" '
            f'opacity="{rng.uniform(0.45, 0.95):.2f}"/>'
        )
    svg.group(links)
    svg.group(nodes, filter_id=svg.glow(1.4, strength=0.8))

    # the silhouette itself: points along its edge, linked into a fine line, with sparkles at intervals
    rim: list[str] = []
    stars: list[str] = []
    chain: list[str] = []
    prev: tuple[float, float] | None = None
    for i, p in enumerate(edge):
        x, y = px(p, wobble)
        color = warm(y)
        if prev is not None and math.hypot(x - prev[0], y - prev[1]) < scale * 0.12:
            chain.append(
                f'<line x1="{f(prev[0])}" y1="{f(prev[1])}" x2="{f(x)}" y2="{f(y)}" '
                f'stroke="{color}" stroke-width="1.4" stroke-opacity="0.75"/>'
            )
        prev = (x, y)
        rim.append(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(rng.uniform(2.2, 4.6))}" fill="{color}"/>')
        if i % 7 == 3:
            stars.append(sparkle(x, y, rng.uniform(9, 20), pal.glow() if pal.dark else color))
    # the features: inner strokes as rows of points in the partner's vivid colours
    feature: list[str] = []
    for stroke in masks.stroke_points(mask, lerp(0.045, 0.026, params.density)):
        last: tuple[float, float] | None = None
        for p in stroke:
            x, y = px(p, wobble * 0.6)
            if last is not None:
                feature.append(
                    f'<line x1="{f(last[0])}" y1="{f(last[1])}" x2="{f(x)}" y2="{f(y)}" '
                    f'stroke="{pal.tone2(0.6)}" stroke-width="1.8" stroke-opacity="0.9"/>'
                )
            last = (x, y)
            feature.append(f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(rng.uniform(2.0, 3.8))}" fill="{pal.tone2(0.72)}"/>')
    svg.group(chain)
    svg.group(feature, filter_id=svg.glow(2.0, strength=1.0))
    svg.group(rim, filter_id=svg.glow(2.4, strength=1.2))
    svg.group(stars, filter_id=svg.glow(3.0, strength=1.4))

    # the hot spots: tight clusters where the light concentrates (the accent, in the contrast colour)
    hot: list[str] = []
    hot_color = pal.accent() if params.accent >= 0.05 else pal.glow()
    for hx, hy, hr in mask.hot:
        x0, y0 = cx + hx * scale, cy + hy * scale
        for _ in range(int(lerp(14, 46, max(params.accent, 0.15)) * lerp(0.7, 1.3, params.density))):
            r = abs(rng.gauss(0, hr * scale * 0.5))
            a = rng.uniform(0, math.tau)
            hot.append(
                f'<circle cx="{f(x0 + math.cos(a) * r)}" cy="{f(y0 + math.sin(a) * r)}" r="{f(rng.uniform(1.6, 4.4))}" fill="{hot_color}" '
                f'opacity="{rng.uniform(0.6, 1.0):.2f}"/>'
            )
        if params.accent >= 0.05:
            hot.append(f'<circle cx="{f(x0)}" cy="{f(y0)}" r="{f(hr * scale * lerp(0.2, 0.42, params.accent))}" fill="{pal.core()}"/>')
            hot.append(sparkle(x0, y0, hr * scale * lerp(0.7, 1.35, params.accent), pal.core(), 0.9))
    svg.group(hot, filter_id=svg.glow(4.0, strength=lerp(1.0, 1.9, params.accent)))
    return svg.render()
