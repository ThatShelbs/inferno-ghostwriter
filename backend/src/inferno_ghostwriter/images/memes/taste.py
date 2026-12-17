"""Which meme formats this author keeps, read from their own history (no model call).

Every meme the author has had shows formats (the first draft, the finalists, every redraw in Versions) and ends with
one on show. A format shown in several memes but almost never kept is one this author passes over; one kept in most
memes it was shown in is one they like. The pitch room is told both, and the ranking gives a small nudge (a passed-over
format is not ruled out: a clearly funnier pitch still wins). Measured on one author's 28 memes: a three-panel comic was
shown in 12 and kept in 1, while famous formats were kept in half or more of the memes they appeared in (LOOP.md,
round 7).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

# A format needs this many memes before its record says anything.
SHOWN_MIN = 3
# Kept in at most this share of the memes it was shown in: passed over. At least this share (and twice): liked.
PASSED_SHARE = 0.25
LIKED_SHARE = 0.5
# The nudge on the pitch judge's total (story fit + clarity + surprise, 3-30 points).
PASSED_PENALTY = 3.0
LIKED_BONUS = 1.0


@dataclass(frozen=True)
class FormatTaste:
    liked: tuple[str, ...] = ()
    passed: tuple[str, ...] = ()

    def nudge(self, fmt: str) -> float:
        """Points added to a pitch in this format."""
        if fmt in self.passed:
            return -PASSED_PENALTY
        return LIKED_BONUS if fmt in self.liked else 0.0

    def __bool__(self) -> bool:
        return bool(self.liked or self.passed)


def read(memes: Iterable[tuple[str, Iterable[str]]]) -> FormatTaste:
    """``memes``: per meme, the format kept on show ("" for the author's own upload) and every format it showed."""
    shown: dict[str, int] = {}
    kept: dict[str, int] = {}
    for final, formats in memes:
        for fmt in {*formats, *([final] if final else [])}:
            shown[fmt] = shown.get(fmt, 0) + 1
        if final:
            kept[final] = kept.get(final, 0) + 1
    passed = tuple(f for f, n in shown.items() if n >= SHOWN_MIN and kept.get(f, 0) <= n * PASSED_SHARE)
    liked = tuple(f for f, n in shown.items() if kept.get(f, 0) >= 2 and kept.get(f, 0) >= n * LIKED_SHARE)
    order = sorted(shown, key=lambda f: (-shown[f], f))
    return FormatTaste(liked=tuple(f for f in order if f in liked), passed=tuple(f for f in order if f in passed))


def shown_note(stored: object) -> str:
    """The card's line about the nudge, from a meme state's ``taste`` ("" when none was applied)."""
    from inferno_ghostwriter.images.memes.formats import get_format

    if not isinstance(stored, dict):
        return ""

    def names(key: str) -> str:
        return ", ".join(f.name for f in (get_format(str(i)) for i in stored.get(key) or []) if f)

    liked, passed = names("liked"), names("passed")
    if not (liked or passed):
        return ""
    if liked and passed:
        return f"Its ideas favored formats you usually keep ({liked}) over ones you rarely keep ({passed}), from your earlier memes."
    if liked:
        return f"Its ideas favored formats you usually keep ({liked}), from your earlier memes."
    return f"Its ideas leaned away from formats you rarely keep ({passed}), from your earlier memes."


def note(taste: FormatTaste, name: dict[str, str]) -> str:
    """The pitch room's line about this author's taste in formats ("" when the history says nothing yet)."""
    if not taste:
        return ""
    parts = []
    if taste.liked:
        parts.append("this author usually keeps " + ", ".join(name.get(f, f) for f in taste.liked))
    if taste.passed:
        parts.append("they rarely keep " + ", ".join(name.get(f, f) for f in taste.passed) + " (shown often, almost never chosen)")
    return (
        "\nFrom their earlier memes: " + "; ".join(parts) + ". Pitch mostly in formats like the ones they keep; use one they "
        "rarely keep only when it is clearly the funniest fit for this joke.\n"
    )
