from __future__ import annotations

import copy
import functools
import io
import itertools
from typing import Any

import pytest
from PIL import Image
from pydantic import ValidationError

from inferno_ghostwriter.images.briefs import RELATIONS
from inferno_ghostwriter.images.diagrams import (
    TEMPLATES,
    Colors,
    layout_diagram,
    layout_name,
    menu,
    parse_diagram,
    render_diagram,
    render_diagram_png,
    variants,
)
from inferno_ghostwriter.images.diagrams.board import MIN_TEXT, TAKEAWAY_H
from inferno_ghostwriter.images.diagrams.samples import EXTRAS, SAMPLES
from inferno_ghostwriter.images.palettes import RAMPS, _lab, colors_in, from_id, mix, scheme

SCHEMES = ["inferno:light_gray", "viridis:white", "magma:near_black"]
LONG = "An unreasonably long label that someone pasted from a slide deck about governance and lineage"


def _long(template_id: str) -> dict[str, Any]:
    """The sample with every label (and the first note) made far too long."""
    data = copy.deepcopy(SAMPLES[template_id])
    lists = (
        "items",
        "options",
        "steps",
        "layers",
        "spokes",
        "quadrants",
        "events",
        "sets",
        "points",
        "stages",
        "rows",
        "branches",
        "lanes",
        "parts",
        "nodes",
        "flows",
        "zones",
        "actors",
        "messages",
        "links",
    )
    for key in lists:
        for i, item in enumerate(data.get(key, [])):
            if isinstance(item, str):  # a table's options, a swimlane's lanes
                data[key][i] = LONG
                continue
            item["label"] = LONG
            if i == 0 and "note" in item:
                item["note"] = LONG + " and then some more words " * 3
            for child in item.get("children", []) + item.get("components", []):
                child["label"] = LONG
            if "cells" in item:
                item["cells"] = [LONG if c.lower() not in ("yes", "no") else c for c in item["cells"]]
    for side in ("before", "after"):
        if side in data:
            data[side]["title"] = LONG
            for point in data[side]["points"]:
                point["label"] = LONG
    for key in ("hub", "overlap", "center", "question", "change"):
        if key in data:
            data[key] = LONG
    if "edge_labels" in data:
        data["edge_labels"] = [LONG for _ in data["edge_labels"]]
    if "flows" in data:  # a sankey's flows name their nodes: keep every long name unique and the flows pointing at them
        names = {node["label"]: f"{LONG} {i + 1}" for i, node in enumerate(SAMPLES[template_id]["nodes"])}
        for node, original in zip(data["nodes"], SAMPLES[template_id]["nodes"], strict=True):
            node["label"] = names[original["label"]]
        for flow in data["flows"]:
            flow["source"], flow["target"] = names[flow["source"]], names[flow["target"]]
    for key in ("whole",):
        if key in data:
            data[key] = LONG
    data["takeaway"] = LONG + " " + LONG
    return data


def test_the_catalog_has_every_template_with_a_sample_and_a_use_when() -> None:
    assert set(TEMPLATES) == {
        "nested_rings",
        "radial_bars",
        "winner_card",
        "pipeline",
        "layer_stack",
        "hub_spoke",
        "matrix_2x2",
        "timeline",
        "venn",
        "decision_tree",
        "before_after",
        "cycle",
        "comparison_table",
        "funnel",
        "swimlane",
        "treemap",
        "subset",
        "sankey",
        "architecture",
        "flowchart",
        "sequence_diagram",
    }
    assert set(SAMPLES) == set(TEMPLATES)
    for t in TEMPLATES.values():
        assert t.width == 1400 and 500 <= t.height <= 1400 and t.use_when
        assert f"`{t.id}`" in menu()
        # Every template says which relations it shows, in the vocabulary the briefs use.
        assert t.fits and set(t.fits) <= set(RELATIONS)
    assert {s["template"] for s in EXTRAS.values()} <= set(TEMPLATES)


@pytest.mark.parametrize("scheme_id", SCHEMES)
@pytest.mark.parametrize("template_id", sorted(TEMPLATES))
def test_every_template_renders_at_its_size(template_id: str, scheme_id: str) -> None:
    sch = from_id(scheme_id)
    assert sch is not None
    png, width, height = render_diagram_png(SAMPLES[template_id], sch, "@author")
    with Image.open(io.BytesIO(png)) as img:
        template = TEMPLATES[template_id]
        tw, th = template.width, template.height_for(parse_diagram(SAMPLES[template_id]))
        grown = TAKEAWAY_H if SAMPLES[template_id].get("takeaway") else 0
        assert img.size == (width, height) == (tw, th + grown)
    svg = render_diagram(SAMPLES[template_id], sch, "@author")
    assert svg.startswith("<svg") and "@author" in svg


@pytest.mark.parametrize("long", [False, True])
@pytest.mark.parametrize("template_id", sorted(TEMPLATES))
def test_text_stays_inside_its_box_and_on_the_canvas(template_id: str, long: bool) -> None:
    board = layout_diagram(_long(template_id) if long else SAMPLES[template_id], scheme("inferno", "light_gray"), "@author")
    board.svg()
    assert board.placed
    for p in board.placed:
        x, y, w, h = p.box
        assert p.fitted.width <= w + 1 and p.fitted.height <= h + 1, (template_id, p.text, p.box, p.fitted.width, p.fitted.height)
        assert p.fitted.size >= MIN_TEXT
        cx, cy = x + w / 2, y + h / 2
        if p.rotate:  # a quarter turn swaps the box's sides about its center
            w, h = h, w
        assert cx - w / 2 >= -1 and cx + w / 2 <= board.width + 1, (template_id, p.text, p.box)
        assert cy - h / 2 >= -1 and cy + h / 2 <= board.height + 1, (template_id, p.text, p.box)


@pytest.mark.parametrize("template_id", sorted(TEMPLATES))
def test_long_labels_wrap_or_shrink_instead_of_overflowing(template_id: str) -> None:
    board = layout_diagram(_long(template_id), scheme("viridis", "white"))
    board.svg()
    long_ones = [p for p in board.placed if LONG.split()[0] in p.text]
    assert long_ones
    for p in long_ones:
        assert len(p.fitted.lines) > 1 or p.fitted.size < p.style.max_size or p.fitted.lines[-1].endswith("…")


@pytest.mark.parametrize("scheme_id", SCHEMES)
@pytest.mark.parametrize("template_id", sorted(TEMPLATES))
def test_only_scheme_colors_are_used(template_id: str, scheme_id: str) -> None:
    sch = from_id(scheme_id)
    assert sch is not None
    _colors_ok(render_diagram(SAMPLES[template_id], sch), scheme_id, template_id)


# The six templates added for the relations the first nine could not show, with the fills at their limits
# (``EXTRAS``: the fewest and the most items each holds, and the list layouts).
NEW = ("decision_tree", "before_after", "cycle", "comparison_table", "funnel", "swimlane", "architecture", "flowchart", "sequence_diagram")
VALUES = ("treemap", "subset", "sankey")
LIMITS = {
    "decision_tree": ("decision_tree__flat", "decision_tree__full"),
    "before_after": ("before_after", "before_after__five"),
    "cycle": ("cycle__three", "cycle__six"),
    "comparison_table": ("comparison_table__two", "comparison_table__full"),
    "funnel": ("funnel", "funnel__plain"),
    "swimlane": ("swimlane__two", "swimlane__four"),
    "treemap": ("treemap__three", "treemap__ten"),
    "subset": ("subset__three", "subset__six"),
    "sankey": ("sankey__two", "sankey__full"),
    "pipeline": ("pipeline__list", "pipeline__eight"),
    "timeline": ("timeline__list", "timeline__eight"),
    "architecture": ("architecture__two", "architecture__full"),
    "flowchart": ("flowchart__three", "flowchart__full"),
    "sequence_diagram": ("sequence_diagram__two", "sequence_diagram__full"),
}
# Fills that give items icons, one per template that draws them.
ICON_FILLS = sorted(name for name in EXTRAS if "icons" in name)


def _fill(name: str) -> dict[str, Any]:
    return EXTRAS[name] if name in EXTRAS else SAMPLES[name]


@functools.cache
def _family(scheme_id: str) -> list[tuple[float, float, float]]:
    """Every color a diagram may use in a scheme: the ramp, the surface, the ink and the card, and their mixes."""
    sch = from_id(scheme_id)
    assert sch is not None
    card = Colors(sch).card  # the surface lifted toward white: cards and tints sit on it
    anchors = [*sch.ramp, sch.bg, sch.ink, card, "#ffffff", "#000000", "#14101f"]
    steps = [i / 20 for i in range(21)]
    family = {mix(a, b, t) for a in anchors for b in ("#ffffff", "#000000", sch.bg, sch.ink, card, "#14101f") for t in steps}
    family |= {sch.at(i / 40) for i in range(41)}
    family |= {mix(sch.at(i / 40), b, t) for i in range(41) for b in ("#ffffff", "#000000", sch.bg, sch.ink, card) for t in steps}
    return [_lab(f) for f in family]


def _colors_ok(svg: str, scheme_id: str, what: str) -> None:
    labs = _family(scheme_id)
    for color in colors_in(svg):
        lab = _lab(color)
        nearest = min(sum((p - q) ** 2 for p, q in zip(lab, f, strict=True)) for f in labs) ** 0.5
        assert nearest < 3, (what, scheme_id, color)


@pytest.mark.parametrize("name", sorted({n for pair in LIMITS.values() for n in pair}))
def test_templates_hold_their_smallest_and_largest_fills(name: str) -> None:
    fill = _fill(name)
    template = TEMPLATES[fill["template"]]
    for scheme_id in ("inferno:light_gray", "magma:near_black"):
        sch = from_id(scheme_id)
        assert sch is not None
        board = layout_diagram(fill, sch, "@author")
        svg = board.svg()
        # Nothing is cut, shrunk below the smallest readable size or pushed off the canvas, and every color is the scheme's.
        for p in board.placed:
            x, y, w, h = p.box
            assert p.fitted.width <= w + 1 and p.fitted.height <= h + 1, (name, p.text)
            assert p.fitted.size >= MIN_TEXT and not p.fitted.lines[-1].endswith("…"), (name, p.text)
            assert x >= -1 and x + w <= board.width + 1 and y >= -1 and y + h <= board.height + 1, (name, p.text)
        _colors_ok(svg, scheme_id, name)
    png, width, height = render_diagram_png(fill, scheme("viridis", "white"))
    grown = TAKEAWAY_H if fill.get("takeaway") else 0
    assert (width, height) == (1400, template.height_for(parse_diagram(fill)) + grown) and 400 <= height <= 1500
    assert png.startswith(b"\x89PNG")


def test_the_limits_cover_each_new_template_at_its_minimum_and_maximum() -> None:
    sizes = {
        "decision_tree": lambda d: sum(max(1, len(b.get("children", []))) for b in d["branches"]),
        "before_after": lambda d: len(d["after"]["points"]),
        "cycle": lambda d: len(d["steps"]),
        "comparison_table": lambda d: len(d["options"]) * 10 + len(d["rows"]),
        "funnel": lambda d: len(d["stages"]),
        "swimlane": lambda d: len(d["lanes"]),
        "treemap": lambda d: len(d["parts"]),
        "subset": lambda d: len(d["steps"]),
        "sankey": lambda d: len(d["flows"]) * 100 + len(d["nodes"]),
        "architecture": lambda d: len(d["zones"]) * 10 + len(d["links"]),
        "flowchart": lambda d: len(d["nodes"]),
        "sequence_diagram": lambda d: len(d["actors"]) * 10 + len(d["messages"]),
    }
    expected = {
        "decision_tree": (3, 6),
        "before_after": (3, 5),
        "cycle": (3, 6),
        "comparison_table": (22, 46),
        "funnel": (4, 6),
        "swimlane": (2, 4),
        "treemap": (3, 10),
        "subset": (3, 6),
        "sankey": (203, 1212),
        "architecture": (21, 50),
        "flowchart": (3, 10),
        "sequence_diagram": (23, 60),
    }
    for template_id in (*NEW, *VALUES):
        small, large = (sizes[template_id](_fill(n)) for n in LIMITS[template_id])
        assert (small, large) == expected[template_id], template_id


def test_a_content_sized_board_grows_with_its_rows() -> None:
    table = TEMPLATES["comparison_table"]
    assert table.height_for(parse_diagram(EXTRAS["comparison_table__full"])) > table.height_for(
        parse_diagram(EXTRAS["comparison_table__two"])
    )
    lanes = TEMPLATES["swimlane"]
    assert lanes.height_for(parse_diagram(EXTRAS["swimlane__four"])) > lanes.height_for(parse_diagram(EXTRAS["swimlane__two"]))
    tree = TEMPLATES["decision_tree"]
    assert tree.height_for(parse_diagram(EXTRAS["decision_tree__full"])) > tree.height_for(parse_diagram(EXTRAS["decision_tree__flat"]))
    titled = {**EXTRAS["comparison_table__two"], "title": "Batch or streaming"}
    assert table.height_for(parse_diagram(titled)) > table.height_for(parse_diagram(EXTRAS["comparison_table__two"]))


def test_a_long_pipeline_or_timeline_becomes_a_list() -> None:
    row, listed = parse_diagram(SAMPLES["pipeline"]), parse_diagram(EXTRAS["pipeline__list"])
    assert layout_name(row) == "Pipeline, in a row" and layout_name(listed) == "Pipeline, as a list"
    # Eight steps do not fit one row: the list is the only layout, whatever the fill asked for.
    eight = parse_diagram({**EXTRAS["pipeline__eight"], "layout": "row"})
    assert layout_name(eight) == "Pipeline, as a list" and variants(eight) == []
    assert TEMPLATES["pipeline"].height_for(eight) > TEMPLATES["pipeline"].height_for(row)
    assert layout_name(parse_diagram(EXTRAS["timeline__eight"])) == "Timeline, as a list"
    board = layout_diagram(EXTRAS["pipeline__eight"], scheme())
    board.svg()
    assert {str(i) for i in range(1, 9)} <= {p.text for p in board.placed}


def test_variants_are_other_layouts_of_the_same_fill() -> None:
    row = parse_diagram(SAMPLES["pipeline"])
    (listed,) = variants(row)
    assert listed.template == "pipeline" and listed.layout == "list" and listed.steps == row.steps  # type: ignore[union-attr]
    assert variants(listed)[0].layout == "row"  # type: ignore[union-attr]
    (dated,) = variants(SAMPLES["timeline"])
    assert dated.layout == "list"  # type: ignore[union-attr]
    # A funnel with numbers can also be radial bars; one without numbers has only the funnel.
    (bars,) = variants(SAMPLES["funnel"])
    assert bars.template == "radial_bars" and [i.label for i in bars.items] == [s["label"] for s in SAMPLES["funnel"]["stages"]]  # type: ignore[union-attr]
    assert variants(EXTRAS["funnel__plain"]) == []
    # A stack and rings show the same hierarchy with the order flipped (the foundation is the outer ring).
    stack = parse_diagram({**SAMPLES["layer_stack"], "highlight": 0})
    (rings,) = variants(stack)
    assert rings.template == "nested_rings" and rings.items[0] == stack.layers[-1]  # type: ignore[union-attr]
    assert rings.highlight == len(stack.layers) - 1  # type: ignore[union-attr]
    assert variants(rings)[0].layers == stack.layers  # type: ignore[union-attr]
    for template_id in (
        "cycle",
        "decision_tree",
        "before_after",
        "comparison_table",
        "swimlane",
        "venn",
        "matrix_2x2",
        "architecture",
        "sequence_diagram",
        "sankey",
    ):
        assert variants(SAMPLES[template_id]) == []
    for spec in (listed, bars, rings):
        assert render_diagram(spec, scheme()).startswith("<svg")


def test_new_specs_refuse_fills_outside_their_limits() -> None:
    for name, key, count in (("cycle", "steps", 7), ("funnel", "stages", 2), ("swimlane", "lanes", 5), ("comparison_table", "rows", 7)):
        bad = copy.deepcopy(SAMPLES[name])
        bad[key] = (bad[key] * 4)[:count]
        with pytest.raises(ValidationError):
            parse_diagram(bad)
    with pytest.raises(ValidationError):
        parse_diagram({**SAMPLES["decision_tree"], "branches": SAMPLES["decision_tree"]["branches"][:1]})


def test_yes_and_no_cells_become_badges_and_a_swimlane_step_stays_in_its_lane() -> None:
    board = layout_diagram(SAMPLES["comparison_table"], scheme())
    board.svg()
    words = {p.text.lower() for p in board.placed}
    assert "yes" not in words and "no" not in words
    lanes = layout_diagram({**EXTRAS["swimlane__two"], "steps": [{"label": "Ask", "lane": 9}] * 3}, scheme())
    assert lanes.svg().startswith("<svg")  # a lane index past the last lane lands in the last lane, not off the board


def test_other_ramps_change_the_colors() -> None:
    inferno = colors_in(render_diagram(SAMPLES["pipeline"], scheme("inferno", "white")))
    viridis = colors_in(render_diagram(SAMPLES["pipeline"], scheme("viridis", "white")))
    assert set(RAMPS["viridis"]) & viridis and not set(RAMPS["viridis"][3:8]) & inferno


def test_specs_validate_and_bad_ones_are_refused() -> None:
    spec = parse_diagram(SAMPLES["venn"])
    assert spec.template == "venn"
    assert parse_diagram('{"template": "pipeline", "steps": [{"label": "a"}, {"label": "b"}, {"label": "c"}]}').template == "pipeline"
    with pytest.raises(ValidationError):
        parse_diagram({"template": "pipeline", "steps": [{"label": "only one"}]})
    with pytest.raises(ValidationError):
        parse_diagram({"template": "spiral", "items": []})


def test_an_out_of_range_highlight_is_ignored_and_a_title_moves_the_body_down() -> None:
    data = {**SAMPLES["timeline"], "highlight": 42, "title": "Ten years of deep learning"}
    board = layout_diagram(data, scheme())
    board.svg()
    title = next(p for p in board.placed if p.text == "Ten years of deep learning")
    others = [p for p in board.placed if p is not title and p.text != "@author"]
    assert all(p.box[1] > title.box[1] + title.box[3] for p in others)


def test_a_takeaway_grows_the_board_and_sits_under_the_drawing() -> None:
    plain = {k: v for k, v in SAMPLES["pipeline"].items() if k not in ("takeaway", "edge_labels")}
    board = layout_diagram(plain, scheme())
    board.svg()
    assert board.height == TEMPLATES["pipeline"].height
    rich = layout_diagram(SAMPLES["pipeline"], scheme(), "@author")
    rich.svg()
    assert rich.height == TEMPLATES["pipeline"].height + TAKEAWAY_H
    take = next(p for p in rich.placed if p.text == SAMPLES["pipeline"]["takeaway"])
    body = [p for p in rich.placed if p is not take and p.text != "@author"]
    assert all(p.box[1] + p.box[3] <= take.box[1] for p in body)
    credit = next(p for p in rich.placed if p.text == "@author")
    assert credit.box[1] >= take.box[1] + take.box[3]
    assert all(label in {p.text for p in rich.placed} for label in SAMPLES["pipeline"]["edge_labels"])


def test_edge_labels_sit_on_hub_spokes() -> None:
    board = layout_diagram(SAMPLES["hub_spoke"], scheme())
    board.svg()
    assert {p.text for p in board.placed} >= set(SAMPLES["hub_spoke"]["edge_labels"])


def test_the_menu_says_what_each_template_looks_like() -> None:
    assert all(t.looks for t in TEMPLATES.values())
    assert menu().count("Looks like:") == len(TEMPLATES) == menu().count("Shows:")


def test_the_judge_gets_kind_specific_criteria() -> None:
    from inferno_ghostwriter.images.judge import criteria_for

    text = criteria_for(["diagram", "diagram", "data_art", "receipt"])
    assert "Diagrams:" in text and "Data art:" in text and text.count("Diagrams:") == 1
    assert "takeaway" in text and "thumbnail" in text
    # A diagram is judged first on whether it is the right structure and teaches a skim reader on its own.
    assert "right structure" in text and "skim reader" in text
    assert criteria_for(["receipt"]) == "" and criteria_for([]) == ""


# -- the value diagrams: treemap, subset, sankey ---------------------------------------------------------------------


def test_treemap_cells_tile_the_box_with_areas_proportional_to_values() -> None:
    from inferno_ghostwriter.images.diagrams.values import treemap_cells

    box = (40.0, 100.0, 1200.0, 560.0)
    for values in ([18400, 11200, 7600, 5300, 2100, 1400, 800], [5, 1, 3], [120, 64, 48, 40, 30, 22, 16, 12, 5, 3], [1, 1, 1, 1]):
        cells = treemap_cells(values, box)
        total, area = sum(values), box[2] * box[3]
        assert abs(sum(w * h for _, _, w, h in cells) - area) < area * 1e-6
        for value, (x, y, w, h) in zip(values, cells, strict=True):
            assert abs(w * h / area - value / total) <= 0.02 * value / total
            assert x >= box[0] - 1e-6 and y >= box[1] - 1e-6 and x + w <= box[0] + box[2] + 1e-6 and y + h <= box[1] + box[3] + 1e-6
        for i, a in enumerate(cells):  # no two cells overlap
            for z in cells[i + 1 :]:
                overlap_w = min(a[0] + a[2], z[0] + z[2]) - max(a[0], z[0])
                overlap_h = min(a[1] + a[3], z[1] + z[3]) - max(a[1], z[1])
                assert overlap_w <= 1e-6 or overlap_h <= 1e-6
    # The biggest part gets the biggest cell whatever order the parts came in, and squarified cells stay near square.
    cells = treemap_cells([2100, 18400, 800], box)
    assert max(range(3), key=lambda i: cells[i][2] * cells[i][3]) == 1


def test_subset_steps_are_nested_and_never_grow() -> None:
    from inferno_ghostwriter.images.diagrams.values import kept_values, subset_cuts, subset_sides

    assert kept_values([10000, 9200, 9500, 2100]) == [10000, 9200, 9200, 2100]  # a step cannot outgrow the one before
    sides = subset_sides([10000, 9200, 7900, 2100, 1960], 600)
    assert sides[0] == 600 and all(a > b for a, b in itertools.pairwise(sides))
    for value, side in zip([10000, 9200, 7900, 2100], sides, strict=False):  # area true to the value while it can be
        assert abs((side / 600) ** 2 - value / 10000) < 0.01
    # A million narrowing to forty still shows every square, each inside the last.
    tiny = subset_sides([1_000_000, 42_000, 9100, 2300, 310, 40], 600)
    assert all(a - b >= 12 - 1e-9 for a, b in itertools.pairwise(tiny)) and tiny[-1] >= 12
    assert subset_cuts([100, 40, 30]) == [None, 0.4, 0.75]
    board = layout_diagram({**SAMPLES["subset"], "highlight": None}, scheme())
    board.svg()
    texts = {p.text for p in board.placed}
    assert "27% of the step before" in texts and "20% of the start" in texts and "5,800 rows cut" in texts


def test_sankey_bands_are_as_wide_as_their_values_and_nodes_carry_their_throughput() -> None:
    from inferno_ghostwriter.images.diagrams import Sankey
    from inferno_ghostwriter.images.diagrams.values import sankey_layout

    for fill in (SAMPLES["sankey"], EXTRAS["sankey__full"], EXTRAS["sankey__two"]):
        spec = parse_diagram(fill)
        assert isinstance(spec, Sankey)
        lay = sankey_layout(spec, (300.0, 100.0, 800.0, 600.0))
        assert lay.bands and lay.scale > 0
        for band in lay.bands:
            value = spec.flows[band.flow].value
            assert abs(band.width - value * lay.scale) < 1e-6 and abs((band.ty1 - band.ty0) - band.width) < 1e-6
            source, target = lay.bar(band.source), lay.bar(band.target)
            assert target.column == source.column + 1
            assert source.y - 1e-6 <= band.sy0 and band.sy1 <= source.y + source.h + 1e-6  # leaves from inside its bar
            assert target.y - 1e-6 <= band.ty0 and band.ty1 <= target.y + target.h + 1e-6  # and lands inside the other
        for bar in lay.bars:
            out = sum(b.width for b in lay.bands if b.source == bar.node)
            into = sum(b.width for b in lay.bands if b.target == bar.node)
            assert abs(bar.h - max(out, into)) < 1e-6 and abs(bar.h - bar.value * lay.scale) < 1e-6
        for j in range(lay.columns):  # bars in a column never overlap
            col = sorted((b for b in lay.bars if b.column == j), key=lambda b: b.y)
            assert all(a.y + a.h <= z.y + 1e-6 for a, z in itertools.pairwise(col))


def test_a_sankey_drops_flows_it_cannot_draw_instead_of_failing() -> None:
    from inferno_ghostwriter.images.diagrams import Sankey
    from inferno_ghostwriter.images.diagrams.values import sankey_layout

    data = copy.deepcopy(SAMPLES["sankey"])
    data["flows"] += [
        {"source": "Nowhere", "target": "Left", "value": 50},  # no such node
        {"source": "Left", "target": "Search", "value": 50},  # backwards
        {"source": "Social", "target": "Pricing page", "value": 0},  # carries nothing
    ]
    data["flows"][0]["source"] = "  search "  # matched ignoring case and spacing
    skip = copy.deepcopy(SAMPLES["sankey"])
    skip["flows"].append({"source": "Search", "target": "Left", "value": 50})  # skips the middle column
    for fill in (data, skip):
        spec = parse_diagram(fill)
        assert isinstance(spec, Sankey)
        lay = sankey_layout(spec, (300.0, 100.0, 800.0, 600.0))
        assert sorted(b.flow for b in lay.bands) == list(range(9))
        assert render_diagram(fill, scheme()).startswith("<svg")
    # Nodes only in columns 0 and 2 close up into two columns.
    two = {**EXTRAS["sankey__two"], "nodes": [{**n, "column": 2 if n["column"] else 0} for n in EXTRAS["sankey__two"]["nodes"]]}
    spec2 = parse_diagram(two)
    assert isinstance(spec2, Sankey) and sankey_layout(spec2, (300.0, 100.0, 800.0, 600.0)).columns == 2


def test_value_diagrams_have_free_second_layouts() -> None:
    (bars,) = variants(SAMPLES["treemap"])
    assert bars.template == "radial_bars"
    values = [i.value for i in bars.items]  # type: ignore[union-attr]
    assert values == sorted(values, reverse=True) and bars.items[bars.highlight].label == "Agent tool calls"  # type: ignore[union-attr,index]
    assert variants(EXTRAS["treemap__ten"]) == []  # radial bars hold at most seven
    (funnel,) = variants(SAMPLES["subset"])
    assert funnel.template == "funnel" and [s.value for s in funnel.stages] == [s["value"] for s in SAMPLES["subset"]["steps"]]  # type: ignore[union-attr]
    assert layout_name(SAMPLES["sankey"]) == "Sankey"
    for spec in (bars, funnel):
        assert render_diagram(spec, scheme()).startswith("<svg")


def test_value_diagrams_print_units_and_shares() -> None:
    from inferno_ghostwriter.images.diagrams.values import amount, share

    assert amount(48200, "$") == "$48,200" and amount(940, " ms") == "940 ms" and amount(91, "%") == "91%"
    assert share(1, 4) == "25%" and share(4.5, 100) == "4.5%" and share(1, 100000) == "<0.1%" and share(1, 0) == "0%"
    board = layout_diagram(SAMPLES["treemap"], scheme())
    board.svg()
    texts = {p.text for p in board.placed}
    assert "$46,800" in texts and "$18,400" in texts and "39% of the total" in texts
    # A part too small to label inside its cell is numbered and named in the key under the map.
    assert any(t.startswith("Log summaries · $800") for t in texts)


def test_value_specs_refuse_fills_outside_their_limits() -> None:
    for name, key, count in (("treemap", "parts", 2), ("treemap", "parts", 11), ("subset", "steps", 7), ("sankey", "flows", 13)):
        bad = copy.deepcopy(SAMPLES[name])
        bad[key] = (bad[key] * 4)[:count]
        with pytest.raises(ValidationError):
            parse_diagram(bad)
    with pytest.raises(ValidationError):
        parse_diagram({**SAMPLES["sankey"], "nodes": [{"label": "A", "column": 3}] * 3})


@pytest.mark.parametrize("name", ICON_FILLS)
def test_icons_sit_beside_the_words_without_crowding_them(name: str) -> None:
    from inferno_ghostwriter.images.diagrams.board import has_icon

    fill = EXTRAS[name]
    template = TEMPLATES[fill["template"]]
    assert template.id in {"pipeline", "cycle", "hub_spoke", "layer_stack", "swimlane", "before_after", "timeline"}
    plain = layout_diagram(_without_icons(fill), scheme("inferno", "light_gray"), "@author")
    plain_svg = plain.svg()
    board = layout_diagram(fill, scheme("inferno", "light_gray"), "@author")
    svg = board.svg()
    # Every named icon is drawn (one group each), unknown ones are skipped, and no words are cut or shrunk too far.
    named = [i for i in _icons_in(fill) if has_icon(i)]
    assert named and svg.count(" scale(") - plain_svg.count(" scale(") == len(named), name
    for p in board.placed:
        _, _, w, h = p.box
        assert p.fitted.width <= w + 1 and p.fitted.height <= h + 1, (name, p.text)
        assert p.fitted.size >= MIN_TEXT and not p.fitted.lines[-1].endswith("…"), (name, p.text)
    _colors_ok(svg, "inferno:light_gray", name)


def _icons_in(data: Any) -> list[str]:
    if isinstance(data, dict):
        own = [data["icon"]] if data.get("icon") else []
        return own + [i for v in data.values() for i in _icons_in(v)]
    if isinstance(data, list):
        return [i for v in data for i in _icons_in(v)]
    return []


def _without_icons(data: Any) -> Any:
    if isinstance(data, dict):
        return {k: _without_icons(v) for k, v in data.items() if k != "icon"}
    if isinstance(data, list):
        return [_without_icons(v) for v in data]
    return data


def test_items_without_icons_draw_exactly_as_before() -> None:
    for template_id in ("pipeline", "cycle", "hub_spoke", "layer_stack", "swimlane", "before_after", "timeline"):
        fill = _without_icons(SAMPLES[template_id])
        blank = copy.deepcopy(fill)
        for item in [*blank.get("steps", []), *blank.get("spokes", []), *blank.get("layers", []), *blank.get("events", [])]:
            item["icon"] = "no-such-icon"  # an unknown name is ignored, never a gap
        assert render_diagram(fill, scheme()) == render_diagram(blank, scheme()), template_id


def _touches(point: tuple[float, float], box: tuple[float, float, float, float], slack: float = 3) -> bool:
    """The point lies on (or just outside) the box's edge, or on a diamond inscribed in it."""
    x, y, w, h = box
    px, py = point
    inside = x - slack <= px <= x + w + slack and y - slack <= py <= y + h + slack
    on_edge = min(abs(px - x), abs(px - x - w), abs(py - y), abs(py - y - h)) <= slack
    cx, cy = x + w / 2, y + h / 2
    on_diamond = abs(abs(px - cx) / (w / 2) + abs(py - cy) / (h / 2) - 1) <= 0.05
    return inside and (on_edge or on_diamond)


def _crosses(a: tuple[float, float], b: tuple[float, float], box: tuple[float, float, float, float], pad: float = 2) -> bool:
    """An axis-aligned segment runs through the inside of a box."""
    x, y, w, h = box
    if abs(a[0] - b[0]) < 0.5:  # vertical
        lo, hi = sorted((a[1], b[1]))
        return x + pad < a[0] < x + w - pad and lo < y + h - pad and hi > y + pad
    if abs(a[1] - b[1]) < 0.5:  # horizontal
        lo, hi = sorted((a[0], b[0]))
        return y + pad < a[1] < y + h - pad and lo < x + w - pad and hi > x + pad
    return False


@pytest.mark.parametrize("name", ["architecture", "architecture__two", "architecture__full"])
def test_architecture_cards_stay_apart_and_links_join_their_cards(name: str) -> None:
    from inferno_ghostwriter.images.diagrams.systems import architecture_layout, overlaps

    spec = parse_diagram(_fill(name))
    lay = architecture_layout(spec)  # type: ignore[arg-type]
    cards = list(lay.cards.items())
    for i, (a, box_a) in enumerate(cards):
        zx, zy, zw, zh = lay.zones[lay.zone_of[a]]
        assert zx <= box_a[0] and box_a[0] + box_a[2] <= zx + zw and zy <= box_a[1] and box_a[1] + box_a[3] <= zy + zh, (name, a)
        for b, box_b in cards[i + 1 :]:
            assert not overlaps(box_a, box_b), (name, a, b)
    for zi, za in enumerate(lay.zones):
        for zb in lay.zones[zi + 1 :]:
            assert not overlaps(za, zb), name
    assert lay.links
    for link in lay.links:
        assert _touches(link.points[0], lay.cards[link.src]) and _touches(link.points[-1], lay.cards[link.dst]), (name, link)
        for p, q in zip(link.points, link.points[1:], strict=False):
            for key, box in lay.cards.items():
                if key not in (link.src, link.dst):
                    assert not _crosses(p, q, box), (name, link.src, link.dst, key)
        assert all(0 <= x <= 1400 and 0 <= y <= lay.height for x, y in link.points), (name, link)
    assert render_diagram(_fill(name), scheme()).startswith("<svg")


@pytest.mark.parametrize("name", ["flowchart", "flowchart__three", "flowchart__full"])
@pytest.mark.parametrize("direction", ["right", "down"])
def test_flowchart_nodes_stay_apart_edges_join_them_and_loops_stay_on_the_canvas(name: str, direction: str) -> None:
    from inferno_ghostwriter.images.diagrams.systems import RIGHT_MAX, flowchart_layout, overlaps

    spec = parse_diagram(_fill(name))
    lay = flowchart_layout(spec, direction=direction)  # type: ignore[arg-type]
    if direction == "right" and lay.layers > RIGHT_MAX:
        pytest.skip("too many layers to run across the page")
    boxes = list(lay.boxes.items())
    for i, (a, box_a) in enumerate(boxes):
        x, y, w, h = box_a
        assert x >= 0 and x + w <= 1400 and y >= 0 and y + h <= lay.height, (name, a)
        for b, box_b in boxes[i + 1 :]:
            assert not overlaps(box_a, box_b, pad=8), (name, a, b)
    for edge in lay.edges:
        assert _touches(edge.points[0], lay.boxes[edge.src]) and _touches(edge.points[-1], lay.boxes[edge.dst]), (name, edge)
        assert all(0 <= x <= 1400 and 0 <= y <= lay.height for x, y in edge.points), (name, edge)
        for p, q in zip(edge.points, edge.points[1:], strict=False):
            for key, box in lay.boxes.items():
                if key not in (edge.src, edge.dst):
                    assert not _crosses(p, q, box), (name, edge.src, edge.dst, key)
    loops = [e for e in lay.edges if e.back]
    assert bool(loops) == (name != "flowchart__three")
    # Forward edges run with the flow: a target is in a later layer than its source.
    assert all(lay.layer[e.dst] > lay.layer[e.src] for e in lay.edges if not e.back)
    board = layout_diagram({**_fill(name), "direction": direction}, scheme("viridis", "white"), "@author")
    board.svg()
    for p in board.placed:
        x, y, w, h = p.box
        assert p.fitted.width <= w + 1 and p.fitted.height <= h + 1 and p.fitted.size >= MIN_TEXT, (name, p.text)


def test_flowchart_direction_follows_its_depth_and_the_other_one_is_a_variant() -> None:
    from inferno_ghostwriter.images.diagrams.systems import flow_direction

    short = parse_diagram(SAMPLES["flowchart"])
    deep = parse_diagram(EXTRAS["flowchart__full"])
    assert flow_direction(short) == "right" and flow_direction(deep) == "down"  # type: ignore[arg-type]
    assert layout_name(short) == "Flowchart, left to right" and layout_name(deep) == "Flowchart, top down"
    (down,) = variants(short)
    assert down.direction == "down" and down.nodes == short.nodes  # type: ignore[union-attr]
    assert variants(down)[0].direction == "right"  # type: ignore[union-attr]
    assert variants(deep) == []  # too deep to run across the page
    # A loop is drawn as a back edge, not by moving its target after its source.
    assert TEMPLATES["flowchart"].height_for(deep) > TEMPLATES["flowchart"].height_for(short)


def test_sequence_messages_run_down_between_their_lifelines() -> None:
    from inferno_ghostwriter.images.diagrams.systems import overlaps, sequence_layout

    for name in ("sequence_diagram", "sequence_diagram__two", "sequence_diagram__full"):
        spec = parse_diagram(_fill(name))
        lay = sequence_layout(spec)  # type: ignore[arg-type]
        for i, a in enumerate(lay.heads):
            assert a[0] >= 0 and a[0] + a[2] <= 1400
            for b in lay.heads[i + 1 :]:
                assert not overlaps(a, b), name
        ys = [y for _, _, y in lay.rows]
        assert ys == sorted(ys) and len(set(ys)) == len(ys) == len(spec.messages), name  # type: ignore[union-attr]
        assert all(lay.life_top < y < lay.life_bottom for y in ys), name
        assert all(0 <= a < len(lay.heads) and 0 <= b < len(lay.heads) for a, b, _ in lay.rows), name
        assert lay.life_bottom < lay.height
    # Actors may be named by label as well as by index; an unknown name is dropped, never drawn off the board.
    two = parse_diagram(EXTRAS["sequence_diagram__two"])
    assert sequence_layout(two).rows[0][:2] == (0, 1)  # type: ignore[arg-type]
    odd = parse_diagram(
        {
            **EXTRAS["sequence_diagram__two"],
            "messages": [*EXTRAS["sequence_diagram__two"]["messages"], {"from_id": "Nobody", "to_id": 0, "label": "Hi"}],
        }
    )
    assert render_diagram(odd, scheme()).startswith("<svg")


def test_system_specs_refuse_fills_outside_their_limits() -> None:
    arch = SAMPLES["architecture"]
    with pytest.raises(ValidationError):
        parse_diagram({**arch, "zones": arch["zones"][:1]})
    with pytest.raises(ValidationError):
        parse_diagram({**arch, "links": (arch["links"] * 11)[:11]})
    flow = SAMPLES["flowchart"]
    with pytest.raises(ValidationError):
        parse_diagram({**flow, "nodes": flow["nodes"][:2]})
    with pytest.raises(ValidationError):
        parse_diagram({**flow, "nodes": [{**flow["nodes"][0], "shape": "cloud"}, *flow["nodes"][1:]]})
    seq = SAMPLES["sequence_diagram"]
    with pytest.raises(ValidationError):
        parse_diagram({**seq, "actors": seq["actors"][:1]})
    with pytest.raises(ValidationError):
        parse_diagram({**seq, "messages": (seq["messages"] * 2)[:11]})


def test_board_icons_draw_known_names_and_skip_unknown_ones() -> None:
    from inferno_ghostwriter.images.diagrams.board import Board

    board = Board(Colors(scheme()), 400)
    ink = board.colors.solid(board.colors.at(0.5))
    assert board.icon("database", (10, 10, 48, 48), ink) is True and len(board.shapes) == 1
    assert board.icon("no-such-icon", (10, 10, 48, 48), ink) is False and len(board.shapes) == 1
