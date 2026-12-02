"""A screenshot as a source: normalized to a PNG, then read once by a vision call into text."""

from __future__ import annotations

import hashlib
import io
import re
import time
import uuid
from pathlib import Path

from PIL import Image, UnidentifiedImageError

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.llm import LLM, SystemBlock
from inferno_ghostwriter.llm.base import LLMImagesUnsupportedError, UsageSink
from inferno_ghostwriter.prompts import raw, render
from inferno_ghostwriter.sources.guard import redact
from inferno_ghostwriter.sources.schemas import ScreenshotReading
from inferno_ghostwriter.sources.types import Material, SourceError
from inferno_ghostwriter.storage import Storage

MAX_UPLOAD_BYTES = 12 * 1024 * 1024
MAX_SIDE = 1600
FILE_ID = re.compile(r"^[0-9a-f]{32}$")


def normalize_png(data: bytes) -> tuple[bytes, int, int]:
    """Any common image format as a PNG no larger than ``MAX_SIDE``; raises ``SourceError`` for anything else."""
    if len(data) > MAX_UPLOAD_BYTES:
        raise SourceError("That image is larger than 12 MB. Crop it or save it smaller.")
    try:
        with Image.open(io.BytesIO(data)) as opened:
            image = opened.convert("RGBA" if "A" in opened.getbands() else "RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise SourceError("That file isn't an image the app can read (try PNG, JPG or WebP).") from exc
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue(), image.width, image.height


def save_upload(storage: Storage, data: bytes) -> tuple[str, int, int]:
    """Store an uploaded screenshot; returns its id and size."""
    png, width, height = normalize_png(data)
    file_id = uuid.uuid4().hex
    (storage.source_upload_dir() / f"{file_id}.png").write_bytes(png)
    return file_id, width, height


def prune_uploads(storage: Storage, *, days: int = 7) -> None:
    """Forget screenshots uploaded but never attached to a post."""
    cutoff = time.time() - days * 86400
    for path in storage.source_upload_dir().glob("*.png"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except OSError:
            continue


def find_image(storage: Storage, project_id: int | None, file_id: str) -> Path | None:
    """The stored screenshot (in the post's folder, else still in the upload folder), or None."""
    if not FILE_ID.match(file_id):
        return None
    candidates = []
    if project_id is not None:
        candidates.append(storage.source_dir(project_id) / f"{file_id}.png")
    candidates.append(storage.source_upload_dir() / f"{file_id}.png")
    return next((p for p in candidates if p.is_file()), None)


def adopt_upload(storage: Storage, project_id: int, file_id: str) -> bool:
    """Move an uploaded screenshot into the post's folder; True when the post now has it."""
    if not FILE_ID.match(file_id):
        return False
    home = storage.source_dir(project_id) / f"{file_id}.png"
    if home.is_file():
        return True
    pending = storage.source_upload_dir() / f"{file_id}.png"
    if not pending.is_file():
        return False
    # Copy rather than move: the same upload may be attached to a second post (an A/B variant).
    home.write_bytes(pending.read_bytes())
    return True


def fingerprint(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


async def read_screenshot(*, llm: LLM, settings: Settings, path: Path, brief: str, note: str, usage: UsageSink | None = None) -> Material:
    try:
        reading = await llm.structured(
            task="source screenshot",
            system=[SystemBlock(raw("source_system"))],
            prompt=render("source_screenshot", brief=brief, note=f"The author says: {note}" if note else ""),
            schema=ScreenshotReading,
            effort=settings.effort_sources,
            max_tokens=6000,
            usage=usage,
            images=[path.read_bytes()],
        )
    except LLMImagesUnsupportedError as exc:
        raise SourceError(
            "Your Claude connection can't look at pictures. Paste the text of the screenshot as a source instead, "
            "or switch to the API connection in Settings."
        ) from exc
    lines = [f"What it is: {reading.what_it_shows}"]
    if reading.author:
        lines.append(f"From: {reading.author}")
    lines.append(f"Text in the picture:\n{reading.transcript}")
    lines += [f"- {d}" for d in reading.details]
    text, redacted = redact("\n".join(lines))
    return Material(text=text, title=reading.author or "Screenshot", redacted=redacted)
