"""The room for in-body images (illustration, diagram, chart, screenshot, icon): the same flow as the opener and closer.

1. **Pitch** (``BodyIdeas``): a few different ways to show this spot of the post (a diagram vs. a chart vs. an
   illustrated metaphor), each quoting the passage it serves; seeded angle cards keep runs varied.
2. **Draw** the best ``image_body_candidates`` at once (one design call each, Claude SVG or Vega-Lite, linted and
   snapped to the post's colors).
3. **Judge** them as pictures (``judge.judge_sheet``) against the author's reference diagrams, refine the best one
   with its fix (kept only if ``judge.rejudge`` says it helped), and keep the best ``image_finalists`` for the author
   to swap between. What the judge says each picture shows becomes its alt text.

What the picture has to deliver comes from the written post (``images/briefs.py``, ``BodyContext.detail``): the
claim, its parts and how they relate. The relation picks the diagram template (``settle_templates``), the ideas drawn
are spread across kinds and templates (``spread``), a code-drawn diagram is also judged in the other layouts code can
draw from the same fill (``BodyRoom.with_layouts``, no model call), and the judge scores every candidate on whether
it delivers the claim.

Every call sends the room's system prompt with the static menus (diagram templates, chart recipes, slide icons) and the post's
cached block (``story.post_block``); only the slot's own text goes in the prompt.

The pitches live in ``ProjectImage.ideas`` so the ideas board, Redraw and picking an idea need no new pitching call.
"""

from __future__ import annotations

import asyncio
import functools
import json
import logging
import random
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, get_args

from pydantic import BaseModel, Field, create_model

from inferno_ghostwriter.config import Settings, fanout
from inferno_ghostwriter.images import aspect as shapes
from inferno_ghostwriter.images import (
    briefs,
    cards,
    casting,
    chart_lint,
    charts,
    houserules,
    medium,
    paint_refs,
    paint_rules,
    raster,
    slides,
)
from inferno_ghostwriter.images import mix as visual_mix
from inferno_ghostwriter.images.base import (
    REPAIR_MAX_TOKENS,
    Drawn,
    ImageProviderError,
    draw_with_retry,
    gather_with_grace,
    guest_pitches,
    repair_note,
    thumbnail_png,
)
from inferno_ghostwriter.images.diagrams import TEMPLATES, DiagramSpec, layout_name, parse_diagram, render_diagram_png
from inferno_ghostwriter.images.diagrams import menu as diagram_menu
from inferno_ghostwriter.images.diagrams import variants as diagram_layouts
from inferno_ghostwriter.images.diagrams.origin import VALUE_LISTS
from inferno_ghostwriter.images.judge import Sheet, alt_from, judge_sheet, painted_kinds, rank_pitches, rejudge, skip_note, to_refine
from inferno_ghostwriter.images.kinds import BODY_KINDS, KINDS
from inferno_ghostwriter.images.lint import lint
from inferno_ghostwriter.images.palettes import Scheme
from inferno_ghostwriter.images.pychart import PythonChart
from inferno_ghostwriter.images.references import ReferenceLibrary, load_png
from inferno_ghostwriter.images.render import prepare_vega_spec, svg_to_png, vega_to_png
from inferno_ghostwriter.images.signals import JUDGING, PITCHING, REFINING, drawing, stage
from inferno_ghostwriter.images.slides import archetypes as slide_layouts
from inferno_ghostwriter.images.specs import ChartSpec, SvgSpec
from inferno_ghostwriter.images.story import anchored, deal, post_block, with_post
from inferno_ghostwriter.llm import LLM, LLMError, SystemBlock
from inferno_ghostwriter.llm.base import LLMImagesUnsupportedError, LLMLimitError, LLMNotConfiguredError, UsageSink
from inferno_ghostwriter.llm.router import chosen_medium
from inferno_ghostwriter.prompts import raw, render

log = logging.getLogger(__name__)

# Views of the kind table (``images/kinds.py``): in-body kinds GPT may paint instead of Claude drawing them (wordless
# pictures) and their size, the width each kind's SVG is rendered at, and how a slot of each kind may be drawn (a
# diagram may become a chart or an illustrated metaphor; a screenshot shows a real screen, an icon anchors a list).
PAINTABLE = tuple(k for k in BODY_KINDS if KINDS[k].paintable)
PAINT_SIZE = {k: KINDS[k].paint_size for k in PAINTABLE}
RENDER_WIDTH = {k: KINDS[k].render_width for k in BODY_KINDS}
KIND_OPTIONS = {k: KINDS[k].redraw_as for k in BODY_KINDS}
PITCHES = 4
# Ideas tried one by one after every picked candidate failed to draw (with 2 candidates, all 4 pitches get a go).
RESCUE_TRIES = 2
# How wide the judge sees a painted diagram, so its lettering can be read (as painted cheat sheets are).
LETTERED_WIDTH = 1200
DIAGRAM = "claude-diagram"
SLIDE = slides.PROVIDER


class BodyIdea(BaseModel):
    kind: str = Field(description="How to draw it: one of the kinds allowed for this slot.")
    hook: str = Field(description="What this image adds for the reader, in one sentence.")
    concept: str = Field(description="What the picture shows, concretely enough to draw: layout, elements, labels, data.")
    reader_takeaway: str = Field(description="At a glance a reader sees ___ and understands ___.")
    anchor: str = Field("", description="5-15 words copied exactly from the post that this image serves.")
    template: str = Field(
        "",
        description="For a diagram: a template id from the list (code draws it cleanly). For a diagram, icon or chart: "
        "'slide:<layout>' for a slide layout from the list (key points, a big number, three stats, old vs new...; code places "
        "every box), or 'slide' to place a presentation slide's elements freely. For a chart: a chart recipe id from the "
        "list (code builds a polished chart from your rows), 'python' for a chart drawn by Python plotting code (any form "
        "Vega-Lite does poorly: Sankey, treemap, UpSet, ridgeline, network, chord...), or '' for a Vega-Lite chart you "
        "design freely. For a screenshot: a card type "
        "('code_card', 'terminal_card', 'prompt_card') to show the post's own code, shell session or prompt with callouts. "
        "'' to draw freehand.",
    )
    art_direction: str = Field("", description=medium.ART_DIRECTION)


class DiagramDesign(BaseModel):
    """A diagram template filled with the post's words (code lays it out; see images/diagrams)."""

    diagram: DiagramSpec
    caption: str = Field(description="Caption in the author's style, without the credit.")


@functools.cache
def diagram_design(template: str) -> type[DiagramDesign]:
    """:class:`DiagramDesign` for one template. The template is always chosen before the call, and the schema of all of
    them together is longer than a Windows command line, which is how Claude Code takes it."""
    for spec in get_args(get_args(DiagramSpec)[0]):
        if spec.model_fields["template"].default == template:
            return create_model("DiagramDesign", __base__=DiagramDesign, diagram=(spec, ...))
    return DiagramDesign


# The canvas a slide of each kind is designed on when the author chose no shape.
SLIDE_CANVAS_HINT = {
    "icon": "`banner` (1600x600) for a row of 2-4 icons, `1:1` (1200x1200) for a single icon",
    "diagram": "`16:9` (1600x900) unless the idea's shape clearly wants `1:1` or `4:5`",
    "chart": "`16:9` (1600x900)",
}
SLIDE_DATA_NOTE = (
    "Numbers: use only numbers the post gives; when the point needs numbers the post does not give, make them realistic "
    "but illustrative and set `data_is_illustrative` (the caption then says so). Never name a dataset or source for them."
)


def slide_kinds(kinds: list[str], providers: list[str]) -> list[str]:
    """The sheet's kinds plus ``slide`` when any candidate was designed as a slide (its slop tells are judged too)."""
    return [*kinds, "slide"] if SLIDE in providers else kinds


class BodyIdeas(BaseModel):
    concepts: list[BodyIdea] = Field(description="Distinct ideas, as many as asked, each a different way to show it.")


@dataclass(frozen=True)
class OnShow:
    """The code-drawn diagram on show, when the author asks ChatGPT to paint that same idea."""

    png: bytes
    # The words it shows, which the painting letters exactly.
    words: tuple[str, ...] = ()
    # The redraw's critique and twist, worded for a painter (no design source).
    note: str = ""


@dataclass
class BodyContext:
    kind: str
    slot_id: str
    title: str
    purpose: str
    brief: str
    visual_style: str
    brand: str
    image_guidance: str
    siblings: str
    builds_on: str
    context: str
    markdown: str
    palette: tuple[str, ...] = ()
    scheme: Scheme | None = None
    note: str = ""
    seed: int | None = None
    reference: bytes | None = None
    # The shape the author chose ("16:9", "3:2", "1:1", "4:5"; see images/aspect.py); "" = the kind's own.
    aspect: str = ""
    # For GPT paintings (``memes.ArtDirection``): the author's own visual style ("" = the house look), the brand motif,
    # the author's words about images, and a cast the author pinned.
    paint_style: str = ""
    motif: str = ""
    taste: str = ""
    cast: str = ""
    # The author's edits that still hold for this picture ("make it a human"): a redraw keeps the cast they asked for.
    edits: tuple[str, ...] = ()
    # What the written text needs from this picture (``images/briefs.py``: claim, parts, relation, anchor); {} for an
    # image made before briefs were read from the post, or once the author rewrote its brief.
    detail: dict[str, Any] = field(default_factory=dict)
    # The exact visual this image must be when the text names one ("Lollipop chart"; ``briefs.form_of``): every idea
    # is that form and the judge holds candidates to it. "" = any picture that serves the text.
    form: str = ""
    # The post's visual mix (``images/mix.py``): the shape suggested for this slot and those of the other images.
    planned_shape: str = ""
    sibling_shapes: tuple[str, ...] = ()
    # Makers the author's Priorities rule out ("paint", "python", "recipe"; ``images/priorities.MAKERS``).
    makers_avoided: tuple[str, ...] = ()
    # Set only when a plain redraw has ChatGPT paint the code-drawn diagram on show.
    on_show: OnShow | None = None


_SOURCE_CLAIM = re.compile(
    r"^\s*(?:data(?:set)?|source|records?)\s*:|\bvia\s+\w*_?datasets?\b|\bvega[_ ]datasets?\b"
    r"|\b(?:records?|dataset)\b.{0,60}\bunavailable\b|\boriginal illustrative values\b",
    re.IGNORECASE,
)


def clean_chart_caption(caption: str, illustrative: bool) -> str:
    """An illustrative chart never names a dataset or source for its made-up values; it says so plainly instead."""
    if not illustrative:
        return caption
    parts = [p.strip() for p in re.split(r"[;\n]|(?<=[.!?])\s+", caption) if p.strip()]
    kept = [p for p in parts if not _SOURCE_CLAIM.search(p)]
    text = "; ".join(kept).strip(" ;")
    text = re.sub(r"\(\s*illustrative data\s*\)", "", text, flags=re.IGNORECASE).strip(" ;")
    return f"{text} (illustrative data)" if text else "Illustrative data"


def _canvas(svg: str) -> tuple[int, int]:
    match = re.search(r'viewBox="\s*[-\d.]+[\s,]+[-\d.]+[\s,]+([\d.]+)[\s,]+([\d.]+)', svg)
    return (round(float(match.group(1))), round(float(match.group(2)))) if match else (1600, 900)


def templates_line(kinds: tuple[str, ...]) -> str:
    """What the pitch prompt says about templates for the kinds a slot may be drawn as."""
    parts = []
    if "diagram" in kinds:
        parts.append("the diagram templates listed in the system prompt (for a `diagram`)")
    if any(k in slides.KINDS for k in kinds):
        parts.append(
            "`slide` (for a "
            + " or ".join(f"`{k}`" for k in kinds if k in slides.KINDS)
            + "): designed as one clean presentation slide, the Slides rules in the system prompt; strong for a row of "
            "icons, a number that is the point, a flow with icons, an old-vs-new comparison; or `slide:<layout>` for one "
            "of these layouts, where code places every box: "
            + ", ".join(f"`slide:{lay.id}` ({lay.name})" for k in kinds for lay in slide_layouts.layouts_for(k))
        )
    if "chart" in kinds:
        parts.append(
            "for a `chart`: a recipe id when the chart is exactly that form ("
            + ", ".join(f"`{r}`" for r in charts.RECIPES)
            + "; code builds it polished), `python` for a form Vega-Lite does poorly (drawn by Python code when example "
            "code may run, else as Vega-Lite), or '' to design any other chart freely in Vega-Lite"
        )
    if "screenshot" in kinds:
        parts.append(
            "`code_card`, `terminal_card` or `prompt_card` (for a `screenshot`): the post's own code, shell session or "
            "LLM prompt drawn as a polished window with highlighted lines and 2-3 callouts (only when the post has that block)"
        )
    return "; ".join(parts) if parts else "(none: this kind is drawn freehand)"


def as_slide(kind: str, template: str, *, builds_on: str = "", form: str = "") -> bool:
    """Whether an idea is designed as a slide: it asked for one, or it is a diagram with no code template (a slide
    replaced the freehand SVG diagram, which stays only in Freeform, for an image that builds on another, and for an
    exact form no template draws: a Sankey must be drawn as one, not turned into a slide)."""
    if kind not in slides.KINDS:
        return False
    if is_slide(template):
        return True
    return kind == "diagram" and template not in TEMPLATES and not builds_on and not form and not houserules.freeform()


def is_slide(template: str) -> bool:
    """Whether a template asks for a slide: placed freely (`slide`) or by a named layout (`slide:key_points`)."""
    return template == slides.TEMPLATE or template.startswith(f"{slides.TEMPLATE}:")


def slide_layout(template: str, kind: str) -> str:
    """The layout a `slide:<layout>` template names, when it exists and suits the kind; '' = placed freely."""
    name = template.partition(":")[2] if template.startswith(f"{slides.TEMPLATE}:") else ""
    layout = slide_layouts.LAYOUTS.get(name)
    return name if layout is not None and kind in layout.kinds else ""


def way_to_draw(format: str, slot_kind: str) -> dict[str, str] | None:
    """The kind and template a body format id asks for (`slide`, `slide:key_points`, `diagram:decision_tree`), or
    None for a plain kind."""
    head, _, rest = format.partition(":")
    if head == slides.TEMPLATE:
        kind = slot_kind if slot_kind in slides.KINDS else "diagram"
        if rest and kind not in slide_layouts.LAYOUTS.get(rest, slide_layouts.LAYOUTS["key_points"]).kinds:
            kind = "diagram"
        return {"kind": kind, "template": format}
    if head == "diagram" and rest in TEMPLATES:
        return {"kind": "diagram", "template": rest}
    if head == "chart" and (rest in charts.RECIPES or rest == PYTHON_CHART):
        return {"kind": "chart", "template": rest}
    return None


PYTHON_CHART = "python"
# Diagram templates that carry numbers (they may be the post's): never painted as an infographic.
VALUE_TEMPLATES = frozenset(VALUE_LISTS)
# A screenshot slot may be drawn as a card of the post's own code, shell session or prompt (``images/cards``).
CARD_TEMPLATES = ("code_card", "terminal_card", "prompt_card")
CARD_PROVIDER = "claude-card"
CARD_CANVASES = ("16:9", "3:2", "1:1", "4:5")


def chart_template(form: str) -> str:
    """The chart recipe that draws exactly this form ('Lollipop chart' -> `lollipop`), or ''."""
    said = _words(form)
    if said.strip() == "":
        return ""
    for rid, r in charts.RECIPES.items():
        if any(_words(name) in said for name in (rid, r.name)):
            return rid
    return ""


def _words(text: str) -> str:
    return " " + " ".join(re.findall(r"[a-z0-9]+", text.lower().replace("_", " "))) + " "


def form_template(form: str) -> str:
    """The diagram template that draws exactly this form ('decision tree' -> `decision_tree`), or ''."""
    said = _words(form)
    if said.strip() == "":
        return ""
    for tid, t in TEMPLATES.items():
        if any(_words(name) in said for name in (tid, t.name)):
            return tid
    return ""


def concept_text(idea: dict[str, Any]) -> str:
    parts = [f"Draw it as: {idea.get('kind')}", f"Idea: {idea.get('concept')}", f"Reader takeaway: {idea.get('reader_takeaway')}"]
    if is_slide(str(idea.get("template") or "")):
        parts.append("Built as: one presentation slide (few words, one focus, lots of air)")
    return "\n".join(p for p in parts if not p.endswith(": None"))


def shape_of(idea: dict[str, Any]) -> tuple[str, str]:
    """What kind of picture an idea is: its kind and, for a diagram, its template ('' = drawn freehand)."""
    return str(idea.get("kind") or ""), str(idea.get("template") or "")


def ruled_out(idea: dict[str, Any]) -> bool:
    """Whether the pitch judge vetoed this idea (false, off-topic, mean, or not drawable well in its kind)."""
    return bool((idea.get("panel") or {}).get("vetoed"))


def usable_first(concepts: list[dict[str, Any]], pool: list[int]) -> list[int]:
    """``pool`` with ruled-out ideas moved to the end (kept for a last-resort rescue, never drawn while others remain)."""
    return sorted(pool, key=lambda i: ruled_out(concepts[i]))


def candidates(concepts: list[dict[str, Any]], untried: list[int], count: int) -> list[int]:
    """The untried ideas to draw: spread across kinds and templates (``spread``) over the ideas the judge did not rule
    out; a ruled-out idea only when nothing else is left. Spreading over every idea would reach for a vetoed one just
    because its shape is new."""
    usable = [i for i in untried if not ruled_out(concepts[i])] or untried
    return spread(concepts, usable, count)


def spread(concepts: list[dict[str, Any]], pool: list[int], count: int) -> list[int]:
    """The ideas worth drawing, best first: one of each kind and template before a second of any, so the judge
    compares different pictures (a tree against a table, a diagram against a chart) and not one diagram twice."""
    picks: list[int] = []
    for distinct in (True, False):
        for i in pool:
            if len(picks) >= count:
                return picks
            if i in picks or (distinct and shape_of(concepts[i]) in [shape_of(concepts[j]) for j in picks]):
                continue
            picks.append(i)
    return picks


def mixed_order(order: list[int], concepts: list[dict[str, Any]], planned: str) -> list[int]:
    """The judge's order with a small nudge for the post's visual mix: when an idea in the suggested shape ranks third
    or better, it moves up to second, so it is drawn next to the best idea (the judge still picks between them)."""
    if not planned or len(order) < 2:
        return order
    match = next((i for i in order[:3] if visual_mix.matches(planned, *shape_of(concepts[i]))), None)
    if match is None or match == order[0]:
        return order
    rest = [i for i in order if i != match]
    return [rest[0], match, *rest[1:]]


def settle_templates(concepts: list[dict[str, Any]], detail: dict[str, Any] | None, form: str = "") -> None:
    """The relation picks the template: a diagram idea that named none (or one that does not exist) takes the first
    template built for the slot's relation that no other idea uses; with none left it is designed as a slide (drawn
    freehand only in Freeform). An exact form wins: the template that draws it, else freehand (never another template)."""
    for c in concepts:
        if c.get("kind") == "chart" and c.get("template") not in (
            *charts.RECIPES,
            PYTHON_CHART,
            *(t for t in [c.get("template")] if is_slide(str(t or ""))),
        ):
            c["template"] = ""  # an unknown recipe is designed freely
    if form:
        exact, recipe = form_template(form), chart_template(form)
        for c in concepts:
            if c.get("kind") == "diagram" and not is_slide(str(c.get("template") or "")):
                c["template"] = exact
            elif c.get("kind") == "chart" and c.get("template") in charts.RECIPES and c.get("template") != recipe:
                c["template"] = recipe  # a recipe of another form would draw the wrong chart
        return
    fits = briefs.templates_for(detail)
    used = {str(c.get("template")) for c in concepts if c.get("kind") == "diagram" and c.get("template") in TEMPLATES}
    for c in concepts:
        if c.get("kind") != "diagram" or c.get("template") in TEMPLATES or is_slide(str(c.get("template") or "")):
            continue
        c["template"] = next((t for t in fits if t not in used), "") or ("" if houserules.freeform() else slides.TEMPLATE)
        used.add(c["template"])


class BodyRoom:
    def __init__(self, llm: LLM, settings: Settings) -> None:
        self.llm = llm
        self.settings = settings
        # Draws a chart with Python code when the author lets example code run (set by ``ImageService``).
        self.pychart: PythonChart | None = None
        # The static menus ride in the cached system prompt (the same for every slot of every post), not in prompts.
        self.system = [
            SystemBlock(
                raw("image_system")
                + "\n\n## Diagram templates (code draws these cleanly in the author's style)\n"
                + diagram_menu()
                + "\n\n## Chart recipes (code builds these polished from your rows; any other chart is designed freely)\n"
                + charts.menu()
                + "\n\n"
                + render("image_slide_system", icons=slides.icon_menu()),
                cache=True,
                ttl="1h",
            )
        ]
        self.references = ReferenceLibrary(settings.image_reference_dir)

    # -- pitching -------------------------------------------------------------------------

    def paint_seed(self, ctx: BodyContext) -> str:
        return f"body:{ctx.title}:{ctx.slot_id}"

    async def paints(self, ctx: BodyContext) -> bool:
        """Whether GPT paints this slot (an illustration or icon, the roll in ``raster.use_native``; icons have their
        own share, so about half are code-drawn rows of labelled icons)."""
        kind: raster.PaintKind = "icon" if ctx.kind == "icon" else "illustration"
        if "paint" in ctx.makers_avoided and raster.chosen_medium() != "paint":
            return False
        return ctx.kind in PAINTABLE and await raster.use_native(self.llm, self.settings, self.paint_seed(ctx), kind)

    async def paints_on_request(self, ctx: BodyContext, idea: dict[str, Any] | None) -> bool:
        """Whether the author asked for a painting ("Who makes it") that this slot's shares would not make by
        themselves: a diagram, or an idea of another kind than its slot. Never a chart, a screen or a diagram that
        prints numbers (``paint_rules``); the picture on show was already checked by what it really shows."""
        if chosen_medium() != "paint" or ctx.kind not in paint_rules.ON_REQUEST:
            return False
        idea = idea or {}
        kind = str(idea.get("kind") or ctx.kind)
        template = str(idea.get("template") or "") or (form_template(ctx.form) if ctx.form else "")
        if ctx.on_show is None and paint_rules.idea_refusal(kind, template, builds_on=bool(ctx.builds_on)):
            return False
        return await raster.can_paint(self.llm)

    async def _paint_asked(self, idea: dict[str, Any] | None, ctx: BodyContext, usage: UsageSink | None, note: str = "") -> Drawn | None:
        """The painting the author asked for: an infographic for a diagram idea, else a wordless illustration."""
        if str((idea or {}).get("kind") or ctx.kind) == "diagram":
            return await self._infographic(idea or {}, ctx, usage, note=ctx.on_show.note if ctx.on_show else note)
        return await self._painted(idea, ctx, usage, note=note)

    async def paints_infographic(self, ctx: BodyContext, idea: dict[str, Any]) -> bool:
        """Whether one more candidate is painted by GPT as an infographic, words included: only for a diagram with no
        numbers (a value diagram's numbers may be the post's, and a chart's always matter), no exact form to match and
        no image it builds on; then a share of such slots (``infographic_share``)."""
        if ctx.kind != "diagram" or ctx.form or ctx.builds_on or str(idea.get("kind") or ctx.kind) != "diagram":
            return False
        if "paint" in ctx.makers_avoided:
            return False
        if str(idea.get("template") or "") in VALUE_TEMPLATES:
            return False
        return await raster.use_native(self.llm, self.settings, self.paint_seed(ctx) + ":infographic", "infographic")

    def infographic_brief(self, idea: dict[str, Any], ctx: BodyContext) -> str:
        """The painting brief for an explainer infographic of one diagram idea: the parts and the claim as the only
        words, quoted so the judge can check the lettering."""
        parts = [str(p) for p in (ctx.detail or {}).get("parts") or []][:8]
        words = [ctx.detail.get("claim", "")] if ctx.detail and ctx.detail.get("claim") else []
        subject = [
            f"An explainer infographic for the blog post '{ctx.title}'. Its job: {ctx.purpose}",
            f"The diagram: {idea.get('concept') or ctx.brief}",
        ]
        if ctx.form:
            subject.append(f"Its form: {ctx.form}; a picture of another form is wrong here.")
        elif (template := TEMPLATES.get(str(idea.get("template") or ""))) is not None:
            subject.append(f"Its form: {template.name}.")
        if idea.get("reader_takeaway"):
            subject.append(f"What a reader should get at a glance: {idea['reader_takeaway']}")
        rules = ""
        if ctx.on_show is not None and ctx.on_show.words:
            quoted = "; ".join(f'"{w}"' for w in ctx.on_show.words)
            subject.append(f"Every word in it, lettered exactly as quoted and placed as in the attached diagram: {quoted}")
            parts, words = [], []
        elif not parts:
            rules = (
                "Label each part with one to three plain words taken from the description above, spelled correctly, each "
                "label once. Add no other words, numbers, logos or placeholder text, and no words inside the icons. No title "
                f"bar, footer or source line. {raster.NO_COPIES}"
            )
        if parts:
            subject.append("Its parts, lettered exactly as quoted: " + "; ".join(f'"{p}"' for p in parts))
        if words:
            subject.append(f'A one-line takeaway under it, lettered exactly: "{words[0]}"')
        width, height = shapes.canvas(ctx.aspect) or (1600, 900)
        return raster.prompt_for(
            "\n".join(subject),
            shape=raster.aspect(width, height),
            look="infographic",
            scheme=ctx.scheme,
            palette=ctx.palette,
            motif=ctx.motif,
            taste=ctx.taste,
            art_direction=str(idea.get("art_direction") or ""),
            extra=f"The author asked: {ctx.note}" if ctx.note else "",
            rules=rules,
        )

    async def _infographic(self, idea: dict[str, Any], ctx: BodyContext, usage: UsageSink | None, note: str = "") -> Drawn | None:
        """One painted infographic (None when painting fails: the code-drawn candidates stand). A diagram already on
        show is attached, so the painting keeps its parts, words and connections."""
        brief = self.infographic_brief(idea, ctx)
        content = [raster.Attachment(ctx.on_show.png, "content", "diagram on show")] if ctx.on_show is not None else []
        text, shown = raster.change_request(brief, note=note, reference=ctx.reference, library=content)
        painted = await raster.paint(self.llm, text, attachments=shown, usage=usage)
        if painted is None:
            return None
        png, width, height = painted
        alt = str(idea.get("reader_takeaway") or idea.get("concept") or ctx.purpose)
        spec_text = raster.spec(brief, alt=alt, size=[width, height], look="infographic", seed=self.paint_seed(ctx))
        return Drawn(png, width, height, raster.PROVIDER, spec_text, alt, "")

    async def with_right_words(
        self, idea: dict[str, Any] | None, painting: Drawn, ctx: BodyContext, usage: UsageSink | None
    ) -> Drawn | None:
        """A painted diagram whose lettering the judge has read: misspelled words are painted again once, and None means
        they are still wrong. With no judge that can see it, the painting stands unchecked."""
        for attempt in range(2):
            await stage(*(REFINING if attempt else JUDGING))
            sheet = await self._look(painting, idea, ctx, usage)
            if sheet is None:
                return painting
            painting.score, painting.reads_as, painting.fix = round(sheet.scores[0], 2), sheet.reads_as[0], sheet.fixes[0]
            painting.alt = alt_from(painting.reads_as, painting.alt)
            if sheet.words_ok(0):
                return painting
            if attempt:
                break
            fix = "Correct the lettering: every word spelled exactly as quoted in the brief, each once, and no other words."
            try:
                again = await self.repaint(painting.spec, f"{fix} {sheet.fixes[0]}".strip(), painting.png, usage)
            except ImageProviderError:
                break
            again.reads_as, painting = painting.reads_as, again
        raster.note_miss("ChatGPT misspelled words in this diagram, even after a fix")
        return None

    async def pitch(self, ctx: BodyContext, exclude: list[str], usage: UsageSink | None) -> dict[str, Any]:
        await stage(*PITCHING)
        kinds = KIND_OPTIONS.get(ctx.kind, (ctx.kind,))
        seed = ctx.seed if ctx.seed is not None else random.randrange(1 << 30)
        prompt = render(
            "image_ideas",
            kind=ctx.kind,
            kinds=", ".join(f"`{k}`" for k in kinds),
            count=PITCHES,
            title=ctx.title,
            purpose=ctx.purpose,
            brief=ctx.brief,
            detail=briefs.form_line(ctx.form) + briefs.describe(ctx.detail, templates="diagram" in kinds and not ctx.form),
            note=f"The author's direction for this image: {ctx.note}\n" if ctx.note else "",
            exclude=("These ideas were already used; pitch different ones:\n" + "\n".join(f"- {e}" for e in exclude) + "\n")
            if exclude
            else "",
            cards=deal(ctx.context, seed=seed),
            mix="" if ctx.form else visual_mix.pitch_note(ctx.planned_shape, ctx.sibling_shapes),
            templates=templates_line(kinds),
            siblings=ctx.siblings,
            context=ctx.context,
            medium=medium.body_note(await self.paints(ctx) or await self.paints_on_request(ctx, None), ctx.kind),
        )
        system = with_post(self.system, ctx.markdown)
        ideas = await self.llm.structured(
            task=f"{ctx.kind} image ideas",
            system=system,
            prompt=prompt,
            schema=BodyIdeas,
            effort=self.settings.effort_images,
            max_tokens=8000,
            usage=usage,
        )
        pitches = list(ideas.concepts)
        if pitches and self.settings.secondary.ideation:
            used = {idea.concept.strip().casefold() for idea in pitches}
            guest_prompt = prompt + "\n\nPitch two alternatives to these existing ideas:\n" + "\n".join(idea.concept for idea in pitches)
            results = await guest_pitches(
                self.llm,
                self.settings,
                task=f"{ctx.kind} image ideas",
                system=system,
                prompt=guest_prompt,
                schema=BodyIdeas,
                usage=usage,
            )
            for guest in results:
                for idea in guest.concepts[:2]:
                    key = idea.concept.strip().casefold()
                    if key and key not in used and idea.kind in kinds and anchored(idea.anchor, ctx.markdown):
                        used.add(key)
                        pitches.append(idea)
        concepts = []
        for idea in pitches:
            entry = idea.model_dump()
            entry["kind"] = idea.kind if idea.kind in kinds else kinds[0]
            entry["anchored"] = anchored(idea.anchor, ctx.markdown)
            entry["art_direction"] = medium.clip(idea.art_direction)
            concepts.append(entry)
        if not concepts:
            raise ImageProviderError("Claude did not pitch any ideas for this image. Click Redraw to try again.")
        settle_templates(concepts, ctx.detail, ctx.form)
        # The judge ranks the pitches (one text call, like every room); ideas whose quote is not in the post go last.
        order = list(range(len(concepts)))
        ranking = await rank_pitches(
            self.llm,
            self.settings,
            context=ctx.context,
            candidates=[concept_text(idea) for idea in concepts],
            usage=usage,
            post=post_block(ctx.markdown),
            kinds=[str(idea["kind"]) for idea in concepts],
            claim=briefs.claim_of(ctx.detail),
        )
        if ranking is not None:
            order = ranking.order()
            # Each idea keeps the judge's verdict, like the opening and meme rooms: the board shows the score and note,
            # and a vetoed idea is never drawn while another remains (``ruled_out``).
            for i, concept in enumerate(concepts):
                concept["panel"] = ranking.entry(i)
        order.sort(key=lambda i: not concepts[i]["anchored"])
        order = mixed_order(order, concepts, ctx.planned_shape)
        return {"brief": ctx.brief, "concepts": [concepts[i] for i in order], "chosen": None, "tried": [], "seed": seed}

    # -- drawing ---------------------------------------------------------------------------

    async def run(
        self, ideas: dict[str, Any], ctx: BodyContext, usage: UsageSink | None, *, among: list[int] | None = None
    ) -> tuple[Drawn, int]:
        """Draw the best ideas, judge them, refine the winner; returns the winner (with finalists) and its index.

        ``among`` limits the candidates to those ideas (a new round added to the board)."""
        concepts = ideas["concepts"]
        count = max(1, fanout(self.settings).body_candidates)
        pool = among if among else list(range(len(concepts)))
        untried = usable_first(concepts, [i for i in pool if i not in set(ideas.get("tried", []))])
        # Code-drawn candidates differ in kind or template where the pitches allow it, never by drawing a vetoed idea.
        picks = candidates(concepts, untried, count) or pool[:1] or [0]
        options: list[tuple[int, Drawn]] = []
        blocked: list[LLMError] = []
        await drawing(len(picks))
        asked = not await self.paints(ctx) and await self.paints_on_request(ctx, None)
        if asked:
            # The author asked for a painted diagram: the best ideas that can be painted (no chart, no numbers).
            free = [i for i in (untried or pool) if await self.paints_on_request(ctx, concepts[i])]
            ok = ([i for i in free if not ruled_out(concepts[i])] or free)[:count]
            made = await gather_with_grace([self._paint_asked(concepts[i], ctx, usage) for i in ok])
            options = [(i, d) for i, d in zip(ok, made, strict=True) if d is not None]
            if not ok:
                raster.note_miss("The new ideas all show numbers or charts")
        elif await self.paints(ctx):
            # GPT paints this slot instead of code drawing it: the same number of candidates, all painted, from the
            # ideas of the slot's own kind (a diagram pitch stays a drawing).
            matching = [i for i in pool if concepts[i].get("kind", ctx.kind) == ctx.kind]
            usable = [i for i in untried if not ruled_out(concepts[i])] or untried  # never paint a vetoed idea while another remains
            first = usable[:count] or pool[:1] or [0]
            ideas_ok = [i for i in first if i in matching] or [i for i in matching if i in usable][:count]
            made = await gather_with_grace([self._painted(concepts[i], ctx, usage) for i in ideas_ok])
            options = [(i, d) for i, d in zip(ideas_ok, made, strict=True) if d is not None]
        if not options:  # drawn slot, or generation failed: Claude draws the same pitches
            results = await asyncio.gather(*(self._safe_draw(concepts[i], ctx, "", usage, blocked) for i in picks))
            options = [(i, d) for i, d in zip(picks, results, strict=True) if d is not None]
            # A diagram may also get one painted infographic of its best idea, judged beside the drawings.
            if options and not asked and await self.paints_infographic(ctx, concepts[options[0][0]]):
                info = await self._infographic(concepts[options[0][0]], ctx, usage)
                if info is not None:
                    options.append((options[0][0], info))
        if not options and not blocked:
            options = await self._next_that_draws(concepts, [i for i in untried if i not in picks], ctx, usage, blocked)
        if not options and blocked:
            raise blocked[0]  # the usage limit or sign-in, as it is: no other idea would have drawn either
        if not options:
            raise ImageProviderError("None of the ideas for this image could be drawn. Click Redraw to try again.")
        options = self.with_layouts(options, ctx)
        claim = self.claim(ctx)
        keep = max(1, self.settings.image_finalists)
        refs = self.references.for_category("diagram", 2) if ctx.kind != "screenshot" else []
        await stage(*JUDGING)
        post = post_block(ctx.markdown)
        context = f"An in-body {ctx.kind} for the post '{ctx.title}'. Its job: {ctx.purpose}\nAround it:\n{ctx.context[:3000]}"
        labels = [
            concept_text(concepts[i])
            + (f"\nLaid out as: {d.layout}" if d.layout else "")
            + (" (designed as a slide)" if d.provider == SLIDE else "")
            for i, d in options
        ]
        kinds = [str(concepts[i].get("kind") or ctx.kind) for i, _ in options]
        sheet = await judge_sheet(
            self.llm,
            self.settings,
            context=context,
            candidates=labels,
            pngs=[thumbnail_png(d.png, LETTERED_WIDTH) if asked else thumbnail_png(d.png) for _, d in options],
            references=[*(load_png(refs, 512) if refs else []), *([ctx.reference] if ctx.reference else [])],
            reference_note="the author's own diagrams: the quality and style to aim for",
            kinds=slide_kinds(painted_kinds(kinds, [d.provider == raster.PROVIDER for _, d in options]), [d.provider for _, d in options]),
            usage=usage,
            post=post,
            claim=claim,
        )
        if sheet is not None:
            # A painting whose words came out wrong never wins over a drawing (it stays a finalist below them).
            ranked = sorted(sheet.order(), key=lambda k: options[k][1].provider == raster.PROVIDER and not sheet.words_ok(k))
            order = ranked[:keep]
            best = ranked[0]
            for k, (i, d) in enumerate(options):
                d.score, d.reads_as, d.fix = round(sheet.scores[k], 2), sheet.reads_as[k], sheet.fixes[k]
                d.alt = alt_from(d.reads_as, d.alt)
                # An idea drawn in two layouts keeps what the judge said about the better one.
                if k == best or all(j != i for j, _ in options[:k]):
                    concepts[i]["reads_as"] = sheet.reads_as[k]
                    if sheet.fit(k):
                        concepts[i]["concept_fit"] = sheet.fit(k)
            for best_k in to_refine(sheet.scores, order, self.settings, sheet.concept_fit):
                if not sheet.fixes[best_k]:
                    continue
                await stage(*REFINING)
                i, current = options[best_k]
                if current.provider == raster.PROVIDER:
                    try:
                        fixed: Drawn | None = await self.repaint(current.spec, sheet.fixes[best_k], current.png, usage)
                    except ImageProviderError:
                        fixed = None
                elif current.provider == DIAGRAM:
                    fixed = await self._refill(concepts[i], current, ctx, sheet.fixes[best_k], usage)
                else:
                    fixed = await self._safe_draw(concepts[i], ctx, self._fix_note(sheet.fixes[best_k], current), usage)
                if fixed is None:
                    continue
                # One small look at both versions: the fix stays only if it helped, and the kept one has its own score.
                second = await rejudge(
                    self.llm,
                    self.settings,
                    context=context,
                    candidate=labels[best_k],
                    fix=sheet.fixes[best_k],
                    before=current.png,
                    after=fixed.png,
                    usage=usage,
                    post=post,
                    kind=kinds[best_k],
                    claim=claim,
                )
                if second is None:
                    fixed.score, fixed.reads_as = current.score, current.reads_as  # its fix is applied: none left
                elif second.keep_after:
                    fixed.score, fixed.reads_as = second.score, second.reads_as or current.reads_as
                    if second.concept_fit:
                        concepts[i]["concept_fit"] = second.concept_fit
                else:
                    current.score, current.reads_as = second.score, second.reads_as or current.reads_as
                    current.alt = alt_from(current.reads_as, current.alt)
                    continue
                fixed.alt = alt_from(fixed.reads_as, fixed.alt)
                options[best_k] = (i, fixed)
        else:
            order = list(range(min(keep, len(options))))
            ideas["review"] = {"skipped": True, "note": skip_note()}  # the card says the pictures were not compared
        if sheet is not None:
            ideas.pop("review", None)
        lettered = sheet is None or sheet.words_ok(order[0])
        if asked and not lettered and options[order[0]][1].provider == raster.PROVIDER:
            i, painting = options[order[0]]
            good = await self.with_right_words(concepts[i], painting, ctx, usage)
            if good is not None:
                options[order[0]] = (i, good)
            elif (drawn := await self._safe_draw(concepts[i], ctx, "", usage)) is not None:
                options.append((i, drawn))
                order = [len(options) - 1, *order][:keep]
        elif sheet is not None and order and not asked:
            swapped = await self.escalate(concepts, ideas, options, order[0], ctx, usage, context=context, post=post, claim=claim)
            if swapped is not None:
                options.append(swapped)
                order = [len(options) - 1, *order][:keep]
        finalists = []
        for k in order:
            i, d = options[k]
            d.label = raster.shown_label(
                str(concepts[i].get("hook") or concepts[i].get("concept", "")) + (f" ({d.layout})" if d.layout else ""), d.provider
            )
            finalists.append((i, d))
        ideas["tried"] = sorted({*ideas.get("tried", []), *(i for i, _ in options)})
        winner_index, winner = finalists[0]
        winner.finalists = [d for _, d in finalists] if len(finalists) > 1 else []
        return winner, winner_index

    async def escalate(
        self,
        concepts: list[dict[str, Any]],
        ideas: dict[str, Any],
        options: list[tuple[int, Drawn]],
        best_k: int,
        ctx: BodyContext,
        usage: UsageSink | None,
        *,
        context: str,
        post: SystemBlock,
        claim: str,
    ) -> tuple[int, Drawn] | None:
        """When the best picture still scores below ``escalate_below``, polishing it again rarely saves it: draw the
        best untried idea of a different kind of picture once (another kind or template; never for an exact form or an
        image that builds on another) and keep it only if the judge prefers it. Returns the new option or None."""
        i, best = options[best_k]
        if best.score is None or best.score >= fanout(self.settings).escalate_below or ctx.form or ctx.builds_on:
            return None
        drawn_shapes = {shape_of(concepts[j]) for j, _ in options}
        tried = {*ideas.get("tried", []), *(j for j, _ in options)}
        other = next(
            (
                j
                for j in range(len(concepts))
                if j not in tried
                and shape_of(concepts[j]) not in drawn_shapes
                and concepts[j].get("anchored", True)
                and not ruled_out(concepts[j])
            ),
            None,
        )
        if other is None:
            return None
        await stage(*REFINING)
        fresh = await self._safe_draw(concepts[other], ctx, "", usage)
        if fresh is None:
            return None
        second = await rejudge(
            self.llm,
            self.settings,
            context=context,
            candidate=concept_text(concepts[other]),
            fix=f"Show it as a different kind of picture: {concepts[other].get('kind')} {concepts[other].get('template') or ''}".strip(),
            before=best.png,
            after=fresh.png,
            usage=usage,
            post=post,
            kind=str(concepts[other].get("kind") or ctx.kind),
            claim=claim,
        )
        if second is None or not second.keep_after or second.score <= best.score:
            return None
        fresh.score, fresh.reads_as = second.score, second.reads_as
        fresh.alt = alt_from(fresh.reads_as, fresh.alt)
        if second.concept_fit:
            concepts[other]["concept_fit"] = second.concept_fit
        log.info("Body image %s: swapped a weak %s for %s", ctx.slot_id, shape_of(concepts[i]), shape_of(concepts[other]))
        return other, fresh

    @staticmethod
    def claim(ctx: BodyContext) -> str:
        """What the picture is there to say: the claim read from the written post, else the planner's purpose (and the
        exact form it must take, when the text names one)."""
        said = briefs.claim_of(ctx.detail) or ctx.purpose
        return f"{said} It must be a {ctx.form}; a picture of another form is wrong here." if ctx.form else said

    def with_layouts(self, options: list[tuple[int, Drawn]], ctx: BodyContext) -> list[tuple[int, Drawn]]:
        """Each code-drawn diagram followed by the other layout code can draw from the same fill (a pipeline as a
        list, a funnel as radial bars, a stack as rings): a second candidate for the judge with no model call."""
        from inferno_ghostwriter.images.palettes import scheme as house_scheme

        out: list[tuple[int, Drawn]] = []
        for i, d in options:
            out.append((i, d))
            if d.provider != DIAGRAM:
                continue
            try:
                filled = parse_diagram(json.loads(d.spec))
                for other in diagram_layouts(filled)[:1]:
                    png, w, h = render_diagram_png(other, ctx.scheme or house_scheme("inferno", "white"))
                    d.layout = layout_name(filled)
                    out.append((i, Drawn(png, w, h, DIAGRAM, other.model_dump_json(), d.alt, d.caption, layout=layout_name(other))))
            except (ValueError, ImageProviderError) as exc:  # the first layout is still a candidate
                log.info("A diagram's other layout could not be drawn: %s", exc)
        return out

    async def _refill(self, idea: dict[str, Any], current: Drawn, ctx: BodyContext, fix: str, usage: UsageSink | None) -> Drawn | None:
        """A code-drawn diagram rebuilt with the judge's fix, in the template it is drawn in now (which may be another
        layout of the idea's own template)."""
        try:
            template = str(json.loads(current.spec).get("template") or "")
            if template not in TEMPLATES:
                return None
            fixed = await self.diagram(template, concept_text(idea), ctx, self._fix_note(fix, current), usage)
        except (ValueError, ImageProviderError, LLMError) as exc:
            log.info("A diagram could not be rebuilt with its fix: %s", exc)
            return None
        fixed.layout = current.layout
        return fixed

    async def _look(self, drawn: Drawn, idea: dict[str, Any] | None, ctx: BodyContext, usage: UsageSink | None) -> Sheet | None:
        """The judge's look at one picture on its own (None when no model could see it). A painted diagram is shown
        larger, with the words it was asked for, so its spelling can be read."""
        painted = drawn.provider == raster.PROVIDER
        said = concept_text(idea) if idea else ctx.brief
        lettered = painted and ctx.kind == "diagram"
        if lettered:
            said += "\nThe painter's brief, with its words quoted:\n" + str((raster.load(drawn.spec) or {}).get("prompt") or "")[:3000]
        return await judge_sheet(
            self.llm,
            self.settings,
            context=f"An in-body {ctx.kind} for the post '{ctx.title}'. Its job: {ctx.purpose}\nAround it:\n{ctx.context[:3000]}",
            candidates=[said],
            pngs=[thumbnail_png(drawn.png, LETTERED_WIDTH) if lettered else thumbnail_png(drawn.png)],
            kinds=painted_kinds([ctx.kind], [painted]),
            usage=usage,
            post=post_block(ctx.markdown),
            claim=self.claim(ctx),
        )

    async def score(self, drawn: Drawn, ctx: BodyContext, usage: UsageSink | None) -> Drawn:
        """Judge a picture drawn with no room (an image that builds on another, or a one-candidate setting), so it
        ships with a score, a fix for the next Redraw and alt text from what the judge saw. Never fails the image."""
        sheet = await self._look(drawn, None, ctx, usage)
        if sheet is not None:
            drawn.score, drawn.reads_as, drawn.fix = round(sheet.scores[0], 2), sheet.reads_as[0], sheet.fixes[0]
            drawn.alt = alt_from(drawn.reads_as, drawn.alt)
        return drawn

    def paint_brief(self, idea: dict[str, Any] | None, ctx: BodyContext) -> tuple[str, raster.Look, str]:
        """The painting brief for one idea (or the slot's own brief), its house look and who plays the characters."""
        idea = idea or {}
        concept = str(idea.get("concept") or ctx.brief)
        direction = str(idea.get("art_direction") or "")
        characters = casting.mentions_character(f"{concept} {direction}")
        look = raster.look_for("icon" if ctx.kind == "icon" else "illustration", characters=characters)
        ask = casting.requested_kind(cast=ctx.cast, note=ctx.note, edits=ctx.edits)
        kind = casting.paint_kind(self.paint_seed(ctx), ask)
        what = "An icon" if ctx.kind == "icon" else "An in-body illustration"
        subject = [f"{what} for the blog post '{ctx.title}'. Its job: {ctx.purpose}", f"The picture: {concept}"]
        if idea.get("reader_takeaway"):
            subject.append(f"What a reader should get at a glance: {idea['reader_takeaway']}")
        width, height = shapes.canvas(ctx.aspect) or PAINT_SIZE.get(ctx.kind, (1600, 900))
        brief = raster.prompt_for(
            "\n".join(subject),
            shape=raster.aspect(width, height),
            look=look,
            scheme=ctx.scheme,
            palette=ctx.palette,
            style=ctx.paint_style,
            motif=ctx.motif,
            taste=ctx.taste,
            cast=casting.cast_line(kind),
            art_direction=direction,
            extra=f"The author asked: {ctx.note}" if ctx.note else "",
        )
        return brief, look, kind

    async def _painted(self, idea: dict[str, Any] | None, ctx: BodyContext, usage: UsageSink | None, note: str = "") -> Drawn | None:
        """A painted illustration or icon from the pitch (None when painting is unavailable or fails). ``note`` is a
        redraw's critique and twist."""
        brief, look, kind = self.paint_brief(idea, ctx)
        library = paint_refs.for_painting(self.settings, look, cast_kind=kind, seed=self.paint_seed(ctx))
        text, shown = raster.change_request(brief, note=note, reference=ctx.reference, library=library)
        painted = await raster.paint(self.llm, text, attachments=shown, usage=usage)
        if painted is None:
            return None
        png, width, height = painted
        alt = str((idea or {}).get("reader_takeaway") or (idea or {}).get("concept") or ctx.purpose)
        spec_text = raster.spec(brief, alt=alt, size=[width, height], look=look, cast=kind, seed=self.paint_seed(ctx))
        return Drawn(png, width, height, raster.PROVIDER, spec_text, alt, "")

    async def draw_one(self, idea: dict[str, Any] | None, ctx: BodyContext, variation: str, usage: UsageSink | None) -> Drawn:
        """One picture for one idea (a picked idea, the next idea, a redraw of the idea on show, a slot drawn straight
        from its brief): GPT paints it when this slot is painted and the idea is of the slot's own kind, else code
        draws it (also when the painting fails)."""
        kind = str((idea or {}).get("kind") or ctx.kind)
        if kind == ctx.kind and await self.paints(ctx):
            painted = await self._painted(idea, ctx, usage, note=variation)
            if painted is not None:
                return painted
        elif await self.paints_on_request(ctx, idea):
            painted = await self._paint_asked(idea, ctx, usage, note=variation)
            if painted is not None and kind != "diagram":
                return painted
            if painted is not None:
                if (good := await self.with_right_words(idea, painted, ctx, usage)) is not None:
                    return good
                # Code draws the same idea; the painting stays beside it for the author to pick anyway.
                drawn = await self.draw(idea, ctx, variation, usage)
                hook = str((idea or {}).get("hook") or (idea or {}).get("concept") or ctx.purpose)
                drawn.label, painted.label = raster.shown_label(hook, drawn.provider), raster.shown_label(hook, painted.provider)
                drawn.finalists = [drawn, painted]
                return drawn
        return await self.draw(idea, ctx, variation, usage)

    async def repaint(
        self,
        spec: str,
        instruction: str,
        current: bytes | None,
        usage: UsageSink | None,
        *,
        aspect: str = "",
        kept: tuple[str, ...] = (),
    ) -> Drawn:
        """Paint a painting again from its stored brief. With ``current`` (an edit, or the judge's fix) GPT changes
        that picture as ``instruction`` asks and keeps the rest; without it (a redraw) ``instruction`` is the twist.
        ``aspect`` (a shape the author chose) replaces the shape the brief asked for; ``kept`` are the author's earlier
        edits, which the current picture already shows."""
        stored = raster.load(spec) or {}
        base = str(stored.get("prompt") or "")
        if not base:
            raise ImageProviderError("This painting has no stored prompt. Redraw it instead.")
        if (size := shapes.canvas(aspect)) is not None:
            base = re.sub(r"^Aspect ratio: .*$", f"Aspect ratio: {raster.aspect(*size)}.", base, count=1, flags=re.MULTILINE)
        look, cast, seed = str(stored.get("look") or ""), str(stored.get("cast") or "person"), str(stored.get("seed") or "")
        library = paint_refs.for_painting(self.settings, look, cast_kind=cast, seed=seed) if look in raster.LOOKS else []  # type: ignore[arg-type]
        text, shown = raster.change_request(base, note=instruction, current=current, library=library, kept=kept)
        painted = await raster.paint(self.llm, text, attachments=shown, usage=usage)
        if painted is None:
            raise ImageProviderError(raster.failed("ChatGPT paints this picture", "Try again, or Redraw to let code draw the idea."))
        png, width, height = painted
        # The stored brief stays the original: an edit changes the picture, not what it is of.
        keep = {k: stored[k] for k in ("look", "cast", "seed") if k in stored}
        spec_text = raster.spec(base, alt=stored.get("alt", ""), size=[width, height], **keep)
        return Drawn(png, width, height, raster.PROVIDER, spec_text, str(stored.get("alt") or ""), "")

    @staticmethod
    def _fix_note(fix: str, current: Drawn) -> str:
        return (
            "\nThe judge looked at the finished picture and asked for one change; keep everything else exactly as it is:\n"
            f"<instruction>\n{fix}\n</instruction>\nThe current design:\n<current>\n{current.spec[:20000]}\n</current>\n"
        )

    async def _next_that_draws(
        self, concepts: list[dict[str, Any]], rest: list[int], ctx: BodyContext, usage: UsageSink | None, blocked: list[LLMError]
    ) -> list[tuple[int, Drawn]]:
        """When every picked idea failed to draw: the next untried ideas, one at a time (at most ``RESCUE_TRIES``), before
        the image is given up as an error (the opening and meme rooms fall back to their next pitch the same way)."""
        for i in rest[:RESCUE_TRIES]:
            if (drawn := await self._safe_draw(concepts[i], ctx, "", usage, blocked)) is not None:
                return [(i, drawn)]
            if blocked:
                break
        return []

    async def _safe_draw(
        self, idea: dict[str, Any], ctx: BodyContext, extra: str, usage: UsageSink | None, blocked: list[LLMError] | None = None
    ) -> Drawn | None:
        """One idea drawn, or None when it could not be (the next idea may well draw). A usage limit or a lost sign-in
        is kept in ``blocked``, so an image that ends with nothing says why instead of "none of the ideas could be drawn"."""
        try:
            return await self.draw(idea, ctx, extra, usage)
        except (LLMLimitError, LLMNotConfiguredError) as exc:
            if blocked is not None:
                blocked.append(exc)
            log.info("Body idea could not be drawn: %s", exc)
            return None
        except (ImageProviderError, LLMError) as exc:
            log.info("Body idea could not be drawn: %s", exc)
            return None

    async def draw(self, idea: dict[str, Any] | None, ctx: BodyContext, variation: str, usage: UsageSink | None) -> Drawn:
        """One design call for one idea (or the slot's own brief when there is none)."""
        kind = str((idea or {}).get("kind") or ctx.kind)
        template = str((idea or {}).get("template") or "")
        # A diagram template has its own fixed layout: a shape other than 16:9 is drawn freehand instead.
        templated = shapes.canvas(ctx.aspect) in (None, shapes.ASPECTS[shapes.DEFAULT])
        if kind == "diagram" and idea is None and not template:
            # A slot drawn straight from its brief: its exact form, else the relation read from the post, picks the template.
            template = form_template(ctx.form) if ctx.form else next(iter(briefs.templates_for(ctx.detail)), "")
        if kind == "chart" and idea is None and not template and ctx.form:
            template = chart_template(ctx.form)
        if kind == "diagram" and template in TEMPLATES and not ctx.builds_on and templated:
            return await self.diagram(template, concept_text(idea) if idea else ctx.brief, ctx, variation, usage)
        if kind == "screenshot" and template in CARD_TEMPLATES and cards.nearby_blocks(ctx.markdown, ctx.slot_id):
            return await self.card(template, concept_text(idea) if idea else ctx.brief, ctx, variation, usage)
        if kind == "chart" and template in charts.RECIPES and not ctx.builds_on and "recipe" not in ctx.makers_avoided:
            return await self.chart_recipe(template, concept_text(idea) if idea else ctx.brief, ctx, variation, usage)
        python_ok = "python" not in ctx.makers_avoided and self.pychart is not None and self.pychart.can_run()
        if kind == "chart" and template == PYTHON_CHART and not ctx.builds_on and python_ok:
            return await self.python_chart(concept_text(idea) if idea else ctx.brief, ctx, variation, usage)
        if as_slide(kind, "" if template in TEMPLATES and not templated else template, builds_on=ctx.builds_on, form=ctx.form):
            layout = slide_layout(template, kind)
            return await self.slide(kind, concept_text(idea) if idea else ctx.brief, ctx, variation, usage, layout=layout)
        brief = concept_text(idea) if idea else ctx.brief
        prompt = render(
            "image_spec",
            kind=kind,
            slot_id=ctx.slot_id,
            title=ctx.title,
            purpose=ctx.purpose,
            brief=brief,
            detail=briefs.form_line(ctx.form) + briefs.describe(ctx.detail),
            visual_style=ctx.visual_style,
            brand=ctx.brand + (f"\nColors: {ctx.scheme.describe()}" if ctx.scheme is not None and kind != "chart" else ""),
            variation=variation + (f"\nThe author asked: {ctx.note}" if ctx.note else ""),
            image_guidance=ctx.image_guidance,
            siblings=ctx.siblings,
            builds_on=ctx.builds_on,
            context=ctx.context,
        )
        if ctx.reference is not None:
            prompt += (
                "\nThe author attached the image shown as a style reference: match its look (layout style, color use, "
                "shapes, type, polish), not its content.\n"
            )
        prompt += shapes.instruction(ctx.aspect, kind)
        return await self.design(
            kind,
            prompt,
            task=f"{kind} image design",
            palette=ctx.palette,
            scheme=ctx.scheme,
            reference=ctx.reference,
            usage=usage,
            system=with_post(self.system, ctx.markdown),
            aspect=ctx.aspect,
        )

    async def card(self, template: str, idea: str, ctx: BodyContext, variation: str, usage: UsageSink | None) -> Drawn:
        """A card of the post's own code, shell session or prompt (``images/cards``): Claude picks the block, lines,
        highlights and callouts (one call), code proves every line is the post's own and draws it. A pick that is not
        the post's own after one repair is drawn as a plain card of the nearest block."""
        from inferno_ghostwriter.images.palettes import scheme as house_scheme

        blocks = cards.nearby_blocks(ctx.markdown, ctx.slot_id)
        wanted = template.removesuffix("_card")
        prompt = cards.card_prompt(
            title=ctx.title,
            purpose=ctx.purpose,
            idea=idea + f"\nDraw it as a `{wanted}` card when the post has such a block.",
            detail=briefs.form_line(ctx.form)
            + briefs.describe(ctx.detail)
            + (f"\n{variation}" if variation else "")
            + (f"\nThe author asked: {ctx.note}" if ctx.note else ""),
            blocks=blocks,
            context=ctx.context,
        )
        return await self.design_card(prompt, blocks, ctx.markdown, ctx.scheme or house_scheme("inferno", "white"), ctx.aspect, usage)

    async def design_card(
        self,
        prompt: str,
        blocks: list[Any],
        markdown: str,
        scheme: Scheme,
        aspect: str,
        usage: UsageSink | None,
        *,
        task: str = "card design",
    ) -> Drawn:
        canvas: Any = aspect if aspect in CARD_CANVASES else (1600, 900)

        async def ask(note: str) -> cards.CardDesign:
            return await self.llm.structured(
                task=task,
                system=with_post(self.system, markdown),
                prompt=prompt + note,
                schema=cards.CardDesign,
                effort=self.settings.effort_images,
                max_tokens=8000,
                usage=usage,
            )

        def draw(made: cards.CardDesign, last: bool) -> tuple[bytes, int, int]:
            issues = cards.problems(made.card, markdown)
            if issues and not last:
                raise ImageProviderError("\n".join(issues))
            if issues and blocks:
                pick = blocks[made.block - 1] if 1 <= made.block <= len(blocks) else blocks[0]
                log.info("Card drawn plain from the post's block: %s", "; ".join(issues))
                made.card = cards.from_block(pick, title=made.card.title)
            return cards.render_card(made.card, scheme, canvas)

        made, (png, w, h) = await draw_with_retry(ask, draw)
        return Drawn(png, w, h, CARD_PROVIDER, made.card.model_dump_json(), made.card.alt, made.caption)

    async def edit_card(self, spec: str, instruction: str, markdown: str, scheme: Scheme, aspect: str, usage: UsageSink | None) -> Drawn:
        """Change a card's lines, highlights or callouts as the author asks; its lines stay the post's own."""
        current = cards.CardSpec.model_validate_json(spec)
        blocks = cards.nearby_blocks(markdown)
        prompt = (
            "Edit this card exactly as the author asks; keep everything the instruction does not mention. Lines stay "
            f"copied character for character from the post.\n<instruction>\n{instruction.strip()}\n</instruction>\n"
            f"The post's code blocks, numbered:\n{cards.blocks_menu(blocks)}\nThe current card:\n<current>\n"
            f"{current.model_dump_json(exclude_defaults=True)}\n</current>\nReturn the whole edited card, its block number and a caption."
        )
        return await self.design_card(prompt, blocks, markdown, scheme, aspect, usage, task="card edit")

    async def chart_recipe(self, recipe: str, idea: str, ctx: BodyContext, variation: str, usage: UsageSink | None) -> Drawn:
        """A chart built by code from a recipe (``images/charts``): Claude fills the rows, words and emphasis (one call),
        code builds the Vega-Lite spec, which is stored like any chart (``usermeta.recipe`` keeps the fill)."""
        prompt = render(
            "image_chart_recipe",
            recipe=recipe,
            title=ctx.title,
            purpose=ctx.purpose,
            idea=idea,
            detail=briefs.form_line(ctx.form)
            + briefs.describe(ctx.detail)
            + (f"\n{variation}" if variation else "")
            + (f"\nThe author asked: {ctx.note}" if ctx.note else ""),
            recipe_line=charts.recipe_line(recipe),
            context=ctx.context,
        )
        return await self.fill_chart(recipe, prompt, ctx.scheme, usage, aspect=ctx.aspect, system=with_post(self.system, ctx.markdown))

    async def fill_chart(
        self,
        recipe: str,
        prompt: str,
        scheme: Scheme | None,
        usage: UsageSink | None,
        *,
        aspect: str = "",
        system: list[SystemBlock] | None = None,
        task: str = "chart recipe",
        size: tuple[int, int] | None = None,
    ) -> Drawn:
        from inferno_ghostwriter.images.palettes import scheme as house_scheme

        width, height = size or shapes.canvas(aspect) or (1600, 900)
        colors = scheme or house_scheme("inferno", "white")
        built: dict[int, dict[str, Any]] = {}

        async def ask(note: str) -> charts.ChartRecipeDesign:
            return await self.llm.structured(
                task=task,
                system=system or self.system,
                prompt=prompt + note,
                schema=charts.ChartRecipeDesign,
                effort=self.settings.effort_images,
                max_tokens=8000,
                usage=usage,
            )

        def draw(made: charts.ChartRecipeDesign, _last: bool) -> tuple[bytes, int, int]:
            if made.chart.recipe != recipe:
                raise ImageProviderError(f"Fill the `{recipe}` chart (you returned `{made.chart.recipe}`).")
            spec = charts.build(made.chart, colors, width, height)
            built[id(made)] = spec
            return vega_to_png(spec, scheme=colors, illustrative=made.chart.data_is_illustrative)

        made, (png, w, h) = await draw_with_retry(ask, draw)
        illustrative = made.chart.data_is_illustrative
        caption = clean_chart_caption(made.caption, illustrative)
        spec = json.dumps(built[id(made)])
        origin = "illustrative" if illustrative else "post_numbers"
        return Drawn(png, w, h, charts.PROVIDER, spec, made.chart.alt, caption, data_origin=origin)

    async def edit_chart(self, spec: str, instruction: str, scheme: Scheme | None, usage: UsageSink | None) -> Drawn:
        """Change a recipe chart's rows, words or emphasis as the author asks; code builds it again."""
        fill = charts.recipe_of(spec)
        if fill is None:
            raise ImageProviderError("This chart is not a recipe chart.")
        prompt = (
            f"Edit this `{fill.recipe}` chart exactly as the author asks; keep everything the instruction does not mention.\n"
            f"<instruction>\n{instruction.strip()}\n</instruction>\nThe recipe: {charts.recipe_line(fill.recipe)}\n"
            f"The current chart:\n<current>\n{fill.model_dump_json(exclude_defaults=True)}\n</current>\n"
            "Return the whole edited chart and a caption."
        )
        return await self.fill_chart(fill.recipe, prompt, scheme, usage, task="chart recipe edit", size=charts.canvas_of(spec))

    async def python_chart(self, idea: str, ctx: BodyContext, variation: str, usage: UsageSink | None) -> Drawn:
        """An illustrative chart drawn by Python plotting code Claude writes (``images/pychart``), run like the post's
        own examples; only when the author lets example code run."""
        from inferno_ghostwriter.images.palettes import scheme as house_scheme

        assert self.pychart is not None
        return await self.pychart.draw(
            title=ctx.title,
            purpose=ctx.purpose,
            idea=idea,
            scheme=ctx.scheme or house_scheme("inferno", "white"),
            canvas=shapes.canvas(ctx.aspect) or (1600, 900),
            detail=briefs.describe(ctx.detail) + (f"\n{variation}" if variation else ""),
            form=ctx.form,
            context=ctx.context,
            note=ctx.note,
            usage=usage,
        )

    async def diagram(self, template: str, idea: str, ctx: BodyContext, variation: str, usage: UsageSink | None) -> Drawn:
        """A code-drawn diagram: Claude fills the template with the post's words (one call), code lays it out."""
        t = TEMPLATES[template]
        prompt = render(
            "image_diagram",
            template=template,
            title=ctx.title,
            purpose=ctx.purpose,
            idea=idea,
            detail=briefs.form_line(ctx.form) + briefs.describe(ctx.detail),
            variation=variation + (f"\nThe author asked: {ctx.note}" if ctx.note else ""),
            template_line=f"`{t.id}`: {t.name}. Use when {t.use_when}. Looks like: {t.looks}. Set `diagram.template` to `{t.id}`.",
            context=ctx.context,
        )
        if ctx.reference is not None:
            prompt += "\nThe author attached the image shown as a style reference: match its emphasis and density, not its content.\n"
        return await self.fill_diagram(
            template, prompt, ctx.scheme, usage, reference=ctx.reference, system=with_post(self.system, ctx.markdown)
        )

    async def fill_diagram(
        self,
        template: str,
        prompt: str,
        scheme: Scheme | None,
        usage: UsageSink | None,
        *,
        reference: bytes | None = None,
        system: list[SystemBlock] | None = None,
    ) -> Drawn:
        from inferno_ghostwriter.images.palettes import scheme as house_scheme

        async def ask(note: str) -> DiagramDesign:
            kwargs: dict[str, Any] = {
                "task": "diagram design",
                "system": system or self.system,
                "prompt": prompt + note,
                "schema": diagram_design(template),
                "effort": self.settings.effort_images,
                "max_tokens": 8000,
                "usage": usage,
            }
            if reference is None:
                return await self.llm.structured(**kwargs)
            try:
                return await self.llm.structured(**kwargs, images=[reference])
            except LLMImagesUnsupportedError:
                return await self.llm.structured(**kwargs)

        def draw(made: DiagramDesign, _last: bool) -> tuple[bytes, int, int]:
            if made.diagram.template != template:
                raise ImageProviderError(f"Fill the `{template}` template (you returned `{made.diagram.template}`).")
            return render_diagram_png(made.diagram, scheme or house_scheme("inferno", "white"))

        made, (png, w, h) = await draw_with_retry(ask, draw)
        return Drawn(png, w, h, DIAGRAM, made.diagram.model_dump_json(), made.diagram.alt or made.caption, made.caption)

    # -- slides ----------------------------------------------------------------------------------

    async def slide(self, kind: str, idea: str, ctx: BodyContext, variation: str, usage: UsageSink | None, *, layout: str = "") -> Drawn:
        """An image designed as one presentation slide: Claude lays it out (one call), code checks it for slop, draws
        it in the post's colors and can build it as a PowerPoint file (``images/slides``). With a ``layout``
        (``slides/archetypes.py``) Claude fills only the words, icons and numbers and code places every box."""
        canvas = ctx.aspect if ctx.aspect in slides.CANVASES else ""
        prompt = render(
            "image_slide_fill" if layout else "image_slide",
            layout=layout,
            layout_guide=slide_layouts.guide(layout) if layout else "",
            kind=kind,
            title=ctx.title,
            purpose=ctx.purpose,
            idea=idea,
            detail=briefs.form_line(ctx.form) + briefs.describe(ctx.detail),
            variation=variation + (f"\nThe author asked: {ctx.note}" if ctx.note else "") + (f"\n{ctx.builds_on}" if ctx.builds_on else ""),
            canvas=f"Canvas: `{canvas}` ({'x'.join(map(str, slides.CANVASES[canvas]))} px), chosen by the author."
            if canvas
            else f"Canvas: {SLIDE_CANVAS_HINT.get(kind, '`16:9`')}.",
            data=SLIDE_DATA_NOTE if kind == "chart" else "",
            siblings=ctx.siblings,
            context=ctx.context,
        )
        if ctx.reference is not None:
            prompt += (
                "\nThe author attached the image shown as a style reference: match its density, emphasis and layout feel, "
                "not its content.\n"
            )
        return await self.design_slide(
            prompt,
            kind=kind,
            scheme=ctx.scheme,
            usage=usage,
            reference=ctx.reference,
            system=with_post(self.system, ctx.markdown),
            post=ctx.markdown,
            canvas=canvas,
            layout=layout,
        )

    async def design_slide(
        self,
        prompt: str,
        *,
        kind: str,
        scheme: Scheme | None,
        usage: UsageSink | None,
        reference: bytes | None = None,
        system: list[SystemBlock] | None = None,
        post: str = "",
        canvas: str = "",
        task: str = "slide design",
        strict: bool = True,
        layout: str = "",
    ) -> Drawn:
        """Ask for a slide and draw it. The slop check (``slides.problems``) sends its findings back as one targeted
        repair; the last attempt is drawn as it is. ``strict=False`` (an author's edit, Freeform) checks only what
        would break the drawing, so what the author asked for is drawn as asked."""
        from inferno_ghostwriter.images.palettes import scheme as house_scheme

        strict = strict and not houserules.freeform()
        blocks = system or self.system

        async def call(text: str, max_tokens: int, show: bool) -> slides.SlideDesign:
            if layout:
                return await filled(text, max_tokens, show)
            kwargs: dict[str, Any] = {
                "task": task,
                "system": blocks,
                "prompt": text,
                "schema": slides.SlideDesign,
                "effort": self.settings.effort_images,
                "max_tokens": max_tokens,
                "usage": usage,
            }
            if reference is None or not show:
                return await self.llm.structured(**kwargs)
            try:
                return await self.llm.structured(**kwargs, images=[reference])
            except LLMImagesUnsupportedError:
                return await self.llm.structured(**kwargs)

        fills: dict[int, slides.SlideFillDesign] = {}

        async def filled(text: str, max_tokens: int, show: bool) -> slides.SlideDesign:
            """A layout fill turned into an ordinary slide (code places every box), so the rest is the same path."""
            kwargs: dict[str, Any] = {
                "task": task,
                "system": blocks,
                "prompt": text,
                "schema": slides.SlideFillDesign,
                "effort": self.settings.effort_images,
                "max_tokens": max_tokens,
                "usage": usage,
            }
            made: slides.SlideFillDesign
            if reference is None or not show:
                made = await self.llm.structured(**kwargs)
            else:
                try:
                    made = await self.llm.structured(**kwargs, images=[reference])
                except LLMImagesUnsupportedError:
                    made = await self.llm.structured(**kwargs)
            design = slides.SlideDesign(slide=slides.to_spec(made.fill, canvas), caption=made.caption)
            fills[id(design)] = made
            return design

        async def ask(note: str) -> slides.SlideDesign:
            return await call(prompt + note, 16000, True)

        async def fix(made: slides.SlideDesign, problems: str) -> slides.SlideDesign:
            fill = fills.get(id(made))
            source = (
                fill.fill.model_dump_json(exclude_defaults=True) if fill is not None else made.slide.model_dump_json(exclude_defaults=True)
            )
            return await call(repair_note(source, problems, alt=made.slide.alt, caption=made.caption), REPAIR_MAX_TOKENS, False)

        def draw(made: slides.SlideDesign, last: bool) -> tuple[bytes, int, int]:
            if canvas and not layout:
                made.slide.canvas = canvas  # type: ignore[assignment]
            made.slide, removed = slides.clean(made.slide, strict=strict)
            if removed:
                log.info("Slide cleaned by code: %s", "; ".join(removed))
            laid = slides.layout(made.slide, scheme or house_scheme("inferno", "white"))
            problems = slides.problems(made.slide, laid, kind=kind, post=post, strict=strict, archetype=layout)
            if problems and not last:
                raise ImageProviderError("\n".join(problems))
            return laid.png()

        made, (png, w, h) = await draw_with_retry(ask, draw, repair=fix)
        caption, origin = made.caption, ""
        if kind == "chart":
            caption = clean_chart_caption(made.caption, made.slide.data_is_illustrative)
            origin = "illustrative" if made.slide.data_is_illustrative else "post_numbers"
        return Drawn(png, w, h, SLIDE, made.slide.model_dump_json(), made.slide.alt, caption, data_origin=origin)

    async def edit_slide(
        self, spec: str, instruction: str, scheme: Scheme | None, usage: UsageSink | None, *, kind: str = "diagram", post: str = ""
    ) -> Drawn:
        """Change a slide as the author asks; everything the instruction does not mention stays where it is."""
        current = slides.SlideSpec.model_validate_json(spec)
        prompt = (
            f"Edit this slide exactly as the author asks; keep every element the instruction does not mention as it is "
            f"(same ids, boxes and words).\n<instruction>\n{instruction.strip()}\n</instruction>\nThe current slide:\n"
            f"<current>\n{current.model_dump_json(exclude_defaults=True)}\n</current>\nReturn the whole edited slide and a caption."
        )
        return await self.design_slide(
            prompt, kind=kind, scheme=scheme, usage=usage, post=post, canvas=current.canvas, task="slide edit", strict=False
        )

    async def edit_diagram(self, spec: str, instruction: str, scheme: Scheme | None, usage: UsageSink | None) -> Drawn:
        """Change a code-drawn diagram's words, numbers or emphasis as the author asks; the layout stays code's."""
        template = str(json.loads(spec).get("template") or "")
        if template not in TEMPLATES:
            raise ImageProviderError("This diagram can no longer be edited; Redraw it instead.")
        prompt = (
            f"Edit this `{template}` diagram exactly as the author asks; keep everything the instruction does not mention.\n"
            f"<instruction>\n{instruction.strip()}\n</instruction>\nThe current diagram:\n<current>\n{spec}\n</current>\n"
            "Return the whole edited diagram and a caption."
        )
        return await self.fill_diagram(template, prompt, scheme, usage)

    async def design(
        self,
        kind: str,
        prompt: str,
        *,
        task: str,
        palette: tuple[str, ...] = (),
        scheme: Scheme | None = None,
        reference: bytes | None = None,
        usage: UsageSink | None,
        system: list[SystemBlock] | None = None,
        aspect: str = "",
    ) -> Drawn:
        """Ask Claude for the design and draw it; a design that cannot be drawn gets one more try with the error quoted
        (an SVG that fails its lint gets a targeted repair of that SVG instead of a new design). A chart is made the
        ``aspect`` the author chose (an SVG is asked for that canvas in the prompt)."""
        blocks = system or self.system

        async def design[S: BaseModel](
            schema: type[S],
            draw: Callable[[S, bool], tuple[bytes, int, int]],
            repair: Callable[[S, str], str] | None = None,
        ) -> tuple[S, tuple[bytes, int, int]]:
            async def call(text: str, max_tokens: int, show: bool) -> S:
                kwargs: dict[str, Any] = {
                    "task": task,
                    "system": blocks,
                    "prompt": text,
                    "schema": schema,
                    "effort": self.settings.effort_images,
                    "max_tokens": max_tokens,
                    "usage": usage,
                }
                if reference is None or not show:
                    return await self.llm.structured(**kwargs)
                try:
                    return await self.llm.structured(**kwargs, images=[reference])
                except LLMImagesUnsupportedError:
                    return await self.llm.structured(**kwargs)

            async def ask(note: str) -> S:
                return await call(prompt + note, 24000, True)

            async def fix(made: S, problems: str) -> S:
                assert repair is not None
                return await call(repair(made, problems), REPAIR_MAX_TOKENS, False)

            return await draw_with_retry(ask, draw, repair=fix if repair is not None else None)

        if kind == "chart":

            def draw_chart(c: ChartSpec, last: bool) -> tuple[bytes, int, int]:
                c.vega_lite_json = shapes.fit_chart(c.vega_lite_json, aspect)
                if not last:
                    # A free check of the chart as drawn: a line through one of its own labels earns one targeted repair.
                    found = chart_lint.problems(prepare_vega_spec(c.vega_lite_json, palette, scheme))
                    if found:
                        raise ImageProviderError("\n".join(found))
                return vega_to_png(c.vega_lite_json, palette=palette, scheme=scheme, illustrative=c.data_is_illustrative)

            chart, (png, w, h) = await design(
                ChartSpec,
                draw_chart,
                lambda made, problems: repair_note(made.vega_lite_json, problems, alt=made.alt, caption=made.caption),
            )
            caption = clean_chart_caption(chart.caption, chart.data_is_illustrative)
            origin = "illustrative" if chart.data_is_illustrative else "post_numbers"
            return Drawn(png, w, h, "vega-lite", chart.vega_lite_json, chart.alt, caption, data_origin=origin)

        check = KINDS[kind].lint if kind in KINDS else None

        def draw_svg(made: SvgSpec, last: bool) -> tuple[bytes, int, int]:
            # Free checks before anything is judged: strays, off-canvas shapes and dead references are fixed in code;
            # "scheme" kinds are also snapped onto the post's colors (a screen mock keeps its own greys).
            if check is not None and (check == "structure" or scheme is not None):
                # The author's kept colors pass the snap; Freeform and an edit being drawn are not snapped at all.
                colors = houserules.allowed(scheme.allowed) if check == "scheme" and scheme is not None else ()
                report = lint(made.svg, size=_canvas(made.svg), allowed_colors=colors, what=f"the {kind}")
                if report.problems and not last:
                    raise ImageProviderError("\n".join(report.problems))
                made.svg = report.svg
            return svg_to_png(made.svg, width=RENDER_WIDTH.get(kind, 1600))

        svg, (png, w, h) = await design(
            SvgSpec, draw_svg, lambda made, problems: repair_note(made.svg, problems, alt=made.alt, caption=made.caption)
        )
        return Drawn(png, w, h, "claude-svg", svg.svg, svg.alt, svg.caption)
