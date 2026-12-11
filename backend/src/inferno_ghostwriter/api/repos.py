"""From a repo: scan a repository (no model call), make a post or a series from it, show its figures, swap a post's
repo figure, and notice new notebooks in a course series. See ``docs/repos.md``."""

from __future__ import annotations

from datetime import UTC, datetime
from urllib.parse import quote

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse, Response
from sqlmodel import Session, select

from inferno_ghostwriter.api.deps import ServicesDep, SessionDep, image_or_404, persona_or_404, project_or_404
from inferno_ghostwriter.api.projects import _follow, create_project
from inferno_ghostwriter.api.schemas import (
    ImageOut,
    ProjectCreate,
    ProjectCreated,
    RepoDatasetOut,
    RepoFactsOut,
    RepoFigureIn,
    RepoFigureOut,
    RepoNotebookOut,
    RepoRescanOut,
    RepoScanIn,
    RepoScanOut,
    RepoStartIn,
    RepoStartOut,
    RepoStyleOut,
    SourceIn,
)
from inferno_ghostwriter.api.series import _check_idle, _check_writable, _start_plan, series_or_404, series_out
from inferno_ghostwriter.db import Persona, Series
from inferno_ghostwriter.repos import series as repo_series
from inferno_ghostwriter.repos.facts import github_ref
from inferno_ghostwriter.repos.reader import RepoReaders, all_figures, figure_data
from inferno_ghostwriter.repos.scan import Figure, RepoMap, suggest_style
from inferno_ghostwriter.repos.snapshot import RepoSnapshot
from inferno_ghostwriter.repos.styles import STYLES, RepoStyle
from inferno_ghostwriter.series import service as series_service
from inferno_ghostwriter.series.kinds import kind_of
from inferno_ghostwriter.series.look import clean_look, default_template
from inferno_ghostwriter.services import Services
from inferno_ghostwriter.sources.format import ready
from inferno_ghostwriter.sources.types import SourceError
from inferno_ghostwriter.writer.image_text import snapshot as image_snapshot

router = APIRouter(prefix="/api")

MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


def _readers(services: Services) -> RepoReaders:
    if services.sources.repos is None:
        raise HTTPException(503, "Reading repositories is not set up here.")
    return services.sources.repos


async def _open(services: Services, ref: str, *, history: bool = False) -> tuple[RepoSnapshot, RepoMap]:
    readers = _readers(services)
    try:
        snapshot = await readers.store.open(ref)
        return snapshot, await readers.store.scan(snapshot, history=history)
    except SourceError as exc:
        raise HTTPException(422, str(exc)) from exc


def figure_url(key: str, figure_id: str) -> str:
    return f"/api/repos/{key}/figure?id={quote(figure_id, safe='')}"


def _figure_out(key: str, figure: Figure | dict) -> RepoFigureOut:  # type: ignore[type-arg]
    data = figure.model_dump() if isinstance(figure, Figure) else dict(figure)
    return RepoFigureOut(
        id=data["id"],
        url=figure_url(key, data["id"]),
        notebook=data.get("notebook", ""),
        context=data.get("context", ""),
        alt=data.get("alt", ""),
        kind=data.get("kind_guess") or data.get("kind") or "chart",
        width=int(data.get("width") or 0),
        height=int(data.get("height") or 0),
    )


@router.get("/repo-styles", response_model=list[RepoStyleOut])
def repo_styles() -> list[RepoStyleOut]:
    return [RepoStyleOut(id=s.id, label=s.label, hint=s.hint, makes=s.makes, compare=s.compare) for s in STYLES.values()]


@router.post("/repos/scan", response_model=RepoScanOut)
async def scan_repo(body: RepoScanIn, services: ServicesDep) -> RepoScanOut:
    """What the repository holds and the likeliest way to write about it. No model call (a GitHub repo's public facts
    are one request to GitHub)."""
    snapshot, repo = await _open(services, body.ref)
    style, reason = suggest_style(repo)
    url = snapshot.ref if snapshot.kind == "github" else repo.meta.remote
    ref = github_ref(url)
    facts = await _readers(services).facts.fetch(ref) if ref is not None else None
    return RepoScanOut(
        key=snapshot.key,
        kind=snapshot.kind,
        ref=snapshot.ref,
        label=repo.label,
        title=repo.meta.title or repo.meta.name,
        about=(facts.description if facts and facts.description else "") or repo.meta.about,
        license=repo.meta.license or (facts.license if facts else ""),
        languages=repo.meta.languages,
        dependencies=repo.meta.dependencies[:16],
        agent_files=repo.meta.agent_files,
        file_count=repo.meta.file_count,
        notebooks=[
            RepoNotebookOut(
                path=n.path, title=n.title, number=n.number, summary=n.summary, headings=n.headings, figures=n.figures, datasets=n.datasets
            )
            for n in repo.notebooks
        ],
        figures=[_figure_out(snapshot.key, f) for f in repo.figures],
        datasets=[RepoDatasetOut(**d.model_dump(exclude={"sample"})) for d in repo.datasets],
        suggested=style,  # type: ignore[arg-type]
        reason=reason,
        facts=RepoFactsOut(**facts.model_dump(include=set(RepoFactsOut.model_fields))) if facts else None,
    )


@router.get("/repos/{key}/figure")
async def repo_figure(key: str, id: str, services: ServicesDep) -> Response:
    """A figure's picture (raster as is, SVG rendered to PNG so a page never runs a repository's SVG)."""
    readers = _readers(services)
    snapshot = readers.store.by_key(key)
    if snapshot is None:
        raise HTTPException(404, "That repository is no longer open. Scan it again.")
    repo = await readers.store.scan(snapshot)
    figure = repo.figure(id)
    path = snapshot.figure_file(figure) if figure is not None else None
    if path is None:
        raise HTTPException(404, "Figure not found.")
    suffix = path.suffix.lower()
    if suffix == ".svg":
        from inferno_ghostwriter.images.render import upload_to_png

        try:
            png, _w, _h = upload_to_png(path.read_bytes())
        except Exception as exc:
            raise HTTPException(404, "That figure could not be drawn.") from exc
        return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})
    if suffix not in MEDIA:
        raise HTTPException(404, "Figure not found.")
    return FileResponse(path, media_type=MEDIA[suffix], headers={"Cache-Control": "private, max-age=3600"})


def _default_brief(style: RepoStyle, repo: RepoMap) -> str:
    name = repo.meta.title or repo.label
    return {
        "intro": f"Introduce {name} ({repo.label}): what it is, who made it, who it is for, and how it differs from similar projects.",
        "build_story": f"How I built {name}: the idea, the decisions, the dead ends, and what I would do differently.",
        "package_course": f"A course on {name}: from the first steps to advanced use, one level per part.",
        "course_repo": f"A series from my course {name}, one part per notebook: {repo.meta.about}".strip(),
    }[style.id]


def _persona(session: Session, persona_id: int | None) -> Persona:
    if persona_id is not None:
        return persona_or_404(session, persona_id)
    active = session.exec(select(Persona).where(Persona.is_active == True)).first()  # noqa: E712
    if active is None:
        raise HTTPException(422, "Create a persona and turn it on first.")
    return active


@router.post("/repos/start", response_model=RepoStartOut, status_code=201)
async def start_from_repo(body: RepoStartIn, session: SessionDep, services: ServicesDep) -> RepoStartOut:
    """A post (intro, build story) or a planned series (package course, course notebooks) made from the repository."""
    style = STYLES[body.style]
    snapshot, repo = await _open(services, body.ref, history=style.history)
    persona = _persona(session, body.persona_id)
    assert persona.id is not None
    compare = style.compare if body.compare is None else body.compare
    brief = body.brief.strip() or _default_brief(style, repo)
    dials = {**style.dials, **body.dials.model_dump(exclude_none=True)}
    if style.makes == "post":
        created: ProjectCreated = await create_project(
            ProjectCreate(
                prompt=brief,
                persona_id=persona.id,
                dials=dials,  # type: ignore[arg-type]
                sources=[
                    SourceIn(
                        kind=snapshot.kind,
                        ref=snapshot.ref,
                        role=style.role,
                        style=style.id,
                        figures_off=body.figures_off,
                        compare=compare,
                    )
                ],
                generate=body.generate,
            ),
            session,
            services,
        )
        return RepoStartOut(project_id=created.project.id, job_id=created.job_id)

    if style.id == "course_repo" and not repo.notebooks:
        raise HTTPException(422, "No notebooks were found in that repository, so there are no parts to make. Try 'A course on a package'.")
    if body.generate:
        _check_writable(session, persona.id)
    notebooks = repo_series.ordered_notebooks(repo, body.notebooks) if style.id == "course_repo" else []
    if style.id == "course_repo" and body.notebooks is not None and not notebooks:
        raise HTTPException(422, "None of those notebooks are in the repository. Scan it again.")
    part_count = (len(notebooks) + (1 if body.part0 else 0)) if style.id == "course_repo" else (body.part_count or 5)
    kind = kind_of(style.series_kind)
    series = Series(
        persona_id=persona.id,
        title=body.title.strip() or (repo.meta.title or repo.label),
        kind=kind.id,
        brief=brief,
        part_count=max(2, part_count),
        dials=dials,
        look=clean_look({}),
        template=default_template(kind.id),
        build_mode="linear",
        status="planning" if body.generate else "idle",
        repo=repo_series.clean_repo(
            {
                "style": style.id,
                "ref": snapshot.ref,
                "label": repo.label,
                "part0": body.part0,
                "compare": compare,
                "notebooks": notebooks,
                "figures_off": body.figures_off,
                "scanned_at": datetime.now(UTC).isoformat(),
            }
        ),
    )
    session.add(series)
    session.commit()
    session.refresh(series)
    job_id = None
    if body.generate:
        job_id = await _start_plan(services, series, "")
        series.job_id = job_id
        session.add(series)
        session.commit()
    return RepoStartOut(series_id=series.id, job_id=job_id)


@router.get("/projects/{project_id}/repo-figures", response_model=list[RepoFigureOut])
async def project_repo_figures(project_id: int, session: SessionDep, services: ServicesDep) -> list[RepoFigureOut]:
    """The figures this post's repository offers for *Swap repo figure*: the part's own first, then the rest."""
    project = project_or_404(session, project_id)
    return [_figure_out(key, entry) for key, entry in await all_figures(_readers(services), ready(project.sources))]


@router.post("/images/{image_id}/repo-figure", response_model=ImageOut)
async def swap_repo_figure(image_id: int, body: RepoFigureIn, session: SessionDep, services: ServicesDep) -> ImageOut:
    """Show another of the repository's figures in this slot (the picture changes at once; a job reads it and matches
    the text around it, ``text_job_id``)."""
    image = image_or_404(session, image_id)
    if image.kind in ("hero", "meme"):
        raise HTTPException(422, "The opening image and the closing meme are always made by the app.")
    if services.jobs.active_for(project_id=image.project_id, kinds=("redraw_image",)) or image.status == "pending":
        raise HTTPException(409, "This image is being drawn. Wait for it to finish.")
    project = project_or_404(session, image.project_id)
    persona = persona_or_404(session, project.persona_id)
    found = await figure_data(_readers(services), ready(project.sources), body.asset)
    if found is None:
        raise HTTPException(404, "That figure is not in this post's repository any more. Scan the repository again.")
    data, entry, label = found
    before = image_snapshot(image)
    try:
        saved = services.images.save_repo_figure(image_id, data, entry, persona, source=label, how="Repo figure swapped")
    except Exception as exc:
        raise HTTPException(422, f"That figure could not be read as a picture ({type(exc).__name__}).") from exc
    return await _follow(services, saved, before, read_upload=True)


@router.post("/series/{series_id}/repo/rescan", response_model=RepoRescanOut)
async def rescan_series(series_id: int, session: SessionDep, services: ServicesDep) -> RepoRescanOut:
    """Read the series' repository again: a course gets a planned part for each new notebook (written parts are never
    changed), and notebooks that are gone are reported."""
    series = series_or_404(session, series_id)
    _check_idle(services, series)
    if not series.repo:
        raise HTTPException(422, "This series was not made from a repository.")
    _snapshot, repo = await _open(services, str(series.repo.get("ref", "")))
    parts = series_service.parts_of(session, series_id)
    have = {str((p.series_part or {}).get("notebook") or "") for p in parts}
    known = [n.path for n in repo.notebooks]
    added: list[str] = []
    if series.repo.get("style") == "course_repo":
        for path in known:
            if path in have or len(parts) + len(added) >= repo_series.MAX_REPO_PARTS:
                continue
            book = repo.notebook(path)
            assert book is not None
            part = {
                "title": book.title,
                "brief": book.summary or book.title,
                "covers": book.headings[:6],
                "notebook": path,
                "focus": [path],
            }
            series_service.add_planned_part(session, series, part)
            added.append(path)
    missing = sorted(p for p in have if p and p != repo_series.PART0 and p not in set(known))
    series.repo = {
        **series.repo,
        "notebooks": [*series.repo.get("notebooks", []), *added][: repo_series.MAX_REPO_PARTS],
        "scanned_at": datetime.now(UTC).isoformat(),
    }
    session.add(series)
    session.commit()
    series_service.sync_unwritten(services, session, series)
    session.refresh(series)
    return RepoRescanOut(series=series_out(session, series, services), added=added, missing=missing)
