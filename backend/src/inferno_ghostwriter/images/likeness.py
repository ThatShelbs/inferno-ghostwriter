"""Who a picture may look like: one place for the likeness rules, imported by everything that words a brief.

Two rules, and which applies depends on what is being made:

- ``HOMAGE`` (a famous meme format): a meme is recognized by its original, so its people are drawn as a clearly
  stylized cartoon homage of the original's cast: the same wardrobe, hair, build, pose and expression, never a
  photoreal likeness or a traced copy. The scene bible (``images/memes/scenes.py``) describes that cast by what a
  viewer sees, never by name.
- ``OWN_CAST`` (every other picture, and a meme brief the painter turned down): original characters only, no real
  person's likeness and nobody else's character.

This module imports nothing, so ``raster``, ``casting`` and ``medium`` can all use it (``casting.HOMAGE`` is the name
the rest of the code reads).
"""

from __future__ import annotations

HOMAGE = (
    "Draw the original meme's people as a clearly stylized cartoon homage: same wardrobe, hair, build, pose and "
    "expression, so the meme reads at a glance. Never photoreal, never a traced copy, no logos or watermarks; change "
    "only what the remix names."
)
# How a brief is recognized as a homage brief (a stored one too), so only those are shown the original's picture.
HOMAGE_MARK = "stylized cartoon homage"
OWN_CAST = "Never draw the original meme's real people, celebrities or other people's characters: the cast is our own."


def is_homage(brief: str) -> bool:
    """Whether a painting brief asks for a homage of the original's cast."""
    return HOMAGE_MARK in (brief or "")
