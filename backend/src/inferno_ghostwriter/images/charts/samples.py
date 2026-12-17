"""One realistic fill per chart recipe (data-science and AI topics), for the gallery, tests and demo mode.

The numbers are invented for illustration, and every sample says so (``data_is_illustrative``).
"""

from __future__ import annotations

from typing import Any

from inferno_ghostwriter.images.charts.specs import ChartRecipe


def _rows(*rows: tuple[Any, ...]) -> list[dict[str, Any]]:
    out = []
    for row in rows:
        label, value, *rest = row
        out.append({"label": label, "value": value, "series": rest[0] if rest else "", "note": rest[1] if len(rest) > 1 else ""})
    return out


SAMPLES: dict[str, dict[str, Any]] = {
    "ranked_bar": {
        "recipe": "ranked_bar",
        "data": _rows(
            ("Batch inference", 41),
            ("Self-hosted 8B", 118),
            ("Hosted API (EU)", 264),
            ("Hosted API (US)", 212),
            ("Serverless GPU", 655),
            ("CPU fallback", 1430),
        ),
        "unit": "ms",
        "highlight": ["Self-hosted 8B"],
        "annotation": "Fast enough for autocomplete, at a tenth of the bill",
        "title": "The small model on our own GPUs answered in 118 ms",
        "subtitle": "Median latency per request, 2,000 production prompts",
        "data_is_illustrative": True,
        "alt": "Ranked bars of median latency by serving option; the self-hosted 8B model answers in 118 ms, second only to batch.",
    },
    "lollipop": {
        "recipe": "lollipop",
        "data": _rows(
            ("Exact match", 0.42),
            ("BLEU", 0.31),
            ("ROUGE-L", 0.38),
            ("BERTScore", 0.55),
            ("LLM judge (no rubric)", 0.61),
            ("LLM judge + rubric", 0.83),
            ("Pairwise judge", 0.78),
            ("Human spot check", 0.91),
        ),
        "highlight": ["LLM judge + rubric"],
        "title": "A rubric turns an LLM judge into a trustworthy one",
        "subtitle": "Correlation with expert ratings (Spearman), 400 graded answers",
        "data_is_illustrative": True,
        "alt": "Lollipop chart of how well each evaluation metric agrees with experts; the LLM judge with a rubric reaches 0.83.",
    },
    "line_annotated": {
        "recipe": "line_annotated",
        "data": [
            *[
                {"label": w, "value": v, "series": "Hybrid search"}
                for w, v in zip(
                    ["Wk 1", "Wk 2", "Wk 3", "Wk 4", "Wk 5", "Wk 6", "Wk 7", "Wk 8"], [61, 63, 64, 71, 78, 80, 81, 83], strict=True
                )
            ],
            *[
                {"label": w, "value": v, "series": "Vector only"}
                for w, v in zip(
                    ["Wk 1", "Wk 2", "Wk 3", "Wk 4", "Wk 5", "Wk 6", "Wk 7", "Wk 8"], [60, 62, 62, 63, 64, 63, 65, 64], strict=True
                )
            ],
            *[
                {"label": w, "value": v, "series": "Keyword only"}
                for w, v in zip(
                    ["Wk 1", "Wk 2", "Wk 3", "Wk 4", "Wk 5", "Wk 6", "Wk 7", "Wk 8"], [52, 52, 53, 53, 54, 53, 54, 55], strict=True
                )
            ],
        ],
        "unit": "%",
        "highlight": ["Hybrid search", "Wk 4"],
        "annotation": "Re-ranker shipped: answers start citing the right page",
        "title": "Hybrid search pulled away the week the re-ranker shipped",
        "subtitle": "Share of answers grounded in the right document, weekly",
        "data_is_illustrative": True,
        "alt": "Three lines of weekly grounding rate; hybrid search climbs from 61% to 83% after the re-ranker ships in week 4.",
    },
    "slope": {
        "recipe": "slope",
        "data": [
            {"label": label, "value": v, "series": period}
            for label, a, b in (
                ("Writing SQL", 34, 9),
                ("Cleaning data", 28, 21),
                ("Building features", 18, 14),
                ("Reviewing AI output", 2, 23),
                ("Talking to stakeholders", 18, 33),
            )
            for period, v in (("2023", a), ("2025", b))
        ],
        "unit": "%",
        "highlight": ["Reviewing AI output"],
        "title": "Reviewing AI output went from a rounding error to a quarter of the week",
        "subtitle": "Share of an analyst's week, team survey",
        "data_is_illustrative": True,
        "alt": "Slope chart of how analysts split their week in 2023 vs 2025; reviewing AI output rises from 2% to 23%.",
    },
    "dumbbell": {
        "recipe": "dumbbell",
        "data": [
            {"label": label, "value": v, "series": s}
            for label, a, b in (
                ("Invoice fields", 71, 94),
                ("Support intent", 64, 88),
                ("SQL generation", 52, 61),
                ("Medical codes", 38, 79),
                ("Contract clauses", 58, 74),
            )
            for s, v in (("Base model", a), ("Fine-tuned", b))
        ],
        "unit": "%",
        "highlight": ["Medical codes"],
        "annotation": "Narrow vocabularies gain the most from 2,000 labeled examples",
        "title": "Fine-tuning helped most where the jargon was thickest",
        "subtitle": "Task accuracy on a held-out set, base vs fine-tuned 8B model",
        "data_is_illustrative": True,
        "alt": "Dumbbell chart of accuracy before and after fine-tuning for five tasks; medical codes jump from 38% to 79%.",
    },
    "stacked_100": {
        "recipe": "stacked_100",
        "data": [
            {"label": label, "value": v, "series": s}
            for label, parts in (
                ("Junior DS", (38, 30, 14, 18)),
                ("Senior DS", (22, 24, 26, 28)),
                ("ML engineer", (12, 18, 50, 20)),
                ("Analytics lead", (8, 10, 12, 70)),
            )
            for s, v in zip(("Data prep", "Modeling", "Deployment", "Meetings"), parts, strict=True)
        ],
        "unit": "%",
        "highlight": ["Meetings"],
        "title": "The more senior the title, the more of the week is meetings",
        "subtitle": "Share of working hours by activity, time-tracking sample",
        "data_is_illustrative": True,
        "alt": "100% stacked bars of how four data roles spend their week; meetings grow from 18% for juniors to 70% for leads.",
    },
    "diverging": {
        "recipe": "diverging",
        "data": [
            {"label": label, "value": v, "series": s}
            for label, parts in (
                ("It saves me time", (-6, -10, 44, 30)),
                ("I trust its SQL", (-18, -27, 35, 9)),
                ("It explains code well", (-5, -12, 48, 22)),
                ("It writes good tests", (-21, -30, 33, 6)),
                ("I'd pay for it myself", (-25, -20, 30, 12)),
            )
            for s, v in zip(("Strongly disagree", "Disagree", "Agree", "Strongly agree"), parts, strict=True)
        ],
        "unit": "%",
        "highlight": ["I trust its SQL"],
        "title": "Analysts love the speed, not the SQL",
        "subtitle": "Share of 312 analysts who agree or disagree",
        "data_is_illustrative": True,
        "alt": "Diverging bars of survey answers about an AI coding assistant; 74% say it saves time, but 45% distrust its SQL.",
    },
    "small_multiples": {
        "recipe": "small_multiples",
        "data": [
            {"label": m, "value": v, "series": s}
            for s, values in (
                ("Chat", (120, 135, 150, 170, 190, 205)),
                ("Code review", (20, 34, 60, 95, 140, 210)),
                ("Search", (80, 82, 85, 83, 88, 90)),
                ("Summaries", (60, 58, 55, 52, 50, 47)),
                ("Agents", (5, 9, 18, 35, 70, 128)),
                ("Translation", (40, 41, 43, 42, 44, 45)),
            )
            for m, v in zip(("Jan", "Feb", "Mar", "Apr", "May", "Jun"), values, strict=True)
        ],
        "unit": "k",
        "highlight": ["Agents"],
        "title": "Agents went from a rounding error to our third-biggest workload",
        "subtitle": "Monthly LLM requests by use case (thousands)",
        "data_is_illustrative": True,
        "alt": "Six small line charts of monthly requests per use case; agent traffic grows from 5k to 128k in six months.",
    },
    "heatmap": {
        "recipe": "heatmap",
        "data": [
            {"label": model, "value": v, "series": task}
            for model, values in (
                ("Large frontier", (92, 88, 81, 95, 74)),
                ("Mid-size open", (84, 71, 62, 90, 58)),
                ("Small open 8B", (71, 52, 40, 83, 37)),
                ("Fine-tuned 8B", (79, 91, 44, 86, 41)),
            )
            for task, v in zip(("Q&A", "Extraction", "Reasoning", "Summaries", "Coding"), values, strict=True)
        ],
        "unit": "%",
        "highlight": ["Fine-tuned 8B", "Extraction"],
        "title": "A fine-tuned 8B model beats the frontier on extraction",
        "subtitle": "Pass rate on our internal eval suite, by model and task",
        "data_is_illustrative": True,
        "alt": "Heatmap of pass rates for four models across five tasks; the fine-tuned 8B model scores 91% on extraction.",
    },
    "bullet": {
        "recipe": "bullet",
        "data": [
            *_rows(
                ("Answer accuracy", 87),
                ("Answer accuracy", 90, "target"),
                ("Citation rate", 94),
                ("Citation rate", 85, "target"),
                ("Refusal precision", 72),
                ("Refusal precision", 80, "target"),
                ("Latency under 2 s", 96),
                ("Latency under 2 s", 95, "target"),
            )
        ],
        "unit": "%",
        "highlight": ["Refusal precision"],
        "annotation": "Refusals are the one metric still well short of the bar",
        "title": "Three of four launch metrics are at the bar; refusals are not",
        "subtitle": "Eval results vs the launch target, release candidate 3",
        "data_is_illustrative": True,
        "alt": "Bullet chart of four eval metrics against their launch targets; refusal precision is 72% against a target of 80%.",
    },
    "waterfall": {
        "recipe": "waterfall",
        "data": _rows(
            ("Naive prompt", 4.20, "total"),
            ("Prompt caching", -1.65),
            ("Shorter context", -0.85),
            ("Smaller model for routing", -0.62),
            ("Added re-ranker", 0.18),
            ("Batching", -0.31),
            ("Final cost", 0.95, "total"),
        ),
        "unit": "$",
        "highlight": ["Prompt caching"],
        "title": "Caching did more for the bill than every other change combined",
        "subtitle": "Cost per 1,000 support answers, in dollars",
        "data_is_illustrative": True,
        "alt": "Waterfall from $4.20 to $0.95 per thousand answers; prompt caching cuts $1.65, the re-ranker adds $0.18.",
    },
    "waffle": {
        "recipe": "waffle",
        "data": _rows(
            ("Succeeded first try", 58),
            ("Succeeded after retry", 17),
            ("Wrong tool call", 14),
            ("Timed out", 7),
            ("Gave up", 4),
        ),
        "unit": "%",
        "highlight": ["Wrong tool call"],
        "title": "One agent run in seven fails on a wrong tool call",
        "subtitle": "Outcome of 1,000 agent runs on the support benchmark",
        "data_is_illustrative": True,
        "alt": "Waffle of 100 squares for agent run outcomes; 58 succeed first try and 14 fail on a wrong tool call.",
    },
}

CAPTIONS: dict[str, str] = {
    "ranked_bar": "Median latency by serving option",
    "lollipop": "How well each eval metric tracks the experts",
    "line_annotated": "Grounding rate, week by week",
    "slope": "Where an analyst's week goes, then and now",
    "dumbbell": "Accuracy before and after fine-tuning",
    "stacked_100": "Where the hours go, by role",
    "diverging": "What analysts think of their AI assistant",
    "small_multiples": "Requests per use case",
    "heatmap": "Pass rate by model and task",
    "bullet": "Launch metrics vs target",
    "waterfall": "From $4.20 to $0.95 per thousand answers",
    "waffle": "Outcomes of 1,000 agent runs",
}


def sample(recipe_id: str) -> ChartRecipe:
    return ChartRecipe.model_validate(SAMPLES[recipe_id])


def design_payload(prompt: str = "") -> dict[str, Any]:
    """A ``ChartRecipeDesign`` answer for demo mode: the sample whose id the prompt asks to fill, else ranked bars."""
    chosen = next((rid for rid in SAMPLES if f"Fill the `{rid}` chart" in prompt), "ranked_bar")
    return {"chart": SAMPLES[chosen], "caption": CAPTIONS[chosen]}
