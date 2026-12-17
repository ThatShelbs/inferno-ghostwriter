"""A post's visual mix: a suggested shape for each in-body image so the set varies, chosen by code with no model call.

Left alone, every slot of a post tends to come out as the same kind of picture (a row of boxes, then another). After
the briefs are read from the written post (``images/briefs.py``), ``suggest`` walks the in-body slots in reading order
and gives each one a *suggested shape*: a family (diagram, chart, slide, illustration, icon, card) and, where one
fits, a template, chart form or slide layout. It weighs:

- what the slot's relation is about (a decision wants a tree, a quantity a chart): the fit comes first;
- variety: no two neighbours of the same family, no template twice in a post, not too many slides or
  word-free illustrations;
- a chart somewhere when the post has numbers to show;
- the author's priorities (``prefer``/``avoid`` on ``shape:`` tags, see ``images/priorities.py``).

It is a suggestion, never a rule: the pitch prompt says to use it only if it suits the passage, the judge still picks
the best picture, and a slot whose text names an exact form (``ProjectImage.form``) or that builds on another image is
left alone. The result is stored on ``ProjectImage.planned_shape`` as ``family`` or ``family:variant``
(``diagram:decision_tree``, ``slide:key_points``, ``chart:waterfall``).
"""

from __future__ import annotations

import math
import random
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from inferno_ghostwriter.images import briefs
from inferno_ghostwriter.images.diagrams import TEMPLATES

FAMILIES = ("diagram", "chart", "slide", "illustration", "icon", "card")


@dataclass(frozen=True)
class Shape:
    family: str
    variant: str = ""

    @property
    def key(self) -> str:
        return f"{self.family}:{self.variant}" if self.variant else self.family

    @classmethod
    def parse(cls, text: str) -> Shape | None:
        family, _, variant = (text or "").partition(":")
        return cls(family, variant) if family in FAMILIES else None


@dataclass(frozen=True)
class SlotView:
    """One in-body slot as the mix sees it."""

    slot_id: str
    kind: str
    relation: str = ""
    form: str = ""
    builds_on: str = ""


# Extra shapes other modules offer per relation (chart forms, slide layouts, cards), registered at import time so this
# module never imports them: ``register(lambda relation, kind: [...])``.
_EXTRA: list[Callable[[str, str], list[Shape]]] = []


def register(offer: Callable[[str, str], list[Shape]]) -> None:
    _EXTRA.append(offer)


# Relations that a chart shows better than boxes and arrows.
CHART_RELATIONS = frozenset({"quantity", "comparison", "tradeoff", "change", "breakdown", "flow"})
# Relations that are about amounts first.
NUMBER_RELATIONS = frozenset({"quantity", "change", "breakdown", "flow"})
# Relations a single designed slide (a few points, one focus) handles well.
SLIDE_RELATIONS = frozenset({"composition", "comparison", "quantity", "hierarchy", "tradeoff"})


def options(slot: SlotView) -> list[Shape]:
    """The shapes that could serve this slot, best fit first."""
    out: list[Shape] = []
    templates = [t for t in briefs.templates_for({"relation": slot.relation}) if t in TEMPLATES]
    kind = slot.kind
    drawn = [Shape("diagram", t) for t in templates] if kind in ("diagram", "illustration") else []
    chart = [Shape("chart")] if kind == "chart" or (kind == "diagram" and slot.relation in CHART_RELATIONS) else []
    # Amounts read best as a chart; a comparison as its best diagram, then a chart.
    out += chart + drawn if kind == "chart" or slot.relation in NUMBER_RELATIONS else drawn[:1] + chart + drawn[1:]
    for offer in _EXTRA:
        out += offer(slot.relation, kind)
    if kind in ("diagram", "chart", "icon"):
        out.append(Shape("slide"))
    if kind == "illustration":
        out.append(Shape("illustration"))
    if kind == "icon":
        out.append(Shape("icon"))
    if kind == "diagram" and not templates:
        out.append(Shape("diagram"))
    seen: set[str] = set()
    return [s for s in out if not (s.key in seen or seen.add(s.key))]  # type: ignore[func-returns-value]


_NUMBER = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)?\s?(?:%|x\b|ms\b|s\b|k\b|m\b|percent\b)", re.IGNORECASE)


def has_numbers(markdown: str) -> bool:
    """The post gives at least three measured numbers (percentages, multiples, timings) a chart could show."""
    return len(_NUMBER.findall(markdown or "")) >= 3


def _taste(shape: Shape, priorities: dict[str, str] | None) -> float:
    """The author's ``shape:`` priorities: prefer adds weight, avoid takes most of it away."""
    if not priorities:
        return 0.0
    choice = priorities.get(f"shape:{shape.key}") or priorities.get(f"shape:{shape.family}")
    return {"prefer": 4.0, "avoid": -6.0}.get(choice or "", 0.0)


def suggest(
    slots: Sequence[SlotView],
    *,
    markdown: str = "",
    priorities: dict[str, str] | None = None,
    seed: int | str = 0,
) -> dict[str, str]:
    """slot id -> suggested shape key for each in-body slot that gets one (exact forms and builds-on links get none)."""
    rng = random.Random(str(seed))
    open_slots = [s for s in slots if not s.form and not s.builds_on]
    n = len(slots)
    slide_cap = max(1, math.ceil(n / 3))
    art_cap = max(1, math.ceil(n / 4))
    want_chart = has_numbers(markdown) and n >= 4 and not any(s.kind in ("chart", "hands_on_viz") for s in slots)
    used: dict[str, int] = {}
    families: dict[str, int] = {}
    previous = ""
    out: dict[str, str] = {}
    for slot in slots:
        if slot not in open_slots:
            # A fixed slot still counts as a neighbour of its own kind.
            previous = "chart" if slot.kind in ("chart", "hands_on_viz") else slot.kind
            families[previous] = families.get(previous, 0) + 1
            continue
        choices = options(slot)
        if not choices:
            continue
        best: tuple[float, Shape] | None = None
        for rank, shape in enumerate(choices):
            score = 4.0 - min(rank, 4) * 0.8  # the relation's best fit first
            if shape.family == previous:
                score -= 2.5
            if shape.variant and used.get(shape.key):
                score -= 4.0
            if shape.family == "slide" and families.get("slide", 0) >= slide_cap:
                score -= 3.0
            if shape.family == "illustration" and families.get("illustration", 0) >= art_cap:
                score -= 3.0
            if want_chart and shape.family == "chart" and not families.get("chart"):
                score += 2.0
            score += _taste(shape, priorities) + rng.random() * 0.3
            if best is None or score > best[0]:
                best = (score, shape)
        assert best is not None
        shape = best[1]
        out[slot.slot_id] = shape.key
        used[shape.key] = used.get(shape.key, 0) + 1
        families[shape.family] = families.get(shape.family, 0) + 1
        previous = shape.family
    return out


# How each family is said in a prompt.
_SAID = {
    "diagram": "a diagram",
    "chart": "a chart",
    "slide": "one designed presentation slide",
    "illustration": "an illustration",
    "icon": "a row of labelled icons",
    "card": "a code or prompt card",
}


def describe(key: str) -> str:
    """A suggested shape in words ('a diagram: the `decision_tree` template')."""
    shape = Shape.parse(key)
    if shape is None:
        return ""
    said = _SAID.get(shape.family, shape.family)
    if not shape.variant:
        return said
    if shape.family == "diagram" and shape.variant in TEMPLATES:
        return f"{said}: the `{shape.variant}` template ({TEMPLATES[shape.variant].name.lower()})"
    return f"{said}: `{shape.variant}`"


def pitch_note(key: str, siblings_use: Sequence[str] = ()) -> str:
    """The pitch prompt's line about the mix ('' when there is no suggestion)."""
    shape = describe(key)
    others = sorted({describe(k) for k in siblings_use if describe(k)})
    if not shape and not others:
        return ""
    lines = []
    if shape:
        lines.append(
            f"For variety across the post, this spot is suggested as {shape}. Pitch at least one idea in that shape if it "
            "suits the passage; ignore the suggestion when the passage clearly needs another kind of picture."
        )
    if others:
        lines.append("The post's other images are planned as: " + "; ".join(others) + ". Do not repeat their template.")
    return "\n".join(lines) + "\n"


def matches(key: str, kind: str, template: str) -> bool:
    """Whether a pitched idea (its kind and template) takes the suggested shape."""
    shape = Shape.parse(key)
    if shape is None:
        return False
    if shape.family == "slide":
        return template == "slide" or (template.startswith("slide:") and (not shape.variant or template == f"slide:{shape.variant}"))
    if shape.family == "diagram":
        return kind == "diagram" and (not shape.variant or template == shape.variant)
    if shape.family == "chart":
        return kind == "chart" and template != "slide" and (not shape.variant or template == shape.variant)
    if shape.family == "card":
        return kind == "screenshot" and (not shape.variant or template == shape.variant)
    return kind == shape.family


__all__ = [
    "FAMILIES",
    "Shape",
    "SlotView",
    "describe",
    "has_numbers",
    "matches",
    "options",
    "pitch_note",
    "register",
    "suggest",
]
