"""The local reference library: example images the author collected as the quality bar.

The library is a folder (``Settings.image_reference_dir``, by default ``examples/`` at the repository root) with one
subfolder per category. The images are third-party memes and art plus the author's own favourite ChatGPT pictures,
so the folder is git-ignored and never shipped; everything works without it, just without references for the judge,
the compare galleries and the style sheets GPT is shown when it paints (``images/paint_refs.py``).
"""

from __future__ import annotations

import functools
import re
from collections.abc import Iterable
from pathlib import Path

CATEGORIES = {
    "meme": "Meme",
    "data_art": "Data Art",
    # Chart jokes (the zombie pie, the north map); "cartoon" is the old name of the same folder.
    "data_viz_jokes": "Data Viz Jokes",
    "cartoon": "Data Viz Jokes",
    "cheatsheets": "Cheatsheets",
    "diagram": "Others",
    # The author's Cartoon Character Kit: its painted meme settings (images/memes/settings.py) and, for paintings, its
    # style sheets (images/paint_refs.py: the look only, never its characters' names or poses).
    "characters": "Cartoon Character Kit",
}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".avif"}

# Which reference file shows the original of each meme format: a case-insensitive prefix of the file name, or several
# to try in order (authors name their files differently). Every staged and painted format has an entry, so dropping
# the original into the Meme folder is all it takes for the judge (and a homage painting) to see it.
MEME_REFERENCES: dict[str, str | tuple[str, ...]] = {
    "nope_yep": "drake",
    "pointing_twins": "spiderman meme",
    "distracted": "distracted boyfriend",
    "expanding_brain": "expanding brain",
    "this_is_fine": "this is fine",
    "this_is_fine_2": "this is fine",
    "two_buttons": "button push",
    "midwit_bell_curve": "iq bell curve",
    "gru_plan": "gru",
    "right_right": "starwars anakin",
    "is_this_a": "is this a",
    "always_has_been": ("always has been", "astronaut"),
    "change_my_mind": "change my mind",
    "shocked_strip": ("suprised pikachu", "surprised pikachu"),
    "panik_kalm_panik": ("panik", "panic kalm"),
    "running_away_balloon": ("running away balloon", "balloon"),
    "classic_caption": ("classic caption", "image macro", "top text"),
    # Formats only GPT paints (images/memes/formats.PAINT_ONLY).
    "blinking": "blinking guy",
    "clown_makeup": "clown makeup",
    "they_dont_know": "they don t know",
    "hide_the_pain": "plain harold",
    "waiting_alone": "sad pablo",
    "surprised_face": ("suprised pikachu", "surprised pikachu"),
    "yelling_at_cat": "woman yelling",
    "clown_mask": "mr rogers",
    "joke_pie": "zombie apocalypse",
    "joke_pie_3d": "1_jt-r6",
    "labeled_map": "north still north",
}


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", name.lower()).strip()


class ReferenceLibrary:
    def __init__(self, root: Path | None) -> None:
        self.root = root

    @property
    def available(self) -> bool:
        return self.root is not None and self.root.is_dir()

    def images(self, category: str) -> list[Path]:
        if not self.available or category not in CATEGORIES:
            return []
        assert self.root is not None
        folder = self.root / CATEGORIES[category]
        if not folder.is_dir():
            return []
        return sorted(p for p in folder.iterdir() if p.suffix.lower() in IMAGE_SUFFIXES)

    def find(self, category: str, prefix: str) -> list[Path]:
        want = _slug(prefix)
        return [p for p in self.images(category) if _slug(p.stem).startswith(want)]

    def for_meme(self, format_id: str) -> Path | None:
        prefixes = MEME_REFERENCES.get(format_id)
        if not prefixes:
            return None
        for prefix in (prefixes,) if isinstance(prefixes, str) else prefixes:
            found = self.find("meme", prefix) or self.find("data_viz_jokes", prefix)
            if found:
                return found[0]
        return None

    def for_category(self, category: str, limit: int = 2) -> list[Path]:
        return self.images(category)[:limit]

    def preferred(self, category: str, prefixes: Iterable[str], limit: int = 2) -> list[Path]:
        """The files named by ``prefixes`` first (in that order), then the rest of the category, up to ``limit``."""
        chosen: list[Path] = []
        for prefix in prefixes:
            chosen += [p for p in self.find(category, prefix) if p not in chosen]
        chosen += [p for p in self.images(category) if p not in chosen]
        return chosen[:limit]


def load_png(paths: Iterable[Path], max_side: int = 768) -> list[bytes]:
    """Read reference images as PNG bytes small enough to send to a model; unreadable files are skipped.

    Memoized per file (path, modified time, size): every judge call of a post shows the same few references."""
    out: list[bytes] = []
    for path in paths:
        try:
            stamp = path.stat().st_mtime_ns
        except OSError:
            continue
        png = _load_one(str(path), stamp, max_side)
        if png is not None:
            out.append(png)
    return out


@functools.lru_cache(maxsize=64)
def _load_one(path: str, _stamp: int, max_side: int) -> bytes | None:
    from io import BytesIO

    from PIL import Image

    try:
        with Image.open(path) as source:
            img = source.convert("RGB")
        img.thumbnail((max_side, max_side))
        buf = BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:  # noqa: BLE001 - a bad reference never breaks an image
        return None
