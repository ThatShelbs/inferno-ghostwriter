"""The icons a slide may use: simple line icons drawn for this app on a 24 x 24 grid, one stroke weight, round joins.

Each icon is a few SVG primitives drawn with the stroke color of the group around it (``icon_svg``); ``{c}`` marks a
small solid dot in the same color. Icons only carry meaning a label would otherwise need, so the set is deliberately
plain: things in a data and AI stack, people, outcomes, time and money. No creatures, mascots, logos or brand marks.
To add one: keep it to a handful of strokes on the 24 grid, 2 px from the edge, and look at it with
``scripts/slide_gallery.py --icons``.
"""

from __future__ import annotations

import math

from inferno_ghostwriter.images.render import SVG_NS


def _gear() -> str:
    spokes = []
    for k in range(8):
        a = math.radians(k * 45)
        x1, y1 = 12 + 6.6 * math.sin(a), 12 - 6.6 * math.cos(a)
        x2, y2 = 12 + 9.4 * math.sin(a), 12 - 9.4 * math.cos(a)
        spokes.append(f"M{x1:.2f} {y1:.2f}L{x2:.2f} {y2:.2f}")
    return f'<circle cx="12" cy="12" r="6.6"/><circle cx="12" cy="12" r="2.6"/><path d="{" ".join(spokes)}"/>'


DOT = '<circle cx="{x}" cy="{y}" r="1.1" fill="{{c}}" stroke="none"/>'


def _dot(x: float, y: float) -> str:
    return DOT.format(x=x, y=y)


_NET = ((3.5, 7.5), (3.5, 16.5), (12, 4.5), (12, 12), (12, 19.5), (20.5, 12))

# name: (what it stands for, the drawing)
ICONS: dict[str, tuple[str, str]] = {
    "database": (
        "a database or warehouse",
        '<ellipse cx="12" cy="5.5" rx="8" ry="3"/><path d="M4 5.5v13c0 1.7 3.6 3 8 3s8-1.3 8-3v-13"/>'
        '<path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    ),
    "server": (
        "a server or service",
        f'<rect x="3" y="3.5" width="18" height="7" rx="2"/><rect x="3" y="13.5" width="18" height="7" rx="2"/>{_dot(7, 7)}{_dot(7, 17)}',
    ),
    "cloud": ("the cloud, a hosted platform", '<path d="M7 19h10.5a4.5 4.5 0 0 0 .6-8.96A6 6 0 0 0 6.3 11.2 4 4 0 0 0 7 19z"/>'),
    "gear": ("settings, configuration, a process", _gear()),
    "user": ("one person, a user, the author", '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4.4 3.6-7 8-7s8 2.6 8 7"/>'),
    "team": (
        "a team, stakeholders, people",
        '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20.5c0-3.6 2.9-6 6.5-6s6.5 2.4 6.5 6"/>'
        '<path d="M15.5 4.7a3.5 3.5 0 0 1 0 6.6"/><path d="M18 14.6c2.2.8 3.5 2.9 3.5 5.9"/>',
    ),
    "document": (
        "a document, report, spec",
        '<path d="M6 2.5h8l5 5v14H6z"/><path d="M14 2.5v5h5"/><path d="M9 13h7M9 17h5"/>',
    ),
    "table": (
        "a table, dataset, spreadsheet",
        '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 9.5h18M3 15h18M9.5 4v16"/>',
    ),
    "bar_chart": ("a bar chart, metrics, a dashboard", '<path d="M3.5 20.5h17"/><path d="M7 20.5v-6M12 20.5V7M17 20.5v-10"/>'),
    "line_chart": ("a trend, a time series", '<path d="M4 3.5v17h16.5"/><path d="M7.5 15l4-4.5 3 3 5-6"/>'),
    "trend_up": ("growth, improvement", '<path d="M3 17l6-6 4 4 8-8"/><path d="M15 7h6v6"/>'),
    "trend_down": ("decline, loss, drift", '<path d="M3 7l6 6 4-4 8 8"/><path d="M15 17h6v-6"/>'),
    "pie": ("a share, a proportion", '<circle cx="12" cy="12" r="9"/><path d="M12 3v9h9"/>'),
    "check": ("done, correct, passed", '<path d="M5 12.5l4.5 4.5L19 7.5"/>'),
    "check_circle": ("approved, verified", '<circle cx="12" cy="12" r="9"/><path d="M7.8 12.3l2.9 2.9 5.5-5.6"/>'),
    "cross": ("wrong, failed, removed", '<path d="M6 6l12 12M18 6L6 18"/>'),
    "alert": (
        "a warning, a risk",
        f'<path d="M12 3.2L2.6 20h18.8z"/><path d="M12 9.5v5"/>{_dot(12, 17.3)}',
    ),
    "question": (
        "a question, the unknown",
        f'<circle cx="12" cy="12" r="9"/><path d="M9.5 9.6a2.6 2.6 0 1 1 3.6 2.4c-.7.3-1.1.9-1.1 1.6v.5"/>{_dot(12, 17)}',
    ),
    "bolt": ("speed, an event, a trigger", '<path d="M13 2.5L4.5 14h6.5l-1 7.5 8.5-11.5h-6.5z"/>'),
    "lock": ("security, privacy, access", '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7.5a4 4 0 0 1 8 0V11"/>'),
    "key": (
        "a credential, a key, access",
        '<circle cx="8" cy="15.5" r="4.5"/><path d="M11.2 12.3L20 3.5M16.5 7l2.5 2.5M14 9.5l2 2"/>',
    ),
    "shield": ("safety, guardrails, protection", '<path d="M12 3l8 3v6c0 5-3.4 8.3-8 9.5-4.6-1.2-8-4.5-8-9.5V6z"/>'),
    "search": ("search, retrieval, inspection", '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>'),
    "eye": (
        "monitoring, observability, review",
        '<path d="M2 12s3.6-6.5 10-6.5S22 12 22 12s-3.6 6.5-10 6.5S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    ),
    "chat": ("a chat, a prompt, a message", '<path d="M4 5h16v11H10.5L6 19.5V16H4z"/>'),
    "mail": ("email, a notification", '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.5 6.5L12 13l8.5-6.5"/>'),
    "code": ("code, a function", '<path d="M8.5 7L3.5 12l5 5M15.5 7l5 5-5 5"/>'),
    "terminal": (
        "a terminal, a command line",
        '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9.5l3 2.5-3 2.5M12.5 15H17"/>',
    ),
    "branch": (
        "version control, a branch, a fork",
        '<circle cx="6" cy="5" r="2"/><circle cx="6" cy="19" r="2"/><circle cx="18" cy="7" r="2"/>'
        '<path d="M6 7v10"/><path d="M18 9c0 5-6.5 4-11.2 8.4"/>',
    ),
    "chip": (
        "compute, a GPU, hardware",
        '<rect x="6" y="6" width="12" height="12" rx="1.5"/><rect x="9.5" y="9.5" width="5" height="5"/>'
        '<path d="M9 2.5V6M15 2.5V6M9 18v3.5M15 18v3.5M2.5 9H6M2.5 15H6M18 9h3.5M18 15h3.5"/>',
    ),
    "network": (
        "a network, a graph, connected parts",
        '<circle cx="12" cy="5" r="2.5"/><circle cx="5" cy="18.5" r="2.5"/><circle cx="19" cy="18.5" r="2.5"/>'
        '<path d="M10.8 7.2L6.2 16.3M13.2 7.2l4.6 9.1M7.5 18.5h9"/>',
    ),
    "sparkle": (
        "AI, a model, generation",
        '<path d="M11 3l1.9 5.1L18 10l-5.1 1.9L11 17l-1.9-5.1L4 10l5.1-1.9z"/>'
        '<path d="M18.5 14.5l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>',
    ),
    "layers": (
        "layers, a stack, abstraction",
        '<path d="M12 3l9 4.8-9 4.8-9-4.8z"/><path d="M3 12.2l9 4.8 9-4.8"/><path d="M3 16.6l9 4.8 9-4.8"/>',
    ),
    "funnel": ("filtering, a funnel, narrowing", '<path d="M3 4h18l-7 8.5V19l-4 2v-8.5z"/>'),
    "target": (
        "a goal, a metric to hit, precision",
        f'<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5.5"/>{_dot(12, 12)}',
    ),
    "flag": ("a milestone, a launch, a decision point", '<path d="M5.5 21V3.5"/><path d="M5.5 4h12l-2.6 4 2.6 4h-12"/>'),
    "trophy": (
        "a win, the best option",
        '<path d="M8 4h8v5a4 4 0 0 1-8 0z"/><path d="M8 5.5H5a3 3 0 0 0 3 4.5M16 5.5h3a3 3 0 0 1-3 4.5"/>'
        '<path d="M12 13v4M8.5 20.5h7M10 17h4v3.5h-4z"/>',
    ),
    "clock": ("time, latency, a schedule", '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3.5 2"/>'),
    "hourglass": (
        "waiting, a deadline, time running out",
        '<path d="M6 3h12M6 21h12M7 3c0 5.5 10 5.5 10 9s-10 3.5-10 9M17 3c0 5.5-10 5.5-10 9s10 3.5 10 9"/>',
    ),
    "calendar": (
        "a date, a cadence",
        '<rect x="3.5" y="5" width="17" height="15.5" rx="2"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    ),
    "dollar": (
        "money, cost, revenue",
        '<circle cx="12" cy="12" r="9"/><path d="M15 9.2c-.6-1-1.7-1.5-3-1.5-1.8 0-3 .9-3 2.2 0 3 6 1.6 6 4.4 0 1.4-1.3 '
        '2.3-3 2.3-1.4 0-2.6-.6-3.2-1.6M12 6v1.7M12 16.6v1.6"/>',
    ),
    "flask": (
        "an experiment, a test, research",
        '<path d="M9 3h6M10 3v6L4.6 18.8A1.5 1.5 0 0 0 5.9 21h12.2a1.5 1.5 0 0 0 1.3-2.2L14 9V3"/><path d="M7.2 15h9.6"/>',
    ),
    "shuffle": (
        "randomness, a random split, chance",
        '<path d="M3 7h3.5c4.5 0 6.5 10 11 10H21M3 17h3.5c1.6 0 2.8-1.4 4-3.3M13.2 10.3C14.4 8.5 15.7 7 17.5 7H21"/>'
        '<path d="M18.5 4.5L21 7l-2.5 2.5M18.5 14.5L21 17l-2.5 2.5"/>',
    ),
    "scale": (
        "a trade-off, fairness, weighing options",
        '<path d="M12 3.5v17M7.5 20.5h9M5 7h14"/><path d="M5 7l-2.8 6.5a2.8 2.8 0 0 0 5.6 0zM19 7l-2.8 6.5a2.8 2.8 0 0 0 5.6 0z"/>',
    ),
    "bulb": (
        "an idea, an insight",
        '<path d="M9.5 18h5M10.5 21h3"/>'
        '<path d="M12 3a6 6 0 0 0-3.6 10.8c.7.5 1.1 1.3 1.1 2.1V16h5v-.1c0-.8.4-1.6 1.1-2.1A6 6 0 0 0 12 3z"/>',
    ),
    "link": (
        "a link, a join, a dependency",
        '<path d="M10 14a4 4 0 0 0 5.7 0l3-3a4 4 0 0 0-5.7-5.7l-1 1"/><path d="M14 10a4 4 0 0 0-5.7 0l-3 3a4 4 0 0 0 5.7 5.7l1-1"/>',
    ),
    "plug": ("an integration, an API, a connector", '<path d="M9 2.5v5M15 2.5v5M6 7.5h12v3.5a6 6 0 0 1-12 0z"/><path d="M12 17v4.5"/>'),
    "package": (
        "a package, a release, a deliverable",
        '<path d="M12 2.5l8.5 4.7v9.6L12 21.5l-8.5-4.7V7.2z"/><path d="M3.5 7.2L12 12l8.5-4.8M12 12v9.5"/>',
    ),
    "folder": (
        "a folder, a project, files",
        '<path d="M3 6.5a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    ),
    "inbox": ("a queue, incoming work, a backlog", '<path d="M3 13h5l1.5 3h5l1.5-3h5"/><path d="M5.5 5h13L21 13v6.5H3V13z"/>'),
    "loop": (
        "a loop, retraining, iteration",
        '<path d="M20 11a8 8 0 0 0-14.6-4.5M4 13a8 8 0 0 0 14.6 4.5"/><path d="M5 2.5v4h4M19 21.5v-4h-4"/>',
    ),
    "play": ("run, start, deploy", '<path d="M7.5 4.5v15l12-7.5z"/>'),
    "gauge": ("performance, a threshold, a score", '<path d="M3.5 17.5a8.5 8.5 0 1 1 17 0"/><path d="M12 17.5l4.2-5.2"/>'),
    "cursor": ("a click, a user action, the UI", '<path d="M6.5 3v15.5l4-3.8 2.8 6.3 2.6-1.2-2.8-6.2h5.4z"/>'),
    "laptop": ("a laptop, local work, a notebook", '<rect x="4.5" y="5" width="15" height="10.5" rx="1.5"/><path d="M2 19h20"/>'),
    "phone": ("a phone, a mobile app", '<rect x="7" y="2.5" width="10" height="19" rx="2"/><path d="M11 18.5h2"/>'),
    "globe": ("the web, global, public", '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><ellipse cx="12" cy="12" rx="4" ry="9"/>'),
    "book": (
        "learning, documentation, a guide",
        '<path d="M3.5 5.5c3-1.5 5.8-1.5 8.5 0v15c-2.7-1.5-5.5-1.5-8.5 0z"/>'
        '<path d="M12 5.5c2.7-1.5 5.5-1.5 8.5 0v15c-3-1.5-5.8-1.5-8.5 0"/>',
    ),
    "heart": ("what users love, health", '<path d="M12 20s-8-4.6-8-10.2A4.3 4.3 0 0 1 12 7a4.3 4.3 0 0 1 8 2.8C20 15.4 12 20 12 20z"/>'),
    "star": ("quality, a favorite, a rating", '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/>'),
    "tag": ("a label, a category, a price", f'<path d="M3 12.5V4h8.5l9.5 9.5-8 8z"/>{_dot(7.5, 8.5)}'),
    "wrench": (
        "a tool, a fix, maintenance",
        '<path d="M15 3.5a5 5 0 0 0-4.6 6.9l-6.8 6.8a1.9 1.9 0 0 0 2.7 2.7l6.8-6.8A5 5 0 0 0 20 8.5l-3 1-2.2-2.2 1-3z"/>',
    ),
    # -- AI and LLM work ------------------------------------------------------------------------------------------------
    "agent": (
        "an AI agent that plans, acts and checks in a loop",
        '<path d="M12 7.5l1.2 3.3 3.3 1.2-3.3 1.2-1.2 3.3-1.2-3.3L7.5 12l3.3-1.2z"/>'
        '<path d="M20.5 12A8.5 8.5 0 1 1 18 6"/><path d="M14.5 5.7L18 6l-.3-3.5"/>',
    ),
    "prompt": (
        "a prompt, a model call",
        '<path d="M3.5 4.5h17v11.5H10l-4.5 4V16h-2z"/><path d="M12 6.8l.9 2.4 2.4.9-2.4.9-.9 2.4-.9-2.4-2.4-.9 2.4-.9z"/>',
    ),
    "brain": (
        "a model's reasoning, thinking",
        '<path d="M12 5c-1.2-1.3-3.8-1.4-5 .3-1.8.1-3 1.7-2.6 3.4C3 9.7 2.8 12.1 4.2 13.3c-.9 1.6-.2 3.7 1.5 4.3.3 1.9 '
        "2.2 3.1 4 2.6.8.6 1.6.8 2.3.3z"
        "M12 5c1.2-1.3 3.8-1.4 5 .3 1.8.1 3 1.7 2.6 3.4 1.4 1 1.6 3.4.2 4.6.9 1.6.2 3.7-1.5 4.3-.3 1.9-2.2 3.1-4 "
        '2.6-.8.6-1.6.8-2.3.3z"/><path d="M12 5v15.5M7.5 10c1.2.2 2 1 2.2 2.3M16.5 10c-1.2.2-2 1-2.2 2.3"/>',
    ),
    "neural_net": (
        "a neural network, a trained model",
        '<path d="M3.5 7.5L12 4.5M3.5 7.5L12 12M3.5 7.5l8.5 12M3.5 16.5L12 4.5M3.5 16.5L12 12M3.5 16.5l8.5 3M12 4.5l8.5 7.5M12 12h8.5'
        'M12 19.5l8.5-7.5" stroke-width="1.4"/>'
        + "".join(f'<circle cx="{x}" cy="{y}" r="1.9" fill="{{c}}" stroke="none"/>' for x, y in _NET),
    ),
    "embedding": (
        "an embedding, a vector of numbers",
        '<path d="M7 3H4.5v18H7M17 3h2.5v18H17"/><path d="M8.5 7h7M8.5 11h4.5M8.5 15h7M8.5 19h3"/>',
    ),
    "vector_store": (
        "a vector store, an index of embeddings",
        '<ellipse cx="12" cy="5.5" rx="8" ry="3"/><path d="M4 5.5v13c0 1.7 3.6 3 8 3s8-1.3 8-3v-13"/>'
        '<path d="M8.5 17l3-4.5 4 2"/><circle cx="8.5" cy="17" r="1.4" fill="{c}"/><circle cx="11.5" cy="12.5" r="1.4" fill="{c}"/>'
        '<circle cx="15.5" cy="14.5" r="1.4" fill="{c}"/>',
    ),
    "tokens": (
        "tokens, text cut into pieces",
        '<rect x="2.5" y="8" width="6" height="8" rx="2"/><rect x="10.5" y="8" width="4" height="8" rx="2"/>'
        '<rect x="16.5" y="8" width="5" height="8" rx="2"/>',
    ),
    "temperature": (
        "temperature, a sampling setting, heat",
        '<path d="M9.5 14V5a2.5 2.5 0 0 1 5 0v9a4.2 4.2 0 1 1-5 0z"/><path d="M12 9v8"/>',
    ),
    "wand": (
        "automation, a one-click fix",
        '<path d="M4 20L14.5 9.5M13 8l3 3"/><path d="M18 3v3.5M16.25 4.75h3.5M20.5 10v2.5M19.25 11.25h2.5M10 3v2.5M8.75 4.25h2.5"/>',
    ),
    "checklist": (
        "an evaluation, a checklist, a test suite",
        '<path d="M3.5 6.5L5 8l3-3M3.5 12.5L5 14l3-3M3.5 18.5L5 20l3-3"/><path d="M11.5 6.5h9M11.5 12.5h9M11.5 18.5h9"/>',
    ),
    "memory": (
        "memory, what an agent remembers",
        '<rect x="2.5" y="7" width="19" height="9" rx="1"/>'
        '<path d="M6.5 10v3M10 10v3M14 10v3M17.5 10v3M5 16v2.5M9 16v2.5M15 16v2.5M19 16v2.5"/>',
    ),
    "doc_search": (
        "retrieval over documents, grounding",
        '<path d="M12.5 21H5V2.5h8.5L18 7v2.5"/><path d="M13.5 2.5V7H18"/><circle cx="15.5" cy="15" r="3.5"/><path d="M18 17.5l3 3"/>',
    ),
    "checkpoint": (
        "a saved model, a checkpoint, a version",
        '<path d="M5 3.5h11.5L20 7v13.5H5z"/><path d="M8.5 3.5v5h7v-5M8.5 20.5V14h8v6.5"/>',
    ),
    # -- data and platforms ----------------------------------------------------------------------------------------------
    "data_lake": (
        "a data lake, raw storage",
        '<path d="M3 5v12.5a3 3 0 0 0 3 3h12a3 3 0 0 0 3-3V5"/>'
        '<path d="M6 10c1-.9 2-.9 3 0s2 .9 3 0 2-.9 3 0 2 .9 3 0M6 14.5c1-.9 2-.9 3 0s2 .9 3 0 2-.9 3 0 2 .9 3 0"/>',
    ),
    "warehouse": (
        "a data warehouse",
        '<path d="M2.5 9.5L12 3.5l9.5 6v11h-19z"/><path d="M6.5 20.5v-8h11v8M6.5 16.5h11"/>',
    ),
    "stream": (
        "a stream, real-time events",
        '<path d="M3 7h12M3 12h16M3 17h10"/><path d="M14 4.5L16.5 7 14 9.5M18 9.5l2.5 2.5-2.5 2.5M12 14.5l2.5 2.5-2.5 2.5"/>',
    ),
    "queue": (
        "a queue, a message bus",
        '<rect x="3" y="6" width="4.5" height="8.5" rx="1"/><rect x="9.75" y="6" width="4.5" height="8.5" rx="1"/>'
        '<rect x="16.5" y="6" width="4.5" height="8.5" rx="1"/><path d="M3 18.5h17M17.5 16l2.5 2.5-2.5 2.5"/>',
    ),
    "cache": (
        "a cache, fast storage",
        '<ellipse cx="12" cy="5.5" rx="8" ry="3"/><path d="M4 5.5v13c0 1.7 3.6 3 8 3s8-1.3 8-3v-13"/><path d="M13 10l-2.5 4h3.5l-2.5 4"/>',
    ),
    "pipeline": (
        "a data pipeline, ETL, jobs that feed each other",
        '<rect x="2.5" y="3" width="6" height="5" rx="1"/><rect x="9" y="9.5" width="6" height="5" rx="1"/>'
        '<rect x="15.5" y="16" width="6" height="5" rx="1"/><path d="M5.5 8v4H9M12 14.5v4h3.5"/>',
    ),
    "api": (
        "an API, an endpoint, JSON",
        '<path d="M8 3.5c-2 0-3 1-3 3V9c0 1.5-.8 2.5-2.5 3 1.7.5 2.5 1.5 2.5 3v2.5c0 2 1 3 3 3'
        'M16 3.5c2 0 3 1 3 3V9c0 1.5.8 2.5 2.5 3-1.7.5-2.5 1.5-2.5 3v2.5c0 2-1 3-3 3"/>'
        f"{_dot(9, 12)}{_dot(12, 12)}{_dot(15, 12)}",
    ),
    "browser": (
        "a web app, a page, the UI",
        f'<rect x="2.5" y="4" width="19" height="16" rx="2"/><path d="M2.5 8.5h19"/>{_dot(5.5, 6.3)}{_dot(8, 6.3)}',
    ),
    "hierarchy": (
        "a hierarchy, a schema, an org chart",
        '<rect x="9" y="2.5" width="6" height="5" rx="1"/><rect x="2.5" y="16.5" width="6" height="5" rx="1"/>'
        '<rect x="15.5" y="16.5" width="6" height="5" rx="1"/><path d="M12 7.5v4.5M5.5 16.5V12h13v4.5"/>',
    ),
    "knowledge_graph": (
        "a knowledge graph, linked entities",
        '<path d="M5.5 6l6.5 6M18 5l-6 7M12 12l-7 6.5M12 12l6.5 6M18 5l.5 13"/>'
        + "".join(
            f'<circle cx="{x}" cy="{y}" r="{r}" fill="{{c}}" stroke="none"/>'
            for x, y, r in ((5.5, 6, 2.2), (18, 5, 2.2), (12, 12, 2.9), (5, 18.5, 2.2), (18.5, 18, 2.2))
        ),
    ),
    "matrix": ("a matrix, a grid of cells", '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18M15 3v18"/>'),
    "sliders": (
        "tuning, hyperparameters, settings",
        '<path d="M4 6h3M11 6h9M4 12h9M17 12h3M4 18h5M13 18h7"/>'
        '<circle cx="9" cy="6" r="2"/><circle cx="15" cy="12" r="2"/><circle cx="11" cy="18" r="2"/>',
    ),
    "toggle": ("a feature flag, a switch", '<rect x="2.5" y="7" width="19" height="10" rx="5"/><circle cx="16.5" cy="12" r="3"/>'),
    "split": (
        "a split, one stream into two (a train/test split)",
        '<path d="M3 12h5c3 0 4-5.5 8-5.5h4.5M8 12c3 0 4 5.5 8 5.5h4.5"/><path d="M18.5 4l2.5 2.5L18.5 9M18.5 15l2.5 2.5-2.5 2.5"/>',
    ),
    "merge": (
        "a merge, a join of two sources",
        '<path d="M3 6.5h4c4 0 5 5.5 8 5.5h5.5M3 17.5h4c4 0 5-5.5 8-5.5"/><path d="M18.5 9.5L21 12l-2.5 2.5"/>',
    ),
    "sort": ("ranking, sorting, an ordered list", '<path d="M7 3.5v17M4 17.5l3 3 3-3"/><path d="M13 6h8M13 11h6M13 16h4"/>'),
    "list": (
        "a list of items",
        '<path d="M8.5 6.5H20M8.5 12H20M8.5 17.5H20"/><circle cx="4.5" cy="6.5" r="1.4" fill="{c}"/>'
        '<circle cx="4.5" cy="12" r="1.4" fill="{c}"/><circle cx="4.5" cy="17.5" r="1.4" fill="{c}"/>',
    ),
    "upload": (
        "an upload, data sent up",
        '<path d="M12 15V3.5M7.5 8L12 3.5 16.5 8"/><path d="M3.5 15v4a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-4"/>',
    ),
    "download": (
        "a download, data pulled down",
        '<path d="M12 3.5V15M7.5 10.5L12 15l4.5-4.5"/><path d="M3.5 15v4a2 2 0 0 0 2 2h13a2 2 0 0 0 2-2v-4"/>',
    ),
    "archive": (
        "an archive, cold storage",
        '<rect x="2.5" y="4" width="19" height="5" rx="1"/><path d="M4 9v10a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9M10 13h4"/>',
    ),
    "trash": (
        "deletion, waste, what gets thrown away",
        '<path d="M3.5 6h17M9 6V3.5h6V6"/><path d="M5.5 6l1 14.5h11l1-14.5"/><path d="M10 10v7M14 10v7"/>',
    ),
    "hard_drive": (
        "a disk, local storage",
        f'<rect x="3" y="13" width="18" height="7.5" rx="2"/><path d="M3 15.5L6 5h12l3 10.5"/>{_dot(17, 16.8)}',
    ),
    "gpu": (
        "a GPU, accelerated compute",
        '<rect x="2.5" y="5.5" width="19" height="11.5" rx="1.5"/><circle cx="8" cy="11.25" r="3"/><circle cx="16" cy="11.25" r="3"/>'
        '<path d="M6 17v3M9.5 17v3M13 17v3M16.5 17v3"/>',
    ),
    "container": (
        "a container, a deployable unit",
        '<path d="M12 2.5l8.5 4.5v10L12 21.5 3.5 17V7z"/><path d="M3.5 7L12 11.5 20.5 7M12 11.5v10"/><path d="M7.5 11.3v6M16.5 11.3v6"/>',
    ),
    "broadcast": (
        "events sent to many listeners, telemetry",
        '<circle cx="12" cy="12" r="2"/><path d="M7.8 7.8a6 6 0 0 0 0 8.4M16.2 7.8a6 6 0 0 1 0 8.4'
        'M4.9 4.9a10 10 0 0 0 0 14.2M19.1 4.9a10 10 0 0 1 0 14.2"/>',
    ),
    "route": (
        "a route, routing, the path a request takes",
        '<circle cx="5.5" cy="18.5" r="2.5"/><circle cx="18.5" cy="4.5" r="2.5"/>'
        '<path d="M8 18.5h8a3.5 3.5 0 0 0 0-7H8a3.5 3.5 0 0 1 0-7h8"/>',
    ),
    "puzzle": (
        "pieces that fit, an integration, a plugin",
        '<path d="M4 8h3.5a2 2 0 1 1 4 0H15v3.5a2 2 0 1 1 0 4V20H4z"/>',
    ),
    # -- analysis and statistics -------------------------------------------------------------------------------------------
    "scatter": (
        "a scatter plot, a correlation",
        '<path d="M3.5 3.5v17h17"/><circle cx="8" cy="15.5" r="1.4" fill="{c}"/><circle cx="10.5" cy="12.5" r="1.4" fill="{c}"/>'
        '<circle cx="13" cy="14" r="1.4" fill="{c}"/><circle cx="14.5" cy="9" r="1.4" fill="{c}"/>'
        '<circle cx="17.5" cy="7" r="1.4" fill="{c}"/><circle cx="18" cy="11" r="1.4" fill="{c}"/>',
    ),
    "histogram": (
        "a histogram, counts by bucket",
        '<path d="M3 20.5h18"/><path d="M4.5 20.5v-4h3v4M7.5 20.5v-9h3v9M10.5 20.5V6h3v14.5M13.5 20.5v-10h3v10M16.5 20.5v-5h3v5"/>',
    ),
    "bell_curve": (
        "a distribution, uncertainty, variance",
        '<path d="M2.5 19.5h19"/><path d="M3 19c3.5 0 4.5-13 9-13s5.5 13 9 13"/>',
    ),
    "sigma": ("a sum, an aggregate, statistics", '<path d="M18 6V3.5H6l6.5 8.5L6 20.5h12V18"/>'),
    "percent": (
        "a rate, a percentage, a share",
        '<path d="M19 5L5 19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/>',
    ),
    "ab_test": (
        "an A/B test, two variants compared",
        '<rect x="2.5" y="4" width="8" height="16" rx="1.5"/><rect x="13.5" y="4" width="8" height="16" rx="1.5"/>'
        '<path d="M5 16.5v-3M8 16.5v-6M16 16.5v-5M19 16.5v-9"/>',
    ),
    "dice": (
        "chance, sampling, a random draw",
        '<rect x="3.5" y="3.5" width="17" height="17" rx="3.5"/><circle cx="8" cy="8" r="1.5" fill="{c}"/>'
        '<circle cx="16" cy="8" r="1.5" fill="{c}"/><circle cx="12" cy="12" r="1.5" fill="{c}"/>'
        '<circle cx="8" cy="16" r="1.5" fill="{c}"/><circle cx="16" cy="16" r="1.5" fill="{c}"/>',
    ),
    "test_tube": (
        "a test, a sample, a trial run",
        '<path d="M8.5 3h7M9.5 3v14a2.5 2.5 0 0 0 5 0V3"/><path d="M9.5 12h5"/>',
    ),
    "dashboard": (
        "a dashboard, a report",
        '<rect x="2.5" y="3.5" width="19" height="17" rx="2"/><path d="M2.5 8h19"/><path d="M6 17v-3.5M9 17v-6M12 17v-2"/>'
        '<circle cx="16.5" cy="14" r="2.8"/>',
    ),
    "notebook": (
        "a notebook, analysis, notes",
        '<rect x="5.5" y="2.5" width="15" height="19" rx="2"/><path d="M3 7h4.5M3 12h4.5M3 17h4.5"/><path d="M10 7.5h7M10 11.5h4.5"/>',
    ),
    "clipboard": (
        "a task, requirements, a review form",
        '<rect x="5" y="4" width="14" height="17.5" rx="2"/><rect x="9" y="2.5" width="6" height="3.5" rx="1"/>'
        '<path d="M8.5 11h7M8.5 15h5"/>',
    ),
    "expand": (
        "scaling out, more capacity",
        '<path d="M14.5 3.5h6v6M9.5 20.5h-6v-6M20.5 3.5l-6.5 6.5M3.5 20.5l6.5-6.5"/>',
    ),
    "compress": (
        "compression, distillation, a smaller model",
        '<path d="M4 14h6v6M20 10h-6V4M10 14l-6.5 6.5M14 10l6.5-6.5"/>',
    ),
    "infinity": (
        "continuous, ongoing, never done",
        '<path d="M12 12c-2-2.6-3.6-4-5.5-4a4 4 0 0 0 0 8c1.9 0 3.5-1.4 5.5-4z'
        'm0 0c2 2.6 3.6 4 5.5 4a4 4 0 0 0 0-8c-1.9 0-3.5 1.4-5.5 4z"/>',
    ),
    "timer": (
        "a stopwatch, latency, a time budget",
        '<circle cx="12" cy="13.5" r="7.5"/><path d="M12 13.5v-4M10 2.5h4M12 2.5V6M18.5 6.5L20 5"/>',
    ),
    # -- people, work and outcomes ---------------------------------------------------------------------------------------
    "pencil": (
        "writing, editing, a draft",
        '<path d="M4 20l1-4.5L16 4.5a2.1 2.1 0 0 1 3 3L8 18.5z"/><path d="M14 6.5l3 3"/>',
    ),
    "quote": (
        "a quote, a citation, a source",
        '<path d="M4 11.5h5.5V18H4zM4 11.5c0-3.5 1.5-5.5 4.5-6.5M14.5 11.5H20V18h-5.5zM14.5 11.5c0-3.5 1.5-5.5 4.5-6.5"/>',
    ),
    "image": (
        "an image, a picture, a chart export",
        '<rect x="3" y="4.5" width="18" height="15" rx="2"/><circle cx="8.5" cy="9.5" r="1.8"/><path d="M3 17l5-5 4 4 3-3 6 6"/>',
    ),
    "send": ("sending, publishing, a request going out", '<path d="M21 3L3 10.5l7 3 3 7.5z"/><path d="M21 3L10 13.5"/>'),
    "bell": ("an alert, a notification", '<path d="M6 16.5V11a6 6 0 0 1 12 0v5.5l1.5 2h-15z"/><path d="M10 21h4"/>'),
    "megaphone": (
        "an announcement, outreach",
        '<path d="M3.5 9.5v5h3l8 4.5V5l-8 4.5z"/><path d="M18 9a3.5 3.5 0 0 1 0 6M20.5 6.5a7 7 0 0 1 0 11"/>',
    ),
    "building": (
        "a company, an organization",
        '<path d="M4.5 21V4.5a1 1 0 0 1 1-1h8a1 1 0 0 1 1 1V21M14.5 9h4a1 1 0 0 1 1 1v11M2.5 21h19"/>'
        '<path d="M8 7.5h3M8 11.5h3M8 15.5h3"/>',
    ),
    "briefcase": (
        "business, a job, a stakeholder",
        '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V5a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 15 5v2M3 12.5h18"/>',
    ),
    "presentation": (
        "a presentation, a readout",
        '<path d="M2.5 4h19M4 4v11h16V4M12 15v3.5M8 21l4-2.5 4 2.5"/><path d="M8 11.5l2.5-2.5 2 2 3.5-3.5"/>',
    ),
    "coins": (
        "cost, spend, a budget",
        '<circle cx="9.5" cy="9.5" r="6.5"/><path d="M15.9 8.1A6.5 6.5 0 1 1 8.1 15.9"/><path d="M9.5 7v5"/>',
    ),
    "rocket": (
        "a launch, shipping, fast growth",
        '<path d="M12 2.5c3.5 2.2 5 5.8 4.5 10.5l-2 3h-5l-2-3C7 8.3 8.5 4.7 12 2.5z"/><circle cx="12" cy="9" r="1.8"/>'
        '<path d="M7.5 13L5 15.5l1 3 3-2.5M16.5 13l2.5 2.5-1 3-3-2.5M10.5 19l1.5 2.5 1.5-2.5"/>',
    ),
    "flame": (
        "a hot path, heat, an urgent problem",
        '<path d="M12 21.5c-4 0-6.5-2.7-6.5-6.2 0-3.6 2.7-5.3 3.4-8.8 2.4 1.5 3.5 3.6 3.6 5.6.9-.8 1.5-2 1.6-3.3 2.4 1.9 3.4 '
        '4.2 3.4 6.5 0 3.5-2.5 6.2-5.5 6.2z"/>',
    ),
}


def menu() -> str:
    """The icon list for the designer's system prompt: one line, name and meaning."""
    return "; ".join(f"`{name}` ({meaning})" for name, (meaning, _) in ICONS.items())


def known(name: str) -> bool:
    return name in ICONS


def stroke_for(size: float) -> float:
    """Stroke width in the 24 grid: a little bolder when the icon is drawn small, so it still reads in a blog column."""
    return 2.2 if size < 90 else 2.0 if size < 180 else 1.8


def icon_group(name: str, x: float, y: float, size: float, color: str) -> str:
    """The icon as an SVG group drawn in the ``size`` square at (x, y); '' for an unknown name."""
    if name not in ICONS:
        return ""
    body = ICONS[name][1].replace("{c}", color)
    scale = size / 24
    return (
        f'<g transform="translate({x:.1f} {y:.1f}) scale({scale:.4f})" fill="none" stroke="{color}" '
        f'stroke-width="{stroke_for(size):g}" stroke-linecap="round" stroke-linejoin="round">{body}</g>'
    )


def icon_svg(name: str, color: str, size: int = 256) -> str:
    """One icon as a standalone SVG document on a transparent background (for the PowerPoint file)."""
    return f'<svg xmlns="{SVG_NS}" width="{size}" height="{size}" viewBox="0 0 {size} {size}">{icon_group(name, 0, 0, size, color)}</svg>'
