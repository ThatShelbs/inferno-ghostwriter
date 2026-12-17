Fill the `$recipe` chart for this spot of the post. Code draws it in a clean editorial style (one strong color for the point, quiet gray for the rest, every number written on the chart, no legend boxes or gridline clutter); you supply only the rows, the words and the emphasis. A chart earns its place when a skimmer who reads only the headline and the colored mark still gets the point.

Post title: $title
What this image is for: $purpose
The idea to show:
<idea>
$idea
</idea>
$detail

The recipe:
$recipe_line

## How to fill it

- **Rows**: follow the recipe's data shape exactly (what `label`, `series` and `value` mean for it). Keep `value` a plain number in the chart's `unit` (42 for 42%, 1.65 for $$1.65) and put the unit in `unit`, never in the value or the label.
- **Numbers**: use the post's own numbers when it gives them, and then set `data_is_illustrative` to false. When the post gives none, invent plausible round-ish numbers that make the passage's point, set `data_is_illustrative` to true (the chart then says "Illustrative data"), and never name a dataset, a survey or a source for them.
- **Labels**: 1-4 words, in the post's own words and parallel (all nouns, or all short phrases of the same kind). The x labels of a line, slope or small-multiples chart are the moments in order ("Wk 1", "2024", "v2").
- **Highlight**: always name in `highlight` the one label or series the passage is about (the winner, the outlier, the step that matters). Code draws it in the strong color and everything else quiet; without it the chart has no point. Highlight more than one only when the passage really compares two.
- **Headline**: `title` is the claim, not the topic: "Caching cut the bill more than every other change combined", never "Cost breakdown". At most about 70 characters. `subtitle` says what is measured and in what unit ("Median latency per request, in ms").
- **Callout**: `annotation` is optional: one short line (at most about 70 characters) on the so-what next to the highlighted mark ("Fast enough for autocomplete"). Do not repeat a number the chart already prints. On a line chart a `note` on one row puts the callout on that exact point.
- **Order**: leave `sort` on `auto` (the recipe's natural order) unless the post's own order matters (`given`).
- **How much**: 3-8 bars or lines reads best; use the recipe's limits, but merge the small rest into "Other" rather than crowding.

## A good fill and a weak one

Good (ranked bars for a post about choosing where to run a small model):
{"recipe": "ranked_bar", "data": [{"label": "Batch inference", "value": 41}, {"label": "Self-hosted 8B", "value": 118}, {"label": "Hosted API (US)", "value": 212}, {"label": "Serverless GPU", "value": 655}, {"label": "CPU fallback", "value": 1430}], "unit": "ms", "highlight": ["Self-hosted 8B"], "annotation": "Fast enough for autocomplete, at a tenth of the bill", "title": "The small model on our own GPUs answered in 118 ms", "subtitle": "Median latency per request, 2,000 production prompts", "data_is_illustrative": true, "alt": "..."}

Weak (the same idea): the title "Latency comparison", values written as "118ms" inside the labels, no highlight, eleven providers nobody in the post mentions. It is correct and nobody remembers it.

Write `alt` (what the chart shows and its main finding, in one sentence) and a short `caption` in the author's style.

Text around where the image appears:
<context>
$context
</context>
