"""What an image room tells the outside while it works: its stage ("Judging") and, for the opening image, whether it
will open with a meme.

Both travel in ContextVars (like ``llm.router.image_model``) so the rooms need no extra arguments: the caller sets
them around ``ImageService.create`` and each room calls ``stage`` or ``announce_opening``. With nothing set, both do
nothing, so every other code path keeps working unchanged.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field

log = logging.getLogger(__name__)

# ``await sink(message, fraction)``: a short stage message and roughly how far one image has got (0-1).
ProgressSink = Callable[[str, float], Awaitable[None]]

PITCHING = ("Pitching ideas", 0.2)
JUDGING = ("Judging", 0.65)
REFINING = ("Refining the winner", 0.8)


@dataclass
class _Reporter:
    sink: ProgressSink
    # The furthest stage so far: a room inside a room (an opening meme) starts its stages again, the bar never goes back.
    reached: float = 0.0


_progress: ContextVar[_Reporter | None] = ContextVar("image_progress", default=None)


def report_to(sink: ProgressSink | None) -> Token[_Reporter | None]:
    """Send the stages of the image being made to ``sink`` until ``stop_reporting`` (with the returned token)."""
    return _progress.set(_Reporter(sink) if sink is not None else None)


def stop_reporting(token: Token[_Reporter | None]) -> None:
    _progress.reset(token)


async def stage(message: str, fraction: float) -> None:
    """Report a stage of the image being made; a failing sink never fails the image."""
    reporter = _progress.get()
    if reporter is None:
        return
    reporter.reached = max(reporter.reached, fraction)
    try:
        await reporter.sink(message, reporter.reached)
    except Exception:
        log.debug("Image progress sink failed", exc_info=True)


async def drawing(count: int) -> None:
    await stage(f"Drawing {count} candidate{'' if count == 1 else 's'}", 0.4)


@dataclass
class OpeningDecision:
    """Whether the opening image will be a meme, known as soon as its pitches are ranked (long before it is drawn).

    The closing meme waits for this instead of the finished opener. ``meme`` stays None when the opener never said
    (an edit, an upload recreated, a failure): the closer then reads the saved opening image as before."""

    decided: asyncio.Event = field(default_factory=asyncio.Event)
    meme: bool | None = None
    format: str = ""
    premise: str = ""

    def decide(self, *, meme: bool, format: str = "", premise: str = "") -> None:
        if self.decided.is_set():
            return
        self.meme, self.format, self.premise = meme, format, premise
        self.decided.set()

    def settle(self) -> None:
        """Release whoever waits, telling them nothing (always called when the opener finishes, however it ends)."""
        self.decided.set()

    async def wait(self) -> None:
        await self.decided.wait()

    def note(self) -> str | None:
        """The opening meme in one line for the closing meme ('' = the opener is not a meme; None = ask the saved image)."""
        if self.meme is None:
            return None
        if not self.meme:
            return ""
        from inferno_ghostwriter.images.memes import get_format

        fmt = get_format(self.format) if self.format else None
        # Its words are not written yet: the closer hears the premise the opening room chose (and the format, if fixed).
        return f"{f'a {fmt.name} meme' if fmt else 'a meme'}: {self.premise}".strip()


_opening: ContextVar[OpeningDecision | None] = ContextVar("opening_decision", default=None)


@contextmanager
def opening_decision(decision: OpeningDecision | None) -> Iterator[None]:
    """Inside this block the opening room announces its decision to ``decision`` and the closing meme reads it."""
    token = _opening.set(decision)
    try:
        yield
    finally:
        _opening.reset(token)


def announce_opening(*, meme: bool, format: str = "", premise: str = "") -> None:
    decision = _opening.get()
    if decision is not None:
        decision.decide(meme=meme, format=format, premise=premise)


def opening_note() -> str | None:
    """What the closing meme should know about the opener, when the opening room already decided (else None)."""
    decision = _opening.get()
    return decision.note() if decision is not None else None
