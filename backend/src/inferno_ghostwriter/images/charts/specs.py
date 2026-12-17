"""What Claude fills for a chart recipe: rows of label / series / value plus the emphasis. Code does the rest."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

RecipeId = Literal[
    "ranked_bar",
    "lollipop",
    "line_annotated",
    "slope",
    "dumbbell",
    "stacked_100",
    "diverging",
    "small_multiples",
    "heatmap",
    "bullet",
    "waterfall",
    "waffle",
]


class ChartDatum(BaseModel):
    label: str = Field(
        description="The row's name in the post's words, 1-4 words: a category, a model, a step, or the x position "
        "(a year, a month, a version) for line, slope and small-multiples charts."
    )
    value: float = Field(description="The number, in the chart's `unit` (42 for 42%, 1.5 for $1.5).")
    series: str = Field(
        "",
        description="Which group the row belongs to when the recipe has groups (a line, a period, a segment, a panel, "
        '"target" for a bullet target, "total" for a waterfall total). Empty when the recipe has one value per label.',
    )
    note: str = Field("", description="Optional: a few words that belong on this one point (a line chart's callout uses it).")


class ChartRecipe(BaseModel):
    recipe: RecipeId = Field(description="The recipe id from the menu.")
    data: list[ChartDatum] = Field(min_length=1, max_length=60, description="The rows, in the order the recipe's data shape asks for.")
    unit: str = Field("", description='Unit printed with every number: "%", "ms", "$", "$M", "tokens", "pts". Empty for a plain count.')
    highlight: list[str] = Field(
        default_factory=list,
        description="The labels or series names to draw in the strong color: the one thing the passage is about. "
        "Usually one; everything else is drawn quiet.",
    )
    annotation: str = Field(
        "",
        description="One short callout (at most about 70 characters) placed next to the highlighted point: the "
        "so-what, not a repeat of the number.",
    )
    sort: Literal["auto", "value", "given"] = Field(
        "auto", description="auto = the recipe's natural order; value = largest first; given = the order of `data`."
    )
    title: str = Field("", description="The chart's headline: the claim in plain words, at most about 70 characters.")
    subtitle: str = Field("", description="What is measured and how, in one line (the measure, the unit, the base).")
    x_title: str = Field("", description="Axis title for the horizontal axis, when the recipe draws one. Usually empty.")
    y_title: str = Field("", description="Axis title for the vertical axis, when the recipe draws one. Usually empty.")
    data_is_illustrative: bool = Field(
        description="True when the numbers are made up to illustrate the point, not taken from the post. The chart then says so."
    )
    alt: str = Field(description="Alt text: what the chart shows and its main finding, in one sentence.")


class ChartRecipeDesign(BaseModel):
    """One body chart filled from a recipe (code builds the Vega-Lite spec)."""

    chart: ChartRecipe
    caption: str = Field(description="Caption in the author's style, without the credit.")
