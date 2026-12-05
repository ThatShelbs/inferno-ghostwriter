"""Design and render every image in a post, with credits, finalists and redraw history.

Every image goes through a room with the same flow (pitch, draw candidates, judge, refine, keep finalists):
``OpeningRoom`` for the opening image, ``MemeMaker`` for the closing meme and ``BodyRoom`` for in-body images. All are
rendered locally. Model-generated code runs only for ``hands_on_viz`` images (``handson.py``), and only when the author
turned "Run example code" on.
"""

from __future__ import annotations

import json
import logging
import random
import re
import traceback
from collections.abc import Callable, Sequence
from contextvars import ContextVar
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from inferno_ghostwriter.config import Settings, fanout, image_quality
from inferno_ghostwriter.db import Persona, Project, ProjectImage
from inferno_ghostwriter.experiments.models import MONTAGE_SLOT, Scenario
from inferno_ghostwriter.experiments.models import load as load_experiment
from inferno_ghostwriter.experiments.models import measure as measure_code
from inferno_ghostwriter.images import aspect as shapes
from inferno_ghostwriter.images import board, handson, kinds, raster, signals
from inferno_ghostwriter.images import briefs as slot_briefs
from inferno_ghostwriter.images import priorities as priorities_
from inferno_ghostwriter.images import remix as remixing
from inferno_ghostwriter.images.base import PLACEHOLDER_RE, Drawn, ImageProviderError, thumbnail_png
from inferno_ghostwriter.images.body import BodyContext, BodyRoom
from inferno_ghostwriter.images.codeblocks import code_before, replace_code
from inferno_ghostwriter.images.diagrams import render_diagram
from inferno_ghostwriter.images.handson import HandsOn
from inferno_ghostwriter.images.memes import (
    ArtDirection,
    MemeContext,
    MemeMaker,
    get_format,
    load_state,
    plan_callbacks,
    voice_section,
)
from inferno_ghostwriter.images.montage import HEIGHT, MIN_TILES, WIDTH, Tile, make_montage
from inferno_ghostwriter.images.opening.room import OpeningContext, OpeningRoom, opening_meme_spec
from inferno_ghostwriter.images.opening.room import load_state as load_opening_state
from inferno_ghostwriter.images.opening.styles import BY_ID as OPENING_STYLES
from inferno_ghostwriter.images.palettes import Scheme, brand_scheme, favored_ramp, from_id, house_ramp, scheme
from inferno_ghostwriter.images.render import add_meme_text, sanitize_svg, svg_to_png
from inferno_ghostwriter.images.signals import ProgressSink, opening_note
from inferno_ghostwriter.images.specs import ImageDescription, SvgMemeSpec
from inferno_ghostwriter.llm import LLM, LLMError, SystemBlock
from inferno_ghostwriter.llm.base import LLMImagesUnsupportedError, UsageSink
from inferno_ghostwriter.llm.router import chosen_image_model, chosen_medium, image_model, lead_provider
from inferno_ghostwriter.llm.secondary import LABELS, MODEL_IDS
from inferno_ghostwriter.prompts import render
from inferno_ghostwriter.sandbox import Sandbox
from inferno_ghostwriter.storage import Storage

log = logging.getLogger(__name__)

MAX_EDIT_NOTES = 8
MAX_EDIT_SPEC = 20000
STALE_PENDING = "Generation stopped before this image was made. Click Redraw to create it."
# ``kind`` is kept because a body slot can become a meme (and back), so restoring a version restores what it was.
HISTORY_FIELDS = (
    "file_name",
    "provider",
    "seed",
    "prompt",
    "spec",
    "alt",
    "caption",
    "credit",
    "width",
    "height",
    "edits",
    "kind",
    "description",
    "data_origin",
)


# The task that designs each kind of drawing: with image routing on, an optional model may design it, and the
# credit then names that model (code still draws it).
MAKER_TASKS = {
    "vega-lite": "chart image design",
    "claude-diagram": "diagram design",
    "claude-art": "opening data art",
    "claude-opening": "opening template build",
    "claude-meme": "meme ideas",
    "claude-svg": "illustration image design",
}
OPTIONAL_LABELS = {MODEL_IDS[p]: LABELS[p].split(" (")[0] for p in MODEL_IDS}
# Who designed each kind in the image being made (set per image in ``create``; read by ``_result``).
_makers: ContextVar[dict[str, str] | None] = ContextVar("image_makers", default=None)


def model_label(model: str) -> str:
    """'claude-opus-5-5' -> 'Claude Opus 5.5', an optional model's id -> its name (others are returned unchanged)."""
    if model in OPTIONAL_LABELS:
        return OPTIONAL_LABELS[model]
    match = re.fullmatch(r"claude-([a-z]+)-(\d+)-(\d+)(?:-\d{8})?", model)
    if not match:
        return model
    family, major, minor = match.groups()
    return f"Claude {family.capitalize()} {major}.{minor}"


def tool_label(provider: str, model: str) -> str:
    """The credit names who designed the image, never the drawing tool (a tool name can contradict the post's code)."""
    claude = model_label(model)
    return {
        raster.PROVIDER: raster.TOOL_LABEL,
        handson.MONTAGE_PROVIDER: "Inferno Ghostwriter",
        "placeholder": "Inferno Ghostwriter",
    }.get(provider, claude)


def credit_line(persona: Persona, provider: str, model: str = "claude-opus-5-5") -> str:
    name = persona.display_name or persona.name
    if provider == "upload":
        return f"Image by {name}"
    tool = tool_label(provider, model)
    try:
        return persona.credit_template.format(name=name, tool=tool)
    except (KeyError, IndexError, ValueError):
        return f"Author: {name}; Made with {tool}"


def image_context(markdown: str, slot_id: str, before: int = 1500, after: int = 700) -> str:
    marker = f"{{{{image:{slot_id}}}}}"
    index = markdown.find(marker)
    if index < 0:
        return markdown[:before]
    start = max(0, index - before)
    snippet = markdown[start:index] + ">>> IMAGE HERE <<<" + markdown[index + len(marker) : index + len(marker) + after]
    return PLACEHOLDER_RE.sub("", snippet).strip()


DEFAULT_VISUAL_STYLE = "clean, polished flat-vector editorial style"


def brand_guidance(brand_kit: dict[str, Any] | None, persona: Persona) -> tuple[str, str]:
    """The post's brand kit as (visual style, extra art direction); empty fields fall back to the persona."""
    kit = brand_kit or {}
    style = str(kit.get("style") or "").strip() or persona.visual_style or DEFAULT_VISUAL_STYLE
    lines = []
    if palette := [str(c) for c in kit.get("palette") or []]:
        lines.append(f"Brand palette for this post (use these colors instead of the inferno palette): {' '.join(palette)}")
    if font := str(kit.get("font") or "").strip():
        lines.append(f"Brand font for any text in the image: {font} (fall back to Segoe UI, Helvetica, Arial, sans-serif)")
    if motif := str(kit.get("motif") or "").strip():
        lines.append(f"Recurring motif to weave into every image of this post: {motif}")
    lines.append("Characters stay people or dogs, even if the style or motif mentions a mascot or another creature.")
    return style, "\n".join(lines)


def paint_style(brand_kit: dict[str, Any] | None, persona: Persona) -> str:
    """The visual style a GPT painting follows: the brand kit's or the persona's own, else "" (the house look). The
    house default for drawings (flat vector) is never sent to GPT: it would flatten the paintings."""
    return str((brand_kit or {}).get("style") or "").strip() or (persona.visual_style or "").strip()


def image_guidance(voice_profile: str) -> str:
    return voice_section(voice_profile, "Images") or "Use clear, relevant images with short captions and a credit."


def brand_palette(brand_kit: dict[str, Any] | None) -> tuple[str, ...]:
    return tuple(str(c) for c in (brand_kit or {}).get("palette") or [])


def _resolved(dials: dict[str, Any], persona: Persona, brief: str) -> Any:
    """The post's dials resolved the way the writer resolved them; None for dials an older version saved."""
    # Imported here because the writer package imports this one.
    from inferno_ghostwriter.writer.dials import Dials, resolve

    try:
        return resolve(Dials(**dials), persona, brief, default_revisions=0)
    except ValueError:
        return None


def _steer(note: str, priorities: dict[str, str] | None) -> str:
    """The author's steer for a pitching room plus, when set, one line about the styles and looks they prioritize."""
    return " ".join(part for part in (note, priorities_.note(priorities)) if part)


def _formula_note(dials: dict[str, Any], persona: Persona, brief: str) -> str:
    """The post's formula as the meme room should read it: the same one the writer followed."""
    from inferno_ghostwriter.writer.formulas import NOTE_FIELDS, PART_FIELDS, ResolvedFormula, meme_note

    resolved = _resolved(dials, persona, brief)
    if resolved is None:  # dials saved by an older version: the meme is pitched without the formula
        return ""
    return meme_note(ResolvedFormula(**{field: getattr(resolved, field) for field in (*PART_FIELDS, *NOTE_FIELDS)}))


def is_meme(image: ProjectImage) -> bool:
    """A closing meme, or an opening image that is a meme (a meme sandwich): both have meme words and pitches."""
    return image.kind == "meme" or (image.kind == "hero" and opening_meme_spec(image.spec) is not None)


def meme_spec(image: ProjectImage) -> str:
    """The meme state of a meme image, whichever end of the post it is on."""
    if image.kind == "hero":
        return opening_meme_spec(image.spec) or ""
    return image.spec


def remix_dimensions(image: ProjectImage) -> tuple[str, ...]:
    """What a redraw of this image may vary (colors, cast, staging, medium): it depends on the kind and opening style."""
    if image.kind == "hands_on_viz":
        return ()  # the picture is the code's output: nothing to restyle at random
    if is_meme(image):
        return remixing.KIND_DIMENSIONS["meme"]
    style = str((load_opening_state(image.spec) or {}).get("style") or "") if image.kind == "hero" else ""
    return remixing.dimensions_for(image.kind, style)


def stored_svg(image: ProjectImage) -> str | None:
    """The SVG Claude drew for the picture on show (an in-body SVG or an SVG opening image), else None."""
    if image.provider != "claude-svg" or not image.spec:
        return None
    if image.spec.lstrip().startswith("<"):
        return image.spec if image.kind not in ("hero", "meme") else None
    if image.kind == "hero" and (state := load_opening_state(image.spec)) is not None:
        svg = state.get("svg")
        return svg if isinstance(svg, str) and svg.strip() else None
    return None


def has_svg(image: ProjectImage) -> bool:
    """Whether the picture on show can be downloaded as SVG (``ImageService.svg_source``): Claude's own SVG, or a
    code-drawn diagram. Paintings, charts, memes (their words are set by code on the picture), art and uploads cannot."""
    return image.status == "ready" and (stored_svg(image) is not None or (image.provider == "claude-diagram" and bool(image.spec)))


# Kinds GPT may recreate from an upload, and the size it paints (None = the upload's own shape).
ADOPT_PAINT: dict[str, tuple[int, int] | None] = {"illustration": (1600, 900), "icon": (768, 768), "hero": (1600, 900), "meme": None}


def _scaled(width: int, height: int, longest: int = 1600) -> tuple[int, int]:
    if width <= 0 or height <= 0:
        return 1600, 900
    scale = longest / max(width, height)
    return max(1, round(width * scale)), max(1, round(height * scale))


def shown_idea(image: ProjectImage) -> str:
    """The hook of the idea on show (from the image's room), "" for an upload or an image with no stored idea."""
    if image.provider in ("upload", "placeholder", ""):
        return ""
    if image.kind == "hero" and (state := load_opening_state(image.spec)) is not None:
        entries, chosen, key = state.get("concepts") or [], state.get("chosen"), "hook"
    elif image.kind == "meme" and (state := load_state(image.spec)) is not None:
        entries, chosen, key = state.get("concepts") or [], state.get("chosen"), "premise"
    else:
        ideas = image.ideas or {}
        entries, chosen, key = ideas.get("concepts") or [], ideas.get("chosen"), "hook"
    if not isinstance(chosen, int) or not 0 <= chosen < len(entries):
        return ""
    entry = entries[chosen]
    return str(entry.get(key) or entry.get("concept") or "").strip()


MODEL_LABELS = {"claude": "Claude", "codex": "ChatGPT", "gemini": "Gemini"}
MEDIUM_LABELS = {"paint": "painted by ChatGPT", "draw": "drawn by code"}


def version_label(
    *,
    first: bool = False,
    instruction: str = "",
    hands_on: bool = False,
    concept_hook: str = "",
    format: str | None = None,
    rethink: bool = False,
    pitch: bool = False,
    note: str = "",
) -> str:
    """How a version was made, in the author's words, for Versions ("Edit: bolder arrows · ChatGPT")."""

    def clip(text: str) -> str:
        text = " ".join(text.split())
        return text if len(text) <= 80 else text[:79] + "…"

    if instruction.strip():
        what = f"{'Code edit' if hands_on else 'Edit'}: {clip(instruction)}"
    elif first:
        what = "First draft"
    elif concept_hook:
        what = f"Idea: {clip(concept_hook)}"
    elif format:
        what = f"Format: {format.replace('_', ' ')}"
    elif pitch or (rethink and note.strip()):
        what = "New round of ideas" + (f" ({clip(note)})" if note.strip() else "")
    elif rethink:
        what = "Next idea"
    else:
        what = f"Redraw: {clip(note)}" if note.strip() else "Redraw"
    model, medium = chosen_image_model(), chosen_medium()
    who = [MODEL_LABELS[model]] if model in MODEL_LABELS else []
    if medium in MEDIUM_LABELS:
        who.append(MEDIUM_LABELS[medium])
    return " · ".join([what, *who])


def choice_label(model: str, medium: str) -> str:
    """One compared way of making a picture, as the finalist strip names it ("ChatGPT · painted")."""
    who = MODEL_LABELS.get(model, "Auto")
    how = {"paint": "painted", "draw": "drawn by code"}.get(medium, "")
    return f"{who} · {how}" if how else who


class ImageService:
    def __init__(
        self, *, engine: Engine, llm: LLM, settings: Settings, storage: Storage, sandbox: Callable[[], Sandbox | None] | None = None
    ) -> None:
        self.engine = engine
        self.llm = llm
        self.settings = settings
        self.storage = storage
        self.memes = MemeMaker(llm, settings)
        self.opening = OpeningRoom(llm, settings, self.memes)
        self.body = BodyRoom(llm, settings)
        # Runs the code above a hands-on image; None (or a sandbox that is off) means those images explain how to turn it on.
        self.handson = HandsOn(llm, settings, sandbox or (lambda: None))

    async def create(
        self,
        image_id: int,
        *,
        persona: Persona,
        title: str,
        markdown: str,
        voice_profile: str,
        redraw: bool = False,
        rethink: bool = False,
        brand_kit: dict[str, Any] | None = None,
        instruction: str = "",
        concept: int | None = None,
        format: str | None = None,
        note: str = "",
        tweaks: dict[str, str] | None = None,
        improve: bool = True,
        remix: bool = True,
        pitch: bool = False,
        concept_edit: dict[str, Any] | None = None,
        usage: UsageSink | None = None,
        progress: ProgressSink | None = None,
    ) -> ProjectImage:
        """Design and render one image, then persist the result.

        ``progress`` hears each room stage ("Pitching ideas", "Judging"; see ``images/signals.py``).

        Picking a stored idea (``concept``, optionally changed first by ``concept_edit``) or a ``format`` draws it as
        it is: no critique, no twist. ``pitch`` adds a new round of ideas to the board and draws the best of them.
        An upload is recreated from its picture (``_adopt``) by a plain redraw or an edit.

        A fresh image (or a rethink that ran out of ideas, or another ``format``) runs the whole room and keeps its
        finalists. A redraw critiques the current image first and adds a twist (``improve``; see ``images/remix.py``);
        ``tweaks`` pins parts of the twist and ``remix=False`` redraws plainly (Redraw all). ``concept`` draws that
        stored idea; ``note`` is the author's steer in their own words. With an ``instruction`` the current image is
        edited instead of redrawn.
        """
        with Session(self.engine) as session:
            image = session.get(ProjectImage, image_id)
            if image is None:
                raise KeyError(image_id)
        makers = {}
        for provider, task in MAKER_TASKS.items():
            lead = await lead_provider(self.llm, task)
            makers[provider] = MODEL_IDS.get(lead, self.settings.model)  # type: ignore[call-overload]
        _makers.set(makers)
        reporting = signals.report_to(progress)
        # A persona may have its own image quality (lean or max): it sets how much this image's room draws.
        with image_quality(getattr(persona, "image_quality", "") or None):
            try:
                if image.kind == "hands_on_viz":
                    # No pitches or judging: the picture is whatever the code above it draws.
                    updates = await self._hands_on(image, persona=persona, markdown=markdown, instruction=instruction, usage=usage)
                    if instruction.strip():
                        updates["edits"] = [*(image.edits or []), instruction.strip()][-MAX_EDIT_NOTES:]
                elif instruction.strip():
                    updates = await self._edit(
                        image, persona=persona, title=title, markdown=markdown, instruction=instruction, brand_kit=brand_kit, usage=usage
                    )
                    updates["edits"] = [*(image.edits or []), instruction.strip()][-MAX_EDIT_NOTES:]
                elif self._adoptable(image) and not (rethink or pitch or concept is not None or format is not None):
                    # Redraw of the author's own picture: draw it again in the post's style, from the picture itself.
                    updates = await self._adopt(
                        image, persona=persona, title=title, markdown=markdown, instruction=note.strip(), brand_kit=brand_kit, usage=usage
                    )
                else:
                    if concept is not None and concept_edit:
                        image = self._with_edited_pitch(image, concept, concept_edit)
                    updates = await self._produce(
                        image,
                        persona=persona,
                        title=title,
                        markdown=markdown,
                        voice_profile=voice_profile,
                        redraw=redraw,
                        rethink=rethink,
                        brand_kit=brand_kit,
                        concept=concept,
                        format=format,
                        note=note.strip(),
                        tweaks=tweaks,
                        improve=improve,
                        remix=remix,
                        pitch=pitch,
                        usage=usage,
                    )
                    if concept is not None and concept_edit and image.kind not in ("hero", "meme") and "ideas" not in updates:
                        # The changed idea is saved with the picture (a body image keeps its ideas apart from its spec).
                        updates["ideas"] = image.ideas
                if updates.get("file_name") and "finalists" not in updates and image.finalists:
                    updates["finalists"] = self._refreshed_finalists(image, updates)
                updates["status"] = "ready"
                updates["error"] = None
                updates["_how"] = version_label(
                    first=not redraw,
                    instruction=instruction,
                    hands_on=image.kind == "hands_on_viz",
                    concept_hook=self._hook_of(image, concept),
                    format=format,
                    rethink=rethink,
                    pitch=pitch,
                    note=note,
                )
            except (ImageProviderError, LLMError) as exc:
                updates = {"status": "error", "error": str(exc)}
            except Exception as exc:
                # One broken image must never take down the post (or leave a spinner running forever).
                log.exception("Image %s failed", image_id)
                tb = traceback.extract_tb(exc.__traceback__)
                where = f" at {Path(tb[-1].filename).name}:{tb[-1].lineno}" if tb else ""
                updates = {"status": "error", "error": f"Could not create this image ({exc!r}{where}). Click Redraw to try again."}
            finally:
                signals.stop_reporting(reporting)
        saved = self._save(image_id, updates)
        if (
            saved.kind == "hands_on_viz"
            and saved.status == "ready"
            and saved.slot_id != MONTAGE_SLOT
            and saved.provider == handson.PROVIDER
        ):
            self._refresh_montage(saved.project_id, persona)
        return saved

    async def compare(
        self,
        image_id: int,
        choices: Sequence[tuple[str, str]],
        *,
        persona: Persona,
        title: str,
        markdown: str,
        voice_profile: str,
        brand_kit: dict[str, Any] | None = None,
        concept: int | None = None,
        concept_edit: dict[str, Any] | None = None,
        note: str = "",
        usage: UsageSink | None = None,
        progress: Callable[[int], ProgressSink] | None = None,
    ) -> ProjectImage:
        """Draw the same idea once per ``(model, medium)`` choice, each from the same starting picture, and offer the
        results side by side as finalists labelled by who made them (each is also a version). No critique, no twist:
        only the model changes. Returns the image with the last result on show, or in error when none could be drawn."""
        start_image = self._get(image_id)
        start = {k: getattr(start_image, k) for k in (*HISTORY_FIELDS, "ideas", "remix", "finalists")}
        results: list[dict[str, Any]] = []
        saved = start_image
        errors: list[str] = []
        for n, (model, medium) in enumerate(choices):
            if n:  # every model starts from the picture the author compared from
                self._save(image_id, {**start, "status": "ready", "error": None}, record=False)
            with image_model(model, medium):  # type: ignore[arg-type]
                saved = await self.create(
                    image_id,
                    persona=persona,
                    title=title,
                    markdown=markdown,
                    voice_profile=voice_profile,
                    redraw=True,
                    brand_kit=brand_kit,
                    concept=concept,
                    concept_edit=concept_edit,
                    note=note,
                    improve=False,
                    remix=False,
                    usage=usage,
                    progress=progress(n) if progress else None,
                )
            if saved.status == "ready" and saved.file_name:
                entry = {
                    k: getattr(saved, k)
                    for k in ("file_name", "provider", "spec", "alt", "caption", "width", "height", "credit", "data_origin")
                }
                if saved.ideas:
                    entry["ideas"] = saved.ideas
                results.append({**entry, "label": choice_label(model, medium), "score": None, "reads_as": "", "fix": ""})
            else:
                errors.append(f"{choice_label(model, medium)}: {saved.error or 'failed'}")
        if not results:
            self._save(image_id, {**start, "status": "ready", "error": None}, record=False)
            return self._save(image_id, {"status": "error", "error": " ".join(errors) or "No model could draw this image."}, record=False)
        return self._save(image_id, {"finalists": results, "status": "ready", "error": None}, record=False)

    async def _hands_on(
        self, image: ProjectImage, *, persona: Persona, markdown: str, instruction: str, usage: UsageSink | None
    ) -> dict[str, Any]:
        """Run the code above the image (after changing it as the author asked) and keep the chart it draws."""
        if image.provider == handson.MONTAGE_PROVIDER or image.slot_id == MONTAGE_SLOT:
            return self._result(image, self._montage(image), persona)
        # The post as it is now (the caller's copy may predate another image's fix or the author's own edit of the code).
        with Session(self.engine) as session:
            project = session.get(Project, image.project_id)
        current = project.markdown if project is not None and project.markdown else markdown
        result = await self.handson.make(
            slot_id=image.slot_id, markdown=current, purpose=image.purpose or image.prompt, instruction=instruction, usage=usage
        )
        if result.changed:
            # The post must show the code that made the picture: its block is replaced, with an undo point.
            self._save_code(image.project_id, image.slot_id, result.code, f"Example code for {image.slot_id}: {result.note or 'fixed'}")
        self._sync_scenario(image.project_id, image.slot_id, result.code)
        updates = self._result(image, result.drawn, persona)
        updates["edits"] = list(image.edits or []) if instruction.strip() else []
        return updates

    def _montage(self, image: ProjectImage) -> Drawn:
        """Every chart of the experiment on one labeled sheet, drawn by code from the charts as they are now."""
        with Session(self.engine) as session:
            project = session.get(Project, image.project_id)
            rows = {r.slot_id: r for r in session.exec(select(ProjectImage).where(col(ProjectImage.project_id) == image.project_id))}
        experiment = load_experiment(project.experiment) if project is not None else None
        if experiment is None:
            raise ImageProviderError("This image belongs to an experiment, and this post has none.")
        tiles = []
        for scenario in experiment.scenarios:
            row = rows.get(scenario.slot_id) if scenario.slot_id else None
            path = self.storage.image_dir(image.project_id) / row.file_name if row is not None and row.file_name else None
            if row is not None and row.status == "ready" and path is not None and path.exists():
                tiles.append(Tile(scenario.label, f"{scenario.lines:,} lines \u00b7 {scenario.chars:,} characters", path.read_bytes()))
        if len(tiles) < MIN_TILES:
            raise ImageProviderError("The side-by-side image needs at least two charts from the experiment.")
        png = make_montage(tiles, f"One prompt, {len(tiles)} ways", self._post_scheme(image.project_id, ()))
        spec = json.dumps({"slots": [s.slot_id for s in experiment.scenarios if s.slot_id]}, separators=(",", ":"))
        return Drawn(
            png, WIDTH, HEIGHT, handson.MONTAGE_PROVIDER, spec,
            alt=f"The charts from {len(tiles)} libraries side by side",
            caption=f"The same prompt answered with {len(tiles)} different libraries, side by side",
        )  # fmt: skip

    def _sync_scenario(self, project_id: int, slot_id: str, code: str) -> None:
        """Keep the experiment's record of a scenario in step with the code that now draws its chart."""
        with Session(self.engine) as session:
            project = session.get(Project, project_id)
            experiment = load_experiment(project.experiment) if project is not None else None
            scenario = next((s for s in experiment.scenarios if s.slot_id == slot_id), None) if experiment is not None else None
            if project is None or experiment is None or scenario is None or scenario.code.strip() == code.strip():
                return
            lines, chars = measure_code(code)
            scenarios = [
                s.model_copy(update={"code": code, "lines": lines, "chars": chars}) if s is scenario else s for s in experiment.scenarios
            ]
            project.experiment = experiment.model_copy(update={"scenarios": scenarios}).model_dump()
            session.add(project)
            session.commit()

    def _refresh_montage(self, project_id: int, persona: Persona) -> None:
        """A chart changed: the side-by-side image is drawn again from the charts as they are now (never fails the chart)."""
        with Session(self.engine) as session:
            montage = session.exec(
                select(ProjectImage).where(col(ProjectImage.project_id) == project_id, col(ProjectImage.slot_id) == MONTAGE_SLOT)
            ).first()
        if montage is None or montage.id is None:
            return
        try:
            self._save(montage.id, {**self._result(montage, self._montage(montage), persona), "status": "ready", "error": None})
        except ImageProviderError as exc:
            log.info("Side-by-side image not refreshed: %s", exc)

    def save_experiment_image(self, image_id: int, png: bytes, scenario: Scenario, persona: Persona, model: str) -> ProjectImage:
        """Store the chart a scenario's code really drew: the same record a hands-on image makes, so Rerun and Edit code just work."""
        image = self._get(image_id)
        png, width, height = handson.png_size(png)
        library = handson.library_of(scenario.code)
        spec = json.dumps(
            {
                "code_hash": handson.code_hash(scenario.code),
                "library": library,
                "lines": scenario.lines,
                "chars": scenario.chars,
                "versions": {},
            },
            separators=(",", ":"),
        )
        return self._save(
            image_id,
            {
                "file_name": self._write(image.project_id, image.slot_id, png),
                "provider": handson.PROVIDER,
                "spec": spec,
                "alt": image.purpose or f"The chart the {scenario.label} code draws",
                "caption": handson.caption_for(library, scenario.lines, scenario.chars),
                "credit": credit_line(persona, handson.PROVIDER, model),
                "data_origin": "real",
                "width": width,
                "height": height,
                "seed": None,
                "edits": [],
                "status": "ready",
                "error": None,
            },
        )

    def _save_code(self, project_id: int, slot_id: str, code: str, label: str) -> None:
        """Swap the code block above ``slot_id`` for ``code`` in the post as it is now (other images may be fixing theirs too)."""
        from inferno_ghostwriter.writer.revisions import push_revision  # the writer package imports this one

        with Session(self.engine) as session:
            project = session.get(Project, project_id)
            block = code_before(project.markdown, slot_id) if project is not None else None
            if project is None or block is None or block.code.strip() == code.strip():
                return
            push_revision(project, label, "image")
            project.markdown = replace_code(project.markdown, block, code)
            project.updated_at = datetime.now(UTC)
            session.add(project)
            session.commit()

    def fail_pending(self, project_id: int | None = None, reason: str = STALE_PENDING) -> int:
        """Mark images still waiting to be drawn as errors (their job is gone); returns how many."""
        with Session(self.engine) as session:
            query = select(ProjectImage).where(ProjectImage.status == "pending")
            if project_id is not None:
                query = query.where(col(ProjectImage.project_id) == project_id)
            rows = list(session.exec(query))
            for row in rows:
                row.status = "error"
                row.error = reason
                session.add(row)
            session.commit()
            return len(rows)

    def save_upload(self, image_id: int, png: bytes, width: int, height: int, persona: Persona) -> ProjectImage:
        image = self._get(image_id)
        file_name = self._write(image.project_id, image.slot_id, png)
        return self._save(
            image_id,
            {
                "file_name": file_name,
                "provider": "upload",
                "edits": [],
                # The last run's finalists and twist belong to the picture the upload replaced.
                "finalists": [],
                "remix": {},
                "seed": None,
                "width": width,
                "height": height,
                "credit": credit_line(persona, "upload"),
                # Read by ``describe_upload`` (a vision call) once the picture is saved; nobody knows its numbers' origin.
                "description": "",
                "data_origin": "",
                "status": "ready",
                "error": None,
            },
        )

    async def describe_upload(self, image_id: int, *, title: str = "", usage: UsageSink | None = None) -> ProjectImage:
        """Say in words what the author's own picture shows (one vision call), so the text around it can follow the
        change and its alt text fits the new picture. A connection that cannot send pictures, or a failed call, leaves
        the upload undescribed (then the text is not checked)."""
        image = self._get(image_id)
        current = self._current_png(image) if image.provider == "upload" else None
        if current is None:
            return image
        prompt = render(
            "image_describe",
            kind=kinds.label(image.kind),
            slot_id=image.slot_id,
            title=title or "(untitled)",
            purpose=image.purpose or image.prompt or "(not given)",
        )
        try:
            read = await self.llm.structured(
                task="image description",
                system=[SystemBlock("You describe pictures in blog posts plainly and exactly.")],
                prompt=prompt,
                schema=ImageDescription,
                effort="low",
                max_tokens=2000,
                usage=usage,
                images=[thumbnail_png(current, 1200)],
            )
        except (LLMImagesUnsupportedError, LLMError) as exc:
            log.info("Could not read the uploaded picture %s: %s", image_id, exc)
            return image
        updates: dict[str, Any] = {"description": read.shows.strip()}
        if read.alt.strip():
            updates["alt"] = read.alt.strip()
        return self._save(image_id, updates, record=False)

    async def set_words(
        self, image_id: int, words: dict[str, str], *, persona: Persona, brand_kit: dict[str, Any] | None = None
    ) -> ProjectImage:
        """Retype an image's words (a meme, or a code-drawn opening image) and draw it again without asking Claude (a
        meme GPT painted is painted again with the new words).

        Raises ImageProviderError when the image has no words to retype or cannot be drawn."""
        image = self._get(image_id)
        if image.provider == "upload":
            raise ImageProviderError("This is your own picture: use Edit to change its words.")
        art = self._art_direction(brand_kit, persona, "")
        if is_meme(image):
            meme = await self.memes.reword(meme_spec(image), words, art, current_png=self._current_png(image))
            drawn = self.opening.with_meme(image.spec, meme) if image.kind == "hero" else meme
        elif image.kind == "hero":
            drawn = await self.opening.reword(image.spec, words, art, current_png=self._current_png(image))
        else:
            raise ImageProviderError("This image has no words to retype; use Edit instead.")
        return self._save(image_id, {**self._result(image, drawn, persona), "status": "ready", "error": None})

    def pick(self, image_id: int, index: int) -> ProjectImage:
        """Show another finalist of the last fresh run. No model call: each finalist has its own file and source."""
        image = self._get(image_id)
        finalists = list(image.finalists or [])
        if not 0 <= index < len(finalists):
            raise IndexError(index)
        chosen = finalists[index]
        fields: dict[str, Any] = {
            k: chosen[k]
            for k in ("file_name", "provider", "spec", "alt", "caption", "width", "height", "credit", "data_origin")
            if k in chosen
        }
        if chosen.get("ideas") is not None:
            fields["ideas"] = chosen["ideas"]
        # The judge's fix for this finalist (if not applied yet) is what its first Redraw will make.
        recent = {"recent": (image.remix or {}).get("recent", [])}
        fields["remix"] = {**recent, **({"pending_fix": chosen["fix"]} if chosen.get("fix") else {})}
        return self._save(image_id, {**fields, "edits": [], "status": "ready", "error": None})

    def revert(self, image_id: int, index: int) -> ProjectImage:
        with Session(self.engine) as session:
            image = session.get(ProjectImage, image_id)
            if image is None:
                raise KeyError(image_id)
            if not 0 <= index < len(image.history):
                raise IndexError(index)
            entry = image.history[index]
        fields: dict[str, Any] = {k: entry[k] for k in HISTORY_FIELDS if k in entry}
        return self._save(image_id, {**fields, "status": "ready", "error": None}, record=False)

    def opening_may_be_meme(self, project_id: int, persona: Persona) -> bool:
        """Whether the opening image could be a meme (then the closing meme must wait for it: meme sandwich)."""
        from inferno_ghostwriter.images.opening.styles import may_be_meme

        _, dials, brief, _ = self._post_info(project_id)
        resolved = _resolved(dials, persona, brief)
        if resolved is None:  # dials saved by an older version: keep the safe order
            return True
        return may_be_meme(resolved.opening_style, resolved.opening_eligible)

    def set_reference(self, image_id: int, png: bytes | None) -> ProjectImage:
        """Attach (or with None, remove) a style reference for this image's next draws."""
        image = self._get(image_id)
        name = ""
        if png is not None:
            name = f"{image.slot_id}-reference-{uuid4().hex[:8]}.png"
            (self.storage.image_dir(image.project_id) / name).write_bytes(png)
        return self._save(image_id, {"reference": name}, record=False)

    # -- internals -------------------------------------------------------------

    def _reference(self, image: ProjectImage) -> bytes | None:
        if not image.reference:
            return None
        path = self.storage.image_dir(image.project_id) / image.reference
        return thumbnail_png(path.read_bytes()) if path.exists() else None

    def _get(self, image_id: int) -> ProjectImage:
        with Session(self.engine) as session:
            image = session.get(ProjectImage, image_id)
            if image is None:
                raise KeyError(image_id)
            return image

    async def _produce(
        self,
        image: ProjectImage,
        *,
        persona: Persona,
        title: str,
        markdown: str,
        voice_profile: str,
        redraw: bool,
        rethink: bool,
        brand_kit: dict[str, Any] | None,
        concept: int | None,
        format: str | None,
        note: str,
        tweaks: dict[str, str] | None,
        improve: bool,
        remix: bool,
        pitch: bool,
        usage: UsageSink | None,
    ) -> dict[str, Any]:
        art = replace(self._art_direction(brand_kit, persona, voice_profile), note=note, reference=self._reference(image))
        remixed: dict[str, Any] | None = None
        # A picked idea or format, the next stored idea and a new round are drawn as they are: the author chose them.
        picked = concept is not None or format is not None
        fresh_ideas = picked or rethink or pitch
        # A redraw builds on the author's edits; picking another idea or rethinking starts over.
        keep_edits = bool(image.edits) and bool(image.spec) and not fresh_ideas and image.provider not in ("upload", "placeholder")
        if keep_edits:
            art = replace(art, edits=tuple(image.edits))
        if remix and (tweaks or (redraw and not fresh_ideas)):
            # The critique is only asked for when the redraw draws the picture on show again (it is about that picture).
            brainstorm = improve and not fresh_ideas and self._redraws_current(image)
            art, remixed = await self._remix(
                image,
                art,
                title=title,
                markdown=markdown,
                brand_kit=brand_kit,
                pins=tweaks,
                brainstorm=brainstorm,
                usage=usage,
                as_meme=self._becomes_meme(image, format),
                priorities=self._priorities(image, persona),
            )
        # Each new version rolls again for GPT painting, so a redraw can switch between painting and drawing.
        with raster.paint_round(len(image.history or [])):
            drawn, extra = await self._draw(
                image,
                art,
                persona=persona,
                title=title,
                markdown=markdown,
                voice_profile=voice_profile,
                redraw=redraw and not picked,
                rethink=rethink,
                concept=concept,
                format=format,
                note=note,
                # "Pitch new ideas" (or a steer with it) adds a new round instead of moving to the next stored idea.
                pitch=pitch or (rethink and bool(note)),
                usage=usage,
            )
        if drawn.finalists:
            finalists = [self._finalist(image, f, extra.get("ideas"), persona) for f in drawn.finalists]
            # The shown image is the first finalist: it shares that file (written once).
            updates = {**self._result(image, drawn, persona, file_name=finalists[0]["file_name"]), **extra, "finalists": finalists}
        else:
            updates = {**self._result(image, drawn, persona), **extra}
        # The judge's unused fix waits for the first Redraw, which then needs no critique call of its own.
        pending = {"pending_fix": drawn.fix} if drawn.fix else {}
        if remixed is not None:
            updates["remix"] = {**remixed, **pending}
        elif pending or (image.remix or {}).get("pending_fix"):
            updates["remix"] = {**{k: v for k, v in (image.remix or {}).items() if k != "pending_fix"}, **pending}
        # A redraw's steer ("bolder") sticks like an edit: the next redraw or edit starts from this picture, not the
        # original idea. Another idea, a new round or a format starts over.
        steer = note if redraw and not fresh_ideas and image.provider not in ("upload", "placeholder") else ""
        if steer:
            updates["edits"] = [*(image.edits if keep_edits else []), steer][-MAX_EDIT_NOTES:]
        elif image.edits and not keep_edits:
            updates["edits"] = []
        return updates

    async def _remix(
        self,
        image: ProjectImage,
        art: ArtDirection,
        *,
        title: str,
        markdown: str,
        brand_kit: dict[str, Any] | None,
        pins: dict[str, str] | None,
        brainstorm: bool,
        usage: UsageSink | None,
        as_meme: bool = False,
        priorities: dict[str, str] | None = None,
    ) -> tuple[ArtDirection, dict[str, Any]]:
        """Critique the current image and choose this redraw's twist; returns the art direction carrying both."""
        previous = dict(image.remix or {})
        kind = "meme" if as_meme else image.kind
        chosen = remixing.choose_tweaks(
            remixing.KIND_DIMENSIONS["meme"] if as_meme else remix_dimensions(image),
            recent=[str(e) for e in previous.get("recent", [])],
            pinned=remixing.pins_from(pins),
            keep_palette=bool(brand_palette(brand_kit)),
            house_only=kind in ("hero", "meme"),
            priorities=priorities,
        )
        plan = None
        if brainstorm and str(previous.get("pending_fix") or "").strip():
            plan = remixing.plan_from_fix(str(previous["pending_fix"]))
        elif brainstorm:
            png = None
            if image.file_name:
                path = self.storage.image_dir(image.project_id) / image.file_name
                png = path.read_bytes() if path.exists() else None
            plan = await remixing.brainstorm(
                self.llm,
                self.settings,
                kind=kind,
                title=title,
                caption=image.caption,
                design=image.spec,
                png=png,
                context=image_context(markdown, image.slot_id, 900, 500),
                previous=previous,
                usage=usage,
            )
        return remixing.apply_to_art(art, plan, chosen), remixing.to_remix(plan, chosen, previous)

    async def _draw(
        self,
        image: ProjectImage,
        art: ArtDirection,
        *,
        persona: Persona,
        title: str,
        markdown: str,
        voice_profile: str,
        redraw: bool,
        rethink: bool,
        concept: int | None,
        format: str | None,
        note: str,
        pitch: bool,
        usage: UsageSink | None,
    ) -> tuple[Drawn, dict[str, Any]]:
        """Route to the image's room; returns the drawing and any extra fields to store.

        ``pitch`` adds a new round of ideas to the board (``images/board.py``) and draws the best of them."""
        kind = image.kind
        seed = random.randrange(1 << 30)
        spec = image.spec
        prio = self._priorities(image, persona)
        meme_format = format if format is not None and get_format(format) else None
        if kind == "hero":
            opening_style = format if format in OPENING_STYLES else None
            if format is not None and opening_style is None and meme_format is None:
                raise ImageProviderError(f"Unknown opening style or meme format: {format}")
            context = self._opening_context(image, persona, title, markdown, voice_profile, note=note, seed=seed, priorities=prio)
            result = await self.opening.make(
                spec if load_opening_state(spec) else "",
                context,
                art,
                redraw=redraw,
                rethink=rethink,
                style=opening_style,
                concept_index=concept,
                meme_format=meme_format,
                pitch=pitch,
                usage=usage,
            )
            return result, {}
        if self._becomes_meme(image, format):
            # A middle slot drawn as a meme (an author's choice from Image studio): the slot keeps its place and
            # placeholder, only its kind changes, so every later redraw uses the meme room.
            post = self._meme_context(
                image, persona, title, markdown, voice_profile, position="body", note=note, seed=seed, priorities=prio
            )
            meme = await self.memes.make("", post, art, redraw=False, rethink=False, meme_format=meme_format, pitch=False, usage=usage)
            return meme, {"kind": "meme", "ideas": {}, "builds_on": ""}
        if kind == "meme":
            if format is not None and meme_format is None:
                raise ImageProviderError(f"Unknown meme format: {format}")
            post = self._meme_context(image, persona, title, markdown, voice_profile, note=note, seed=seed, priorities=prio)
            meme = await self.memes.make(
                spec, post, art, redraw=redraw, rethink=rethink, meme_format=meme_format, concept_index=concept, pitch=pitch, usage=usage
            )
            return meme, {}
        return await self._draw_body(
            image, art, persona=persona, title=title, markdown=markdown, voice_profile=voice_profile,
            redraw=redraw, rethink=rethink, concept=concept, format=format, note=note, pitch=pitch, seed=seed, usage=usage,
            priorities=prio,
        )  # fmt: skip

    def _priorities(self, image: ProjectImage, persona: Persona) -> dict[str, str]:
        """What this post's author wants more or less of: the post's own chart over the persona's defaults."""
        with Session(self.engine) as session:
            project = session.get(Project, image.project_id)
        return priorities_.merge(getattr(persona, "default_image_priorities", None), project.image_priorities if project else None)

    @staticmethod
    def _becomes_meme(image: ProjectImage, format: str | None) -> bool:
        """True when a middle slot is asked to be drawn in a meme format (the opener and closer have their own rooms)."""
        return (
            format is not None
            and image.kind not in ("hero", "meme", "hands_on_viz")
            and get_format(format) is not None
            and image.slot_id != MONTAGE_SLOT
        )

    async def _draw_body(
        self,
        image: ProjectImage,
        art: ArtDirection,
        *,
        persona: Persona,
        title: str,
        markdown: str,
        voice_profile: str,
        redraw: bool,
        rethink: bool,
        concept: int | None,
        format: str | None,
        note: str,
        pitch: bool,
        seed: int,
        usage: UsageSink | None,
        priorities: dict[str, str] | None = None,
    ) -> tuple[Drawn, dict[str, Any]]:
        ctx = self._body_context(
            image, art, title=title, markdown=markdown, voice_profile=voice_profile, note=note, seed=seed, priorities=priorities
        )
        ideas = dict(image.ideas or {})
        stored = ideas if ideas.get("concepts") and ideas.get("brief") == ctx.brief else {}
        concepts: list[dict[str, Any]] = list(stored.get("concepts") or [])
        variation = self._body_variation(image, art, redraw=redraw, rethink=rethink)

        if concept is not None:
            # The board showed these ideas, so a picked one is drawn even if the brief was edited since.
            board_ideas: list[dict[str, Any]] = list(ideas.get("concepts") or [])
            if not 0 <= concept < len(board_ideas):
                raise ImageProviderError("That idea is no longer available. Open Ideas again for the current pitches.")
            ideas["chosen"], ideas["tried"] = concept, sorted({*ideas.get("tried", []), concept})
            drawn = await self.body.draw_one(board_ideas[concept], ctx, "", usage)
            return drawn, {"ideas": ideas}
        if format is not None:
            # Another way to draw it (a diagram as a chart): one idea in that kind, from the chosen idea or the brief.
            base = dict(concepts[stored["chosen"]]) if isinstance(stored.get("chosen"), int) else {"concept": ctx.brief}
            drawn = await self.body.draw({**base, "kind": format}, ctx, variation, usage)
            # No stored idea is on show any more (the board stops marking the old one).
            return drawn, ({"ideas": {**ideas, "chosen": None}} if ideas else {})
        fresh_room = fanout(self.settings).body_candidates > 1 and not image.builds_on
        if redraw and not rethink and image.provider == raster.PROVIDER:
            # A painting is painted again from its prompt, with the redraw's critique and twist; Claude draws it
            # instead only when painting is unavailable.
            try:
                return await self.body.repaint(image.spec, variation, None, usage, aspect=ctx.aspect), {}
            except ImageProviderError:
                pass
        if redraw and not rethink and stored and isinstance(stored.get("chosen"), int):
            # Redraw the idea on show (with the redraw's critique and twist). An image that builds on another has no
            # room to judge it, so the judge looks at it alone (score, fix, alt text).
            drawn = await self.body.draw_one(concepts[stored["chosen"]], ctx, variation, usage)
            return (await self.body.score(drawn, ctx, usage) if image.builds_on else drawn), {}
        if rethink and stored and not pitch:
            untried = [i for i in range(len(concepts)) if i not in set(stored.get("tried", []))]
            if untried:
                i = untried[0]
                stored["chosen"], stored["tried"] = i, sorted({*stored.get("tried", []), i})
                return await self.body.draw_one(concepts[i], ctx, variation, usage), {"ideas": stored}
        if not fresh_room:
            # An image that builds on another (or a one-candidate setting) is drawn straight from its brief, then judged.
            return await self.body.score(await self.body.draw_one(None, ctx, variation, usage), ctx, usage), {}
        exclude = [str(c.get("concept", "")) for c in concepts] if rethink or pitch else []
        pitched = await self.body.pitch(ctx, exclude, usage)
        # The new round joins the board (earlier ideas keep their place); only its ideas compete.
        chosen = stored.get("chosen")
        keep = {*stored.get("tried", []), *([chosen] if isinstance(chosen, int) else [])}
        merged, mapping, new = board.merge(concepts, pitched["concepts"], keep=keep)
        pitched = {**pitched, "concepts": merged, "tried": board.remap(stored.get("tried", []), mapping)}
        drawn, index = await self.body.run(pitched, ctx, usage, among=new)
        pitched["chosen"] = index
        return drawn, {"ideas": pitched}

    def _redraws_current(self, image: ProjectImage) -> bool:
        """Whether a plain Redraw draws the picture on show again (so a critique of it is worth a call)."""
        if image.provider in ("upload", "placeholder", ""):
            return False
        if image.kind == "hero":
            return load_opening_state(image.spec) is not None
        if image.kind == "meme":
            return load_state(image.spec) is not None
        if image.provider == raster.PROVIDER:
            return True
        ideas = image.ideas or {}
        same_brief = ideas.get("brief") == (image.prompt or image.purpose)
        return isinstance(ideas.get("chosen"), int) and bool(ideas.get("concepts")) and same_brief

    @staticmethod
    def _with_edited_pitch(image: ProjectImage, index: int, edit: dict[str, Any]) -> ProjectImage:
        """The image with one stored idea changed as the author typed it ("Adjust" on the ideas board)."""
        hook, text = str(edit.get("hook") or ""), str(edit.get("concept") or "")
        words = [str(w) for w in edit.get("words") or []]
        gone = "That idea is no longer available. Open Ideas again for the current pitches."
        if image.kind == "hero" and (state := load_opening_state(image.spec)) is not None:
            concepts = list(state.get("concepts") or [])
            if not 0 <= index < len(concepts):
                raise ImageProviderError(gone)
            concepts[index] = board.edit_pitch(concepts[index], {"hook": hook, "concept": text})
            return image.model_copy(update={"spec": json.dumps({**state, "concepts": concepts})})
        if image.kind == "meme" and (state := load_state(image.spec)) is not None:
            concepts = list(state.get("concepts") or [])
            if not 0 <= index < len(concepts):
                raise ImageProviderError(gone)
            entry = board.edit_pitch(concepts[index], {"premise": hook, "callback": text})
            if words:
                # The board lists a pitch's non-empty words in slot order; the author's list replaces them in that order.
                texts, k = [], 0
                for t in entry.get("texts") or []:
                    if str(t.get("text", "")).strip() and k < len(words):
                        t = {**t, "text": words[k].strip() or t.get("text", "")}
                        k += 1
                    texts.append(t)
                entry["texts"] = texts
            concepts[index] = entry
            return image.model_copy(update={"spec": json.dumps({**state, "concepts": concepts})})
        ideas = dict(image.ideas or {})
        concepts = list(ideas.get("concepts") or [])
        if not 0 <= index < len(concepts):
            raise ImageProviderError(gone)
        concepts[index] = board.edit_pitch(concepts[index], {"hook": hook, "concept": text})
        return image.model_copy(update={"ideas": {**ideas, "concepts": concepts}})

    def _body_variation(self, image: ProjectImage, art: ArtDirection, *, redraw: bool, rethink: bool) -> str:
        kind = image.kind
        variation = ""
        if rethink:
            variation = (
                "This is a rethink: throw out the previous concept and design a completely different idea that serves the same purpose "
                f"(previous caption: {image.caption!r})."
            )
        elif redraw:
            variation = (
                "This is a redraw: keep the same idea but give it a clearly different composition, metaphor or visual treatment "
                f"(previous caption: {image.caption!r})."
            )
        if planned := remixing.variation_for(art, remixing.dimensions_for(kind), kind=kind):
            rethought = "\nThrow out the previous concept and design a completely different idea that serves the same purpose."
            variation = planned + (rethought if rethink else "")
        if art.edits and image.spec and not rethink:
            if image.provider == raster.PROVIDER:  # a painting's spec is its brief: the edits alone say what to keep
                variation += remixing.painted_edit_note(art.edits)
            else:
                variation += remixing.edit_note(art.edits, image.spec[:MAX_EDIT_SPEC])
        return variation

    def _body_context(
        self,
        image: ProjectImage,
        art: ArtDirection,
        *,
        title: str,
        markdown: str,
        voice_profile: str,
        note: str,
        seed: int,
        priorities: dict[str, str] | None = None,
    ) -> BodyContext:
        note = _steer(note, priorities)
        return BodyContext(
            kind=image.kind,
            slot_id=image.slot_id,
            title=title,
            purpose=image.purpose,
            brief=image.prompt or image.purpose,
            visual_style=art.visual_style,
            brand=art.brand,
            image_guidance=art.image_guidance or image_guidance(voice_profile),
            siblings=self._siblings(image),
            builds_on=self._builds_on(image),
            context=image_context(markdown, image.slot_id),
            markdown=markdown,
            palette=art.palette,
            scheme=self._post_scheme(image.project_id, art.palette),
            note=note,
            seed=seed,
            # The author's style reference; else, for an image that builds on an upload, that picture.
            reference=art.reference if art.reference is not None else self._upload_base(image),
            aspect=image.aspect if shapes.accepts(image.kind) else "",
            paint_style=art.paint_style,
            motif=art.motif,
            taste=art.taste,
            cast=art.cast,
            # What the written post needs from this picture, while it still belongs to this brief.
            detail=slot_briefs.detail_for(image.brief_detail, image.prompt),
        )

    def _upload_base(self, image: ProjectImage) -> bytes | None:
        if not image.builds_on:
            return None
        with Session(self.engine) as session:
            base = session.exec(
                select(ProjectImage).where(col(ProjectImage.project_id) == image.project_id, col(ProjectImage.slot_id) == image.builds_on)
            ).first()
        if base is None or base.provider != "upload":
            return None
        png = self._current_png(base)
        return thumbnail_png(png, 1200) if png is not None else None

    def _post_scheme(self, project_id: int, palette: tuple[str, ...]) -> Scheme:
        """One color ramp for the in-body images of a post, on white: the brand palette; else the opening image's ramp
        when it is a house favorite (inferno or viridis); else a favorite chosen per post, so posts vary."""
        if len(palette) >= 3 and house_ramp(palette) is None:
            return brand_scheme(palette)
        with Session(self.engine) as session:
            hero = session.exec(
                select(ProjectImage).where(col(ProjectImage.project_id) == project_id, col(ProjectImage.kind) == "hero")
            ).first()
        found = from_id(str((load_opening_state(hero.spec) or {}).get("scheme") or "")) if hero else None
        return scheme(favored_ramp(found.ramp_id if found is not None else None, project_id), "white")

    def svg_source(self, image: ProjectImage, brand_kit: dict[str, Any] | None = None) -> str | None:
        """The picture on show as a sanitized SVG document, or None when it was not drawn from SVG (see ``has_svg``).
        A code-drawn diagram is laid out again from its filled template in the post's colors (no model call)."""
        if not has_svg(image):
            return None
        svg = stored_svg(image)
        if svg is None:
            try:
                svg = render_diagram(json.loads(image.spec), self._post_scheme(image.project_id, brand_palette(brand_kit)))
            except (ValueError, KeyError, TypeError):
                return None
        return sanitize_svg(svg)

    async def _edit(
        self,
        image: ProjectImage,
        *,
        persona: Persona,
        title: str = "",
        markdown: str = "",
        instruction: str,
        brand_kit: dict[str, Any] | None,
        usage: UsageSink | None,
    ) -> dict[str, Any]:
        """Change the current design as the author asks, keeping everything else about it."""
        if image.provider == "upload":
            return await self._adopt(
                image, persona=persona, title=title, markdown=markdown, instruction=instruction, brand_kit=brand_kit, usage=usage
            )
        if image.provider == "placeholder" or not image.spec:
            raise ImageProviderError("This image has nothing to edit yet. Redraw or upload it first.")
        if image.provider == raster.PROVIDER and raster.load(image.spec):
            current = self._current_png(image)
            kept = tuple(image.edits or ())
            return self._result(image, await self.body.repaint(image.spec, instruction, current, usage, kept=kept), persona)
        # The earlier edits travel with this one: the picture on show already has them, and an edit never undoes them.
        art = replace(self._art_direction(brand_kit, persona, ""), edits=tuple(image.edits or ()))
        if image.kind == "meme" and load_state(image.spec):
            meme = await self.memes.edit(image.spec, instruction, art, usage=usage, current_png=self._current_png(image))
            return self._result(image, meme, persona)
        if image.kind == "hero" and load_opening_state(image.spec):
            with Session(self.engine) as session:
                project = session.get(Project, image.project_id)
                title, markdown = (project.title, project.markdown) if project else ("", "")
            context = self._opening_context(image, persona, title, markdown, "")
            current = self._current_png(image)
            return self._result(
                image, await self.opening.edit(image.spec, instruction, context, art, usage=usage, current=current), persona
            )
        _, brand = brand_guidance(brand_kit, persona)
        prompt = render(
            "image_edit",
            kind=image.kind,
            slot_id=image.slot_id,
            instruction=instruction.strip(),
            caption=image.caption,
            alt=image.alt,
            spec=image.spec,
            brand=brand,
        )
        if image.kind == "meme" and image.spec.lstrip().startswith("{"):  # an older meme: JSON of SVG + captions
            meme, _ = await self._legacy_meme(prompt, usage)
            return self._result(image, meme, persona)
        if image.provider == "claude-diagram":
            scheme_ = self._post_scheme(image.project_id, brand_palette(brand_kit))
            return self._result(image, await self.body.edit_diagram(image.spec, instruction, scheme_, usage), persona)
        # An opening image or meme recreated from an upload is a plain SVG drawing.
        kind = "chart" if image.provider == "vega-lite" else "illustration" if image.kind in ("hero", "meme") else image.kind
        drawn = await self.body.design(kind, prompt, task=f"{image.kind} image edit", palette=brand_palette(brand_kit), usage=usage)
        return self._result(image, drawn, persona)

    def _adoptable(self, image: ProjectImage) -> bool:
        """An image whose own picture is the source to redraw from: the author's upload, or an opening image or meme
        with no room state (made from an upload, or older than the rooms)."""
        if image.provider == "upload":
            return True
        if image.kind not in ("hero", "meme") or image.provider not in ("claude-svg", raster.PROVIDER) or not image.file_name:
            return False
        return load_opening_state(image.spec) is None and load_state(meme_spec(image)) is None

    async def _adopt(
        self,
        image: ProjectImage,
        *,
        persona: Persona,
        title: str,
        markdown: str,
        instruction: str,
        brand_kit: dict[str, Any] | None,
        usage: UsageSink | None,
    ) -> dict[str, Any]:
        """Recreate a picture from the picture itself (one call), so the author's upload can be edited, redrawn and
        built on like a drawn image: GPT changes it directly when it may paint this kind, else Claude redraws it as
        SVG (a chart as Vega-Lite, its values read off the picture) in the post's colors."""
        current = self._current_png(image)
        if current is None:
            raise ImageProviderError("The picture is missing. Upload it again.")
        change = instruction.strip() or "Redraw it cleanly in this post's colors and style."
        palette = brand_palette(brand_kit)
        sch = self._post_scheme(image.project_id, palette)
        label = {"hero": "The opening image", "meme": "A meme"}.get(image.kind, f"A {image.kind}")
        if image.kind in ADOPT_PAINT and await raster.can_paint(self.llm):
            width, height = ADOPT_PAINT[image.kind] or _scaled(image.width, image.height)
            look = raster.look_for("meme" if image.kind == "meme" else image.kind)
            base = raster.prompt_for(
                f"{label} for a blog post titled '{title}'. Its job: {image.purpose}",
                shape=raster.aspect(width, height),
                look=look,
                scheme=sch,
                palette=palette,
                style=paint_style(brand_kit, persona),
                rules="Keep every word in the attached picture exactly as written; add no new words, logos or watermarks.",
            )
            text, shown = raster.change_request(base, note=change, current=current)
            painted = await raster.paint(self.llm, text, attachments=shown, usage=usage)
            if painted is not None:
                png, width, height = painted
                alt = image.alt or image.purpose
                drawn = Drawn(png, width, height, raster.PROVIDER, raster.spec(base, alt=alt, size=[width, height]), alt, image.caption)
                return self._result(image, drawn, persona)
        kind = {"hero": "illustration", "meme": "illustration"}.get(image.kind, image.kind)
        target = {
            "chart": "a Vega-Lite chart: read the values off the picture; where you cannot read them exactly, approximate "
            "them and set data_is_illustrative",
            "screenshot": "an SVG mock of the same screen",
        }.get(kind, "an SVG drawing")
        if image.kind in ("hero", "meme"):
            target += " on a 1600x900 canvas (viewBox 0 0 1600 900)"
        prompt = render(
            "image_adopt",
            kind=image.kind,
            slot_id=image.slot_id,
            title=title,
            purpose=image.purpose or image.prompt,
            target=target,
            instruction=change,
            colors=f"Colors: {sch.describe()}",
            context=image_context(markdown, image.slot_id) if markdown else "(not available)",
        )
        drawn = await self.body.design(
            kind, prompt, task=f"{kind} image design", palette=palette, scheme=sch, reference=thumbnail_png(current, 1200), usage=usage
        )
        return self._result(image, drawn, persona)

    @staticmethod
    def _hook_of(image: ProjectImage, concept: int | None) -> str:
        """The hook of the stored idea ``concept`` (what the author picked on the ideas board), or ""."""
        if concept is None:
            return ""
        if image.kind == "hero" and (state := load_opening_state(image.spec)) is not None:
            entries, key = state.get("concepts") or [], "hook"
        elif is_meme(image) and (state := load_state(meme_spec(image))) is not None:
            entries, key = state.get("concepts") or [], "premise"
        else:
            entries, key = (image.ideas or {}).get("concepts") or [], "hook"
        if not 0 <= concept < len(entries) or not isinstance(entries[concept], dict):
            return ""
        return str(entries[concept].get(key) or entries[concept].get("concept") or "")

    def _current_png(self, image: ProjectImage) -> bytes | None:
        """The picture on show, as stored (None when there is none)."""
        path = self.storage.image_dir(image.project_id) / image.file_name if image.file_name else None
        return path.read_bytes() if path is not None and path.exists() else None

    async def _legacy_meme(self, prompt: str, usage: UsageSink | None) -> tuple[Drawn, SvgMemeSpec]:
        meme = await self.llm.structured(
            task="meme image edit", system=self.body.system, prompt=prompt, schema=SvgMemeSpec,
            effort=self.settings.effort_images, max_tokens=24000, usage=usage,
        )  # fmt: skip
        png, w, h = svg_to_png(meme.svg, width=1080)
        png = add_meme_text(png, meme.top_text, meme.bottom_text)
        spec = json.dumps({"svg": meme.svg, "top": meme.top_text, "bottom": meme.bottom_text})
        return Drawn(png, w, h, "claude-svg", spec, meme.alt, meme.caption), meme

    def _post_info(self, project_id: int) -> tuple[dict[str, Any], dict[str, Any], str, list[str]]:
        """The project's plan, dials, brief and pinned titles."""
        with Session(self.engine) as session:
            project = session.get(Project, project_id)
            if project is None:
                return {}, {}, "", []
            return dict(project.plan or {}), dict(project.dials or {}), project.prompt, list(project.pinned_titles or [])

    def _meme_context(
        self,
        image: ProjectImage,
        persona: Persona,
        title: str,
        markdown: str,
        voice_profile: str,
        *,
        position: str = "closing",
        note: str = "",
        seed: int | None = None,
        priorities: dict[str, str] | None = None,
    ) -> MemeContext:
        note = _steer(note, priorities)
        plan, dials, brief, _ = self._post_info(image.project_id)
        humor = dials.get("humor")
        return MemeContext(
            title=title,
            markdown=markdown,
            voice_profile=voice_profile,
            brief=(image.prompt or image.purpose) if position in ("closing", "body") else "",
            joke=str(plan.get("joke") or "") if position == "closing" else "",
            callbacks=plan_callbacks(plan),
            humor=int(humor) if humor is not None else persona.default_humor,
            recent_formats=self._recent_meme_formats(persona, image.project_id),
            formula=_formula_note(dials, persona, brief),
            position=position,
            opening=self._closing_opening_note(image.project_id) if position == "closing" else "",
            recent_schemes=self._recent_schemes(persona, image.project_id),
            note=note,
            seed=seed,
        )

    def _opening_context(
        self,
        image: ProjectImage,
        persona: Persona,
        title: str,
        markdown: str,
        voice_profile: str,
        *,
        note: str = "",
        seed: int | None = None,
        priorities: dict[str, str] | None = None,
    ) -> OpeningContext:
        plan, dials, brief, pinned = self._post_info(image.project_id)
        resolved = _resolved(dials, persona, brief)
        humor = resolved.humor if resolved is not None else persona.default_humor
        formula = ""
        if resolved is not None and (resolved.article_type != "auto" or resolved.opener != "auto"):
            formula = f"The post's formula: {resolved.formula_label}."
        dial_note = resolved.opening_note if resolved is not None else ""
        return OpeningContext(
            title=title,
            markdown=markdown,
            voice_profile=voice_profile,
            brief=image.prompt or image.purpose,
            post_brief=brief,
            hook=str(plan.get("hook") or ""),
            titles=tuple(t for t in [*pinned, *(plan.get("title_options") or [])] if t and t != title)[:4],
            humor=humor,
            style=resolved.opening_style if resolved is not None else "auto",
            note=" ".join(n for n in (dial_note, _steer(note, priorities)) if n),
            suggested=tuple(priorities_.order_styles(resolved.opening_suggested, priorities)) if resolved is not None else (),
            eligible=tuple(priorities_.order_styles(resolved.opening_eligible, priorities)) if resolved is not None else (),
            formula=formula,
            recent_styles=self._recent_opening_styles(persona, image.project_id),
            meme_context=self._meme_context(
                image, persona, title, markdown, voice_profile, position="opening", note=note, seed=seed, priorities=priorities
            ),
            recent_schemes=self._recent_schemes(persona, image.project_id),
            seed=seed,
        )

    def _closing_opening_note(self, project_id: int) -> str:
        """What the closing meme knows of the opener: the opening room's early decision while both are drawn together
        (``images/signals.py``), else the saved opening image."""
        early = opening_note()
        return early if early is not None else self._opening_meme_note(project_id)

    def _opening_meme_note(self, project_id: int) -> str:
        """The post's opening meme in one line (format and premise), for the closing meme of a meme sandwich."""
        with Session(self.engine) as session:
            hero = session.exec(
                select(ProjectImage).where(col(ProjectImage.project_id) == project_id, col(ProjectImage.kind) == "hero")
            ).first()
        state = load_state(opening_meme_spec(hero.spec) or "") if hero else None
        if not state:
            return ""
        fmt = get_format(str(state.get("format", "")))
        concepts, chosen = state.get("concepts") or [], state.get("chosen")
        premise = concepts[chosen].get("premise", "") if isinstance(chosen, int) and 0 <= chosen < len(concepts) else ""
        words = " / ".join(str(t.get("text", "")) for t in (state.get("build") or {}).get("texts") or [] if t.get("text"))
        return f"a {fmt.name if fmt else 'meme'} meme: {premise} (words: {words})".strip()

    def _recent_schemes(self, persona: Persona, project_id: int, limit: int = 4) -> tuple[str, ...]:
        """The color schemes ("ramp:surface") of this author's latest opening images and memes, newest first."""
        with Session(self.engine) as session:
            specs = session.exec(
                select(ProjectImage.spec)
                .join(Project, col(Project.id) == col(ProjectImage.project_id))
                .where(col(Project.persona_id) == persona.id, col(ProjectImage.kind).in_(("meme", "hero")))
                .order_by(col(Project.updated_at).desc())
                .limit(limit * 3)
            ).all()
        schemes: list[str] = []
        for spec in specs:
            try:
                state = json.loads(spec) if spec else {}
            except json.JSONDecodeError:
                continue
            found = str(state.get("scheme") or "") if isinstance(state, dict) else ""
            if ":" in found:
                schemes.append(found)
        return tuple(schemes[:limit])

    def _recent_opening_styles(self, persona: Persona, project_id: int, limit: int = 3) -> tuple[str, ...]:
        """The styles of this author's latest opening images in other posts, newest first."""
        with Session(self.engine) as session:
            specs = session.exec(
                select(ProjectImage.spec)
                .join(Project, col(Project.id) == col(ProjectImage.project_id))
                .where(col(Project.persona_id) == persona.id, col(ProjectImage.kind) == "hero", col(Project.id) != project_id)
                .order_by(col(Project.updated_at).desc())
                .limit(limit * 2)
            ).all()
        styles: list[str] = []
        for spec in specs:
            style = str((load_opening_state(spec) or {}).get("style") or "")
            if style and style not in styles:
                styles.append(style)
        return tuple(styles[:limit])

    def _recent_meme_formats(self, persona: Persona, project_id: int, limit: int = 3) -> tuple[str, ...]:
        """The formats of this author's latest memes in other posts, newest first."""
        with Session(self.engine) as session:
            specs = session.exec(
                select(ProjectImage.spec)
                .join(Project, col(Project.id) == col(ProjectImage.project_id))
                .where(col(Project.persona_id) == persona.id, col(ProjectImage.kind) == "meme", col(Project.id) != project_id)
                .order_by(col(Project.updated_at).desc())
                .limit(limit * 2)
            ).all()
        names: list[str] = []
        for spec in specs:
            fmt = get_format(str((load_state(spec) or {}).get("format", "")))
            if fmt and fmt.name not in names:
                names.append(fmt.name)
        return tuple(names[:limit])

    @staticmethod
    def _art_direction(brand_kit: dict[str, Any] | None, persona: Persona, voice_profile: str) -> ArtDirection:
        visual_style, brand = brand_guidance(brand_kit, persona)
        return ArtDirection(
            visual_style=visual_style,
            brand=brand,
            image_guidance=image_guidance(voice_profile),
            palette=brand_palette(brand_kit),
            paint_style=paint_style(brand_kit, persona),
            motif=str((brand_kit or {}).get("motif") or "").strip(),
            taste=voice_section(voice_profile, "Images") if voice_profile else "",
        )

    def _siblings(self, image: ProjectImage) -> str:
        """The post's other images, one per line, so each drawing knows what the rest of the set shows."""
        with Session(self.engine) as session:
            rows = session.exec(
                select(ProjectImage).where(ProjectImage.project_id == image.project_id).order_by(col(ProjectImage.position))
            ).all()
        lines = [f"- {row.kind} `{row.slot_id}`: {row.purpose or row.prompt}" for row in rows if row.id != image.id]
        return "\n".join(lines) or "(none)"

    def _builds_on(self, image: ProjectImage) -> str:
        """The instruction (and source) for an image that extends an earlier one, or "" when it stands alone."""
        if not image.builds_on:
            return ""
        with Session(self.engine) as session:
            base = session.exec(
                select(ProjectImage).where(col(ProjectImage.project_id) == image.project_id, col(ProjectImage.slot_id) == image.builds_on)
            ).first()
        if base is None or base.provider == "placeholder" or base.position >= image.position:
            return ""
        if base.provider == "upload":
            return (
                f"\nThis image BUILDS ON the earlier image `{base.slot_id}` ({base.caption or base.purpose}), the author's own "
                "picture, attached: the reader has just seen it and must feel this is the same picture taken further. Reuse its "
                "data, palette, shapes, labels and layout where they carry over, then add what this image adds.\n"
            )
        if not base.spec:
            return ""
        reuse = {
            "chart": (
                "Copy the base chart's `data.values` rows exactly (same rows, same numbers, same field names), its scales, "
                "axis domains, colors, fonts and size, then add what this image adds (another field to split by, an extra layer "
                "or annotation, a fitted line per group). Do not invent a new dataset or reshuffle the old one: the reader must "
                "see the same points again."
            ),
        }.get(
            image.kind,
            "Reuse its palette, shapes, labels and layout where they carry over, keeping every element the reader already "
            "met in the same place and style, then add what this image adds. Do not restyle what is unchanged.",
        )
        return (
            f"\nThis image BUILDS ON the earlier image `{base.slot_id}` ({base.caption or base.purpose}): the reader has just seen "
            f"it and must feel this is the same picture taken further. {reuse}\n"
            f"The base image's source:\n<base>\n{base.spec[:12000]}\n</base>\n"
        )

    def _result(self, image: ProjectImage, drawn: Drawn, persona: Persona, *, file_name: str = "") -> dict[str, Any]:
        """The fields a drawing sets; ``file_name`` reuses a file already written (the first finalist's)."""
        return {
            "file_name": file_name or self._write(image.project_id, image.slot_id, drawn.png),
            "provider": drawn.provider,
            "width": drawn.width,
            "height": drawn.height,
            "credit": credit_line(persona, drawn.provider, (_makers.get() or {}).get(drawn.provider, self.settings.model)),
            "seed": None,
            "spec": drawn.spec,
            "alt": drawn.alt,
            "caption": drawn.caption,
            "data_origin": drawn.data_origin,
            "description": "",
        }

    @staticmethod
    def _refreshed_finalists(image: ProjectImage, updates: dict[str, Any]) -> list[dict[str, Any]]:
        """The finalist strip after a redraw, remix, edit or picked idea made one new picture: it takes the place of
        the finalist it came from and the other finalists stay as alternatives. When the image on show was no
        finalist (an earlier version or an upload) the strip is stale and goes; Versions keeps every picture."""
        finalists = list(image.finalists or [])
        at = next((i for i, f in enumerate(finalists) if f.get("file_name") and f.get("file_name") == image.file_name), None)
        if at is None:
            return []
        entry: dict[str, Any] = {
            k: updates[k] for k in ("file_name", "provider", "spec", "alt", "caption", "width", "height", "data_origin") if k in updates
        }
        if updates.get("ideas") is not None:
            entry["ideas"] = updates["ideas"]
        finalists[at] = {**entry, "label": "Your latest version", "score": None, "reads_as": ""}
        return finalists

    def _finalist(self, image: ProjectImage, drawn: Drawn, ideas: dict[str, Any] | None, persona: Persona) -> dict[str, Any]:
        entry: dict[str, Any] = {
            "file_name": self._write(image.project_id, image.slot_id, drawn.png),
            "provider": drawn.provider,
            "credit": credit_line(persona, drawn.provider, (_makers.get() or {}).get(drawn.provider, self.settings.model)),
            "fix": drawn.fix,
            "spec": drawn.spec,
            "alt": drawn.alt,
            "caption": drawn.caption,
            "data_origin": drawn.data_origin,
            "width": drawn.width,
            "height": drawn.height,
            "label": drawn.label,
            "score": drawn.score,
            "reads_as": drawn.reads_as,
        }
        if ideas is not None:
            entry["ideas"] = ideas
        return entry

    def _write(self, project_id: int, slot_id: str, png: bytes) -> str:
        name = f"{slot_id}-{uuid4().hex[:8]}.png"
        (self.storage.image_dir(project_id) / name).write_bytes(png)
        return name

    @staticmethod
    def _new_versions(image: ProjectImage, updates: dict[str, Any], how: str) -> list[dict[str, Any]]:
        """The Versions entries a save adds: the picture now on show (with how it was made) and the run's other
        finalists, so every picture the author was ever shown can be brought back. A file already in Versions is not
        added twice (picking a finalist that is already there)."""
        now = datetime.now(UTC).isoformat()
        entry = {k: getattr(image, k) for k in HISTORY_FIELDS}
        # Which idea this version drew, so the ideas board can show its picture (and restore it for free).
        entry.update(created_at=now, idea=shown_idea(image), how=how)
        entries = [entry]
        for finalist in updates.get("finalists") or []:
            if not finalist.get("file_name") or finalist["file_name"] == image.file_name:
                continue
            label = str(finalist.get("label") or "").strip()
            runner_up = {k: finalist.get(k, entry[k]) for k in HISTORY_FIELDS}
            runner_up.update(edits=[], description="", created_at=now, idea=entry["idea"], runner_up=True)
            runner_up["how"] = f"Runner-up: {label}" if label else "Runner-up"
            entries.append(runner_up)
        seen = {e.get("file_name") for e in image.history or []}
        fresh: list[dict[str, Any]] = []
        for e in entries:
            if e.get("file_name") not in seen:
                seen.add(e.get("file_name"))
                fresh.append(e)
        return fresh

    def _save(self, image_id: int, updates: dict[str, Any], *, record: bool = True) -> ProjectImage:
        # How this version was made ("Edit: bolder arrows"), shown in Versions; not a column.
        how = str(updates.pop("_how", "") or "")
        with Session(self.engine) as session:
            image = session.get(ProjectImage, image_id)
            if image is None:
                raise KeyError(image_id)
            for key, value in updates.items():
                setattr(image, key, value)
            if record and updates.get("file_name"):
                image.history = [*image.history, *self._new_versions(image, updates, how)]
            session.add(image)
            session.commit()
            session.refresh(image)
            return image
