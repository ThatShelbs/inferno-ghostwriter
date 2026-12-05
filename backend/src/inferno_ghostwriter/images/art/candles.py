"""glow_candles: market-style candlesticks glowing in layers of depth, with bokeh and falling digit columns."""

from __future__ import annotations

import random

from inferno_ghostwriter.images.art.canvas import Svg, backdrop, band, clamp, f, focus_x, lerp, palette_for
from inferno_ghostwriter.images.art.specs import DataArtSpec
from inferno_ghostwriter.images.palettes import Scheme


def _series(
    rng: random.Random, n: int, vol: float, *, jump_at: int | None = None, jump: float = 0.0
) -> list[tuple[float, float, float, float]]:
    """A random walk as open/high/low/close, normalised to 0..1; ``jump`` adds a break at ``jump_at``."""
    price = 0.0
    drift = rng.uniform(-0.02, 0.05)
    out = []
    for i in range(n):
        o = price
        c = o + rng.gauss(drift, vol) + (jump if i == jump_at else 0.0)
        h = max(o, c) + abs(rng.gauss(0, vol * 0.7))
        lo = min(o, c) - abs(rng.gauss(0, vol * 0.7))
        out.append((o, h, lo, c))
        price = c
    lo_all = min(x[2] for x in out)
    hi_all = max(x[1] for x in out)
    span = (hi_all - lo_all) or 1.0
    return [tuple((v - lo_all) / span for v in x) for x in out]  # type: ignore[misc]


def glow_candles(params: DataArtSpec, scheme: Scheme, seed: int, width: int = 1600, height: int = 900) -> str:
    rng = random.Random(seed)
    pal = palette_for(params, scheme)
    top, bottom = band(width, height)
    svg = Svg(width, height)
    backdrop(svg, pal, cx=focus_x(params.focus, width) / width, cy=0.5, tint=0.18 if pal.dark else 0.05, tint_t=0.4)
    vol = lerp(0.06, 0.16, params.energy)
    up_color, down_color = pal.tone(0.95), pal.tone(0.45)

    # far bokeh: big soft discs of light
    bokeh = []
    for _ in range(int(lerp(10, 24, params.density))):
        bokeh.append(
            f'<circle cx="{f(rng.uniform(0, width))}" cy="{f(rng.uniform(0, height))}" r="{f(rng.uniform(30, 95))}" '
            f'fill="{pal.tone2(rng.uniform(0.3, 1.0))}" opacity="{rng.uniform(0.2, 0.55) * (1 if pal.dark else 0.6):.2f}"/>'
        )
    svg.group(bokeh, filter_id=svg.blur(22.0))

    # digit columns: thin falling ticks of light
    cols = []
    for _ in range(int(lerp(14, 34, params.density))):
        x = rng.uniform(0, width)
        y = rng.uniform(-50, height * 0.6)
        length = rng.uniform(120, 520)
        tone = pal.tone2(rng.uniform(0.2, 0.7))
        yy = y
        while yy < y + length:
            h = rng.choice((2.0, 2.0, 5.0))
            cols.append(
                f'<rect x="{f(x)}" y="{f(yy)}" width="{f(rng.uniform(3, 7))}" height="{f(h)}" fill="{tone}" '
                f'opacity="{lerp(0.7, 0.1, (yy - y) / length):.2f}"/>'
            )
            yy += h + rng.uniform(2, 6)
    svg.group(cols, filter_id=svg.glow(1.0, strength=0.6))

    def draw(
        series: list[tuple[float, float, float, float]],
        x0: float,
        x1: float,
        y0: float,
        y1: float,
        body_w: float,
        *,
        hot: set[int] | None = None,
        sink: list[str] | None = None,
    ) -> list[str]:
        """Candles as SVG; the ``hot`` ones (the accent) go to ``sink`` in the glow colour, a little wider."""
        out: list[str] = []
        step = (x1 - x0) / len(series)
        for i, (o, h, lo, c) in enumerate(series):
            x = x0 + (i + 0.5) * step
            ys = [lerp(y1, y0, v) for v in (o, h, lo, c)]
            is_hot = hot is not None and i in hot and sink is not None
            color = pal.accent() if is_hot else up_color if c >= o else down_color
            bw = body_w * (1.5 if is_hot else 1.0)
            target = sink if is_hot and sink is not None else out
            target.append(f'<rect x="{f(x - 0.9)}" y="{f(ys[1])}" width="1.8" height="{f(max(1.0, ys[2] - ys[1]))}" fill="{color}"/>')
            yb, ye = min(ys[0], ys[3]), max(ys[0], ys[3])
            target.append(f'<rect x="{f(x - bw / 2)}" y="{f(yb)}" width="{f(bw)}" height="{f(max(2.0, ye - yb))}" fill="{color}"/>')
        return out

    # far, focal and near rows of candles: small and soft, sharp and glowing, huge and blurred
    far = draw(_series(rng, int(lerp(40, 70, params.density)), vol), -20, width + 20, top + 40, bottom - 120, 7)
    svg.group(far, filter_id=svg.blur(3.5), opacity=0.55)
    # ``inputs`` focal series share the band, stacked; the accent is a breakout (a jump and a run of hot candles)
    # in the first one, where the focus is.
    n_focus = int(lerp(18, 30, params.density))
    fx = focus_x(params.focus, width, 0.1, 0.62)
    tracks = max(1, min(4, params.inputs or 1))
    track_h = (bottom - top - 40) / tracks
    hot_candles: list[str] = []
    for t in range(tracks):
        jump_at = int(n_focus * rng.uniform(0.55, 0.75)) if t == 0 and params.accent >= 0.05 else None
        series = _series(rng, n_focus, vol, jump_at=jump_at, jump=vol * lerp(3.0, 9.0, params.accent) * rng.choice((1, 1, -1)))
        hot = set(range(jump_at, min(n_focus, jump_at + 1 + round(params.accent * 3)))) if jump_at is not None else None
        y0 = top + 20 + t * track_h
        focus = draw(series, fx - 120, fx + width * 0.55, y0, y0 + track_h, 13 if tracks == 1 else 10, hot=hot, sink=hot_candles)
        svg.group(focus, filter_id=svg.glow(3.0, strength=1.3), opacity=1.0 if t == 0 else 0.8)
    svg.group(hot_candles, filter_id=svg.glow(4.0, strength=lerp(1.2, 2.0, params.accent)))
    near = draw(_series(rng, 6, vol * 1.4), -60, width + 60, -80, height + 80, 46)
    svg.group(near, filter_id=svg.blur(18.0), opacity=0.5 if pal.dark else 0.35)

    # a hazy horizon line of light through the focal band
    svg.linear("haze", [(0.0, pal.glow(), 0.0), (0.5, pal.glow(), 0.22 if pal.dark else 0.1), (1.0, pal.glow(), 0.0)])
    svg.add(f'<rect x="0" y="{f((top + bottom) / 2 - 140)}" width="{width}" height="280" fill="url(#haze)" opacity="{clamp(0.8):.2f}"/>')
    return svg.render()
