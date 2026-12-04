"""The shape an author may choose for an in-body image."""

from __future__ import annotations

import json

from inferno_ghostwriter.images import aspect, raster


def test_single_view_charts_take_the_shape_and_combined_ones_keep_theirs() -> None:
    single = json.dumps({"mark": "bar", "width": 400, "height": 400})
    assert json.loads(aspect.fit_chart(single, "4:5")) == {"mark": "bar", "width": 640, "height": 800}
    assert aspect.fit_chart(single, "") == single
    combined = json.dumps({"hconcat": [{"mark": "bar"}]})
    assert aspect.fit_chart(combined, "1:1") == combined
    assert aspect.fit_chart("not json", "1:1") == "not json"


def test_prompts_name_the_canvas_and_paintings_map_to_gpts_shapes() -> None:
    assert 'viewBox="0 0 1200 1200"' in aspect.instruction("1:1", "illustration")
    assert "`height` to 360" in aspect.instruction("16:9", "chart")
    assert aspect.instruction("", "diagram") == ""
    assert [raster.aspect(*aspect.ASPECTS[a]) for a in ("16:9", "3:2", "1:1", "4:5")] == [
        "3:2 landscape",
        "3:2 landscape",
        "1:1 square",
        "2:3 portrait",
    ]
    assert aspect.accepts("chart") and not aspect.accepts("hero") and not aspect.accepts("meme")
