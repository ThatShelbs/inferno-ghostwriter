from __future__ import annotations

import asyncio
from collections.abc import Coroutine, Iterator
from typing import Annotated, Any

from fastapi import Depends, HTTPException, Request
from sqlmodel import Session

from inferno_ghostwriter.db import Persona, Project, ProjectImage, ProjectReference, Sample
from inferno_ghostwriter.services import Services


def get_services(request: Request) -> Services:
    return request.app.state.services  # type: ignore[no-any-return]


ServicesDep = Annotated[Services, Depends(get_services)]


def get_session(services: ServicesDep) -> Iterator[Session]:
    with Session(services.engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


# How often a request that waits for a model checks whether the page is still there.
CONNECTED_CHECK_S = 0.5


async def while_connected[T](request: Request, work: Coroutine[Any, Any, T]) -> T:
    """Run ``work`` for as long as the page waits for it: when the author presses Stop the browser drops the request, and
    the model call is cancelled instead of finishing (and changing the post) behind their back."""
    task = asyncio.ensure_future(work)
    try:
        while not (await asyncio.wait({task}, timeout=CONNECTED_CHECK_S))[0]:
            if await request.is_disconnected():
                raise HTTPException(499, "Stopped.")
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def persona_or_404(session: Session, persona_id: int) -> Persona:
    persona = session.get(Persona, persona_id)
    if persona is None:
        raise HTTPException(404, "Persona not found.")
    return persona


def sample_or_404(session: Session, sample_id: int) -> Sample:
    sample = session.get(Sample, sample_id)
    if sample is None:
        raise HTTPException(404, "Sample not found.")
    return sample


def project_or_404(session: Session, project_id: int) -> Project:
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project not found.")
    return project


def image_or_404(session: Session, image_id: int) -> ProjectImage:
    image = session.get(ProjectImage, image_id)
    if image is None:
        raise HTTPException(404, "Image not found.")
    return image


def reference_or_404(session: Session, reference_id: int) -> ProjectReference:
    reference = session.get(ProjectReference, reference_id)
    if reference is None:
        raise HTTPException(404, "Reference not found.")
    return reference
