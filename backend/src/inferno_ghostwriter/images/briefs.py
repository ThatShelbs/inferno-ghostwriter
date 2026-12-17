"""What each in-body image must deliver, read from the written post.

The planner writes a slot's ``brief`` before the text exists, so it is a guess at what the section will say. Once the
post is drafted, one batched low-effort call (``refresh``, schema ``ImageBriefs``, ``prompts/image_briefs.md``) reads
every in-body slot where it sits and says:

- ``claim``: the one thing a reader should get from the picture, as a full sentence;
- ``parts``: the named things the picture must show, in the post's own words;
- ``relation``: how those parts relate (a sequence, a hierarchy, a comparison, ...), which picks the diagram
  templates that fit (``RELATION_TEMPLATES``);
- ``anchor``: the passage it serves, copied from the post (checked by ``story.anchored``; a made-up one is dropped).

The result is stored on ``ProjectImage.brief_detail`` together with the brief it was read for (``for``), so a brief
the author edits later is not contradicted by a stale claim (``detail_for``). Every room step that designs or judges
an in-body image reads it through ``describe``. Nothing here ever fails an image or a post: without it the slot's
own brief stands, as before.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Literal, get_args

from pydantic import BaseModel, Field

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.images.kinds import BODY_KINDS
from inferno_ghostwriter.images.story import anchored, post_block
from inferno_ghostwriter.llm import LLM, LLMError, SystemBlock
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.prompts import raw, render

log = logging.getLogger(__name__)

Relation = Literal[
    "sequence",
    "hierarchy",
    "comparison",
    "cause",
    "decision",
    "cycle",
    "tradeoff",
    "composition",
    "quantity",
    "breakdown",
    "flow",
    "system",
    "interaction",
]
RELATIONS: tuple[str, ...] = get_args(Relation)

RELATION_HINTS: dict[str, str] = {
    "sequence": "steps or stages that happen in order",
    "hierarchy": "levels that contain or sit on top of each other",
    "comparison": "options or states set side by side on the same criteria",
    "cause": "one thing leading to another (a chain of causes and effects)",
    "decision": "a choice that depends on a question or a condition",
    "cycle": "a loop that feeds back into its start",
    "tradeoff": "two forces pulling against each other (more of one costs the other)",
    "composition": "the parts that make up one whole, or what several things share",
    "quantity": "amounts, shares or scores compared by size",
    "breakdown": "the parts that make up one total, or a population narrowing into smaller and smaller subsets",
    "flow": "amounts moving from sources to destinations (traffic, budget, tokens, users)",
    "system": "components and how data or requests move between them",
    "interaction": "who calls whom, in what order: a request passing between people, services, agents and tools",
}

# The code-drawn diagram templates that fit each relation, best first (``images/diagrams``). The pitch room is told
# these, a diagram idea with no template takes the first one free, and a slot drawn straight from its brief uses it.
RELATION_TEMPLATES: dict[str, tuple[str, ...]] = {
    "sequence": ("pipeline", "timeline", "swimlane", "flowchart"),
    "hierarchy": ("layer_stack", "nested_rings"),
    "comparison": ("comparison_table", "before_after", "winner_card"),
    "cause": ("pipeline", "before_after"),
    "decision": ("decision_tree", "matrix_2x2", "flowchart"),
    "cycle": ("cycle", "flowchart"),
    "tradeoff": ("matrix_2x2", "before_after"),
    "composition": ("hub_spoke", "venn", "nested_rings", "treemap"),
    "quantity": ("radial_bars", "funnel", "treemap"),
    "breakdown": ("treemap", "subset", "funnel"),
    "flow": ("sankey", "funnel"),
    "system": ("architecture", "hub_spoke", "layer_stack"),
    "interaction": ("sequence_diagram", "swimlane"),
}

MAX_PARTS = 8
MAX_CLAIM = 240
MAX_PART = 60


class SlotBrief(BaseModel):
    slot_id: str = Field(description="The image's slot id, exactly as listed.")
    claim: str = Field(
        description="The ONE thing a reader should understand from this picture alone, as a full sentence that states a point "
        "('Most of the time goes into validation, not training'), never a topic ('The validation step')."
    )
    parts: list[str] = Field(
        description="The named things the picture must show, 2-8 short labels in the post's own words, in the order the text "
        "gives them (the steps, the layers, the options, the quantities)."
    )
    relation: Relation = Field(description="How the parts relate; pick the one the passage is really about.")
    anchor: str = Field(description="5-20 words copied exactly from the post: the sentence this picture serves.")
    form: str = Field(
        "",
        description="The exact visual this picture must be when the text names or demonstrates one ('lollipop chart', "
        "'Sankey diagram', 'decision tree'): keep a planned form unless the text clearly shows another. '' when any "
        "picture that delivers the claim will do.",
    )


class ImageBriefs(BaseModel):
    briefs: list[SlotBrief] = Field(description="One entry per listed image, in order.")


@dataclass(frozen=True)
class SlotAsk:
    """One in-body slot as the brief call sees it."""

    slot_id: str
    kind: str
    purpose: str
    brief: str
    context: str
    form: str = ""


def wants_detail(kind: str) -> bool:
    """Only images the body room draws get a detail (the opener, the meme and code-run charts have their own rooms)."""
    return kind in BODY_KINDS


MAX_FORM = 80


def clean(
    *, claim: object, parts: object, relation: object, anchor: object, markdown: str, brief: str = "", form: object = ""
) -> dict[str, Any]:
    """A stored detail from raw fields: trimmed, the relation checked, a made-up anchor dropped. {} when it says nothing."""
    text = " ".join(str(claim or "").split())[:MAX_CLAIM]
    names = [" ".join(str(p).split())[:MAX_PART] for p in (parts if isinstance(parts, list | tuple) else [])]
    names = list(dict.fromkeys(n for n in names if n))[:MAX_PARTS]
    rel = str(relation or "") if str(relation or "") in RELATIONS else ""
    quote = " ".join(str(anchor or "").split())
    # An anchor must be a real passage: three words or fewer prove nothing, and one not in the post was invented.
    quote = quote if len(quote.split()) > 3 and anchored(quote, markdown) else ""
    shape = " ".join(str(form or "").split())[:MAX_FORM]
    if not text and not names:
        return {"form": shape, "for": brief} if shape else {}
    found = {"claim": text, "parts": names, "relation": rel, "anchor": quote[:300], "for": brief}
    return {**found, "form": shape} if shape else found


def detail_for(detail: object, brief: str) -> dict[str, Any]:
    """The stored detail when it still belongs to this brief ({} once the author rewrote the brief, or for older images)."""
    if not isinstance(detail, dict) or not (detail.get("claim") or detail.get("parts") or detail.get("form")):
        return {}
    return detail if str(detail.get("for") or "") == brief else {}


def templates_for(detail: dict[str, Any] | None) -> tuple[str, ...]:
    """The diagram templates that fit this slot's relation, best first (() when the relation is unknown)."""
    return RELATION_TEMPLATES.get(str((detail or {}).get("relation") or ""), ())


def describe(detail: dict[str, Any] | None, *, templates: bool = False) -> str:
    """The detail as a prompt block ('' when there is none). ``templates`` adds the templates that fit the relation."""
    if not detail:
        return ""
    lines = ["What the written text needs from this picture (read from the finished post):"]
    if detail.get("claim"):
        lines.append(f"- Claim the picture must deliver: {detail['claim']}")
    if detail.get("parts"):
        lines.append("- Parts it must show, in the post's words: " + "; ".join(str(p) for p in detail["parts"]))
    relation = str(detail.get("relation") or "")
    if relation:
        lines.append(f"- How the parts relate: {relation} ({RELATION_HINTS.get(relation, '')})")
        fits = RELATION_TEMPLATES.get(relation, ())
        if templates and fits:
            lines.append("- Diagram templates built for that relation: " + ", ".join(f"`{t}`" for t in fits))
    if detail.get("anchor"):
        lines.append(f'- The passage it serves: "{detail["anchor"]}"')
    return "\n".join(lines) + "\n"


def claim_of(detail: dict[str, Any] | None) -> str:
    return str((detail or {}).get("claim") or "")


def form_of(form: str, detail: dict[str, Any] | None) -> str:
    """The exact visual an image must be: the planned form (a roundup example) wins, else what the text named."""
    return " ".join((form or str((detail or {}).get("form") or "")).split())[:MAX_FORM]


def form_line(form: str) -> str:
    """The prompt line that holds every idea to an exact form ('' when there is none)."""
    if not form:
        return ""
    return (
        f"This image must be a **{form}**: the text names that exact visual. Every idea is a {form}, drawn well; vary the "
        f"data, the story and the emphasis, never the form. A different kind of picture is wrong here, however good.\n"
    )


async def refresh(
    llm: LLM,
    settings: Settings,
    *,
    title: str,
    markdown: str,
    slots: Sequence[SlotAsk],
    usage: UsageSink | None = None,
) -> dict[str, dict[str, Any]]:
    """Read every listed slot from the written post in one call: slot id -> detail. A slot the model skipped, or whose
    answer says nothing, is simply absent; an error returns {} (the old briefs stand)."""
    asks = [s for s in slots if wants_detail(s.kind)]
    if not asks or not markdown.strip():
        return {}
    listed = "\n\n".join(
        f"### `{s.slot_id}` ({s.kind})\nPlanned purpose: {s.purpose or '(none)'}\nPlanned brief: {s.brief or '(none)'}\n"
        + (f"Planned form: {s.form}\n" if s.form else "")
        + f"Text around it (`>>> IMAGE HERE <<<` marks its position):\n<context>\n{s.context}\n</context>"
        for s in asks
    )
    relations = "\n".join(f"- `{r}`: {hint}" for r, hint in RELATION_HINTS.items())
    try:
        result = await llm.structured(
            task="image briefs",
            system=[SystemBlock(raw("image_briefs_system"), cache=True, ttl="1h"), post_block(markdown)],
            prompt=render("image_briefs", title=title, count=len(asks), slots=listed, relations=relations),
            schema=ImageBriefs,
            effort=settings.effort_image_briefs,
            max_tokens=6000,
            usage=usage,
        )
    except LLMError as exc:
        log.info("Image briefs could not be read from the post: %s", exc)
        return {}
    by_id = {s.slot_id: s for s in asks}
    out: dict[str, dict[str, Any]] = {}
    for entry in result.briefs:
        ask = by_id.get(entry.slot_id.strip().strip("`"))
        if ask is None or ask.slot_id in out:
            continue
        detail = clean(
            claim=entry.claim,
            parts=entry.parts,
            relation=entry.relation,
            anchor=entry.anchor,
            markdown=markdown,
            brief=ask.brief,
            form=entry.form or ask.form,
        )
        if detail:
            out[ask.slot_id] = detail
    return out


__all__ = [
    "RELATIONS",
    "RELATION_HINTS",
    "RELATION_TEMPLATES",
    "ImageBriefs",
    "Relation",
    "SlotAsk",
    "SlotBrief",
    "claim_of",
    "clean",
    "describe",
    "detail_for",
    "form_line",
    "form_of",
    "refresh",
    "templates_for",
    "wants_detail",
]
