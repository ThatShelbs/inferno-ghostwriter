"""References in a post: add more, redraw one, swap back an earlier version, or remove one."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from inferno_ghostwriter.api.deps import ServicesDep, SessionDep, project_or_404, reference_or_404
from inferno_ghostwriter.api.projects import _check_idle, _writable_persona, project_out
from inferno_ghostwriter.api.schemas import (
    AddReferenceUrlIn,
    EnrichIn,
    JobOut,
    ProjectOut,
    ReferenceRedrawIn,
    ReferenceVoiceOut,
    RevertIn,
)
from inferno_ghostwriter.db import Persona
from inferno_ghostwriter.voice import current_voice_profile
from inferno_ghostwriter.writer import WriterError
from inferno_ghostwriter.writer.dials import Dials, resolve
from inferno_ghostwriter.writer.examples import fill_missing_examples
from inferno_ghostwriter.writer.reference_url import add_reference_url
from inferno_ghostwriter.writer.references import enrich_post, redraw_reference, remove_reference, revert_reference
from inferno_ghostwriter.writer.voices import VOICE_KINDS, bench, catalog, context_for, same_person, suggestions

router = APIRouter(prefix="/api")


@router.post("/projects/{project_id}/references", response_model=JobOut, status_code=202)
async def add_references(project_id: int, session: SessionDep, services: ServicesDep, body: EnrichIn | None = None) -> JobOut:
    """Find and weave in more references (all of them, for a post written with references off)."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post before adding references.")
    _writable_persona(session, project.persona_id)
    _check_idle(services, project_id)
    body = body or EnrichIn()
    job = await services.jobs.start(
        "enrich_post",
        lambda ctx: enrich_post(
            engine=services.engine,
            llm=services.llm,
            settings=services.settings,
            links=services.links,
            project_id=project_id,
            count=body.count,
            kinds=list(body.kinds) if body.kinds else None,
            ctx=ctx,
        ),
        project_id=project_id,
    )
    return JobOut(**job.model_dump())


@router.post("/projects/{project_id}/references/url", response_model=JobOut, status_code=202)
async def add_reference_from_url(project_id: int, body: AddReferenceUrlIn, session: SessionDep, services: ServicesDep) -> JobOut:
    """Read a link the author pasted and work it into the post where it fits best."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post before adding references.")
    url = body.url.strip()
    if not url.lower().startswith(("http://", "https://")):
        raise HTTPException(422, "Paste a full web address that starts with http:// or https://.")
    _writable_persona(session, project.persona_id)
    _check_idle(services, project_id)
    job = await services.jobs.start(
        "add_reference_url",
        lambda ctx: add_reference_url(
            engine=services.engine,
            llm=services.llm,
            settings=services.settings,
            pages=services.pages,
            project_id=project_id,
            url=url,
            kind=body.kind,
            note=body.note,
            ctx=ctx,
        ),
        project_id=project_id,
    )
    return JobOut(**job.model_dump())


@router.post("/projects/{project_id}/examples", response_model=JobOut, status_code=202)
async def add_missing_examples(project_id: int, session: SessionDep, services: ServicesDep) -> JobOut:
    """Draw an image after every lead-in ("Here is the file:") that has nothing after it, for posts written before that was checked."""
    project = project_or_404(session, project_id)
    if not project.markdown:
        raise HTTPException(409, "Generate the post first.")
    _writable_persona(session, project.persona_id)
    _check_idle(services, project_id)
    job = await services.jobs.start(
        "fill_examples",
        lambda ctx: fill_missing_examples(engine=services.engine, images=services.images, project_id=project_id, ctx=ctx),
        project_id=project_id,
    )
    return JobOut(**job.model_dump())


@router.post("/references/{reference_id}/redraw", response_model=JobOut, status_code=202)
async def redraw(reference_id: int, session: SessionDep, services: ServicesDep, body: ReferenceRedrawIn | None = None) -> JobOut:
    """Find a different reference for the same spot (of another ``kind`` if given) and swap it into the text."""
    reference = reference_or_404(session, reference_id)
    project = project_or_404(session, reference.project_id)
    _writable_persona(session, project.persona_id)
    _check_idle(services, project.id or 0)
    body = body or ReferenceRedrawIn()
    kind = body.kind
    speaker = (body.speaker or "").strip()
    if (speaker or body.other_speaker) and (kind or reference.kind) not in VOICE_KINDS:
        raise HTTPException(422, "Only a quote or social post can be redrawn by person.")
    if (speaker or body.other_speaker) and reference.user_supplied:
        raise HTTPException(409, "This is a link you added yourself, so it always keeps its own author.")
    job = await services.jobs.start(
        "redraw_reference",
        lambda ctx: redraw_reference(
            engine=services.engine,
            llm=services.llm,
            settings=services.settings,
            links=services.links,
            pages=services.pages,
            reference_id=reference_id,
            kind=kind,
            speaker=speaker or None,
            other_speaker=body.other_speaker,
            ctx=ctx,
        ),
        project_id=project.id,
    )
    return JobOut(**job.model_dump())


@router.get("/projects/{project_id}/reference-voices", response_model=list[ReferenceVoiceOut])
def reference_voices(project_id: int, session: SessionDep, services: ServicesDep, q: str = "") -> list[ReferenceVoiceOut]:
    """People this post could quote, for the "Quote..." picker: its own bench first (topic match, rotation), then the catalog."""
    project = project_or_404(session, project_id)
    persona = session.get(Persona, project.persona_id)
    dials = (
        resolve(Dials(**(project.dials or {})), persona, project.prompt, default_revisions=services.settings.revision_passes)
        if persona
        else None
    )
    topic = dials.topic if dials else ""
    suggested: list[str] = []
    if persona is not None and not q.strip():
        context = context_for(services.engine, persona, project_id, seed=project_id)
        suggested = bench(topic=topic, text=project.markdown, kind="quote", context=context, size=12)
    return voices_out(suggested, topic=topic, query=q)


@router.get("/reference-voices", response_model=list[ReferenceVoiceOut])
def all_reference_voices(topic: str = "", q: str = "") -> list[ReferenceVoiceOut]:
    """The catalog of people quotes and social posts draw on, topic matches first (for the persona's favourites list)."""
    return voices_out([], topic=topic, query=q)


def voices_out(suggested: list[str], *, topic: str, query: str) -> list[ReferenceVoiceOut]:
    by_name = {v.name: v for v in catalog()}

    def one(name: str, *, picked: bool) -> ReferenceVoiceOut:
        voice = by_name.get(name)
        if voice is None:  # one of the author's favourites, not in the catalog
            return ReferenceVoiceOut(name=name, role="", topics=[], platforms=[], suggested=picked)
        return ReferenceVoiceOut(name=name, role=voice.role, topics=list(voice.topics), platforms=list(voice.platforms), suggested=picked)

    out = [one(n, picked=True) for n in suggested]
    out += [one(v.name, picked=False) for v in suggestions(topic, query=query) if not any(same_person(v.name, n) for n in suggested)]
    return out


@router.post("/references/{reference_id}/revert", response_model=ProjectOut)
def revert(reference_id: int, body: RevertIn, session: SessionDep, services: ServicesDep) -> ProjectOut:
    """Put an earlier version of this reference back into the post (undoable from the post's history)."""
    reference = reference_or_404(session, reference_id)
    project = project_or_404(session, reference.project_id)
    _check_idle(services, reference.project_id)
    voice_profile = current_voice_profile(session, project.persona_id)
    try:
        revert_reference(session, reference, project, body.index, voice_profile.baseline_stylometrics if voice_profile else None)
    except IndexError as exc:
        raise HTTPException(404, "No such version.") from exc
    except WriterError as exc:
        raise HTTPException(409, str(exc)) from exc
    session.commit()
    session.refresh(project)
    return project_out(session, project, services)


@router.delete("/references/{reference_id}", response_model=ProjectOut)
def remove(reference_id: int, session: SessionDep, services: ServicesDep) -> ProjectOut:
    """Take the reference out of the post; the sentence it was in reads as it did before."""
    reference = reference_or_404(session, reference_id)
    project = project_or_404(session, reference.project_id)
    _check_idle(services, reference.project_id)
    voice_profile = current_voice_profile(session, project.persona_id)
    remove_reference(session, reference, project, voice_profile.baseline_stylometrics if voice_profile else None)
    session.commit()
    session.refresh(project)
    return project_out(session, project, services)
