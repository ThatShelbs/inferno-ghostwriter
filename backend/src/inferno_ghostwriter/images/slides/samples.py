"""Hand-made slides that pass the slop check: the demo's answers, the gallery and the tests' fixtures.

Each is what a good designer would hand back for a technical post: one idea, one focus, few words, lots of air, and
a layout that follows the idea (a loop as a loop, a number as a number) rather than a grid of equal boxes.
"""

from __future__ import annotations

from typing import Any

from inferno_ghostwriter.images.slides.spec import CANVASES, SlideSpec


def _e(id_: str, type_: str, x: float = 0, y: float = 0, w: float = 0, h: float = 0, **more: Any) -> dict[str, Any]:
    return {"id": id_, "type": type_, "x": x, "y": y, "w": w, "h": h, **more}


SAMPLES: dict[str, dict[str, Any]] = {
    # A flow with icons: the step that matters in the strong color, the rest quiet, one plain claim on top.
    "flow": {
        "canvas": "16:9",
        "alt": "Four steps from raw logs to a shipped model; the validation step is highlighted as the slow one.",
        "elements": [
            _e("claim", "text", 120, 110, 1100, 80, text="Validation takes longer than training", role="headline"),
            _e("i1", "icon", 170, 380, 120, 120, icon="database"),
            _e("i2", "icon", 520, 380, 120, 120, icon="gear"),
            _e("b3", "shape", 820, 340, 200, 200, shape="circle", fill="accent", focus=True),
            _e("i3", "icon", 860, 380, 120, 120, icon="check_circle", focus=False),
            _e("i4", "icon", 1270, 380, 120, 120, icon="package"),
            _e("l1", "text", 120, 560, 220, 50, text="Raw logs", role="label", align="center"),
            _e("l2", "text", 470, 560, 220, 50, text="Features", role="label", align="center"),
            _e("l3", "text", 810, 560, 220, 50, text="Validation", role="label", align="center", focus=True),
            _e("n3", "text", 760, 614, 320, 70, text="Time-split folds, three weeks of work", role="note", align="center"),
            _e("l4", "text", 1220, 560, 220, 50, text="Shipped model", role="label", align="center"),
            _e("c1", "connector", start="i1", end="i2"),
            _e("c2", "connector", start="i2", end="b3"),
            _e("c3", "connector", start="b3", end="i4", text="approved", role="note"),
        ],
    },
    # A number that is the point, with the bars behind it: one colored bar, the rest grey.
    "number": {
        "canvas": "16:9",
        "data_is_illustrative": True,
        "alt": "Sixty-two percent of the hours went to cleaning data; modeling and reporting took far less.",
        "elements": [
            _e("big", "text", 130, 230, 520, 190, text="62%", role="number", focus=True),
            _e("say", "text", 140, 430, 480, 120, text="of the project hours went to cleaning the data", role="body"),
            _e("lb1", "text", 760, 250, 260, 44, text="Cleaning", role="label"),
            _e("b1", "bar", 760, 300, 700, 56, value=62, max=100, text="62%", focus=True),
            _e("lb2", "text", 760, 420, 260, 44, text="Modeling", role="label"),
            _e("b2", "bar", 760, 470, 700, 56, value=23, max=100, text="23%"),
            _e("lb3", "text", 760, 590, 260, 44, text="Reporting", role="label"),
            _e("b3", "bar", 760, 640, 700, 56, value=15, max=100, text="15%"),
        ],
    },
    # Two sides, unequal on purpose: the old way small and grey, the new way large and in color.
    "versus": {
        "canvas": "16:9",
        "alt": "A nightly batch job beside an event-driven pipeline that answers in seconds; the event-driven side is highlighted.",
        "elements": [
            _e("old", "shape", 140, 250, 420, 400, shape="rounded", fill="muted"),
            _e("oi", "icon", 300, 310, 100, 100, icon="clock"),
            _e("ot", "text", 190, 440, 320, 60, text="Nightly batch", role="label", align="center"),
            _e("on", "text", 190, 505, 320, 90, text="Fresh by morning, stale by lunch", role="note", align="center"),
            _e("new", "shape", 700, 170, 760, 560, shape="rounded", fill="soft"),
            _e("ni", "icon", 1010, 240, 140, 140, icon="bolt", focus=True),
            _e("nt", "text", 780, 420, 600, 70, text="Event-driven", role="label", align="center", focus=True),
            _e("nn", "text", 800, 500, 560, 110, text="Each order lands in the warehouse within seconds", role="body", align="center"),
            _e("vs", "connector", start="old", end="new", arrow="end", dashed=True),
        ],
    },
    # A row of icons with one word each: what an "icon" slot needs, nothing more.
    "icons": {
        "canvas": "banner",
        "alt": "Three icons: a lock for access, an eye for monitoring and a loop for retraining; monitoring is highlighted.",
        "elements": [
            _e("a", "icon", 260, 150, 170, 170, icon="lock"),
            _e("b", "shape", 680, 120, 240, 240, shape="circle", fill="soft", focus=False),
            _e("bi", "icon", 715, 155, 170, 170, icon="eye", focus=True),
            _e("c", "icon", 1170, 150, 170, 170, icon="loop"),
            _e("al", "text", 195, 380, 300, 56, text="Access", role="label", align="center"),
            _e("bl", "text", 650, 400, 300, 56, text="Monitoring", role="label", align="center", focus=True),
            _e("cl", "text", 1105, 380, 300, 56, text="Retraining", role="label", align="center"),
        ],
    },
}


def sample(name: str, canvas: str = "") -> SlideSpec:
    """A sample slide, moved onto another canvas when one is given (boxes scaled, so it is still laid out)."""
    data = SAMPLES[name]
    spec = SlideSpec.model_validate(data)
    if not canvas or canvas == spec.canvas or canvas not in CANVASES:
        return spec
    (w0, h0), (w1, h1) = CANVASES[spec.canvas], CANVASES[canvas]
    sx, sy = w1 / w0, h1 / h0
    elements = [e.model_copy(update={"x": e.x * sx, "y": e.y * sy, "w": e.w * sx, "h": e.h * sy}) for e in spec.elements]
    return spec.model_copy(update={"canvas": canvas, "elements": elements})
