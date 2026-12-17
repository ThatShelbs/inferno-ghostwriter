from __future__ import annotations

import json

from inferno_ghostwriter.api.image_room import _diagram_origin
from inferno_ghostwriter.images.diagrams import parse_diagram
from inferno_ghostwriter.images.diagrams.origin import VALUE_LISTS, origin, values_of
from inferno_ghostwriter.images.diagrams.samples import EXTRAS, SAMPLES
from inferno_ghostwriter.images.diagrams.templates import TEMPLATES


def test_values_of_reads_every_value_template_and_nothing_else() -> None:
    assert set(VALUE_LISTS) <= set(TEMPLATES)
    assert values_of(SAMPLES["radial_bars"]) == [91, 86, 78, 64, 52]
    assert values_of(SAMPLES["funnel"]) == [1200, 640, 210, 46]
    assert values_of(EXTRAS["funnel__plain"]) == []
    assert values_of(SAMPLES["treemap"])[:2] == [18400, 11200] and len(values_of(SAMPLES["treemap"])) == 7
    assert values_of(SAMPLES["subset"]) == [10000, 9200, 7900, 2100, 1960]
    assert values_of(SAMPLES["sankey"]) == [f["value"] for f in SAMPLES["sankey"]["flows"]]
    for template_id in ("pipeline", "venn", "comparison_table", "swimlane"):
        assert values_of(SAMPLES[template_id]) == []
    # A model, a dict and its JSON all read the same; junk reads as nothing.
    spec = parse_diagram(SAMPLES["treemap"])
    assert values_of(spec) == values_of(SAMPLES["treemap"]) == values_of(json.dumps(SAMPLES["treemap"]))
    assert values_of("not json") == [] and values_of(None) == [] and values_of("[1, 2]") == []


def test_origin_says_whose_numbers_a_value_diagram_prints() -> None:
    post = "We spent $18,400 on agent calls, 11,200 on context, 7,600 on chat, 5,300 on evals, 2,100, 1,400 and 800 more."
    assert origin(SAMPLES["treemap"], post) == "post_numbers"
    assert origin(SAMPLES["treemap"], post.replace("800 more", "a little more")) == "illustrative"
    assert origin(SAMPLES["treemap"], None) == ""
    subset_post = "10000 rows, 9200 with dates, 7900 with ids, 2100 unique, 1960 in range."
    assert origin(SAMPLES["subset"], subset_post) == "post_numbers"
    assert origin(SAMPLES["sankey"], "No numbers at all.") == "illustrative"
    assert origin(SAMPLES["funnel"], "1,200 opened it, 640 filtered, 210 exported and 46 cited it.") == "post_numbers"
    assert origin(EXTRAS["funnel__plain"], "anything") == ""  # a funnel without numbers prints none
    assert origin(SAMPLES["pipeline"], "anything") == ""
    # Big round numbers are matched as a post writes them, not in exponent form.
    big = {**EXTRAS["subset__six"]}
    assert origin(big, "1,000,000 lines, 42,000 errors, 9,100 not retried, 2,300 paying, 310 slow, 40 escalated") == "post_numbers"


def test_the_image_badge_keeps_its_radial_bars_behaviour_and_learns_the_new_templates() -> None:
    radial = json.dumps(SAMPLES["radial_bars"])
    assert _diagram_origin(radial, "Recall: 91%, 86%, 78%, 64% and 52%.") == "post_numbers"
    assert _diagram_origin(radial, "Recall: 91%, 86%, 78% and 64%.") == "illustrative"
    assert _diagram_origin(radial, None) == "" and _diagram_origin("", "text") == "" and _diagram_origin("{bad", "text") == ""
    assert _diagram_origin(json.dumps(SAMPLES["sankey"]), "") == "illustrative"
    assert _diagram_origin(json.dumps(SAMPLES["cycle"]), "") == ""
