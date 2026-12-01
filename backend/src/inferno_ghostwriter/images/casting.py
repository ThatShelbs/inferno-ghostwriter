"""Who plays the characters: people about three times in four, dogs the rest, and the ghost, robots or anything else
only when the author asks (a Redraw options cast pin, an image note, or a ``cast:`` priority). Code rolls the dice, not
the model, so the mix holds over a whole blog."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable

from inferno_ghostwriter.images import raster

PERSON_SHARE = 0.75
DEFAULT_KINDS = ("person", "dog")
# Cast tweak ids (images/remix.py) and the words an author uses, mapped to a drawable kind.
_TWEAK_KINDS = {"ghost": "ghost", "robots": "robot", "dogs": "dog", "people": "person"}
_WORDS = (
    ("ghost", re.compile(r"\bghosts?\b", re.I)),
    ("robot", re.compile(r"\brobots?\b", re.I)),
    ("dog", re.compile(r"\b(dogs?|pupp(y|ies))\b", re.I)),
    ("person", re.compile(r"\b(people|persons?|humans?)\b", re.I)),
)


def requested_kind(*, cast: str = "", note: str = "", tweak_ids: Iterable[str] = (), priorities: dict[str, str] | None = None) -> str:
    """The kind the author asked for ("" = no ask, use the default mix). A pin beats a note beats a preference."""
    for tid in tweak_ids:
        if tid in _TWEAK_KINDS:
            return _TWEAK_KINDS[tid]
    for text in (cast, note):
        for kind, pattern in _WORDS:
            if text and pattern.search(text):
                return kind
    for tag, level in (priorities or {}).items():
        if level == "prefer" and tag.startswith("cast:") and tag[5:] in _TWEAK_KINDS:
            return _TWEAK_KINDS[tag[5:]]
    return ""


def pick_kind(seed: str, requested: str = "") -> str:
    """``requested`` if the author asked, else person or dog by a stable roll of ``seed`` and the redraw round."""
    if requested:
        return requested
    attempt = raster.current_round()
    roll = int(hashlib.sha256(f"cast:{seed}:{attempt}".encode()).hexdigest()[:8], 16) / 0x100000000
    return "person" if roll < PERSON_SHARE else "dog"
