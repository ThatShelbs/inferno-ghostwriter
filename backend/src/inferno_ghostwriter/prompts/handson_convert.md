A chart in this blog post was drawn from made-up (illustrative) numbers. The author wants it drawn from a REAL dataset instead, by a short Python example the reader can run, and the picture will be made by running that exact code.

What the chart is for: $purpose
What the chart shows: $brief

The text around the image (the example will sit right above it):
<context>
$context
</context>
$libraries
The author's note: $instruction

Rules:
- One complete script, top to bottom, that loads a real public dataset the reader gets with one import or built-in loader (for example `vega_datasets`, or a library's own sample data; never an invented file path or URL), and draws ONE chart that makes the same point as the text. Pick a dataset that really fits the point; if none does, pick the closest honest one and make the chart say what it truly shows.
- Keep it short and readable: the reader sees this code in the post. Use the libraries named above when given, else the one the post already uses, else Altair or Plotly Express.
- End with the call that shows the chart (`plt.show()`, `fig.show()`, `chart.show()`, `show(p)`).
- Allowed imports: the standard library, pandas, numpy, matplotlib, seaborn, plotly, altair, bokeh, vega_datasets, scipy, scikit-learn, statsmodels.
- `lead_in` is one sentence introducing the example in the author's voice. It names the dataset and ends with a period (not a colon), because the code block follows it directly.

Return the script in `code` (no Markdown fences), the lead-in in `lead_in`, and one plain sentence in `summary`.
