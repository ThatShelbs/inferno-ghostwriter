This Python script draws one illustrative chart ($form) for a blog post. It only makes the picture; it is not shown in the post.

The current script:
<code>
$code
</code>

What happened or what the author asks:
<problem>
$problem
</problem>
<instruction>
$instruction
</instruction>

Rules (the same as when it was written):
- `OUTPUT_PATH`, `WIDTH_PX`, `HEIGHT_PX`, `DPI`, `FIGSIZE`, `COLORS`, `FOCUS`, `MUTED`, `SURFACE`, `INK`, `GRID` and `FONT_FAMILY` are set before the script runs: use them, never define them. Matplotlib's house style is already set; do not call `plt.style.use` or `sns.set_theme`.
- Synthetic data made inline from a fixed seed or literal values; never read files, URLs or datasets.
- Allowed imports: numpy, pandas, matplotlib, seaborn, plotly, scipy, networkx, squarify, upsetplot, matplotlib_venn and the standard library. No shelling out, no `eval`/`exec`.
- Only the given colours. One figure, saved at the exact canvas: `fig.savefig(OUTPUT_PATH, dpi=DPI, facecolor=SURFACE)` (no `bbox_inches="tight"`), or Plotly's `fig.write_image(OUTPUT_PATH, width=WIDTH_PX, height=HEIGHT_PX, scale=1)`. Never `show()`.
- Change only what is needed: keep the chart idea, the data, the names and the short style.

Keep this alt text and caption unless the change is about them:
<alt>
$alt
</alt>
<caption>
$caption
</caption>

Return the complete script in `code` (no Markdown fences), its `library`, the chart `form`, `alt` and `caption`.
