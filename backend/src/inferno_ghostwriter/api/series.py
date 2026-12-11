"""Series: posts that belong together. Plan a whole series, group posts by hand, write the parts, plan the next one."""

from __future__ import annotations

from collections import defaultdict

from fastapi import APIRouter, HTTPException
from sqlmodel import Session, col, select

from inferno_ghostwriter.api.deps import ServicesDep, SessionDep, persona_or_404, project_or_404
from inferno_ghostwriter.api.image_room import image_url
from inferno_ghostwriter.api.schemas import (
    JobOut,
    NextPartCreated,
    NextPartIn,
    SeriesCreate,
    SeriesCreated,
    SeriesKindOut,
    SeriesLink,
    SeriesLook,
    SeriesOrderIn,
    SeriesOut,
    SeriesPartIn,
    SeriesPartOut,
    SeriesPartPlan,
    SeriesPartUpdate,
    SeriesPlanIn,
    SeriesRepoOut,
    SeriesSummary,
    SeriesTemplate,
    SeriesUpdate,
    SeriesWriteIn,
)
from inferno_ghostwriter.db import Persona, Project, ProjectImage, Series, utcnow
from inferno_ghostwriter.repos.series import clean_repo
from inferno_ghostwriter.series import service
from inferno_ghostwriter.series.digest import is_written
from inferno_ghostwriter.series.kinds import KINDS, MAX_PARTS, kind_of
from inferno_ghostwriter.series.look import clean_look, default_template
from inferno_ghostwriter.series.outline import part_brief
from inferno_ghostwriter.services import Services
from inferno_ghostwriter.voice import current_voice_profile
from inferno_ghostwriter.writer import TEXT_JOBS

router = APIRouter(prefix="/api")


# -- helpers ------------------------------------------------------------------------------------------------------------


def series_or_404(session: Session, series_id: int) -> Series:
    series = session.get(Series, series_id)
    if series is None:
        raise HTTPException(404, "Series not found")
    return series


def _link(series: Series, parts: list[Project], project_id: int) -> SeriesLink:
    assert series.id is not None
    ids = [p.id for p in parts]
    i = ids.index(project_id) if project_id in ids else -1
    return SeriesLink(
        id=series.id,
        title=series.title,
        kind=kind_of(series.kind).id,
        position=i + 1 if i >= 0 else 0,
        count=len(parts),
        prev_id=ids[i - 1] if i > 0 else None,
        next_id=ids[i + 1] if 0 <= i < len(ids) - 1 else None,
    )


def series_link(session: Session, project: Project) -> SeriesLink | None:
    """Where a post sits in its series (None when it is in none)."""
    if project.series_id is None or project.id is None:
        return None
    series = session.get(Series, project.series_id)
    if series is None:
        return None
    return _link(series, service.parts_of(session, project.series_id), project.id)


def series_links(session: Session) -> dict[int, SeriesLink]:
    """Every series part's link, for the posts list (one query for all)."""
    rows = session.exec(
        select(Project)
        .where(col(Project.series_id).is_not(None), col(Project.variant).is_(None))
        .order_by(col(Project.series_position), col(Project.id))
    ).all()
    by_series: dict[int, list[Project]] = defaultdict(list)
    for row in rows:
        assert row.series_id is not None
        by_series[row.series_id].append(row)
    out: dict[int, SeriesLink] = {}
    for series in session.exec(select(Series).where(col(Series.id).in_(list(by_series)))):
        assert series.id is not None
        parts = by_series[series.id]
        for part in parts:
            assert part.id is not None
            out[part.id] = _link(series, parts, part.id)
    return out


def hidden_from_posts(project: Project) -> bool:
    """A series part nobody has written yet is not a post in the Posts list (it lives on its series page)."""
    return project.series_id is not None and not project.markdown.strip() and project.status != "generating"


def _thumbnails(session: Session, project_ids: list[int]) -> dict[int, str]:
    if not project_ids:
        return {}
    heroes = session.exec(select(ProjectImage).where(col(ProjectImage.project_id).in_(project_ids), ProjectImage.slot_id == "hero")).all()
    return {h.project_id: url for h in heroes if (url := image_url(h))}


def _state(project: Project, services: Services) -> str:
    if project.status == "generating" or (project.id and services.jobs.active_for(project_id=project.id, kinds=("generate_post",))):
        return "writing"
    if is_written(project):
        return "written"
    if project.status == "error":
        return "error"
    return "planned"


def _plan(project: Project) -> SeriesPartPlan:
    data = {k: v for k, v in (project.series_part or {}).items() if k in SeriesPartPlan.model_fields}
    try:
        return SeriesPartPlan(**data)
    except ValueError:
        return SeriesPartPlan(title=project.title)


def part_out(project: Project, services: Services, thumb: str | None) -> SeriesPartOut:
    assert project.id is not None
    active = services.jobs.active_for(project_id=project.id, kinds=TEXT_JOBS)
    digest = project.series_digest or {}
    return SeriesPartOut(
        project_id=project.id,
        position=project.series_position,
        title=project.title,
        prompt=project.prompt,
        state=_state(project, services),  # type: ignore[arg-type]
        stage=project.stage,
        outcome=project.outcome,
        error=project.error,
        thumbnail_url=thumb,
        plan=_plan(project),
        covered=str(digest.get("summary") or "") if is_written(project) else "",
        taught=[str(t) for t in digest.get("taught") or []][:8] if is_written(project) else [],
        active_job_id=active[0].id if active else None,
        active_job_kind=active[0].kind if active else None,
        updated_at=project.updated_at,
    )


def _look(series: Series) -> SeriesLook:
    try:
        return SeriesLook(**clean_look(series.look))
    except ValueError:
        return SeriesLook()


def _template(series: Series) -> SeriesTemplate:
    try:
        return SeriesTemplate(**{**default_template(series.kind), **(series.template or {})})
    except ValueError:
        return SeriesTemplate()


def series_out(session: Session, series: Series, services: Services) -> SeriesOut:
    assert series.id is not None
    parts = service.parts_of(session, series.id)
    thumbs = _thumbnails(session, [p.id for p in parts if p.id is not None])
    persona = session.get(Persona, series.persona_id)
    busy = service.is_busy(services, series)
    return SeriesOut(
        id=series.id,
        persona_id=series.persona_id,
        persona_name=persona.name if persona else "",
        title=series.title,
        description=series.description,
        kind=kind_of(series.kind).id,
        brief=series.brief,
        part_count=series.part_count,
        dials=series.dials or {},
        look=_look(series),
        template=_template(series),
        bible=series.bible or {},
        build_mode="parallel" if series.build_mode == "parallel" else "linear",
        status=series.status if busy else "idle",
        job_id=series.job_id,
        error=series.error,
        stop_requested=series.stop_requested,
        parts=[part_out(p, services, thumbs.get(p.id or 0)) for p in parts],
        created_at=series.created_at,
        updated_at=series.updated_at,
        repo=_repo(series),
    )


def _repo(series: Series) -> SeriesRepoOut | None:
    repo = clean_repo(series.repo)
    if not repo:
        return None
    try:
        return SeriesRepoOut(**{k: v for k, v in repo.items() if k in SeriesRepoOut.model_fields})
    except ValueError:
        return None


def _check_idle(services: Services, series: Series) -> None:
    if service.is_busy(services, series):
        raise HTTPException(409, "This series is busy planning or writing. Wait for it to finish, or stop it.")


def _check_writable(session: Session, persona_id: int) -> None:
    persona = persona_or_404(session, persona_id)
    if current_voice_profile(session, persona_id) is None:
        raise HTTPException(422, f"Persona '{persona.name}' has no voice profile yet. Generate it first.")


def _part_of(session: Session, series: Series, project_id: int) -> Project:
    project = project_or_404(session, project_id)
    if project.series_id != series.id:
        raise HTTPException(404, "That post is not part of this series.")
    return project


async def _start_plan(services: Services, series: Series, note: str) -> str:
    assert series.id is not None
    series_id = series.id
    job = await services.jobs.start(
        service.PLAN_JOB, lambda ctx: service.run_plan(services, series_id, ctx, note=note), persona_id=series.persona_id
    )
    return job.id


def _mark(session: Session, series: Series, status: str) -> None:
    series.status, series.error, series.stop_requested = status, None, False
    series.updated_at = utcnow()
    session.add(series)
    session.commit()


# -- routes -------------------------------------------------------------------------------------------------------------


@router.get("/series/kinds", response_model=list[SeriesKindOut])
def series_kinds() -> list[SeriesKindOut]:
    return [
        SeriesKindOut(id=k.id, label=k.label, hint=k.hint, example=k.example, default_build_mode=k.default_build_mode)
        for k in KINDS.values()
    ]


@router.get("/series", response_model=list[SeriesSummary])
def list_series(session: SessionDep, services: ServicesDep) -> list[SeriesSummary]:
    names = {p.id: p.name for p in session.exec(select(Persona))}
    out = []
    for series in session.exec(select(Series).order_by(col(Series.updated_at).desc())):
        assert series.id is not None
        parts = service.parts_of(session, series.id)
        thumbs = _thumbnails(session, [p.id for p in parts if p.id is not None])
        written = sum(1 for p in parts if is_written(p))
        out.append(
            SeriesSummary(
                id=series.id,
                persona_id=series.persona_id,
                persona_name=names.get(series.persona_id, ""),
                title=series.title,
                description=series.description,
                kind=kind_of(series.kind).id,
                status=series.status if service.is_busy(services, series) else "idle",
                part_count=series.part_count,
                planned=len(parts),
                written=written,
                thumbnails=[thumbs[p.id] for p in parts if p.id in thumbs][:4],
                updated_at=series.updated_at,
            )
        )
    return out


@router.post("/series", response_model=SeriesCreated, status_code=201)
async def create_series(body: SeriesCreate, session: SessionDep, services: ServicesDep) -> SeriesCreated:
    kind = kind_of(body.kind)
    if body.project_ids:
        if len(set(body.project_ids)) < 2:
            raise HTTPException(422, "Pick at least two posts to group into a series.")
        try:
            series = service.group_posts(session, project_ids=body.project_ids, title=body.title, kind=kind.id)
        except service.SeriesError as exc:
            status = 409 if "already in another series" in str(exc) else 422
            raise HTTPException(status, str(exc)) from exc
        series.brief = body.brief.strip()
        series.template = {**default_template(kind.id), **(body.template.model_dump() if body.template else {})}
        series.look = clean_look({**body.look.model_dump(), "enabled": False} if body.look == SeriesLook() else body.look.model_dump())
        series.build_mode = body.build_mode or kind.default_build_mode
        session.add(series)
        session.commit()
        session.refresh(series)
        return SeriesCreated(series=series_out(session, series, services))
    if len(body.brief.strip()) < 3:
        raise HTTPException(422, "Describe the series you want in a sentence or two.")
    if body.persona_id is not None:
        persona = persona_or_404(session, body.persona_id)
    else:
        active = session.exec(select(Persona).where(Persona.is_active == True)).first()  # noqa: E712
        if active is None:
            raise HTTPException(422, "Create a persona and turn it on first.")
        persona = active
    assert persona.id is not None
    if body.plan:
        _check_writable(session, persona.id)
    series = Series(
        persona_id=persona.id,
        title=body.title.strip(),
        kind=kind.id,
        brief=body.brief.strip(),
        part_count=body.part_count,
        dials=body.dials.model_dump(exclude_none=True),
        look=clean_look(body.look.model_dump()),
        template={**default_template(kind.id), **(body.template.model_dump() if body.template else {})},
        build_mode=body.build_mode or kind.default_build_mode,
        status="planning" if body.plan else "idle",
    )
    session.add(series)
    session.commit()
    session.refresh(series)
    job_id = None
    if body.plan:
        job_id = await _start_plan(services, series, body.note)
        series.job_id = job_id
        session.add(series)
        session.commit()
    session.refresh(series)
    return SeriesCreated(series=series_out(session, series, services), job_id=job_id)


@router.get("/series/{series_id}", response_model=SeriesOut)
def get_series(series_id: int, session: SessionDep, services: ServicesDep) -> SeriesOut:
    return series_out(session, series_or_404(session, series_id), services)


@router.patch("/series/{series_id}", response_model=SeriesOut)
def update_series(series_id: int, body: SeriesUpdate, session: SessionDep, services: ServicesDep) -> SeriesOut:
    series = series_or_404(session, series_id)
    settings_changed = False
    if body.title is not None and body.title.strip():
        series.title = body.title.strip()
    if body.description is not None:
        series.description = body.description.strip()
    if body.brief is not None:
        series.brief = body.brief.strip()
    if body.kind is not None:
        series.kind = body.kind
        settings_changed = True
    if body.part_count is not None:
        series.part_count = max(body.part_count, len(service.parts_of(session, series_id)))
    if body.dials is not None:
        series.dials = body.dials.model_dump(exclude_none=True)
        settings_changed = True
    if body.look is not None:
        series.look = clean_look(body.look.model_dump())
        settings_changed = True
    if body.template is not None:
        series.template = body.template.model_dump()
        settings_changed = True
    if body.build_mode is not None:
        series.build_mode = body.build_mode
    series.updated_at = utcnow()
    session.add(series)
    session.commit()
    if settings_changed:
        service.sync_unwritten(services, session, series)
    session.refresh(series)
    return series_out(session, series, services)


@router.delete("/series/{series_id}", status_code=204)
def delete_series(series_id: int, session: SessionDep, services: ServicesDep) -> None:
    series = series_or_404(session, series_id)
    _check_idle(services, series)
    if any(p.id and service.part_busy(services, p.id) for p in service.parts_of(session, series_id) if not p.markdown.strip()):
        raise HTTPException(409, "A part of this series is being written. Wait for it to finish first.")
    service.delete_series(session, series)


@router.post("/series/{series_id}/outline", response_model=SeriesCreated, status_code=202)
async def plan_series(series_id: int, session: SessionDep, services: ServicesDep, body: SeriesPlanIn | None = None) -> SeriesCreated:
    """Plan (or re-plan) the parts nobody has written yet; written parts stay as they are."""
    series = series_or_404(session, series_id)
    _check_idle(services, series)
    _check_writable(session, series.persona_id)
    written = sum(1 for p in service.parts_of(session, series_id) if is_written(p))
    if written and series.part_count <= written:
        raise HTTPException(422, "Every part is already written. Raise the number of parts to plan more.")
    if not (series.brief or series.description or series.title).strip():
        raise HTTPException(422, "Describe the series first: what it is about and who it is for.")
    _mark(session, series, "planning")
    job_id = await _start_plan(services, series, (body or SeriesPlanIn()).note)
    series.job_id = job_id
    session.add(series)
    session.commit()
    session.refresh(series)
    return SeriesCreated(series=series_out(session, series, services), job_id=job_id)


@router.post("/series/{series_id}/parts", response_model=SeriesOut, status_code=201)
def add_part(series_id: int, body: SeriesPartIn, session: SessionDep, services: ServicesDep) -> SeriesOut:
    series = series_or_404(session, series_id)
    _check_idle(services, series)
    try:
        if body.project_id is not None:
            service.group_posts(session, project_ids=[body.project_id], title="", kind=series.kind, series=series)
        else:
            plan = body.plan or SeriesPartPlan()
            service.add_planned_part(session, series, plan.model_dump(), title=plan.title or "New part")
    except service.SeriesError as exc:
        raise HTTPException(409 if "already in another series" in str(exc) else 422, str(exc)) from exc
    session.refresh(series)
    return series_out(session, series, services)


@router.patch("/series/{series_id}/parts/{project_id}", response_model=SeriesOut)
def update_part(series_id: int, project_id: int, body: SeriesPartUpdate, session: SessionDep, services: ServicesDep) -> SeriesOut:
    """Edit what the outline asks of a part; an unwritten part's brief and settings follow."""
    series = series_or_404(session, series_id)
    project = _part_of(session, series, project_id)
    if service.part_busy(services, project_id):
        raise HTTPException(409, "Claude is working on this part. Wait for it to finish.")
    plan = body.plan.model_dump()
    project.series_part = plan
    if not project.markdown.strip():
        project.title = (plan["title"] or project.title)[:120]
        project.prompt = part_brief(plan) or project.prompt
        from inferno_ghostwriter.series.look import apply_dials, apply_look

        project.dials = apply_dials(series.dials, plan, kind=series.kind, look=series.look, template=series.template)
        project.brand_kit = apply_look(series.look, project.brand_kit)
    project.updated_at = utcnow()
    session.add(project)
    session.commit()
    session.refresh(series)
    return series_out(session, series, services)


@router.delete("/series/{series_id}/parts/{project_id}", response_model=SeriesOut)
def remove_part(series_id: int, project_id: int, session: SessionDep, services: ServicesDep) -> SeriesOut:
    """Take a part out: a written post stays as a post of its own; a planned part is deleted."""
    series = series_or_404(session, series_id)
    project = _part_of(session, series, project_id)
    if service.part_busy(services, project_id):
        raise HTTPException(409, "Claude is working on this part. Wait for it to finish.")
    service.remove_part(session, project)
    session.refresh(series)
    return series_out(session, series, services)


@router.put("/series/{series_id}/order", response_model=SeriesOut)
def reorder(series_id: int, body: SeriesOrderIn, session: SessionDep, services: ServicesDep) -> SeriesOut:
    series = series_or_404(session, series_id)
    _check_idle(services, series)
    current = {p.id for p in service.parts_of(session, series_id)}
    if set(body.project_ids) != current or len(body.project_ids) != len(current):
        raise HTTPException(422, "Send every part of the series exactly once.")
    service.renumber(session, series_id, body.project_ids)
    series.updated_at = utcnow()
    session.add(series)
    session.commit()
    session.refresh(series)
    return series_out(session, series, services)


@router.post("/series/{series_id}/write", response_model=JobOut, status_code=202)
async def write_series(series_id: int, session: SessionDep, services: ServicesDep, body: SeriesWriteIn | None = None) -> JobOut:
    """Write every part not written yet (or the ones named): one after another, or a few at once."""
    body = body or SeriesWriteIn()
    series = series_or_404(session, series_id)
    _check_idle(services, series)
    _check_writable(session, series.persona_id)
    parts = service.parts_of(session, series_id)
    if body.project_ids is not None and not set(body.project_ids) <= {p.id for p in parts}:
        raise HTTPException(422, "Some of those posts are not parts of this series.")
    todo = [p for p in parts if (body.project_ids is None or p.id in body.project_ids) and (body.rewrite or not is_written(p))]
    if not todo:
        raise HTTPException(422, "Every part is already written.")
    mode = body.mode or ("parallel" if series.build_mode == "parallel" else "linear")
    _mark(session, series, "writing")
    job = await services.jobs.start(
        service.WRITE_JOB,
        lambda ctx: service.run_write(services, series_id, ctx, mode=mode, project_ids=body.project_ids, rewrite=body.rewrite),
        persona_id=series.persona_id,
    )
    with Session(services.engine) as fresh:
        row = fresh.get(Series, series_id)
        if row is not None:
            row.job_id = job.id
            fresh.add(row)
            fresh.commit()
    return JobOut(**services.jobs.get(job.id).model_dump())


@router.post("/series/{series_id}/stop", response_model=SeriesOut)
def stop_series(series_id: int, session: SessionDep, services: ServicesDep) -> SeriesOut:
    """Stop after the parts being written now (nothing more is started)."""
    series = series_or_404(session, series_id)
    if service.is_busy(services, series):
        series.stop_requested = True
        session.add(series)
        session.commit()
        session.refresh(series)
    return series_out(session, series, services)


@router.post("/series/{series_id}/look/apply", response_model=SeriesOut)
def apply_look(series_id: int, session: SessionDep, services: ServicesDep) -> SeriesOut:
    """Give every part the series look, written ones included (their images take it at the next redraw)."""
    series = series_or_404(session, series_id)
    service.apply_look_to_all(session, series)
    session.refresh(series)
    return series_out(session, series, services)


async def _start_next(services: Services, session: Session, series: Series, note: str) -> NextPartCreated:
    assert series.id is not None
    _check_writable(session, series.persona_id)
    try:
        part = service.add_planned_part(session, series, {"title": service.NEXT_TITLE})
    except service.SeriesError as exc:
        raise HTTPException(422, str(exc)) from exc
    assert part.id is not None
    series_id, project_id = series.id, part.id
    job = await services.jobs.start(
        service.NEXT_JOB, lambda ctx: service.run_next(services, series_id, project_id, ctx, note=note), project_id=project_id
    )
    return NextPartCreated(series_id=series_id, project_id=project_id, job_id=job.id)


@router.post("/series/{series_id}/next", response_model=NextPartCreated, status_code=202)
async def next_part(series_id: int, session: SessionDep, services: ServicesDep, body: NextPartIn | None = None) -> NextPartCreated:
    """Plan one more part after the last, from what the series has done so far."""
    series = series_or_404(session, series_id)
    _check_idle(services, series)
    return await _start_next(services, session, series, (body or NextPartIn()).note)


@router.post("/projects/{project_id}/next", response_model=NextPartCreated, status_code=202)
async def next_after_post(project_id: int, session: SessionDep, services: ServicesDep, body: NextPartIn | None = None) -> NextPartCreated:
    """Write the next post after this one: a series is started around a post of its own (it becomes part 1)."""
    project = project_or_404(session, project_id)
    if not project.markdown.strip():
        raise HTTPException(422, "Write this post first, then plan the one after it.")
    if project.series_id is None:
        try:
            series = service.start_series_around(services, session, project)
        except service.SeriesError as exc:
            raise HTTPException(422, str(exc)) from exc
    else:
        series = series_or_404(session, project.series_id)
        _check_idle(services, series)
        parts = service.parts_of(session, project.series_id)
        if len(parts) >= MAX_PARTS:
            raise HTTPException(422, f"A series has at most {MAX_PARTS} parts.")
    return await _start_next(services, session, series, (body or NextPartIn()).note)
