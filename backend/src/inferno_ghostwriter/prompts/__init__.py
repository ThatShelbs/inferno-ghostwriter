"""Prompt templates live next to this file as Markdown so they are easy to read and tune.

Templates use ``$name`` placeholders (``string.Template``) so JSON and code
examples inside prompts never need escaping.

Every template is read once, when the app starts. Reading them on first use let
an update pulled under a running app pair new templates with the old code still
in memory, which failed with a ``KeyError`` for a placeholder that code never knew.
"""

from __future__ import annotations

from importlib import resources
from string import Template

_TEMPLATES: dict[str, str] = {
    entry.name.removesuffix(".md"): entry.read_text(encoding="utf-8")
    for entry in resources.files(__name__).iterdir()
    if entry.name.endswith(".md")
}


def render(name: str, **values: object) -> str:
    return Template(_TEMPLATES[name]).substitute({k: str(v) for k, v in values.items()})


def raw(name: str) -> str:
    return _TEMPLATES[name]
