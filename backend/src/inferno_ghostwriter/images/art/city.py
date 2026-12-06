"""bar_city: a skyline at night where every building is a bar of a bar chart, in three layers of depth over water."""

from __future__ import annotations

import math
import random

from inferno_ghostwriter.images.art.canvas import Noise, Svg, backdrop, band, clamp, f, focus_x, lerp, palette_for
from inferno_ghostwriter.images.art.specs import DataArtSpec
from inferno_ghostwriter.images.palettes import Scheme


def bar_city(params: DataArtSpec, scheme: Scheme, seed: int, width: int = 1600, height: int = 900) -> str:
    rng = random.Random(seed)
    pal = palette_for(params, scheme)
    top, bottom = band(width, height)
    svg = Svg(width, height)
    fx = focus_x(params.focus, width, 0.22, 0.78)
    horizon = bottom - (bottom - top) * 0.2
    full = horizon - top - 24  # the tallest a bar may stand
    backdrop(svg, pal, cx=fx / width, cy=horizon / height, tint=0.5 if pal.dark else 0.14, tint_t=0.45)
    noise = Noise(rng, octaves=3, scale=0.004 + 0.004 * params.energy)
    vol = lerp(0.05, 0.3, params.energy)

    # a quiet chart grid in the sky: the horizontal rules bars are read against
    grid = [
        f'<rect x="0" y="{f(horizon - full * k / 5)}" width="{width}" height="1" '
        f'fill="{pal.tone2(0.7)}" opacity="{0.16 if pal.dark else 0.22:.2f}"/>'
        for k in range(1, 6)
    ]
    svg.group(grid)
    stars = [
        f'<circle cx="{f(rng.uniform(0, width))}" cy="{f(rng.uniform(0, horizon - 40))}" r="{f(rng.uniform(0.6, 2.2))}" '
        f'fill="{pal.tone2(rng.uniform(0.5, 1.0))}" opacity="{rng.uniform(0.2, 0.8):.2f}"/>'
        for _ in range(int(lerp(50, 150, params.density)))
    ]
    svg.group(stars, filter_id=svg.glow(1.2, strength=0.8))

    def profile(x: float, lift: float) -> float:
        """The skyline's height (0..1) at ``x``: rolling districts with downtown rising at the focus."""
        downtown = math.exp(-(((x - fx) / (width * 0.2)) ** 2))
        base = 0.32 + 0.3 * noise(x, lift * 100) + 0.5 * downtown
        return clamp(base + rng.gauss(0, vol), 0.1, 1.0)

    def row(bar_w: tuple[float, float], gap: float, scale: float, lift: float) -> list[tuple[float, float, float]]:
        """One layer of bars as (x, width, height 0..1), edge to edge."""
        out = []
        x = -rng.uniform(0, bar_w[1])
        while x < width:
            w = rng.uniform(*bar_w)
            out.append((x, w, profile(x + w / 2, lift) * scale))
            x += w + gap
        return out

    # far and middle layers: the cool partner colours, soft with distance
    far = [
        f'<rect x="{f(x)}" y="{f(horizon - h * full)}" width="{f(w)}" height="{f(h * full)}" fill="{pal.tone2(clamp(0.25 + h * 0.6))}"/>'
        for x, w, h in row((8, 16), 3, 0.5, 1.0)
    ]
    svg.group(far, filter_id=svg.blur(3.0), opacity=0.55 if pal.dark else 0.4)
    mid = [
        f'<rect x="{f(x)}" y="{f(horizon - h * full)}" width="{f(w)}" height="{f(h * full)}" fill="{pal.tone2(clamp(0.4 + h * 0.6))}"/>'
        for x, w, h in row((16, 28), 5, 0.74, 2.0)
    ]
    svg.group(mid, filter_id=svg.blur(1.1), opacity=0.8 if pal.dark else 0.6)

    # the front row: sharp bars in the warm ramp, taller is hotter, each with a lit cap and faint floor lines
    wide = lerp(58, 34, params.density)
    front = row((wide * 0.75, wide * 1.2), wide * 0.2, 1.0, 3.0)
    tallest = max(range(len(front)), key=lambda i: front[i][2] - abs(front[i][0] + front[i][1] / 2 - fx) / width * 1.2)
    hot = params.accent >= 0.05
    bars: list[str] = []
    caps: list[str] = []
    floors: list[str] = []
    mirror: list[str] = []
    accent: list[str] = []
    for i, (x, w, h) in enumerate(front):
        is_hot = hot and i == tallest
        if is_hot:
            h = clamp(h + 0.12 + 0.2 * params.accent, 0.0, 1.06)
        hh = h * full
        y = horizon - hh
        tone = clamp(0.2 + 0.8 * h + rng.uniform(-0.06, 0.06))
        color = pal.accent() if is_hot else pal.tone(tone)
        gid = f"bar{i}"
        base = pal.tone2(0.35) if is_hot else pal.tone(clamp(tone - 0.45))
        svg.linear(gid, [(0.0, color, 1.0), (1.0, base, 0.92 if pal.dark else 1.0)])
        target = accent if is_hot else bars
        target.append(f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="{f(hh)}" fill="url(#{gid})"/>')
        cap = pal.core() if is_hot else pal.tone(clamp(tone + 0.25))
        (accent if is_hot else caps).append(f'<rect x="{f(x)}" y="{f(y)}" width="{f(w)}" height="3.5" fill="{cap}"/>')
        yy = y + 22.0
        while yy < horizon - 6:
            floors.append(f'<rect x="{f(x)}" y="{f(yy)}" width="{f(w)}" height="1.6" fill="{pal.bg}" opacity="0.32"/>')
            yy += 22.0
        # a stacked second series on some bars: a slice of the partner colour, like a stacked bar chart
        if not is_hot and rng.random() < 0.3 and hh > 90:
            seg = hh * rng.uniform(0.12, 0.3)
            bars.append(
                f'<rect x="{f(x)}" y="{f(y + hh * rng.uniform(0.3, 0.6))}" width="{f(w)}" height="{f(seg)}" '
                f'fill="{pal.tone2(0.9)}" opacity="0.75"/>'
            )
        mirror.append(
            f'<rect x="{f(x)}" y="{f(horizon + 4)}" width="{f(w)}" height="{f(hh * 0.5)}" '
            f'fill="{color}" opacity="{0.55 if is_hot else 0.4:.2f}"/>'
        )
    svg.group(bars, filter_id=svg.glow(2.2, strength=0.55) if pal.dark else None)
    svg.group(floors)
    svg.group(caps, filter_id=svg.glow(2.0, strength=1.1))

    # the water: the front row mirrored, soft, cut by ripples, fading into the ground colour
    svg.group(mirror, filter_id=svg.blur(3.2))
    ripples = []
    y = horizon + 10
    while y < height:
        ripples.append(
            f'<rect x="0" y="{f(y)}" width="{width}" height="{f(lerp(1.5, 5.0, (y - horizon) / (height - horizon)))}" '
            f'fill="{pal.bg}" opacity="0.5"/>'
        )
        y += lerp(7, 22, (y - horizon) / (height - horizon))
    svg.group(ripples)
    svg.linear("water", [(0.0, pal.bg, 0.0), (1.0, pal.bg, 0.95)])
    svg.add(f'<rect x="0" y="{f(horizon)}" width="{width}" height="{f(height - horizon)}" fill="url(#water)"/>')
    svg.linear("shore", [(0.0, pal.glow(), 0.0), (0.5, pal.glow(), 0.85 if pal.dark else 0.5), (1.0, pal.glow(), 0.0)], x2=1.0, y2=0.0)
    svg.group(
        [f'<rect x="0" y="{f(horizon - 1.5)}" width="{width}" height="3" fill="url(#shore)"/>'], filter_id=svg.glow(3.0, strength=1.4)
    )

    # the accent: the one tower in the contrast colour, with a beacon and a beam of light above it
    if hot:
        x, w, h = front[tallest]
        h = clamp(h + 0.12 + 0.2 * params.accent, 0.0, 1.06)
        bx, by = x + w / 2, horizon - h * full
        svg.linear("beam", [(0.0, pal.accent(), 0.0), (1.0, pal.accent(), 0.5 + 0.4 * params.accent)])
        accent.append(f'<rect x="{f(bx - 1.5)}" y="{f(max(0.0, by - 260))}" width="3" height="{f(min(260.0, by))}" fill="url(#beam)"/>')
        accent.append(f'<circle cx="{f(bx)}" cy="{f(by - 12)}" r="{f(lerp(5, 9, params.accent))}" fill="{pal.core()}"/>')
        accent.append(
            f'<circle cx="{f(bx)}" cy="{f(by - 12)}" r="{f(lerp(16, 30, params.accent))}" '
            f'fill="none" stroke="{pal.accent()}" stroke-width="2" opacity="0.7"/>'
        )
        svg.group(accent, filter_id=svg.glow(4.0, strength=lerp(1.0, 1.9, params.accent)))
    return svg.render()
