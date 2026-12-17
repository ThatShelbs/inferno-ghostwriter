"""Chart recipes: every recipe builds plain Vega-Lite that renders at the canvas size in every scheme and shape, the
precomputed geometry is right (waterfall steps, waffle squares), and the fill round-trips through ``usermeta``."""

from __future__ import annotations

import io
import itertools
import json

import pytest
from PIL import Image

from inferno_ghostwriter import prompts
from inferno_ghostwriter.db import ProjectImage
from inferno_ghostwriter.demo import _structured_payload
from inferno_ghostwriter.images.aspect import ASPECTS
from inferno_ghostwriter.images.base import ImageProviderError
from inferno_ghostwriter.images.charts import (
    RECIPES,
    ChartRecipe,
    ChartRecipeDesign,
    build,
    canvas_of,
    menu,
    problems,
    rebuild,
    recipe_line,
    recipe_of,
    waffle_counts,
    waterfall_steps,
)
from inferno_ghostwriter.images.charts.samples import SAMPLES, sample
from inferno_ghostwriter.images.palettes import from_id
from inferno_ghostwriter.images.render import ILLUSTRATIVE, mark_illustrative, prepare_vega_spec, vega_to_png
from inferno_ghostwriter.kit.build import chart_data

SCHEMES = ["inferno:white", "viridis:near_black", "magma:paper"]


def _scheme(scheme_id: str):  # type: ignore[no-untyped-def]
    scheme = from_id(scheme_id)
    assert scheme is not None
    return scheme


def _render(spec: dict, scheme_id: str, illustrative: bool = True) -> tuple[bytes, int, int]:
    return vega_to_png(spec, scheme=_scheme(scheme_id), illustrative=illustrative)


def _layer(spec: dict, name: str) -> list[dict]:
    """The inline rows of the first layer that carries the field ``name``."""
    for layer in spec.get("layer", []):
        values = (layer.get("data") or {}).get("values") or []
        if values and name in values[0]:
            return values
    raise AssertionError(f"no layer with {name}")


def test_every_recipe_has_a_sample_and_a_menu_line() -> None:
    assert set(SAMPLES) == set(RECIPES)
    lines = menu().splitlines()
    assert len(lines) == len(RECIPES) == 12
    assert all(f"`{rid}`" in menu() for rid in RECIPES)
    assert "Data shape:" in recipe_line("waterfall")


@pytest.mark.parametrize("recipe_id", list(RECIPES))
@pytest.mark.parametrize("scheme_id", SCHEMES)
def test_every_recipe_renders_in_every_scheme(recipe_id: str, scheme_id: str) -> None:
    fill = sample(recipe_id)
    spec = build(fill, _scheme(scheme_id))
    json.dumps(spec)  # plain JSON, storable as the image's spec
    assert spec["usermeta"]["recipe"]["recipe"] == recipe_id
    assert spec["background"] == _scheme(scheme_id).bg
    png, width, height = _render(spec, scheme_id)
    assert abs(width - 1600) <= 4 and abs(height - 900) <= 4
    with Image.open(io.BytesIO(png)) as img:
        assert len(img.convert("RGB").getcolors(1 << 16) or []) > 8  # something was drawn


@pytest.mark.parametrize("recipe_id", list(RECIPES))
def test_every_recipe_fits_every_canvas(recipe_id: str) -> None:
    fill = sample(recipe_id)
    for i, (aspect, (width, height)) in enumerate(ASPECTS.items()):
        scheme_id = SCHEMES[i % len(SCHEMES)]
        spec = build(fill, _scheme(scheme_id), width, height)
        _, w, h = _render(spec, scheme_id)
        assert abs(w - width) <= 4 and abs(h - height) <= 4, (aspect, w, h)


def test_rows_keep_the_original_columns_first() -> None:
    for recipe_id in RECIPES:
        spec = build(sample(recipe_id), _scheme("inferno:white"))
        rows = spec["data"]["values"]
        assert rows, recipe_id
        assert list(rows[0])[:4] == ["label", "series", "value", "note"], recipe_id


def test_illustrative_label_is_in_the_chart_once() -> None:
    spec = build(sample("ranked_bar"), _scheme("inferno:white"))
    assert ILLUSTRATIVE in spec["title"]["subtitle"]
    again = mark_illustrative(prepare_vega_spec(spec))
    assert again["title"]["subtitle"].count(ILLUSTRATIVE) == 1
    real = build(sample("ranked_bar").model_copy(update={"data_is_illustrative": False}), _scheme("inferno:white"))
    assert ILLUSTRATIVE not in real["title"].get("subtitle", [])


def test_waterfall_ends_at_start_plus_steps_and_connectors_line_up() -> None:
    fill = sample("waterfall")
    steps = waterfall_steps(fill)
    deltas = [s for s in steps if s["kind"] != "total"]
    assert steps[-1]["end"] == pytest.approx(steps[0]["end"] + sum(d["value"] for d in deltas))
    assert steps[-1]["start"] == 0 and steps[0]["start"] == 0
    for a, b in itertools.pairwise(steps):
        assert b["kind"] == "total" or b["start"] == pytest.approx(a["end"])
    spec = build(fill, _scheme("inferno:white"))
    rows = {r["label"]: r for r in spec["data"]["values"]}
    connectors = _layer(spec, "level")
    assert len(connectors) == len(steps) - 1
    for c in connectors:
        assert c["level"] == pytest.approx(rows[c["label"]]["end"])
        nxt = rows[c["next"]]
        assert c["level"] == pytest.approx(nxt["end"] if nxt["kind"] == "total" else nxt["start"])


def test_waterfall_total_is_drawn_at_the_running_sum() -> None:
    fill = ChartRecipe.model_validate(
        {
            "recipe": "waterfall",
            "data": [
                {"label": "Start", "value": 10, "series": "total"},
                {"label": "Up", "value": 5},
                {"label": "Down", "value": -3},
                {"label": "End", "value": 99, "series": "total"},  # a wrong total never shows a wrong bar
            ],
            "data_is_illustrative": True,
            "alt": "a",
        }
    )
    assert waterfall_steps(fill)[-1]["end"] == 12


@pytest.mark.parametrize("values", [[58, 17, 14, 7, 4], [1, 1, 1], [33.3, 33.3, 33.4], [0.2, 99.8], [5, 0, 5]])
def test_waffle_counts_sum_to_100(values: list[float]) -> None:
    counts = waffle_counts(values)
    assert sum(counts) == 100
    total = sum(values)
    for v, c in zip(values, counts, strict=True):
        assert abs(c - v / total * 100) < 1


def test_waffle_draws_exactly_100_squares_matching_the_shares() -> None:
    fill = sample("waffle")
    spec = build(fill, _scheme("viridis:white"))
    cells = _layer(spec, "col")
    assert len(cells) == 100
    assert len({(c["col"], c["row"]) for c in cells}) == 100
    shares = {r["label"]: r["share"] for r in spec["data"]["values"]}
    assert sum(shares.values()) == 100
    for label, share in shares.items():
        assert sum(1 for c in cells if c["label"] == label) == share


def test_stacked_shares_and_segments_add_up() -> None:
    spec = build(sample("stacked_100"), _scheme("inferno:white"))
    by_label: dict[str, list[dict]] = {}
    for row in spec["data"]["values"]:
        by_label.setdefault(row["label"], []).append(row)
    for rows in by_label.values():
        assert sum(r["share"] for r in rows) == pytest.approx(100)
        assert rows[-1]["end"] == pytest.approx(100)


def test_highlight_gets_the_strong_color() -> None:
    sch = _scheme("inferno:white")
    spec = build(sample("ranked_bar"), sch)
    colors = {r["label"]: r["color"] for r in spec["data"]["values"]}
    strong = colors["Self-hosted 8B"]
    assert all(c != strong for label, c in colors.items() if label != "Self-hosted 8B")


def test_usermeta_round_trips_and_rebuilds() -> None:
    fill = sample("dumbbell")
    spec = build(fill, _scheme("inferno:white"), 1200, 1200)
    assert recipe_of(spec) == fill
    assert recipe_of(json.dumps(spec)) == fill
    assert canvas_of(spec) == (1200, 1200)
    same = rebuild(json.dumps(spec), _scheme("inferno:white"))
    assert same == spec
    recolored = rebuild(spec, _scheme("viridis:white"))
    assert recolored is not None and json.dumps(recolored) != json.dumps(spec)
    assert recolored["background"] == _scheme("viridis:white").bg
    assert recipe_of(recolored) == fill
    reshaped = rebuild(spec, _scheme("inferno:white"), 1600, 900)
    assert reshaped is not None
    _, w, h = _render(reshaped, "inferno:white")
    assert (w, h) == (1600, 900)


def test_freehand_charts_are_not_recipes() -> None:
    freehand = {"mark": "bar", "data": {"values": [{"a": 1}]}, "encoding": {}}
    assert recipe_of(freehand) is None
    assert recipe_of("not json") is None
    assert recipe_of({"usermeta": {"recipe": {"recipe": "pie"}}}) is None
    assert rebuild(freehand, _scheme("inferno:white")) is None


def test_fills_that_do_not_fit_their_recipe_are_refused_with_reasons() -> None:
    fill = ChartRecipe.model_validate(
        {"recipe": "slope", "data": [{"label": "A", "value": 1, "series": "2023"}], "data_is_illustrative": True, "alt": "a"}
    )
    assert problems(fill)
    with pytest.raises(ImageProviderError, match="two series"):
        build(fill, _scheme("inferno:white"))
    for recipe_id in RECIPES:
        assert problems(sample(recipe_id)) == [], recipe_id


def test_kit_reads_recipe_rows_for_its_csv() -> None:
    spec = build(sample("slope"), _scheme("inferno:white"))
    image = ProjectImage(project_id=1, slot_id="img2", kind="chart", spec=json.dumps(spec), status="ready", caption="C")
    (chart,) = chart_data([image])
    assert chart.columns[:4] == ["label", "series", "value", "note"]
    assert {(r["label"], r["series"], r["value"]) for r in chart.rows} >= {("Writing SQL", "2023", 34), ("Writing SQL", "2025", 9)}


def test_demo_payload_fills_the_recipe_the_prompt_asks_for() -> None:
    payload = _structured_payload("ChartRecipeDesign", "Fill the `waffle` chart for this spot of the post.")
    assert ChartRecipeDesign.model_validate(payload).chart.recipe == "waffle"
    assert ChartRecipeDesign.model_validate(_structured_payload("ChartRecipeDesign", "")).chart.recipe == "ranked_bar"


def test_prompt_renders_with_its_placeholders() -> None:
    text = prompts.render(
        "image_chart_recipe",
        recipe="bullet",
        title="T",
        purpose="P",
        idea="I",
        detail="D",
        recipe_line=recipe_line("bullet"),
        context="C",
    )
    assert "Fill the `bullet` chart" in text
    assert _structured_payload("ChartRecipeDesign", text)["chart"]["recipe"] == "bullet"
