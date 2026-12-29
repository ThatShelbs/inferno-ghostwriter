"""Undo and redo for a post: two stacks of steps, ``Project.revisions`` (undo) and ``Project.undone`` (redo).

A step is the post as it was on the other side of one change. Most changes only touch the text, so a step is the text.
A change that also adds, removes or replaces images carries what it takes to reverse that:

- ``added_slot(s)``, ``removed_image(s)`` and ``switched_image`` are written by the change itself (see ``add_image``,
  ``tweak``, ``published`` and ``chart_data``);
- ``state`` names a file in the post's ``undo`` folder holding the image rows as they were, for the images in ``slots``
  (``"all"`` for a full regeneration, which also keeps the references, scores and plan). Undo and redo write one
  whenever the step they reverse touched images, so going back and forth loses nothing.

Picture files are never deleted while the post exists, so a row that comes back always finds its picture.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Literal
from uuid import uuid4

from sqlmodel import Session, col, select

from inferno_ghostwriter.db import Project, ProjectImage, ProjectReference, utcnow
from inferno_ghostwriter.images import PLACEHOLDER_RE
from inferno_ghostwriter.storage import Storage
from inferno_ghostwriter.writer.revisions import MAX_REVISIONS, revision_entry

log = logging.getLogger(__name__)

ALL: Literal["all"] = "all"
Slots = set[str] | Literal["all"]

# What a full regeneration replaces besides the text, the images and the references.
STATE_FIELDS = (
    "critique",
    "fidelity",
    "authenticity",
    "voice_profile_version",
    "baseline_markdown",
    "baseline_title",
    "experiment",
    "series_digest",
)


def touched(entry: dict[str, Any]) -> Slots:
    """The image slots this step adds, removes or replaces (empty for a text-only step)."""
    if entry.get("slots") == ALL:
        return ALL
    slots = {str(s) for s in entry.get("slots") or []}
    slots |= {str(s) for s in [entry.get("added_slot"), *(entry.get("added_slots") or [])] if s}
    for removed in [entry.get("removed_image"), *(entry.get("removed_images") or [])]:
        if isinstance(removed, dict):
            slots.add(str((removed.get("row") or {}).get("slot_id") or ""))
    if isinstance(entry.get("switched_image"), dict):
        slots.add(str(entry["switched_image"].get("slot_id") or ""))
    return slots - {""}


def _union(steps: list[dict[str, Any]]) -> Slots:
    out: set[str] = set()
    for step in steps:
        slots = touched(step)
        if slots == ALL:
            return ALL
        out |= slots  # type: ignore[arg-type]
    return out


def checkpoint(session: Session, storage: Storage, project: Project, *, label: str, kind: str, slots: Slots) -> dict[str, Any]:
    """The post as it is now, as a step that can bring it back: its text, and the rows of the images in ``slots``."""
    entry = revision_entry(project, label, kind)
    if not slots:
        return entry
    assert project.id is not None
    rows = session.exec(select(ProjectImage).where(ProjectImage.project_id == project.id).order_by(col(ProjectImage.position)))
    state: dict[str, Any] = {
        "plan": project.plan,
        "images": [r.model_dump(mode="json", exclude={"project_id"}) for r in rows if slots == ALL or r.slot_id in slots],
    }
    if slots == ALL:
        references = session.exec(select(ProjectReference).where(ProjectReference.project_id == project.id))
        state["references"] = [r.model_dump(mode="json", exclude={"project_id"}) for r in references]
        state["fields"] = {name: getattr(project, name) for name in STATE_FIELDS}
    name = f"{uuid4().hex}.json"
    (storage.undo_dir(project.id) / name).write_text(json.dumps(state), encoding="utf-8")
    return {**entry, "state": name, "slots": ALL if slots == ALL else sorted(slots)}


def _load_state(storage: Storage, project: Project, entry: dict[str, Any]) -> dict[str, Any] | None:
    try:
        state = json.loads((storage.undo_dir(project.id or 0) / str(entry["state"])).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        log.warning("Undo state %s of post %s cannot be read: %s", entry.get("state"), project.id, exc)
        return None
    return state if isinstance(state, dict) else None


def _restore_state(session: Session, storage: Storage, project: Project, entry: dict[str, Any]) -> None:
    """Put the images in the step's ``slots`` (all: references, plan and scores too) back as the step's file has them."""
    state = _load_state(storage, project, entry)
    if state is None:
        return  # the text still goes back; the images stay as they are
    slots = touched(entry)
    for row in session.exec(select(ProjectImage).where(ProjectImage.project_id == project.id)).all():
        if slots == ALL or row.slot_id in slots:
            session.delete(row)
    if slots == ALL:
        for reference in session.exec(select(ProjectReference).where(ProjectReference.project_id == project.id)).all():
            session.delete(reference)
    session.flush()
    for table, saved in ((ProjectImage, state.get("images") or []), (ProjectReference, state.get("references") or [])):
        for values in saved:
            values = {**values, "project_id": project.id}
            if values.get("id") is not None and session.get(table, values["id"]) is not None:
                values.pop("id")  # another post took the id meanwhile
            session.add(table.model_validate(values))
        session.flush()
    if slots == ALL:
        project.plan = state.get("plan")
        for name, value in (state.get("fields") or {}).items():
            if name in STATE_FIELDS:
                setattr(project, name, value)
        return
    kept = [s for s in (project.plan or {}).get("image_slots") or [] if s.get("slot_id") not in slots]
    back = [s for s in (state.get("plan") or {}).get("image_slots") or [] if s.get("slot_id") in slots]
    project.plan = {**(project.plan or {}), "image_slots": [*kept, *back]}


def _drop_image(session: Session, project: Project, slot_id: str) -> None:
    """Take an image out that the undone change had added: its row and its plan slot (its files stay for a redo)."""
    for image in session.exec(select(ProjectImage).where(ProjectImage.project_id == project.id, ProjectImage.slot_id == slot_id)):
        session.delete(image)
    plan = dict(project.plan or {})
    plan["image_slots"] = [slot for slot in plan.get("image_slots", []) if slot.get("slot_id") != slot_id]
    project.plan = plan


def _bring_back_image(session: Session, project: Project, removed: dict[str, Any]) -> None:
    """Put back an image the undone change had removed: its row as it was and its plan slot."""
    row, slot = dict(removed.get("row") or {}), removed.get("slot")
    slot_id = str(row.get("slot_id") or "")
    if not slot_id:
        return
    taken = session.exec(select(ProjectImage).where(ProjectImage.project_id == project.id, ProjectImage.slot_id == slot_id)).first()
    if taken is None:
        if row.get("id") is None or session.get(ProjectImage, row["id"]) is not None:
            row.pop("id", None)  # another image took the id meanwhile
        session.add(ProjectImage.model_validate({**row, "project_id": project.id}))
    plan = dict(project.plan or {})
    slots = list(plan.get("image_slots") or [])
    if isinstance(slot, dict) and not any(s.get("slot_id") == slot_id for s in slots):
        plan["image_slots"] = [*slots, slot]
        project.plan = plan


def reorder_images(session: Session, project: Project) -> None:
    """Number the post's images in the order their placeholders appear in the text. The caller commits."""
    order = {slot: i for i, slot in enumerate(PLACEHOLDER_RE.findall(project.markdown or ""))}
    for row in session.exec(select(ProjectImage).where(ProjectImage.project_id == project.id)):
        position = order.get(row.slot_id, len(order) + row.position)
        if row.position != position:
            row.position = position
            session.add(row)


def _reverse_images(session: Session, storage: Storage, project: Project, entry: dict[str, Any]) -> None:
    """Reverse what one step did to the images. The caller sets the text."""
    from inferno_ghostwriter.writer.chart_data import undo_switch  # it imports the package this module belongs to

    if entry.get("state"):
        _restore_state(session, storage, project, entry)
        return
    undo_switch(session, project, entry)
    for added in [entry["added_slot"]] if entry.get("added_slot") else entry.get("added_slots") or []:
        # The text from before an image was added: the image goes too, or its placeholder would come straight back.
        _drop_image(session, project, str(added))
    for removed in [entry.get("removed_image"), *(entry.get("removed_images") or [])]:
        if isinstance(removed, dict):
            _bring_back_image(session, project, removed)
    session.flush()


def _set_text(session: Session, project: Project, entry: dict[str, Any]) -> None:
    """The step's text, exactly as it was (only a placeholder whose image no longer exists is left out)."""
    from inferno_ghostwriter.voice import current_voice_profile
    from inferno_ghostwriter.writer.pipeline import measure, split_title

    slots = set(session.exec(select(ProjectImage.slot_id).where(ProjectImage.project_id == project.id)))
    markdown = str(entry.get("markdown", ""))
    if set(PLACEHOLDER_RE.findall(markdown)) - slots:
        markdown = PLACEHOLDER_RE.sub(lambda m: m.group(0) if m.group(1) in slots else "", markdown)
    project.markdown = markdown
    reorder_images(session, project)
    title, subtitle = split_title(markdown)
    project.title = title or str(entry.get("title", "")) or project.title
    project.subtitle = subtitle or str(entry.get("subtitle", ""))
    if entry.get("slots") != ALL and markdown:  # a whole earlier post brings its own scores back
        voice_profile = current_voice_profile(session, project.persona_id)
        if voice_profile is not None:
            project.fidelity = measure(markdown, voice_profile.baseline_stylometrics)
    project.updated_at = utcnow()
    session.add(project)


def go_back(session: Session, storage: Storage, project: Project, entry: dict[str, Any]) -> None:
    """Make the post what ``entry`` says it was, images included. Touches neither stack. The caller commits."""
    _reverse_images(session, storage, project, entry)
    _set_text(session, project, entry)


def _step(session: Session, storage: Storage, project: Project, entry: dict[str, Any]) -> dict[str, Any]:
    """Go back to ``entry`` and return the step that comes back from there (it names the same change)."""
    label, kind = str(entry.get("label", "")), str(entry.get("kind", "edit"))
    now = checkpoint(session, storage, project, label=label, kind=kind, slots=touched(entry))
    go_back(session, storage, project, entry)
    return now


def undo(session: Session, storage: Storage, project: Project) -> None:
    """Take back the last change; ``redo`` makes it again. The caller checked there is one, and commits."""
    entry, *rest = project.revisions
    now = _step(session, storage, project, entry)
    project.revisions, project.undone = rest, [now, *(project.undone or [])][:MAX_REVISIONS]


def redo(session: Session, storage: Storage, project: Project) -> None:
    """Make the last undone change again. The caller checked there is one, and commits."""
    entry, *rest = project.undone
    now = _step(session, storage, project, entry)
    project.revisions, project.undone = [now, *(project.revisions or [])][:MAX_REVISIONS], rest


def restore(session: Session, storage: Storage, project: Project, index: int) -> None:
    """Go straight to an earlier version. Every step in between is reversed in order (so its images are right too), and
    the jump is one change of its own: the versions stay listed, and one Undo comes back from it. The caller commits."""
    steps = list(project.revisions or [])[: index + 1]
    now = checkpoint(
        session, storage, project, label=f"Before restoring: {steps[-1].get('label', '')}", kind="restore", slots=_union(steps)
    )
    for step in steps:
        _reverse_images(session, storage, project, step)
    _set_text(session, project, steps[-1])
    project.revisions, project.undone = [now, *(project.revisions or [])][:MAX_REVISIONS], []


def prune(storage: Storage, project: Project) -> None:
    """Delete the state files no step on either stack uses any more. Call it after the commit."""
    used = {str(e["state"]) for e in [*(project.revisions or []), *(project.undone or [])] if e.get("state")}
    for path in storage.undo_dir(project.id or 0).glob("*.json"):
        if path.name not in used:
            path.unlink(missing_ok=True)


__all__ = ["ALL", "checkpoint", "go_back", "prune", "redo", "reorder_images", "restore", "touched", "undo"]
