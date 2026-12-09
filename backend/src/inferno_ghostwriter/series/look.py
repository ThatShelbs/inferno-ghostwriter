"""The series' shared look and recurring template, copied onto each part (never read live: a part that leaves the series
keeps its look, and images, redraws and exports never need to look the series up)."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from inferno_ghostwriter.series.kinds import kind_of
from inferno_ghostwriter.writer import formulas

BRAND_FIELDS = ("style", "palette", "font", "motif")
# Headings the app adds itself, never part of a recurring structure.
NOT_TEMPLATE = re.compile(r"^(go deeper|references|further reading)\b", re.IGNORECASE)


def default_look() -> dict[str, Any]:
    return {"enabled": True, "ramp": "", "surface": "", "opening_style": "auto", "brand_kit": {}}


def default_template(kind: str) -> dict[str, Any]:
    return {"enabled": kind == "recurring", "sections": [], "notes": ""}


def clean_look(look: Mapping[str, Any] | None) -> dict[str, Any]:
    from inferno_ghostwriter.images.palettes import RAMPS, SURFACES

    base = default_look()
    look = look or {}
    kit = look.get("brand_kit") or {}
    return {
        "enabled": bool(look.get("enabled", base["enabled"])),
        "ramp": ramp if (ramp := str(look.get("ramp") or "")) in RAMPS else "",
        "surface": surface if (surface := str(look.get("surface") or "")) in SURFACES else "",
        "opening_style": str(look.get("opening_style") or "auto"),
        "brand_kit": {k: kit[k] for k in BRAND_FIELDS if kit.get(k)},
    }


def apply_look(look: Mapping[str, Any] | None, brand_kit: Mapping[str, Any] | None) -> dict[str, Any]:
    """A part's brand kit with the series look over it (unchanged when the look is off)."""
    kit = dict(brand_kit or {})
    look = clean_look(look)
    if not look["enabled"]:
        return kit
    kit.update(look["brand_kit"])
    for key in ("ramp", "surface"):
        if look[key]:
            kit[key] = look[key]
        else:
            kit.pop(key, None)
    return kit


def apply_dials(
    series_dials: Mapping[str, Any] | None,
    part: Mapping[str, Any] | None,
    *,
    kind: str,
    look: Mapping[str, Any] | None = None,
    template: Mapping[str, Any] | None = None,
    current: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The dials a part is written with: the series' dials, then what the outline asked of this part (its article type
    unless the template pins the formula; its education level in a progression), then the look's opening style.
    ``current`` is the part's own dials (a post grouped by hand keeps its own, with the series' shared ones over it)."""
    dials: dict[str, Any] = {**(current or {}), **(series_dials or {})}
    part = part or {}
    pinned = bool((template or {}).get("enabled")) and formulas.known("article_type", dials.get("article_type")) != formulas.AUTO
    article_type = formulas.known("article_type", part.get("article_type"))
    if article_type != formulas.AUTO and not pinned:
        dials["article_type"] = article_type
    if kind_of(kind).ramps and part.get("education") in ("beginner", "intermediate", "expert"):
        dials["education"] = part["education"]
    look = clean_look(look) if look is not None else None
    if look and look["enabled"] and look["opening_style"] not in ("", "auto"):
        dials["opening_style"] = look["opening_style"]
    return dials


def learn_template(markdown: str) -> list[dict[str, str]]:
    """A recurring structure read from a written part's ``##`` headings (code only): what later parts follow."""
    sections = []
    for line in markdown.splitlines():
        if line.startswith("## "):
            heading = line[3:].strip().strip("#").strip()
            if heading and not NOT_TEMPLATE.match(heading):
                sections.append({"heading": heading, "role": ""})
    return sections[:12]
