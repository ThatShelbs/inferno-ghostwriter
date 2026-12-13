"""Sync from published: bring back the version of a post the author polished on the platform (Medium).

Preview reads the story (its address or what the author pasted), downloads its pictures and says what would change;
nothing is saved. Apply (job ``sync_published``) makes that the post: one undo point in the text history (restoring it
also takes out pictures the sync added and brings back ones it removed), new and earlier pictures as image versions,
captions, and optionally the persona's lessons and the post's stage.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import logging
import secrets
import time
from dataclasses import dataclass, field
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import Response
from PIL import Image
from sqlmodel import Session, select

from inferno_ghostwriter.api.deps import ServicesDep, SessionDep, project_or_404
from inferno_ghostwriter.api.image_room import image_url
from inferno_ghostwriter.api.projects import _check_idle, _check_no_open_test, _store_text, project_images
from inferno_ghostwriter.api.schemas import JobOut, PublishedIn, SyncApplyIn, SyncChangeOut, SyncImageOut, SyncPreviewOut
from inferno_ghostwriter.db import Persona, Project, ProjectImage, utcnow
from inferno_ghostwriter.evolution import change_stage, start_analysis
from inferno_ghostwriter.export.paste import paste_png
from inferno_ghostwriter.images import kinds
from inferno_ghostwriter.jobs import JobContext
from inferno_ghostwriter.published.html_md import PublishedPost, html_to_post
from inferno_ghostwriter.published.reader import PublishedReadError
from inferno_ghostwriter.published.sync import SyncPlan, plan_sync
from inferno_ghostwriter.services import Services
from inferno_ghostwriter.voice.lessons import extract_lessons, record_lessons
from inferno_ghostwriter.writer.revisions import push_revision
from inferno_ghostwriter.writer.schemas import ImageSlot
from inferno_ghostwriter.writer.tweak import finish_text

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["published"])

PREVIEW_TTL = 3600.0
MAX_PREVIEWS = 8
MIN_WORDS = 20
PICTURE_FETCHES = 4


@dataclass
class _Preview:
    project_id: int
    markdown_hash: str
    plan: SyncPlan
    post: PublishedPost
    pictures: dict[int, bytes]
    source: str
    url: str
    created: float = field(default_factory=time.monotonic)


# Previews live in memory only: a lost one (restart, an hour gone) is read again.
_PREVIEWS: dict[str, _Preview] = {}


def _hash(markdown: str) -> str:
    return hashlib.sha256(markdown.encode("utf-8")).hexdigest()


def _keep(preview: _Preview) -> str:
    now = time.monotonic()
    for token in [t for t, p in _PREVIEWS.items() if now - p.created > PREVIEW_TTL or p.project_id == preview.project_id]:
        del _PREVIEWS[token]
    while len(_PREVIEWS) >= MAX_PREVIEWS:
        del _PREVIEWS[min(_PREVIEWS, key=lambda t: _PREVIEWS[t].created)]
    token = secrets.token_urlsafe(16)
    _PREVIEWS[token] = preview
    return token


def _preview_or_409(project_id: int, token: str) -> _Preview:
    preview = _PREVIEWS.get(token)
    if preview is None or preview.project_id != project_id or time.monotonic() - preview.created > PREVIEW_TTL:
        raise HTTPException(409, "That preview has expired. Read the published story again.")
    return preview


async def _download(services: Services, post: PublishedPost) -> dict[int, bytes]:
    limit = asyncio.Semaphore(PICTURE_FETCHES)

    async def one(index: int, src: str) -> tuple[int, bytes | None]:
        async with limit:
            try:
                return index, await services.published.picture(src)
            except PublishedReadError as exc:
                log.info("Could not download published picture %s: %s", src[:120], exc)
                return index, None

    results = await asyncio.gather(*(one(i, img.src) for i, img in enumerate(post.images)))
    return {i: data for i, data in results if data is not None}


def _clean_url(url: str) -> str:
    return url.split("?", 1)[0].split("#", 1)[0].strip()


def _label(image: ProjectImage | None, slot_id: str) -> str:
    if image is None:
        return "New image"
    if slot_id == "hero":
        return "Opening image"
    if slot_id == "meme":
        return "Closing meme"
    return kinds.label(image.kind)


def _preview_out(token: str, project: Project, images: list[ProjectImage], preview: _Preview) -> SyncPreviewOut:
    from inferno_ghostwriter.writer import split_title

    plan = preview.plan
    by_slot = {img.slot_id: img for img in images}
    old_title, old_subtitle = split_title(project.markdown)
    out: list[SyncImageOut] = []
    for act in plan.images:
        image = by_slot.get(act.slot_id)
        published = (
            f"/api/projects/{project.id}/published/preview/{token}/pictures/{act.published}"
            if act.published is not None and act.action in ("replace", "add", "restore") and act.published in preview.pictures
            else None
        )
        out.append(
            SyncImageOut(
                action=act.action,
                slot_id=act.slot_id,
                label=_label(image, act.slot_id),
                current_url=image_url(image) if image is not None else None,
                published_url=published,
                caption=act.caption,
                old_caption=image.caption if image is not None else "",
                note=act.note,
            )
        )
    return SyncPreviewOut(
        token=token,
        source=preview.source,  # type: ignore[arg-type]
        url=preview.url,
        title=plan.title,
        old_title=old_title or project.title,
        subtitle=plan.subtitle,
        old_subtitle=old_subtitle,
        title_changed=plan.title_changed,
        subtitle_changed=plan.subtitle_changed,
        changes=[SyncChangeOut(before=c.before, after=c.after) for c in plan.changes],
        images=out,
        words_before=plan.words_before,
        words_after=plan.words_after,
        changed_share=plan.changed_share,
        warnings=plan.warnings,
        unchanged=plan.unchanged,
        stage=project.stage,
    )


@router.post("/projects/{project_id}/published/preview", response_model=SyncPreviewOut)
async def preview_sync(project_id: int, body: PublishedIn, session: SessionDep, services: ServicesDep) -> SyncPreviewOut:
    """Read the published story and say what syncing would change. Nothing is saved."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post before syncing it.")
    _check_no_open_test(session, project_id)
    _check_idle(services, project_id)
    url = _clean_url(body.url)
    if body.html.strip():
        post, source = html_to_post(body.html), "paste"
    elif url:
        try:
            fetched = await services.published.read(url)
        except PublishedReadError as exc:
            raise HTTPException(422, str(exc)) from exc
        post, source, url = html_to_post(fetched.html, title_hint=fetched.title), fetched.source, _clean_url(fetched.url)
    else:
        raise HTTPException(422, "Paste the story, or give its address.")
    if post.words < MIN_WORDS:
        raise HTTPException(
            422,
            "Couldn't find the story's text in that. Open the story on Medium, select it all (Ctrl+A), copy it and paste it here."
            if source == "paste"
            else "Couldn't find the story's text at that address. Copy the story and paste it instead.",
        )
    pictures = await _download(services, post)
    images = project_images(session, project_id)
    image_dir = services.storage.image_dir(project_id)

    def published_forms(image: ProjectImage) -> list[bytes]:
        # The opener as the Medium copy gave it (padded to 5:2 when it must stay whole).
        if image.slot_id != "hero":
            return []
        padded = paste_png(images, image_dir, "medium", "hero")
        return [padded] if padded else []

    plan = plan_sync(project, images, image_dir, post, pictures, extra_hashes=published_forms)
    preview = _Preview(project_id, _hash(project.markdown), plan, post, pictures, source, url)
    token = _keep(preview)
    return _preview_out(token, project, images, preview)


@router.get("/projects/{project_id}/published/preview/{token}/pictures/{index}")
def preview_picture(project_id: int, token: str, index: int) -> Response:
    data = _preview_or_409(project_id, token).pictures.get(index)
    if data is None:
        raise HTTPException(404, "No such picture.")
    return Response(data, media_type=Image.MIME.get(_format(data), "application/octet-stream"), headers={"Cache-Control": "no-store"})


def _format(data: bytes) -> str:
    try:
        with Image.open(io.BytesIO(data)) as img:
            return img.format or ""
    except Exception:  # noqa: BLE001
        return ""


@router.post("/projects/{project_id}/published/apply", response_model=JobOut, status_code=202)
async def apply_sync(project_id: int, body: SyncApplyIn, session: SessionDep, services: ServicesDep) -> JobOut:
    """Make the published version the post (job ``sync_published``)."""
    project = project_or_404(session, project_id)
    preview = _preview_or_409(project_id, body.token)
    _check_no_open_test(session, project_id)
    _check_idle(services, project_id)
    if _hash(project.markdown) != preview.markdown_hash:
        raise HTTPException(409, "The post changed since the preview. Read the published story again.")
    del _PREVIEWS[body.token]
    job = await services.jobs.start(
        "sync_published",
        lambda ctx: _apply(services, project_id, preview, learn=body.learn, mark_published=body.mark_published, ctx=ctx),
        project_id=project_id,
    )
    return JobOut(**job.model_dump())


def _as_png(data: bytes) -> tuple[bytes, int, int]:
    from inferno_ghostwriter.images.render import upload_to_png

    return upload_to_png(data)


async def _apply(
    services: Services, project_id: int, preview: _Preview, *, learn: bool, mark_published: bool, ctx: JobContext
) -> dict[str, Any]:
    plan = preview.plan
    await ctx.progress(0.1, "Bringing back the published pictures")
    with Session(services.engine) as session:
        project = session.get(Project, project_id)
        if project is None:
            raise ValueError("Post not found.")
        persona = session.get(Persona, project.persona_id)
        if persona is None:
            raise ValueError("The post's persona is gone.")
        rows = {img.slot_id: img for img in session.exec(select(ProjectImage).where(ProjectImage.project_id == project_id))}
        old_markdown = project.markdown

        # One undo point; it also knows the pictures this sync adds and removes.
        push_revision(project, "Before syncing from the published version", "sync")
        plan_dict = dict(project.plan or {})
        slots = list(plan_dict.get("image_slots") or [])
        added: list[str] = []
        removed: list[dict[str, Any]] = []
        for act in plan.images:
            purpose = act.alt or "A picture added on the platform"
            if act.action == "add" and act.slot_id:
                slots.append(ImageSlot(slot_id=act.slot_id, kind="illustration", section_index=0, purpose=purpose, brief="").model_dump())
                row = ProjectImage(project_id=project_id, slot_id=act.slot_id, kind="illustration", purpose=purpose)
                session.add(row)
                rows[act.slot_id] = row
                added.append(act.slot_id)
            elif act.action == "remove" and act.slot_id in rows:
                row = rows.pop(act.slot_id)
                slot = next((s for s in slots if s.get("slot_id") == act.slot_id), None)
                removed.append({"row": row.model_dump(exclude={"project_id"}), "slot": slot})
                slots = [s for s in slots if s.get("slot_id") != act.slot_id]
                for other in rows.values():
                    if other.builds_on == act.slot_id:
                        other.builds_on = ""
                        session.add(other)
                session.delete(row)
        if project.revisions:
            extra: dict[str, Any] = {}
            if added:
                extra["added_slots"] = added
            if removed:
                extra["removed_images"] = removed
            project.revisions = [{**project.revisions[0], **extra}, *project.revisions[1:]]
        plan_dict["image_slots"] = slots
        project.plan = plan_dict
        session.flush()
        ids = {slot: row.id for slot, row in rows.items() if row.id is not None}

        project.title, project.subtitle = plan.title, plan.subtitle
        if preview.url:
            project.published_url = preview.url
        project.published_synced_at = utcnow()
        if learn and persona is not None:
            record_lessons(persona, extract_lessons(old_markdown, plan.markdown))
            session.add(persona)
        due = change_stage(session, project, stage="published", outcome=None) if mark_published and project.stage != "published" else []
        _store_text(session, project, finish_text(plan.markdown, project.plan))
        title = project.title
        session.refresh(persona)
        session.expunge(persona)  # used below for upload credits, after this session closes

    # Pictures: earlier versions back on show, new ones as the author's own (each a version the card can undo).
    to_describe: list[int] = []
    changed = 0
    for act in plan.images:
        image_id = ids.get(act.slot_id)
        if image_id is None:
            continue
        if act.action == "restore" and act.version is not None:
            try:
                services.images.revert(image_id, act.version)
                changed += 1
            except (IndexError, KeyError):
                log.info("Version %s of %s is gone", act.version, act.slot_id)
        elif act.action in ("replace", "add") and act.published is not None and act.published in preview.pictures:
            try:
                png, width, height = _as_png(preview.pictures[act.published])
            except Exception as exc:  # noqa: BLE001 - one unreadable picture never fails the sync
                log.info("Published picture %s is unreadable: %s", act.published, exc)
                continue
            services.images.save_upload(image_id, png, width, height, persona)
            changed += 1
            if not act.alt:
                to_describe.append(image_id)
        if act.caption is not None or (act.alt and act.action in ("replace", "add")):
            with Session(services.engine) as session:
                saved = session.get(ProjectImage, image_id)
                if saved is not None:
                    if act.caption is not None:
                        saved.caption = act.caption
                    if act.alt and act.action in ("replace", "add"):
                        saved.alt = act.alt[:300]
                    session.add(saved)
                    session.commit()
    for i, image_id in enumerate(to_describe):
        await ctx.progress(0.5 + 0.4 * i / max(len(to_describe), 1), "Reading the new pictures")
        await services.images.describe_upload(image_id, title=title, usage=ctx.add_usage)

    analyses: list[str] = []
    for kind in due:
        try:
            await start_analysis(services, project_id, kind)
            analyses.append(kind)
        except Exception as exc:  # noqa: BLE001 - the sync itself is done
            log.info("Could not start the %s analysis: %s", kind, exc)
    await ctx.progress(1.0, "Synced")
    return {
        "project_id": project_id,
        "text_changes": len(plan.changes),
        "images_changed": changed,
        "images_added": len(added),
        "images_removed": len(removed),
        "analyses": analyses,
        "undo": "revision",
    }
