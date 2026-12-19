"""Draw several of a post's images together: the one scheduler behind writing a post and *Redraw all*.

Three at a time (each image is a whole room of model calls), plus the closing meme, which never queues for a slot:
it is mostly drawn by code, and it should be under way while the opener is still being drawn and judged. Two kinds of
wait keep images that depend on each other right:

- **The closing meme waits for the opener's decision, not its picture.** When the opening image could be a meme (a
  meme sandwich), the meme waits until the opening room has ranked its pitches and said whether it opens with a meme
  (``signals.OpeningDecision``), then is told about it; both are drawn side by side from there. The decision is
  always released when the opener finishes, however it ends, so the meme can never wait forever.
- **An image that builds on another waits for that one's new picture** (``builds_on``), when both are in the run.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from inferno_ghostwriter.images.signals import OpeningDecision, ProgressSink, opening_decision

# Images drawn at once. Each backend caps its own calls (Claude Code 3 processes, ChatGPT 3, the API retries 429s), so
# this only stops a slow painting from holding back the images Claude draws meanwhile (round 6 of LOOP.md: 3 -> 5).
CONCURRENCY = 5
# The closing meme's slot id (``writer/pipeline.py`` always names it so).
CLOSING = "meme"


@dataclass(frozen=True)
class ImageJob:
    """One image to draw in a run."""

    image_id: int
    kind: str
    slot_id: str
    builds_on: str = ""


class EventSink(Protocol):
    async def emit(self, event_type: str, data: Any) -> None: ...


def stage_events(ctx: EventSink, image_id: int) -> ProgressSink:
    """A progress sink that streams one image's stages to a job as ``image_progress`` events."""

    async def sink(message: str, fraction: float) -> None:
        await ctx.emit("image_progress", {"image_id": image_id, "message": message, "progress": round(fraction, 2)})

    return sink


async def draw_images(
    jobs: Sequence[ImageJob],
    draw: Callable[[ImageJob], Awaitable[Any]],
    *,
    opener_may_be_meme: bool,
    on_ready: Callable[[ImageJob], Awaitable[None]] | None = None,
    after: Mapping[str, Iterable[str]] | None = None,
    concurrency: int = CONCURRENCY,
) -> None:
    """Run ``draw`` for every job, at most ``concurrency`` at once, in an order that respects their dependencies.

    ``opener_may_be_meme`` says whether the closing meme must hear from the opening image first (only matters when
    both are in the run). ``after`` adds waits by slot id (an experiment's side-by-side waits for its charts).
    ``on_ready`` runs when each image is done, failed or not. ``draw`` never needs to catch: an error in one image
    still releases everything waiting for it, then is raised once the run ends."""
    semaphore = asyncio.Semaphore(concurrency)
    base_of = {job.slot_id: job.builds_on for job in jobs}
    done = {job.slot_id: asyncio.Event() for job in jobs}

    def waits_for_base(job: ImageJob) -> bool:
        """The base is in this run and does not (through its own bases) wait for this image: no cycle, no deadlock."""
        seen, slot = {job.slot_id}, job.builds_on
        while slot in base_of:
            if slot in seen:
                return False
            seen.add(slot)
            slot = base_of[slot]
        return job.builds_on in base_of

    has_opener = any(job.kind == "hero" for job in jobs)
    decision = OpeningDecision()
    if not has_opener:
        decision.settle()  # nothing to wait for: the closer reads the saved opening image
    elif not opener_may_be_meme:
        decision.decide(meme=False)

    async def one(job: ImageJob) -> None:
        waits = [*(after or {}).get(job.slot_id, ())]
        if waits_for_base(job):
            waits.append(job.builds_on)
        closing = job.kind == "meme" and job.slot_id == CLOSING
        try:
            if closing:
                await decision.wait()
            for slot_id in waits:
                if slot_id in done and slot_id != job.slot_id:
                    await done[slot_id].wait()
            with opening_decision(decision if job.kind == "hero" or closing else None):
                if closing:
                    await draw(job)
                else:
                    async with semaphore:
                        await draw(job)
        finally:
            done[job.slot_id].set()
            if job.kind == "hero":
                decision.settle()
        if on_ready is not None:
            await on_ready(job)

    results = await asyncio.gather(*(one(job) for job in jobs), return_exceptions=True)
    for result in results:
        if isinstance(result, BaseException):
            raise result
