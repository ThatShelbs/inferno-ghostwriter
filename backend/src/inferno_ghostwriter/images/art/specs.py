"""What Claude chooses for a piece of data art: an engine and a handful of dials. Code draws it."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

EngineId = Literal[
    "bar_city",
    "color_wheel",
    "wave_field",
    "constellation",
    "scatter_bloom",
    "flow_map",
    "fan_streams",
    "fluid_ribbons",
    "radial_digits",
    "particle_wave",
    "glow_candles",
    "network_mesh",
    "rings",  # the old name of color_wheel: stored pieces still draw (art.LEGACY_ENGINES)
]
ShapeId = Literal["", "robot_face", "brain", "rocket", "magnifier", "tree", "balance", "funnel", "globe", "lightbulb", "heart"]
Colour = Literal["auto", "ramp", "duo", "plasma", "turbo"]


class DataArtSpec(BaseModel):
    """One piece of generative data art. Every field but ``engine`` has a smart default."""

    engine: EngineId = Field(description="Which engine draws the piece (see ENGINES; pick the one whose marks are the post's subject).")
    shape: ShapeId = Field(
        default="",
        description="`constellation` only: the silhouette its points and sparkles gather into (see the shape menu); '' elsewhere.",
    )
    seed: int = Field(default=1, ge=0, le=2**31 - 1, description="Same seed, same picture; change it for a variation.")
    density: float = Field(default=0.6, ge=0.0, le=1.0, description="How much there is: 0 = sparse and airy, 1 = rich and packed.")
    focus: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="Where the sharp, glowing focal structure sits left to right (0 = left, 0.5 = centre, 1 = right).",
    )
    energy: float = Field(default=0.5, ge=0.0, le=1.0, description="Calm (0) to turbulent (1): curvature, swirl and volatility.")
    inputs: int | None = Field(
        default=None,
        ge=1,
        le=12,
        description="A count the structure shows (each engine says what it counts: slices, clusters, branches, bundles, strands).",
    )
    outputs: int | None = Field(default=None, ge=1, le=12, description="A second count, where the engine has one: rings, leaves, bands.")
    accent: float = Field(
        default=0.4,
        ge=0.0,
        le=1.0,
        description="One element that breaks the pattern in a contrasting colour, at the focus: 0 = none, 0.4 = a clear "
        "outlier, 1 = a bold break (the anomaly, the breakout, the one path that matters).",
    )
    contrast: float = Field(
        default=0.5,
        ge=0.0,
        le=1.0,
        description="How hard the focus stands out from the rest: 0 = even all over, 0.5 = a lit focus, 1 = a spotlight "
        "with the edges falling into the background.",
    )
    colour: Colour = Field(
        default="auto",
        description="How many families of colour: auto = the engine's best (rich, two ramps), ramp = the post's one ramp "
        "(calm, single-family), duo = the post's ramp plus its partner ramp, plasma or turbo = a loud multi-hue spectrum.",
    )
    background: Literal["auto", "dark", "light"] = Field(
        default="auto", description="auto keeps the scheme's surface; dark or light switches a house scheme's surface."
    )
