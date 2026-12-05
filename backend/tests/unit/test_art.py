"""The data-art engines: they render, are deterministic per seed, vary across seeds, stay in their colours, and the
topic-shaped ones (a skyline of bars, a wheel, waves, a silhouette of sparkles) are built only from data marks."""

from __future__ import annotations

import io
import random
import re

import pytest
from PIL import Image

from inferno_ghostwriter.images import palettes
from inferno_ghostwriter.images.art import (
    ENGINES,
    LEGACY_ENGINES,
    TOPIC,
    ArtPalette,
    DataArtSpec,
    art_scheme,
    band,
    masks,
    palette_for,
    render_art,
    variants,
)
from inferno_ghostwriter.images.render import svg_to_png

SCHEMES = [palettes.scheme("inferno", "near_black"), palettes.scheme("viridis", "white")]
HEX = re.compile(r"#[0-9a-fA-F]{6}\b")
COLOURS = ("auto", "ramp", "duo", "plasma", "turbo")
# Engines never draw an object: no text, no pictures brought in, nothing but shapes of data marks.
NOT_MARKS = re.compile(r"<(text|image|use|foreignObject)\b")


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
def test_engine_uses_only_its_palette(engine: str) -> None:
    for scheme in [*SCHEMES, palettes.scheme("magma", "paper")]:
        for colour in ("auto", "turbo"):
            spec = DataArtSpec(engine=engine, seed=5, density=1.0, colour=colour)  # type: ignore[arg-type]
            allowed = palette_for(spec, art_scheme(spec, scheme)).colors()
            stray = {c.lower() for c in HEX.findall(render_art(spec, scheme))} - allowed
            assert not stray, f"{engine} ({colour}) used colors outside its palette: {sorted(stray)[:5]}"


@pytest.mark.parametrize("engine", list(ENGINES))
def test_engine_stays_within_size_and_draws_only_marks(engine: str) -> None:
    svg = render_art(DataArtSpec(engine=engine, seed=9, density=1.0), SCHEMES[0])  # type: ignore[arg-type]
    assert 'viewBox="0 0 1600 900"' in svg
    assert len(svg) < 1_500_000
    assert not NOT_MARKS.search(svg)


def test_structure_hints_change_the_piece() -> None:
    scheme = SCHEMES[0]
    three = render_art(DataArtSpec(engine="fan_streams", seed=1, inputs=3), scheme)
    five = render_art(DataArtSpec(engine="fan_streams", seed=1, inputs=5), scheme)
    assert three != five
    assert render_art(DataArtSpec(engine="color_wheel", seed=1, outputs=1), scheme) != render_art(
        DataArtSpec(engine="color_wheel", seed=1, outputs=3), scheme
    )


@pytest.mark.parametrize("engine", list(ENGINES))
def test_accent_and_contrast_change_every_engine(engine: str) -> None:
    scheme = SCHEMES[0]
    base = render_art(DataArtSpec(engine=engine, seed=4, accent=0.0, contrast=0.0), scheme)  # type: ignore[arg-type]
    accented = render_art(DataArtSpec(engine=engine, seed=4, accent=0.9, contrast=0.0), scheme)  # type: ignore[arg-type]
    lit = render_art(DataArtSpec(engine=engine, seed=4, accent=0.0, contrast=0.9), scheme)  # type: ignore[arg-type]
    assert accented != base and lit != base
    assert "spot_fall" in lit and "spot_fall" not in base


@pytest.mark.parametrize("engine", [e for e, line in ENGINES.items() if "inputs =" in line])
def test_engines_that_advertise_inputs_use_them(engine: str) -> None:
    one = render_art(DataArtSpec(engine=engine, seed=2, inputs=2), SCHEMES[0])  # type: ignore[arg-type]
    other = render_art(DataArtSpec(engine=engine, seed=2, inputs=4), SCHEMES[0])  # type: ignore[arg-type]
    assert one != other


def test_the_engines_with_inputs_include_the_topic_ones() -> None:
    with_inputs = {e for e, line in ENGINES.items() if "inputs =" in line}
    assert {"color_wheel", "wave_field", "scatter_bloom", "flow_map", "fan_streams", "glow_candles"} <= with_inputs


def test_focus_moves_the_piece_across_most_of_the_frame() -> None:
    from inferno_ghostwriter.images.art import focus_x

    assert focus_x(0.0, 1600) < 300 and focus_x(1.0, 1600) > 1300


def test_background_switches_house_scheme_surface() -> None:
    light = palettes.scheme("magma", "white")
    assert art_scheme(DataArtSpec(engine="color_wheel", background="dark"), light).dark
    assert not art_scheme(DataArtSpec(engine="color_wheel", background="light"), SCHEMES[0]).dark
    assert art_scheme(DataArtSpec(engine="color_wheel"), light) == light
    brand = palettes.brand_scheme(["#112233", "#445566", "#aabbcc"])
    assert art_scheme(DataArtSpec(engine="color_wheel", background="light"), brand) == brand


def test_band_is_centre_five_by_two() -> None:
    top, bottom = band(1600, 900)
    assert (top, bottom) == (130, 770)
    assert all(len(line) < 200 for line in ENGINES.values())


def test_topic_engines_come_first_and_the_weaker_one_last() -> None:
    from inferno_ghostwriter.images.art import PREFERRED, WEAKER

    assert list(ENGINES) == [*PREFERRED, *WEAKER]
    assert tuple(ENGINES)[: len(TOPIC)] == TOPIC
    assert set(TOPIC) == {"bar_city", "color_wheel", "wave_field", "constellation", "scatter_bloom", "flow_map"}
    assert set(WEAKER) == {"network_mesh"}
    assert all(ENGINES[k].startswith("Weaker") for k in WEAKER)


def test_a_stored_piece_with_a_renamed_engine_still_draws() -> None:
    assert LEGACY_ENGINES == {"rings": "color_wheel"} and "rings" not in ENGINES
    old = DataArtSpec(engine="rings", seed=6, outputs=2)
    assert render_art(old, SCHEMES[0]) == render_art(old.model_copy(update={"engine": "color_wheel"}), SCHEMES[0])


# -- colour ------------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("scheme", [*SCHEMES, palettes.scheme("magma", "charcoal")], ids=lambda s: s.id)
def test_a_piece_is_colourful_two_families_and_a_contrasting_accent(scheme: palettes.Scheme) -> None:
    pal = ArtPalette(scheme)
    assert pal.mode == "duo" and pal.second != pal.main
    # the accent comes from the partner family and stands apart from every main tone
    accent = pal.accent()
    assert accent in pal.colors() and accent not in {pal.tone(k / 10) for k in range(11)}
    # a wheel of categories gets clearly different colours, every one visible on the ground
    series = [pal.series(i, 6) for i in range(6)]
    assert len(set(series)) == 6
    assert all(palettes.contrast(c, scheme.bg) >= 1.3 for c in series)


@pytest.mark.parametrize("colour", COLOURS)
def test_every_colour_mode_draws_and_changes_the_piece(colour: str) -> None:
    scheme = SCHEMES[0]
    spec = DataArtSpec(engine="color_wheel", seed=8, colour=colour)  # type: ignore[arg-type]
    svg = render_art(spec, scheme)
    assert {c.lower() for c in HEX.findall(svg)} <= palette_for(spec, scheme).colors()
    if colour not in ("auto", "duo"):  # auto is duo
        assert svg != render_art(spec.model_copy(update={"colour": "duo"}), scheme)


def test_a_colourful_engine_spans_many_hues() -> None:
    import colorsys

    def hues(svg: str) -> set[int]:
        out = set()
        for c in {c.lower() for c in HEX.findall(svg)}:
            r, g, b = (int(c[i : i + 2], 16) / 255 for i in (1, 3, 5))
            h, _, s = colorsys.rgb_to_hls(r, g, b)
            if s > 0.35:
                out.add(int(h * 12))  # twelve hue buckets around the wheel
        return out

    for scheme in SCHEMES:
        assert len(hues(render_art(DataArtSpec(engine="color_wheel", seed=2), scheme))) >= 6
        assert len(hues(render_art(DataArtSpec(engine="bar_city", seed=2), scheme))) >= 4


def test_a_brand_palette_is_never_mixed_with_house_colours() -> None:
    brand = palettes.brand_scheme(["#112233", "#445566", "#aabbcc"])
    for colour in COLOURS:
        pal = palette_for(DataArtSpec(engine="bar_city", colour=colour), brand)  # type: ignore[arg-type]
        assert pal.mode == "ramp" and pal.second == pal.main
    svg = render_art(DataArtSpec(engine="bar_city", seed=3, colour="turbo"), brand)
    assert {c.lower() for c in HEX.findall(svg)} <= ArtPalette(brand, "ramp").colors()


# -- silhouettes -------------------------------------------------------------------------------------------------------


def test_the_silhouette_menu() -> None:
    wanted = {"robot_face", "brain", "rocket", "magnifier", "tree", "balance", "funnel", "globe", "lightbulb", "heart"}
    assert wanted <= set(masks.MASKS)
    menu = masks.menu()
    assert all(f"`{mask_id}`" in menu for mask_id in masks.MASKS)
    assert masks.get("nope") is masks.MASKS[masks.DEFAULT]


@pytest.mark.parametrize("mask_id", list(masks.MASKS))
def test_a_mask_is_points_inside_the_unit_square(mask_id: str) -> None:
    mask = masks.MASKS[mask_id]
    edge = masks.edge_points(mask, 0.04)
    strokes = [p for stroke in masks.stroke_points(mask, 0.04) for p in stroke]
    fill = masks.fill_points(mask, 120, random.Random(1))
    assert len(edge) >= 40 and len(fill) == 120
    assert all(-1.0 <= x <= 1.0 and -1.0 <= y <= 1.0 for x, y in [*edge, *strokes, *fill])
    assert all(masks.inside(mask, x, y) for x, y in fill)
    assert all(-1.0 <= x <= 1.0 and -1.0 <= y <= 1.0 and r > 0 for x, y, r in mask.hot)
    assert masks.fill_points(mask, 30, random.Random(4)) == masks.fill_points(mask, 30, random.Random(4))


@pytest.mark.parametrize("mask_id", list(masks.MASKS))
def test_a_constellation_keeps_its_silhouette_inside_the_crop_band(mask_id: str) -> None:
    top, bottom = band(1600, 900)
    for focus in (0.0, 0.5, 1.0):
        spec = DataArtSpec(engine="constellation", shape=mask_id, seed=3, focus=focus, energy=0.0)  # type: ignore[arg-type]
        svg = render_art(spec, SCHEMES[0])
        assert not NOT_MARKS.search(svg)
        # the rim points (the only r >= 2.2 circles drawn with the rim's glow) all sit on the canvas
        cx = 1600 * (0.3 + 0.4 * focus)
        scale = (bottom - top) / 2 * 0.96
        for x, y in masks.edge_points(masks.MASKS[mask_id], 0.05):
            assert 0 <= cx + x * scale <= 1600 and top - 1 <= 450 + y * scale <= bottom + 1


def test_each_shape_draws_its_own_constellation() -> None:
    scheme = SCHEMES[0]
    pieces = {m: render_art(DataArtSpec(engine="constellation", shape=m, seed=5), scheme) for m in masks.MASKS}  # type: ignore[arg-type]
    assert len(set(pieces.values())) == len(masks.MASKS)
    # a shape means nothing to the other engines
    assert render_art(DataArtSpec(engine="bar_city", shape="brain", seed=5), scheme) == render_art(
        DataArtSpec(engine="bar_city", seed=5), scheme
    )


def test_a_concept_names_its_silhouette() -> None:
    assert masks.for_text("Sparkles gather into the face of a friendly machine") == "robot_face"
    assert masks.for_text("Points trace a rocket climbing off the chart") == "rocket"
    assert masks.for_text("A pair of scales made of dots: the trade-off") == "balance"
    assert masks.for_text("Streams settle into something new") == "lightbulb"
    assert set(masks.for_text(m.label) for m in masks.MASKS.values()) <= set(masks.MASKS)


# -- variants ----------------------------------------------------------------------------------------------------------


def test_variants_keep_the_idea_and_change_the_look() -> None:
    spec = DataArtSpec(engine="constellation", shape="brain", seed=21, focus=0.3, inputs=4)
    takes = variants(spec, 3)
    assert takes[0] == spec and len(takes) == 3
    assert all(t.engine == "constellation" and t.shape == "brain" and t.inputs == 4 for t in takes)
    assert len({t.seed for t in takes}) == 3
    assert takes[1].focus == 0.7 and takes[2].colour == "turbo"
    assert variants(spec, 3) == takes  # no randomness: the same spec gives the same takes
    assert variants(spec, 1) == [spec]
    pictures = {render_art(t, SCHEMES[0]) for t in takes}
    assert len(pictures) == 3
    assert variants(spec.model_copy(update={"colour": "turbo"}), 3)[2].colour == "duo"


# -- tuning ------------------------------------------------------------------------------------------------------------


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


def test_a_fix_about_colour_moves_the_colour_dial() -> None:
    from inferno_ghostwriter.images.art import tune

    current = DataArtSpec(engine="bar_city").model_dump()
    assert tune.dial_changes("It is nearly monochrome; make it more colourful.", current)["colour"] == "turbo"
    assert tune.dial_changes("Too colourful, it fights the title.", current)["colour"] == "ramp"
    assert "colour" not in tune.dial_changes("Too busy.", current)
    loud = DataArtSpec(engine="bar_city", colour="turbo").model_dump()
    assert "colour" not in tune.dial_changes("Make it more colourful.", loud)
    changes = tune.dial_changes("Too many colours.", loud)
    assert tune.enforce(DataArtSpec(engine="bar_city", colour="turbo"), changes, loud).colour == "ramp"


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
    assert art_alt(concept) == "Data art: many sources become one table."
    assert art_alt(concept, "Glowing threads converging into a grid.").endswith("It reads as glowing threads converging into a grid.")
