"""What Claude fills in for a code-drawn diagram: one typed payload per template, joined in ``DiagramSpec``.

Claude writes the words (labels, short notes, optional values, which item to highlight); code owns layout, type and
color. Labels and notes are fitted to their boxes, so a long one shrinks or wraps instead of overflowing, but the
``description`` limits are what reads best at Medium's column width.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field, TypeAdapter

LABEL = "A short label, 1-4 words (about 28 characters reads best)."
NOTE = "Optional one-line note under the label, at most about 70 characters; empty for none."
HIGHLIGHT = "Index (0-based) of the one item the reader should notice. Always set it; null only when every item is truly equal."
EDGE = "Optional 1-3 word label for each link, in order (what flows, the trigger, the handoff); empty for none."

Glyph = Literal["bars", "radial", "line", "dots", "donut"]


class Item(BaseModel):
    label: str = Field(description=LABEL)
    note: str = Field(default="", description=NOTE)


class ValueItem(Item):
    value: float = Field(description="The number this item stands for (same unit for every item).")


class _Diagram(BaseModel):
    title: str = Field(default="", description="Optional heading drawn on the image; usually empty (the post's caption says it).")
    takeaway: str = Field(
        default="",
        description="The one-line point a skimmer should leave with, drawn under the diagram (at most about 90 "
        "characters, a full claim, not a label: 'Most of the time goes into cleaning, not modeling').",
    )
    alt: str = Field(default="", description="Alt text: what the diagram shows, in one sentence.")


class NestedRings(_Diagram):
    template: Literal["nested_rings"] = "nested_rings"
    items: list[Item] = Field(min_length=2, max_length=6, description="Outermost (broadest) first, innermost (most specific) last.")
    highlight: int | None = Field(default=None, description=HIGHLIGHT)


class RadialBars(_Diagram):
    template: Literal["radial_bars"] = "radial_bars"
    items: list[ValueItem] = Field(min_length=3, max_length=7, description="Largest value first reads best (outer ring).")
    unit: str = Field(default="", description="Unit printed after each value, e.g. '%' or ' ms'; empty for none.")
    center: str = Field(default="", description="A word or two for the center of the rings; empty for none.")
    highlight: int | None = Field(default=None, description="Item called out beside the chart; null calls out the largest.")


class Option(Item):
    glyph: Glyph | None = Field(default=None, description="Mini chart drawn on the card; null picks one.")


class WinnerCard(_Diagram):
    template: Literal["winner_card"] = "winner_card"
    options: list[Option] = Field(min_length=3, max_length=5, description="The alternatives, the winner among them.")
    winner: int = Field(default=0, description="Index (0-based) of the option that wins.")


class Pipeline(_Diagram):
    template: Literal["pipeline"] = "pipeline"
    steps: list[Item] = Field(min_length=3, max_length=8, description="The steps in order (3-8; seven or more are drawn as a list).")
    highlight: int | None = Field(default=None, description=HIGHLIGHT)
    edge_labels: list[str] = Field(default_factory=list, max_length=7, description=EDGE + " One per arrow: steps minus one.")
    layout: Literal["row", "list"] = Field(
        default="row",
        description="'row': cards left to right (best for 3-5 steps). 'list': a numbered column, one wide row per step, "
        "with room for a full note each (best for 6-8 steps or long notes).",
    )


class LayerStack(_Diagram):
    template: Literal["layer_stack"] = "layer_stack"
    layers: list[Item] = Field(min_length=3, max_length=6, description="Top layer first, foundation last.")
    highlight: int | None = Field(default=None, description=HIGHLIGHT)


class HubSpoke(_Diagram):
    template: Literal["hub_spoke"] = "hub_spoke"
    hub: str = Field(description="The center: the thing every spoke connects to (1-3 words).")
    spokes: list[Item] = Field(min_length=3, max_length=8, description="The parts around the hub, clockwise from the top.")
    highlight: int | None = Field(default=None, description=HIGHLIGHT)
    edge_labels: list[str] = Field(default_factory=list, max_length=8, description=EDGE + " One per spoke, in spoke order.")


class Axis(BaseModel):
    name: str = Field(description="What the axis measures, e.g. 'Effort'.")
    low: str = Field(default="Low", description="Label at the low end.")
    high: str = Field(default="High", description="Label at the high end.")


class Point(BaseModel):
    label: str = Field(description=LABEL)
    x: float = Field(ge=0, le=1, description="0 = low end of the x axis, 1 = high end.")
    y: float = Field(ge=0, le=1, description="0 = low end of the y axis, 1 = high end.")


class Matrix2x2(_Diagram):
    template: Literal["matrix_2x2"] = "matrix_2x2"
    x_axis: Axis
    y_axis: Axis
    quadrants: list[Item] = Field(min_length=4, max_length=4, description="Top-left, top-right, bottom-left, bottom-right.")
    points: list[Point] = Field(default_factory=list, max_length=8, description="Optional labeled dots placed on the grid.")
    highlight: int | None = Field(default=None, description="Quadrant index to emphasize, or null.")


class Event(Item):
    when: str = Field(description="The date or stage, short: '2017', 'Q3', 'Week 2'.")


class Timeline(_Diagram):
    template: Literal["timeline"] = "timeline"
    events: list[Event] = Field(min_length=3, max_length=8, description="In time order, earliest first (3-8; eight are drawn as a list).")
    highlight: int | None = Field(default=None, description=HIGHLIGHT)
    layout: Literal["line", "list"] = Field(
        default="line",
        description="'line': cards alternating above and below a horizontal line (best for 3-6 events). 'list': a dated "
        "column, one wide row per event, with room for a full note each (best for 7-8 events or long notes).",
    )


class Venn(_Diagram):
    template: Literal["venn"] = "venn"
    sets: list[Item] = Field(min_length=2, max_length=3, description="The overlapping sets.")
    overlap: str = Field(description="What sits where all the sets meet (1-3 words).")
    highlight: int | None = Field(default=None, description="Set index to emphasize, or null.")


class Outcome(Item):
    answer: str = Field(description="The answer on the branch that leads here, 1-3 words: 'Yes', 'No', 'Under 1k rows'.")


class Branch(Outcome):
    children: list[Outcome] = Field(
        default_factory=list,
        max_length=2,
        description="Empty when this branch ends in an outcome (its label is the recommendation). Two entries when it asks a "
        "follow-up question (its label is that question) and each child is an outcome.",
    )


class DecisionTree(_Diagram):
    template: Literal["decision_tree"] = "decision_tree"
    question: str = Field(description="The question the reader starts from, short: 'How much data do you have?'.")
    branches: list[Branch] = Field(min_length=2, max_length=3, description="The answers to the first question, left to right.")
    highlight: int | None = Field(
        default=None,
        description="Index (0-based) of the outcome the post recommends, counting the outcomes left to right; null for none.",
    )


class Side(BaseModel):
    title: str = Field(description="What this side is, 1-3 words: 'Before', 'Random folds', 'With a holdout'.")
    points: list[Item] = Field(min_length=2, max_length=5, description="What is true on this side; the same count on both sides.")


class BeforeAfter(_Diagram):
    template: Literal["before_after"] = "before_after"
    before: Side = Field(description="The old, wrong or costly way (drawn muted).")
    after: Side = Field(description="The new, right or better way (drawn in color). Point i answers before's point i.")
    change: str = Field(default="", description="What turns one into the other, 1-4 words on the arrow between them; empty for none.")


class Cycle(_Diagram):
    template: Literal["cycle"] = "cycle"
    steps: list[Item] = Field(min_length=3, max_length=6, description="The steps of the loop in order, clockwise from the top.")
    center: str = Field(default="", description="What the loop is or produces, 1-3 words in the middle; empty for none.")
    highlight: int | None = Field(default=None, description=HIGHLIGHT)


class Row(BaseModel):
    label: str = Field(description="The criterion this row compares, 1-4 words: 'Setup time', 'Handles drift'.")
    cells: list[str] = Field(
        description="One short value per option, in option order (at most about 24 characters): a number, a word or two, or "
        "exactly 'yes' / 'no' (drawn as a check or a cross)."
    )


class ComparisonTable(_Diagram):
    template: Literal["comparison_table"] = "comparison_table"
    options: list[str] = Field(min_length=2, max_length=4, description="The things compared, one column each (1-3 words).")
    rows: list[Row] = Field(min_length=2, max_length=6, description="The criteria, one row each, the most telling first.")
    winner: int | None = Field(default=None, description="Index (0-based) of the option the post recommends; null when none wins.")


class Stage(Item):
    value: float | None = Field(
        default=None, description="How many reach this stage (same unit for every stage); null for all when the post gives no numbers."
    )


class Funnel(_Diagram):
    template: Literal["funnel"] = "funnel"
    stages: list[Stage] = Field(min_length=3, max_length=6, description="Widest (first) stage on top, narrowest last.")
    unit: str = Field(default="", description="Unit printed after each value, e.g. '%' or ' users'; empty for none.")
    highlight: int | None = Field(default=None, description="Stage to notice (where most is lost); null picks the biggest drop.")


class LaneStep(BaseModel):
    label: str = Field(description="What happens in this step, 1-3 words (about 20 characters): the cards are small.")
    lane: int = Field(ge=0, description="Index (0-based) of the lane (who does this step).")


class Swimlane(_Diagram):
    template: Literal["swimlane"] = "swimlane"
    lanes: list[str] = Field(min_length=2, max_length=4, description="Who acts, one lane each, top to bottom (1-3 words).")
    steps: list[LaneStep] = Field(min_length=3, max_length=6, description="The steps in order; each sits in its actor's lane.")
    highlight: int | None = Field(default=None, description=HIGHLIGHT)


# -- value diagrams (images/diagrams/values.py): what a total is made of, how a population narrows, where volumes go --

UNIT = "Unit printed with every value: '%', ' ms', ' rows', ' users', or '$' (a currency sign goes before the number); empty for none."


class Treemap(_Diagram):
    template: Literal["treemap"] = "treemap"
    whole: str = Field(default="", description="What the total is, 1-4 words ('Monthly token spend'); drawn with the sum over the map.")
    parts: list[ValueItem] = Field(
        min_length=3, max_length=10, description="The parts that make up the total (3-10), any order; each value at least 0, same unit."
    )
    unit: str = Field(default="", description=UNIT)
    highlight: int | None = Field(default=None, description=HIGHLIGHT)


class Subset(_Diagram):
    template: Literal["subset"] = "subset"
    steps: list[ValueItem] = Field(
        min_length=3,
        max_length=6,
        description="The whole first, then what is left after each check or stage (3-6); each value at most the one before it.",
    )
    unit: str = Field(default="", description=UNIT)
    highlight: int | None = Field(default=None, description="Step to notice (usually the biggest cut); null picks the biggest cut.")


class SankeyNode(BaseModel):
    label: str = Field(description=LABEL)
    column: int = Field(
        ge=0, le=2, description="0 = where the amounts start (left), 1 = the stage in the middle, 2 = where they end (right)."
    )


class Flow(BaseModel):
    source: str = Field(description="The label of the node the amount leaves, exactly as written in `nodes`.")
    target: str = Field(description="The label of the node it reaches, in the next column, exactly as written in `nodes`.")
    value: float = Field(ge=0, description="How much moves (same unit for every flow).")
    label: str = Field(default="", description="Optional 1-3 words on the band; empty for none.")


class Sankey(_Diagram):
    template: Literal["sankey"] = "sankey"
    nodes: list[SankeyNode] = Field(
        min_length=3, max_length=12, description="Every node, 2-3 columns, top to bottom within a column (at most 6 per column)."
    )
    flows: list[Flow] = Field(
        min_length=2, max_length=12, description="The amounts moving from a node to a node in the next column (2-12), biggest first."
    )
    unit: str = Field(default="", description=UNIT)
    stages: list[str] = Field(
        default_factory=list, max_length=3, description="Optional header over each column, 1-3 words ('Channel', 'Page', 'Outcome')."
    )
    highlight: int | None = Field(default=None, description="Index (0-based) of the one flow the reader should notice; null for none.")


DiagramSpec = Annotated[
    NestedRings
    | RadialBars
    | WinnerCard
    | Pipeline
    | LayerStack
    | HubSpoke
    | Matrix2x2
    | Timeline
    | Venn
    | DecisionTree
    | BeforeAfter
    | Cycle
    | ComparisonTable
    | Funnel
    | Swimlane
    | Treemap
    | Subset
    | Sankey,
    Field(discriminator="template"),
]
DIAGRAM_ADAPTER: TypeAdapter[DiagramSpec] = TypeAdapter(DiagramSpec)


class Diagram(BaseModel):
    """A structured-output wrapper: one diagram spec."""

    spec: DiagramSpec


def parse_diagram(data: object) -> DiagramSpec:
    """A diagram spec from a dict (or JSON string), validated against its template's payload."""
    if isinstance(data, str | bytes):
        return DIAGRAM_ADAPTER.validate_json(data)
    return DIAGRAM_ADAPTER.validate_python(data)


__all__ = [
    "DIAGRAM_ADAPTER",
    "Axis",
    "BeforeAfter",
    "Branch",
    "ComparisonTable",
    "Cycle",
    "DecisionTree",
    "Diagram",
    "DiagramSpec",
    "Event",
    "Flow",
    "Funnel",
    "Glyph",
    "HubSpoke",
    "Item",
    "LaneStep",
    "LayerStack",
    "Matrix2x2",
    "NestedRings",
    "Option",
    "Outcome",
    "Pipeline",
    "Point",
    "RadialBars",
    "Row",
    "Sankey",
    "SankeyNode",
    "Side",
    "Stage",
    "Subset",
    "Swimlane",
    "Timeline",
    "Treemap",
    "ValueItem",
    "Venn",
    "WinnerCard",
    "parse_diagram",
]
