"""What the pitch rooms are told about how their picture will be made.

Whether GPT paints a slot is a stable roll (``raster.use_native``: the slot's seed and the redraw round), so it is known
before pitching. A room that will be painted pitches for a painter (rich scenes, characters welcome, ``art_direction``
filled); one that code draws keeps the drawing rules. The texts live here, not in ``prompts/*.md``, because only a
painting may cast the wider house cast (cats and robots), and the prompt files stay people-or-dogs for code drawing.
"""

from __future__ import annotations

from collections.abc import Iterable

from inferno_ghostwriter.images.likeness import HOMAGE

ART_DIRECTION = (
    "Only when told the picture will be painted: up to 300 characters for the painter: medium, composition and camera, "
    "lighting, focal point, mood. '' otherwise."
)
# Pitches keep their art direction short; the brief clips it again.
ART_DIRECTION_MAX = 400

PAINTED_CAST = (
    "an original cartoon character: usually a person (varied ages and skin tones), now and then a dog, a cat or a robot; "
    "never a real person or anyone else's character"
)

OPENING_DRAWN = (
    "8. Visual metaphors are clean flat-vector scenes with one focal point: most need no characters (the object or system "
    "is the star). When a person helps, use simple figures from the figure library, or a friendly dog (characters are "
    "only ever people or dogs). Pitch scenes a person would find appealing and instantly clear."
)

_OPENING_PAINTED = {
    "editorial": (
        "Visual metaphors (`editorial`) will be painted: a rich, warm comic-style scene (bold ink outlines, cel shading, "
        f"vivid colour) where {PAINTED_CAST} acts out the post's mechanism with a readable expression and clear body "
        "language. One focal point, a detailed but quiet background, no words in the picture."
    ),
    "data_art": (
        "Data art (`data_art`) will be painted as glowing, richly coloured art made only of data marks (points, sparkles, "
        "bars, lines, waves, slices): describe the shape the marks take (a skyline of bars, a wheel of slices, a sea of "
        "waves, a silhouette traced in sparkles), the depth (layered translucent planes, glow, bokeh) and the ONE luminous "
        "focal element in a contrasting colour. A recognizable silhouette built from marks is welcome; still no drawn "
        "objects, characters, icons, axes or text."
    ),
    "cheat_sheet": (
        "Cheat sheets (`cheat_sheet`) will be painted as a crisp infographic: plan 4-6 cards, each a short heading and one "
        "short note from the post; every word you give will be lettered exactly."
    ),
}


def opening_note(painted: Iterable[str]) -> str:
    """Rule 8 of the opening pitch: how each style will be made."""
    styles = [s for s in _OPENING_PAINTED if s in set(painted)]
    if not styles:
        return OPENING_DRAWN
    lines = [
        "8. Some styles will be painted by an image model (GPT) from your words instead of drawn by code. For a concept in "
        "one of them, also fill `art_direction` (up to 300 characters for the painter: medium, composition and camera, "
        "lighting, focal point, mood)."
    ]
    lines += [f"   - {_OPENING_PAINTED[s]}" for s in styles]
    if "editorial" not in styles:
        lines.append("   - " + OPENING_DRAWN[3:])
    return "\n".join(lines)


def body_note(painted: bool, kind: str) -> str:
    """The body pitch's last paragraph: how this slot will be made."""
    if not painted:
        return ""
    what = "a bold, simple icon" if kind == "icon" else "a rich illustration"
    return (
        f"\nThis `{kind}` will be painted by an image model (GPT) as {what} from your words, with no words in the picture. "
        f"Pitch at least two `{kind}` ideas that a painter can make beautiful: a scene where {PAINTED_CAST} acts out the "
        "point, or one striking object or system with depth and light. Fill `art_direction` for each (up to 300 "
        "characters: medium, composition and camera, lighting, focal point, mood).\n"
    )


def meme_note(painted: bool) -> str:
    """Told to the meme writers' room when the meme will be painted whole."""
    if not painted:
        return ""
    return (
        "\nThis meme will be painted whole by an image model (GPT), lettering included, in a bold inked comic style. A "
        f"famous format is painted as its original: {HOMAGE} So write a famous format's joke for the original's own cast "
        f"and staging. A comic or a caption meme is cast with {PAINTED_CAST}. Formats marked "
        '"(painted)" in the catalog are open to you. Fill `art_direction` for each concept (up to 300 characters): for a '
        "famous format, only what your `remix` changes in the original's scene and how the faces should be pushed; for a "
        "comic or caption meme, how each panel is staged, the expressions, the setting, the light.\n"
    )


def clip(text: str) -> str:
    """A pitch's art direction, kept short."""
    text = " ".join((text or "").split())
    return text[:ART_DIRECTION_MAX]
