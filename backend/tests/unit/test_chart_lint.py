"""The free chart check: a line through one of the chart's own labels earns one targeted repair."""

from __future__ import annotations

from inferno_ghostwriter.images import chart_lint
from inferno_ghostwriter.images.render import prepare_vega_spec


def chart(label_x: float, label_y: float) -> dict:
    return prepare_vega_spec(
        {
            "width": 400,
            "height": 300,
            "data": {"values": [{"x": 0, "y": 0}, {"x": 10, "y": 10}]},
            "layer": [
                {"mark": "line", "encoding": {"x": {"field": "x", "type": "quantitative"}, "y": {"field": "y", "type": "quantitative"}}},
                {
                    "data": {"values": [{"x": label_x, "y": label_y, "t": "Halfway there"}]},
                    "mark": {"type": "text", "fontSize": 16, "align": "center", "baseline": "middle"},
                    "encoding": {
                        "x": {"field": "x", "type": "quantitative"},
                        "y": {"field": "y", "type": "quantitative"},
                        "text": {"field": "t"},
                    },
                },
            ],
        }
    )


def test_a_label_on_the_line_is_found_and_one_off_it_is_not() -> None:
    assert chart_lint.crossed_labels(chart(5, 5)) == ["Halfway there"]
    assert chart_lint.crossed_labels(chart(2, 9)) == []
    problems = chart_lint.problems(chart(5, 5))
    assert len(problems) == 1 and '"Halfway there"' in problems[0] and "dx/dy" in problems[0]


def test_a_line_that_clips_a_label_corner_counts_but_a_callout_leader_does_not() -> None:
    from inferno_ghostwriter.images.chart_lint import _crosses

    box = ("25%", 192.0, 98.0, 218.0, 114.0)
    pareto = ((70.0, 162.0), (205.0, 94.5))  # the real Pareto segment: inside the box for only a few pixels
    assert _crosses((pareto, False), box)
    leader = ((150.0, 106.0), (190.0, 106.0))  # one short segment ending at the label's left edge
    assert not _crosses((leader, True), box) and _crosses((((150.0, 106.0), (200.0, 106.0)), False), box)


def test_a_chart_with_no_line_or_an_unreadable_spec_is_never_flagged() -> None:
    bars = prepare_vega_spec(
        {"data": {"values": [{"a": "x", "b": 1}]}, "mark": "bar", "encoding": {"x": {"field": "a"}, "y": {"field": "b"}}}
    )
    assert chart_lint.problems(bars) == []
    assert chart_lint.crossed_labels({"mark": "not-a-mark"}) == []


async def test_a_crossed_chart_gets_one_targeted_repair() -> None:
    from unittest.mock import patch

    from inferno_ghostwriter.config import Settings
    from inferno_ghostwriter.demo import FakeLLM
    from inferno_ghostwriter.images.body import BodyRoom

    llm = FakeLLM()
    room = BodyRoom(llm, Settings())
    found = iter([['A line runs through these labels: "65%".'], []])
    with patch.object(chart_lint, "problems", side_effect=lambda spec: next(found, [])):
        drawn = await room.design("chart", "Draw the chart.", task="chart image design", usage=None)
    calls = [c for c in llm.calls if c["task"] == "chart image design"]
    assert drawn.provider == "vega-lite" and len(calls) == 2
    assert calls[1]["prompt"].startswith("Repair this design") and "65%" in calls[1]["prompt"]
