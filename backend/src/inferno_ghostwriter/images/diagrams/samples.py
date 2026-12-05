"""Realistic sample content for every diagram template (data-science topics), for the gallery, tests and demo mode."""

from __future__ import annotations

from typing import Any

SAMPLES: dict[str, dict[str, Any]] = {
    "nested_rings": {
        "template": "nested_rings",
        "items": [
            {"label": "Artificial Intelligence"},
            {"label": "Machine Learning"},
            {"label": "Deep Learning"},
            {"label": "Generative AI"},
            {"label": "Large Language Models"},
            {"label": "Your chatbot"},
        ],
        "highlight": 3,
        "alt": "Nested circles: AI contains machine learning, which contains deep learning, generative AI, LLMs and chatbots.",
    },
    "radial_bars": {
        "template": "radial_bars",
        "items": [
            {"label": "Gradient boosting", "value": 91, "note": "Best recall on the holdout set, and it trains in four minutes."},
            {"label": "Random forest", "value": 86},
            {"label": "Logistic regression", "value": 78},
            {"label": "Naive Bayes", "value": 64},
            {"label": "Rules engine", "value": 52},
        ],
        "unit": "%",
        "center": "Recall",
        "highlight": 0,
        "takeaway": "Gradient boosting wins recall by five points over the forest.",
        "alt": "Radial bars comparing the recall of five churn models; gradient boosting leads at 91%.",
    },
    "winner_card": {
        "template": "winner_card",
        "options": [
            {"label": "Bar chart", "glyph": "bars"},
            {"label": "Histogram", "glyph": "bars"},
            {"label": "Radial bars", "glyph": "radial", "note": "Five scores at a glance, and people actually stop scrolling."},
            {"label": "Line chart", "glyph": "line"},
            {"label": "Scatter plot", "glyph": "dots"},
        ],
        "winner": 2,
        "alt": "A radial bar chart card wins with a check mark over four greyed-out standard charts.",
    },
    "pipeline": {
        "template": "pipeline",
        "steps": [
            {"label": "Frame the question", "note": "Write the decision the analysis will change."},
            {"label": "Pull the data", "note": "Query the warehouse; log every filter you apply."},
            {"label": "Build features", "note": "Lags, rolling means and one honest holdout."},
            {"label": "Train & validate", "note": "Time-split cross-validation, never random folds."},
            {"label": "Ship & monitor", "note": "Alert on drift before the dashboard goes stale."},
        ],
        "highlight": 3,
        "edge_labels": ["scoped brief", "raw tables", "feature set", "approved model"],
        "takeaway": "Validation is where forecasts are won or lost: give it the most time.",
        "alt": "Five steps of a forecasting project, from framing the question to monitoring drift.",
    },
    "layer_stack": {
        "template": "layer_stack",
        "layers": [
            {"label": "Dashboards & apps", "note": "Where the business meets the numbers"},
            {"label": "Semantic layer", "note": "One definition of revenue, everywhere"},
            {"label": "Transformation", "note": "Tested SQL models, versioned in git"},
            {"label": "Warehouse", "note": "Cheap storage, elastic compute"},
            {"label": "Ingestion", "note": "Events, CRM and finance feeds land here"},
        ],
        "highlight": 1,
        "takeaway": "The semantic layer is the one that stops two dashboards disagreeing.",
        "alt": "A modern data stack in five layers, from ingestion up to dashboards, with the semantic layer highlighted.",
    },
    "hub_spoke": {
        "template": "hub_spoke",
        "hub": "Customer 360",
        "spokes": [
            {"label": "Finance data", "note": "Invoices and refunds"},
            {"label": "Product events", "note": "Clicks, sessions, feature use"},
            {"label": "Support tickets", "note": "What broke, and how often"},
            {"label": "CRM data", "note": "Deals, owners, stages"},
            {"label": "Marketing", "note": "Campaign touches"},
            {"label": "Surveys", "note": "NPS and free-text answers"},
        ],
        "highlight": 1,
        "edge_labels": ["nightly", "streaming", "hourly", "nightly", "weekly", "monthly"],
        "takeaway": "Product events are the only source that arrives fast enough to act on.",
        "alt": "Six data sources feeding a central Customer 360 view.",
    },
    "matrix_2x2": {
        "template": "matrix_2x2",
        "x_axis": {"name": "Effort to build", "low": "Days", "high": "Quarters"},
        "y_axis": {"name": "Business impact", "low": "Nice to have", "high": "Moves revenue"},
        "quadrants": [
            {"label": "Quick wins", "note": "Ship these first; they buy you trust."},
            {"label": "Big bets", "note": "Worth it with a sponsor and a deadline."},
            {"label": "Fill-ins", "note": "Good for a Friday afternoon."},
            {"label": "Money pits", "note": "Politely say no, with a chart."},
        ],
        "points": [
            {"label": "Churn alerts", "x": 0.22, "y": 0.82},
            {"label": "Pricing model", "x": 0.78, "y": 0.88},
            {"label": "Dashboard refresh", "x": 0.18, "y": 0.28},
            {"label": "Custom data lake", "x": 0.84, "y": 0.18},
        ],
        "highlight": 0,
        "takeaway": "Start top-left: two quick wins pay for the first big bet.",
        "alt": "An effort versus impact matrix placing four analytics projects in quick wins, big bets, fill-ins and money pits.",
    },
    "timeline": {
        "template": "timeline",
        "events": [
            {"when": "2012", "label": "AlexNet", "note": "Deep nets win ImageNet by a mile."},
            {"when": "2014", "label": "GANs", "note": "Two networks learn by arguing."},
            {"when": "2017", "label": "Transformers", "note": "Attention is all you need."},
            {"when": "2018", "label": "BERT", "note": "Pre-train once, fine-tune everywhere."},
            {"when": "2020", "label": "GPT-3", "note": "Few-shot prompting goes mainstream."},
            {"when": "2022", "label": "Chat interfaces", "note": "Everyone's parents try AI."},
        ],
        "highlight": 2,
        "takeaway": "Transformers in 2017 made everything after it possible.",
        "alt": "A timeline of deep learning milestones from 2012 to 2022, with transformers highlighted.",
    },
    "venn": {
        "template": "venn",
        "sets": [
            {"label": "Statistics", "note": "Uncertainty, inference, experiments"},
            {"label": "Programming", "note": "Python, SQL, version control"},
            {"label": "Domain sense", "note": "Knowing which question matters"},
        ],
        "overlap": "Data science",
        "alt": "Three overlapping circles, statistics, programming and domain sense, meeting at data science.",
    },
    "decision_tree": {
        "template": "decision_tree",
        "question": "Can you randomize who gets the change?",
        "branches": [
            {"answer": "Yes", "label": "Run an A/B test", "note": "Random assignment removes the confounders for you."},
            {
                "answer": "No",
                "label": "Is there a clear before and after?",
                "children": [
                    {"answer": "Yes", "label": "Difference-in-differences", "note": "Needs a comparison group with a parallel trend."},
                    {"answer": "No", "label": "Matching", "note": "Pair treated users with look-alikes; say what you could not match."},
                ],
            },
        ],
        "highlight": 0,
        "takeaway": "Randomize whenever you can: every other method is a workaround.",
        "alt": "A decision tree: randomize if you can, otherwise pick difference-in-differences or matching.",
    },
    "before_after": {
        "template": "before_after",
        "before": {
            "title": "Random folds",
            "points": [
                {"label": "Future leaks into training", "note": "March rows help predict February."},
                {"label": "Validation score: 0.94", "note": "Looks great in the notebook."},
                {"label": "Production score: 0.71", "note": "The gap shows up after launch."},
            ],
        },
        "after": {
            "title": "Time-split folds",
            "points": [
                {"label": "Train only on the past", "note": "Every fold predicts later dates."},
                {"label": "Validation score: 0.78", "note": "Lower, and honest."},
                {"label": "Production score: 0.77", "note": "What you tested is what you ship."},
            ],
        },
        "change": "split by date",
        "takeaway": "The honest split scores lower in the notebook and the same in production.",
        "alt": "Random folds against time-split folds: the time split scores lower in validation but holds up in production.",
    },
    "cycle": {
        "template": "cycle",
        "steps": [
            {"label": "Ship a small change", "note": "One prompt edit, one eval set."},
            {"label": "Measure it", "note": "Same 200 cases every time."},
            {"label": "Read the failures", "note": "Ten bad answers teach more than the average."},
            {"label": "Fix the worst one", "note": "Then run the loop again."},
        ],
        "center": "Eval loop",
        "highlight": 2,
        "takeaway": "Reading the failures is the step that makes the next change a good one.",
        "alt": "A four-step evaluation loop: ship, measure, read the failures, fix, and around again.",
    },
    "comparison_table": {
        "template": "comparison_table",
        "options": ["Rules engine", "Gradient boosting", "LLM classifier"],
        "rows": [
            {"label": "Setup time", "cells": ["Days", "Weeks", "Hours"]},
            {"label": "Explains itself", "cells": ["yes", "Partly", "no"]},
            {"label": "Handles new patterns", "cells": ["no", "After retraining", "yes"]},
            {"label": "Cost per 1k calls", "cells": ["$0.01", "$0.02", "$1.40"]},
            {"label": "Recall on the holdout", "cells": ["52%", "91%", "88%"]},
        ],
        "winner": 1,
        "takeaway": "Gradient boosting wins on recall at a fiftieth of the LLM's cost.",
        "alt": "A table comparing a rules engine, gradient boosting and an LLM classifier on five criteria; boosting wins.",
    },
    "funnel": {
        "template": "funnel",
        "stages": [
            {"label": "Opened the dashboard", "value": 1200, "note": "Everyone with a login this quarter"},
            {"label": "Used a filter", "value": 640, "note": "Got past the default view"},
            {"label": "Exported a chart", "value": 210, "note": "Took a number somewhere else"},
            {"label": "Cited it in a decision", "value": 46, "note": "Showed up in a planning doc"},
        ],
        "unit": "",
        "highlight": 3,
        "takeaway": "A dashboard is used when it is cited: only 46 of 1,200 viewers got there.",
        "alt": "A funnel from 1,200 dashboard viewers down to 46 who cited it in a decision.",
    },
    "swimlane": {
        "template": "swimlane",
        "lanes": ["Analyst", "Agent", "Reviewer"],
        "steps": [
            {"label": "Write the brief", "lane": 0},
            {"label": "Draft the query", "lane": 1},
            {"label": "Run the checks", "lane": 1},
            {"label": "Read the diff", "lane": 2},
            {"label": "Approve", "lane": 2},
            {"label": "Ship the report", "lane": 0},
        ],
        "highlight": 3,
        "takeaway": "The agent does the typing; a person still reads every diff.",
        "alt": "Three lanes, analyst, agent and reviewer, with six steps passing between them.",
    },
}

# The list layouts and the largest fills, for the gallery and the capacity tests (not templates of their own).
EXTRAS: dict[str, dict[str, Any]] = {
    "pipeline__list": {**SAMPLES["pipeline"], "layout": "list"},
    "timeline__list": {**SAMPLES["timeline"], "layout": "list"},
    "pipeline__eight": {
        "template": "pipeline",
        "steps": [
            {"label": "Frame the question", "note": "Write the decision the analysis will change."},
            {"label": "Pull the data", "note": "Query the warehouse; log every filter you apply."},
            {"label": "Profile it", "note": "Nulls, duplicates and the one column nobody trusts."},
            {"label": "Build features", "note": "Lags, rolling means and one honest holdout."},
            {"label": "Train", "note": "Start with the boring baseline."},
            {"label": "Validate", "note": "Time-split cross-validation, never random folds."},
            {"label": "Ship", "note": "Behind a flag, to one team first."},
            {"label": "Monitor", "note": "Alert on drift before the dashboard goes stale."},
        ],
        "highlight": 5,
        "takeaway": "Eight steps, and validation is still the one that decides the outcome.",
    },
    "decision_tree__flat": {
        "template": "decision_tree",
        "question": "How many rows do you have?",
        "branches": [
            {"answer": "Under 10k", "label": "Use a spreadsheet", "note": "Fast, and everyone can read it."},
            {"answer": "Up to 10M", "label": "Use a local database", "note": "One file, real SQL, no server."},
            {"answer": "More", "label": "Use the warehouse", "note": "Pay for compute only when you query."},
        ],
        "highlight": 1,
    },
    "decision_tree__full": {
        "template": "decision_tree",
        "question": "What kind of answer do you need?",
        "branches": [
            {
                "answer": "A number",
                "label": "Is the data labeled?",
                "children": [
                    {"answer": "Yes", "label": "Regression", "note": "Start linear, then try boosting."},
                    {"answer": "No", "label": "Forecast from history", "note": "Seasonal naive is the bar to beat."},
                ],
            },
            {
                "answer": "A category",
                "label": "More than two classes?",
                "children": [
                    {"answer": "Yes", "label": "Multiclass model", "note": "Check each class's recall, not the average."},
                    {"answer": "No", "label": "Logistic regression", "note": "Calibrated and easy to explain."},
                ],
            },
            {
                "answer": "A grouping",
                "label": "Do you know how many?",
                "children": [
                    {"answer": "Yes", "label": "K-means", "note": "Scale the features first."},
                    {"answer": "No", "label": "HDBSCAN", "note": "Finds the count and the noise."},
                ],
            },
        ],
        "highlight": 3,
        "takeaway": "Most business questions end at logistic regression: start there.",
    },
    "cycle__six": {
        "template": "cycle",
        "steps": [
            {"label": "Plan", "note": "Name the one metric that should move."},
            {"label": "Collect", "note": "Log the events the metric needs."},
            {"label": "Model", "note": "The simplest thing that could work."},
            {"label": "Evaluate", "note": "Against last quarter's holdout."},
            {"label": "Deploy", "note": "Shadow mode before real traffic."},
            {"label": "Observe", "note": "Drift, latency and complaints."},
        ],
        "center": "ML lifecycle",
        "highlight": 3,
    },
    "cycle__three": {
        "template": "cycle",
        "steps": [
            {"label": "Build", "note": "The smallest version a user can touch."},
            {"label": "Measure", "note": "Did the number you named move?"},
            {"label": "Learn", "note": "Keep it, change it or kill it."},
        ],
        "center": "Lean loop",
        "highlight": 1,
    },
    "comparison_table__two": {
        "template": "comparison_table",
        "options": ["Batch", "Streaming"],
        "rows": [
            {"label": "Freshness", "cells": ["Hours", "Seconds"]},
            {"label": "Easy to debug", "cells": ["yes", "no"]},
        ],
        "winner": None,
    },
    "comparison_table__full": {
        "template": "comparison_table",
        "options": ["Spreadsheet", "Notebook", "Dashboard", "Data app"],
        "rows": [
            {"label": "Time to first chart", "cells": ["Minutes", "Minutes", "Days", "Weeks"]},
            {"label": "Reproducible", "cells": ["no", "yes", "yes", "yes"]},
            {"label": "Readers can explore", "cells": ["yes", "no", "yes", "yes"]},
            {"label": "Needs an engineer", "cells": ["no", "no", "Sometimes", "yes"]},
            {"label": "Survives a handover", "cells": ["no", "Partly", "yes", "yes"]},
            {"label": "Best for", "cells": ["A quick look", "Analysis", "Monitoring", "Decisions"]},
        ],
        "winner": 2,
        "takeaway": "A dashboard is the first tool on the list that survives a handover.",
    },
    "funnel__plain": {
        "template": "funnel",
        "stages": [
            {"label": "Ideas pitched", "note": "Everything anyone asked for"},
            {"label": "Scoped", "note": "Has an owner and a deadline"},
            {"label": "Prototyped", "note": "Ran once on real data"},
            {"label": "In production", "note": "Someone would notice if it broke"},
            {"label": "Still used", "note": "After the first quarter"},
            {"label": "Changed a decision", "note": "The only stage that pays"},
        ],
        "highlight": 5,
    },
    "before_after__five": {
        "template": "before_after",
        "before": {
            "title": "Manual report",
            "points": [
                {"label": "Export five CSVs"},
                {"label": "Paste into a workbook"},
                {"label": "Fix the broken lookups"},
                {"label": "Screenshot the charts"},
                {"label": "Email it on Monday"},
            ],
        },
        "after": {
            "title": "Scheduled notebook",
            "points": [
                {"label": "One query, versioned"},
                {"label": "Runs at 6 a.m."},
                {"label": "Tests fail loudly"},
                {"label": "Charts render themselves"},
                {"label": "Posted before standup"},
            ],
        },
        "change": "automate it",
    },
    "swimlane__two": {
        "template": "swimlane",
        "lanes": ["You", "The model"],
        "steps": [{"label": "Ask", "lane": 0}, {"label": "Answer", "lane": 1}, {"label": "Check it", "lane": 0}],
        "highlight": 2,
    },
    "swimlane__four": {
        "template": "swimlane",
        "lanes": ["Product", "Data science", "Engineering", "Legal"],
        "steps": [
            {"label": "Define the metric", "lane": 0},
            {"label": "Design the test", "lane": 1},
            {"label": "Review the data use", "lane": 3},
            {"label": "Build the flag", "lane": 2},
            {"label": "Read the results", "lane": 1},
            {"label": "Decide", "lane": 0},
        ],
        "highlight": 4,
        "takeaway": "Legal sits in the middle of the flow, not at the end of it.",
    },
    "timeline__eight": {
        "template": "timeline",
        "events": [
            {"when": "Week 1", "label": "Kickoff", "note": "Agree the question."},
            {"when": "Week 2", "label": "Data access", "note": "The slow part."},
            {"when": "Week 3", "label": "First look", "note": "Charts, no models."},
            {"when": "Week 4", "label": "Baseline", "note": "The number to beat."},
            {"when": "Week 5", "label": "Model", "note": "Two candidates."},
            {"when": "Week 6", "label": "Review", "note": "Stakeholders poke holes."},
            {"when": "Week 7", "label": "Pilot", "note": "One region."},
            {"when": "Week 8", "label": "Rollout", "note": "Everyone, with a rollback."},
        ],
        "highlight": 1,
    },
}

__all__ = ["EXTRAS", "SAMPLES"]
