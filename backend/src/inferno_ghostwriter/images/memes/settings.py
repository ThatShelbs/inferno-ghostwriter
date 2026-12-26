"""Meme settings from the author's Cartoon Character Kit: the place a painted meme is staged in.

The kit's meme setting sheet (``<reference library>/Cartoon Character Kit/``) paints the places famous memes happen:
the street of Distracted Boyfriend, the burning room of This is Fine, the balcony at sunset of "Right? Right?". When
GPT paints a meme, the format's tile (``PAINT_SETTINGS``) is shown to it as the setting to stage the scene in
(``setting_png``: GPT redraws it in the meme's look). The sheets are the author's own files in the git-ignored
library; without them the painter works from the scene bible alone. Tiles with words or someone else in them (Change My
Mind's sign, the skeleton on the bench) are never used.
"""

from __future__ import annotations

import io
from functools import lru_cache
from pathlib import Path

from PIL import Image

KIT_FOLDER = "Cartoon Character Kit"
SHEET = "Chartoon character Meme Kit II.png"
Box = tuple[int, int, int, int]

# Painted settings on the setting sheet (left, top, right, bottom in sheet pixels, below each tile's title tab).
SETTINGS: dict[str, Box] = {
    "street": (283, 146, 540, 278),
    "garden": (546, 146, 795, 278),
    "burning_room": (802, 146, 1050, 278),
    "meadow": (8, 322, 282, 422),
    "basement": (8, 611, 282, 713),
    # Trimmed inside the tile's rounded corners.
    "drake_yellow": (12, 144, 272, 274),
    "button_push": (1316, 144, 1524, 274),
    "expanding_brain": (294, 322, 568, 418),
    "restaurant_table": (292, 610, 532, 708),
    "desk_window": (812, 610, 1042, 708),
}
# The setting a painted meme of each format is staged in.
PAINT_SETTINGS: dict[str, str] = {
    "nope_yep": "drake_yellow",
    "distracted": "street",
    "is_this_a": "garden",
    "this_is_fine": "burning_room",
    "this_is_fine_2": "burning_room",
    "right_right": "meadow",
    "pointing_twins": "basement",
    "two_buttons": "button_push",
    "expanding_brain": "expanding_brain",
    "yelling_at_cat": "restaurant_table",
    "hide_the_pain": "desk_window",
}

_root: Path | None = None


def configure(reference_dir: Path | None) -> None:
    """Where the reference library lives (set from ``Settings.image_reference_dir`` by the meme room)."""
    global _root
    if reference_dir != _root:
        _root = reference_dir
        _setting_png.cache_clear()


def setting_png(format_id: str, root: Path | None = None) -> bytes | None:
    """The painted setting a painted meme of this format is staged in, as PNG bytes; None without one or the kit."""
    name = PAINT_SETTINGS.get(format_id)
    base = root if root is not None else _root
    return _setting_png(name, str(base)) if name and base else None


@lru_cache(maxsize=16)
def _setting_png(name: str, root: str) -> bytes | None:
    sheet = Path(root) / KIT_FOLDER / SHEET
    if name not in SETTINGS or not sheet.is_file():
        return None
    try:
        with Image.open(sheet) as img:
            tile = img.convert("RGB").crop(SETTINGS[name])
    except OSError:
        return None
    tile = tile.resize((tile.width * 3, tile.height * 3), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    tile.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
