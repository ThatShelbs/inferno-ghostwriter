"""Job status and live progress over Server-Sent Events."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException
from sse_starlette.sse import EventSourceResponse

from inferno_ghostwriter.api.deps import ServicesDep
from inferno_ghostwriter.api.schemas import JobOut
from inferno_ghostwriter.writer import TEXT_JOBS

router = APIRouter(prefix="/api")

# Jobs the author can stop: everything that works on one post. Each leaves the post whole when it is cancelled (what was
# finished is kept, a half-made change is taken back). Setup, persona and series-wide jobs are not on the list.
STOPPABLE = (
    *TEXT_JOBS,
    "redraw_image",
    "edit_image",
    "redraw_images",
    "image_text",
    "read_upload",
    "fill_examples",
)


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, services: ServicesDep) -> JobOut:
    try:
        return JobOut(**services.jobs.get(job_id).model_dump())
    except KeyError as exc:
        raise HTTPException(404, "Job not found.") from exc


@router.post("/jobs/{job_id}/stop", response_model=JobOut)
async def stop_job(job_id: str, services: ServicesDep) -> JobOut:
    """Stop a job that is working on a post. One that has already ended is returned as it ended."""
    try:
        job = services.jobs.get(job_id)
    except KeyError as exc:
        raise HTTPException(404, "Job not found.") from exc
    if job.kind not in STOPPABLE:
        raise HTTPException(409, "This cannot be stopped once it has started.")
    return JobOut(**(await services.jobs.stop(job_id)).model_dump())


@router.get("/jobs/{job_id}/events")
async def job_events(job_id: str, services: ServicesDep, after: int = -1) -> EventSourceResponse:
    try:
        services.jobs.get(job_id)
    except KeyError as exc:
        raise HTTPException(404, "Job not found.") from exc

    async def stream() -> AsyncIterator[dict[str, str]]:
        async for event in services.jobs.events(job_id, after=after):
            yield {"id": str(event["seq"]), "event": event["type"], "data": json.dumps(event["data"])}

    return EventSourceResponse(stream(), ping=15)
