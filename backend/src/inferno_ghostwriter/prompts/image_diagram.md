Fill the `$template` diagram for this spot of the post. Code draws it in the author's clean style (rounded cards, soft shadows, one color ramp, every word fitted to its box); you supply only the words, numbers and emphasis. A diagram earns its place when a skimmer who reads nothing else still leaves with the point.

Post title: $title
What this image is for: $purpose
The idea to show:
<idea>
$idea
</idea>
$detail$variation

The template:
$template_line

## How to fill it

- **The claim first**: when the claim and its parts are listed above, the diagram exists to deliver that claim. Show those parts (the post's own names, in the post's order), make the `takeaway` say the claim in the author's words, and put the `highlight` on the part the claim turns on.
- **Items**: 4-6 is the sweet spot (3 looks thin, 7+ turns to wallpaper). Use the template's limits, but aim there; a pipeline or timeline with 7-8 items is drawn as a list, which is fine when the post really has that many.
- **Labels**: 1-4 words, taken from the post, and parallel: every label the same kind of phrase (all verbs, "Pull the data", "Build features"; or all nouns, "Warehouse", "Semantic layer"). Never mix "Ingestion" with "We clean it".
- **Notes**: give every item a note: one specific line (about 40-70 characters) with a detail from the post, a number, a tool, a consequence. A note that repeats its label ("Training: we train the model") is worse than none.
- **Highlight**: always set `highlight` to the one item the post is really about (the bottleneck, the winner, the step people skip). Code draws it in solid color; without it every item shouts equally.
- **Takeaway**: write `takeaway`, the one-line point a skimmer should leave with, drawn in a band under the diagram. A full claim of up to about 90 characters ("Most of the time goes into validation, not training"), never a label or a title ("The pipeline").
- **Edge labels** (pipeline arrows, hub spokes): when what moves between parts matters, add 1-3 words per link ("raw tables", "nightly", "approved model"), in order; skip them when the links say nothing.
- **Icons**: give every item an `icon` from the icon list (the line icons in the system prompt) or `""` for none: one per item, only when it carries meaning (a database for "Pull the data", a checklist for "Run the evals"). Never the same icon on two items, never an icon that merely decorates; an architecture, flowchart or sequence diagram reads well with icons on its components, steps and actors.
- **Numbers**: only when the post gives them. Leave `title` empty (the caption carries it).
- **Value templates** (`treemap`, `subset`, `sankey`) need a number on every part, step or flow: copy the post's numbers exactly as written (same unit everywhere); when the post gives none, use round, plausible numbers that keep the proportions it describes, and the image is badged as illustrative. A `subset` step is never larger than the one before it; a `sankey` flow names its nodes exactly as written in `nodes` and goes to the next column.

## A good fill and a weak one

Good (a pipeline for a post about forecasting):
{"template": "pipeline", "steps": [{"label": "Frame the question", "note": "Write the decision the forecast will change."}, {"label": "Pull the data", "note": "Three years of daily sales, holidays flagged."}, {"label": "Build features", "note": "Lags, rolling means and one honest holdout."}, {"label": "Validate", "note": "Time-split folds; random folds leaked the future."}, {"label": "Ship & monitor", "note": "Alert on drift before the dashboard goes stale."}], "highlight": 3, "edge_labels": ["scoped brief", "raw tables", "feature set", "approved model"], "takeaway": "Validation is where forecasts are won or lost: it gets the most time."}

Weak (the same idea): three steps, labels that are not parallel ("Data", "We build the features", "Model"), no notes, no highlight, no takeaway. It is correct and nobody remembers it.

Write `alt` (what the diagram shows, in one sentence) and a short `caption` in the author's style.

Text around where the image appears:
<context>
$context
</context>
