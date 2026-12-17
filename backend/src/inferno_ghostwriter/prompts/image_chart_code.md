Write a Python script that draws one illustrative chart for a technical blog post. The chart is drawn by code because its form (for example a Sankey, treemap, ridgeline, UpSet plot, chord or network diagram, violin, sunburst or calendar heatmap) is hard in Vega-Lite. The script only makes the picture; it is not shown in the post.

Post: $title
What the chart is for: $purpose
The idea to draw:
<idea>
$idea
</idea>
What the passage needs from it:
<detail>
$detail
</detail>
Chart form: $form
$note
Context from the post:
<context>
$context
</context>

## Names that are already set

Before your code runs, these are defined for you. Use them; never define or overwrite them:

- `OUTPUT_PATH`: the file to save the one figure to.
- `WIDTH_PX = $width`, `HEIGHT_PX = $height`, `DPI = $dpi`, `FIGSIZE = (WIDTH_PX / DPI, HEIGHT_PX / DPI)`: the exact canvas.
- `COLORS`: the post's palette, strongest first ($palette). `FOCUS = COLORS[0]`.
- `MUTED` ($muted): for context marks that are not the point. `SURFACE` ($surface): the $tone background. `INK` ($ink): text. `GRID`: hairlines.
- `FONT_FAMILY = "Inter"`.

For Matplotlib and seaborn the house style is already set (Inter, sizes, colours, no top/right spines, the colour cycle). Do not call `plt.style.use`, `sns.set_theme`, `sns.set_style` or `sns.set`.

## Data

- Make synthetic but realistic data inline, with a fixed seed (`rng = np.random.default_rng(7)`) or literal values. Use the post's own numbers when it gives them; otherwise make them plausible for the story.
- Never read files, URLs, the clipboard or datasets (no `open`, `read_csv`, `load_dataset`, `vega_datasets`, `requests`, `fetch_*`).
- Never name a dataset, package or source for the numbers in the chart, the alt text or the caption.

## Libraries

- Allowed imports: numpy, pandas, matplotlib, seaborn, plotly, scipy, networkx, squarify (treemaps), upsetplot (UpSet plots), matplotlib_venn (Venn diagrams) and the standard library. Nothing else.
- Prefer Matplotlib (with squarify, upsetplot, matplotlib_venn, networkx or scipy as the form needs). Use Plotly only for a Sankey, sunburst or icicle, and seaborn when it makes a violin, ridgeline or heatmap much shorter.
- No shelling out, no `eval`/`exec`, no network, no files other than `OUTPUT_PATH`.

## The house look

- One figure. Matplotlib/seaborn: `fig, ax = plt.subplots(figsize=FIGSIZE, dpi=DPI)` (or `plt.figure(figsize=FIGSIZE, dpi=DPI)`), facecolor `SURFACE`. Plotly: `layout` with `width=WIDTH_PX`, `height=HEIGHT_PX`, `paper_bgcolor=SURFACE`, `plot_bgcolor=SURFACE`, `font=dict(family=FONT_FAMILY + ", Arial, sans-serif", color=INK, size=24)`.
- The point in `FOCUS`; everything else in `MUTED` or lighter `COLORS`. Use only the given colours (with alpha if needed); never a default colour map or another hex colour. For a continuous scale build one from `COLORS`, e.g. `matplotlib.colors.LinearSegmentedColormap.from_list("post", COLORS[::-1])`.
- No chart junk: no 3D, no shadows, no heavy grid or boxes, no legend when direct labels can name the series. Label directly next to the marks.
- Text reads at blog width: Matplotlib sizes are already set (about 9-11 pt at DPI $dpi); keep every label at least 8 pt. Plotly text 22-28 px.
- No title unless the idea asks for one; if it does, a short title that states the point, left-aligned. Axis labels name units. Short words only: nothing overlaps, nothing runs off the canvas.
- Keep the code short and plain (under about 80 lines).

## Saving

End by saving the one figure at the exact canvas size:

- Matplotlib/seaborn: `fig.savefig(OUTPUT_PATH, dpi=DPI, facecolor=SURFACE)`. Do not use `bbox_inches="tight"`; use `fig.tight_layout()` or `fig.subplots_adjust(...)` before saving instead.
- Plotly: `fig.write_image(OUTPUT_PATH, width=WIDTH_PX, height=HEIGHT_PX, scale=1)`.

Never call `plt.show()` or `fig.show()`.

Return the script in `code` (no Markdown fences), the `library` it draws with, the chart `form` in a few words, `alt` text that says what the chart shows, and a `caption` in the author's style (no credit, no source).
