"""scatter_bloom: a scatter plot in bloom: clusters of points, each its own colour, with one outlier far from them all."""

from __future__ import annotations

import math
import random

from inferno_ghostwriter.images.art.canvas import Svg, backdrop, band, clamp, f, focus_x, lerp, palette_for
from inferno_ghostwriter.images.art.specs import DataArtSpec
from inferno_ghostwriter.images.palettes import Scheme


def scatter_bloom(params: DataArtSpec, scheme: Scheme, seed: int, width: int = 1600, height: int = 900) -> str:
    rng = random.Random(seed)
    pal = palette_for(params, scheme)
    top, bottom = band(width, height)
    svg = Svg(width, height)
    fx = focus_x(params.focus, width, 0.25, 0.75)
    mid = (top + bottom) / 2
    backdrop(svg, pal, cx=fx / width, cy=0.5, tint=0.3 if pal.dark else 0.08, tint_t=0.3)

    # the faint frame of a plot: two axes and a dotted grid, with no numbers on them
    x0, x1, y0, y1 = width * 0.06, width * 0.94, top + 16, bottom - 16
    frame = [
        f'<rect x="{f(x0)}" y="{f(y1)}" width="{f(x1 - x0)}" height="1.4" fill="{pal.tone2(0.8)}" opacity="0.5"/>',
        f'<rect x="{f(x0)}" y="{f(y0)}" width="1.4" height="{f(y1 - y0)}" fill="{pal.tone2(0.8)}" opacity="0.5"/>',
    ]
    for i in range(1, 12):
        gx = lerp(x0, x1, i / 12)
        frame.append(
            f'<line x1="{f(gx)}" y1="{f(y0)}" x2="{f(gx)}" y2="{f(y1)}" stroke="{pal.tone2(0.7)}" '
            f'stroke-width="1" stroke-dasharray="1 9" opacity="0.4"/>'
        )
        frame.append(f'<rect x="{f(gx - 0.7)}" y="{f(y1)}" width="1.4" height="8" fill="{pal.tone2(0.8)}" opacity="0.5"/>')
    for i in range(1, 6):
        gy = lerp(y0, y1, i / 6)
        frame.append(
            f'<line x1="{f(x0)}" y1="{f(gy)}" x2="{f(x1)}" y2="{f(gy)}" stroke="{pal.tone2(0.7)}" '
            f'stroke-width="1" stroke-dasharray="1 9" opacity="0.4"/>'
        )
    svg.group(frame)

    k = max(2, min(8, params.inputs or rng.choice((3, 4, 4, 5))))
    spread = lerp(0.75, 1.35, params.energy)
    # cluster centres: spread across the band on a loose diagonal, the largest at the focus
    order = list(range(k))
    rng.shuffle(order)
    centres = []
    for i in range(k):
        u = (order[i] + 0.5) / k
        x = lerp(x0 + 150, x1 - 150, u) + rng.uniform(-50, 50)
        y = mid + (rng.uniform(-0.3, 0.3) + (0.5 - u) * rng.choice((-0.4, 0.4))) * (y1 - y0)
        centres.append((x, clamp(y, y0 + 110, y1 - 110)))
    lead = min(range(k), key=lambda i: abs(centres[i][0] - fx))
    halos: list[str] = []
    far: list[str] = []
    sharp: list[str] = []
    cores: list[str] = []
    hulls: list[str] = []
    for i, (px, py) in enumerate(centres):
        color = pal.series(i, k)
        size = (1.45 if i == lead else rng.uniform(0.7, 1.1)) * spread
        sx, sy = 96 * size * rng.uniform(0.85, 1.3), 62 * size * rng.uniform(0.85, 1.3)
        rot = rng.uniform(-0.7, 0.7)
        c, s = math.cos(rot), math.sin(rot)
        halos.append(
            f'<ellipse cx="{f(px)}" cy="{f(py)}" rx="{f(sx * 2.0)}" ry="{f(sy * 2.0)}" '
            f'fill="{color}" opacity="{0.34 if pal.dark else 0.2:.2f}" '
            f'transform="rotate({f(math.degrees(rot))} {f(px)} {f(py)})"/>'
        )
        hulls.append(
            f'<ellipse cx="{f(px)}" cy="{f(py)}" rx="{f(sx * 2.25)}" ry="{f(sy * 2.25)}" fill="none" stroke="{color}" stroke-width="1.2" '
            f'stroke-dasharray="3 7" opacity="0.6" transform="rotate({f(math.degrees(rot))} {f(px)} {f(py)})"/>'
        )
        count = int(lerp(60, 190, params.density) * size)
        for _ in range(count):
            gx, gy = rng.gauss(0, 1), rng.gauss(0, 1)
            x, y = px + (gx * sx * c - gy * sy * s), py + (gx * sx * s + gy * sy * c)
            if not (y0 - 60 < y < y1 + 60):
                continue
            dist = math.hypot(gx, gy)
            r = rng.uniform(2.2, 5.2) * (1.9 if rng.random() < 0.06 else 1.0)
            dot = f'<circle cx="{f(x)}" cy="{f(y)}" r="{f(r)}" fill="{color}" opacity="{clamp(lerp(1.0, 0.45, dist / 2.6)):.2f}"/>'
            (far if dist > 1.9 else sharp).append(dot)
        cores.append(f'<circle cx="{f(px)}" cy="{f(py)}" r="{f(7 if i == lead else 5)}" fill="{pal.core()}"/>')
        cores.append(
            f'<path d="M{f(px - 18)},{f(py)}H{f(px + 18)}M{f(px)},{f(py - 18)}V{f(py + 18)}" '
            f'stroke="{pal.core()}" stroke-width="1.6" opacity="0.85"/>'
        )
    svg.group(halos, filter_id=svg.blur(38.0))
    svg.group(hulls)
    svg.group(far, filter_id=svg.blur(1.6), opacity=0.8)
    svg.group(sharp, filter_id=svg.glow(2.0, strength=0.9))
    svg.group(cores, filter_id=svg.glow(3.0, strength=1.2))

    # big soft out-of-focus points in front, for depth
    bokeh = [
        f'<circle cx="{f(rng.uniform(0, width))}" cy="{f(rng.choice((rng.uniform(0, top + 40), rng.uniform(bottom - 40, height))))}" '
        f'r="{f(rng.uniform(14, 44))}" fill="{pal.series(rng.randrange(k), k)}" opacity="{rng.uniform(0.18, 0.42):.2f}"/>'
        for _ in range(int(lerp(6, 16, params.density)))
    ]
    svg.group(bokeh, filter_id=svg.blur(14.0))

    # the accent: one outlier, as far from every cluster as the frame allows, ringed in the contrast colour
    if params.accent >= 0.05:
        best = max(
            ((rng.uniform(x0 + 90, x1 - 90), rng.uniform(y0 + 50, y1 - 50)) for _ in range(60)),
            key=lambda p: min(math.hypot(p[0] - c[0], (p[1] - c[1]) * 1.5) for c in centres) - abs(p[0] - fx) * 0.25,
        )
        ox, oy = best
        rings = [
            f'<circle cx="{f(ox)}" cy="{f(oy)}" r="{f(r)}" fill="none" stroke="{pal.accent()}" '
            f'stroke-width="{f(2.6 - j * 0.6)}" opacity="{0.9 - j * 0.22:.2f}"/>'
            for j, r in enumerate((lerp(18, 30, params.accent), lerp(32, 54, params.accent), lerp(48, 82, params.accent)))
        ]
        rings.append(f'<circle cx="{f(ox)}" cy="{f(oy)}" r="{f(lerp(7, 13, params.accent))}" fill="{pal.accent()}"/>')
        rings.append(f'<circle cx="{f(ox)}" cy="{f(oy)}" r="{f(lerp(3, 5.5, params.accent))}" fill="{pal.core()}"/>')
        svg.group(rings, filter_id=svg.glow(4.0, strength=lerp(1.0, 1.9, params.accent)))
    return svg.render()
