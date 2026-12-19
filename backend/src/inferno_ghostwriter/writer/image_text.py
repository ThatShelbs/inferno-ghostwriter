"""Keep a post's text in step with its images.

When an image is redrawn the sentences that described the old one (a meme's format, a diagram's labels) can go
stale, so ``sync_text_to_images`` asks Claude for small find/replace edits, the same kind a feedback tweak makes.
``save_text_change`` is the shared way to store a text change: an undo point, fresh measures, the new text.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, select

from inferno_ghostwriter.authenticity import analyze, author_profile
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.db import Persona, Project, ProjectImage, Sample, utcnow
from inferno_ghostwriter.images import PLACEHOLDER_RE
from inferno_ghostwriter.images.memes import get_format
from inferno_ghostwriter.images.memes import load_state as load_meme_state
from inferno_ghostwriter.images.opening.room import load_state as load_opening_state
from inferno_ghostwriter.images.opening.specs import OpeningBuild
from inferno_ghostwriter.images.opening.styles import get_style
from inferno_ghostwriter.images.opening.templates import get_template, slot_texts
from inferno_ghostwriter.images.service import meme_spec, shown_idea
from inferno_ghostwriter.llm import LLM
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.prompts import render
from inferno_ghostwriter.voice import current_voice_profile, format_exemplars, select_exemplars
from inferno_ghostwriter.voice.lessons import format_lessons
from inferno_ghostwriter.voice.playbook import format_playbook
from inferno_ghostwriter.writer.pipeline import WriterError, measure, split_title, writer_system
from inferno_ghostwriter.writer.revisions import RevisionKind, push_revision
from inferno_ghostwriter.writer.schemas import ImageTextEdits
from inferno_ghostwriter.writer.tweak import apply_edits, finish_text

log = logging.getLogger(__name__)


# How a body image is drawn, when its drawing says more than its slot's kind (a diagram redrawn as a chart).
DRAWN_AS = {
    "vega-lite": "chart",
    "python-chart": "chart drawn by Python code",
    "claude-diagram": "diagram",
    "claude-slide": "slide",
    "claude-card": "card of the post's own code or prompt",
}
# Where a chart's numbers come from, as the editor is told it.
DATA_ORIGIN = {
    "real": "real data, drawn by running the Python code right above it",
    "illustrative": "illustrative, made-up values that show the idea",
    "post_numbers": "the numbers the post itself gives",
}


def _words(texts: Any) -> str:
    return " / ".join(str(t.get("text", "")) for t in texts or [] if isinstance(t, dict) and t.get("text"))


def _opening_words(state: dict[str, Any]) -> str:
    template = get_template(str(state.get("template") or ""))
    if template is None or not state.get("build"):
        return ""
    try:
        build = OpeningBuild.model_validate(state["build"])
    except ValueError:
        return ""
    return " / ".join(text for _name, _hint, text, _limit in slot_texts(template, build) if text)


def describe_image(image: ProjectImage, *, substance: bool = False) -> str:
    """What an image is and shows, in words, so a change to it can be told to the editor. Empty for failures, placeholders
    and the author's own pictures that were not read yet.

    ``substance`` leaves out the alt text and caption (they are reworded on every redraw), so comparing two descriptions
    says whether the text around the image may need to change at all: another idea, format, words, data or picture."""
    if image.provider == "placeholder" or image.status == "error":
        return ""
    if image.provider == "upload" and not image.description:
        return ""
    lines = [f"{image.kind} image `{image.slot_id}`"]
    if image.provider == "upload":
        lines.append(f"Shows: {image.description} (the author's own picture)")
    if drawn := DRAWN_AS.get(image.provider):
        lines.append(f"Drawn as: {drawn}")
    if origin := DATA_ORIGIN.get(image.data_origin):
        lines.append(f"Data: {origin}")
    if image.provider != "upload" and image.kind not in ("hero", "meme") and (idea := shown_idea(image)):
        lines.append(f"Idea: {idea}")
    if image.purpose:
        lines.append(f"Purpose: {image.purpose}")
    opening = load_opening_state(image.spec) if image.kind == "hero" and image.provider != "upload" else None
    if opening:
        style = get_style(str(opening.get("style", "")))
        if style:
            lines.append(f"Style: {style.label}")
        chosen = opening.get("chosen")
        concepts = opening.get("concepts") or []
        if isinstance(chosen, int) and 0 <= chosen < len(concepts):
            lines.append(f"Idea: {concepts[chosen].get('concept', '')}")
        if words := _opening_words(opening):
            lines.append(f"Words: {words}")
    meme = load_meme_state(meme_spec(image)) if image.provider != "upload" else None
    if meme:
        fmt = get_format(str(meme.get("format", "")))
        if fmt:
            lines.append(f"Format: {fmt.name}")
        chosen = meme.get("chosen")
        pitches = meme.get("concepts") or []
        pitch = pitches[chosen] if isinstance(chosen, int) and 0 <= chosen < len(pitches) else None
        if pitch:
            lines.append(f"Joke: {pitch.get('premise', '')}")
        # The words drawn (retyped with Words) win over the pitch's first draft of them.
        if words := _words((meme.get("build") or {}).get("texts")) or _words(pitch.get("texts") if pitch else None):
            lines.append(f"Words: {words}")
    if image.alt and not substance:
        lines.append(f"Alt text: {image.alt}")
    if image.caption and not substance:
        lines.append(f"Caption: {image.caption}")
    return "\n".join(lines)


@dataclass(frozen=True)
class ImageSnapshot:
    """An image as it was before a change: its slot, its full and its substance description, and its caption."""

    slot_id: str
    full: str
    core: str
    caption: str


def snapshot(image: ProjectImage) -> ImageSnapshot:
    return ImageSnapshot(image.slot_id, describe_image(image), describe_image(image, substance=True), image.caption)


def shows_something_else(before: ImageSnapshot, after: ProjectImage, *, caption_counts: bool = False) -> bool:
    """Whether what the image shows changed (not only its reworded alt text); ``caption_counts`` for an Edit, whose
    instruction may have been about the caption."""
    if describe_image(after, substance=True) != before.core:
        return True
    return caption_counts and after.caption != before.caption


async def follow_image_change(
    *,
    engine: Engine,
    llm: LLM,
    settings: Settings,
    project_id: int,
    before: ImageSnapshot,
    after: ProjectImage,
    usage: UsageSink | None = None,
    caption_counts: bool = False,
    push: bool = True,
) -> dict[str, Any]:
    """The one way every image change keeps the text in step: when what ``after`` shows differs from ``before``, the
    sentences about the old picture are fixed (one call); otherwise nothing is asked. ``push=False`` folds the edits
    into the undo point the caller already made."""
    if not shows_something_else(before, after, caption_counts=caption_counts):
        return {"text_edits": 0, "text_summary": ""}
    return await sync_text_to_images(
        engine=engine,
        llm=llm,
        settings=settings,
        project_id=project_id,
        changes=[(before.slot_id, before.full, describe_image(after))],
        usage=usage,
        push=push,
    )


def _describe_changes(changes: list[tuple[str, str, str]]) -> str:
    return "\n\n".join(f"### `{slot}`\nWas:\n{before}\n\nNow:\n{after}" for slot, before, after in changes)


async def save_text_change(
    *,
    engine: Engine,
    llm: LLM,
    settings: Settings,
    project_id: int,
    markdown: str,
    label: str,
    kind: RevisionKind,
    usage: UsageSink | None = None,
    also: Callable[[Session, Project], None] | None = None,
    push: bool = True,
    extra: dict[str, Any] | None = None,
) -> None:
    """Store a new text for the post with an undo point and fresh measures. ``also`` can change other rows in the same
    commit; ``push=False`` keeps the last undo point (this change belongs to it); ``extra`` adds keys to the undo point."""
    with Session(engine, expire_on_commit=False) as session:
        project = session.get(Project, project_id)
        persona = session.get(Persona, project.persona_id) if project else None
        voice_profile = current_voice_profile(session, project.persona_id) if project else None
        samples = list(session.exec(select(Sample).where(Sample.persona_id == project.persona_id))) if project else []
    if project is None or persona is None or voice_profile is None:
        raise WriterError("The post, its persona or its voice profile no longer exists.")
    title, subtitle = split_title(markdown)
    authenticity = await analyze(
        llm=llm,
        settings=settings,
        markdown=markdown,
        voice_profile=voice_profile.markdown,
        profile=author_profile(samples, voice_profile.baseline_stylometrics),
        use_judge=settings.ai_detection,
        usage=usage,
        # A change that follows a picture touches a sentence or two: the blind test stays true while its passages do.
        previous=project.authenticity,
    )
    with Session(engine) as session:
        row = session.get(Project, project_id)
        if row is None:
            raise WriterError("Project not found.")
        if push:
            push_revision(row, label, kind)
            if extra and row.revisions:
                row.revisions = [{**row.revisions[0], **extra}, *row.revisions[1:]]
        row.markdown, row.title, row.subtitle = markdown, title or row.title, subtitle or row.subtitle
        row.fidelity = measure(markdown, voice_profile.baseline_stylometrics)
        row.authenticity = authenticity
        row.updated_at = utcnow()
        session.add(row)
        if also is not None:
            also(session, row)
        session.commit()


async def sync_text_to_images(
    *,
    engine: Engine,
    llm: LLM,
    settings: Settings,
    project_id: int,
    changes: list[tuple[str, str, str]],
    usage: UsageSink | None = None,
    push: bool = True,
) -> dict[str, Any]:
    """Edit the text that described images that have since changed; ``changes`` are (slot id, before, after) descriptions.

    Returns ``text_edits`` (how many edits were applied) and ``text_summary``. Makes no call when nothing really changed.
    """
    none: dict[str, Any] = {"text_edits": 0, "text_summary": ""}
    with Session(engine, expire_on_commit=False) as session:
        project = session.get(Project, project_id)
        if project is None or not project.markdown:
            return none
        persona = session.get(Persona, project.persona_id)
        voice_profile = current_voice_profile(session, project.persona_id)
        samples = list(session.exec(select(Sample).where(Sample.persona_id == project.persona_id)))
    if persona is None or voice_profile is None:
        return none
    present = set(PLACEHOLDER_RE.findall(project.markdown))
    changes = [(slot, before, after) for slot, before, after in changes if before and after and before != after and slot in present]
    if not changes:
        return none

    result = await llm.structured(
        task="image text sync",
        system=writer_system(
            voice_profile.markdown,
            format_exemplars(select_exemplars(project.prompt, samples)),
            format_lessons(persona.edit_lessons),
            format_playbook(persona.playbook),
        ),
        prompt=render("image_text_sync", changes=_describe_changes(changes), markdown=project.markdown),
        schema=ImageTextEdits,
        effort=settings.effort_image_text_sync,
        max_tokens=16000,
        usage=usage,
    )
    markdown, applied, _skipped = apply_edits(project.markdown, result.edits)
    if not applied:
        return none
    slots = sorted({slot for slot, _, _ in changes})
    await save_text_change(
        engine=engine,
        llm=llm,
        settings=settings,
        project_id=project_id,
        markdown=finish_text(markdown, project.plan),
        label=f"Before matching the text to the changed image ({', '.join(slots)})",
        kind="image",
        usage=usage,
        push=push,
    )
    return {"text_edits": applied, "text_summary": result.summary.strip()}


def failed_sync_result(error: Exception) -> dict[str, Any]:
    """What a job reports when the text could not be matched to the image: the redraw itself still succeeded."""
    log.warning("Could not match the text to the redrawn image: %s", error)
    return {"text_edits": 0, "text_summary": "", "text_error": "The image was redrawn, but the text around it could not be checked."}
