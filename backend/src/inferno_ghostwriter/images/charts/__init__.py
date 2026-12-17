"""Chart recipes for in-body charts: Claude fills a small typed spec, code builds a polished Vega-Lite chart.

``RECIPES`` lists the forms (ranked bars, annotated lines, slopes, waterfalls, waffles...), ``menu()`` is the prompt
line per recipe, ``build(fill, scheme, width, height)`` returns the Vega-Lite spec, ``recipe_of(spec)`` reads the
fill back from ``usermeta`` and ``rebuild(spec, scheme, width, height)`` draws it again with no model call. A chart
that is not one of these forms stays freehand Vega-Lite.
"""

from inferno_ghostwriter.images.charts.recipes import (
    RECIPES,
    Recipe,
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
from inferno_ghostwriter.images.charts.specs import ChartDatum, ChartRecipe, ChartRecipeDesign, RecipeId

PROVIDER = "vega-lite"

__all__ = [
    "PROVIDER",
    "RECIPES",
    "ChartDatum",
    "ChartRecipe",
    "ChartRecipeDesign",
    "Recipe",
    "RecipeId",
    "build",
    "canvas_of",
    "menu",
    "problems",
    "rebuild",
    "recipe_line",
    "recipe_of",
    "waffle_counts",
    "waterfall_steps",
]
