"""Who plays the characters. Code rolls the dice, not the model, so the mix holds over a whole blog.

**Drawn by code** (the figure library, staged memes): people about three times in four, dogs the rest
(``pick_kind``); the figure library draws nothing else.

**Painted by GPT** (``paint_kind``): the house cast of the author's character kit, focused on people: a person about
four times in five, now and then a dog, a cat or a robot. A ghost appears only when the author asks for one.

Either way the author can ask for a kind (a Redraw options cast pin, an image note, an Edit that stays with the image
such as "make it a human", or a ``cast:`` priority), and every character is original: no real person's likeness and nobody else's character.

**The one exception is a famous meme format**, which is recognized by its original: its cast is pinned to the
original's (``memes.scenes.PINNED_CAST``: people, and the dog of This is fine; no roll), and a painting draws them as a
stylized cartoon homage (``HOMAGE``, ``homage_cast_line``): the original's wardrobe, hair, build, pose and expression,
never photoreal. The author can still ask for another kind, which then wears the original's wardrobe."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable

from inferno_ghostwriter.images import raster
from inferno_ghostwriter.images.likeness import HOMAGE as HOMAGE

PERSON_SHARE = 0.75
DEFAULT_KINDS = ("person", "dog")
# Cast tweak ids (images/remix.py) and the words an author uses, mapped to a drawable kind.
_TWEAK_KINDS = {"dogs": "dog", "people": "person"}
_WORDS = (
    ("dog", re.compile(r"\b(dogs?|pupp(y|ies))\b", re.I)),
    ("person", re.compile(r"\b(people|persons?|humans?)\b", re.I)),
)

# The painted house cast and its shares (they sum to 1); ghosts only when asked.
PAINT_CAST: tuple[tuple[str, float], ...] = (("person", 0.80), ("dog", 0.08), ("cat", 0.06), ("robot", 0.06))
PAINT_KINDS = ("person", "dog", "cat", "robot", "ghost")
_PAINT_TWEAKS = {**_TWEAK_KINDS, "cats": "cat", "robots": "robot", "ghosts": "ghost"}
_PAINT_WORDS = (
    ("ghost", re.compile(r"\bghosts?\b", re.I)),
    ("robot", re.compile(r"\b(robots?|bots?|androids?)\b", re.I)),
    ("cat", re.compile(r"\b(cats?|kittens?|kitty)\b", re.I)),
    *_WORDS,
)
# How each painted kind looks, after the author's character kit (bold inked comic style).
PAINT_LOOKS = {
    "person": "original cartoon people in the house comic style, dressed for the scene, varied ages and skin tones",
    "dog": "a friendly cartoon dog (a golden or brown-and-white dog: four legs, a tail, maybe a bandana or sunglasses)",
    "cat": "a cartoon cat (an orange tabby or a sleek black cat with big green eyes and a collar)",
    "robot": "a friendly cartoon robot (white and chrome, a dark visor face with glowing cyan eyes)",
    "ghost": "a friendly cartoon ghost (soft, translucent, pale blue)",
}
NO_LIKENESS = "No real person's likeness and nobody else's character."

# Words that say a picture has someone in it (it is then painted in the comic look).
_CHARACTER_WORDS = re.compile(
    r"\b(person|people|man|woman|men|women|kid|child|engineer|developer|analyst|scientist|manager|team|colleague|"
    r"user|customer|author|he|she|someone|character|dogs?|cats?|robots?|crowd|chef|doctor|boss)\b",
    re.I,
)


def _roll(seed: str) -> float:
    return int(hashlib.sha256(seed.encode()).hexdigest()[:8], 16) / 0x100000000


# Words that take a kind away ("remove the human", "no robots", "instead of a dog"), and words that ask for one again
# between such a word and the kind ("no robots, make it a human").
_NEGATION = re.compile(
    r"\b(no|not|never|avoid|without|remove|removing|removed|drop|delete|lose|instead\s+of|rather\s+than|get\s+rid\s+of)\b"
    r"|\b(don't|dont|do\s+not|doesn't|shouldn't|stop)\b",
    re.I,
)
# A new clause after a negation ("no robots, make it a human"): only then can it ask for a kind again.
_CLAUSE = re.compile(r",|;|\bbut\b|\binstead\b|\bjust\b", re.I)
_ASKING = re.compile(r"\b(make|turn|into|do|use|want|draw|as|be|with|add|keep)\b", re.I)
_SENTENCE_END = re.compile(r"[.!?;\n]")
# An edit often quotes the picture's own words ("people who like pie charts"), so a kind counts from an edit only in a
# sentence that is about the cast.
_CAST_CUE = re.compile(
    r"\b(characters?|figures?|cast|into|turn|swap|replace|make\s+(it|this|that|them|him|her|the\s+\w+)\s+(an?|into)|do\s+an?|as\s+an?|played\s+by)\b",
    re.I,
)


def asked_in(text: str, words: tuple[tuple[str, re.Pattern[str]], ...], *, cue: bool = False) -> str:
    """The kind a piece of the author's text asks for ("" = none): the last kind it names that no "remove", "no" or
    "instead of" earlier in the same sentence takes away. "Turn the robot into a human" asks for a person; "remove the
    human completely" asks for nothing. ``cue`` (for edits) also needs the sentence to be about the cast."""
    best = (-1, "")
    for kind, pattern in words:
        for match in pattern.finditer(text or ""):
            start = max((m.end() for m in _SENTENCE_END.finditer(text, 0, match.start())), default=0)
            end = next((m.start() for m in _SENTENCE_END.finditer(text, match.end())), len(text))
            if cue and not _CAST_CUE.search(text[start:end]):
                continue
            before = text[start : match.start()]
            negations = list(_NEGATION.finditer(before))
            after = before[negations[-1].end() :] if negations else ""
            clause = _CLAUSE.search(after)
            if negations and not (clause and _ASKING.search(after[clause.end() :])):
                continue
            if match.start() > best[0]:
                best = (match.start(), kind)
    return best[1]


def requested_kind(
    *,
    cast: str = "",
    note: str = "",
    tweak_ids: Iterable[str] = (),
    priorities: dict[str, str] | None = None,
    painted: bool = False,
    edits: Iterable[str] = (),
) -> str:
    """The kind the author asked for ("" = no ask, use the default mix). A pin beats a note beats the author's standing
    edits (newest first: "make it a human" keeps holding on the next redraw) beats a preference.

    ``painted`` also understands cats, robots and ghosts (GPT paints them; the figure library does not)."""
    tweaks, words = (_PAINT_TWEAKS, _PAINT_WORDS) if painted else (_TWEAK_KINDS, _WORDS)
    for tid in tweak_ids:
        if tid in tweaks:
            return tweaks[tid]
    for text in (cast, note):
        if kind := asked_in(text, words):
            return kind
    for text in reversed(list(edits)):
        if kind := asked_in(text, words, cue=True):
            return kind
    for tag, level in (priorities or {}).items():
        if level == "prefer" and tag.startswith("cast:") and tag[5:] in tweaks:
            return tweaks[tag[5:]]
    return ""


def pick_kind(seed: str, requested: str = "") -> str:
    """For code drawing: ``requested`` if the author asked (person or dog), else person or dog by a stable roll of
    ``seed`` and the redraw round. Any other kind is ignored (the figure library draws only people and dogs)."""
    if requested in DEFAULT_KINDS:
        return requested
    roll = _roll(f"cast:{seed}:{raster.current_round()}")
    return "person" if roll < PERSON_SHARE else "dog"


def paint_kind(seed: str, requested: str = "") -> str:
    """For a painting: ``requested`` if the author asked (any painted kind, a ghost included), else the house cast by
    a stable roll of ``seed`` and the redraw round: mostly people, sometimes a dog, a cat or a robot, never a ghost."""
    if requested in PAINT_KINDS:
        return requested
    roll = _roll(f"paint-cast:{seed}:{raster.current_round()}")
    total = 0.0
    for kind, share in PAINT_CAST:
        total += share
        if roll < total:
            return kind
    return "person"


def cast_line(kind: str) -> str:
    """The brief's Characters line for a painting whose main character is ``kind``."""
    if kind == "person" or kind not in PAINT_LOOKS:
        return f"{PAINT_LOOKS['person'][0].upper()}{PAINT_LOOKS['person'][1:]}. {NO_LIKENESS}"
    return f"The main character is {PAINT_LOOKS[kind]}; anyone else is one of {PAINT_LOOKS['person']}. {NO_LIKENESS}"


def homage_cast_line(kind: str, lead: str = "person") -> str:
    """The brief's Characters line for a painted homage of a famous meme whose original lead is ``lead``: the original's
    own cast, unless the author asked for another ``kind`` (who then wears the original's wardrobe and strikes its poses)."""
    if kind == lead or kind not in PAINT_LOOKS:
        return (
            "The original meme's own cast, exactly as the Subject describes them (wardrobe, hair, build, pose, face), "
            "redrawn as stylized cartoon characters in the Look above: a homage, never a photoreal likeness."
        )
    return (
        f"Recast (this replaces who plays it in the Subject): every role is played by {PAINT_LOOKS[kind]}, wearing the "
        "original's wardrobe and striking the original's poses and expressions, so the meme still reads at a glance."
    )


def mentions_character(text: str) -> bool:
    """Whether a pitch describes someone in the picture (a person, a team, a dog...)."""
    return bool(_CHARACTER_WORDS.search(text or ""))
