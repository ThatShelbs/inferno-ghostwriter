"""The pictures of a post, one by one, for pasting into a platform's editor by hand.

Medium drops pictures pasted inside HTML, so its article copy has a marker line where each picture goes and the paste
helper copies each picture (always PNG: the browser clipboard takes no other picture type) and then its caption.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from inferno_ghostwriter.db import Project, ProjectImage
from inferno_ghostwriter.export.bundle import MEDIUM_PREVIEW_SIZE, Platform, _thumbnail, marker_text, thumbnail_fit
from inferno_ghostwriter.export.render import figures_for, shown_figures, strip_title
from inferno_ghostwriter.images import kinds

PASTE_MAX_WIDTH = 1400


@dataclass
class PasteStep:
    slot_id: str
    number: int
    total: int
    label: str
    caption: str
    alt: str
    marker: str
    width: int
    height: int


def paste_steps(project: Project, images: list[ProjectImage], image_dir: Path) -> list[PasteStep]:
    """Every picture the post shows, in reading order, with its caption as published (caption, data note, credit)."""
    figures = figures_for(images, image_dir)
    shown = [f for f in shown_figures(strip_title(project.markdown or ""), figures) if f.path is not None and f.path.exists()]
    by_slot = {img.slot_id: img for img in images}
    total = len(shown)
    return [
        PasteStep(
            slot_id=fig.slot_id,
            number=number,
            total=total,
            label=kinds.label(by_slot[fig.slot_id].kind) if fig.slot_id in by_slot else "Image",
            caption=fig.full_caption,
            alt=fig.alt,
            marker=marker_text(number, total),
            width=fig.width,
            height=fig.height,
        )
        for number, fig in enumerate(shown, start=1)
    ]


def paste_png(images: list[ProjectImage], image_dir: Path, platform: Platform, slot_id: str) -> bytes | None:
    """One picture as a PNG for the clipboard, at most ``PASTE_MAX_WIDTH`` wide. On Medium an opening image that must
    stay whole (a meme, a painting) is padded to 5:2, as Medium crops its story preview from the first picture."""
    image = next((i for i in images if i.slot_id == slot_id), None)
    if image is None or not image.file_name:
        return None
    path = image_dir / image.file_name
    if not path.exists():
        return None
    if platform == "medium" and slot_id == "hero" and thumbnail_fit(images) == "contain":
        return _thumbnail(path, MEDIUM_PREVIEW_SIZE, "contain")
    with Image.open(path) as source:
        img = source.convert("RGBA") if source.mode in ("RGBA", "LA", "P") else source.convert("RGB")
        if img.width > PASTE_MAX_WIDTH:
            img = img.resize((PASTE_MAX_WIDTH, round(img.height * PASTE_MAX_WIDTH / img.width)), Image.Resampling.LANCZOS)
        out = io.BytesIO()
        img.save(out, format="PNG", optimize=True)
        return out.getvalue()
