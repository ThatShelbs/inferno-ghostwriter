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
