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
    "architecture": {
        "template": "architecture",
        "zones": [
            {
                "label": "Client",
                "components": [
                    {"id": "app", "label": "Chat app", "note": "Web and mobile", "icon": "browser"},
                    {"id": "user", "label": "Analyst", "note": "Asks in plain words", "icon": "user"},
                ],
            },
            {
                "label": "Your cloud",
                "components": [
                    {"id": "api", "label": "Answer API", "note": "Auth, rate limits", "icon": "api"},
                    {"id": "agent", "label": "Agent", "note": "Plans, calls tools", "icon": "agent"},
                    {"id": "vectors", "label": "Vector store", "note": "2M chunks of docs", "icon": "vector_store"},
                ],
            },
            {
                "label": "Providers",
                "components": [
                    {"id": "llm", "label": "LLM", "note": "Writes the answer", "icon": "sparkle"},
                    {"id": "warehouse", "label": "Warehouse", "note": "Sales tables", "icon": "warehouse"},
                ],
            },
        ],
        "links": [
            {"from_id": "user", "to_id": "app", "label": "question"},
            {"from_id": "app", "to_id": "api", "label": "request"},
            {"from_id": "api", "to_id": "agent"},
            {"from_id": "agent", "to_id": "vectors", "label": "search"},
            {"from_id": "agent", "to_id": "llm", "label": "prompt + chunks"},
            {"from_id": "agent", "to_id": "warehouse", "label": "SQL", "dashed": True},
        ],
        "highlight_path": ["app", "api", "agent", "llm"],
        "takeaway": "The agent sits in your cloud: the model only ever sees the chunks it picked.",
        "alt": "An architecture diagram: a chat app calls an answer API and an agent in your cloud, which searches a "
        "vector store and prompts an LLM.",
    },
    "flowchart": {
        "template": "flowchart",
        "nodes": [
            {"id": "start", "label": "New model", "shape": "start"},
            {"id": "eval", "label": "Run the eval suite", "note": "400 graded prompts", "icon": "checklist"},
            {"id": "pass", "label": "Beats the baseline?", "shape": "decision"},
            {"id": "fix", "label": "Fix the prompts", "note": "Read the failures first", "icon": "pencil"},
            {"id": "ship", "label": "Ship behind a flag", "note": "5% of traffic", "icon": "toggle"},
            {"id": "end", "label": "Live", "shape": "end"},
        ],
        "edges": [
            {"from_id": "start", "to_id": "eval"},
            {"from_id": "eval", "to_id": "pass"},
            {"from_id": "pass", "to_id": "ship", "label": "Yes"},
            {"from_id": "pass", "to_id": "fix", "label": "No"},
            {"from_id": "fix", "to_id": "eval", "label": "Retry"},
            {"from_id": "ship", "to_id": "end"},
        ],
        "highlight": "pass",
        "takeaway": "Nothing ships until it beats the baseline on the same 400 prompts.",
        "alt": "A flowchart: a new model runs the eval suite; if it beats the baseline it ships behind a flag, otherwise "
        "the prompts are fixed and the eval runs again.",
    },
    "sequence_diagram": {
        "template": "sequence_diagram",
        "actors": [
            {"label": "User", "icon": "user"},
            {"label": "Agent", "icon": "agent"},
            {"label": "Vector store", "icon": "vector_store"},
            {"label": "LLM", "icon": "sparkle"},
        ],
        "messages": [
            {"from_id": 0, "to_id": 1, "label": "Why did churn rise?"},
            {"from_id": 1, "to_id": 2, "label": "search(churn, Q3)"},
            {"from_id": 2, "to_id": 1, "label": "Top 5 chunks", "reply": True},
            {"from_id": 1, "to_id": 3, "label": "Prompt + chunks"},
            {"from_id": 3, "to_id": 1, "label": "Draft answer", "reply": True},
            {"from_id": 1, "to_id": 1, "label": "Check citations"},
            {"from_id": 1, "to_id": 0, "label": "Answer with sources", "reply": True},
        ],
        "highlight": 3,
        "takeaway": "One question, two round trips: retrieval first, then the model.",
        "alt": "A sequence diagram of a RAG request: the user asks the agent, the agent searches the vector store, "
        "prompts the LLM, checks citations and answers.",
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
    # Icons on the items of the templates that draw them (``Item.icon``).
    "pipeline__icons": {
        **SAMPLES["pipeline"],
        "steps": [
            {**step, "icon": icon}
            for step, icon in zip(SAMPLES["pipeline"]["steps"], ["question", "database", "sliders", "checklist", "rocket"], strict=True)
        ],
    },
    "pipeline__list_icons": {
        **SAMPLES["pipeline"],
        "layout": "list",
        "steps": [
            {**step, "icon": icon}
            for step, icon in zip(SAMPLES["pipeline"]["steps"], ["question", "database", "sliders", "checklist", "rocket"], strict=True)
        ],
    },
    "cycle__icons": {
        "template": "cycle",
        "steps": [
            {"label": "Collect feedback", "note": "Thumbs and comments", "icon": "chat"},
            {"label": "Label failures", "note": "Fifty a week, by hand", "icon": "tag"},
            {"label": "Update the eval", "note": "Every failure becomes a test", "icon": "checklist"},
            {"label": "Ship a new prompt", "note": "Only if the eval improves", "icon": "rocket"},
        ],
        "center": "The eval loop",
        "highlight": 2,
    },
    "hub_spoke__icons": {
        "template": "hub_spoke",
        "hub": "Agent",
        "spokes": [
            {"label": "Search", "icon": "search"},
            {"label": "SQL", "icon": "database"},
            {"label": "Python", "icon": "code"},
            {"label": "Memory", "icon": "memory"},
            {"label": "Email", "icon": "mail"},
        ],
        "highlight": 1,
    },
    "layer_stack__icons": {
        "template": "layer_stack",
        "layers": [
            {"label": "Apps", "note": "Chat, reports, alerts", "icon": "browser"},
            {"label": "Agents", "note": "Plan and call tools", "icon": "agent"},
            {"label": "Models", "note": "Hosted and fine-tuned", "icon": "neural_net"},
            {"label": "Data platform", "note": "Warehouse and vector store", "icon": "warehouse"},
        ],
        "highlight": 1,
    },
    "swimlane__icons": {
        "template": "swimlane",
        "lanes": ["Analyst", "Agent", "Reviewer"],
        "steps": [
            {"label": "Write the brief", "lane": 0, "icon": "pencil"},
            {"label": "Draft the query", "lane": 1, "icon": "code"},
            {"label": "Run the checks", "lane": 1, "icon": "checklist"},
            {"label": "Read the diff", "lane": 2, "icon": "eye"},
            {"label": "Ship the report", "lane": 0, "icon": "send"},
        ],
        "highlight": 3,
    },
    "before_after__icons": {
        "template": "before_after",
        "before": {
            "title": "Before",
            "points": [
                {"label": "Weekly batch", "note": "Numbers a week old", "icon": "calendar"},
                {"label": "Manual checks", "note": "Someone eyeballs a chart", "icon": "eye"},
                {"label": "One big model", "note": "Retrained twice a year", "icon": "neural_net"},
            ],
        },
        "after": {
            "title": "After",
            "points": [
                {"label": "Streaming", "note": "Fresh within minutes", "icon": "stream"},
                {"label": "Automated evals", "note": "Every change is tested", "icon": "checklist"},
                {"label": "Small models", "note": "Retrained every night", "icon": "loop"},
            ],
        },
        "change": "Six weeks",
    },
    "timeline__icons": {
        "template": "timeline",
        "events": [
            {"when": "2017", "label": "Transformers", "note": "Attention is all it takes", "icon": "bulb"},
            {"when": "2020", "label": "Scale", "note": "Bigger models, better text", "icon": "expand"},
            {"when": "2022", "label": "Chat", "note": "Everyone tries it", "icon": "chat"},
            {"when": "2024", "label": "Agents", "note": "Models that use tools", "icon": "agent"},
        ],
        "highlight": 3,
    },
    # The new templates at their smallest and largest.
    "architecture__two": {
        "template": "architecture",
        "zones": [
            {"label": "Your laptop", "components": [{"id": "nb", "label": "Notebook", "icon": "notebook"}]},
            {"label": "Model API", "components": [{"id": "llm", "label": "LLM", "icon": "sparkle"}]},
        ],
        "links": [{"from_id": "nb", "to_id": "llm", "label": "prompt"}],
        "highlight_path": ["nb", "llm"],
    },
    "architecture__full": {
        "template": "architecture",
        "title": "Where the answer comes from",
        "zones": [
            {
                "label": "Sources",
                "note": "What the company already has",
                "components": [
                    {"id": "crm", "label": "CRM", "note": "Accounts, deals", "icon": "briefcase"},
                    {"id": "docs", "label": "Docs", "note": "Wikis and PDFs", "icon": "document"},
                    {"id": "events", "label": "Events", "note": "Clicks, 40M a day", "icon": "stream"},
                ],
            },
            {
                "label": "Data platform",
                "note": "Loaded every hour",
                "components": [
                    {"id": "lake", "label": "Data lake", "note": "Raw files", "icon": "data_lake"},
                    {"id": "dw", "label": "Warehouse", "note": "Modeled tables", "icon": "warehouse"},
                    {"id": "embed", "label": "Embedder", "note": "Chunks to vectors", "icon": "embedding"},
                    {"id": "vec", "label": "Vector store", "note": "Nearest-neighbor index", "icon": "vector_store"},
                    {"id": "cache", "label": "Cache", "note": "Answers for an hour", "icon": "cache"},
                ],
            },
            {
                "label": "AI services",
                "note": "Behind one gateway",
                "components": [
                    {"id": "agent", "label": "Agent", "note": "Plans the steps", "icon": "agent"},
                    {"id": "llm", "label": "LLM", "note": "Hosted model", "icon": "sparkle"},
                    {"id": "guard", "label": "Guardrails", "note": "PII and policy checks", "icon": "shield"},
                ],
            },
            {
                "label": "People",
                "note": "Where answers land",
                "components": [
                    {"id": "dash", "label": "Dashboard", "note": "Weekly review", "icon": "dashboard"},
                    {"id": "chat", "label": "Chat", "note": "Ask anything", "icon": "chat"},
                ],
            },
        ],
        "links": [
            {"from_id": "crm", "to_id": "dw", "label": "nightly"},
            {"from_id": "events", "to_id": "lake", "label": "stream"},
            {"from_id": "lake", "to_id": "dw"},
            {"from_id": "docs", "to_id": "embed", "label": "chunks"},
            {"from_id": "embed", "to_id": "vec"},
            {"from_id": "chat", "to_id": "agent", "label": "question"},
            {"from_id": "agent", "to_id": "vec", "label": "search"},
            {"from_id": "agent", "to_id": "llm", "label": "prompt"},
            {"from_id": "llm", "to_id": "guard", "dashed": True},
            {"from_id": "dw", "to_id": "dash", "label": "metrics"},
        ],
        "highlight_path": ["chat", "agent", "vec"],
        "takeaway": "Every answer starts in the vector store, so its freshness is the answer's freshness.",
    },
    "flowchart__three": {
        "template": "flowchart",
        "nodes": [
            {"id": "q", "label": "Question", "shape": "start"},
            {"id": "a", "label": "Retrieve, then answer", "icon": "doc_search"},
            {"id": "e", "label": "Answer with sources", "shape": "end"},
        ],
        "edges": [{"from_id": "q", "to_id": "a"}, {"from_id": "a", "to_id": "e"}],
        "highlight": "a",
    },
    "flowchart__full": {
        "template": "flowchart",
        "nodes": [
            {"id": "start", "label": "Question arrives", "shape": "start"},
            {"id": "classify", "label": "Classify the intent", "note": "A small, fast model", "icon": "tag"},
            {"id": "route", "label": "Which kind?", "shape": "decision"},
            {"id": "faq", "label": "Answer from the FAQ", "note": "Cached, no model call", "icon": "cache"},
            {"id": "search", "label": "Search the docs", "note": "Top 5 chunks", "icon": "doc_search"},
            {"id": "sql", "label": "Query the warehouse", "note": "Read-only role", "icon": "warehouse"},
            {"id": "draft", "label": "Draft the answer", "note": "Cite every source", "icon": "pencil"},
            {"id": "check", "label": "Grounded?", "shape": "decision"},
            {"id": "human", "label": "Hand to a person", "note": "With the draft attached", "icon": "user"},
            {"id": "send", "label": "Send the answer", "shape": "end"},
        ],
        "edges": [
            {"from_id": "start", "to_id": "classify"},
            {"from_id": "classify", "to_id": "route"},
            {"from_id": "route", "to_id": "faq", "label": "FAQ"},
            {"from_id": "route", "to_id": "search", "label": "How-to"},
            {"from_id": "route", "to_id": "sql", "label": "Numbers"},
            {"from_id": "faq", "to_id": "send"},
            {"from_id": "search", "to_id": "draft"},
            {"from_id": "sql", "to_id": "draft"},
            {"from_id": "draft", "to_id": "check"},
            {"from_id": "check", "to_id": "send", "label": "Yes"},
            {"from_id": "check", "to_id": "search", "label": "No"},
            {"from_id": "check", "to_id": "human", "label": "Twice"},
            {"from_id": "human", "to_id": "send"},
            {"from_id": "sql", "to_id": "human", "label": "Fails"},
        ],
        "highlight": "check",
        "takeaway": "Every answer is checked against its sources; two misses and a person takes over.",
    },
    "sequence_diagram__two": {
        "template": "sequence_diagram",
        "actors": [{"label": "Notebook"}, {"label": "Model API"}],
        "messages": [
            {"from_id": "Notebook", "to_id": "Model API", "label": "Prompt"},
            {"from_id": "Model API", "to_id": "Model API", "label": "Think"},
            {"from_id": "Model API", "to_id": "Notebook", "label": "Answer", "reply": True},
        ],
        "highlight": 0,
    },
    "sequence_diagram__full": {
        "template": "sequence_diagram",
        "title": "One support ticket, end to end",
        "actors": [
            {"label": "Customer", "icon": "user"},
            {"label": "Agent", "icon": "agent"},
            {"label": "Search tool", "icon": "search"},
            {"label": "LLM", "icon": "sparkle"},
            {"label": "Support lead", "icon": "team"},
        ],
        "messages": [
            {"from_id": 0, "to_id": 1, "label": "My export keeps failing"},
            {"from_id": 1, "to_id": 2, "label": "search(export error)"},
            {"from_id": 2, "to_id": 1, "label": "Three known issues", "reply": True},
            {"from_id": 1, "to_id": 3, "label": "Ticket + issues"},
            {"from_id": 3, "to_id": 1, "label": "Likely cause: timeout", "reply": True},
            {"from_id": 1, "to_id": 1, "label": "Check confidence"},
            {"from_id": 1, "to_id": 4, "label": "Review this reply"},
            {"from_id": 4, "to_id": 4, "label": "Edit the tone"},
            {"from_id": 4, "to_id": 1, "label": "Approved", "reply": True},
            {"from_id": 1, "to_id": 0, "label": "Fix: export in parts", "reply": True},
        ],
        "highlight": 6,
        "takeaway": "The model drafts in seconds; the human review is where the time goes.",
    },
}

__all__ = ["EXTRAS", "SAMPLES"]
