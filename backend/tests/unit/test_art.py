"""The data-art engines: they render, are deterministic per seed, vary across seeds and stay in the scheme."""

from __future__ import annotations

import io
import re

import pytest
from PIL import Image

from inferno_ghostwriter.images import palettes
from inferno_ghostwriter.images.art import ENGINES, ArtPalette, DataArtSpec, art_scheme, band, render_art
from inferno_ghostwriter.images.render import svg_to_png

SCHEMES = [palettes.scheme("inferno", "near_black"), palettes.scheme("viridis", "white")]
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")


@pytest.mark.parametrize("engine", list(ENGINES))
def test_engine_renders_to_png(engine: str) -> None:
    for scheme in SCHEMES:
        svg = render_art(DataArtSpec(engine=engine, seed=3), scheme)  # type: ignore[arg-type]
        png, width, height = svg_to_png(svg, width=400)
        assert (width, height) == (400, 225)
        img = Image.open(io.BytesIO(png)).convert("L")
        lo, hi = img.getextrema()
        assert hi - lo > 60, "the piece should have real contrast, not a flat fill"


@pytest.mark.parametrize("engine", list(ENGINES))
def test_engine_is_deterministic_and_varies_by_seed(engine: str) -> None:
    scheme = SCHEMES[0]
    a = render_art(DataArtSpec(engine=engine, seed=11), scheme)  # type: ignore[arg-type]
    b = render_art(DataArtSpec(engine=engine, seed=11), scheme)  # type: ignore[arg-type]
    c = render_art(DataArtSpec(engine=engine, seed=12), scheme)  # type: ignore[arg-type]
    assert a == b
    assert a != c


@pytest.mark.parametrize("engine", list(ENGINES))
def test_engine_uses_only_scheme_colors(engine: str) -> None:
    for scheme in [*SCHEMES, palettes.scheme("magma", "paper")]:
        svg = render_art(DataArtSpec(engine=engine, seed=5, density=1.0), scheme)  # type: ignore[arg-type]
        allowed = ArtPalette(scheme).colors()
        stray = {c.lower() for c in HEX.findall(svg)} - allowed
        assert not stray, f"{engine} used colors outside the scheme: {sorted(stray)[:5]}"


@pytest.mark.parametrize("engine", list(ENGINES))
def test_engine_stays_within_size(engine: str) -> None:
    svg = render_art(DataArtSpec(engine=engine, seed=9, density=1.0), SCHEMES[0])  # type: ignore[arg-type]
    assert 'viewBox="0 0 1600 900"' in svg
    assert len(svg) < 1_500_000


def test_structure_hints_change_the_piece() -> None:
    scheme = SCHEMES[0]
    three = render_art(DataArtSpec(engine="fan_streams", seed=1, inputs=3), scheme)
    five = render_art(DataArtSpec(engine="fan_streams", seed=1, inputs=5), scheme)
    assert three != five
    assert render_art(DataArtSpec(engine="rings", seed=1, outputs=1), scheme) != render_art(
        DataArtSpec(engine="rings", seed=1, outputs=3), scheme
    )


@pytest.mark.parametrize("engine", list(ENGINES))
def test_accent_and_contrast_change_every_engine(engine: str) -> None:
    scheme = SCHEMES[0]
    base = render_art(DataArtSpec(engine=engine, seed=4, accent=0.0, contrast=0.0), scheme)  # type: ignore[arg-type]
    accented = render_art(DataArtSpec(engine=engine, seed=4, accent=0.9, contrast=0.0), scheme)  # type: ignore[arg-type]
    lit = render_art(DataArtSpec(engine=engine, seed=4, accent=0.0, contrast=0.9), scheme)  # type: ignore[arg-type]
    assert accented != base and lit != base
    assert "spot_fall" in lit and "spot_fall" not in base


@pytest.mark.parametrize("engine", ["radial_digits", "glow_candles", "network_mesh", "particle_wave", "fluid_ribbons"])
def test_engines_that_advertise_inputs_use_them(engine: str) -> None:
    assert "inputs =" in ENGINES[engine]
    one = render_art(DataArtSpec(engine=engine, seed=2, inputs=2), SCHEMES[0])  # type: ignore[arg-type]
    other = render_art(DataArtSpec(engine=engine, seed=2, inputs=4), SCHEMES[0])  # type: ignore[arg-type]
    assert one != other


def test_focus_moves_the_piece_across_most_of_the_frame() -> None:
    from inferno_ghostwriter.images.art import focus_x

    assert focus_x(0.0, 1600) < 300 and focus_x(1.0, 1600) > 1300


def test_background_switches_house_scheme_surface() -> None:
    light = palettes.scheme("magma", "white")
    assert art_scheme(DataArtSpec(engine="rings", background="dark"), light).dark
    assert not art_scheme(DataArtSpec(engine="rings", background="light"), SCHEMES[0]).dark
    assert art_scheme(DataArtSpec(engine="rings"), light) == light
    brand = palettes.brand_scheme(["#112233", "#445566", "#aabbcc"])
    assert art_scheme(DataArtSpec(engine="rings", background="light"), brand) == brand


def test_band_is_centre_five_by_two() -> None:
    top, bottom = band(1600, 900)
    assert (top, bottom) == (130, 770)
    assert all(len(line) < 200 for line in ENGINES.values())


def test_weaker_engines_come_last_and_say_so() -> None:
    from inferno_ghostwriter.images.art import PREFERRED, WEAKER

    assert list(ENGINES) == [*PREFERRED, *WEAKER]
    assert set(WEAKER) == {"network_mesh", "rings"}
    assert all(ENGINES[k].startswith("Weaker") for k in WEAKER)


def test_a_judges_fix_becomes_dial_changes() -> None:
    from inferno_ghostwriter.images.art import tune

    current = DataArtSpec(engine="fan_streams", density=0.8, contrast=0.4, accent=0.2, background="dark").model_dump()
    changes = tune.dial_changes("Too busy and dark and heavy; nothing stands out as the focal point.", current)
    assert changes["density"] < 0.8 and changes["contrast"] > 0.4 and changes["background"] == "light"
    assert "`density` 0.8 -> " in tune.describe(changes, current)
    assert tune.dial_changes("", current) == {} and tune.describe({}, current) == ""
    # a new spec that ignored the change is moved; one that went further is left alone
    lazy = DataArtSpec(engine="fan_streams", density=0.8, contrast=0.4, background="dark")
    fixed = tune.enforce(lazy, changes, current)
    assert fixed.density == changes["density"] and fixed.background == "light" and fixed.contrast == changes["contrast"]
    bold = DataArtSpec(engine="fan_streams", density=0.2, contrast=0.9, background="light")
    assert tune.enforce(bold, changes, current) == bold
    other = DataArtSpec(engine="particle_wave", density=0.8)
    assert tune.enforce(other, changes, current) == other


def test_data_art_alt_text_says_what_it_is_of() -> None:
    from inferno_ghostwriter.images.opening.room import art_alt
    from inferno_ghostwriter.images.opening.specs import OpeningConcept

    concept = OpeningConcept(
        style="data_art",
        template="",
        hook="h",
        concept="Five streams merging",
        content="",
        data_claim="",
        reader_takeaway="Many sources become one table.",
    )
    assert art_alt(concept) == "Abstract data art: many sources become one table."
    assert art_alt(concept, "Glowing threads converging into a grid.").endswith("It reads as glowing threads converging into a grid.")
