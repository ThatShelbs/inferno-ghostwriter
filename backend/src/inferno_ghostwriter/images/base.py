from __future__ import annotations

import asyncio
import io
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

from PIL import Image

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.llm import LLM, LLMError, SystemBlock
from inferno_ghostwriter.llm.base import T, UsageSink
from inferno_ghostwriter.llm.router import lead_provider
from inferno_ghostwriter.llm.secondary import MODEL_IDS

log = logging.getLogger(__name__)

# Where an image sits in a post's Markdown: ``{{image:slot_id}}`` on its own line.
PLACEHOLDER_RE = re.compile(r"\{\{image:([A-Za-z0-9_\-]+)\}\}")


class ImageProviderError(RuntimeError):
    """An image could not be designed or rendered."""


async def guest_pitches(
    llm: LLM, settings: Settings, *, task: str, system: list[SystemBlock], prompt: str, schema: type[T], usage: UsageSink | None
) -> list[T]:
    async def ask(model: str) -> T | None:
        try:
            return await llm.structured(task=task, system=system, prompt=prompt, schema=schema, effort="medium", model=model, usage=usage)
        except LLMError as exc:
            log.info("Guest pitches from %s skipped: %s", model, exc)
            return None

    lead = await lead_provider(llm, task)  # the model already pitching through image routing does not pitch twice
    return [
        ideas
        for ideas in await asyncio.gather(*(ask(MODEL_IDS[p]) for p in dict.fromkeys(settings.secondary.ideation) if p != lead))
        if ideas is not None
    ]


def to_png(data: bytes) -> tuple[bytes, int, int]:
    """Normalize any image bytes to PNG and return (png, width, height)."""
    with Image.open(io.BytesIO(data)) as img:
        img.load()
        width, height = img.size
        if img.format == "PNG":
            return data, width, height
        out = io.BytesIO()
        img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB").save(out, format="PNG")
        return out.getvalue(), width, height


def retry_note(problems: str) -> str:
    """What a second attempt is told about the first (one problem per line)."""
    lines = "\n".join(f"- {line}" for line in problems.splitlines() if line.strip())
    return f"\n\nYour previous attempt had these problems; fix every one:\n{lines}\n"


# A repair returns the whole design again with a few changes: far less to think about than designing it.
REPAIR_MAX_TOKENS = 12000


def repair_note(current: str, problems: str, *, alt: str = "", caption: str = "") -> str:
    """The whole prompt of a targeted repair: the design as drawn, what is wrong with it, and "change only that"."""
    lines = "\n".join(f"- {line}" for line in problems.splitlines() if line.strip())
    keep = "".join(
        f"\nKeep this {name} unless a problem is about it:\n<{name}>\n{text}\n</{name}>"
        for name, text in (("alt", alt), ("caption", caption))
        if text
    )
    return (
        "Repair this design. A free check of the drawn result found these problems:\n"
        f"{lines}\n\nMake the smallest change that fixes every one: keep the idea, layout, words and colors that are "
        "fine exactly as they are, and return the whole repaired design in the same format.\n"
        f"<current>\n{current}\n</current>{keep}\n"
    )


async def draw_with_retry[D, R](
    ask: Callable[[str], Awaitable[D]],
    draw: Callable[[D, bool], R],
    *,
    tries: int = 2,
    repair: Callable[[D, str], Awaitable[D]] | None = None,
) -> tuple[D, R]:
    """Ask Claude for a design and draw it. A design that cannot be drawn is asked for again with the problems quoted back.

    ``ask(note)`` returns a design (``note`` is empty on the first try); ``draw(design, last)`` renders it or raises
    :class:`ImageProviderError` naming the problems, one per line. With ``repair(design, problems)`` the next try is a
    targeted repair of the failed design (a short prompt with the design and its problems, see :func:`repair_note`)
    instead of designing it again from scratch. The last failure is raised.
    """
    note = ""
    design: D | None = None
    problems = ""
    for attempt in range(tries):
        if attempt and repair is not None and design is not None:
            design = await repair(design, problems)
        else:
            design = await ask(note)
        try:
            return design, draw(design, attempt == tries - 1)
        except ImageProviderError as exc:
            if attempt == tries - 1:
                raise
            problems = str(exc)
            note = retry_note(problems)
    raise ImageProviderError("No attempts were made.")  # unreachable: tries >= 1


def thumbnail_png(png: bytes, width: int = 800) -> bytes:
    """A smaller copy for a reviewer: cheaper to send, and closer to how a feed shows it."""
    with Image.open(io.BytesIO(png)) as source:
        img = source.convert("RGB")
    if img.width > width:
        img = img.resize((width, round(img.height * width / img.width)), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue()


def feed_strip(pngs: list[bytes], width: int = 300) -> bytes:
    """Every candidate side by side at feed size (``width`` px each, left to right in order): a judge looking at
    this one picture sees whether the words and the idea still read as a thumbnail in a feed."""
    tiles = []
    for png in pngs:
        with Image.open(io.BytesIO(png)) as source:
            img = source.convert("RGB")
        tiles.append(img.resize((width, max(1, round(img.height * width / max(1, img.width)))), Image.Resampling.LANCZOS))
    gap = 16
    strip = Image.new("RGB", (len(tiles) * width + gap * (len(tiles) + 1), max(t.height for t in tiles) + 2 * gap), "white")
    for k, tile in enumerate(tiles):
        strip.paste(tile, (gap + k * (width + gap), gap))
    out = io.BytesIO()
    strip.save(out, format="PNG", optimize=True)
    return out.getvalue()


@dataclass
class Drawn:
    """One drawn image: what a room hands back to the image service.

    ``finalists`` are the best candidates of a fresh room run (this one included), each a ``Drawn`` with its own
    ``spec``; the author can swap between them with no model call. ``label``/``score``/``reads_as`` describe a finalist.
    """

    png: bytes
    width: int
    height: int
    provider: str
    spec: str
    alt: str
    caption: str
    label: str = ""
    score: float | None = None
    reads_as: str = ""
    # The judge's one change for this picture when it was not applied yet: the first Redraw uses it instead of a
    # new critique call ("" when there is none, or it was already applied as a refine).
    fix: str = ""
    # Where a chart's numbers come from (real | illustrative | post_numbers); "" for every other drawing.
    data_origin: str = ""
    # How a code-drawn diagram is laid out when the room drew the same fill more than one way ("Pipeline, as a list").
    layout: str = ""
    finalists: list[Drawn] = field(default_factory=list)
