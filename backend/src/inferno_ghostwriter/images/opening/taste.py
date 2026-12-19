"""Which opening styles this author keeps, read from their own history (no model call): the meme room's taste
record (``memes/taste.py``) given to the opener, so the two rooms that choose among very different pictures both learn.

Counting is the meme room's: a style shown in at least ``SHOWN_MIN`` openers (first draft, finalists, every version)
but kept in at most a quarter of them is one this author passes over; one kept twice and in at least half is one they
like. In Auto mode the pitch room is told both and each pitch's 1-10 total is nudged (``nudge``), which changes which
styles are built (the room builds the top three distinct styles). A fixed style (the author chose one) is never
nudged. The picture judge is not told: it stays independent (loop 1 rejected giving it the author's taste).

Measured on one author's 26 openers with a readable state (``scripts/image_history.py``; LOOP.md, loop 2 round 2):
framework was shown in 9 and never kept, data chart 5 and 0, versus 3 and 0, big number 10 and 1, receipt 7 and 1, an
opening meme 9 and 2; data art was kept in 8 of 17 (just under "liked") and the visual metaphor in 8 of 23.
"""

from __future__ import annotations

from collections.abc import Iterable

from inferno_ghostwriter.images.memes.taste import FormatTaste, read
from inferno_ghostwriter.images.opening.styles import BY_ID

__all__ = ["FormatTaste", "note", "nudge", "read", "shown_note"]

# The nudge on a pitch's 1-10 total (story fit, clarity, surprise blended): a passed-over style drops about as far as
# one judge point; a liked one gets a tiebreak. A clearly better pitch in a passed-over style still wins.
PASSED_PENALTY = 1.0
LIKED_BONUS = 0.4


def nudge(taste: FormatTaste | None, style: str) -> float:
    """Points added to a pitch in ``style``."""
    if not taste:
        return 0.0
    if style in taste.passed:
        return -PASSED_PENALTY
    return LIKED_BONUS if style in taste.liked else 0.0


def _names(styles: Iterable[str]) -> str:
    return ", ".join(BY_ID[s].label for s in styles if s in BY_ID)


def note(taste: FormatTaste | None) -> str:
    """The pitch room's line about this author's opening styles ("" when the history says nothing yet)."""
    if not taste:
        return ""
    parts = []
    if liked := _names(taste.liked):
        parts.append(f"this author usually keeps {liked}")
    if passed := _names(taste.passed):
        parts.append(f"they rarely keep {passed} (shown often, almost never chosen)")
    if not parts:
        return ""
    return (
        "\nFrom their earlier opening images: " + "; ".join(parts) + ". Favour the styles they keep; pitch one they rarely "
        "keep only when it is clearly the best fit for this post.\n"
    )


def shown_note(stored: object) -> str:
    """The card's line about the nudge, from an opening state's ``taste`` ("" when none was applied)."""
    if not isinstance(stored, dict):
        return ""
    liked, passed = _names(stored.get("liked") or []), _names(stored.get("passed") or [])
    if liked and passed:
        return f"Its ideas favored styles you usually keep ({liked}) over ones you rarely keep ({passed}), from your earlier openers."
    if liked:
        return f"Its ideas favored styles you usually keep ({liked}), from your earlier openers."
    if passed:
        return f"Its ideas leaned away from styles you rarely keep ({passed}), from your earlier openers."
    return ""
