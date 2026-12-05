"""Turn a judge's fix (or an author's note) about a data-art piece into dial changes, with no model call.

The judge speaks in pictures ("too busy", "the focal point is lost", "too dark"); the engines take dials. ``dial_changes``
reads the words and returns target values relative to the current settings, ``describe`` words them for the prompt,
and ``enforce`` makes sure a new spec moved each dial at least that far when it kept the engine.
"""

from __future__ import annotations

import re
from typing import Any

from inferno_ghostwriter.images.art.specs import DataArtSpec

# (pattern, dial, direction): direction is +1 (raise), -1 (lower), or a literal value for ``background`` and ``colour``.
_RULES: tuple[tuple[str, str, Any], ...] = (
    (r"\b(busy|cluttered|clutter|noisy|noise|crowded|too much|overwhelming|chaotic mess)\b", "density", -1),
    (r"\b(empty|sparse|thin|bare|too little|underwhelming|flat)\b", "density", +1),
    (r"\b(calm|static|lifeless|boring|dull|stiff|too still)\b", "energy", +1),
    (r"\b(frantic|turbulent|chaotic|too wild|jittery)\b", "energy", -1),
    (
        r"\b(focal|focus|focal point|nothing (?:to look at|stands out)|no (?:hero|anchor|centre|center)|lost|eye has nowhere)\b",
        "contrast",
        +1,
    ),
    (r"\b(outlier|anomal\w*|break|breakout|spike|highlight|one (?:thing|element) (?:pop|stand)\w*|pop)\b", "accent", +1),
    (r"\b(distracting accent|too many highlights|garish)\b", "accent", -1),
    (r"\b(muddy|washed out|low contrast|murky|faint|invisible at (?:thumbnail|small) size)\b", "contrast", +1),
    (r"\b(harsh|too stark|too contrasty)\b", "contrast", -1),
    (r"\b(too dark|heavy|gloomy|murky dark|dark and heavy|brighter|lighter background|light background)\b", "background", "light"),
    (r"\b(too light|too pale|washed|dark background|darker|more glow|glow more)\b", "background", "dark"),
    (r"\b(off[- ]cent(?:re|er)|move (?:it|the focus) (?:left|right)|too centred|too centered|static centre|symmetric)\b", "focus", "move"),
    # the quieter treatment is checked first, so "too colourful" is not read as a wish for more colour
    (
        r"\b(too many colou?rs|too colou?rful|rainbow vomit|fewer colou?rs|calmer colou?rs?|restrained|one colou?r family)\b",
        "colour",
        "ramp",
    ),
    (
        r"\b(monochrome|monochromatic|one[- ]colou?r|single[- ]hue|one hue|more colou?rs?|"
        r"colou?rful|vibrant|more vivid|rainbow|muddy|drab)\b",
        "colour",
        "turbo",
    ),
)
# Dials set to a named value, not moved by a step.
NAMED = ("background", "colour")
STEP = 0.25


def dial_changes(text: str, current: dict[str, Any] | None) -> dict[str, Any]:
    """Target dial values the words in ``text`` ask for, starting from ``current`` (defaults where missing)."""
    if not text.strip():
        return {}
    base = DataArtSpec.model_validate({"engine": "fan_streams", **(current or {})})
    lowered = text.lower()
    out: dict[str, Any] = {}
    for pattern, dial, direction in _RULES:
        if dial in out or not re.search(pattern, lowered):
            continue
        if dial in NAMED:
            out[dial] = direction
        elif dial == "focus":
            out[dial] = 0.3 if base.focus >= 0.5 else 0.7
        else:
            value = float(getattr(base, dial))
            out[dial] = round(max(0.0, min(1.0, value + direction * STEP)), 2)
            if out[dial] == value:
                del out[dial]
    for dial in NAMED:
        if out.get(dial) == getattr(base, dial):
            del out[dial]
    return out


def describe(changes: dict[str, Any], current: dict[str, Any] | None) -> str:
    """The changes as prompt text ('' for none)."""
    if not changes:
        return ""
    cur = current or {}
    parts = [f"`{k}` {cur.get(k, DataArtSpec.model_fields[k].default)} -> {v}" for k, v in changes.items()]
    return (
        "\nIn dials, that change means: " + ", ".join(parts) + ". Apply these (keep the engine unless it cannot answer the "
        "change) and leave the other dials as they are unless the change needs them.\n"
    )


def enforce(spec: DataArtSpec, changes: dict[str, Any], current: dict[str, Any] | None) -> DataArtSpec:
    """``spec`` with every asked-for dial moved at least as far as ``changes`` asks, when the engine stayed the same."""
    if not changes or not current or spec.engine != current.get("engine"):
        return spec
    update: dict[str, Any] = {}
    for dial, target in changes.items():
        now = getattr(spec, dial)
        if dial in (*NAMED, "focus"):
            if dial in NAMED and now != target:
                update[dial] = target
            if dial == "focus" and abs(float(now) - float(current.get("focus", 0.5))) < 0.1:
                update[dial] = target
            continue
        start = float(current.get(dial, DataArtSpec.model_fields[dial].default))
        if (target > start and now < target) or (target < start and now > target):
            update[dial] = target
    return spec.model_copy(update=update) if update else spec
