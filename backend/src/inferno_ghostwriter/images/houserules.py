"""The house rules one image is drawn under, and how an author lifts them.

Every drawing normally follows the house rules: colors snapped onto the post's scheme, a shape budget, no words in a
picture that is not built from words, characters only from the figure library, the opening image locked to 16:9. Two
things loosen them for one image, and both are carried here (a ContextVar set by ``ImageService`` around each draw, so
no room needs a new argument):

- **Freeform** (``ProjectImage.freeform``): the author asked for exactly what they describe, so the style rules are
  off for this image. Safety is not a style rule and stays on: SVG is still sanitized, model code is still never run,
  numbers on a data opener are still fact-checked and an illustrative chart still says so.
- **Kept colors** (``ProjectImage.kept_colors``): colors the author asked for in an edit ("make the arrows orange")
  are never snapped back to the scheme by a later redraw. While the edit itself is drawn nothing is snapped at all
  (``snap=False``): the new colors are only known once it is drawn.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

# What a freeform drawing may hold: far more than the house budget, still short of a runaway design.
FREEFORM_SHAPES = 1500
MAX_KEPT = 24
HEX = re.compile(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")

FREEFORM_NOTE = (
    "FREEFORM: the author turned the house style rules off for this image, so do exactly what they ask. Words, labels and "
    "numbers in the picture are fine; any colors (the palette is a suggestion, not a limit); characters may be drawn "
    "freehand and need not be people or dogs; any layout, density and shape. Their own words win over every style rule above."
)
# What a pitching room hears (the drawing prompts get the whole note through the brand guidance).
FREEFORM_PITCH = "Freeform is on for this image: the house style rules are off, so pitch exactly what the author asks for."
FREEFORM_JUDGE = (
    "The author turned the house style rules off for this picture: do not mark it down for words in the picture, colors "
    "outside the palette, freehand characters or an unusual layout. Judge only whether it makes its point clearly."
)


@dataclass(frozen=True)
class Rules:
    freeform: bool = False
    kept_colors: tuple[str, ...] = ()
    snap: bool = True


_HOUSE = Rules()
_rules: ContextVar[Rules | None] = ContextVar("image_house_rules", default=None)


def _now() -> Rules:
    return _rules.get() or _HOUSE


@contextmanager
def using(*, freeform: bool = False, kept_colors: Sequence[str] = (), snap: bool = True) -> Iterator[None]:
    """Draw under these rules until the block ends."""
    token = _rules.set(Rules(bool(freeform), tuple(normalize(kept_colors)), snap))
    try:
        yield
    finally:
        _rules.reset(token)


@contextmanager
def editing() -> Iterator[None]:
    """An author's edit: the rules in force, with the color snap off (see the module docstring)."""
    now = _now()
    token = _rules.set(Rules(now.freeform, now.kept_colors, False))
    try:
        yield
    finally:
        _rules.reset(token)


def freeform() -> bool:
    return _now().freeform


def kept_colors() -> tuple[str, ...]:
    return _now().kept_colors


def allowed(scheme_colors: Sequence[str]) -> tuple[str, ...]:
    """The colors a drawing is snapped onto: the scheme's plus the author's kept ones; ``()`` (no snap) for a freeform
    image or while an edit is drawn."""
    now = _now()
    if now.freeform or not now.snap or not scheme_colors:
        return ()
    return tuple(dict.fromkeys([*scheme_colors, *now.kept_colors]))


def shape_budget(budget: int) -> int:
    return max(budget, FREEFORM_SHAPES) if _now().freeform else budget


def normalize(colors: Sequence[str]) -> list[str]:
    """Hex colors as lowercase ``#rrggbb``, in order, without repeats; anything that is not a hex color is dropped."""
    out: list[str] = []
    for color in colors:
        value = str(color).strip().lower()
        if not HEX.fullmatch(value):
            continue
        if len(value) == 4:
            value = "#" + "".join(c * 2 for c in value[1:])
        if value not in out:
            out.append(value)
    return out


def named_in(text: str) -> list[str]:
    """Hex colors the author typed in an instruction ("make the arrows #ff7a00")."""
    return normalize(HEX.findall(text or ""))
