"""Generative data art: deterministic code engines that Claude only parameterizes.

Claude picks an engine from :data:`ENGINES` and fills a :class:`DataArtSpec`; :func:`render_art` draws it as SVG
(glow and depth-of-field filters, gradients, layered opacity) in the scheme's colors, ready for ``svg_to_png``. The
same spec and scheme always give the same picture.

A piece hints at its post's topic with a shape built only from data marks: a skyline whose buildings are bars, a
wheel of slices, a sea of waves, sparkles gathering into a silhouette (``masks``). Engines draw bars, slices, waves,
points and lines and nothing else: never an object, a character, an icon or clip art. Colour is rich on purpose: a
piece uses its scheme's whole ramp plus a partner ramp and a contrasting accent (``canvas.ArtPalette``). Any focal
structure sits inside the centre 5:2 crop band.
"""

from __future__ import annotations

from collections.abc import Callable

from inferno_ghostwriter.images import palettes
from inferno_ghostwriter.images.art import masks
from inferno_ghostwriter.images.art.bloom import scatter_bloom
from inferno_ghostwriter.images.art.candles import glow_candles
from inferno_ghostwriter.images.art.canvas import ArtPalette, band, focus_x, palette_for, spotlight
from inferno_ghostwriter.images.art.city import bar_city
from inferno_ghostwriter.images.art.constellation import constellation
from inferno_ghostwriter.images.art.digits import radial_digits
from inferno_ghostwriter.images.art.field import wave_field
from inferno_ghostwriter.images.art.flow import flow_map
from inferno_ghostwriter.images.art.mesh import network_mesh
from inferno_ghostwriter.images.art.ribbons import fluid_ribbons
from inferno_ghostwriter.images.art.specs import DataArtSpec, EngineId
from inferno_ghostwriter.images.art.streams import fan_streams
from inferno_ghostwriter.images.art.waves import particle_wave
from inferno_ghostwriter.images.art.wheel import color_wheel
from inferno_ghostwriter.images.palettes import Scheme

Engine = Callable[[DataArtSpec, Scheme, int, int, int], str]

# The topic-shaped engines come first (their marks are a kind of chart, so the piece hints at the post's subject), then
# the abstract ones; the weaker one (``WEAKER``) is listed last and says so. Prompts list engines in this order.
ENGINES: dict[str, str] = {
    "bar_city": "A night skyline whose buildings are the bars of a bar chart, mirrored in water (rankings, comparisons, "
    "growth, benchmarks, distributions).",
    "color_wheel": "A pie chart as a wheel of every colour, slices of uneven size, one pulled out (shares, categories, "
    "segments, mixes, cycles). inputs = slices, outputs = rings.",
    "wave_field": "A time series as a sea of layered waves, cool far away, hot at the crest (trends, seasonality, drift, "
    "forecasting, signals). inputs = series.",
    "constellation": "Streams of sparkles gathering into a silhouette made only of points and lines; set `shape` (AI, "
    "ideas, search, trade-offs: see the shape menu).",
    "scatter_bloom": "A scatter plot in bloom: clusters of points, each its own colour, one outlier (clustering, "
    "segmentation, embeddings, anomalies). inputs = clusters.",
    "flow_map": "One source branching again and again into many ends, as glowing ribbons (pipelines, agents, decision "
    "paths, lineage, funnels). inputs = first branches, outputs = ends.",
    "fan_streams": "Bundles of fine threads fanning out into a field of data pixels (inputs becoming features, "
    "classification, many sources into one table). inputs = bundles, outputs = field bands.",
    "fluid_ribbons": "Thick swirling paint ribbons around vortices (creativity, generative models, messy data, turbulence). "
    "inputs = vortices.",
    "radial_digits": "A tunnel of binary marks streaming out of a bright centre (raw data, scale, compute). inputs = arms.",
    "particle_wave": "A single band of glowing particles flowing across the frame (one signal, streaming, a break in a "
    "trend). inputs = strands.",
    "glow_candles": "Candlesticks glowing in layers of depth with bokeh (markets, metrics, volatility, forecasting). inputs = series.",
    "network_mesh": "Weaker, last resort: a glowing node mesh in perspective (networks, graphs, connected systems). inputs = hubs.",
}
"""Each engine with the one line Claude reads when choosing, preferred engines first."""
TOPIC = ("bar_city", "color_wheel", "wave_field", "constellation", "scatter_bloom", "flow_map")
"""Engines whose marks are a kind of chart or a silhouette, so the piece hints at what the post is about."""
WEAKER = ("network_mesh",)
"""Engines that draw less striking pieces: kept, listed last, picked only when nothing else fits."""
PREFERRED = tuple(k for k in ENGINES if k not in WEAKER)
LEGACY_ENGINES = {"rings": "color_wheel"}
"""Engines that were renamed: a stored piece that names the old one draws with the new one."""

_DRAW: dict[str, Engine] = {
    "bar_city": bar_city,
    "color_wheel": color_wheel,
    "wave_field": wave_field,
    "constellation": constellation,
    "scatter_bloom": scatter_bloom,
    "flow_map": flow_map,
    "network_mesh": network_mesh,
    "fan_streams": fan_streams,
    "fluid_ribbons": fluid_ribbons,
    "radial_digits": radial_digits,
    "particle_wave": particle_wave,
    "glow_candles": glow_candles,
}


def engine_of(spec: DataArtSpec) -> str:
    """The engine that draws ``spec`` (a renamed engine's new name)."""
    return LEGACY_ENGINES.get(spec.engine, spec.engine)


def engine_menu() -> str:
    """The engines as the prompts read them, preferred first."""
    return "\n".join(f"- `{k}`: {v}" for k, v in ENGINES.items())


def art_scheme(spec: DataArtSpec, scheme: Scheme) -> Scheme:
    """The scheme a piece is drawn in: ``background`` switches a house scheme's surface; a brand scheme stays."""
    if spec.background == "auto" or scheme.ramp_id not in palettes.RAMPS:
        return scheme
    if spec.background == "dark" and not scheme.dark:
        return palettes.scheme(scheme.ramp_id, "near_black")
    if spec.background == "light" and scheme.dark:
        return palettes.scheme(scheme.ramp_id, "white")
    return scheme


def render_art(spec: DataArtSpec, scheme: Scheme, *, width: int = 1600, height: int = 900) -> str:
    """The piece as SVG."""
    sch = art_scheme(spec, scheme)
    engine = engine_of(spec)
    if engine != "constellation" and spec.shape:
        spec = spec.model_copy(update={"shape": ""})
    svg = _DRAW[engine](spec, sch, spec.seed, width, height)
    overlay = spotlight(palette_for(spec, sch), spec.focus, spec.contrast, width, height)
    return svg[: -len("</svg>")] + overlay + "</svg>" if overlay else svg


def variants(spec: DataArtSpec, count: int = 3) -> list[DataArtSpec]:
    """``spec`` and up to ``count - 1`` variations of it that code can draw with no model call, for the judge to
    choose between: the same engine and shape each time (the pitch named them), so only the look changes.

    The second moves the seed and mirrors the focus; the third takes another seed, the other colour treatment (a
    loud spectrum for a two-ramp piece, two ramps for anything else) and the other surface."""
    out = [spec]
    if count >= 2:
        out.append(
            spec.model_copy(
                update={"seed": _reseed(spec.seed, 1), "focus": round(1 - spec.focus, 2) if abs(spec.focus - 0.5) > 0.08 else 0.34}
            )
        )
    if count >= 3:
        colour = "turbo" if spec.colour in ("auto", "duo", "ramp") else "duo"
        background = "light" if spec.background == "dark" else "dark" if spec.background == "light" else "auto"
        out.append(spec.model_copy(update={"seed": _reseed(spec.seed, 2), "colour": colour, "background": background}))
    return out[: max(1, count)]


def _reseed(seed: int, k: int) -> int:
    return (seed * 7919 + 104729 * k + 13) % (2**31 - 1)


__all__ = [
    "ENGINES",
    "LEGACY_ENGINES",
    "PREFERRED",
    "TOPIC",
    "WEAKER",
    "ArtPalette",
    "DataArtSpec",
    "EngineId",
    "art_scheme",
    "band",
    "bar_city",
    "color_wheel",
    "constellation",
    "engine_menu",
    "engine_of",
    "fan_streams",
    "flow_map",
    "fluid_ribbons",
    "focus_x",
    "glow_candles",
    "masks",
    "network_mesh",
    "palette_for",
    "particle_wave",
    "radial_digits",
    "render_art",
    "scatter_bloom",
    "spotlight",
    "variants",
    "wave_field",
]
