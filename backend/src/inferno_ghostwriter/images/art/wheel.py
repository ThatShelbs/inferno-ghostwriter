"""color_wheel: a pie chart as a wheel of colour: uneven slices of fanned slivers sweeping every hue, one lifted out."""

from __future__ import annotations

import math
import random

from inferno_ghostwriter.images.art.canvas import Svg, backdrop, band, clamp, f, lerp, palette_for
from inferno_ghostwriter.images.art.specs import DataArtSpec
from inferno_ghostwriter.images.palettes import Scheme


def _wedge(cx: float, cy: float, r0: float, r1: float, a0: float, a1: float, tilt: float) -> str:
    """An annular sector as a path (arcs approximated by short chords, so a tilt is just a squash)."""
    n = max(1, int(abs(a1 - a0) / 0.06))
    outer = [(cx + math.cos(a0 + (a1 - a0) * i / n) * r1, cy + math.sin(a0 + (a1 - a0) * i / n) * r1 * tilt) for i in range(n + 1)]
    inner = [(cx + math.cos(a1 - (a1 - a0) * i / n) * r0, cy + math.sin(a1 - (a1 - a0) * i / n) * r0 * tilt) for i in range(n + 1)]
    return "M" + "L".join(f"{f(x)},{f(y)}" for x, y in outer + inner) + "Z"


def color_wheel(params: DataArtSpec, scheme: Scheme, seed: int, width: int = 1600, height: int = 900) -> str:
    rng = random.Random(seed)
    pal = palette_for(params, scheme)
    top, bottom = band(width, height)
    svg = Svg(width, height)
    cx = width * lerp(0.3, 0.7, params.focus)
    cy = (top + bottom) / 2
    backdrop(svg, pal, cx=cx / width, cy=cy / height, tint=0.3 if pal.dark else 0.08, tint_t=0.55)

    tilt = lerp(1.0, 0.6, clamp((params.energy - 0.35) / 0.65))  # calm = face-on like a real colour wheel
    r_out = min((bottom - top) / 2 / max(tilt, 0.72) - 34, width * 0.3)
    r_hole = r_out * rng.uniform(0.2, 0.28)
    n_slices = params.inputs or rng.choice((6, 7, 8, 9))
    n_rings = max(1, min(4, params.outputs or rng.choice((2, 3))))
    start = rng.uniform(0, math.tau)
    shares = [rng.uniform(0.5, 1.8) for _ in range(n_slices)]
    total = sum(shares)
    gap = 0.014
    lifted = max(range(n_slices), key=lambda k: shares[k]) if params.accent >= 0.05 else -1

    # orbits and ticks around the wheel: the rim of a dial
    orbit = []
    for k, rr in enumerate((1.1, 1.2, 1.34)):
        orbit.append(
            f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(r_out * rr)}" ry="{f(r_out * rr * tilt)}" fill="none" '
            f'stroke="{pal.tone2(0.8)}" stroke-width="1" opacity="{0.4 - 0.1 * k:.2f}" stroke-dasharray="{2 + k * 3} {7 + k * 5}"/>'
        )
    ticks = 120
    for i in range(ticks):
        a = start + i / ticks * math.tau
        long = i % 5 == 0
        r0, r1 = r_out * 1.045, r_out * (1.085 if long else 1.065)
        orbit.append(
            f'<line x1="{f(cx + math.cos(a) * r0)}" y1="{f(cy + math.sin(a) * r0 * tilt)}" x2="{f(cx + math.cos(a) * r1)}" '
            f'y2="{f(cy + math.sin(a) * r1 * tilt)}" stroke="{pal.hue(i / ticks)}" stroke-width="{2.0 if long else 1.0}" opacity="0.75"/>'
        )
    svg.group(orbit)
    sats = []
    for _ in range(int(lerp(14, 44, params.density))):
        a, rr = rng.uniform(0, math.tau), r_out * rng.choice((1.1, 1.2, 1.34)) * rng.uniform(0.99, 1.01)
        sats.append(
            f'<circle cx="{f(cx + math.cos(a) * rr)}" cy="{f(cy + math.sin(a) * rr * tilt)}" r="{f(rng.uniform(1.5, 5.0))}" '
            f'fill="{pal.hue((a - start) / math.tau)}" opacity="{rng.uniform(0.5, 1.0):.2f}"/>'
        )
    svg.group(sats, filter_id=svg.glow(2.4, strength=1.2))

    # the wheel: each slice a fan of slivers, its length its own (a rose chart), split into rings that fade inward
    slivers_per_rad = lerp(22, 46, params.density)
    wheel: list[str] = []
    out: list[str] = []
    bloom: list[str] = []
    angle = start
    for k in range(n_slices):
        span = shares[k] / total * math.tau
        a0, a1 = angle + gap, angle + span - gap
        angle += span
        reach = r_out * (1.0 if k == lifted else rng.uniform(0.74, 1.0))
        push = lerp(14, 54, params.accent) if k == lifted else 0.0
        mid = (a0 + a1) / 2
        ox, oy = cx + math.cos(mid) * push, cy + math.sin(mid) * push * tilt
        target = out if k == lifted else wheel
        n = max(3, int((a1 - a0) * slivers_per_rad))
        bounds = [lerp(r_hole, reach, (j / n_rings) ** 0.85) for j in range(n_rings + 1)]
        for j in range(n_rings):
            r0, r1 = bounds[j] + (3 if j else 0), bounds[j + 1]
            depth = lerp(0.42, 1.0, (j + 1) / n_rings)
            for i in range(n):
                b0 = a0 + (a1 - a0) * i / n
                b1 = a0 + (a1 - a0) * (i + 1.08) / n
                u = ((b0 + b1) / 2 - start) / math.tau + rng.uniform(-0.012, 0.012)
                shade = depth * (rng.uniform(0.78, 1.0) if rng.random() < 0.3 else 1.0)
                target.append(f'<path d="{_wedge(ox, oy, r0, r1, b0, min(b1, a1), tilt)}" fill="{pal.hue(u)}" opacity="{shade:.2f}"/>')
        # a bright outer edge on every slice, and a soft bloom of its own colour behind it
        target.append(f'<path d="{_wedge(ox, oy, reach - 5, reach, a0, a1, tilt)}" fill="{pal.hue((mid - start) / math.tau)}"/>')
        bloom.append(f'<path d="{_wedge(ox, oy, r_hole, reach, a0, a1, tilt)}" fill="{pal.hue((mid - start) / math.tau)}"/>')
    svg.group(bloom, filter_id=svg.blur(26.0), opacity=0.6 if pal.dark else 0.3)
    svg.add(f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(r_out * 1.02)}" ry="{f(r_out * 1.02 * tilt)}" fill="{pal.bg}" opacity="0.55"/>')
    svg.group(wheel)
    # the hub: a dark core with a glowing ring
    svg.add(f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(r_hole * 0.88)}" ry="{f(r_hole * 0.88 * tilt)}" fill="{pal.bg2}"/>')
    svg.group(
        [
            f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(r_hole * 0.88)}" ry="{f(r_hole * 0.88 * tilt)}" '
            f'fill="none" stroke="{pal.glow()}" stroke-width="2.5"/>',
            f'<ellipse cx="{f(cx)}" cy="{f(cy)}" rx="{f(r_hole * 0.2)}" ry="{f(r_hole * 0.2 * tilt)}" fill="{pal.glow()}"/>',
        ],
        filter_id=svg.glow(3.0, strength=1.3),
    )
    if out:
        # the accent: the biggest slice pulled out of the wheel, with a white-hot edge
        k = lifted
        a0 = start + sum(shares[:k]) / total * math.tau + gap
        a1 = start + sum(shares[: k + 1]) / total * math.tau - gap
        mid = (a0 + a1) / 2
        push = lerp(14, 54, params.accent)
        ox, oy = cx + math.cos(mid) * push, cy + math.sin(mid) * push * tilt
        svg.group(
            [
                f'<path d="{_wedge(ox + 10, oy + 16, r_hole, r_out, a0, a1, tilt)}" '
                f'fill="#000000" opacity="{0.5 if pal.dark else 0.22:.2f}"/>'
            ],
            filter_id=svg.blur(12.0),
        )
        svg.group(out, filter_id=svg.glow(2.0, strength=0.5) if pal.dark else None)
        svg.group(
            [f'<path d="{_wedge(ox, oy, r_out - 4, r_out + 2, a0, a1, tilt)}" fill="{pal.core()}"/>'],
            filter_id=svg.glow(4.0, strength=lerp(1.0, 1.8, params.accent)),
        )
    return svg.render()
