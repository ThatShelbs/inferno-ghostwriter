# ruff: noqa: F821  (OUTPUT_PATH, FIGSIZE, COLORS... are set by images/pychart.preamble before this runs)
import plotly.graph_objects as go

# Illustrative: where 1,000 support tickets go in a week.
labels = ["Tickets", "Bot answers", "Human triage", "Resolved", "Escalated", "Reopened"]
source = [0, 0, 1, 1, 2, 2, 4]
target = [1, 2, 3, 5, 3, 4, 3]
value = [620, 380, 540, 80, 250, 130, 110]
focus = {1, 3}  # the bot path is the point
node_colors = [FOCUS if i in focus else MUTED for i in range(len(labels))]
link_colors = [
    "rgba(" + ",".join(str(int(FOCUS[k : k + 2], 16)) for k in (1, 3, 5)) + ",0.55)"
    if s == 1 or (s == 0 and t == 1)
    else "rgba(160,160,170,0.35)"
    for s, t in zip(source, target, strict=True)
]
fig = go.Figure(
    go.Sankey(
        arrangement="snap",
        node=dict(label=labels, color=node_colors, pad=28, thickness=26, line=dict(width=0)),
        link=dict(source=source, target=target, value=value, color=link_colors),
    )
)
fig.update_layout(
    width=WIDTH_PX,
    height=HEIGHT_PX,
    paper_bgcolor=SURFACE,
    plot_bgcolor=SURFACE,
    font=dict(family=FONT_FAMILY + ", Arial, sans-serif", color=INK, size=24),
    margin=dict(l=40, r=40, t=40, b=40),
)
fig.write_image(OUTPUT_PATH, width=WIDTH_PX, height=HEIGHT_PX, scale=1)
