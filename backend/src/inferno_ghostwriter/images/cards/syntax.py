"""Syntax colouring for cards: Pygments splits the lines into tokens, the post's scheme colours them.

Every colour is a stop of the scheme's ramp (sampled on a fixed grid) or a mix of one toward the window, the ink,
white or black, so a card follows the post's palette and a recolour changes its code too. Each colour is pushed
toward the ink until it reads on the window (``readable_on``), so a pale ramp stop never vanishes on white.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache

from pygments.lexer import Lexer
from pygments.lexers import get_lexer_by_name
from pygments.lexers.special import TextLexer
from pygments.token import Comment, Keyword, Name, Number, Operator, Punctuation, String, Token, _TokenType
from pygments.util import ClassNotFound

from inferno_ghostwriter.images.palettes import INK_DARK, Scheme, contrast, mix

# Token roles a card colours apart.
ROLES = ("text", "keyword", "string", "number", "function", "comment", "punct", "prompt", "output", "elision")

# Fence names Pygments does not know, and shell sessions read as plain shell (the card styles prompts itself).
ALIASES = {
    "py": "python",
    "python3": "python",
    "ipython": "python",
    "jupyter": "python",
    "shell": "bash",
    "sh": "bash",
    "zsh": "bash",
    "console": "bash",
    "terminal": "bash",
    "shell-session": "bash",
    "ps": "powershell",
    "ps1": "powershell",
    "pwsh": "powershell",
    "yml": "yaml",
    "js": "javascript",
    "ts": "typescript",
    "tsx": "tsx",
    "jsonc": "json",
    "prompt": "text",
    "txt": "text",
    "plaintext": "text",
    "md": "markdown",
}


@cache
def lexer_for(language: str) -> Lexer:
    name = ALIASES.get(language.strip().lower(), language.strip().lower())
    if not name or name == "text":
        return TextLexer(stripnl=False, ensurenl=False)
    try:
        return get_lexer_by_name(name, stripnl=False, ensurenl=False)
    except ClassNotFound:
        return TextLexer(stripnl=False, ensurenl=False)


def role_of(kind: _TokenType) -> str:
    if kind in Comment:
        return "comment"
    if kind in String or kind in Token.Literal.String:
        return "string"
    if kind in Number:
        return "number"
    if kind in Keyword or kind in Operator.Word:
        return "keyword"
    if kind in Name.Function or kind in Name.Class or kind in Name.Decorator or kind in Name.Tag or kind in Name.Attribute:
        return "function"
    if kind in Name.Builtin:
        return "number"
    if kind in Punctuation or kind in Operator:
        return "punct"
    return "text"


Run = tuple[str, str]  # (text, role)


def tokenize(lines: list[str], language: str) -> list[list[Run]]:
    """Each line as runs of (text, role). Lexed as one piece so strings and comments spanning lines colour right."""
    source = "\n".join(lines)
    out: list[list[Run]] = [[]]
    for kind, value in lexer_for(language).get_tokens(source):
        role = role_of(kind)
        parts = value.split("\n")
        for i, part in enumerate(parts):
            if i:
                out.append([])
            if part:
                if out[-1] and out[-1][-1][1] == role:
                    out[-1][-1] = (out[-1][-1][0] + part, role)
                else:
                    out[-1].append((part, role))
    out = [_calls(runs) for runs in out]
    while len(out) < len(lines):
        out.append([])
    return out[: len(lines)]


_IDENT = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(\s*)$")


def _calls(runs: list[Run]) -> list[Run]:
    """A plain name right before ``(`` is a call: colour it like a function, as editors do."""
    out: list[Run] = []
    for i, (text, role) in enumerate(runs):
        nxt = runs[i + 1][0] if i + 1 < len(runs) else ""
        found = _IDENT.search(text) if role == "text" and nxt.startswith("(") else None
        if found and found.group(2) == "":
            head = text[: found.start(1)]
            if head:
                out.append((head, role))
            out.append((found.group(1), "function"))
            continue
        out.append((text, role))
    return out


def _grid(t: float) -> float:
    """A ramp position on the 1/40 grid every scheme colour is sampled on."""
    return round(max(0.0, min(1.0, t)) * 40) / 40


def readable_on(color: str, background: str, toward: str, target: float) -> str:
    """``color`` moved toward ``toward`` in 5% steps until it reaches ``target`` contrast on ``background``."""
    for step in range(21):
        out = mix(color, toward, step / 20)
        if contrast(out, background) >= target:
            return out
    return toward


@dataclass(frozen=True)
class CodeColors:
    """The colours of one window: its surfaces and a colour per token role."""

    window: str
    bar: str  # the title bar
    edge: str  # the window's hairline
    ink: str  # the brightest text on the window (white or the dark ink)
    roles: dict[str, str]
    gutter: str  # line numbers
    band: str  # a highlighted line's band
    mark: str  # behind a marked phrase (a little stronger than a band)
    accent: str  # a highlight's bar, a callout's pill
    accent_ink: str  # text on the accent
    dark: bool

    def of(self, role: str) -> str:
        return self.roles.get(role, self.roles["text"])


# Where on the ramp each role starts, for a dark and a light window (then pushed until it reads).
_DARK_STOPS = {"keyword": 0.55, "string": 0.9, "number": 0.7, "function": 0.42, "prompt": 0.72}
_LIGHT_STOPS = {"keyword": 0.22, "string": 0.55, "number": 0.7, "function": 0.4, "prompt": 0.55}


def code_colors(sch: Scheme, *, dark_window: bool) -> CodeColors:
    """Colours for a window on this scheme: ``dark_window`` for a terminal (always) or a code card on a dark surface."""
    if dark_window:
        window = mix(sch.bg, "#ffffff", 0.05) if sch.dark else mix(INK_DARK, "#000000", 0.25)
        ink = "#ffffff"
        bar = mix(window, "#ffffff", 0.05)
        edge = mix(window, "#ffffff", 0.15)
        stops, target = _DARK_STOPS, 5.0
    else:
        window = "#ffffff"
        ink = INK_DARK
        bar = mix("#ffffff", INK_DARK, 0.05)
        edge = mix("#ffffff", INK_DARK, 0.12)
        stops, target = _LIGHT_STOPS, 4.8
    roles = {role: readable_on(sch.at(_grid(t)), window, ink, target) for role, t in stops.items()}
    roles["text"] = mix(ink, window, 0.1)
    roles["punct"] = readable_on(mix(ink, window, 0.35), window, ink, 4.0)
    roles["comment"] = readable_on(mix(ink, window, 0.5), window, ink, 3.4)
    roles["output"] = readable_on(mix(ink, window, 0.3), window, ink, 4.5)
    roles["elision"] = mix(ink, window, 0.6)
    accent_at = _grid(0.62 if dark_window else 0.45)
    accent = sch.at(accent_at)
    if contrast(accent, window) < 3.0:
        accent = readable_on(accent, window, ink, 3.0)
    band = mix(sch.at(accent_at), window, 0.8 if dark_window else 0.86)
    accent_ink = INK_DARK if contrast(accent, INK_DARK) >= contrast(accent, "#ffffff") else "#ffffff"
    return CodeColors(
        window=window,
        bar=bar,
        edge=edge,
        ink=ink,
        roles=roles,
        gutter=readable_on(mix(ink, window, 0.62), window, ink, 2.6),
        band=band,
        mark=mix(sch.at(accent_at), window, 0.65 if dark_window else 0.75),
        accent=accent,
        accent_ink=accent_ink,
        dark=dark_window,
    )
