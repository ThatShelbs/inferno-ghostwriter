"""The small repository tests and demo mode read instead of going online: a three-notebook mini course with figures, a
data file and a synthetic dataset (generic content: no product names)."""

from __future__ import annotations

import base64
import io
import json
from functools import cache

from PIL import Image, ImageDraw

PALETTE = ("#fcffa4", "#f98e09", "#bc3754", "#57106e", "#000004")


def chart_png(seed: int, width: int = 640, height: int = 400) -> bytes:
    """A plain bar chart picture (stands in for a notebook's plot)."""
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    bars = [(seed * 7 + i * 13) % 9 + 2 for i in range(6)]
    step = width // (len(bars) + 1)
    for i, value in enumerate(bars):
        left = step // 2 + i * step
        draw.rectangle([left, height - 30 - value * 30, left + step // 2, height - 30], fill=PALETTE[(i + seed) % 4])
    draw.line([20, height - 30, width - 20, height - 30], fill="#333333", width=2)
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


def _cell(kind: str, source: str, outputs: list[dict[str, object]] | None = None) -> dict[str, object]:
    cell: dict[str, object] = {"cell_type": kind, "metadata": {}, "source": source.splitlines(keepends=True)}
    if kind == "code":
        cell.update(execution_count=None, outputs=outputs or [])
    return cell


def _picture(seed: int) -> dict[str, object]:
    return {
        "output_type": "display_data",
        "metadata": {},
        "data": {"image/png": base64.b64encode(chart_png(seed)).decode("ascii"), "text/plain": ["<Figure size 640x400>"]},
    }


def _notebook(cells: list[dict[str, object]]) -> str:
    return json.dumps({"cells": cells, "metadata": {"language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}, indent=1)


@cache
def course_files(name: str) -> dict[str, str | bytes]:
    title = name.replace("-", " ").replace("_", " ").strip().title() or "Mini Course"
    return {
        "README.md": (
            f"# {title}\n\nA hands-on mini course in three notebooks: from a first look at the data to a model you can "
            "explain.\n\n## Notebooks\n\n1. `notebooks/01_first_look.ipynb`\n2. `notebooks/02_first_model.ipynb`\n"
            "3. `notebooks/10_going_further.ipynb`\n\n## Data\n\n`datasets/customers.csv` and a synthetic dataset made in "
            "notebook 2.\n"
        ),
        "pyproject.toml": f'[project]\nname = "{name.lower()}"\nversion = "0.1.0"\ndependencies = ["pandas", "numpy"]\n',
        "LICENSE": "MIT License\n\nPermission is hereby granted, free of charge, to any person obtaining a copy...\n",
        "datasets/customers.csv": "customer_id,segment,visits,spend\n1,new,3,42.5\n2,returning,9,180.0\n3,new,1,12.0\n4,loyal,14,310.2\n",
        "images/02_model_lift.png": chart_png(5),
        "notebooks/01_first_look.ipynb": _notebook(
            [
                _cell("markdown", "# A first look at the data\n\nWe load the customer table and see who visits most."),
                _cell("code", 'import pandas as pd\n\ncustomers = pd.read_csv("../datasets/customers.csv")\ncustomers.head()'),
                _cell("markdown", "## Visits by segment\n\nLoyal customers visit far more often."),
                _cell(
                    "code",
                    'ax = customers.groupby("segment")["visits"].mean().plot.bar()\nax.set_title("Visits by segment")',
                    [_picture(1)],
                ),
            ]
        ),
        "notebooks/02_first_model.ipynb": _notebook(
            [
                _cell("markdown", "# A first model\n\nWe make a synthetic dataset so we know the true effect."),
                _cell("code", "import numpy as np\n\nrng = np.random.default_rng(7)\nspend = rng.normal(50, 12, size=500)"),
                _cell("markdown", "## The lift curve\n\n![Lift by decile](../images/02_model_lift.png)"),
                _cell("code", 'fig = plot_lift(spend)\nfig.savefig("../images/02_model_lift.png")'),
            ]
        ),
        "notebooks/10_going_further.ipynb": _notebook(
            [
                _cell("markdown", "# Going further\n\nWhat changes when the data gets messy."),
                _cell("markdown", "## Spend by visit count"),
                _cell("code", 'customers.plot.scatter(x="visits", y="spend")', [_picture(3)]),
            ]
        ),
    }
