"""What Claude is shown to design a card (the post's code blocks near the image, numbered) and the demo answer.

``card_prompt`` fills ``prompts/image_card.md``; the answer is a ``CardDesign`` that ``check.problems`` proves before
it is drawn. ``demo_payload`` answers that prompt with no model: a card built by ``check.from_block`` from the first
listed block, or a sample.
"""

from __future__ import annotations

import re
from typing import Any

from inferno_ghostwriter.images.base import PLACEHOLDER_RE
from inferno_ghostwriter.images.cards.check import from_block
from inferno_ghostwriter.images.cards.samples import sample
from inferno_ghostwriter.images.codeblocks import CodeBlock, code_blocks
from inferno_ghostwriter.prompts import render

NEARBY = 4
MENU_LINES = 60  # a listed block is cut after this many lines (the card shows at most 24)


def nearby_blocks(markdown: str, slot_id: str = "", limit: int = NEARBY) -> list[CodeBlock]:
    """The post's fenced blocks closest to ``{{image:slot_id}}`` (the one right above it first), in post order. With
    no slot (or none found) the first ``limit`` blocks."""
    blocks = code_blocks(markdown)
    at = None
    if slot_id:
        for i, line in enumerate(markdown.split("\n")):
            found = PLACEHOLDER_RE.fullmatch(line.strip())
            if found and found.group(1) == slot_id:
                at = i
                break
    if at is None:
        return blocks[:limit]

    def distance(b: CodeBlock) -> tuple[int, int]:
        above = b.end < at
        return (at - b.end if above else (b.start - at) * 2), 0 if above else 1

    return sorted(sorted(blocks, key=distance)[:limit], key=lambda b: b.start)


def blocks_menu(blocks: list[CodeBlock]) -> str:
    """The blocks as the prompt lists them: an index, the fence language, the line count, then the exact text."""
    if not blocks:
        return "(The post has no fenced code blocks near this image. Only a prompt quoted in the text can become a card.)"
    out = []
    for i, b in enumerate(blocks, start=1):
        lines = b.code.split("\n")
        body = "\n".join(lines[:MENU_LINES]) + (f"\n[... {len(lines) - MENU_LINES} more lines]" if len(lines) > MENU_LINES else "")
        out.append(f'<block index="{i}" language="{b.language or "text"}" lines="{len(lines)}">\n{body}\n</block>')
    return "\n\n".join(out)


def card_prompt(*, title: str, purpose: str, idea: str, detail: str, blocks: list[CodeBlock], context: str) -> str:
    """The design prompt for one card."""
    return render("image_card", title=title, purpose=purpose, idea=idea, detail=detail, code_blocks=blocks_menu(blocks), context=context)


_BLOCK = re.compile(r'<block index="(\d+)" language="([^"]*)" lines="\d+">\n(.*?)\n</block>', re.DOTALL)


def demo_payload(prompt: str) -> dict[str, Any]:
    """A ``CardDesign`` with no model: the first listed block as a default card, else the sample code card."""
    found = _BLOCK.search(prompt)
    if found:
        code = re.sub(r"\n\[\.\.\. \d+ more lines\]$", "", found.group(3))
        language = "" if found.group(2) == "text" else found.group(2)
        spec = from_block(CodeBlock(language, code, 0, 0))
        if spec.card != "prompt":
            spec.highlights = [i for i, line in enumerate(spec.lines, start=1) if i > 1 and line.strip() and line.strip() != "..."][:1]
        return {"card": spec.model_dump(), "caption": "The code, line by line", "block": int(found.group(1))}
    return {"card": sample("code").model_dump(), "caption": "The code, line by line", "block": 0}
