"""Prove a card shows only the post's own words, and build a default card straight from a code block.

``problems`` is free (no model call): every code or terminal line must be a line of one of the post's fenced blocks
(whitespace aside), from one block and in its order; a prompt card's text must be in the post; every highlight and
callout must point at a line that is shown. ``from_block`` makes a sensible card from a block with no model call.
"""

from __future__ import annotations

import re

from inferno_ghostwriter.images.cards.specs import (
    MAX_CALLOUT_WORDS,
    MAX_CALLOUTS,
    MAX_HIGHLIGHTS,
    MAX_LINES,
    MIN_LINES,
    CardKind,
    CardSpec,
    PromptBlock,
    Role,
    is_elision,
)
from inferno_ghostwriter.images.codeblocks import CodeBlock, code_blocks

DEFAULT_LINES = 18
TERMINAL_FENCES = {"bash", "sh", "shell", "zsh", "console", "terminal", "shell-session", "powershell", "ps", "ps1", "pwsh", "cmd", "bat"}
PROMPT_FENCES = {"prompt", "llm", "system", "system-prompt"}
TEXT_FENCES = {"", "text", "txt", "plaintext", "markdown", "md"}
FILE_NAMES = {
    "python": "main.py",
    "py": "main.py",
    "sql": "query.sql",
    "javascript": "index.js",
    "js": "index.js",
    "typescript": "index.ts",
    "ts": "index.ts",
    "tsx": "App.tsx",
    "yaml": "config.yaml",
    "yml": "config.yaml",
    "json": "data.json",
    "toml": "config.toml",
    "r": "analysis.R",
    "rust": "main.rs",
    "go": "main.go",
    "java": "Main.java",
    "scala": "Main.scala",
    "html": "index.html",
    "css": "styles.css",
    "dockerfile": "Dockerfile",
}
_ROLE_LABEL = re.compile(r"^\s*(?:#+\s*)?\**(system|user|human|assistant|ai)\**\s*(?:prompt|message)?\s*:\s*(.*)$", re.IGNORECASE)
_PROMPTISH = re.compile(
    r"^\s*(you are|you're|act as|your (task|job|role|goal)|i want you|imagine you|pretend|given the|<\w+>)", re.IGNORECASE
)
_FILE_COMMENT = re.compile(r"^\s*(?:#|//|--|/\*)\s*([\w./-]+\.[A-Za-z0-9]{1,6})\s*(?:\*/)?\s*$")
_SHELL_PROMPT = re.compile(r"^\s*(\$|%|❯|PS [^>]{0,60}>)\s")


def norm(text: str) -> str:
    """Whitespace collapsed, ends trimmed: how two lines are compared."""
    return " ".join(text.split())


def _unquote(markdown: str) -> str:
    """The post with blockquote markers removed, so a prompt quoted with ``>`` still matches."""
    return "\n".join(re.sub(r"^\s*(?:>\s?)+", "", line) for line in markdown.split("\n"))


def problems(spec: CardSpec, markdown: str) -> list[str]:
    """What is wrong with a card for this post (empty = it may be drawn)."""
    out: list[str] = []
    if spec.card == "prompt":
        out += _prompt_problems(spec, markdown)
    else:
        out += _line_problems(spec, markdown)
    n = spec.count()
    for h in spec.highlights:
        if not 1 <= h <= n:
            out.append(f"Highlight {h} points past the card's {n} {'blocks' if spec.card == 'prompt' else 'lines'}.")
        elif spec.card != "prompt" and is_elision(spec.lines[h - 1]):
            out.append(f"Highlight {h} points at the '...' gap, not a line.")
    if len(spec.highlights) > MAX_HIGHLIGHTS:
        out.append(f"At most {MAX_HIGHLIGHTS} highlights.")
    if len(spec.callouts) > MAX_CALLOUTS:
        out.append(f"At most {MAX_CALLOUTS} callouts.")
    for c in spec.callouts:
        if not 1 <= c.line <= n:
            out.append(f"Callout '{c.text}' points at {c.line}, past the card's {n}.")
        elif spec.card != "prompt" and is_elision(spec.lines[c.line - 1]):
            out.append(f"Callout '{c.text}' points at the '...' gap, not a line.")
        elif c.phrase.strip() and norm(c.phrase).lower() not in norm(_target_text(spec, c.line)).lower():
            out.append(f"Callout '{c.text}': '{c.phrase}' is not on line {c.line}.")
        if len(c.text.split()) > MAX_CALLOUT_WORDS:
            out.append(f"Callout '{c.text}' has more than {MAX_CALLOUT_WORDS} words.")
        if not c.text.strip():
            out.append(f"Callout on line {c.line} is empty.")
    return out


def _target_text(spec: CardSpec, index: int) -> str:
    if spec.card == "prompt":
        return spec.prompt_blocks()[index - 1].text
    return spec.lines[index - 1]


def _line_problems(spec: CardSpec, markdown: str) -> list[str]:
    out: list[str] = []
    shown = [(i, line) for i, line in enumerate(spec.lines, start=1) if not is_elision(line) and line.strip()]
    if not shown:
        return ["The card shows no lines."]
    if len(spec.lines) > MAX_LINES:
        out.append(f"At most {MAX_LINES} lines.")
    blocks = [[norm(line) for line in b.code.split("\n")] for b in code_blocks(markdown)]
    everywhere = {line for block in blocks for line in block if line}
    missing = [(i, line) for i, line in shown if norm(line) not in everywhere]
    for i, line in missing:
        out.append(f"Line {i} is not in the post's code: {line.strip()[:80]!r}. Copy lines exactly; never write new ones.")
    if missing:
        return out
    wanted = [norm(line) for _i, line in shown]
    home = next((b for b in blocks if _in_order(wanted, b)), None)
    if home is None:
        out.append("The lines must come from one code block of the post, in the block's order.")
    elif len(shown) < MIN_LINES and len([ln for ln in home if ln]) >= MIN_LINES:
        out.append(f"Show at least {MIN_LINES} lines (the block has more).")
    return out


def _in_order(wanted: list[str], block: list[str]) -> bool:
    at = 0
    for line in wanted:
        try:
            at = block.index(line, at) + 1
        except ValueError:
            return False
    return True


def _prompt_problems(spec: CardSpec, markdown: str) -> list[str]:
    blocks = spec.prompt_blocks()
    if not blocks:
        return ["A prompt card needs the prompt's text."]
    post = norm(_unquote(markdown)).lower()
    out: list[str] = []
    for i, block in enumerate(blocks, start=1):
        for piece in re.split(r"\s*(?:\.\.\.|…)\s*", block.text):
            if norm(piece) and norm(piece).lower() not in post:
                out.append(f"Prompt block {i} is not in the post: {norm(piece)[:80]!r}. Copy the prompt exactly.")
                break
    text = norm(" ".join(b.text for b in blocks)).lower()
    for phrase in spec.phrases:
        if norm(phrase).lower() not in text:
            out.append(f"Marked phrase {phrase!r} is not in the prompt shown.")
    return out


# -- a card with no model call -----------------------------------------------------------------------------------------


def card_kind(block: CodeBlock) -> CardKind:
    """terminal for shell fences (or text that reads as a shell session), prompt for prompt fences and text that reads
    as a prompt, else code."""
    lang = block.language.lower()
    lines = [ln for ln in block.code.split("\n") if ln.strip()]
    if lang in TERMINAL_FENCES:
        return "terminal"
    if lang in PROMPT_FENCES:
        return "prompt"
    if lang in TEXT_FENCES:
        if lines and sum(1 for ln in lines if _SHELL_PROMPT.match(ln)) >= max(1, len(lines) // 4) and _SHELL_PROMPT.match(lines[0]):
            return "terminal"
        if looks_like_prompt(block.code):
            return "prompt"
    return "code"


def looks_like_prompt(text: str) -> bool:
    lines = [ln for ln in text.split("\n") if ln.strip()]
    if not lines:
        return False
    if any(_ROLE_LABEL.match(ln) for ln in lines):
        return True
    return bool(_PROMPTISH.match(lines[0]))


def prompt_blocks(text: str) -> list[PromptBlock]:
    """A prompt's parts: split at ``System:`` / ``User:`` / ``Assistant:`` labels, else one part (system when it opens
    like a system prompt)."""
    parts: list[tuple[Role, list[str]]] = []
    for line in text.strip("\n").split("\n"):
        found = _ROLE_LABEL.match(line)
        if found:
            word = found.group(1).lower()
            role: Role = "system" if word == "system" else "assistant" if word in ("assistant", "ai") else "user"
            parts.append((role, [found.group(2)] if found.group(2).strip() else []))
        elif parts:
            parts[-1][1].append(line)
        else:
            parts.append(("system" if _PROMPTISH.match(line) else "user", [line]))
    return [PromptBlock(role=role, text="\n".join(body).strip("\n")) for role, body in parts if "\n".join(body).strip()]


def _trim(lines: list[str]) -> list[str]:
    while lines and not lines[0].strip():
        lines = lines[1:]
    while lines and not lines[-1].strip():
        lines = lines[:-1]
    return lines


def from_block(block: CodeBlock, *, title: str = "", max_lines: int = DEFAULT_LINES) -> CardSpec:
    """A plain card for a block: its first lines (a ``...`` row when there are more), the fence's language, no
    highlights or callouts."""
    kind = card_kind(block)
    lines = _trim(block.code.replace("\t", "    ").split("\n"))
    if kind == "prompt":
        blocks = prompt_blocks("\n".join(lines))
        system = bool(blocks) and blocks[0].role == "system"
        return CardSpec(
            card="prompt",
            title=title or ("System prompt" if system else "Prompt"),
            language=block.language or "prompt",
            blocks=blocks,
            alt=f"The {'system ' if system else ''}prompt from the post, set as a chat-style card.",
        )
    max_lines = max(MIN_LINES, min(max_lines, MAX_LINES))
    shown = lines if len(lines) <= max_lines else [*lines[: max_lines - 1], "..."]
    language = block.language or ("bash" if kind == "terminal" else "")
    if kind == "terminal":
        name = title or {"powershell": "PowerShell", "ps": "PowerShell", "ps1": "PowerShell", "pwsh": "PowerShell", "zsh": "zsh"}.get(
            language.lower(), "bash" if language.lower() in ("bash", "sh") else "Terminal"
        )
        what = f"A terminal session from the post ({len(lines)} lines)."
    else:
        found = _FILE_COMMENT.match(lines[0]) if lines else None
        name = title or (
            found.group(1) if found else FILE_NAMES.get(language.lower(), "snippet.txt" if not language else f"snippet.{language.lower()}")
        )
        count = len([ln for ln in shown if not is_elision(ln)])
        what = f"{count} lines of {language or 'code'} from the post, in an editor window."
    return CardSpec(card=kind, title=name, language=language, lines=shown, alt=what)
