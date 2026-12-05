"""Style sheets from the author's reference library, shown to GPT with a painting so it paints in their favourite looks.

The author collected pictures they love from ChatGPT in the reference library (``Settings.image_reference_dir``):
character kit sheets in a bold inked comic style, glowing abstract data art and an infographic cheat sheet. A
painting in one of the house looks (``raster.LOOKS``) is shown the matching sheet as a ``house_style`` attachment
(match its look, never its content):

- **comic** and **meme**: a crop of the kit's people (plus the cat, dog or robot panel when one is cast, the ghost
  panel only when the author asked for a ghost), and for a meme the format's painted setting (``memes/settings.py``);
- **meme**, a homage of a famous format (``composition=True``): the original meme itself from the library's Meme folder,
  first, as a ``composition`` (match its composition, camera, poses and faces, redrawn as a stylized cartoon: never
  traced, never its words). It takes the house style sheet's place when the three-picture limit is reached;
- **glow**: one of the author's ChatGPT data art pictures (a stable pick per image);
- **cheat_sheet**: the chart-selection cheat sheet, small, as a ``layout`` (its structure, not its words).

Never shown: the chart jokes, the kit's meme pose sheet and the kits' title banners; the meme originals only for a
homage brief, never for a description-only one. Everything is optional: without the library, or with
``ImageRouting.style_refs`` off, paintings go out with the brief alone.
"""

from __future__ import annotations

import functools
import hashlib
import io
from pathlib import Path

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.images.raster import Attachment, Look
from inferno_ghostwriter.images.references import CATEGORIES, ReferenceLibrary

KIT_FOLDER = "Cartoon Character Kit"
KIT_SHEET = "Chartoon character kit.png"  # 1536x1024; boxes sit below each panel's title tab
Box = tuple[int, int, int, int]
PANELS: dict[str, Box] = {
    "person": (384, 398, 1526, 706),  # HUMANS - MEN and HUMANS - WOMEN with their face strips
    "dog": (1172, 46, 1526, 350),
    "cat": (10, 398, 376, 706),
    "robot": (454, 46, 793, 350),
    "ghost": (802, 46, 1160, 350),
}
# Never shown to GPT: the pose sheet draws real people's likenesses.
NEVER = ("chartoon character meme kit.png",)
# The author's own ChatGPT data art and cheat sheet (file name prefixes, case-insensitive).
GLOW_EXEMPLARS = ("gradient art", "graph", "pie chart")
CHEAT_EXEMPLAR = "data visualization cheat sheet"
# At most this many library pictures per painting (the author's own reference and the current picture come first).
MAX_LIBRARY = 2
# A homage of a famous meme is also shown its original, first; with it a meme may show three library pictures.
MAX_WITH_ORIGINAL = 3
STYLE_SIDE = 1024
LAYOUT_SIDE = 640  # small: the cheat sheet's layout reads, its words do not


def _roll(seed: str, count: int) -> int:
    return int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16) % max(1, count)


@functools.lru_cache(maxsize=32)
def _crop(path: str, stamp: int, box: Box | None, max_side: int) -> bytes | None:
    from PIL import Image

    try:
        with Image.open(path) as source:
            img = source.convert("RGB")
        if box is not None:
            img = img.crop(box)
        img.thumbnail((max_side, max_side))
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue()
    except Exception:  # noqa: BLE001 - a bad reference never breaks a painting
        return None


def load_crop(path: Path, box: Box | None = None, max_side: int = STYLE_SIDE) -> bytes | None:
    """A file (or a box of it) as PNG bytes no larger than ``max_side``; memoized per file version."""
    if path.name.lower() in NEVER:
        return None
    try:
        stamp = path.stat().st_mtime_ns
    except OSError:
        return None
    return _crop(str(path), stamp, box, max_side)


def _kit(library: ReferenceLibrary, kind: str) -> Attachment | None:
    if not library.available or kind not in PANELS:
        return None
    assert library.root is not None
    sheet = library.root / KIT_FOLDER / KIT_SHEET
    png = load_crop(sheet, PANELS[kind]) if sheet.is_file() else None
    return Attachment(png, "house_style", f"{KIT_SHEET} [{kind}]") if png else None


def _original(library: ReferenceLibrary, meme_format: str) -> Attachment | None:
    """The original of a famous meme format from the library's Meme folder (never a chart joke), or None."""
    path = library.for_meme(meme_format)
    if path is None or path.parent.name != CATEGORIES["meme"]:
        return None
    png = load_crop(path)
    return Attachment(png, "composition", path.name) if png else None


def for_painting(
    settings: Settings,
    look: Look,
    *,
    cast_kind: str = "person",
    meme_format: str = "",
    seed: str = "",
    composition: bool = False,
) -> list[Attachment]:
    """The library pictures to show GPT with a painting in ``look`` (``[]`` when off or without the library).

    ``composition`` (a homage of a famous meme) puts the original meme first, when the library has it."""
    if not settings.secondary.images.style_refs:
        return []
    library = ReferenceLibrary(settings.image_reference_dir)
    if not library.available:
        return []
    out: list[Attachment] = []
    limit = MAX_LIBRARY
    if look == "meme" and meme_format and composition and (original := _original(library, meme_format)) is not None:
        out.append(original)
        limit = MAX_WITH_ORIGINAL
    if look == "meme" and meme_format:
        from inferno_ghostwriter.images.memes.settings import setting_png

        if (png := setting_png(meme_format, library.root)) is not None:
            out.append(Attachment(png, "setting", f"meme setting [{meme_format}]"))
    if look in ("comic", "meme"):
        # Mostly people: the kit's people panel shows the house style; another kind adds its own panel.
        for kind in dict.fromkeys(["person", cast_kind] if cast_kind != "person" else ["person"]):
            if (sheet := _kit(library, kind)) is not None:
                out.append(sheet)
    elif look == "glow":
        found = library.preferred("data_art", GLOW_EXEMPLARS, len(GLOW_EXEMPLARS))
        found = [p for p in found if any(p.stem.lower().startswith(x) for x in GLOW_EXEMPLARS)]
        if found:
            path = found[_roll(f"glow:{seed}", len(found))]
            if (png := load_crop(path)) is not None:
                out.append(Attachment(png, "house_style", path.name))
    elif look == "cheat_sheet":
        found = library.find("cheatsheets", CHEAT_EXEMPLAR)
        if found and (png := load_crop(found[0], None, LAYOUT_SIDE)) is not None:
            out.append(Attachment(png, "layout", found[0].name))
    return out[:limit]
