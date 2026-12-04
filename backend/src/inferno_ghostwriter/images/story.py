"""Keeping image ideas tied to the story, and varied: anchors and angle cards.

* **Anchors.** Every pitch quotes the passage of the post it riffs on (``anchor``). Code checks the quote is really in
  the post (``anchored``); a pitch with a made-up anchor is ranked last, so the picture always serves a real moment.
* **Angle cards.** Before pitching, code deals a few seeded random cards into the prompt: two moments sampled from the
  post, a family mix and a tone. Every card must be covered, so two runs on the same post pitch different ideas while
  staying on the story. Pass a fresh ``seed`` on every redraw.
"""

from __future__ import annotations

import functools
import random
import re

from inferno_ghostwriter.images.base import PLACEHOLDER_RE
from inferno_ghostwriter.llm import SystemBlock

# How much of the post every image room sees, condensed by code (``clip_post``), and how much of its ending word
# for word (where the closing meme's callbacks pay off).
POST_LIMIT = 10000
POST_TAIL = 3000
# What a prompt says where the post used to be: the post now sits in the cached system prompt (``post_block``).
IN_SYSTEM = "(The post is in the system prompt, inside <post>.)"

TONES = (
    "deadpan and dry",
    "warm and relatable",
    "nerdy and precise",
    "absurd escalation",
    "quietly confident",
    "self-deprecating",
)


def _norm(text: str) -> str:
    text = re.sub(r"[*_`>#\[\]()]", " ", text.lower())
    text = re.sub(r"[“”\"'’‘]", "", text)
    return re.sub(r"\s+", " ", text).strip()


def anchored(anchor: str, markdown: str) -> bool:
    """Whether a pitch's quote appears in the post (ignoring case, punctuation marks, Markdown and spacing).

    An empty anchor is allowed (older pitches have none); a quote of three words or fewer proves nothing, so it passes."""
    quote = _norm(anchor).strip(" .,;:!?…")
    if len(quote.split()) <= 3:
        return True
    return quote in _norm(markdown)


_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(\[*`])")
_CODE_BLOCK = re.compile(r"```(\w*)\n(.*?)```", re.DOTALL)


def condense(markdown: str, limit: int) -> str:
    """The whole post shortened to ``limit`` characters (memoized: every room condenses the same post)."""
    return _condense(markdown, limit)


@functools.lru_cache(maxsize=32)
def _condense(markdown: str, limit: int) -> str:
    """The whole post shortened to ``limit`` characters by code, with no model call.

    Headings stay; code blocks and tables become one-line notes; each paragraph keeps its opening sentences,
    fewer of them the longer the post. Every kept sentence is the post's own text, so a pitch may still quote
    an anchor from it. A post that already fits comes back unchanged.
    """
    text = PLACEHOLDER_RE.sub("", markdown).strip()
    if len(text) <= limit:
        return text
    text = _CODE_BLOCK.sub(lambda m: f"[code block{f' ({m.group(1)})' if m.group(1) else ''}: {m.group(2).count(chr(10))} lines]", text)
    blocks = [b.strip() for b in re.split(r"\n\s*\n", text) if b.strip()]

    def shorten(block: str, keep: int) -> str:
        if block.startswith(("#", "[code block")):
            return block
        if block.startswith("|"):
            return f"[table: {block.count(chr(10)) + 1} rows]"
        sentences = _SENTENCE_END.split(" ".join(block.split()))
        return " ".join(sentences[:keep]) + (" ..." if len(sentences) > keep else "")

    out = text
    for keep in (3, 2, 1):
        out = "\n\n".join(shorten(b, keep) for b in blocks)
        if len(out) <= limit:
            return out
    return out[:limit].rsplit(" ", 1)[0] + "\n\n[... more of the post is omitted ...]"


def clip_post(markdown: str, limit: int = POST_LIMIT, tail: int = POST_TAIL) -> str:
    """The post without image placeholders, at most about ``limit`` characters.

    A long post is condensed by code (:func:`condense`: every section, each paragraph's opening sentences) rather
    than cut, so the whole story arrives in fewer tokens. ``tail`` keeps up to that many characters of the ending
    word for word, where the callbacks pay off.
    """
    text = PLACEHOLDER_RE.sub("", markdown).strip()
    if len(text) <= limit:
        return text
    if tail <= 0:
        return condense(text, limit)
    cut = text.find("\n\n", len(text) - tail)
    head, end = (text[:cut], text[cut:].strip()) if cut > 0 else (text[:-tail], text[-tail:])
    return f"{condense(head, max(limit - len(end), limit // 2))}\n\n[... the ending, word for word ...]\n\n{end}"


def post_block(markdown: str) -> SystemBlock:
    """The post as one cached system block, the same text in every room and judge call for this post.

    Image prompts used to carry the post (and the static menus) in the user prompt of every call; now each room
    sends ``[room system + menus (1h), this block (1h)]`` and only per-call text in the prompt, so the 15-25 image
    calls of a post read the post from the prompt cache instead of paying for it each time."""
    text = clip_post(markdown)
    return SystemBlock(
        "The post these images are for (condensed by code: every section in the author's own words, the ending word "
        f"for word). Quote anchors from it.\n<post>\n{text or '(not available)'}\n</post>",
        cache=True,
        ttl="1h",
    )


def with_post(system: list[SystemBlock], markdown: str) -> list[SystemBlock]:
    """A room's system prompt followed by the post's cached block (the room's own blocks must be cached for 1h)."""
    return [*system, post_block(markdown)]


def moments(markdown: str, count: int, rng: random.Random, *, max_chars: int = 320) -> list[str]:
    """``count`` passages sampled from the post's body paragraphs (not headings, code or image lines)."""
    body = PLACEHOLDER_RE.sub("", markdown)
    body = re.sub(r"```.*?```", "", body, flags=re.DOTALL)
    paragraphs = [
        p.strip() for p in re.split(r"\n\s*\n", body) if len(p.strip()) > 80 and not p.lstrip().startswith(("#", "|", "-", "*", ">", "!["))
    ]
    if not paragraphs:
        return []
    picked = rng.sample(paragraphs, min(count, len(paragraphs)))
    return [p if len(p) <= max_chars else p[:max_chars].rsplit(" ", 1)[0] + " ..." for p in picked]


def deal(markdown: str, *, seed: int, families: dict[str, str] | None = None, humor: int = 5) -> str:
    """The angle cards for one pitching round, as a prompt block."""
    rng = random.Random(seed)
    lines = ["Angle cards for this round (dealt at random; cover every card, so this round differs from the last):"]
    for i, moment in enumerate(moments(markdown, 2, rng), start=1):
        lines.append(f"- Moment card {i}: at least one idea must riff on this passage:\n  > {moment}")
    if families:
        ids = list(families)
        picks = rng.sample(ids, min(3, len(ids)))
        lines.append("- Family card: include at least one idea from each of: " + ", ".join(f"`{f}` ({families[f]})" for f in picks))
    tone = rng.choice(TONES[:3] if humor <= 3 else TONES)
    lines.append(f"- Tone card: one idea is {tone}.")
    return "\n".join(lines)
