"""Projects (one per post), their images, and exports."""

from __future__ import annotations

import logging
from dataclasses import asdict
from typing import Annotated, Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, Response
from sqlmodel import Session, col, select

from inferno_ghostwriter.abtest.service import ABTestError, current_test, delete_project_data, start_ab_test
from inferno_ghostwriter.api.deps import ServicesDep, SessionDep, image_or_404, persona_or_404, project_or_404
from inferno_ghostwriter.api.evolution import evolution_out
from inferno_ghostwriter.api.image_room import image_formats, image_out, image_url, room_info, slot_formats
from inferno_ghostwriter.api.schemas import (
    ABTestSummary,
    AddImageIn,
    BuildsOnIn,
    ChartDataIn,
    CopyHtmlOut,
    ExperimentIn,
    GenerateIn,
    ImageEditIn,
    ImageFormatOut,
    ImageJobOut,
    ImageOut,
    ImagePrioritiesIn,
    ImagePrioritiesOut,
    ImageSourceIn,
    ImageSourceOut,
    ImageUpdate,
    InterviewAnswer,
    InterviewIn,
    JobOut,
    LinkedInPostOut,
    MoveImageIn,
    OpeningCatalogOut,
    OpeningStyleOut,
    PasteImageOut,
    PickIn,
    PriorityTagOut,
    ProjectCreate,
    ProjectCreated,
    ProjectOut,
    ProjectSummary,
    ProjectUpdate,
    RedrawAllIn,
    RedrawIn,
    ReferenceHistoryOut,
    ReferenceOut,
    RemixDimensionOut,
    RemixOptionOut,
    RevertIn,
    RevisionOut,
    RewriteIn,
    SourceIn,
    TweakIn,
    WordsIn,
)
from inferno_ghostwriter.api.series import hidden_from_posts, series_link, series_links
from inferno_ghostwriter.authenticity import analyze, author_profile
from inferno_ghostwriter.config import ImageMedium, ImageRoute
from inferno_ghostwriter.db import Idea, Persona, PersonaEvolution, Project, ProjectImage, ProjectReference, Sample, utcnow
from inferno_ghostwriter.evolution import change_stage, edit_rate, start_analysis
from inferno_ghostwriter.experiments.models import Experiment, Scenario, default_scenarios
from inferno_ghostwriter.experiments.service import rerun as rerun_experiment
from inferno_ghostwriter.export import (
    MEDIA_TYPES,
    PLATFORMS,
    DocumentFormat,
    Platform,
    build_bundle,
    build_document,
    copy_html,
    linkedin_post,
    missing_alt,
)
from inferno_ghostwriter.export.paste import paste_png, paste_steps
from inferno_ghostwriter.images import PLACEHOLDER_RE, ImageProviderError, houserules, kinds, paint_rules, priorities, raster
from inferno_ghostwriter.images import aspect as shapes
from inferno_ghostwriter.images import remix as remixing
from inferno_ghostwriter.images.body import way_to_draw
from inferno_ghostwriter.images.memes import get_format
from inferno_ghostwriter.images.opening.styles import STYLES, suggested_by_type
from inferno_ghostwriter.images.render import looks_like_svg, sanitize_svg, upload_to_png
from inferno_ghostwriter.images.schedule import ImageJob, draw_images, stage_events
from inferno_ghostwriter.images.service import EDITED_SOURCE, draw_failed, judged, source_of
from inferno_ghostwriter.jobs import JobContext
from inferno_ghostwriter.llm import LLMError
from inferno_ghostwriter.llm.router import can_paint, image_model, paint_paused
from inferno_ghostwriter.series.service import renumber
from inferno_ghostwriter.services import Services
from inferno_ghostwriter.sources.service import normalize_sources
from inferno_ghostwriter.sources.types import SourceError
from inferno_ghostwriter.voice import current_voice_profile
from inferno_ghostwriter.voice.lessons import extract_lessons, record_lessons
from inferno_ghostwriter.writer import (
    TEXT_JOBS,
    Dials,
    WriterError,
    finish_text,
    humanize_sweep,
    merge_titles,
    push_revision,
    regenerate_titles,
    resolve,
    rewrite_passage,
    set_title,
    split_title,
    tweak_post,
    word_count,
)
from inferno_ghostwriter.writer.add_image import add_image_at, move_placeholder, remove_placeholder
from inferno_ghostwriter.writer.chart_data import NEEDS_CODE_SETTING, switch_charts, undo_switch
from inferno_ghostwriter.writer.image_text import (
    ImageSnapshot,
    describe_image,
    failed_sync_result,
    shows_something_else,
    snapshot,
    sync_text_to_images,
)
from inferno_ghostwriter.writer.interview import plan_interview
from inferno_ghostwriter.writer.pipeline import measure
from inferno_ghostwriter.writer.references import in_post, project_references
from inferno_ghostwriter.writer.social import write_linkedin_post
from inferno_ghostwriter.writer.tweak import locate

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

MAX_IMAGE_BYTES = 15 * 1024 * 1024


# -- helpers ---------------------------------------------------------------------------


def reference_out(row: ProjectReference, markdown: str) -> ReferenceOut:
    assert row.id is not None
    history = [
        ReferenceHistoryOut(
            index=i,
            kind=str(entry.get("kind", "")),
            url=str(entry.get("url", "")),
            title=str(entry.get("title", "")),
            speaker=str(entry.get("speaker", "")),
            created_at=str(entry.get("created_at", "")),
        )
        for i, entry in enumerate(row.history or [])
    ]
    return ReferenceOut(
        **row.model_dump(exclude={"project_id", "anchor", "query", "original", "inserted", "tried_urls", "history", "created_at"}),
        in_post=in_post(row, markdown),
        history=history,
    )


def project_images(session: Session, project_id: int) -> list[ProjectImage]:
    return list(session.exec(select(ProjectImage).where(ProjectImage.project_id == project_id).order_by(col(ProjectImage.position))))


def project_out(session: Session, project: Project, services: Services) -> ProjectOut:
    assert project.id is not None
    persona = session.get(Persona, project.persona_id)
    profile = current_voice_profile(session, project.persona_id) if persona else None
    resolved = (
        resolve(
            Dials(**(project.dials or {})),
            persona,
            project.prompt,
            default_revisions=services.settings.revision_passes,
            words_per_image=(profile.baseline_stylometrics or {}).get("words_per_image") if profile else None,
            code_runs=services.settings.allow_code_execution,
        ).model_dump()
        if persona
        else {}
    )
    # Only text jobs: an image redraw is followed by its own card, not the whole page.
    active = services.jobs.active_for(project_id=project.id, kinds=TEXT_JOBS)
    revisions = [
        RevisionOut(
            index=i,
            label=str(entry.get("label", "")),
            kind=str(entry.get("kind", "edit")),
            created_at=str(entry.get("created_at", "")),
            word_count=word_count(str(entry.get("markdown", ""))),
        )
        for i, entry in enumerate(project.revisions or [])
    ]
    test = current_test(session, project.id)
    evolutions = session.exec(
        select(PersonaEvolution).where(PersonaEvolution.project_id == project.id).order_by(col(PersonaEvolution.created_at))
    ).all()
    return ProjectOut(
        **project.model_dump(exclude={"revisions", "baseline_markdown", "baseline_title", "ab_test_id", "variant"}),
        ab_test=ABTestSummary(id=test.id, status=test.status, error=test.error) if test is not None and test.id is not None else None,
        series=series_link(session, project),
        has_baseline=bool(project.baseline_markdown),
        edit_rate=edit_rate(project.baseline_markdown, project.markdown) if project.baseline_markdown else None,
        evolutions=[evolution_out(e) for e in evolutions],
        revisions=revisions,
        resolved_dials=resolved,
        images=[image_out(i, project.markdown) for i in project_images(session, project.id)],
        references=[reference_out(r, project.markdown) for r in project_references(session, project.id)],
        active_job_id=active[0].id if active else None,
        active_job_kind=active[0].kind if active else None,
    )


def _check_idle(services: Services, project_id: int) -> None:
    if services.jobs.active_for(project_id=project_id, kinds=TEXT_JOBS):
        raise HTTPException(409, "Claude is still working on this post. Wait for it to finish.")


def _new_experiment(spec: ExperimentIn) -> Experiment:
    """The experiment a new post starts with: the author's prompt and scenarios (the six defaults when none are given)."""
    scenarios = [Scenario(**s.model_dump()) for s in spec.scenarios] if spec.scenarios is not None else default_scenarios()
    ids = [s.id for s in scenarios]
    if not scenarios or len(set(ids)) != len(ids):
        raise HTTPException(422, "An experiment needs at least one scenario, and each needs its own id.")
    return Experiment(prompt=spec.prompt.strip(), model=spec.model, scenarios=scenarios, run_code=spec.run_code)


def _check_no_open_test(session: Session, project_id: int) -> None:
    """While an A/B test is open the post is not refined: the author picks a winner (or discards the test) first."""
    test = current_test(session, project_id)
    if test is not None and test.status != "decided":
        raise HTTPException(409, "This post has an A/B test in progress. Pick a winner or discard the test first.")


def _writable_persona(session: Session, persona_id: int) -> Persona:
    persona = persona_or_404(session, persona_id)
    if current_voice_profile(session, persona_id) is None:
        raise HTTPException(422, f"Persona '{persona.name}' has no voice profile yet. Generate it first.")
    return persona


async def start_generation(services: Services, project_id: int) -> str:
    active = services.jobs.active_for(project_id=project_id, kinds=TEXT_JOBS)
    if active and active[0].kind == "generate_post":
        return active[0].id
    if active:
        raise HTTPException(409, "Claude is still applying your feedback. Wait for it to finish.")
    job = await services.jobs.start("generate_post", services.write_post_job(project_id), project_id=project_id)
    return job.id


def _save_sources(services: Services, project: Project, specs: list[SourceIn]) -> None:
    """Keep the sources the author sent (what was already read from an unchanged one is kept too)."""
    assert project.id is not None
    try:
        project.sources = normalize_sources(
            [s.model_dump() for s in specs], project.sources or [], storage=services.storage, project_id=project.id
        )
    except SourceError as exc:
        raise HTTPException(422, str(exc)) from exc


async def start_interview(services: Services, project_id: int) -> str:
    """Ask the interview questions for this post (the optional step before writing)."""
    active = services.jobs.active_for(project_id=project_id, kinds=TEXT_JOBS)
    if active and active[0].kind == "interview":
        return active[0].id
    if active:
        raise HTTPException(409, "Claude is still working on this post. Wait for it to finish.")
    job = await services.jobs.start(
        "interview",
        lambda ctx: _interview_job(services, project_id, ctx),
        project_id=project_id,
    )
    return job.id


async def _interview_job(services: Services, project_id: int, ctx: JobContext) -> dict[str, Any]:
    await ctx.progress(0.1, "Thinking of a few questions for you")
    interview = await plan_interview(llm=services.llm, settings=services.settings, engine=services.engine, project_id=project_id)
    await ctx.progress(1.0, "Your questions are ready")
    return {"project_id": project_id, "questions": len(interview)}


def _save_interview(project: Project, answers: list[InterviewAnswer]) -> None:
    project.interview = [{"question": a.question.strip(), "answer": a.answer.strip()} for a in answers if a.question.strip()]


# -- projects ---------------------------------------------------------------------------


@router.get("/projects", response_model=list[ProjectSummary])
def list_projects(session: SessionDep) -> list[ProjectSummary]:
    # The two hidden posts of an A/B test are not posts of their own.
    projects = session.exec(select(Project).where(col(Project.variant).is_(None)).order_by(col(Project.updated_at).desc())).all()
    names = {p.id: p.name for p in session.exec(select(Persona))}
    links = series_links(session)
    out = []
    for project in projects:
        assert project.id is not None
        # A planned series part is not a post yet: it lives on its series page until it is written.
        if hidden_from_posts(project):
            continue
        hero = session.exec(select(ProjectImage).where(ProjectImage.project_id == project.id, ProjectImage.slot_id == "hero")).first()
        out.append(
            ProjectSummary(
                **project.model_dump(
                    include={"id", "persona_id", "title", "prompt", "status", "stage", "outcome", "idea_id", "created_at", "updated_at"}
                ),
                persona_name=names.get(project.persona_id, ""),
                thumbnail_url=image_url(hero) if hero else None,
                ab_status=test.status if (test := current_test(session, project.id)) else None,
                series=links.get(project.id),
            )
        )
    return out


@router.post("/projects", response_model=ProjectCreated, status_code=201)
async def create_project(body: ProjectCreate, session: SessionDep, services: ServicesDep) -> ProjectCreated:
    if body.persona_id is not None:
        persona = persona_or_404(session, body.persona_id)
    else:
        active = session.exec(select(Persona).where(Persona.is_active == True)).first()  # noqa: E712
        if active is None:
            raise HTTPException(422, "Create a persona and turn it on first.")
        persona = active
    assert persona.id is not None
    if body.generate and current_voice_profile(session, persona.id) is None:
        raise HTTPException(422, f"Persona '{persona.name}' has no voice profile yet. Generate it first.")
    idea = session.get(Idea, body.idea_id) if body.idea_id is not None else None
    if body.idea_id is not None and idea is None:
        raise HTTPException(404, "That idea no longer exists.")
    if body.experiment is not None and body.mode == "ab":
        raise HTTPException(422, "A library experiment cannot also be an A/B test.")
    project = Project(
        persona_id=persona.id,
        experiment=_new_experiment(body.experiment).model_dump() if body.experiment is not None else None,
        prompt=body.prompt.strip(),
        dials=body.dials.model_dump(exclude_none=True),
        title=(idea.title if idea else body.prompt.strip().splitlines()[0])[:80],
        brand_kit=body.brand_kit.model_dump() if body.brand_kit else {},
        idea_id=body.idea_id,
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    assert project.id is not None
    if body.sources:
        # Saved once the post has an id: a screenshot moves into the post's own folder.
        try:
            _save_sources(services, project, body.sources)
        except HTTPException:
            session.delete(project)
            session.commit()
            raise
        session.add(project)
        session.commit()
    if idea is not None:
        idea.state = "used"
        idea.project_id = project.id
        session.add(idea)
        session.commit()
    job_id: str | None = None
    if body.generate and body.interview and body.mode != "ab":
        # Interview first: the post is written when the author answers (or skips) the questions.
        job_id = await start_interview(services, project.id)
    elif body.generate and body.mode == "ab":
        try:
            job_id = (await start_ab_test(services, project.id)).id
        except ABTestError as exc:
            raise HTTPException(409, str(exc)) from exc
    elif body.generate:
        job_id = await start_generation(services, project.id)
    session.refresh(project)
    return ProjectCreated(project=project_out(session, project, services), job_id=job_id)


@router.get("/projects/{project_id}", response_model=ProjectOut)
def get_project(project_id: int, session: SessionDep, services: ServicesDep) -> ProjectOut:
    return project_out(session, project_or_404(session, project_id), services)


@router.patch("/projects/{project_id}", response_model=ProjectOut)
async def update_project(project_id: int, body: ProjectUpdate, session: SessionDep, services: ServicesDep) -> ProjectOut:
    project = project_or_404(session, project_id)
    if body.markdown is not None and body.markdown != project.markdown:
        push_revision(project, "Before your edit", "edit")
        persona = session.get(Persona, project.persona_id)
        if persona is not None and body.learn:
            record_lessons(persona, extract_lessons(project.markdown, body.markdown))
            session.add(persona)
        project.markdown = body.markdown
    if body.title is not None and body.title.strip():
        project.title = body.title.strip()
        project.markdown = set_title(project.markdown, project.title) if project.markdown else project.markdown
    if body.pinned_titles is not None:
        project.pinned_titles = merge_titles(body.pinned_titles)
    if body.brand_kit is not None:
        project.brand_kit = body.brand_kit.model_dump()
    if body.prompt is not None:
        project.prompt = body.prompt.strip()
    if body.dials is not None:
        project.dials = body.dials.model_dump(exclude_none=True)
    if body.persona_id is not None and body.persona_id != project.persona_id:
        _writable_persona(session, body.persona_id)
        project.persona_id = body.persona_id
    due = change_stage(session, project, stage=body.stage, outcome=body.outcome) if body.stage or body.outcome else []
    project.updated_at = utcnow()
    session.add(project)
    session.commit()
    # Publishing compares the post with what was generated; a hit is read for its secret sauce.
    for kind in due:
        await start_analysis(services, project_id, kind)
    session.refresh(project)
    return project_out(session, project, services)


@router.delete("/projects/{project_id}", status_code=204)
def delete_project(project_id: int, session: SessionDep, services: ServicesDep) -> None:
    project = project_or_404(session, project_id)
    series_id = project.series_id
    delete_project_data(session, services.storage, project_id)
    # The idea it was written from goes back to the saved list.
    for idea in session.exec(select(Idea).where(Idea.project_id == project_id)):
        idea.state, idea.project_id = "saved", None
        session.add(idea)
    session.commit()
    if series_id is not None:
        renumber(session, series_id)


@router.post("/projects/{project_id}/generate", response_model=JobOut, status_code=202)
async def generate(project_id: int, session: SessionDep, services: ServicesDep, body: GenerateIn | None = None) -> JobOut:
    """Write the whole post again; with a body, first apply a new brief, dials or persona."""
    project = project_or_404(session, project_id)
    _check_no_open_test(session, project_id)
    body = body or GenerateIn()
    persona_id = body.persona_id if body.persona_id is not None else project.persona_id
    _writable_persona(session, persona_id)
    changes = (body.persona_id, body.prompt, body.dials, body.interview, body.sources)
    if any(change is not None for change in changes):
        _check_idle(services, project_id)
        project.persona_id = persona_id
        if body.prompt is not None:
            project.prompt = body.prompt.strip()
        if body.dials is not None:
            project.dials = body.dials.model_dump(exclude_none=True)
        if body.interview is not None:
            _save_interview(project, body.interview)
        if body.sources is not None:
            _save_sources(services, project, body.sources)
        project.updated_at = utcnow()
        session.add(project)
        session.commit()
    job_id = await start_generation(services, project_id)
    return JobOut(**services.jobs.get(job_id).model_dump())


@router.post("/projects/{project_id}/interview", response_model=JobOut, status_code=202)
async def interview(project_id: int, session: SessionDep, services: ServicesDep) -> JobOut:
    """Ask 3-5 new interview questions for this post (replacing any earlier ones)."""
    project_or_404(session, project_id)
    _check_no_open_test(session, project_id)
    job_id = await start_interview(services, project_id)
    return JobOut(**services.jobs.get(job_id).model_dump())


@router.put("/projects/{project_id}/interview", response_model=ProjectOut)
def save_interview(project_id: int, body: InterviewIn, session: SessionDep, services: ServicesDep) -> ProjectOut:
    """Save the author's answers without writing the post yet."""
    project = project_or_404(session, project_id)
    _save_interview(project, body.answers)
    project.updated_at = utcnow()
    session.add(project)
    session.commit()
    session.refresh(project)
    return project_out(session, project, services)


@router.post("/projects/{project_id}/tweak", response_model=JobOut, status_code=202)
async def tweak(project_id: int, body: TweakIn, session: SessionDep, services: ServicesDep) -> JobOut:
    """Apply the author's feedback with surgical edits, keeping the rest of the text and the images."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post before tweaking it.")
    _check_no_open_test(session, project_id)
    _writable_persona(session, project.persona_id)
    _check_idle(services, project_id)
    job = await services.jobs.start(
        "tweak_post",
        lambda ctx: tweak_post(
            engine=services.engine,
            llm=services.llm,
            settings=services.settings,
            images=services.images,
            project_id=project_id,
            feedback=body.feedback,
            ctx=ctx,
        ),
        project_id=project_id,
    )
    return JobOut(**job.model_dump())


@router.post("/projects/{project_id}/humanize", response_model=JobOut, status_code=202)
async def humanize_all(project_id: int, session: SessionDep, services: ServicesDep) -> JobOut:
    """Humanize every flagged passage at once: each rewrite is checked on a copy, and only what reads better is saved."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post before humanizing it.")
    _check_no_open_test(session, project_id)
    _writable_persona(session, project.persona_id)
    _check_idle(services, project_id)
    job = await services.jobs.start(
        "humanize_post",
        lambda ctx: humanize_sweep(engine=services.engine, llm=services.llm, settings=services.settings, project_id=project_id, ctx=ctx),
        project_id=project_id,
    )
    return JobOut(**job.model_dump())


def _drop_added_image(session: Session, services: Services, project: Project, slot_id: str) -> None:
    """Remove an image the author added from a highlight: its row, files and plan slot. The caller commits."""
    folder = services.storage.image_dir(project.id)  # type: ignore[arg-type]
    for image in session.exec(select(ProjectImage).where(ProjectImage.project_id == project.id, ProjectImage.slot_id == slot_id)):
        names = {image.file_name, *(entry.get("file_name") for entry in image.history)} - {None}
        for name in names:
            (folder / str(name)).unlink(missing_ok=True)
        session.delete(image)
    plan = dict(project.plan or {})
    plan["image_slots"] = [slot for slot in plan.get("image_slots", []) if slot.get("slot_id") != slot_id]
    project.plan = plan


def _bring_back_image(session: Session, project: Project, removed: dict[str, Any]) -> None:
    """Put back an image the author removed (its row as it was and its plan slot). The caller commits."""
    row, slot = dict(removed.get("row") or {}), removed.get("slot")
    slot_id = str(row.get("slot_id") or "")
    if not slot_id:
        return
    taken = session.exec(select(ProjectImage).where(ProjectImage.project_id == project.id, ProjectImage.slot_id == slot_id)).first()
    if taken is None:
        row.pop("id", None)
        session.add(ProjectImage.model_validate({**row, "project_id": project.id}))
    plan = dict(project.plan or {})
    slots = list(plan.get("image_slots") or [])
    if isinstance(slot, dict) and not any(s.get("slot_id") == slot_id for s in slots):
        plan["image_slots"] = [*slots, slot]
        project.plan = plan


def _reorder_images(session: Session, project: Project) -> None:
    """Number the post's images in the order their placeholders appear in the text. The caller commits."""
    order = {slot: i for i, slot in enumerate(PLACEHOLDER_RE.findall(project.markdown or ""))}
    for row in session.exec(select(ProjectImage).where(ProjectImage.project_id == project.id)):
        position = order.get(row.slot_id, len(order) + row.position)
        if row.position != position:
            row.position = position
            session.add(row)


@router.post("/projects/{project_id}/revisions/{index}/restore", response_model=ProjectOut)
def restore_revision(project_id: int, index: int, session: SessionDep, services: ServicesDep) -> ProjectOut:
    """Bring back an earlier text version; the current text becomes a version too, so this can be undone."""
    project = project_or_404(session, project_id)
    revisions = list(project.revisions or [])
    if not 0 <= index < len(revisions):
        raise HTTPException(404, "No such version.")
    _check_idle(services, project_id)
    # A chart switch's text version also holds the chart's earlier picture and kind: restoring it (or an older version)
    # brings those back too, newest first so the oldest restored state wins.
    for undone in revisions[: index + 1]:
        undo_switch(session, project, undone)
    entry = revisions.pop(index)
    project.revisions = revisions
    for added in [entry["added_slot"]] if entry.get("added_slot") else entry.get("added_slots") or []:
        # The text from before an image was added: the image goes too, or its placeholder would come straight back.
        _drop_added_image(session, services, project, str(added))
    for removed in [entry.get("removed_image"), *(entry.get("removed_images") or [])]:
        if isinstance(removed, dict):
            # The text from before an image was removed: the image comes back with it (its files were kept).
            _bring_back_image(session, project, removed)
    push_revision(project, f"Before restoring: {entry.get('label', '')}", "restore")
    project.markdown = finish_text(str(entry.get("markdown", "")), project.plan)
    _reorder_images(session, project)
    title, subtitle = split_title(project.markdown)
    project.title = title or str(entry.get("title", "")) or project.title
    project.subtitle = subtitle or str(entry.get("subtitle", "")) or project.subtitle
    voice_profile = current_voice_profile(session, project.persona_id)
    if voice_profile is not None:
        project.fidelity = measure(project.markdown, voice_profile.baseline_stylometrics)
    project.updated_at = utcnow()
    session.add(project)
    session.commit()
    session.refresh(project)
    return project_out(session, project, services)


@router.post("/projects/{project_id}/rewrite", response_model=ProjectOut)
async def rewrite(project_id: int, body: RewriteIn, session: SessionDep, services: ServicesDep) -> ProjectOut:
    project_or_404(session, project_id)
    _check_no_open_test(session, project_id)
    _check_idle(services, project_id)
    try:
        await rewrite_passage(
            llm=services.llm,
            settings=services.settings,
            engine=services.engine,
            project_id=project_id,
            selection=body.selection,
            instruction=body.instruction,
            action=body.action,
        )
    except (WriterError, LLMError) as exc:
        raise HTTPException(422, str(exc)) from exc
    session.expire_all()
    return project_out(session, project_or_404(session, project_id), services)


@router.post("/projects/{project_id}/titles", response_model=ProjectOut)
async def new_title_options(project_id: int, session: SessionDep, services: ServicesDep) -> ProjectOut:
    """Have Claude replace the title options; the current and pinned titles are kept."""
    project_or_404(session, project_id)
    try:
        await regenerate_titles(llm=services.llm, settings=services.settings, engine=services.engine, project_id=project_id)
    except (WriterError, LLMError) as exc:
        raise HTTPException(422, str(exc)) from exc
    session.expire_all()
    return project_out(session, project_or_404(session, project_id), services)


@router.post("/projects/{project_id}/authenticity", response_model=ProjectOut)
async def check_authenticity(project_id: int, session: SessionDep, services: ServicesDep) -> ProjectOut:
    """Re-run the AI-generation detection report on the current text (e.g. after editing)."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post first.")
    voice_profile = current_voice_profile(session, project.persona_id)
    samples = list(session.exec(select(Sample).where(Sample.persona_id == project.persona_id)))
    project.authenticity = await analyze(
        llm=services.llm,
        settings=services.settings,
        markdown=project.markdown,
        voice_profile=voice_profile.markdown if voice_profile else "",
        profile=author_profile(samples, voice_profile.baseline_stylometrics if voice_profile else None),
        use_judge=services.settings.ai_detection,
    )
    session.add(project)
    session.commit()
    session.refresh(project)
    return project_out(session, project, services)


# -- images ------------------------------------------------------------------------------


def _image_file(services: Services, image: ProjectImage, file_name: str | None) -> FileResponse:
    if not file_name:
        raise HTTPException(404, "Image has no file yet.")
    path = services.storage.image_dir(image.project_id) / file_name
    if not path.is_file():
        raise HTTPException(404, "Image file is missing.")
    return FileResponse(path, media_type="image/png", headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/images/{image_id}/file")
def image_file(image_id: int, session: SessionDep, services: ServicesDep) -> FileResponse:
    image = image_or_404(session, image_id)
    return _image_file(services, image, image.file_name)


@router.get("/images/{image_id}/history/{index}/file")
def image_history_file(image_id: int, index: int, session: SessionDep, services: ServicesDep) -> FileResponse:
    image = image_or_404(session, image_id)
    if not 0 <= index < len(image.history):
        raise HTTPException(404, "No such version.")
    return _image_file(services, image, image.history[index].get("file_name"))


@router.patch("/images/{image_id}", response_model=ImageOut)
def update_image(image_id: int, body: ImageUpdate, session: SessionDep) -> ImageOut:
    image = image_or_404(session, image_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(image, key, value)
    session.add(image)
    session.commit()
    session.refresh(image)
    return image_out(image)


# Why the text was not checked after an image changed: another job is rewriting the post right now.
TEXT_BUSY = "The text around the image was not checked, because the post is being rewritten right now."


async def _sync_text(services: Services, project_id: int, changes: list[tuple[str, str, str]], ctx) -> dict:  # type: ignore[no-untyped-def]
    """After images change, fix the sentences that described the old ones. Never fails the image change."""
    if not changes:
        return {"text_edits": 0, "text_summary": ""}
    if services.jobs.active_for(project_id=project_id, kinds=TEXT_JOBS):
        return {"text_edits": 0, "text_summary": "", "text_skipped": TEXT_BUSY}
    try:
        await ctx.progress(0.85, "Updating the text around the image")
        return await sync_text_to_images(
            engine=services.engine,
            llm=services.llm,
            settings=services.settings,
            project_id=project_id,
            changes=changes,
            usage=ctx.add_usage,
        )
    except Exception as exc:  # noqa: BLE001 - the redraw already succeeded; a failed text check must not fail it
        return failed_sync_result(exc)


async def _image_job(
    services: Services,
    session: Session,
    image_id: int,
    *,
    rethink: bool = False,
    instruction: str = "",
    concept: int | None = None,
    format: str | None = None,
    note: str = "",
    tweaks: dict[str, str] | None = None,
    improve: bool = True,
    model: ImageRoute = "auto",
    medium: ImageMedium = "auto",
    pitch: bool = False,
    concept_edit: dict[str, Any] | None = None,
    remix: bool = True,
) -> JobOut:
    image = image_or_404(session, image_id)
    await _require_model(services, model, medium)
    project = project_or_404(session, image.project_id)
    # Detached copies: the job outlives this request's database session.
    persona = Persona.model_validate(persona_or_404(session, project.persona_id).model_dump())
    brand_kit = dict(project.brand_kit or {})
    voice_profile = current_voice_profile(session, project.persona_id)
    markdown, title, voice = project.markdown, project.title, voice_profile.markdown if voice_profile else ""
    before = snapshot(image)
    if instruction:
        step = "Editing image"
    elif concept is not None:
        step = "Drawing that idea"
    elif pitch or (rethink and note):
        step = "Pitching new ideas"
    elif rethink:
        step = "Drawing the next idea"
    else:
        step = "Redrawing image"

    async def run(ctx):  # type: ignore[no-untyped-def]
        await ctx.progress(0.1, step)
        with image_model(model, medium):
            result = await services.images.create(
                image_id,
                persona=persona,
                title=title,
                markdown=markdown,
                voice_profile=voice,
                redraw=True,
                rethink=rethink,
                brand_kit=brand_kit,
                instruction=instruction,
                concept=concept,
                format=format,
                note=note,
                tweaks=tweaks,
                improve=improve,
                remix=remix,
                pitch=pitch,
                concept_edit=concept_edit,
                usage=ctx.add_usage,
                # Each room stage ("Judging") moves the card's bar between the first step and the text check.
                progress=lambda message, fraction: ctx.progress(0.1 + 0.7 * fraction, message),
            )
        if draw_failed(result):
            raise ImageProviderError(result.error or "Image generation failed.")
        # The text around the image is checked only when what the image is changed (another idea, format or words),
        # or an edit changed its caption: a plain redraw of the same idea rewords its alt text, which the post never quotes.
        changed = format is not None or shows_something_else(before, result, caption_counts=bool(instruction))
        synced = await _sync_text(services, image.project_id, [_change(before, result)] if changed else [], ctx)
        return {
            "image_id": image_id,
            # Images that extend this one were drawn from its old version; the card offers to match them.
            "dependents": dependent_slots(services, image.project_id, image.slot_id),
            **synced,
        }

    job = await services.jobs.start("edit_image" if instruction else "redraw_image", run, project_id=project.id, image_ids=[image_id])
    return JobOut(**job.model_dump())


@router.post("/images/{image_id}/redraw", response_model=JobOut, status_code=202)
async def redraw_image(image_id: int, body: RedrawIn, session: SessionDep, services: ServicesDep) -> JobOut:
    """Make a new version of one image (redesign it with ``rethink``).

    Every image has the same tools: ``concept`` draws one of its stored ideas, ``format`` pitches again in a meme
    format, an opening style or another way to draw it (the whole meme bank is open to the opening image), and
    ``note`` steers the redraw in the author's words."""
    image = image_or_404(session, image_id)
    _check_slot_inputs(image, tweaks=body.tweaks, format=body.format, concept=body.concept, pitch_hook=body.pitch_hook)
    if len(body.compare) >= 2:
        return await _compare_job(services, session, image_id, body)
    await _require_painter(services, body.format, body.model, body.medium)
    await _require_model(services, body.model, body.medium)
    _require_paintable(image, body.medium, concept=body.concept, format=body.format, fresh=body.rethink or body.pitch)
    _set_rules(session, image, freeform=body.freeform, palette=body.palette)
    if body.aspect is not None and body.aspect != image.aspect:
        if body.aspect and (not shapes.accepts(image.kind, bool(image.freeform)) or image.provider == "upload"):
            raise HTTPException(422, "This image keeps its own shape.")
        image.aspect = body.aspect
        session.add(image)
        session.commit()
    return await _image_job(
        services,
        session,
        image_id,
        rethink=body.rethink,
        concept=body.concept,
        format=body.format,
        note=body.note,
        tweaks=body.tweaks,
        improve=body.improve,
        model=body.model,
        medium=body.medium,
        pitch=body.pitch,
        concept_edit=body.concept_edit.model_dump() if body.concept_edit and body.concept is not None else None,
    )


async def _compare_job(services: Services, session: Session, image_id: int, body: RedrawIn) -> JobOut:
    """Draw the same idea once per model the author ticked; the results are offered side by side as finalists."""
    image = image_or_404(session, image_id)
    choices: list[tuple[ImageRoute, ImageMedium]] = list(dict.fromkeys((c.model, c.medium) for c in body.compare))
    if len(choices) < 2:
        raise HTTPException(422, "Pick at least two different models to compare.")
    for model, medium in choices:
        await _require_model(services, model, medium)
        _require_paintable(image, medium, concept=body.concept)
    project = project_or_404(session, image.project_id)
    persona = Persona.model_validate(persona_or_404(session, project.persona_id).model_dump())
    brand_kit = dict(project.brand_kit or {})
    voice_profile = current_voice_profile(session, project.persona_id)
    markdown, title, voice = project.markdown, project.title, voice_profile.markdown if voice_profile else ""
    concept_edit = body.concept_edit.model_dump() if body.concept_edit and body.concept is not None else None

    async def run(ctx):  # type: ignore[no-untyped-def]
        def progress(n: int):  # type: ignore[no-untyped-def]
            return lambda message, fraction: ctx.progress((n + fraction) / len(choices), f"{n + 1} of {len(choices)}: {message}")

        result = await services.images.compare(
            image_id,
            choices,
            persona=persona,
            title=title,
            markdown=markdown,
            voice_profile=voice,
            brand_kit=brand_kit,
            concept=body.concept,
            concept_edit=concept_edit,
            note=body.note,
            usage=ctx.add_usage,
            progress=progress,
        )
        if draw_failed(result):
            raise ImageProviderError(result.error or "No model could draw this image.")
        return {"image_id": image_id, "dependents": dependent_slots(services, image.project_id, image.slot_id)}

    job = await services.jobs.start("redraw_image", run, project_id=project.id, image_ids=[image_id])
    return JobOut(**job.model_dump())


async def _require_model(services: Services, model: ImageRoute | None, medium: ImageMedium | None = None) -> None:
    """An optional model may do a job's image work only while it is signed in (422 before anything starts)."""
    if medium == "paint":
        cli = services.secondary.get("codex")
        if cli is None or not await cli.signed_in():
            raise HTTPException(422, "Only ChatGPT paints pictures. Sign in to ChatGPT under Settings -> Optional models.")
    if model in ("codex", "gemini"):
        cli = services.secondary.get(model)
        if cli is None or not await cli.signed_in():
            raise HTTPException(
                422, f"{'ChatGPT' if model == 'codex' else 'Gemini'} is not signed in. Sign in under Settings -> Optional models."
            )


def _require_paintable(
    image: ProjectImage, medium: ImageMedium | None, *, concept: int | None = None, format: str | None = None, fresh: bool = False
) -> None:
    """ "ChatGPT paints it" is refused with the reason for what code always draws (422 before anything starts).
    A run over many images is never refused for this: it paints what it may and code draws the rest."""
    if medium != "paint" or image.kind in ("hero", "meme") or (format and get_format(format) is not None):
        return
    concepts = (image.ideas or {}).get("concepts") or []
    if why := paint_rules.slot_refusal(image):
        pass
    elif concept is not None and 0 <= concept < len(concepts):
        idea = concepts[concept]
        why = paint_rules.idea_refusal(
            str(idea.get("kind") or image.kind), str(idea.get("template") or ""), builds_on=bool(image.builds_on)
        )
    elif format:
        way = way_to_draw(format, image.kind) or {"kind": format, "template": ""}
        why = paint_rules.idea_refusal(way["kind"], way["template"], builds_on=bool(image.builds_on))
    elif not fresh:
        why = paint_rules.refusal(image)
    if why:
        raise HTTPException(422, f"ChatGPT cannot paint this one. {why}")


async def _require_painter(services: Services, format: str | None, model: ImageRoute | None, medium: ImageMedium | None = None) -> None:
    """A paint-only meme format needs ChatGPT painting (422 before anything starts)."""
    fmt = get_format(format) if format else None
    if fmt is None or not fmt.paint_only:
        return
    with image_model(model, medium):
        if not await can_paint(services.llm):
            if paint_paused(services.llm):
                raise HTTPException(422, f"Only ChatGPT can make the {fmt.name!r} meme, and it reached its usage limit. Try again later.")
            raise HTTPException(
                422,
                f"Only ChatGPT can make the {fmt.name!r} meme. Sign in to ChatGPT under Settings -> Optional models, keep "
                "GPT image generation on, and pick ChatGPT or Auto as the model (or Painted as how it is made).",
            )


def _check_slot_inputs(
    image: ProjectImage, *, tweaks: dict[str, str] | None, format: str | None, concept: int | None, pitch_hook: str | None
) -> None:
    """Reject a redraw request the image's room cannot honour (422, or 409 when its ideas changed)."""
    for dimension, tweak_id in (tweaks or {}).items():
        if dimension not in remixing.DIMENSIONS or (tweak_id != "auto" and remixing.get_tweak(dimension, tweak_id) is None):
            raise HTTPException(422, f"Unknown tweak {dimension}={tweak_id!r}.")
    room = room_info(image)
    if format is not None:
        allowed = {f.id for f in slot_formats(room.room if room else _room_kind(image), image.kind)}
        if format not in allowed:
            raise HTTPException(422, f"This image cannot be drawn as {format!r}.")
    if concept is not None:
        shown = {p.index: p for p in room.pitches} if room else {}
        if concept not in shown:
            raise HTTPException(422, "This image has no such idea.")
        if pitch_hook is not None and pitch_hook.strip() != shown[concept].hook.strip():
            raise HTTPException(409, "The ideas for this image changed since you opened them. Open Ideas again to see the current ones.")


def _change(before: ImageSnapshot, after: ProjectImage) -> tuple[str, str, str]:
    return (before.slot_id, before.full, describe_image(after))


def _changes(before: dict[int, ImageSnapshot], after: dict[int, ProjectImage]) -> list[tuple[str, str, str]]:
    """The images whose substance changed (another idea, format, words or data); a reworded alt text is no change."""
    return [_change(before[i], img) for i, img in after.items() if i in before and shows_something_else(before[i], img)]


async def _follow(services: Services, image: ProjectImage, before: ImageSnapshot, *, read_upload: bool = False) -> ImageOut:
    """The image after a change made with no job (a finalist picked, a version restored, words retyped, a picture
    uploaded), plus the job that matches the text to it when what it shows changed. An upload is read first (one
    vision call) so there is something to compare. While a text job runs, nothing is started and the card says so."""
    out = image_out(image)
    if not read_upload and not shows_something_else(before, image):
        return out
    busy = bool(services.jobs.active_for(project_id=image.project_id, kinds=TEXT_JOBS))
    if busy and not read_upload:
        return out.model_copy(update={"text_skipped": TEXT_BUSY})
    image_id, project_id = image.id, image.project_id
    assert image_id is not None
    with Session(services.engine) as session:
        project = session.get(Project, project_id)
        title = project.title if project is not None else ""

    async def run(ctx):  # type: ignore[no-untyped-def]
        after = image
        if read_upload:
            await ctx.progress(0.1, "Reading your picture")
            after = await services.images.describe_upload(image_id, title=title, usage=ctx.add_usage)
            await ctx.emit("image_ready", {"image_id": image_id})
        changes = [_change(before, after)] if shows_something_else(before, after) else []
        return {"image_id": image_id, **await _sync_text(services, project_id, changes, ctx)}

    job = await services.jobs.start("read_upload" if read_upload else "image_text", run, project_id=project_id)
    return out.model_copy(update={"text_job_id": job.id})


def _room_kind(image: ProjectImage) -> str:
    return {"hero": "opening", "meme": "meme"}.get(image.kind, "body")


@router.post("/images/{image_id}/pick", response_model=ImageOut)
async def pick_finalist(image_id: int, body: PickIn, session: SessionDep, services: ServicesDep) -> ImageOut:
    """Show another finalist of the image's last fresh run (no call to Claude for the picture; the text around it is
    matched in a job, ``text_job_id``, when the finalist shows something else)."""
    before = snapshot(image_or_404(session, image_id))
    try:
        picked = services.images.pick(image_id, body.index)
    except IndexError as exc:
        raise HTTPException(404, "No such finalist.") from exc
    return await _follow(services, picked, before)


@router.get("/images/{image_id}/finalists/{index}/file")
def finalist_file(image_id: int, index: int, session: SessionDep, services: ServicesDep) -> FileResponse:
    image = image_or_404(session, image_id)
    finalists = image.finalists or []
    if not 0 <= index < len(finalists):
        raise HTTPException(404, "No such finalist.")
    return _image_file(services, image, finalists[index].get("file_name"))


@router.get("/images/{image_id}/svg")
def image_svg(image_id: int, session: SessionDep, services: ServicesDep) -> Response:
    """The picture on show as SVG (Claude's own SVG, or a code-drawn diagram laid out again); 404 when it has none."""
    image = image_or_404(session, image_id)
    project = project_or_404(session, image.project_id)
    svg = services.images.svg_source(image, project.brand_kit)
    if svg is None:
        raise HTTPException(404, "This picture has no SVG source: download the PNG instead.")
    name = f"{image.slot_id or 'image'}.svg"
    return Response(svg, media_type="image/svg+xml", headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/images/{image_id}/pptx")
def image_pptx(image_id: int, session: SessionDep, services: ServicesDep) -> Response:
    """The picture on show as an editable one-slide PowerPoint file (an image designed as a slide); 404 otherwise."""
    image = image_or_404(session, image_id)
    project = project_or_404(session, image.project_id)
    deck = services.images.pptx_source(image, project.brand_kit)
    if deck is None:
        raise HTTPException(404, "This picture was not designed as a slide: download the PNG instead.")
    name = f"{image.slot_id or 'image'}.pptx"
    return Response(deck, media_type=PPTX_TYPE, headers={"Content-Disposition": f'attachment; filename="{name}"'})


PPTX_TYPE = "application/vnd.openxmlformats-officedocument.presentationml.presentation"


def _palette_or_422(palette: list[str]) -> list[str]:
    """An image's own colors as the author typed them: 3-8 hex colors, or none (the post's)."""
    if any(not houserules.HEX.fullmatch(str(color).strip()) for color in palette):
        raise HTTPException(422, "Palette colors must be hex colors like #f98e09.")
    colors = houserules.normalize(palette)
    if colors and not 3 <= len(colors) <= 8:
        raise HTTPException(422, "A palette needs 3 to 8 different colors (or none, to use the post's colors).")
    return colors


def _set_rules(session: Session, image: ProjectImage, *, freeform: bool | None = None, palette: list[str] | None = None) -> bool:
    """Save what the author chose for this image from now on (Freeform, its own palette) before a job draws it; returns
    whether the palette changed. A bad palette is a 422 and saves nothing."""
    colors = _palette_or_422(palette) if palette is not None else None
    recolored = colors is not None and colors != list(image.palette or [])
    toggled = freeform is not None and bool(image.freeform) != freeform
    if toggled:
        image.freeform = bool(freeform)
        if not freeform and image.kind == "hero":
            image.aspect = ""  # the opening image's 16:9 lock is back
    if recolored:
        image.palette = colors or []
    if toggled or recolored:
        session.add(image)
        session.commit()
        session.refresh(image)
    return recolored


def _check_image_idle(services: Services, image: ProjectImage) -> None:
    """A picture that is being drawn right now cannot be changed by hand (409)."""
    busy = any(image.id in ids for _, ids, _ in services.jobs.images_in_progress(image.project_id))
    if busy or image.status == "pending":
        raise HTTPException(409, "This image is being drawn right now. Wait for that to finish.")


@router.get("/images/{image_id}/source", response_model=ImageSourceOut)
def image_source(image_id: int, session: SessionDep, services: ServicesDep) -> ImageSourceOut:
    """What made the picture on show, for the author to read and change: the SVG, the Vega-Lite spec, the filled
    diagram, the data-art dials, the opening layout, the meme's words and cast, or the prompt GPT painted from; with
    the brief and what the judge said. 404 when the picture has no source (a photo upload, a Real-data chart)."""
    image = image_or_404(session, image_id)
    source = source_of(image)
    if source is None:
        raise HTTPException(404, "This picture has no source to show.")
    score, reads_as, fix = judged(image)
    return ImageSourceOut(
        kind=source.kind,
        label=source.label,
        language=source.language,
        editable=source.editable,
        text=source.text,
        hint=source.hint,
        brief=image.prompt or "",
        score=score,
        reads_as=reads_as,
        pending_fix=fix,
        recolors=services.images.recolor(image),
    )


@router.get("/images/{image_id}/source/file")
def image_source_file(image_id: int, session: SessionDep, services: ServicesDep) -> Response:
    """The source as a file to take to another tool: a chart as a themed Vega-Lite spec (``.vl.json``), a drawing as
    SVG, a diagram, layout or meme as JSON, a painting's prompt as text."""
    image = image_or_404(session, image_id)
    project = project_or_404(session, image.project_id)
    found = services.images.source_download(image, project.brand_kit)
    if found is None:
        raise HTTPException(404, "This picture has no source to download.")
    content, extension, media_type = found
    name = f"{image.slot_id or 'image'}.{extension}"
    return Response(content, media_type=media_type, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.put("/images/{image_id}/source", response_model=ImageOut)
async def set_image_source(image_id: int, body: ImageSourceIn, session: SessionDep, services: ServicesDep) -> ImageOut:
    """Change the picture by hand: its source (``text``), its own colors (``palette``), or both.

    Code-drawn pictures are validated and drawn again at once with no model call (an invalid source is a 422 that says
    what is wrong and changes nothing); the answer is the new image, which Undo on the card restores, and ``text_job_id``
    when the text around it needs to follow. A painting's prompt is painted as written in a job (``job_id``). 409 while
    the image is being drawn."""
    image = image_or_404(session, image_id)
    _check_image_idle(services, image)
    project = project_or_404(session, image.project_id)
    persona = Persona.model_validate(persona_or_404(session, project.persona_id).model_dump())
    brand_kit = dict(project.brand_kit or {})
    source = source_of(image)
    if body.text is not None and (source is None or not source.editable):
        raise HTTPException(422, "This picture has no source to edit.")
    old_palette = list(image.palette or [])
    recolored = _set_rules(session, image, palette=body.palette)
    text, how, by_hand = body.text, EDITED_SOURCE, True
    if source is None or text is None or text.strip() == source.text.strip():
        # Only the colors changed: code colors a chart, diagram, layout or meme again at once; a drawing or painting
        # takes its new colors at the next Redraw.
        if source is None or not (recolored and services.images.recolor(image)):
            return image_out(image)
        text, how, by_hand = source.text, "New colors", False
    before = snapshot(image)
    if source.kind == "paint_prompt":
        with image_model(None, "paint"):
            if not await can_paint(services.llm):
                raise HTTPException(422, "Only ChatGPT paints pictures. Sign in to ChatGPT under Settings -> Optional models.")
        prompt = text

        async def run(ctx):  # type: ignore[no-untyped-def]
            await ctx.progress(0.1, "Painting from your prompt")
            result = await services.images.apply_source(image_id, prompt, persona=persona, brand_kit=brand_kit, usage=ctx.add_usage)
            changes = [_change(before, result)] if shows_something_else(before, result) else []
            synced = await _sync_text(services, result.project_id, changes, ctx)
            return {"image_id": image_id, "dependents": dependent_slots(services, result.project_id, result.slot_id), **synced}

        job = await services.jobs.start("redraw_image", run, project_id=project.id, image_ids=[image_id])
        return image_out(image).model_copy(update={"job_id": job.id})
    try:
        changed = await services.images.apply_source(image_id, text, persona=persona, brand_kit=brand_kit, how=how, by_hand=by_hand)
    except ImageProviderError as exc:
        if recolored:  # nothing changes when the source is refused, the colors included
            image.palette = old_palette
            session.add(image)
            session.commit()
        raise HTTPException(422, str(exc)) from exc
    return await _follow(services, changed, before)


def _image_text_change(session: Session, services: Services, image: ProjectImage) -> Project:
    """The post an image's placement is about to change in, once nothing else is changing it (409 otherwise)."""
    project = project_or_404(session, image.project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post first.")
    _check_no_open_test(session, image.project_id)
    if services.jobs.active_for(project_id=image.project_id):
        raise HTTPException(409, "Images or text of this post are still being worked on. Wait for that to finish.")
    if image.kind in ("hero", "meme") or image.slot_id in ("hero", "meme"):
        raise HTTPException(422, "The opening image and the closing meme stay where they are.")
    return project


def _store_text(session: Session, project: Project, markdown: str) -> None:
    """Save the post's new text (the caller pushed the undo point) with fresh measures and image order. Commits."""
    project.markdown = markdown
    voice_profile = current_voice_profile(session, project.persona_id)
    if voice_profile is not None:
        project.fidelity = measure(project.markdown, voice_profile.baseline_stylometrics)
    _reorder_images(session, project)
    project.updated_at = utcnow()
    session.add(project)
    session.commit()
    session.refresh(project)


@router.delete("/images/{image_id}", response_model=ProjectOut)
def remove_image(image_id: int, session: SessionDep, services: ServicesDep) -> ProjectOut:
    """Take an in-body image out of the post: its placeholder, plan slot and row. One undo point in the text history:
    restoring it brings the image back as it was (its files are kept)."""
    image = image_or_404(session, image_id)
    project = _image_text_change(session, services, image)
    slot_id = image.slot_id
    plan = dict(project.plan or {})
    slots = list(plan.get("image_slots") or [])
    slot = next((s for s in slots if s.get("slot_id") == slot_id), None)
    push_revision(project, f"Before removing an image ({kinds.label(image.kind)})", "image")
    if project.revisions:
        removed = {"row": image.model_dump(exclude={"project_id"}), "slot": slot}
        project.revisions = [{**project.revisions[0], "removed_image": removed}, *project.revisions[1:]]
    plan["image_slots"] = [s for s in slots if s.get("slot_id") != slot_id]
    project.plan = plan
    for other in session.exec(select(ProjectImage).where(ProjectImage.project_id == project.id, ProjectImage.builds_on == slot_id)):
        other.builds_on = ""  # it keeps its picture and stands alone
        session.add(other)
    session.delete(image)
    session.flush()
    _store_text(session, project, finish_text(remove_placeholder(project.markdown, f"{{{{image:{slot_id}}}}}"), plan))
    return project_out(session, project, services)


@router.post("/images/{image_id}/move", response_model=ProjectOut)
def move_image(image_id: int, body: MoveImageIn, session: SessionDep, services: ServicesDep) -> ProjectOut:
    """Move an in-body image up or down the post to the next safe paragraph break (one undo point in the text history)."""
    image = image_or_404(session, image_id)
    project = _image_text_change(session, services, image)
    if image.kind == "hands_on_viz":
        raise HTTPException(422, "A hands-on chart stays under the code that draws it. Move the code instead.")
    moved = move_placeholder(project.markdown, f"{{{{image:{image.slot_id}}}}}", body.direction)
    if moved is None:
        raise HTTPException(409, f"This image cannot move further {body.direction}.")
    push_revision(project, f"Before moving an image {body.direction} ({kinds.label(image.kind)})", "image")
    _store_text(session, project, finish_text(moved, project.plan))
    return project_out(session, project, services)


@router.get("/image-formats", response_model=list[ImageFormatOut])
def list_image_formats(room: str = "meme", kind: str = "") -> list[ImageFormatOut]:
    """What an image's room can switch to: ``room`` is opening, meme or body (with the image's ``kind``)."""
    if room not in ("opening", "meme", "body", "slot"):
        raise HTTPException(422, "room is one of opening, meme, body, slot.")
    return image_formats(room, kind)


def dependent_slots(services: Services, project_id: int, slot_id: str) -> list[str]:
    """Slot ids of the images that extend ``slot_id`` (directly or through each other), in post order."""
    with Session(services.engine) as session:
        rows = project_images(session, project_id)
    found: list[str] = []
    frontier = {slot_id}
    for row in rows:  # rows are in post order and an image only builds on an earlier one
        if row.builds_on in frontier:
            found.append(row.slot_id)
            frontier.add(row.slot_id)
    return found


@router.post("/images/{image_id}/build-on", response_model=JobOut, status_code=202)
async def build_on(image_id: int, body: BuildsOnIn, session: SessionDep, services: ServicesDep) -> JobOut:
    """Make this image extend an earlier one and draw it again from that image's data and look."""
    image = image_or_404(session, image_id)
    rows = project_images(session, image.project_id)
    base = next((r for r in rows if r.slot_id == body.slot_id), None)
    if base is None or base.position >= image.position:
        raise HTTPException(422, "An image can only build on one that comes earlier in the post.")
    if base.kind in ("meme", "hero") or image.kind in ("meme", "hero"):
        raise HTTPException(422, "The opening image and the closing meme stand on their own.")
    if base.provider == "placeholder" or not base.file_name or (not base.spec and base.provider != "upload"):
        raise HTTPException(422, "That image has nothing to build on yet. Redraw or upload it first.")
    image.builds_on = base.slot_id
    session.add(image)
    session.commit()
    # Drawn from the base's data and look, with no random twist (it would fight "same colors as the base").
    return await _image_job(services, session, image_id, improve=False, remix=False)


@router.delete("/images/{image_id}/build-on", response_model=ImageOut)
def clear_build_on(image_id: int, session: SessionDep) -> ImageOut:
    """Make an image stand on its own again (it keeps its current picture)."""
    image = image_or_404(session, image_id)
    image.builds_on = ""
    session.add(image)
    session.commit()
    session.refresh(image)
    return image_out(image)


@router.post("/images/{image_id}/redraw-dependents", response_model=JobOut, status_code=202)
async def redraw_dependents(image_id: int, session: SessionDep, services: ServicesDep) -> JobOut:
    """Redraw the images that build on this one, in order, so they match its current data and look."""
    image = image_or_404(session, image_id)
    project = project_or_404(session, image.project_id)
    slots = dependent_slots(services, image.project_id, image.slot_id)
    if not slots:
        raise HTTPException(409, "No other image builds on this one.")
    persona = Persona.model_validate(persona_or_404(session, project.persona_id).model_dump())
    brand_kit = dict(project.brand_kit or {})
    voice_profile = current_voice_profile(session, project.persona_id)
    markdown, title, voice = project.markdown, project.title, voice_profile.markdown if voice_profile else ""
    rows = {r.slot_id: r for r in project_images(session, image.project_id)}
    ids = [i for i in (rows[s].id for s in slots) if i is not None]
    before = {i: snapshot(rows[s]) for s in slots if (i := rows[s].id) is not None}

    async def run(ctx):  # type: ignore[no-untyped-def]
        redrawn: dict[int, ProjectImage] = {}
        for n, dependent_id in enumerate(ids):
            await ctx.progress(n / len(ids), f"Matching image {n + 1} of {len(ids)}")
            redrawn[dependent_id] = await services.images.create(
                dependent_id,
                persona=persona,
                title=title,
                markdown=markdown,
                voice_profile=voice,
                redraw=True,
                remix=False,
                brand_kit=brand_kit,
                usage=ctx.add_usage,
            )
            await ctx.emit("image_ready", {"image_id": dependent_id})
        failed = [img for img in redrawn.values() if draw_failed(img)]
        if failed and len(failed) == len(redrawn):  # as Redraw all: a job that changed nothing says so
            raise ImageProviderError(failed[0].error or "Image generation failed.")
        return {"image_ids": ids, **await _sync_text(services, image.project_id, _changes(before, redrawn), ctx)}

    job = await services.jobs.start("redraw_images", run, project_id=image.project_id, image_ids=ids)
    return JobOut(**job.model_dump())


def _priorities_out(project: Project, persona: Persona) -> ImagePrioritiesOut:
    return ImagePrioritiesOut(
        tags=[PriorityTagOut(id=t.id, label=t.label, group=t.group, hint=t.hint, swatch=list(t.swatch)) for t in priorities.catalog()],
        post=priorities.clean(project.image_priorities),
        persona=priorities.clean(persona.default_image_priorities),
    )


@router.get("/projects/{project_id}/image-priorities", response_model=ImagePrioritiesOut)
def get_image_priorities(project_id: int, session: SessionDep) -> ImagePrioritiesOut:
    """The chart of styles, formats and looks to prefer or avoid, with this post's and the persona's choices."""
    project = project_or_404(session, project_id)
    return _priorities_out(project, persona_or_404(session, project.persona_id))


@router.put("/projects/{project_id}/image-priorities", response_model=ImagePrioritiesOut)
def set_image_priorities(project_id: int, body: ImagePrioritiesIn, session: SessionDep) -> ImagePrioritiesOut:
    """Save the chart for this post (and, with ``save_as_default``, for the persona). Unknown tags are dropped."""
    project = project_or_404(session, project_id)
    persona = _writable_persona(session, project.persona_id)
    project.image_priorities = priorities.clean(body.post)
    session.add(project)
    if body.save_as_default:
        persona.default_image_priorities = priorities.clean(body.post)
        session.add(persona)
    session.commit()
    session.refresh(project)
    session.refresh(persona)
    return _priorities_out(project, persona)


@router.get("/remix-options", response_model=list[RemixDimensionOut])
def remix_options() -> list[RemixDimensionOut]:
    """What Remix can change in a redraw: colors, who is in it, staging and medium (each also has "auto")."""
    return [
        RemixDimensionOut(
            id=dimension,
            label=remixing.DIMENSION_LABELS[dimension],
            options=[RemixOptionOut(id=t.id, label=t.label, swatch=list(t.colors)) for t in remixing.TWEAKS if t.dimension == dimension],
        )
        for dimension in remixing.DIMENSIONS
    ]


@router.put("/images/{image_id}/words", response_model=ImageOut)
async def set_words(image_id: int, body: WordsIn, session: SessionDep, services: ServicesDep) -> ImageOut:
    """Retype the words of a meme or a code-drawn opening image (see ``ImageOut.room.slots``). It is drawn again at
    once with no call to Claude; numbers and sources cannot be changed this way."""
    image = image_or_404(session, image_id)
    project = project_or_404(session, image.project_id)
    persona = persona_or_404(session, project.persona_id)
    before = snapshot(image)
    try:
        changed = await services.images.set_words(image_id, body.words, persona=persona, brand_kit=dict(project.brand_kit or {}))
    except ImageProviderError as exc:
        raise HTTPException(422, str(exc)) from exc
    return await _follow(services, changed, before)


@router.get("/opening-styles", response_model=OpeningCatalogOut)
def opening_styles() -> OpeningCatalogOut:
    """Every way a post can open, and which styles suit each article type."""
    from inferno_ghostwriter.writer.formulas import ARTICLE_TYPES

    return OpeningCatalogOut(
        styles=[
            OpeningStyleOut(
                id=s.id, label=s.label, summary=s.summary, when_to_use=s.when_to_use, needs_data=s.needs_data, min_humor=s.min_humor
            )
            for s in STYLES
        ],
        suggested_by_type=suggested_by_type([t.id for t in ARTICLE_TYPES]),
    )


@router.get("/projects/{project_id}/image-jobs", response_model=list[ImageJobOut])
def image_jobs(project_id: int, session: SessionDep, services: ServicesDep) -> list[ImageJobOut]:
    """The jobs drawing this post's images right now, with the images each has still to finish.

    Image cards use it to show themselves busy after a reload and while Image studio or *Redraw all* runs."""
    project_or_404(session, project_id)
    return [
        ImageJobOut(id=job.id, kind=job.kind, status=job.status, progress=job.progress, message=job.message, image_ids=ids, stages=stages)
        for job, ids, stages in services.jobs.images_in_progress(project_id)
    ]


@router.post("/projects/{project_id}/images/redraw", response_model=JobOut, status_code=202)
async def redraw_all_images(project_id: int, session: SessionDep, services: ServicesDep, body: RedrawAllIn | None = None) -> JobOut:
    """Redraw the post's images. With no body: every image Claude drew, plainly (e.g. after changing the brand kit).

    With a ``RedrawAllIn`` (Image studio): start over with all-new ideas (``fresh``), steer the run with a ``note``,
    pick the slots to run, and give any slot its own idea, format (a meme too), look pins, note and model."""
    project = project_or_404(session, project_id)
    persona = Persona.model_validate(persona_or_404(session, project.persona_id).model_dump())
    brand_kit = dict(project.brand_kit or {})
    voice_profile = current_voice_profile(session, project.persona_id)
    markdown, title, voice = project.markdown, project.title, voice_profile.markdown if voice_profile else ""
    rows = {i.id: i for i in project_images(session, project_id) if i.id is not None}
    # The legacy call redraws every picture as it is, with no critique and no twist.
    plan = body or RedrawAllIn(fresh=False, improve=False)
    own = {s.image_id: s for s in plan.slots}
    chosen = [*own, *(i for i in plan.image_ids if i not in own)]
    for image_id in chosen:
        if image_id not in rows:
            raise HTTPException(404, f"This post has no image {image_id}.")
    if chosen:
        targets = [rows[i] for i in rows if i in chosen]
    else:
        targets = [i for i in rows.values() if i.provider not in ("upload", "placeholder")]
    drawn = [(i.id, i.kind) for i in targets if i.id is not None]
    before = {i: snapshot(row) for i, row in rows.items()}
    image_ids = [image_id for image_id, _ in drawn]
    if not image_ids:
        raise HTTPException(409, "This post has no drawn images to redraw.")
    await _require_model(services, plan.model, plan.medium)
    for slot in plan.slots:
        await _require_model(services, slot.model, slot.medium)
        _check_slot_inputs(rows[slot.image_id], tweaks=slot.tweaks, format=slot.format, concept=slot.concept, pitch_hook=slot.pitch_hook)
        await _require_painter(services, slot.format, slot.model or plan.model, slot.medium or plan.medium)

    jobs = [ImageJob(i.id, i.kind, i.slot_id, i.builds_on) for i in targets if i.id is not None]
    may_be_meme = any(kind == "hero" for _, kind in drawn) and services.images.opening_may_be_meme(project_id, persona)

    async def run(ctx):  # type: ignore[no-untyped-def]
        done = 0
        redrawn: dict[int, ProjectImage] = {}

        # The shared scheduler (``images/schedule.py``): three at a time, the closing meme after the opener's decision,
        # and an image that builds on another after that one's new picture.
        async def one(job: ImageJob) -> None:
            image_id = job.image_id
            slot = own.get(image_id)
            # A slot's own choice wins over the run's: a stored idea or format is drawn as it is, "next" takes the next
            # idea, and otherwise the run either pitches all-new ideas (start over) or redraws the idea on show.
            picked = slot is not None and (slot.concept is not None or slot.format is not None)
            next_idea = bool(slot and slot.next and not picked)
            pitch = plan.fresh and not picked and not next_idea
            # Like the card's "Pitch new ideas", a new round is a rethink that pitches (a plain redraw keeps the idea on show).
            rethink = next_idea or pitch
            note = (slot.note if slot is not None and slot.note is not None else plan.note).strip()
            tweaks = slot.tweaks if slot is not None else None
            model = slot.model if slot is not None and slot.model is not None else plan.model
            medium = slot.medium if slot is not None and slot.medium is not None else plan.medium
            with image_model(model, medium):
                redrawn[image_id] = await services.images.create(
                    image_id,
                    persona=persona,
                    title=title,
                    markdown=markdown,
                    voice_profile=voice,
                    redraw=True,
                    rethink=rethink,
                    pitch=pitch,
                    concept=slot.concept if slot is not None else None,
                    format=slot.format if slot is not None else None,
                    note=note,
                    tweaks=tweaks,
                    improve=plan.improve,
                    remix=bool(tweaks) or (plan.improve and not plan.fresh and not picked and not rethink),
                    brand_kit=brand_kit,
                    usage=ctx.add_usage,
                    progress=stage_events(ctx, image_id),
                )

        async def ready(job: ImageJob) -> None:
            nonlocal done
            done += 1
            await ctx.emit("image_ready", {"image_id": job.image_id})
            await ctx.progress(done / len(image_ids), f"Redrew {done} of {len(image_ids)} images")

        await ctx.progress(0.05, f"Redrawing {len(image_ids)} images")
        await draw_images(jobs, one, opener_may_be_meme=may_be_meme, on_ready=ready)
        failed = [img for img in redrawn.values() if draw_failed(img)]
        if failed and len(failed) == len(redrawn):
            raise ImageProviderError(failed[0].error or "Image generation failed.")
        # Only images that show something else count (a plain redraw rewords alt text the post never quotes); a slot
        # drawn in another format always does.
        reformatted = {s.image_id for s in plan.slots if s.format is not None}
        changes = [
            _change(before[i], img)
            for i, img in redrawn.items()
            if i in before and not draw_failed(img) and (i in reformatted or shows_something_else(before[i], img))
        ]
        return {"image_ids": image_ids, **await _sync_text(services, project_id, changes, ctx)}

    job = await services.jobs.start("redraw_images", run, project_id=project_id, image_ids=image_ids)
    return JobOut(**job.model_dump())


@router.post("/projects/{project_id}/images", response_model=JobOut, status_code=202)
async def add_image(project_id: int, body: AddImageIn, session: SessionDep, services: ServicesDep) -> JobOut:
    """Add an image near a highlighted passage: Claude picks the spot and the kind, draws it, and reworks adjacent text."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post before adding images.")
    _check_no_open_test(session, project_id)
    _writable_persona(session, project.persona_id)
    _check_idle(services, project_id)
    if locate(project.markdown, body.selection) is None:
        raise HTTPException(422, "Could not find the highlighted text in the post. Select it again.")
    job = await services.jobs.start(
        "add_image",
        lambda ctx: add_image_at(
            engine=services.engine,
            llm=services.llm,
            settings=services.settings,
            images=services.images,
            project_id=project_id,
            selection=body.selection,
            instruction=body.instruction,
            ctx=ctx,
        ),
        project_id=project_id,
    )
    return JobOut(**job.model_dump())


@router.post("/projects/{project_id}/chart-data", response_model=JobOut, status_code=202)
async def switch_chart_data_route(project_id: int, body: ChartDataIn, session: SessionDep, services: ServicesDep) -> JobOut:
    """Switch charts between real data (example code run on a real dataset) and illustrative data (made-up values)."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post before changing its images.")
    _check_no_open_test(session, project_id)
    _writable_persona(session, project.persona_id)
    _check_idle(services, project_id)
    if body.mode == "real" and not services.settings.allow_code_execution:
        raise HTTPException(409, NEEDS_CODE_SETTING)
    owned = {i.id for i in session.exec(select(ProjectImage).where(col(ProjectImage.project_id) == project_id))}
    if any(i not in owned for i in body.image_ids):
        raise HTTPException(404, "No such image.")
    job = await services.jobs.start(
        "chart_data",
        lambda ctx: switch_charts(
            engine=services.engine,
            llm=services.llm,
            settings=services.settings,
            images=services.images,
            project_id=project_id,
            image_ids=body.image_ids,
            mode=body.mode,
            instruction=body.instruction,
            ctx=ctx,
        ),
        project_id=project_id,
        image_ids=body.image_ids,
    )
    return JobOut(**job.model_dump())


async def _start_experiment_run(services: Services, session: Session, project_id: int, only: list[str] | None) -> JobOut:
    project = project_or_404(session, project_id)
    if not project.experiment:
        raise HTTPException(409, "This post is not a library experiment.")
    if not project.markdown:
        raise HTTPException(409, "Generate the post before rerunning its experiment.")
    if only and any(s not in {sc.get("id") for sc in project.experiment.get("scenarios", [])} for s in only):
        raise HTTPException(404, "No such scenario.")
    _check_no_open_test(session, project_id)
    _writable_persona(session, project.persona_id)
    _check_idle(services, project_id)
    job = await services.jobs.start(
        "run_experiment",
        lambda ctx: rerun_experiment(
            engine=services.engine,
            llm=services.llm,
            settings=services.settings,
            images=services.images,
            sandbox=services.sandbox,
            project_id=project_id,
            only=only,
            reporter=ctx,
        ),
        project_id=project_id,
    )
    return JobOut(**job.model_dump())


@router.post("/projects/{project_id}/experiment/rerun", response_model=JobOut, status_code=202)
async def rerun_experiment_all(project_id: int, session: SessionDep, services: ServicesDep) -> JobOut:
    """Ask the model again for every scenario of a library experiment, run the answers and swap them into the post."""
    return await _start_experiment_run(services, session, project_id, None)


@router.post("/projects/{project_id}/experiment/{scenario_id}/rerun", response_model=JobOut, status_code=202)
async def rerun_experiment_scenario(project_id: int, scenario_id: str, session: SessionDep, services: ServicesDep) -> JobOut:
    """The same for one scenario."""
    return await _start_experiment_run(services, session, project_id, [scenario_id])


@router.post("/images/{image_id}/edit", response_model=JobOut, status_code=202)
async def edit_image(image_id: int, body: ImageEditIn, session: SessionDep, services: ServicesDep) -> JobOut:
    """Change one image as the author describes ("make the arrows orange"), keeping the rest of it."""
    image = image_or_404(session, image_id)
    # An upload is edited from its picture (it is recreated with the change), so every image but a placeholder can be.
    if image.kind != "hands_on_viz" and (image.provider == "placeholder" or (not image.spec and image.provider != "upload")):
        raise HTTPException(422, "This image has nothing to edit yet. Redraw or upload it first.")
    # Only GPT can change a painting, so a painting's edit ignores the model choice.
    painting = image.provider == raster.PROVIDER
    model: ImageRoute = "auto" if painting else body.model
    medium: ImageMedium = "auto" if painting else body.medium
    await _require_model(services, model, medium)
    _require_paintable(image, medium)
    _set_rules(session, image, freeform=body.freeform)
    return await _image_job(services, session, image_id, instruction=body.instruction, model=model, medium=medium)


@router.post("/images/{image_id}/reference", response_model=ImageOut)
async def set_reference(image_id: int, session: SessionDep, services: ServicesDep, file: Annotated[UploadFile, File()]) -> ImageOut:
    """Attach a style reference ("make it like this"): the designer and the judge see it on every draw of this image."""
    image_or_404(session, image_id)
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Images must be 15 MB or smaller.")
    try:
        png, _, _ = upload_to_png(data)
    except Exception as exc:
        raise HTTPException(
            422, f"That file is not an image Inferno Ghostwriter can read ({type(exc).__name__}: {str(exc)[:120]})."
        ) from exc
    return image_out(services.images.set_reference(image_id, png))


@router.delete("/images/{image_id}/reference", response_model=ImageOut)
def clear_reference(image_id: int, session: SessionDep, services: ServicesDep) -> ImageOut:
    image_or_404(session, image_id)
    return image_out(services.images.set_reference(image_id, None))


@router.get("/images/{image_id}/reference/file")
def reference_file(image_id: int, session: SessionDep, services: ServicesDep) -> FileResponse:
    image = image_or_404(session, image_id)
    if not image.reference:
        raise HTTPException(404, "This image has no style reference.")
    return _image_file(services, image, image.reference)


@router.post("/images/{image_id}/upload", response_model=ImageOut)
async def upload_image(
    image_id: int,
    session: SessionDep,
    services: ServicesDep,
    file: Annotated[UploadFile, File()],
) -> ImageOut:
    """Replace an image with the user's own (e.g. a real platform screenshot). The picture is on show at once; a job
    (``text_job_id``) then reads it (one vision call) and matches the text around it to what it shows."""
    image = image_or_404(session, image_id)
    before = snapshot(image)
    project = project_or_404(session, image.project_id)
    persona = persona_or_404(session, project.persona_id)
    data = await file.read(MAX_IMAGE_BYTES + 1)
    if len(data) > MAX_IMAGE_BYTES:
        raise HTTPException(413, "Images must be 15 MB or smaller.")
    svg = ""
    try:
        png, width, height = upload_to_png(data)
        if looks_like_svg(data):
            # An SVG stays a vector: its sanitized source is kept beside the picture (Source, Download SVG, Edit).
            svg = sanitize_svg(data.decode("utf-8", errors="replace").lstrip(chr(0xFEFF)))
    except Exception as exc:
        raise HTTPException(
            422, f"That file is not an image Inferno Ghostwriter can read ({type(exc).__name__}: {str(exc)[:120]})."
        ) from exc
    saved = services.images.save_upload(image_id, png, width, height, persona, svg=svg)
    return await _follow(services, saved, before, read_upload=True)


@router.post("/images/{image_id}/revert", response_model=ImageOut)
async def revert_image(image_id: int, body: RevertIn, session: SessionDep, services: ServicesDep) -> ImageOut:
    """Bring back an earlier version of the image; the text follows when that version shows something else."""
    before = snapshot(image_or_404(session, image_id))
    try:
        restored = services.images.revert(image_id, body.index)
    except IndexError as exc:
        raise HTTPException(404, "No such version.") from exc
    return await _follow(services, restored, before)


# -- export -------------------------------------------------------------------------------


def _check_platform(platform: str) -> Platform:
    if platform not in PLATFORMS:
        raise HTTPException(404, f"Unknown platform. Use one of: {', '.join(PLATFORMS)}.")
    return platform  # type: ignore[return-value]


@router.get("/projects/{project_id}/export/{platform}")
def export_bundle(project_id: int, platform: str, session: SessionDep, services: ServicesDep) -> Response:
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post before exporting it.")
    persona = session.get(Persona, project.persona_id)
    images = project_images(session, project_id)
    name, data = build_bundle(
        project,
        images,
        services.storage.image_dir(project_id),
        _check_platform(platform),
        author=(persona.display_name or persona.name) if persona else "",
    )
    headers = {"Content-Disposition": f'attachment; filename="{name}"'}
    if missing := missing_alt(project, images):
        # A warning, never a failure: the README says it too, and the export dialog shows it before the download.
        log.warning("Exporting project %s with %d image(s) without alt text: %s", project_id, len(missing), ", ".join(missing))
        headers["X-Missing-Alt"] = ",".join(missing)
    return Response(data, media_type="application/zip", headers=headers)


@router.get("/projects/{project_id}/download/{fmt}")
def download_document(project_id: int, fmt: DocumentFormat, session: SessionDep, services: ServicesDep) -> Response:
    """The whole article as one file: PDF, Word (also for Google Docs) or a self-contained web page."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post before exporting it.")
    persona = session.get(Persona, project.persona_id)
    name, data = build_document(
        project,
        project_images(session, project_id),
        services.storage.image_dir(project_id),
        fmt,
        author=(persona.display_name or persona.name) if persona else "",
    )
    return Response(data, media_type=MEDIA_TYPES[fmt], headers={"Content-Disposition": f'attachment; filename="{name}"'})


@router.get("/projects/{project_id}/copy/{platform}", response_model=CopyHtmlOut)
def export_copy_html(project_id: int, platform: str, session: SessionDep, services: ServicesDep) -> CopyHtmlOut:
    project = project_or_404(session, project_id)
    html = copy_html(project, project_images(session, project_id), services.storage.image_dir(project_id), _check_platform(platform))
    return CopyHtmlOut(html=html)


@router.get("/projects/{project_id}/export/{platform}/images", response_model=list[PasteImageOut])
def export_paste_images(project_id: int, platform: str, session: SessionDep, services: ServicesDep) -> list[PasteImageOut]:
    """The post's pictures in reading order, for pasting one by one (with their captions as published)."""
    project = project_or_404(session, project_id)
    checked = _check_platform(platform)
    steps = paste_steps(project, project_images(session, project_id), services.storage.image_dir(project_id))
    return [
        PasteImageOut(**asdict(step), png_url=f"/api/projects/{project_id}/export/{checked}/images/{step.slot_id}.png") for step in steps
    ]


@router.get("/projects/{project_id}/export/{platform}/images/{slot_id}.png")
def export_paste_png(project_id: int, platform: str, slot_id: str, session: SessionDep, services: ServicesDep) -> Response:
    project_or_404(session, project_id)
    png = paste_png(project_images(session, project_id), services.storage.image_dir(project_id), _check_platform(platform), slot_id)
    if png is None:
        raise HTTPException(404, "That image has no picture yet.")
    return Response(png, media_type="image/png", headers={"Cache-Control": "no-store"})


@router.get("/projects/{project_id}/linkedin-post", response_model=LinkedInPostOut)
def get_linkedin_post(project_id: int, session: SessionDep) -> LinkedInPostOut:
    """The saved Claude-written feed post, or a template built from the article."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post first.")
    text, by_claude = linkedin_post(project)
    return LinkedInPostOut(text=text, characters=len(text), written_by="claude" if by_claude else "template")


@router.post("/projects/{project_id}/linkedin-post", response_model=LinkedInPostOut)
async def create_linkedin_post(project_id: int, session: SessionDep, services: ServicesDep) -> LinkedInPostOut:
    """Have Claude write the LinkedIn feed post in the persona's voice (replaces any saved one)."""
    project_or_404(session, project_id)
    try:
        text = await write_linkedin_post(llm=services.llm, settings=services.settings, engine=services.engine, project_id=project_id)
    except (WriterError, LLMError) as exc:
        raise HTTPException(422, str(exc)) from exc
    return LinkedInPostOut(text=text, characters=len(text), written_by="claude")
