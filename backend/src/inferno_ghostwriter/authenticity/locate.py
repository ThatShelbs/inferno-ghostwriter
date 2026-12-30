"""Find a flagged quote in the post's Markdown.

The checks read prose with its markup taken out (bold, code ticks, link targets), so the sentence they quote is often
not a literal slice of the post. ``find_source`` maps it back to the exact Markdown it came from.
"""

from __future__ import annotations

import re
from typing import Any

_LINK = re.compile(r"(?<!!)\[([^\]\n]*)\]\([^)\n]*\)")
_MARKERS = "*_`"


def _plain(markdown: str) -> tuple[str, list[int], list[int]]:
    """The text without inline markup and with single spaces, and where each character starts and ends in the source."""
    skip = [False] * len(markdown)
    starts = list(range(len(markdown)))
    ends = [i + 1 for i in range(len(markdown))]
    for match in _LINK.finditer(markdown):
        first, last = match.span(1)
        for i in (*range(match.start(), first), *range(last, match.end())):
            skip[i] = True
        kept = [i for i in range(first, last) if markdown[i] not in _MARKERS]
        if kept:  # taking the link's words means taking the whole link
            starts[kept[0]], ends[kept[-1]] = match.start(), match.end()
    chars: list[str] = []
    out_starts: list[int] = []
    out_ends: list[int] = []
    for i, char in enumerate(markdown):
        if skip[i] or char in _MARKERS:
            continue
        if char.isspace():
            if chars and chars[-1] == " ":
                out_ends[-1] = ends[i]
                continue
            char = " "
        chars.append(char)
        out_starts.append(starts[i])
        out_ends.append(ends[i])
    return "".join(chars), out_starts, out_ends


def plain(text: str) -> str:
    """``text`` without inline markup, whitespace collapsed: for comparing a quote with the post."""
    return _plain(text)[0].strip()


def _balanced(text: str) -> bool:
    bold = text.count("**")
    return bold % 2 == 0 and (text.count("*") - 2 * bold) % 2 == 0 and text.count("`") % 2 == 0


def find_source(markdown: str, quote: str) -> tuple[int, int] | None:
    """The span of the post ``quote`` was read from: exact when possible, else ignoring inline markup and spacing."""
    quote = quote.strip()
    if not quote:
        return None
    exact = markdown.find(quote)
    if exact >= 0:
        return exact, exact + len(quote)
    needle = plain(quote)
    if not needle:
        return None
    text, starts, ends = _plain(markdown)
    at = text.find(needle)
    if at < 0:
        return None
    start, end = starts[at], ends[at + len(needle) - 1]
    # Take in the markers that open or close right at the edge, so a replaced span never leaves half a pair behind.
    left, right = start, end
    while left > 0 and markdown[left - 1] in "*`":
        left -= 1
    while right < len(markdown) and markdown[right] in "*`":
        right += 1
    for a, b in ((start, end), (left, end), (start, right), (left, right)):
        if _balanced(markdown[a:b]):
            return a, b
    return start, end


def quote_from_source(report: dict[str, Any], markdown: str) -> dict[str, Any]:
    """Give every flagged passage of a report the post's own Markdown, so it can be found (and rewritten) there."""
    for entry in report.get("flagged", []):
        span = find_source(markdown, str(entry.get("quote", "")))
        if span is not None:
            entry["quote"] = markdown[span[0] : span[1]]
    return report
