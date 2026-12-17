"""Where a code-drawn diagram's numbers come from, for the image's data badge.

Only the value templates print numbers: ``radial_bars``, ``funnel`` (when its stages have values), ``treemap``,
``subset`` and ``sankey``. Their numbers are the post's (``post_numbers``) when every value Claude wrote appears in the
post's text, else they are made up to show the idea (``illustrative``). Totals and shares the drawing works out from
those values (a treemap's sum, a sankey node's throughput, a subset's share of the start) are arithmetic on them, so
they are not checked on their own. Every other template prints no numbers and has no origin ('').
"""

from __future__ import annotations

import json
import re
from typing import Any, Literal

from pydantic import BaseModel

Origin = Literal["post_numbers", "illustrative", ""]

VALUE_LISTS: dict[str, str] = {
    "radial_bars": "items",
    "funnel": "stages",
    "treemap": "parts",
    "subset": "steps",
    "sankey": "flows",
}
"""Each value-carrying template and the list whose entries hold a ``value``."""


def _as_dict(spec: BaseModel | dict[str, Any] | str | bytes | None) -> dict[str, Any]:
    if isinstance(spec, BaseModel):
        return spec.model_dump()
    if isinstance(spec, str | bytes):
        try:
            spec = json.loads(spec or "{}")
        except ValueError:
            return {}
    return spec if isinstance(spec, dict) else {}


def values_of(spec: BaseModel | dict[str, Any] | str | bytes | None) -> list[float]:
    """Every number Claude wrote into a value template's fill, in order; [] for a template that prints none (and for a
    funnel without numbers)."""
    data = _as_dict(spec)
    key = VALUE_LISTS.get(str(data.get("template") or ""))
    if key is None:
        return []
    out: list[float] = []
    for entry in data.get(key) or []:
        value = entry.get("value") if isinstance(entry, dict) else None
        if isinstance(value, int | float) and not isinstance(value, bool):
            out.append(float(value))
    return out


def _written(value: float) -> str:
    """A value as a post would write it (without thousands separators): 1200, 0.5, 1250000."""
    return str(round(value)) if abs(value - round(value)) < 1e-9 else f"{value:g}"


def origin(spec: BaseModel | dict[str, Any] | str | bytes | None, markdown: str | None) -> Origin:
    """``post_numbers`` when every value the diagram prints appears in the post's text, ``illustrative`` when one does
    not, '' when the diagram prints no numbers or there is no text to check against."""
    data = _as_dict(spec)
    if markdown is None or str(data.get("template") or "") not in VALUE_LISTS:
        return ""
    if data.get("template") == "funnel" and not values_of(data):
        return ""  # a funnel drawn without numbers shows only the narrowing
    numbers = set(re.findall(r"\d+(?:\.\d+)?", markdown.replace(",", "")))
    shown = {_written(v) for v in values_of(data)}
    return "post_numbers" if shown and shown <= numbers else "illustrative"


__all__ = ["VALUE_LISTS", "Origin", "origin", "values_of"]
