"""wave_field: a time series as a sea of layered waves, cool in the distance, hot at the crest, deep in front."""

from __future__ import annotations

import math
import random

from inferno_ghostwriter.images.art.canvas import Svg, backdrop, band, clamp, f, focus_x, lerp, palette_for, path_d
from inferno_ghostwriter.images.art.specs import DataArtSpec
from inferno_ghostwriter.images.palettes import Scheme


def wave_field(params: DataArtSpec, scheme: Scheme, seed: int, width: int = 1600, height: int = 900) -> str:
    rng = random.Random(seed)
    pal = palette_for(params, scheme)
    top, bottom = band(width, height)
    svg = Svg(width, height)
    fx = focus_x(params.focus, width, 0.2, 0.8)
    backdrop(svg, pal, cx=fx / width, cy=0.32, tint=0.5 if pal.dark else 0.16, tint_t=0.75)

    layers = params.inputs + 5 if params.inputs else int(lerp(8, 15, params.density))
    y_back, y_front = top + (bottom - top) * 0.3, bottom + 30
    swell = (bottom - top) * lerp(0.1, 0.3, params.energy)
    crest_layer = round((layers - 1) * 0.55)
    hot = params.accent >= 0.05
    step = 8.0

    # a low sun of light on the horizon behind the waves, and a scatter of spray above them
    svg.radial(
        "sun", [(0.0, pal.glow(), 0.85 if pal.dark else 0.5), (0.4, pal.tone(0.7), 0.3 if pal.dark else 0.16), (1.0, pal.tone(0.5), 0.0)]
    )
    svg.add(f'<circle cx="{f(fx)}" cy="{f(y_back + 10)}" r="{f((bottom - top) * 0.42)}" fill="url(#sun)"/>')
    spray = [
        f'<circle cx="{f(rng.uniform(0, width))}" cy="{f(rng.uniform(0, y_back + 40))}" r="{f(rng.uniform(0.6, 2.4))}" '
        f'fill="{pal.tone2(rng.uniform(0.5, 1.0))}" opacity="{rng.uniform(0.2, 0.75):.2f}"/>'
        for _ in range(int(lerp(40, 130, params.density)))
    ]
    svg.group(spray, filter_id=svg.glow(1.2, strength=0.8))

    for i in range(layers):
        t = i / max(1, layers - 1)  # 0 = far, 1 = near
        base = lerp(y_back, y_front, t**1.25)
        amp = swell * lerp(0.35, 1.0, t) * rng.uniform(0.8, 1.2)
        waves = [(rng.uniform(0.0025, 0.006) * (1 + k * 0.9), rng.uniform(0, math.tau), 1 / (1 + k * 1.1)) for k in range(4)]
        # the swell everything rides on: one long rise at the focus, strongest in the middle distance
        rise = swell * 1.5 * math.sin(math.pi * clamp(t * 1.15)) ** 2
        if hot and i > crest_layer:
            rise *= -0.45  # the nearer waves dip at the focus, so the rogue wave behind them is never hidden
        rise_w = width * rng.uniform(0.16, 0.24)
        spike = (bottom - top) * lerp(0.1, 0.26, params.accent) if hot and i == crest_layer else 0.0
        pts = []
        x = -20.0
        while x <= width + 20:
            y = base
            for kx, phase, a in waves:
                y -= amp * a * math.sin(kx * x + phase)
            y -= rise * math.exp(-(((x - fx) / rise_w) ** 2))
            y -= spike * math.exp(-(((x - fx) / (width * 0.028)) ** 2))
            pts.append((x, y))
            x += step
        # colour sweeps with depth: the partner's cool tones far away, the glow at the crest, deep warm tones in front
        color = pal.hue(0.97 - 0.72 * t)
        edge = pal.hue(0.97 - 0.72 * min(1.0, t + 0.08))
        gid = f"sea{i}"
        svg.linear(gid, [(0.0, color, 0.95), (0.22, color, 0.62 if pal.dark else 0.72), (1.0, pal.bg, 0.94)])
        area = path_d(pts) + f"L{f(width + 20)},{f(height + 20)}L-20,{f(height + 20)}Z"
        fill = [f'<path d="{area}" fill="{pal.bg}"/>', f'<path d="{area}" fill="url(#{gid})"/>']
        line_w = lerp(1.2, 3.2, t)
        line = f'<path d="{path_d(pts)}" fill="none" stroke="{edge}" stroke-width="{f(line_w)}" stroke-linecap="round"/>'
        # the readings: evenly spaced points riding each wave, like the samples of a series
        gap = max(2, int(lerp(9, 4, params.density)))
        dots = [
            f'<circle cx="{f(px)}" cy="{f(py)}" r="{f(lerp(1.4, 3.8, t) * rng.uniform(0.7, 1.3))}"/>'
            for px, py in pts[rng.randrange(gap) :: gap]
            if 0 <= px <= width
        ]
        readings = f'<g fill="{pal.tone(1.0) if abs(i - crest_layer) <= 1 else edge}">' + "".join(dots) + "</g>"
        # Each filtered group costs the renderer a pass over the canvas, so a layer has one: the far waves are a single
        # soft-focus group, the near ones a sharp fill under one glowing group of line and readings.
        if t < 0.4:
            svg.group([*fill, line, readings], filter_id=svg.blur(lerp(2.6, 0.6, clamp(t * 2.5))))
        else:
            svg.group(fill)
            svg.group([line, readings], filter_id=svg.glow(2.0, strength=lerp(0.6, 1.3, 1 - abs(t - 0.55) * 1.6)))
        if spike:
            near = [(px, py) for px, py in pts if abs(px - fx) < width * 0.09]
            peak = min(near, key=lambda p: p[1])
            rogue = [
                f'<path d="{path_d(near)}" fill="none" stroke="{pal.accent()}" '
                f'stroke-width="{f(lerp(3.0, 6.0, params.accent))}" stroke-linecap="round"/>',
                f'<circle cx="{f(peak[0])}" cy="{f(peak[1])}" r="{f(lerp(6, 11, params.accent))}" fill="{pal.core()}"/>',
                f'<circle cx="{f(peak[0])}" cy="{f(peak[1])}" r="{f(lerp(18, 34, params.accent))}" '
                f'fill="none" stroke="{pal.accent()}" stroke-width="2.4" opacity="0.8"/>',
            ]
            svg.group(rogue, filter_id=svg.glow(4.0, strength=lerp(1.0, 1.9, params.accent)))
    return svg.render()
