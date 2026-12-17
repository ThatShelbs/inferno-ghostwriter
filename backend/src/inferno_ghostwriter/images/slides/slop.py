"""The free check that keeps slides from looking machine-made, run before anything is judged.

A slide generator's tells are well known: a footer nobody asked for, a page number, a "Source:" line, a title bar, a
wall of bullets, every box the same size with the same amount of text, no room to breathe, and language that sounds
engineered ("not just X, but Y", "Faster. Smarter. Better.", "unlock", "seamless"). ``clean`` removes what code can
remove on its own (footers, page numbers, source and confidentiality lines, edge bands, emoji, unknown icons, dangling
connectors, boxes off the canvas). ``problems`` names what needs the designer: each line costs one targeted repair
(``base.draw_with_retry``), and the last attempt is drawn as it is. An author's own edit, a hand-edited source and
Freeform are checked only for what would break the drawing (``strict=False``).
"""

from __future__ import annotations

import re
from collections import Counter

from inferno_ghostwriter.images.slides.icons import known
from inferno_ghostwriter.images.slides.render import ROLES, Laid
from inferno_ghostwriter.images.slides.spec import SlideElement, SlideSpec, size_of

# Words a skimmer can take in at a glance; past this a picture has become a page.
WORD_BUDGET = {"16:9": 42, "3:2": 42, "1:1": 34, "4:5": 34, "banner": 24}
ICON_WORD_BUDGET = 18
MAX_TEXTS = 9
MAX_ICONS = 6
MAX_FOCUS = 2
# Words one element may hold, by role.
ROLE_WORDS = {"headline": 12, "number": 3, "label": 6, "body": 16, "note": 12}
# At most this share of the canvas may be covered by shapes, icons and words.
MAX_COVER = 0.52
# Nothing closer to an edge than this share of the canvas's shorter side.
MARGIN = 0.04
# Named layouts (``slides/archetypes.py``) whose code placement guarantees size variety and air: for them the
# identical-card and coverage checks are skipped; every other check still applies.
SIZED_LAYOUTS = frozenset({"key_points", "stat_trio", "roadmap", "icon_row"})

# Emoji and pictographs (typographic arrows such as "→" stay: they are words' punctuation on a slide).
_EMOJI = re.compile("[\U0001f000-\U0001faff☀-➿⭐️]")
# A page number counts only in the header or footer strip (a big number elsewhere is the point of the slide).
_PAGE_NUMBER = re.compile(r"^\s*(?:\d{1,3}|\d{1,3}\s*/\s*\d{1,3}|(?:page|slide|p\.)\s*\d+)\s*$", re.IGNORECASE)
_FOOTER = re.compile(
    r"^\s*sources?\s*:|\bconfidential\b|\bproprietary\b|all rights reserved|\binternal use\b|©|\(c\)\s*\d{4}"
    r"|https?://|\bwww\.|^\s*(?:made|created|generated|designed)\s+(?:with|by)\b|\bthank you\b|^\s*q\s*&\s*a\s*$",
    re.IGNORECASE,
)
_TOPIC_HEADLINE = re.compile(
    r"^\s*(?:overview|introduction|agenda|summary|conclusions?|key (?:takeaways?|points|insights)|next steps|"
    r"background|context|the problem|the solution|our approach|recap|why it matters|in summary)\s*[:.!]?\s*$",
    re.IGNORECASE,
)
_BUZZ = re.compile(
    r"\b(?:leverag\w*|seamless\w*|unlock\w*|empower\w*|synerg\w*|game[- ]?chang\w*|revolutioni[sz]\w*|harness\w*|"
    r"elevat\w*|delv\w*|paradigm shift|cutting[- ]edge|holistic\w*|supercharg\w*|turbocharg\w*|next[- ]level|"
    r"best[- ]in[- ]class|world[- ]class|transformative|unleash\w*|streamlin\w*|robust solution|end[- ]to[- ]end solution|"
    r"mission[- ]critical|actionable insights?|drive value|value[- ]add|state[- ]of[- ]the[- ]art)\b",
    re.IGNORECASE,
)
_NOT_JUST = r"\bnot (?:just|only|merely|simply) [^.;:]{1,48}[,;—–-]\s*(?:but|it'?s)\b"
_ISNT = r"\b(?:isn'?t|aren'?t|wasn'?t) (?:just |only |about )?[^.;:]{1,36}[,;—–-]\s*(?:it'?s|they'?re)\b"
_STOCK = (
    r"\b(?:the future of|key takeaways?|in (?:summary|conclusion)|why (?:it|this) matters|let'?s dive|the bottom line|"
    r"the secret (?:to|of)|here'?s (?:the thing|why)|at the end of the day|in today'?s)\b"
)
_FORMULAS = [
    (re.compile(_NOT_JUST, re.IGNORECASE), '"not just X, but Y"'),
    (re.compile(_ISNT, re.IGNORECASE), "\"it isn't X, it's Y\""),
    (re.compile(_STOCK, re.IGNORECASE), "a stock slide phrase"),
]
_TRIAD = re.compile(r"^\s*(?:[\w'’-]+(?:\s[\w'’-]+)?[.!]\s+){2,}[\w'’-]+(?:\s[\w'’-]+)?[.!]?\s*$")
_COLON_TITLE = re.compile(r"^[^:]{2,40}:\s+(?:the|a|an|how|why|your|what|from|beyond|unlocking|mastering)\b", re.IGNORECASE)
_BULLET = re.compile(r"(?:^|\n)\s*(?:[•●▪◦‣∙·*-]|\d+[.)])\s+")


def words(text: str) -> int:
    return len(text.split())


def _texts(spec: SlideSpec) -> list[SlideElement]:
    return [e for e in spec.elements if e.text.strip() and e.type != "connector"] + [
        e for e in spec.elements if e.text.strip() and e.type == "connector"
    ]


def _band(e: SlideElement, height: float) -> bool:
    """Whether an element sits in the strip along the top or bottom edge, where headers and footers live."""
    return e.y + e.h >= height * 0.88 or e.y <= height * 0.06


def clean(spec: SlideSpec, *, strict: bool = True) -> tuple[SlideSpec, list[str]]:
    """``spec`` with what code can fix on its own fixed, and what it removed (one line each)."""
    width, height = size_of(spec)
    removed: list[str] = []
    kept: list[SlideElement] = []
    for e in spec.elements:
        e = e.model_copy()
        if strict and e.text and _EMOJI.search(e.text):
            e.text = " ".join(_EMOJI.sub("", e.text).split())
            removed.append(f"emoji in `{e.id}`")
        page_number = e.role != "number" and _band(e, height) and _PAGE_NUMBER.match(e.text)
        if strict and e.type == "text" and (_FOOTER.search(e.text) or page_number):
            removed.append(f"footer-like text `{e.id}` ({e.text[:40]})")
            continue
        if strict and e.type == "shape" and e.w >= width * 0.8 and e.h <= height * 0.14 and _band(e, height):
            removed.append(f"a header or footer band `{e.id}`")
            continue
        if e.type == "icon" and not known(e.icon):
            removed.append(f"unknown icon `{e.icon}`")
            continue
        if e.type != "connector":
            # Keep every box on the canvas.
            e.w, e.h = min(max(0.0, e.w), width), min(max(0.0, e.h), height)
            e.x, e.y = min(max(0.0, e.x), width - e.w), min(max(0.0, e.y), height - e.h)
        kept.append(e)
    ids = {e.id for e in kept if e.type != "connector"}
    out = []
    for e in kept:
        if e.type == "connector" and (e.start not in ids or e.end not in ids or e.start == e.end):
            removed.append(f"connector `{e.id}` with a missing end")
            continue
        out.append(e)
    return spec.model_copy(update={"elements": out}), removed


def _overlap(a: SlideElement, b: SlideElement) -> float:
    """The share of the smaller box that the two boxes share."""
    w = min(a.x + a.w, b.x + b.w) - max(a.x, b.x)
    h = min(a.y + a.h, b.y + b.h) - max(a.y, b.y)
    if w <= 0 or h <= 0:
        return 0.0
    return w * h / max(1.0, min(a.w * a.h, b.w * b.h))


def _inside(inner: SlideElement, outer: SlideElement, slack: float = 6) -> bool:
    return (
        inner.x >= outer.x - slack
        and inner.y >= outer.y - slack
        and inner.x + inner.w <= outer.x + outer.w + slack
        and inner.y + inner.h <= outer.y + outer.h + slack
    )


def _coverage(spec: SlideSpec) -> float:
    """The share of the canvas under shapes, icons, bars and words (dividers and connectors are lines, not area)."""
    width, height = size_of(spec)
    cols, rows = 160, max(1, round(160 * height / width))
    cw, ch = width / cols, height / rows
    covered: set[tuple[int, int]] = set()
    for e in spec.elements:
        if e.type == "connector" or (e.type == "shape" and (e.shape == "divider" or (e.fill == "none" and not e.text))):
            continue
        for i in range(int(e.x // cw), min(cols, int((e.x + e.w) // cw) + 1)):
            for j in range(int(e.y // ch), min(rows, int((e.y + e.h) // ch) + 1)):
                covered.add((i, j))
    return len(covered) / (cols * rows)


def _uniform_cards(spec: SlideSpec) -> bool:
    """Four or more same-size boxes that each carry a sentence: the identical-card grid of a template deck."""
    sizes = Counter(
        (round(e.w / 8), round(e.h / 8))
        for e in spec.elements
        if e.type == "shape" and e.shape not in ("divider",) and e.fill != "none" and e.w * e.h > 0
    )
    for (w, h), count in sizes.items():
        if count < 4:
            continue
        boxes = [e for e in spec.elements if e.type == "shape" and (round(e.w / 8), round(e.h / 8)) == (w, h)]
        wordy = 0
        for box in boxes:
            inside = words(box.text) + sum(words(t.text) for t in spec.elements if t.type == "text" and _inside(t, box))
            wordy += inside >= 6
        if wordy >= 4:
            return True
    return False


def problems(spec: SlideSpec, laid: Laid, *, kind: str = "diagram", post: str = "", strict: bool = True, archetype: str = "") -> list[str]:
    """What the designer must fix, one line each ([] = good to judge). ``post`` is the post's text: a word the author
    uses there is theirs, not a buzzword. ``archetype`` names the layout the slide was placed by (``archetypes.LAYOUTS``;
    '' = free placement): one in ``SIZED_LAYOUTS`` skips the identical-card and coverage checks."""
    sized = archetype in SIZED_LAYOUTS
    found: list[str] = []
    width, height = size_of(spec)
    texts = _texts(spec)
    drawn = [e for e in spec.elements if e.type != "connector"]
    if not drawn:
        return ["The slide is empty: lay out the idea with a few shapes, icons and words."]
    # Words and boxes collide: always a problem, also for the author's own edits.
    for i, a in enumerate(drawn):
        for b in drawn[i + 1 :]:
            if _overlap(a, b) > 0.06 and not (_inside(a, b) or _inside(b, a)):
                found.append(f"`{a.id}` and `{b.id}` overlap: move one so they sit apart (or put one wholly inside the other).")
    if not strict:
        return found[:8]
    total = sum(words(e.text) for e in texts)
    budget = ICON_WORD_BUDGET if kind == "icon" else WORD_BUDGET.get(spec.canvas, 42)
    if total > budget:
        found.append(f"{total} words on the slide; keep it to {budget} or fewer (cut whole elements, not just letters).")
    if len(texts) > MAX_TEXTS:
        found.append(f"{len(texts)} pieces of text; use {MAX_TEXTS} or fewer (merge or drop the least important).")
    headlines = [e for e in texts if e.role == "headline"]
    if len(headlines) > 1:
        found.append("More than one headline: keep one, or none (the caption already titles the picture).")
    for e in headlines:
        if _TOPIC_HEADLINE.match(e.text):
            found.append(f"The headline `{e.id}` is a topic label ({e.text!r}): make it the claim itself, or drop it.")
        if _COLON_TITLE.match(e.text):
            found.append(f"The headline `{e.id}` is a colon title ({e.text!r}): say the point plainly in one clause.")
    for e in texts:
        cap = ROLE_WORDS.get(e.role, 12)
        if words(e.text) > cap:
            found.append(f"`{e.id}` has {words(e.text)} words for a {e.role}; at most {cap}.")
        if _BULLET.search(e.text) or e.text.count("\n") >= 2:
            found.append(f"`{e.id}` is a bullet list: show the items as separate shapes or icons, or keep the one that matters.")
        if "!" in e.text:
            found.append(f"`{e.id}` uses an exclamation mark: let the idea carry the energy.")
        if _TRIAD.match(e.text):
            found.append(f"`{e.id}` is a three-beat slogan ({e.text!r}): say one concrete thing instead.")
        for pattern, name in _FORMULAS:
            if pattern.search(e.text):
                found.append(f"`{e.id}` uses {name} ({e.text!r}): write it the way the author would say it.")
        for match in _BUZZ.finditer(e.text):
            if match.group(0).lower() not in post.lower():
                found.append(f"`{e.id}` uses the buzzword {match.group(0)!r}: use the post's own plain word.")
        if e.role in ("body", "note") and words(e.text) >= 4 and all(w[:1].isupper() for w in e.text.split() if w[:1].isalpha()):
            found.append(f"`{e.id}` is in Title Case: write a sentence in sentence case.")
    sizes = laid.text_sizes()
    for e in texts:
        floor = ROLES.get("label" if e.type == "bar" else e.role, ROLES["label"])[2]
        if e.type != "connector" and sizes.get(e.id, floor) < floor:
            found.append(f"`{e.id}` had to shrink to {sizes[e.id]}px to fit: give it a bigger box or fewer words.")
    labels = [e.text.split()[0].lower() for e in texts if e.role == "label" and e.text.split()]
    if labels and (common := Counter(labels).most_common(1)[0])[1] >= 4:
        found.append(f"{common[1]} labels start with {common[0]!r}: a repeated template; name each part in its own words.")
    icons = [e for e in spec.elements if e.type == "icon"]
    if len(icons) > MAX_ICONS:
        found.append(f"{len(icons)} icons; use {MAX_ICONS} or fewer, and only where an icon says something a label would.")
    if sum(e.focus for e in spec.elements) > MAX_FOCUS:
        found.append("Too many focus elements: mark the one thing the reader should see first (two at most).")
    if not any(e.focus for e in spec.elements) and len(drawn) >= 4:
        found.append("Nothing is the focus: set `focus` on the one element the reader should see first.")
    cover = 0.0 if sized else _coverage(spec)
    if cover > MAX_COVER:
        found.append(
            f"Shapes and words cover {cover:.0%} of the slide; keep it under {MAX_COVER:.0%}: fewer or smaller elements, more empty space."
        )
    margin = MARGIN * min(width, height)
    crowded = [e.id for e in drawn if e.x < margin or e.y < margin or e.x + e.w > width - margin or e.y + e.h > height - margin]
    if crowded:
        found.append(f"{', '.join(f'`{i}`' for i in crowded[:4])} sit too close to the edge: keep {margin:.0f}px clear all round.")
    if not sized and _uniform_cards(spec):
        found.append("Four or more identical cards full of text: a template look. Vary size by importance, or show fewer.")
    return list(dict.fromkeys(found))[:10]
