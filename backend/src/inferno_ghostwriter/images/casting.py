"""Who plays the characters in a painting. Code rolls the dice, not the model, so the mix holds over a whole blog.

Only GPT paints people and creatures; a picture drawn by code never has any (``medium.NO_CHARACTERS``). The house cast
is people (``paint_kind``), with a robot now and then. A dog, a cat or a ghost leads a picture only when the author asks.

The author can ask for a kind (a Redraw options cast pin, an image note, or an Edit that stays with the image, such as
"make it a human"), and every character is original: no real person's likeness and nobody else's character.

**The one exception is a famous meme format**, which is recognized by its original: its cast is pinned to the
original's (``memes.scenes.PINNED_CAST``: people, the dog of This is fine, the comet's dinosaurs; no roll), and it is painted as a
stylized cartoon homage (``HOMAGE``, ``homage_cast_line``): the original's wardrobe, hair, build, pose and expression,
never photoreal. The author can still ask for another kind, which then wears the original's wardrobe."""

from __future__ import annotations

import hashlib
import re
from collections.abc import Collection, Iterable

from inferno_ghostwriter.images import raster
from inferno_ghostwriter.images.likeness import HOMAGE as HOMAGE

# The house cast and its shares (they sum to 1); dogs, cats and ghosts only when asked.
PAINT_CAST: tuple[tuple[str, float], ...] = (("person", 0.94), ("robot", 0.06))
PAINT_KINDS = ("person", "dog", "cat", "robot", "ghost")
# Cast tweak ids (images/remix.py) and the words an author uses, mapped to a kind.
_TWEAK_KINDS = {"dogs": "dog", "people": "person", "cats": "cat", "robots": "robot"}
_WORDS = (
    ("ghost", re.compile(r"\bghosts?\b", re.I)),
    ("robot", re.compile(r"\b(robots?|bots?|androids?)\b", re.I)),
    ("cat", re.compile(r"\b(cats?|kittens?|kitty)\b", re.I)),
    ("dog", re.compile(r"\b(dogs?|pupp(y|ies))\b", re.I)),
    ("person", re.compile(r"\b(people|persons?|humans?)\b", re.I)),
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
# What a famous meme's original may star besides the kinds above: the animals its scene describes, or no one at all.
CREATURE, NOBODY = "creature", "nobody"
_NO_ONE = "Nobody: no people and no animals, only the things the Subject describes."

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
    r"\b(no|not|never|avoid|without|skip|fewer|too\s+many|remove|removing|removed|drop|delete|lose|instead\s+of|rather\s+than|get\s+rid\s+of)\b"
    r"|\b(don't|dont|do\s+not|doesn't|shouldn't|stop)\b",
    re.I,
)
# A new clause after a negation ("no robots, make it a human"): only then can it ask for a kind again.
_CLAUSE = re.compile(r",|;|\bbut\b|\binstead\b|\bjust\b", re.I)
_ASKING = re.compile(r"\b(make|turn|into|do|use|want|draw|as|be|with|add|keep)\b", re.I)
_SENTENCE_END = re.compile(r"[.!?;\n]")
# An edit often quotes the picture's own words ("people who like pie charts"), so a kind counts from an edit only in a
# sentence that is about the cast.
_KIND = r"(people|persons?|humans?|dogs?|pupp(?:y|ies)|cats?|kittens?|robots?|bots?|ghosts?)\b"
_CAST_CUE = re.compile(
    rf"\b((make|turn|use|want)\s+((them|everyone|everybody|it)\s+)?(all\s+)?(an?\s+)?{_KIND}|characters?|figures?|cast|into|turn|swap|replace|add\s+(an?|some|two|three)|make\s+(it|this|that|them|him|her|the\s+\w+)\s+(an?|into)|do\s+an?|as\s+an?|played\s+by)\b",
    re.I,
)
# In a meme whose original already has the animal (the cat of Yelling at the cat), naming it is about that animal. Only a
# sentence that hands the kind to everybody recasts ("make everyone cats", "turn the women into cats").
_EVERYONE = r"(everyone|everybody|all|them|people|humans?|wom[ae]n|m[ae]n|characters?|cast)"
_RECASTS_ALL = re.compile(
    rf"\bmake\s+(the\s+)?{_EVERYONE}\s+(all\s+)?(an?\s+)?{_KIND}|\b{_EVERYONE}\b(\s+\w+){{0,2}}?\s+(into|as|by)\s+(an?\s+)?{_KIND}",
    re.I,
)
# What the app itself writes into a note (``roundRequest`` in frontend/src/lib/imageRoom.ts): the ticked formats' names
# and the ideas to riff on. They name memes and jokes, never who should play them.
_APP_TEXT = re.compile(
    r"Pitch only in these formats:[^;]*(?:;|$)|More ideas like (?:this one|these), each a different take: "
    r'(?:"[^\n]*?"(?: \([^\n]*?\))?(?:; |$))+'
)
# An animal that is part of a meme's name ("do the yelling cat one", "a strong dog meme").
_MEME_NAME = re.compile(
    r"\byell\w*\s+(at\s+)?(the\s+|a\s+)?cat\b|\b(strong|weak)\s+dog\b|\b(cats?|dogs?|robots?)\s+(memes?|formats?|templates?|one)\b", re.I
)
# A note this short is only the ask ("dogs please").
_BARE_ASK = 2


def asked_in(
    text: str, words: tuple[tuple[str, re.Pattern[str]], ...], *, cue: bool = False, bare: bool = False, present: Collection[str] = ()
) -> str:
    """The kind a piece of the author's text asks for ("" = none): the last kind it names that no "remove", "no" or
    "instead of" earlier in the same sentence takes away. "Turn the robot into a human" asks for a person; "remove the
    human completely" asks for nothing. ``cue`` (for edits, and
    for a famous meme's notes) also needs the sentence to be about the cast, or with ``bare`` to be nothing but the ask.
    ``present`` are the animals the original already has: a sentence naming one is about it, not about the whole cast."""
    text = text or ""
    best = (-1, "")
    for kind, pattern in words:
        for match in pattern.finditer(text):
            start = max((m.end() for m in _SENTENCE_END.finditer(text, 0, match.start())), default=0)
            end = next((m.start() for m in _SENTENCE_END.finditer(text, match.end())), len(text))
            sentence = text[start:end]
            if cue and not _CAST_CUE.search(sentence) and not (bare and len(sentence.split()) <= _BARE_ASK):
                continue
            if any(known in present and named.search(sentence) for known, named in words) and not _RECASTS_ALL.search(sentence):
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
    edits: Iterable[str] = (),
    homage: bool = False,
    present: Collection[str] = (),
) -> str:
    """The kind the author asked for ("" = no ask, use the default mix). A pin beats a note beats the author's standing
    edits (newest first: "make it a human" keeps holding on the next redraw).

    A note may describe a scene ("a cat knocks it over"), except for a famous meme (``homage``): its cast is the
    original's, and a recast changes every role, so there the note must ask for it. ``present``: see ``asked_in``. The
    words the app adds to a note and the names of memes never count."""
    for tid in tweak_ids:
        if tid in _TWEAK_KINDS:
            return _TWEAK_KINDS[tid]
    if kind := asked_in(cast, _WORDS):
        return kind
    if kind := asked_in(_MEME_NAME.sub("", _APP_TEXT.sub("", note)), _WORDS, cue=homage, bare=True, present=present):
        return kind
    for text in reversed(list(edits)):
        if kind := asked_in(_MEME_NAME.sub("", text), _WORDS, cue=True, present=present):
            return kind
    return ""


def paint_kind(seed: str, requested: str = "") -> str:
    """Who leads a painting: ``requested`` if the author asked (any painted kind, a ghost included), else the house cast by
    a stable roll of ``seed`` and the redraw round: people, now and then a robot, never an animal or a ghost."""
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
    if kind == NOBODY:
        return _NO_ONE
    if kind == CREATURE:
        return f"Exactly the animals (and anyone else) the Subject describes, as our own original cartoon characters. {NO_LIKENESS}"
    if kind == "person" or kind not in PAINT_LOOKS:
        return f"{PAINT_LOOKS['person'][0].upper()}{PAINT_LOOKS['person'][1:]}. {NO_LIKENESS}"
    return f"The main character is {PAINT_LOOKS[kind]}; anyone else is one of {PAINT_LOOKS['person']}. {NO_LIKENESS}"


def homage_cast_line(kind: str, lead: str = "person") -> str:
    """The brief's Characters line for a painted homage of a famous meme whose original lead is ``lead``: the original's
    own cast, unless the author asked for another ``kind`` (who then wears the original's wardrobe and strikes its poses)."""
    if lead == NOBODY:
        asked = f"The original has nobody in it; add one small onlooker, {PAINT_LOOKS[kind]}." if kind in PAINT_LOOKS else _NO_ONE
        return f"{asked} A stylized cartoon homage of the original picture, never a traced copy."
    if kind == lead or kind not in PAINT_LOOKS:
        return (
            "The original meme's own cast, exactly as the Subject describes them (wardrobe, hair, build, pose, face), "
            "redrawn as stylized cartoon characters in the Look above: a homage, never a photoreal likeness."
        )
    return (
        f"Recast (this replaces who plays it in the Subject): every role is played by {PAINT_LOOKS[kind]}, wearing the "
        "original's wardrobe and striking the original's poses and expressions, so the meme still reads at a glance."
    )


def animals_in(text: str) -> frozenset[str]:
    """The kinds besides people that ``text`` names (who is in a meme's original picture)."""
    return frozenset(kind for kind, pattern in _WORDS if kind != "person" and pattern.search(text or ""))


def mentions_character(text: str) -> bool:
    """Whether a pitch describes someone in the picture (a person, a team, a dog...)."""
    return bool(_CHARACTER_WORDS.search(text or ""))
