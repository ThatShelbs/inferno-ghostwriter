"""Background jobs with live progress.

Long LLM work (voice synthesis, article generation, image redraws) runs as an
asyncio task. Status is persisted in the ``job`` table; fine-grained events
(progress, streamed draft text) are kept in memory and replayed to any SSE
subscriber, so a browser that reconnects mid-job catches up.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass, field
from functools import partial
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, select

from inferno_ghostwriter.db import Job, utcnow
from inferno_ghostwriter.llm.ledger import UsageLedger, using

log = logging.getLogger(__name__)

# What a job the author stopped says. It ends as "failed" with ``result = {"stopped": True}``, so everything that follows a
# job sees it end, and whoever words the outcome can tell a stop from a failure.
STOPPED = "Stopped."
# How long a stop request waits for the job to clean up before it answers (the clean-up goes on regardless).
STOP_WAIT_S = 15.0


@dataclass
class _Channel:
    events: list[dict[str, Any]] = field(default_factory=list)
    changed: asyncio.Event = field(default_factory=asyncio.Event)
    done: bool = False

    def push(self, event_type: str, data: Any) -> None:
        self.events.append({"seq": len(self.events), "type": event_type, "data": data})
        self.changed.set()


class JobContext:
    """Handed to a job function so it can report progress and stream output."""

    def __init__(self, manager: JobManager, job_id: str) -> None:
        self._manager = manager
        self.job_id = job_id
        self.usage: dict[str, int] = {}

    async def progress(self, fraction: float, message: str) -> None:
        fraction = max(0.0, min(1.0, fraction))
        self._manager._update(self.job_id, progress=fraction, message=message)
        self._manager._channel(self.job_id).push("progress", {"progress": fraction, "message": message})

    async def emit(self, event_type: str, data: Any) -> None:
        self._manager._channel(self.job_id).push(event_type, data)

    def add_usage(self, usage: dict[str, int]) -> None:
        for key, value in usage.items():
            self.usage[key] = self.usage.get(key, 0) + int(value or 0)


JobFn = Callable[[JobContext], Awaitable[dict[str, Any] | None]]


class JobManager:
    def __init__(self, engine: Engine, *, inline: bool = False) -> None:
        self.engine = engine
        # Inline mode awaits the job before returning (deterministic tests).
        self.inline = inline
        self._channels: dict[str, _Channel] = {}
        # The images a running job is drawing (in memory: after a restart those jobs are failed anyway).
        self._images: dict[str, list[int]] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._stopping: set[str] = set()
        # Tidies up after a stopped job (e.g. images it had still to draw), before anyone hears that it ended.
        self.on_stopped: Callable[[Job], None] | None = None
        self._mark_interrupted()

    async def start(
        self,
        kind: str,
        fn: JobFn,
        *,
        persona_id: int | None = None,
        project_id: int | None = None,
        image_ids: list[int] | None = None,
    ) -> Job:
        """Start ``fn`` as a job. ``image_ids`` names the images it draws, so their cards show them busy (``images_in_progress``)."""
        with Session(self.engine) as session:
            job = Job(kind=kind, persona_id=persona_id, project_id=project_id)
            session.add(job)
            session.commit()
            session.refresh(job)
        self._channels[job.id] = _Channel()
        if image_ids:
            self._images[job.id] = list(image_ids)
        if self.inline:
            await self._run(job.id, fn)
        else:
            task = asyncio.create_task(self._run(job.id, fn))
            self._tasks[job.id] = task
            task.add_done_callback(partial(self._forget, job.id))
        return self.get(job.id)

    def _forget(self, job_id: str, _task: asyncio.Task[None]) -> None:
        self._tasks.pop(job_id, None)

    async def stop(self, job_id: str) -> Job:
        """Stop a running job: its model calls are cancelled, the job function tidies up after itself, and the job ends
        as stopped. A job that already ended is left as it is."""
        task = self._tasks.get(job_id)
        if task is not None and not task.done():
            self._stopping.add(job_id)
            task.cancel()
            await asyncio.wait({task}, timeout=STOP_WAIT_S)
            if task.done() and self.get(job_id).status in ("queued", "running"):
                self._end_stopped(job_id, {})  # cancelled before its first step: ``_run`` never started
                self._close(job_id)
        return self.get(job_id)

    def get(self, job_id: str) -> Job:
        with Session(self.engine) as session:
            job = session.get(Job, job_id)
            if job is None:
                raise KeyError(job_id)
            return job

    def active_for(
        self, *, persona_id: int | None = None, project_id: int | None = None, kinds: tuple[str, ...] | None = None
    ) -> list[Job]:
        with Session(self.engine) as session:
            query = select(Job).where(Job.status.in_(["queued", "running"]))  # type: ignore[attr-defined]
            if kinds is not None:
                query = query.where(Job.kind.in_(kinds))  # type: ignore[attr-defined]
            if persona_id is not None:
                query = query.where(Job.persona_id == persona_id)
            if project_id is not None:
                query = query.where(Job.project_id == project_id)
            return list(session.exec(query))

    def images_in_progress(self, project_id: int) -> list[tuple[Job, list[int], dict[int, str]]]:
        """The project's running image jobs, each with the images it has still to finish (an ``image_ready`` event
        marks one finished, so a bulk redraw frees each card as its image is done) and each one's latest stage
        (``image_progress`` events: "Judging")."""
        out: list[tuple[Job, list[int], dict[int, str]]] = []
        for job in self.active_for(project_id=project_id):
            ids = self._images.get(job.id)
            if not ids:
                continue
            events = self._channel(job.id).events
            ready = {e["data"].get("image_id") for e in events if e["type"] == "image_ready"}
            stages = {e["data"]["image_id"]: str(e["data"].get("message") or "") for e in events if e["type"] == "image_progress"}
            left = [i for i in ids if i not in ready]
            if left:
                out.append((job, left, {i: stages[i] for i in left if i in stages}))
        return out

    async def events(self, job_id: str, after: int = -1) -> AsyncIterator[dict[str, Any]]:
        """Yield events with seq > ``after`` until the job finishes."""
        channel = self._channels.get(job_id)
        if channel is None:
            # Job from a previous run (or unknown): report its final status once.
            job = self.get(job_id)
            yield {"seq": 0, "type": "status", "data": _status_payload(job)}
            return
        cursor = after + 1
        while True:
            while cursor < len(channel.events):
                yield channel.events[cursor]
                cursor += 1
            if channel.done:
                return
            channel.changed.clear()
            await channel.changed.wait()

    async def shutdown(self) -> None:
        tasks = list(self._tasks.values())
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    # -- internals -------------------------------------------------------

    async def _run(self, job_id: str, fn: JobFn) -> None:
        ctx = JobContext(self, job_id)
        channel = self._channel(job_id)
        ledger = UsageLedger()
        self._update(job_id, status="running")
        channel.push("status", {"status": "running"})
        try:
            with using(ledger):
                result = await fn(ctx)
        except asyncio.CancelledError:
            if job_id in self._stopping:
                self._end_stopped(job_id, _usage(ctx, ledger))
            else:
                self._update(job_id, status="failed", error="Cancelled", usage=_usage(ctx, ledger))
            raise
        except Exception as exc:
            log.exception("Job %s failed", job_id)
            self._update(job_id, status="failed", error=_friendly_error(exc), usage=_usage(ctx, ledger))
        else:
            self._update(job_id, status="succeeded", progress=1.0, result=result or {}, usage=_usage(ctx, ledger))
        finally:
            self._close(job_id)

    def _end_stopped(self, job_id: str, usage: dict[str, Any]) -> None:
        if self.on_stopped is not None:
            try:
                self.on_stopped(self.get(job_id))
            except Exception:
                log.exception("Tidying up after stopped job %s failed", job_id)
        self._update(job_id, status="failed", error=STOPPED, result={"stopped": True}, usage=usage)

    def _close(self, job_id: str) -> None:
        """Tell every follower how the job ended."""
        self._stopping.discard(job_id)
        self._images.pop(job_id, None)
        channel = self._channel(job_id)
        channel.push("status", _status_payload(self.get(job_id)))
        channel.done = True
        channel.changed.set()

    def _channel(self, job_id: str) -> _Channel:
        return self._channels.setdefault(job_id, _Channel())

    def _update(self, job_id: str, **fields: Any) -> None:
        with Session(self.engine) as session:
            job = session.get(Job, job_id)
            if job is None:
                return
            for key, value in fields.items():
                setattr(job, key, value)
            job.updated_at = utcnow()
            session.add(job)
            session.commit()

    def _mark_interrupted(self) -> None:
        with Session(self.engine) as session:
            stale = session.exec(select(Job).where(Job.status.in_(["queued", "running"])))  # type: ignore[attr-defined]
            for job in stale:
                job.status = "failed"
                job.error = "Interrupted because Inferno Ghostwriter was restarted."
                session.add(job)
            session.commit()


def _usage(ctx: JobContext, ledger: UsageLedger) -> dict[str, Any]:
    """The job's plain totals, plus who answered (``by_model``) when any call went through the router."""
    usage: dict[str, Any] = dict(ctx.usage)
    if ledger.rows:
        usage["by_model"] = ledger.summary()
    return usage


def _status_payload(job: Job) -> dict[str, Any]:
    return {"status": job.status, "error": job.error, "result": job.result, "progress": job.progress}


def _friendly_error(exc: Exception) -> str:
    message = str(exc) or exc.__class__.__name__
    return message[:2000]
