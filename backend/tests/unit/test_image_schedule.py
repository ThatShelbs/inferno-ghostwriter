"""The shared image scheduler: the closing meme waits only for the opener's decision and never forever, images that
build on others wait for them, and room stages reach a progress sink."""

from __future__ import annotations

import asyncio

import pytest

from inferno_ghostwriter.images import signals
from inferno_ghostwriter.images.schedule import ImageJob, draw_images


def run(coro):  # type: ignore[no-untyped-def]
    return asyncio.run(coro)


def test_the_closing_meme_starts_once_the_opener_decides_and_hears_about_it() -> None:
    order: list[str] = []
    heard: list[str | None] = []

    async def draw(job: ImageJob) -> None:
        order.append(f"start {job.slot_id}")
        if job.kind == "hero":
            signals.announce_opening(meme=True, premise="the pie chart that ate the deck")
            await asyncio.sleep(0.05)  # still drawing, judging and refining
        else:
            heard.append(signals.opening_note())
        order.append(f"end {job.slot_id}")

    jobs = [ImageJob(1, "hero", "hero"), ImageJob(2, "meme", "meme")]
    run(draw_images(jobs, draw, opener_may_be_meme=True))
    assert order.index("start meme") < order.index("end hero")
    assert heard == ["a meme: the pie chart that ate the deck"]


def test_the_meme_never_waits_forever() -> None:
    drawn: list[str] = []

    async def draw(job: ImageJob) -> None:
        if job.kind == "hero":
            raise RuntimeError("the opener broke before deciding")
        drawn.append(job.slot_id)
        assert signals.opening_note() is None  # not told: the closer reads the saved opener instead

    jobs = [ImageJob(1, "hero", "hero"), ImageJob(2, "meme", "meme")]
    with pytest.raises(RuntimeError):
        run(asyncio.wait_for(draw_images(jobs, draw, opener_may_be_meme=True), 2))
    assert drawn == ["meme"]


def test_an_opener_that_cannot_be_a_meme_lets_the_closer_start_at_once() -> None:
    heard: list[str | None] = []
    gate = asyncio.Event()

    async def draw(job: ImageJob) -> None:
        if job.kind == "hero":
            await gate.wait()  # the opener never announces; the meme must not need it
        else:
            heard.append(signals.opening_note())
            gate.set()

    run(asyncio.wait_for(draw_images([ImageJob(1, "hero", "hero"), ImageJob(2, "meme", "meme")], draw, opener_may_be_meme=False), 2))
    assert heard == [""]


def test_an_image_waits_for_the_one_it_builds_on_and_a_cycle_never_deadlocks() -> None:
    order: list[str] = []

    async def draw(job: ImageJob) -> None:
        order.append(f"start {job.slot_id}")
        await asyncio.sleep(0.03 if job.slot_id == "a" else 0)
        order.append(f"end {job.slot_id}")

    run(draw_images([ImageJob(1, "chart", "a"), ImageJob(2, "chart", "b", builds_on="a")], draw, opener_may_be_meme=False))
    assert order.index("start b") > order.index("end a")

    order.clear()
    cycle = [ImageJob(1, "chart", "a", builds_on="b"), ImageJob(2, "chart", "b", builds_on="a")]
    run(asyncio.wait_for(draw_images(cycle, draw, opener_may_be_meme=False), 2))
    assert len(order) == 4


def test_stages_reach_the_sink_and_a_broken_sink_is_ignored() -> None:
    heard: list[tuple[str, float]] = []

    async def sink(message: str, fraction: float) -> None:
        heard.append((message, fraction))

    async def broken(message: str, fraction: float) -> None:
        raise RuntimeError("closed")

    async def go() -> None:
        await signals.stage(*signals.PITCHING)  # nobody listening: nothing happens
        token = signals.report_to(sink)
        await signals.stage(*signals.PITCHING)
        await signals.drawing(3)
        signals.stop_reporting(token)
        token = signals.report_to(broken)
        await signals.stage(*signals.JUDGING)
        signals.stop_reporting(token)

    run(go())
    assert heard == [("Pitching ideas", 0.2), ("Drawing 3 candidates", 0.4)]


async def test_a_slow_candidate_does_not_hold_the_room_once_another_is_drawn() -> None:
    import time

    from inferno_ghostwriter.images.base import gather_with_grace

    cancelled: list[str] = []

    async def take(name: str, seconds: float, value: str | None) -> str | None:
        try:
            await asyncio.sleep(seconds)
        except asyncio.CancelledError:
            cancelled.append(name)
            raise
        return value

    start = time.monotonic()
    got = await gather_with_grace([take("quick", 0.01, "a"), take("stuck", 30, "b"), take("next", 0.05, "c")], grace=0.2)
    assert got == ["a", None, "c"] and cancelled == ["stuck"] and time.monotonic() - start < 5
    # Nothing drawn yet: no clock runs, every candidate gets its own time (a failed one is just None).
    assert await gather_with_grace([take("x", 0.01, None), take("y", 0.3, "y")], grace=0.05) == [None, "y"]


async def test_the_scheduler_draws_five_images_at_once() -> None:
    from inferno_ghostwriter.images import schedule

    running = peak = 0

    async def draw(job: ImageJob) -> None:
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.02)
        running -= 1

    await draw_images([ImageJob(i, "diagram", f"img{i}") for i in range(8)], draw, opener_may_be_meme=False)
    assert schedule.CONCURRENCY == 5 and peak == 5


async def test_a_candidate_cancelled_from_inside_counts_as_not_drawn() -> None:
    from inferno_ghostwriter.images.base import gather_with_grace

    async def gives_up() -> str | None:
        raise asyncio.CancelledError

    async def draws() -> str | None:
        await asyncio.sleep(0.01)
        return "ok"

    assert await gather_with_grace([gives_up(), draws()], grace=0.1) == [None, "ok"]
