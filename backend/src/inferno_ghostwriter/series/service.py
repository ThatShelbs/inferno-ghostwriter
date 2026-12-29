"""Series jobs and bookkeeping: planning the outline, writing the parts (one after another or several at once), planning
the next part, grouping posts by hand, and keeping parts in order. See ``docs/series.md``."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from typing import Any

from sqlmodel import Session, select

from inferno_ghostwriter.db import Persona, Project, Series, utcnow
from inferno_ghostwriter.idealab.portfolio import format_portfolio, snapshot
from inferno_ghostwriter.idealab.service import author_context
from inferno_ghostwriter.jobs import JobContext
from inferno_ghostwriter.llm.base import LLMLimitError, LLMNotConfiguredError
from inferno_ghostwriter.repos import series as repo_series
from inferno_ghostwriter.series.context import format_series_material, load_view, parts_query
from inferno_ghostwriter.series.digest import ensure_digest, is_written
from inferno_ghostwriter.series.kinds import MAX_PARTS, kind_of
from inferno_ghostwriter.series.look import apply_dials, apply_look, clean_look, learn_template
from inferno_ghostwriter.series.outline import part_brief, plan_next, plan_outline
from inferno_ghostwriter.services import Services
from inferno_ghostwriter.writer import TEXT_JOBS, WriterError

log = logging.getLogger(__name__)

PLAN_JOB = "series_plan"
WRITE_JOB = "series_write"
NEXT_JOB = "series_next"
# Series-wide jobs (persona-scoped, never a post's text job); NEXT_JOB is also a text job of the part it plans.
SERIES_JOBS = (PLAN_JOB, WRITE_JOB, NEXT_JOB)
NEXT_TITLE = "Planning the next part…"


class SeriesError(RuntimeError):
    """Something the author can fix (shown as a 409/422)."""


# -- bookkeeping ---------------------------------------------------------------------------------------------------------


def parts_of(session: Session, series_id: int) -> list[Project]:
    return list(session.exec(parts_query(series_id)))


def renumber(session: Session, series_id: int, order: Sequence[int] | None = None) -> list[Project]:
    """Positions 1..n in ``order`` (project ids) or the current order. Commits."""
    parts = parts_of(session, series_id)
    if order is not None:
        rank = {pid: i for i, pid in enumerate(order)}
        parts.sort(key=lambda p: rank.get(p.id or 0, len(rank)))
    for i, part in enumerate(parts, 1):
        if part.series_position != i:
            part.series_position = i
            session.add(part)
    session.commit()
    return parts


def is_busy(services: Services, series: Series) -> bool:
    """A plan or write job is running for this series."""
    if series.status in ("planning", "writing") and series.job_id:
        try:
            return services.jobs.get(series.job_id).status in ("queued", "running")
        except KeyError:
            return False
    return False


def part_busy(services: Services, project_id: int) -> bool:
    return bool(services.jobs.active_for(project_id=project_id, kinds=TEXT_JOBS))


def max_parts(series: Series) -> int:
    """A series made from a course repository may have a Part 0 besides ten notebooks."""
    return repo_series.MAX_REPO_PARTS if series.repo else MAX_PARTS


def part_sources(series: Series, part: dict[str, Any], existing: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """A part's sources: the series' repository focused on the part's slice (kept as read while it is unchanged), plus
    any the author added to the part themselves. A series not made from a repository leaves them alone."""
    existing = list(existing or [])
    if not series.repo:
        return existing
    from inferno_ghostwriter.sources.service import normalize_sources  # it reads pages through the writer

    spec = repo_series.repo_source(series.repo, part)
    own = [s for s in existing if s.get("id") != repo_series.SOURCE_ID]
    kept = normalize_sources([spec], existing, storage=None, project_id=0)
    return [*kept, *own][:6]


def new_part(series: Series, part: dict[str, Any], position: int, *, current: dict[str, Any] | None = None) -> Project:
    """A planned (not yet written) post for one part of the outline."""
    assert series.id is not None
    title = str(part.get("title") or "").strip() or f"Part {position}"
    return Project(
        sources=part_sources(series, part),
        persona_id=series.persona_id,
        prompt=part_brief(part) or title,
        title=title[:120],
        dials=apply_dials(series.dials, part, kind=series.kind, look=series.look, template=series.template, current=current),
        brand_kit=apply_look(series.look, {}),
        series_id=series.id,
        series_position=position,
        series_part=part,
    )


def sync_unwritten(services: Services, session: Session, series: Series) -> None:
    """Carry the series' settings and look onto every part nobody has written yet (written parts keep theirs until the
    author applies the look to all parts)."""
    assert series.id is not None
    for part in parts_of(session, series.id):
        if is_written(part) or part.status == "generating" or (part.id and part_busy(services, part.id)):
            continue
        part.dials = apply_dials(series.dials, part.series_part, kind=series.kind, look=series.look, template=series.template)
        part.brand_kit = apply_look(series.look, part.brand_kit)
        part.sources = part_sources(series, part.series_part, part.sources)
        session.add(part)
    session.commit()


def apply_look_to_all(session: Session, series: Series) -> int:
    """The series look on every part, written ones included (their images take it at the next redraw)."""
    assert series.id is not None
    look = clean_look(series.look)
    count = 0
    for part in parts_of(session, series.id):
        part.brand_kit = apply_look(look, part.brand_kit)
        if look["enabled"] and look["opening_style"] not in ("", "auto"):
            part.dials = {**(part.dials or {}), "opening_style": look["opening_style"]}
        part.updated_at = utcnow()
        session.add(part)
        count += 1
    session.commit()
    return count


def settle_look(services: Services, series: Series, persona: Persona) -> None:
    """A new series with a matching look and no colours chosen gets one house scheme for all its parts (the least
    recently used for this author, as a single post would)."""
    from inferno_ghostwriter.images import palettes

    look = clean_look(series.look)
    if not look["enabled"] or look["ramp"] or len(look["brand_kit"].get("palette") or []) >= 3:
        series.look = look
        return
    chosen = palettes.choose(services.images.recent_schemes(persona))
    series.look = {**look, "ramp": chosen.ramp_id, "surface": look["surface"] or chosen.surface_id}


def group_posts(session: Session, *, project_ids: Sequence[int], title: str, kind: str, series: Series | None = None) -> Series:
    """Put existing posts into a (new or existing) series, in the order given, after any parts it already has."""
    rows = [session.get(Project, pid) for pid in project_ids]
    if any(r is None for r in rows):
        raise SeriesError("One of those posts no longer exists.")
    posts = [r for r in rows if r is not None]
    if any(p.variant is not None for p in posts):
        raise SeriesError("The posts of an A/B test cannot join a series.")
    personas = {p.persona_id for p in posts} | ({series.persona_id} if series else set())
    if len(personas) != 1:
        raise SeriesError("A series is written in one voice: pick posts of the same persona.")
    taken = [p for p in posts if p.series_id is not None and (series is None or p.series_id != series.id)]
    if taken:
        raise SeriesError(f'"{taken[0].title or "A post"}" is already in another series. Remove it from that one first.')
    if series is None:
        series = Series(persona_id=posts[0].persona_id, title=title.strip() or _title_from(posts), kind=kind_of(kind).id)
        series.part_count = max(len(posts), 2)
        session.add(series)
        session.commit()
        session.refresh(series)
    assert series.id is not None
    existing = [p for p in parts_of(session, series.id) if p.id not in set(project_ids)]
    for i, post in enumerate(posts, len(existing) + 1):
        post.series_id, post.series_position = series.id, i
        post.updated_at = utcnow()
        session.add(post)
    series.part_count = min(max_parts(series), max(series.part_count, len(existing) + len(posts)))
    series.updated_at = utcnow()
    session.add(series)
    session.commit()
    renumber(session, series.id)
    session.refresh(series)
    return series


def _title_from(posts: Sequence[Project]) -> str:
    first = posts[0].title.strip() if posts else ""
    return f"{first}: the series" if first else "Untitled series"


def remove_part(session: Session, project: Project) -> None:
    """Take a post out of its series: a planned part is deleted, a written post stays as a post of its own."""
    series_id = project.series_id
    if series_id is None:
        return
    if is_written(project) or project.markdown.strip():
        project.series_id, project.series_position, project.series_part = None, 0, {}
        project.updated_at = utcnow()
        session.add(project)
        session.commit()
    else:
        session.delete(project)
        session.commit()
    renumber(session, series_id)


def delete_series(session: Session, series: Series) -> None:
    """Delete the series: written posts stay as posts of their own, planned parts go."""
    assert series.id is not None
    for part in parts_of(session, series.id):
        if part.markdown.strip():
            part.series_id, part.series_position, part.series_part = None, 0, {}
            session.add(part)
        else:
            session.delete(part)
    session.delete(series)
    session.commit()


def fail_interrupted(engine: Any) -> None:
    """At startup: a plan or write that was running when the app stopped is over (jobs live in memory)."""
    with Session(engine) as session:
        for series in session.exec(select(Series).where(Series.status.in_(["planning", "writing"]))):  # type: ignore[attr-defined]
            series.status = "idle"
            series.error = "Interrupted because Inferno Ghostwriter was restarted. Start it again to carry on."
            session.add(series)
        for project in session.exec(select(Project).where(Project.series_id.is_not(None), Project.status == "generating")):  # type: ignore[union-attr]
            project.status = "error"
            project.error = "Interrupted because Inferno Ghostwriter was restarted."
            session.add(project)
        session.commit()


def _set(services: Services, series_id: int, **fields: Any) -> None:
    with Session(services.engine) as session:
        series = session.get(Series, series_id)
        if series is None:
            return
        for key, value in fields.items():
            setattr(series, key, value)
        series.updated_at = utcnow()
        session.add(series)
        session.commit()


# -- planning -----------------------------------------------------------------------------------------------------------


def _template_note(series: Series) -> str:
    template = series.template or {}
    if not template.get("enabled"):
        return ""
    sections = [s for s in template.get("sections") or [] if s.get("heading")]
    if sections:
        listed = "\n".join(f"  {i}. {s['heading']}" + (f": {s['role']}" if s.get("role") else "") for i, s in enumerate(sections, 1))
        return f"\nEvery part follows this recurring structure (put it in the bible's `recurring_structure` as is):\n{listed}\n"
    return "\nEvery part follows one recurring structure: write it in the bible's `recurring_structure`.\n"


async def run_plan(services: Services, series_id: int, ctx: JobContext, *, note: str = "") -> dict[str, Any]:
    """Plan (or re-plan) the parts nobody has written yet, around the ones already written."""
    try:
        await ctx.progress(0.05, "Reading what the series already has")
        with Session(services.engine, expire_on_commit=False) as session:
            series = session.get(Series, series_id)
            persona = session.get(Persona, series.persona_id) if series else None
            if series is None or persona is None:
                raise WriterError("This series no longer exists.")
            author = author_context(session, persona)
            portfolio = format_portfolio(snapshot(session, series.persona_id), limit=20)
            parts = parts_of(session, series_id)
        written = [p for p in parts if is_written(p)]
        remaining = series.part_count - len(written)
        if remaining < 1:
            raise WriterError("Every part is already written. Raise the number of parts to plan more.")
        gate = asyncio.Semaphore(3)

        async def read(project: Project) -> tuple[str, dict[str, Any]]:
            assert project.id is not None
            async with gate:
                return project.title, await ensure_digest(
                    services.engine, services.llm, services.settings, project.id, usage=ctx.add_usage
                ) or {}

        digests = list(await asyncio.gather(*(read(p) for p in written)))
        repo_map, repo_text = None, ""
        if series.repo:
            await ctx.progress(0.15, "Reading the repository")
            repo_map, repo_text, remaining = await _repo_context(services, series, remaining, written=len(written))
        await ctx.progress(0.25, f"Planning {remaining} parts")
        outline = await plan_outline(
            llm=services.llm,
            settings=services.settings,
            author=author,
            brief=series.brief or series.description or series.title,
            kind=series.kind,
            part_count=remaining,
            dials=series.dials or {},
            template_note=_template_note(series),
            written=digests,
            portfolio=portfolio,
            note=note,
            repo=repo_text,
            limit=max_parts(series),
            usage=ctx.add_usage,
        )
        planned_parts = [p.model_dump() for p in outline.parts]
        if repo_map is not None:
            planned_parts = repo_series.fit_parts(planned_parts, repo_map, series.repo, skip=len(written))
        await ctx.progress(0.85, "Laying out the parts")
        with Session(services.engine) as session:
            series = session.get(Series, series_id)
            persona = session.get(Persona, series.persona_id) if series else None
            if series is None or persona is None:
                raise WriterError("This series no longer exists.")
            if not series.title.strip() or not written:
                series.title = outline.title or series.title
            series.description = outline.description or series.description
            series.bible = outline.bible.model_dump()
            template = dict(series.template or {})
            if template.get("enabled") and not template.get("sections"):
                sections = [s.model_dump() for s in outline.bible.recurring_structure]
                if not sections and written:
                    sections = learn_template(written[0].markdown)
                template["sections"] = sections
                series.template = template
            settle_look(services, series, persona)
            # Unwritten parts are replaced by the new plan (a part being written right now is left alone).
            for part in parts_of(session, series_id):
                if not is_written(part) and not part.markdown.strip() and part.id and not part_busy(services, part.id):
                    session.delete(part)
            session.commit()
            kept = parts_of(session, series_id)
            if series.repo and repo_map is not None and series.repo.get("style") == "course_repo":
                series.part_count = len(kept) + len(planned_parts)
            for i, planned in enumerate(planned_parts, len(kept) + 1):
                session.add(new_part(series, planned, i))
            series.status, series.error = "idle", None
            series.updated_at = utcnow()
            session.add(series)
            session.commit()
            renumber(session, series_id)
        await ctx.progress(1.0, "Your series is planned")
        return {"series_id": series_id, "planned": len(outline.parts)}
    except Exception as exc:
        _set(services, series_id, status="idle", error=str(exc)[:2000])
        raise


async def _repo_context(services: Services, series: Series, remaining: int, *, written: int) -> tuple[Any, str, int]:
    """The repository a series is made from: its map, what the planner is told, and how many parts to plan (a course
    repo fixes that: one per notebook not yet written, after an optional Part 0)."""
    readers = services.sources.repos
    if readers is None:
        raise WriterError("Reading a repository is not set up here.")
    snapshot = await readers.store.open(str(series.repo.get("ref", "")))
    repo_map = await readers.store.scan(snapshot)
    text = repo_series.repo_note(repo_map, str(series.repo.get("style", "")))
    if series.repo.get("style") == "course_repo":
        notebooks = repo_series.ordered_notebooks(repo_map, series.repo.get("notebooks"))
        fixed = repo_series.fixed_parts(repo_map, notebooks, part0=bool(series.repo.get("part0", True)))
        if not fixed:
            raise WriterError("The repository has no notebooks to make parts from. Scan it again.")
        fixed = fixed[written:]
        if not fixed:
            raise WriterError("Every notebook already has its part. Scan the repository again to add new notebooks.")
        text += repo_series.fixed_note(fixed)
        remaining = len(fixed)
    return repo_map, text, remaining


# -- writing ------------------------------------------------------------------------------------------------------------


class _Parts:
    """Each part's progress, re-sent on the series job as ``part`` events (the page shows one row per part)."""

    def __init__(self, ctx: JobContext, rows: Sequence[Project]) -> None:
        self.ctx = ctx
        self.state: dict[int, dict[str, Any]] = {
            r.id: {"project_id": r.id, "position": r.series_position, "title": r.title, "status": "waiting", "progress": 0.0, "message": ""}
            for r in rows
            if r.id is not None
        }

    async def update(self, project_id: int, **fields: Any) -> None:
        self.state[project_id].update(fields)
        await self.ctx.emit("part", dict(self.state[project_id]))
        total = sum(1.0 if s["status"] in ("written", "failed", "skipped") else float(s["progress"]) for s in self.state.values())
        done = sum(1 for s in self.state.values() if s["status"] == "written")
        await self.ctx.progress(total / max(1, len(self.state)), f"Written {done} of {len(self.state)} parts")


async def _write_part(services: Services, parts: _Parts, project_id: int) -> tuple[str, Exception | None, str]:
    """Write one part as its own ``generate_post`` job and follow it. Returns (written | failed | skipped, error, message)."""
    active = services.jobs.active_for(project_id=project_id, kinds=TEXT_JOBS)
    if active and active[0].kind != "generate_post":
        await parts.update(project_id, status="skipped", message="Busy with another change")
        return "skipped", None, "Busy with another change"
    errors: list[Exception] = []
    if active:
        child = active[0].id
    else:
        child = (
            await services.jobs.start("generate_post", services.write_post_job(project_id, on_error=errors.append), project_id=project_id)
        ).id
    await parts.update(project_id, status="writing", job_id=child, message="Writing")
    async for event in services.jobs.events(child):
        if event["type"] == "progress":
            data = event["data"]
            await parts.update(project_id, progress=float(data.get("progress") or 0.0), message=str(data.get("message") or ""))
    job = services.jobs.get(child)
    if job.status == "succeeded":
        await parts.update(project_id, status="written", progress=1.0, message="Written")
        return "written", None, ""
    message = job.error or "The part could not be written."
    await parts.update(project_id, status="failed", message=message)
    return "failed", errors[0] if errors else None, message


def _stop_requested(services: Services, series_id: int) -> bool:
    with Session(services.engine) as session:
        series = session.get(Series, series_id)
        return series is None or series.stop_requested


def parallel_limit(services: Services) -> int:
    limit = max(1, services.settings.series_parallel)
    return min(limit, 2) if services.settings.claude_connection == "subscription" else limit


async def run_write(
    services: Services,
    series_id: int,
    ctx: JobContext,
    *,
    mode: str,
    project_ids: Sequence[int] | None = None,
    rewrite: bool = False,
) -> dict[str, Any]:
    """Write the series' unwritten parts (or the ones named): ``linear`` one after another, each reading the parts before
    it, pausing at the first failure; ``parallel`` a few at a time from the outline."""
    with Session(services.engine, expire_on_commit=False) as session:
        series = session.get(Series, series_id)
        if series is None:
            raise WriterError("This series no longer exists.")
        chosen = set(project_ids or [])
        # A part already being written (its own Write button) is followed, not started again.
        rows = [p for p in parts_of(session, series_id) if (not chosen or p.id in chosen) and (rewrite or not is_written(p))]
        series.status, series.error, series.stop_requested, series.build_mode = "writing", None, False, mode
        session.add(series)
        session.commit()
    ids = [r.id for r in rows if r.id is not None]
    parts = _Parts(ctx, rows)
    outcome: dict[int, str] = {}
    failures: list[str] = []
    stopped = False
    try:
        for pid in ids:
            await parts.update(pid, status="waiting")
        if mode == "parallel":
            gate = asyncio.Semaphore(parallel_limit(services))
            halt: list[str] = []

            async def one(pid: int) -> None:
                async with gate:
                    if halt or _stop_requested(services, series_id):
                        outcome[pid] = "skipped"
                        await parts.update(pid, status="skipped", message=halt[0] if halt else "Stopped")
                        return
                    status, error, message = await _write_part(services, parts, pid)
                    outcome[pid] = status
                    if status == "failed":
                        failures.append(message)
                        if isinstance(error, (LLMLimitError, LLMNotConfiguredError)):
                            halt.append(str(error))

            await asyncio.gather(*(one(pid) for pid in ids))
            stopped = bool(halt)
        else:
            for pid in ids:
                if _stop_requested(services, series_id):
                    stopped = True
                    break
                status, _error, message = await _write_part(services, parts, pid)
                outcome[pid] = status
                if status == "failed":
                    position = parts.state[pid]["position"]
                    failures.append(f"Part {position} could not be written: {message}")
                    stopped = True
                    break
    finally:
        remaining = [pid for pid in ids if outcome.get(pid) != "written"]
        error = failures[0] if failures else ("Stopped before every part was written." if stopped and remaining else None)
        _set(services, series_id, status="idle", error=error, stop_requested=False)
    written = [pid for pid, status in outcome.items() if status == "written"]
    if ids and not written and failures:
        raise WriterError(failures[0])
    return {
        "series_id": series_id,
        "written": written,
        "failed": [pid for pid, status in outcome.items() if status == "failed"],
        "skipped": [pid for pid, status in outcome.items() if status == "skipped"],
        "remaining": remaining,
    }


# -- the next part ------------------------------------------------------------------------------------------------------


def start_series_around(services: Services, session: Session, project: Project) -> Series:
    """A progression series around a post of its own (it becomes part 1), its look taken from the post's own."""
    assert project.id is not None
    if project.variant is not None:
        raise SeriesError("The posts of an A/B test cannot start a series.")
    look = clean_look({"enabled": True, "brand_kit": {k: v for k, v in (project.brand_kit or {}).items() if k != "palette" or len(v) >= 3}})
    kit = project.brand_kit or {}
    look["ramp"] = str(kit.get("ramp") or "") or _hero_ramp(services, project.id)
    look["surface"] = str(kit.get("surface") or "")
    look = clean_look(look)
    # The settings a next part shares with this one (its formula and article type are planned per part).
    shared = ("platform", "target_words", "humor", "audience", "topic", "include_code", "reference_count", "image_count", "opening_style")
    dials = {k: v for k, v in (project.dials or {}).items() if k in shared}
    series = Series(
        persona_id=project.persona_id,
        title=f"{project.title.strip() or 'Untitled'}: the series",
        kind="progression",
        brief=project.prompt,
        part_count=2,
        dials=dials,
        look=look,
    )
    session.add(series)
    session.commit()
    session.refresh(series)
    project.series_id, project.series_position = series.id, 1
    session.add(project)
    session.commit()
    return series


def _hero_ramp(services: Services, project_id: int) -> str:
    """The colour ramp the post's opening image was drawn in, so the next part matches it."""
    import json

    from inferno_ghostwriter.db import ProjectImage

    with Session(services.engine) as session:
        hero = session.exec(select(ProjectImage).where(ProjectImage.project_id == project_id, ProjectImage.slot_id == "hero")).first()
    try:
        spec = json.loads(hero.spec) if hero and hero.spec else {}
    except json.JSONDecodeError:
        spec = {}
    scheme = str(spec.get("scheme") or "") if isinstance(spec, dict) else ""
    return scheme.split(":", 1)[0] if ":" in scheme else ""


def add_planned_part(session: Session, series: Series, part: dict[str, Any] | None = None, *, title: str = "") -> Project:
    assert series.id is not None
    position = len(parts_of(session, series.id)) + 1
    if position > max_parts(series):
        raise SeriesError(f"A series has at most {max_parts(series)} parts.")
    part = dict(part or {})
    if title:
        part.setdefault("title", title)
    row = new_part(series, part, position)
    session.add(row)
    series.part_count = min(max_parts(series), max(series.part_count, position))
    series.updated_at = utcnow()
    session.add(series)
    session.commit()
    session.refresh(row)
    return row


async def run_next(services: Services, series_id: int, project_id: int, ctx: JobContext, *, note: str = "") -> dict[str, Any]:
    """Plan the part after the last one, from what the series has done so far, into the planned post ``project_id``."""
    await ctx.progress(0.1, "Reading the series so far")
    with Session(services.engine, expire_on_commit=False) as session:
        series = session.get(Series, series_id)
        project = session.get(Project, project_id)
        persona = session.get(Persona, series.persona_id) if series else None
        if series is None or project is None or persona is None:
            raise WriterError("This series no longer exists.")
        author = author_context(session, persona)
    try:
        view = await load_view(services.engine, services.llm, services.settings, project, usage=ctx.add_usage)
        if view is None:
            raise WriterError("This post is no longer in the series.")
        await ctx.progress(0.5, "Planning the next part")
        part = await plan_next(
            llm=services.llm,
            settings=services.settings,
            author=author,
            kind=series.kind,
            position=project.series_position,
            series_block=format_series_material(view),
            note=note,
            usage=ctx.add_usage,
        )
    except (Exception, asyncio.CancelledError):
        with Session(services.engine) as session:
            row = session.get(Project, project_id)
            if row is not None and row.title == NEXT_TITLE:
                row.title = f"Part {row.series_position}"
                session.add(row)
                session.commit()
        raise
    data = part.model_dump(exclude={"why"})
    if series.repo:
        try:
            repo_map, _text, _n = await _repo_context(services, series, 1, written=0)
            data = repo_series.fit_parts([data], repo_map, {**series.repo, "style": "package_course"})[0]
        except Exception:  # noqa: BLE001 - the next part still reads the whole repository
            log.info("Could not read the repository for the next part of series %s", series_id)
    with Session(services.engine) as session:
        row = session.get(Project, project_id)
        series = session.get(Series, series_id)
        if row is None or series is None:
            raise WriterError("This series no longer exists.")
        row.title = part.title[:120] or f"Part {row.series_position}"
        row.prompt = part_brief(data) or row.title
        row.series_part = data
        row.sources = part_sources(series, data, row.sources)
        row.dials = apply_dials(series.dials, data, kind=series.kind, look=series.look, template=series.template)
        row.brand_kit = apply_look(series.look, row.brand_kit)
        row.updated_at = utcnow()
        session.add(row)
        session.commit()
    await ctx.progress(1.0, "The next part is planned")
    return {"series_id": series_id, "project_id": project_id, "why": part.why}
