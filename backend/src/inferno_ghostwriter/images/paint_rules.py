"""Which in-body pictures ChatGPT may paint when the author asks for a painting ("Who makes it"), and why not.

Charts, screens and anything that prints numbers stay code-drawn, because a painted value can be wrong. One place says
so for everyone: the menu greys the choice out with this reason (``ImageOut.paint_blocked``), the API refuses with it,
and ``BodyRoom`` never paints such an idea.
"""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING, Any

from inferno_ghostwriter.images.diagrams.origin import VALUE_LISTS, values_of

if TYPE_CHECKING:
    from inferno_ghostwriter.db import ProjectImage

# In-body kinds the author may ask ChatGPT to paint. A diagram is painted as an infographic, words included.
ON_REQUEST = ("illustration", "icon", "diagram")

KIND_REASONS = {
    "chart": "Charts are drawn by code so every value stays exact.",
    "screenshot": "Screens and code cards are drawn by code so their text stays exact.",
    "hands_on_viz": "This chart is drawn by the code above it.",
}
NUMBERS = "This diagram shows numbers, so code draws it to keep them exact."
BUILDS_ON = "This diagram builds on another image, so code draws both from the same source."

_CHART_PROVIDERS = ("vega-lite", "python-chart")
# Keys of a diagram's fill that hold settings or ids, not words on the picture.
_NOT_WORDS = frozenset({"template", "alt", "icon", "glyph", "layout", "direction", "shape", "highlight", "highlight_path"})
_IDS = frozenset({"id", "from_id", "to_id", "source", "target"})
MAX_WORDS = 40


def idea_refusal(kind: str, template: str = "", *, builds_on: bool = False) -> str:
    """Why an idea of this kind and template is never painted ('' when it may be)."""
    if kind in KIND_REASONS:
        return KIND_REASONS[kind]
    if kind != "diagram":
        return ""
    if builds_on:
        return BUILDS_ON
    return NUMBERS if template in VALUE_LISTS else ""


def slot_refusal(image: ProjectImage) -> str:
    """Why no idea for this slot is painted, whatever picture is on show ('' when it may be)."""
    return idea_refusal(image.kind, builds_on=bool(image.builds_on))


def refusal(image: ProjectImage) -> str:
    """Why the picture on show cannot be painted over by ChatGPT ('' when it can)."""
    if why := slot_refusal(image):
        return why
    if image.kind != "diagram":
        return ""
    if image.provider in _CHART_PROVIDERS:
        return KIND_REASONS["chart"]
    return NUMBERS if _shows_numbers(image.provider, image.spec) else ""


def _load(spec: str | None) -> dict[str, Any]:
    try:
        data = json.loads(spec or "{}")
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def _elements(spec: str | None) -> list[dict[str, Any]]:
    data = _load(spec)
    found = data.get("elements") or (data.get("spec") or data.get("slide") or {}).get("elements") or []
    return [e for e in found if isinstance(e, dict)]


def _shows_numbers(provider: str, spec: str | None) -> bool:
    if provider == "claude-diagram":
        return bool(values_of(spec))
    if provider == "claude-slide":
        return any(e.get("type") == "bar" or e.get("role") == "number" for e in _elements(spec))
    return False


def words_of(provider: str, spec: str | None) -> tuple[str, ...]:
    """The words a code-drawn diagram shows, in order and without repeats, so a painting letters exactly those."""
    found: list[str] = []
    if provider == "claude-diagram":
        _collect(_load(spec), found)
    elif provider == "claude-slide":
        found = [str(e.get("text") or "") for e in _elements(spec)]
    clean = (re.sub(r"\s+", " ", w).strip() for w in found)
    return tuple(dict.fromkeys(w for w in clean if w))[:MAX_WORDS]


def _collect(node: Any, found: list[str]) -> None:
    if isinstance(node, str):
        found.append(node)
    elif isinstance(node, list):
        for entry in node:
            _collect(entry, found)
    elif isinstance(node, dict):
        for key, value in node.items():
            if key not in _NOT_WORDS and key not in _IDS:
                _collect(value, found)
