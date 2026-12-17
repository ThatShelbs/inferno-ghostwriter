# ruff: noqa: F821  (OUTPUT_PATH, FIGSIZE, COLORS... are set by images/pychart.preamble before this runs)
import matplotlib.pyplot as plt
import squarify

# Illustrative: where a model's inference bill goes.
parts = {"Long prompts": 46, "Retries": 18, "Embeddings": 12, "Evals": 10, "Logging": 8, "Other": 6}
labels = [f"{name}\n{share}%" for name, share in parts.items()]
colors = [FOCUS] + [MUTED] * (len(parts) - 1)
fig, ax = plt.subplots(figsize=FIGSIZE, dpi=DPI)
squarify.plot(sizes=list(parts.values()), label=labels, color=colors, pad=True, ax=ax, text_kwargs={"color": SURFACE, "fontsize": 11})
ax.axis("off")
fig.tight_layout()
fig.savefig(OUTPUT_PATH, dpi=DPI, facecolor=SURFACE)
