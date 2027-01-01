"""What the pitch rooms are told about how their picture will be made.

Whether GPT paints a slot is a stable roll (``raster.use_native``: the slot's seed and the redraw round), so it is known
before pitching. A room that will be painted pitches for a painter (rich scenes, characters welcome, ``art_direction``
filled). One that code draws tells its idea through objects, systems and data: people and creatures are painted or not
shown at all (``NO_CHARACTERS``), because code-drawn ones always looked amateur beside the paintings.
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
    "an original cartoon character: a person (varied ages and skin tones), now and then a robot; never an animal "
    "unless the author asks for one, and never a real person or anyone else's character"
)

# The one rule for every picture code draws (it rides on the brand guidance of each drawing prompt).
NO_CHARACTERS = (
    "This picture is drawn in code, so it shows objects, systems and data only: no people, faces, hands, animals, robots, "
    "mascots or other creatures, not even simplified ones or silhouettes (a small user icon as a node in a diagram is "
    "fine). When the idea describes someone, tell it through what they use, see or leave behind: the desk, the screen, "
    "the two doors, the overflowing inbox, with the one telling object large."
)

OPENING_DRAWN = (
    "8. Visual metaphors are drawn in code: clean flat-vector scenes with one focal point where an object or a system is "
    "the star. No people, animals or creatures of any kind: act the idea out with things (coins in a plinko board, a "
    "bridge with one plank missing, two scales). Pitch scenes a person would find appealing and instantly clear."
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
        return (
            "\nPictures here are drawn in code, so pitch ideas told through objects, systems and data: no people, animals or creatures.\n"
        )
    if kind == "diagram":
        return (
            "\nThis `diagram` will be painted by an image model (GPT) as an explainer infographic, lettering included. Pitch "
            "at least three `diagram` ideas with no numbers in them (no value template, no chart): 3-7 parts with labels of "
            "one to three words, named in the idea, and one clear reading path. Fill `art_direction` for each (up to 300 "
            "characters: layout, focal point, what each part's small icon shows).\n"
        )
    what = "a bold, simple icon" if kind == "icon" else "a rich illustration"
    return (
        f"\nThis `{kind}` will be painted by an image model (GPT) as {what} from your words, with no words in the picture. "
        f"Pitch at least two `{kind}` ideas that a painter can make beautiful: a scene where {PAINTED_CAST} acts out the "
        "point, or one striking object or system with depth and light. Fill `art_direction` for each (up to 300 "
        "characters: medium, composition and camera, lighting, focal point, mood).\n"
    )


def meme_mix(painted: bool, humor: int) -> str:
    """What a round of meme pitches must cover: classics when GPT paints, chart and artifact jokes when code draws."""
    if not painted:
        return (
            "Every format here is a joke chart or a fake artifact drawn by code, so the whole joke is in the words and "
            "numbers: use at least three different formats, make each look like the real, serious thing, and let one slice, "
            "bar, row or line be the punchline."
        )
    mix = "Use at least three different format families unless told to use one format."
    if humor >= 3:
        mix += (
            ' At least two must be famous classics whose "Fits" tags match the joke (readers share the formats they '
            "recognize); use each classic exactly the way the internet uses it (who says what, which beat is the punchline)."
        )
    return mix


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
        "comic or caption meme, the setting, the light and how the faces should be pushed. For a comic also fill `staging`.\n"
    )


def clip(text: str) -> str:
    """A pitch's art direction, kept short."""
    text = " ".join((text or "").split())
    return text[:ART_DIRECTION_MAX]
