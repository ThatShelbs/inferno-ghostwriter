"""Native images: GPT's own image generation (through the author's Codex sign-in) in place of code drawing.

When GPT is signed in it paints every eligible slot (``use_native``; a share per kind, see ``share_for``, lets an
author mix in drawings), and code draws only when painting is off or fails. People and creatures are only ever painted:
code draws objects, systems and data, never characters. A candidate is one or the
other, never both, and painted candidates go through the same judge as drawn ones.

Code writes a sectioned brief for each painting (``prompt_for``): the subject, the shape, one of the house **looks**
(``LOOKS``, modeled on the author's favourite ChatGPT images: a bold inked comic for scenes with characters, colourful
data art built from data marks, a crisp infographic cheat sheet, a rich editorial illustration, a bold icon, a whole meme), the
rules that always hold, the cast, the palette, the brand motif, the author's taste and the pitch's art direction.
``llm/secondary.paint_request`` then asks GPT to act as art director and expand that brief before it paints, the way
ChatGPT does in chat. Pictures shown to GPT are ``Attachment``s with a role (the picture to change, the author's
style reference, the original of a famous meme, a house style sheet from the reference library, a setting, a layout),
named in the brief.

Wordless kinds (illustrations, icons, visual metaphors, data art) have no words in the picture; a meme and a cheat
sheet are painted whole with every word quoted exactly, and the judge checks the spelling. Nothing here runs unless
the author has GPT signed in and the feature on (``Settings.secondary.images.raster``).

A painting has no spec to edit, so an edit or a redraw paints again from the stored brief, showing GPT the current
picture when the author asked for a change.
"""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import re
import time
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Any, Literal

from PIL import Image

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.images import houserules
from inferno_ghostwriter.images.likeness import HOMAGE, OWN_CAST
from inferno_ghostwriter.images.palettes import LIGHT_SURFACES, Scheme, luminance
from inferno_ghostwriter.images.palettes import scheme as make_scheme
from inferno_ghostwriter.llm import LLM, LLMError
from inferno_ghostwriter.llm.base import LLMRefusalError, UsageSink
from inferno_ghostwriter.llm.router import can_paint as painter_ready
from inferno_ghostwriter.llm.router import chosen_image_model, chosen_medium, paint_paused
from inferno_ghostwriter.llm.secondary import LLMQuotaError, LLMSignInError, LLMTimeoutError

log = logging.getLogger(__name__)

PROVIDER = "gpt-image"
TOOL_LABEL = "GPT image generation (ChatGPT)"

# Who may appear in a painting when the caller gives no cast line: mostly people, all original.
CHARACTERS = (
    "Characters are original cartoon people with no real likeness (varied ages and skin tones); now and then a friendly "
    "dog, cat or robot. Never a real person, a celebrity or anyone else's character."
)
NO_WORDS = "Never put any words, letters, numbers, labels, logos or watermarks in the picture."
NO_COPIES = "No real people's likenesses, celebrities, brands, logos or other people's characters."

FREEFORM_RULES = (
    "Freeform: the author turned the house style rules off for this picture, so paint exactly what the brief and their "
    "note ask for. Words, labels and numbers are allowed where they ask for them (spell every quoted word exactly); "
    "add no watermarks."
)

Look = Literal["editorial", "comic", "glow", "cheat_sheet", "infographic", "meme", "icon"]


@dataclass(frozen=True)
class LookSpec:
    """A house look: ``render`` is how it is drawn (an author's own visual style replaces it where ``styled``), and
    ``rules`` always hold."""

    render: str
    rules: str
    styled: bool = True


# A meme is painted whole, words included. Its likeness rule is ``OWN_CAST`` unless the brief is a homage of a famous
# format's original cast (``MEME_HOMAGE_RULES``, chosen by ``memes.generate.paint_prompt``).
MEME_LETTERING = (
    "Paint the whole meme as one finished image, panels and lettering included. Letter every quoted text exactly "
    "as written, in bold, clean, highly legible meme lettering, each in its place; spell every word exactly and add "
    "no other words, letters, logos or watermarks."
)
MEME_HOMAGE_RULES = f"{MEME_LETTERING} {HOMAGE}"

COMIC_RENDER = (
    "A polished cartoon comic illustration, like a premium character sheet: bold, clean ink outlines of even weight; "
    "cel shading with soft gradient highlights; vivid, saturated colour; big, very expressive faces (brows, eyes and "
    "mouth sell the emotion) and clear body language; warm cinematic key light with a soft rim light; a detailed but "
    "uncluttered background a step quieter than the characters."
)

LOOKS: dict[Look, LookSpec] = {
    "editorial": LookSpec(
        render=(
            "A rich editorial illustration for a technical blog, well beyond flat vector: one clear focal point, real depth "
            "(foreground, midground, background), soft directional light and gentle shadows, subtle texture and grain, a "
            "considered colour story and room to breathe."
        ),
        rules=f"One clear focal point inside the central square, so a square crop keeps it. {NO_WORDS} {NO_COPIES}",
    ),
    "comic": LookSpec(
        render=COMIC_RENDER,
        rules=(
            "One moment a viewer reads in two seconds: the main character large in frame, the action obvious from pose and "
            f"face, the focal point inside the central square. Original characters only. {NO_WORDS} {NO_COPIES}"
        ),
    ),
    "glow": LookSpec(
        render=(
            "Premium data art in rich, saturated colour, made only of data marks (points, sparkles, bars, lines, waves, "
            "slices, ribbons) on the palette's background with fine grain: glowing on a dark ground, crisp and luminous on "
            "a light one. The marks take a shape that hints at the subject (a skyline whose buildings are bars, a wheel of "
            "coloured slices, a sea of waves, a silhouette traced in sparkles and fine lines), with no axes, ticks, legends "
            "or text. Depth from translucent layered planes, soft glow, bokeh and shallow depth of field; colour flows "
            "across the canvas through the whole palette, never one hue."
        ),
        rules=(
            "Exactly one luminous focal element in the palette's accent colour (the tallest bar, the biggest node, one "
            "raised slice, the brightest cluster of sparkles), off-centre but inside the central square so a square crop "
            "keeps it; everything else quieter. Every shape is built from data marks: a recognizable silhouette made of "
            "marks is welcome, but no drawn objects, people, animals, characters, icons, clip art or scenery. "
            f"{NO_WORDS}"
        ),
        styled=False,
    ),
    "cheat_sheet": LookSpec(
        render=(
            "A crisp, modern infographic cheat sheet, print quality: a white background, a thin multicolour accent bar along "
            "the top in the palette colours, generous margins, a big bold title with a lighter one-line subtitle under it, "
            "then a grid of equal rounded cards with hairline borders, each with a small numbered badge, a bold heading, its "
            "short note and one tiny wordless icon or mini chart; one clean sans-serif with a clear hierarchy; everything "
            "aligned to the grid."
        ),
        rules=(
            "Letter every quoted text exactly as written, once, in its place; keep spelling, capitals and punctuation. Add "
            "no other words, labels, logos or placeholder text (the card numbers are fine), and no words inside the icons. "
            f"If a text does not fit, set it smaller; never shorten, paraphrase or invent text. {NO_COPIES}"
        ),
        styled=False,
    ),
    "infographic": LookSpec(
        render=(
            "A crisp, modern explainer infographic for a technical blog, print quality, like the best hand-made diagrams "
            "in a design-led engineering magazine: the palette's background, one clear reading path (left to right or top "
            "to bottom), rounded shapes with hairline borders, small wordless icons that say what each part is, arrows "
            "that carry the flow, one part emphasized in the palette's strong colour and the rest quieter tints, one clean "
            "sans-serif with a clear hierarchy, generous margins and air between parts."
        ),
        rules=(
            "Letter every quoted text exactly as written, once, in its place; keep spelling, capitals and punctuation. Add "
            "no other words, numbers, labels, logos or placeholder text, and no words inside the icons. If a text does not "
            f"fit, set it smaller; never shorten, paraphrase or invent text. No title bar, footer or source line. {NO_COPIES}"
        ),
        styled=False,
    ),
    "meme": LookSpec(
        render=COMIC_RENDER,
        rules=f"{MEME_LETTERING} {OWN_CAST}",
        styled=False,
    ),
    "icon": LookSpec(
        render=(
            "A bold, simple icon: one subject, chunky clean shapes with a confident outline, two or three tones with one "
            "soft highlight, on a plain or softly tinted background, readable at 64 pixels."
        ),
        rules=f"One subject, centred, nothing else. {NO_WORDS} {NO_COPIES}",
    ),
}

# Looks that may show characters (the cast line goes in the brief).
CAST_LOOKS: tuple[Look, ...] = ("editorial", "comic", "meme", "icon")


def look_for(kind: str, *, characters: bool = False) -> Look:
    """The house look for a picture of ``kind``: data art glows, a cheat sheet is an infographic, a meme is a comic,
    an icon is an icon, a scene with characters is a comic and anything else is a rich editorial illustration."""
    if kind == "data_art":
        return "glow"
    if kind in ("cheat_sheet", "meme", "icon"):
        return kind  # type: ignore[return-value]
    return "comic" if characters else "editorial"


AttachRole = Literal["current", "author_style", "composition", "house_style", "setting", "layout", "content"]
ROLE_TEXT: dict[AttachRole, str] = {
    "current": "the current picture: change it as the brief asks and keep everything else exactly as it is",
    "author_style": "the author's style reference: match its look (line, shading, colour handling, light), never copy its content",
    "house_style": (
        "a house style sheet: match its line, shading, colour handling, faces and light; never copy its characters, "
        "names, poses, layout or words"
    ),
    "composition": (
        "the original meme: match its composition, camera, poses, expressions and where the words sit, redrawn as the "
        "brief's stylized cartoon with the brief's own words and remix; never trace it, copy it photographically or keep "
        "its words"
    ),
    "setting": "a setting: stage the scene in this place, redrawn in the brief's look",
    "layout": "a layout reference: borrow its structure and typographic hierarchy only; its words are not yours to use",
    "content": (
        "the diagram to paint: keep its parts, words, reading order and every connection exactly as they are; its look is "
        "yours to replace with the brief's"
    ),
}
MAX_ATTACHED = 3


@dataclass(frozen=True)
class Attachment:
    """A picture shown to GPT with a painting brief, and what it is for. ``source`` is for logs only."""

    png: bytes
    role: AttachRole
    source: str = ""


# Every painting of the current job, for the free prompt check (``scripts/paint_prompts.py``): None = not recorded.
paint_log: ContextVar[list[dict[str, Any]] | None] = ContextVar("paint_log", default=None)

PaintKind = Literal["illustration", "icon", "infographic", "meme", "data_art", "cheat_sheet"]

# Each redraw rolls again: the round is the number of earlier versions of this image (set by the image service).
_round: ContextVar[int] = ContextVar("paint_round", default=0)


@contextmanager
def paint_round(n: int) -> Iterator[None]:
    """Make ``use_native`` roll for the ``n``-th version of an image (0 = its first), so a redraw can flip a slot."""
    token = _round.set(max(0, n))
    try:
        yield
    finally:
        _round.reset(token)


def current_round() -> int:
    """The redraw round set by :func:`paint_round` (0 = the image's first version)."""
    return _round.get()


# The painting on show, while it is redrawn with the author's earlier edits (set by the image service).
_start: ContextVar[bytes | None] = ContextVar("paint_start", default=None)


@contextmanager
def starting_from(png: bytes | None) -> Iterator[None]:
    """Redraws of an edited painting start from ``png`` (the picture on show) until the block ends: the stored brief
    describes the picture before the author's edits, so painting from the brief alone would lose them."""
    token = _start.set(png)
    try:
        yield
    finally:
        _start.reset(token)


def share_for(settings: Settings, kind: PaintKind) -> float:
    """The share of eligible ``kind`` slots that GPT paints."""
    images = settings.secondary.images
    shares = {
        "meme": images.meme_share,
        "data_art": images.art_share,
        "cheat_sheet": images.cheat_share,
        "icon": images.icon_share,
        "infographic": images.infographic_share,
    }
    return shares.get(kind, images.native_share)


def _roll(seed: str) -> float:
    """A stable number in [0, 1) for ``seed``: the same slot always gets the same answer."""
    return int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16) / 0x100000000


async def can_paint(llm: LLM) -> bool:
    """Whether GPT can paint now. When it only rests after a usage limit, that is noted as why code draws instead."""
    if await painter_ready(llm):
        return True
    if paint_paused(llm):
        _missed(LLMQuotaError("resting"))
    return False


async def use_native(llm: LLM, settings: Settings, seed: str, kind: PaintKind = "illustration") -> bool:
    """Whether this slot is generated natively by GPT instead of drawn by code. Never both for one candidate.

    False without a signed-in GPT (Claude-only behaves as always). An author's per-image choice of "painted" (or of
    ChatGPT with no medium chosen) forces it; "drawn", or Claude or Gemini with no medium chosen (``can_paint`` is
    then off), force a drawing. Otherwise the kind's share (``share_for``) of
    the eligible slots are native, picked by a stable hash of ``seed`` and the redraw round (``paint_round``).
    """
    if not await can_paint(llm):
        return False
    medium = chosen_medium()
    if medium == "paint" or (chosen_image_model() == "codex" and medium in (None, "auto")):
        return True
    share = share_for(settings, kind)
    attempt = _round.get()
    return share > 0 and _roll(f"{seed}:{attempt}" if attempt else seed) < share


def aspect(width: int, height: int) -> str:
    """How a prompt names the shape of a ``width`` x ``height`` slot: the closest of the three shapes GPT paints
    (it makes 3:2, square and 2:3 pictures), so what comes back is what was asked for."""
    ratio = width / height if height else 1
    if ratio > 1.2:
        return "3:2 landscape"
    if ratio >= 0.83:
        return "1:1 square"
    return "2:3 portrait"


def _light(scheme: Scheme) -> Scheme:
    """The scheme on white (a cheat sheet is a printed page), unless it already is light."""
    if scheme.surface_id in LIGHT_SURFACES:
        return scheme
    return make_scheme(scheme.ramp_id, "white")


def _spread(colours: Sequence[str], count: int) -> list[str]:
    """``count`` colours evenly along a ramp, both ends included (its hottest colour is the focal colour)."""
    if len(colours) <= count:
        return list(colours)
    step = (len(colours) - 1) / (count - 1)
    return list(dict.fromkeys(colours[round(i * step)] for i in range(count)))


def _palette_line(look: Look, scheme: Scheme | None, palette: Sequence[str]) -> str:
    """The brief's colours: a brand palette as given, else the post's ramp from end to end on its surface. A meme keeps
    the format's own look (the yellow of a famous format) and only takes accents from the palette."""
    if palette:
        colours = list(palette)[:7]
        background = min(colours, key=luminance) if look == "glow" else ""
    elif scheme is not None:
        colours, background = _spread(scheme.ramp, 6), scheme.bg
    else:
        return ""
    if look == "meme":
        return f"Palette: where the format allows, accent with these colours: {', '.join(colours)}."
    if look == "glow" and not palette and scheme is not None and scheme.partner != scheme.ramp:
        # Data art is rich in colour: the post's ramp, its partner ramp for depth, and the accent code-drawn art uses.
        from inferno_ghostwriter.images.art.canvas import ArtPalette

        return (
            f"Palette: use only these colours. The main family, end to end: {', '.join(colours)}; a second family for "
            f"depth and contrast: {', '.join(_spread(scheme.partner, 4))}; the one focal accent: {ArtPalette(scheme).accent()}; "
            f"background {background}."
        )
    return f"Palette: use only these colours: {', '.join(colours)}" + (f"; background {background}." if background else ".")


def prompt_for(
    subject: str,
    *,
    shape: str,
    look: Look = "editorial",
    scheme: Scheme | None = None,
    palette: Sequence[str] = (),
    style: str = "",
    motif: str = "",
    taste: str = "",
    cast: str = "",
    art_direction: str = "",
    extra: str = "",
    rules: str = "",
) -> str:
    """The painting brief for one picture, in labelled sections GPT's art director reads (``paint_request``).

    ``shape`` is one of ``aspect``'s three; ``look`` picks the house look (``LOOKS``); ``style`` (the author's or the
    brand kit's visual style, never a house default) replaces the look's rendering where the look allows it; ``palette``
    (a brand kit's colours) wins over the post's ``scheme``; ``rules`` replace the look's rules (an upload being
    adopted); ``cast`` says who plays the characters; ``taste`` is the author's own words about images."""
    spec = LOOKS[look]
    if scheme is not None and not palette:
        scheme = _light(scheme) if look == "cheat_sheet" else scheme  # data art keeps the post's surface, dark or light
    style = style.strip()
    render = style if style and spec.styled else spec.render
    lines = [f"Subject: {subject.strip()}", f"Aspect ratio: {shape}.", f"Look: {render}"]
    if style and not spec.styled:
        lines.append(f"The author's visual style, where it fits this look: {style}")
    free = houserules.freeform()  # the author turned the house style rules off for this image
    lines.append(f"Rules: {(FREEFORM_RULES + ('' if look == 'meme' else ' ' + NO_COPIES)) if free else (rules.strip() or spec.rules)}")
    if look in CAST_LOOKS and not free:
        who = cast.strip() or CHARACTERS
        lines.append(f"Characters: {'only if the scene needs anyone. ' if look == 'editorial' else ''}{who}")
    if line := _palette_line(look, scheme, palette):
        lines.append(line.replace("use only these colours", "suggested colours (the author's own request wins)") if free else line)
    if motif.strip():
        lines.append(f"Brand motif to weave in: {motif.strip()}")
    if taste.strip():
        lines.append(f"The author's taste in images: {_clip(taste, 400)}")
    if art_direction.strip():
        lines.append(f"Art direction: {_clip(art_direction, 400)}")
    if extra.strip():
        lines.append(extra.strip())
    return "\n".join(lines)


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rsplit(" ", 1)[0] + "…"


# Words the author quoted in an edit ("left circle says \u201cJust because\u201d"): the painting letters them exactly.
_QUOTED = re.compile(r'"([^"\n]{2,120})"|\u201c([^\u201d\n]{2,120})\u201d')


# Words before a quote that make it an example to riff on, not words to letter ("a tagline like "No pies here."").
_EXAMPLE = re.compile(r"\b(something\s+like|like\s*[:,]|like\s*$|such\s+as|e\.g\.|for\s+example|for\s+instance)[^.!?]*$", re.I)


def quoted_words(note: str) -> list[str]:
    """The strings an author quoted in an edit to be lettered as they are, in order, without repeats (straight or curly
    double quotes); a quote offered as an example ("something like "just because."") is left to the painter."""
    found: list[str] = []
    for match in _QUOTED.finditer(note or ""):
        if _EXAMPLE.search(note[max(0, match.start() - 40) : match.start()]):
            continue
        words = (match.group(1) or match.group(2) or "").strip()
        if words and words not in found:
            found.append(words)
    return found


def lettering_rule(note: str) -> str:
    """One line that holds a painting to the author's quoted words, or "" when the note quotes none."""
    words = quoted_words(note)
    if not words:
        return ""
    listed = "; ".join(f'"{w}"' for w in words)
    return f"\nLettering: where the picture has words, letter these exactly as quoted (spelling, capitals and punctuation): {listed}."


PAINTED_LABEL = "painted by ChatGPT"


def shown_label(what: str, provider: str, *, limit: int = 140) -> str:
    """A finalist's or version's label as the author reads it: what it shows, then who made it when ChatGPT painted it.
    The judge gets its own labels (with spell-check instructions and style tags); these never carry them."""
    what = " ".join(what.split())
    if len(what) > limit:
        what = what[: limit - 1].rsplit(" ", 1)[0] + "\u2026"
    return f"{what} \u00b7 {PAINTED_LABEL}" if provider == PROVIDER else what


def change_request(
    base: str,
    *,
    note: str = "",
    current: bytes | None = None,
    reference: bytes | None = None,
    library: Sequence[Attachment] = (),
    kept: Sequence[str] = (),
) -> tuple[str, list[Attachment]]:
    """The brief to send and the pictures to show for one painting.

    With ``note`` and ``current`` (an edit, the judge's fix, new words) GPT changes the current picture and keeps the
    rest: it sees that picture first, then the author's style reference if any (never the library: the picture already
    carries the style). Otherwise ``note`` (a redraw's twist) is added to the brief and GPT sees the author's reference,
    then the library's style sheets.

    ``kept`` are the author's earlier changes (an edit of an edit): the current picture already shows them, so the
    brief (which describes the picture before them) must not undo them."""
    note = note.strip()
    author = [Attachment(reference, "author_style", "author reference")] if reference is not None else []
    earlier = [k.strip() for k in kept if k.strip() and k.strip() != note]
    start = _start.get()
    if current is None and earlier and start is not None:
        # A redraw of a painting the author edited starts from the picture on show, so every edit stays.
        text = (
            f"{base}\nThe attached current picture is the starting point, not the brief above: it already includes these "
            f"changes the author asked for, and every one of them stays: {'; '.join(earlier)}.\n"
            "Redraw note: paint a fresh, more polished take of that picture" + (f". {note}" if note else ".")
        ) + lettering_rule(note or next((e for e in reversed(earlier) if quoted_words(e)), ""))
        return text, [Attachment(start, "current", "current picture"), *author][:MAX_ATTACHED]
    if note and current is not None:
        already = (
            "\nThe attached current picture is the starting point, not the brief above: it already includes these earlier "
            "changes, and every one of them stays: " + "; ".join(earlier) + "."
            if earlier
            else "\nThe attached current picture is the starting point: where it differs from the brief above, the picture wins."
        )
        text = f"{base}{already}\nChange: change the current picture as follows and keep everything else exactly as it is: {note}"
        return text + lettering_rule(note), [Attachment(current, "current", "current picture"), *author][:MAX_ATTACHED]
    text = f"{base}\nRedraw note: {note}{lettering_rule(note)}" if note else base
    return text, [*author, *library][:MAX_ATTACHED]


def attached(prompt: str, attachments: Sequence[Attachment]) -> str:
    """The brief with a list of what each attached picture is for, in order."""
    if not attachments:
        return prompt
    roles = "\n".join(f"{n}. {ROLE_TEXT[a.role]}" for n, a in enumerate(attachments, 1))
    return f"{prompt}\nAttached pictures, in order:\n{roles}"


def normalize(png: bytes) -> tuple[bytes, int, int]:
    """A painting exactly as GPT made it (it paints 3:2, square or 2:3), as PNG bytes with its real size. Never
    cropped or padded: the pictures (and their lettering) are shown whole, in their own shape."""
    with Image.open(io.BytesIO(png)) as source:
        width, height = source.size
        if source.format == "PNG":
            return png, width, height
        out = io.BytesIO()
        source.convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue(), width, height


# A failure that comes back this fast (seconds) was a hiccup, not a long painting gone wrong: worth one more try.
RETRY_WITHIN = 90.0
RETRY_WAIT = 2.0
# Why the paintings of the current image were not made, in the author's words (set by the image service; one list for
# all of an image's candidates). None = nobody is listening.
_misses: ContextVar[list[str] | None] = ContextVar("paint_misses", default=None)


@contextmanager
def paint_misses() -> Iterator[list[str]]:
    """Collect why paintings failed inside this block, so the card can say it instead of silently showing a drawing."""
    found: list[str] = []
    token = _misses.set(found)
    try:
        yield found
    finally:
        _misses.reset(token)


def miss_reason(exc: Exception) -> str:
    """Why a painting was not made, in words an author can act on."""
    if isinstance(exc, LLMSignInError):
        return "ChatGPT is not signed in"
    if isinstance(exc, LLMQuotaError):
        return "ChatGPT reached its usage limit"
    if isinstance(exc, LLMTimeoutError):
        return "ChatGPT took too long"
    if isinstance(exc, LLMRefusalError):
        return "ChatGPT turned this one down"
    return "ChatGPT could not finish the painting"


def why_missed() -> str:
    """Why this image's paintings failed so far ("" when none did, or nobody is listening)."""
    return "; ".join(_misses.get() or [])


def failed(what: str, then: str) -> str:
    """The author's message when a painting they need could not be made: why, and what works now."""
    refused = "you asked for it drawn by code" if chosen_medium() == "draw" else ""
    why = refused or why_missed() or "ChatGPT is not signed in, or GPT image generation is off (Settings, Optional models)"
    return f"{what}, and it could not: {why}. {then}"


def nobody_drawn() -> str:
    """The author's message when they asked a drawn picture for a person or an animal and it could not be painted."""
    then = "Try again later, ask for a change without them, or turn on Freeform to have code draw them anyway."
    return failed("People and animals are painted by ChatGPT", then)


def _missed(exc: Exception) -> None:
    note_miss(miss_reason(exc))


def note_miss(reason: str) -> None:
    """Remember why a painting is not on show, in words that read before "so code drew this picture"."""
    log.warning("A painting was not made: %s", reason)
    if (found := _misses.get()) is not None and reason not in found:
        found.append(reason)


async def paint(
    llm: LLM,
    prompt: str,
    *,
    attachments: Sequence[Attachment] = (),
    usage: UsageSink | None = None,
) -> tuple[bytes, int, int] | None:
    """One painting as ``(png, width, height)`` in the shape GPT painted it, or None when painting is unavailable or
    fails (a painting never fails an image). ``attachments`` are shown to GPT in order and named in the brief. A quick
    hiccup is tried once more; a refusal, a usage limit, a lost sign-in or a timeout is not. The reason for a miss goes
    to ``paint_misses``."""
    if not await can_paint(llm):
        if not paint_paused(llm):
            _missed(LLMSignInError("signed out"))
        return None
    shown = list(attachments)[:MAX_ATTACHED]
    text = attached(prompt, shown)
    briefs = paint_log.get()
    if briefs is not None:
        briefs.append({"brief": text, "attachments": [(a.role, a.source) for a in shown], "pngs": [a.png for a in shown]})
    for attempt in range(2):
        started = time.monotonic()
        try:
            png = await llm.paint(text, images=[a.png for a in shown] or None, usage=usage)  # type: ignore[attr-defined]
            return normalize(png)
        except (LLMQuotaError, LLMSignInError, LLMTimeoutError, LLMRefusalError) as exc:
            _missed(exc)
            return None
        except (LLMError, OSError, ValueError) as exc:
            if attempt or time.monotonic() - started > RETRY_WITHIN:
                _missed(exc)
                return None
            log.info("A painting failed quickly; trying once more.")
            await asyncio.sleep(RETRY_WAIT)
    return None


def spec(prompt: str, **extra: Any) -> str:
    """The stored spec of a painting: its prompt, so a redraw or an edit can paint again."""
    return json.dumps({"raster": True, "prompt": prompt, **extra})


def load(spec_text: str) -> dict[str, Any] | None:
    try:
        data = json.loads(spec_text) if spec_text else None
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) and data.get("raster") else None
