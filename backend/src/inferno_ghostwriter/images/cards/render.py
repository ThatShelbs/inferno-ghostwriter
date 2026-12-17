"""Draw a card: the post's own code, terminal session or prompt in a window, in the post's colours.

``layout_card`` places everything on a ``diagrams.board.Board`` (shapes, shadows, fitted Inter text for titles,
role pills and callouts) and writes the code itself as monospace runs, each at an explicit column, so whitespace and
alignment survive any SVG renderer. The type size is chosen from the line count and the longest line: as large as
fits, never below ``MIN_TEXT`` (20 px at 1600 wide); a line too long at that size wraps under itself, and lines that
still do not fit are left out behind a ``...`` row rather than shrunk.

Callouts sit to the right of the window as pills with a thin leader to their line on wide canvases, and as numbered
badges with a legend under the window on square and tall ones.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from inferno_ghostwriter.images.aspect import ASPECTS
from inferno_ghostwriter.images.cards.specs import CardSpec, PromptBlock, is_elision
from inferno_ghostwriter.images.cards.syntax import CodeColors, Run, code_colors, lexer_for, readable_on, tokenize
from inferno_ghostwriter.images.diagrams.board import Board, Colors, esc, style
from inferno_ghostwriter.images.memes.text import load_font
from inferno_ghostwriter.images.palettes import Scheme, mix

Box = tuple[float, float, float, float]
Canvas = tuple[int, int] | str

BASE_W = 1600
MIN_TEXT = 20  # px at 1600 wide: the smallest code that still reads in a blog column
MAX_TEXT = 40
LINE_HEIGHT = 1.6
MONO = "JetBrains Mono"
MONO_ADVANCE = 0.6  # JetBrains Mono's advance width, in em (every glyph)
PROMPT_RE = re.compile(r"^(\s*)(\$|%|❯|>>>|PS [^>]{0,60}>|[\w.@-]{1,40}[$#%] )(\s?)")
PLACEHOLDER_RE = re.compile(r"\{\{?[^{}\s]{1,40}\}?\}|</?[A-Za-z_][\w:-]{0,30}>|\$[A-Za-z_]\w*")
SHELL_LANGS = {"bash", "sh", "shell", "zsh", "console", "terminal", "shell-session", "powershell", "ps", "ps1", "pwsh", "cmd", "bat"}


def canvas_size(canvas: Canvas) -> tuple[int, int]:
    if isinstance(canvas, str):
        return ASPECTS.get(canvas, ASPECTS["16:9"])
    return int(canvas[0]), int(canvas[1])


@dataclass
class Row:
    """One drawn row: a line of the card, or a wrapped piece of one (a prompt card: one row of a block's text)."""

    line: int  # 1-based index into the card's lines (a prompt card: its blocks)
    first: bool  # the first row of its line (it carries the line number)
    runs: list[tuple[float, str, str]] = field(default_factory=list)  # (x, text, colour role or colour)
    box: Box = (0, 0, 0, 0)  # where the row's text sits: x, y, width of its text, row height
    elision: bool = False
    number: int = 0  # the line number drawn in the gutter (0 = none)
    span: tuple[int, int] = (0, 0)  # a prompt row: the character offsets of its words in the block's text


@dataclass
class CardLayout:
    spec: CardSpec
    scheme: Scheme
    board: Board
    colors: CodeColors
    window: Box
    size: int  # the code (or prompt text) size in px
    rows: list[Row] = field(default_factory=list)
    callouts: list[Box] = field(default_factory=list)  # each callout's pill (side) or legend row (below)
    mode: str = "none"  # none | side | below
    dropped: int = 0  # lines left out because they did not fit even wrapped at the smallest size
    _svg: str = ""

    @property
    def width(self) -> int:
        return self.board.width

    @property
    def height(self) -> int:
        return self.board.height

    def svg(self) -> str:
        if not self._svg:
            self._svg = self.board.svg()
        return self._svg

    def png(self) -> tuple[bytes, int, int]:
        from inferno_ghostwriter.images.render import svg_to_png

        return svg_to_png(self.svg(), width=self.width, background=self.board.colors.bg)


# -- sizes -----------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Metrics:
    u: float  # pixels per pixel-at-1600

    def px(self, value: float) -> float:
        return value * self.u

    @property
    def margin(self) -> float:
        return self.px(72)

    @property
    def bar(self) -> float:
        return self.px(60)

    @property
    def pad_x(self) -> float:
        return self.px(40)

    @property
    def pad_y(self) -> float:
        return self.px(30)

    @property
    def radius(self) -> float:
        return self.px(22)

    @property
    def column(self) -> float:
        return self.px(360)

    @property
    def gap(self) -> float:
        return self.px(56)

    @property
    def min_text(self) -> int:
        return max(14, math.ceil(MIN_TEXT * self.u))

    @property
    def max_text(self) -> int:
        return round(MAX_TEXT * self.u)


def _advance(size: int) -> float:
    return size * MONO_ADVANCE


# -- code and terminal rows --------------------------------------------------------------------------------------------


Cells = list[tuple[str, str]]  # one (character, role) per column


def _cells(runs: list[Run]) -> Cells:
    return [(ch, role) for text, role in runs for ch in text]


def _wrap_cells(cells: Cells, cols: int) -> list[tuple[int, Cells]]:
    """A line's cells as rows of at most ``cols`` columns: (indent, cells). Breaks after a space when one is near."""
    cols = max(8, cols)
    if len(cells) <= cols:
        return [(0, cells)]
    lead = len(cells) - len("".join(c for c, _ in cells).lstrip(" "))
    indent = min(lead + 4, cols // 3)
    out: list[tuple[int, Cells]] = []
    rest, room, at = cells, cols, 0
    while len(rest) > room:
        cut = room
        text = "".join(c for c, _ in rest[:room])
        space = text.rfind(" ")
        if space > room * 0.5:
            cut = space + 1
        out.append((at, rest[:cut]))
        rest = rest[cut:]
        while rest and rest[0][0] == " ":
            rest = rest[1:]
        at, room = indent, cols - indent
    if rest:
        out.append((at, rest))
    return out


def _runs(cells: Cells) -> list[tuple[int, str, str]]:
    """Cells back into (column, text, role) runs, split at whitespace so nothing depends on how spaces are rendered,
    and every symbol on its own so the font's ligatures (``>=`` drawn as one sign) never change what the code says."""
    out: list[tuple[int, str, str]] = []
    col = 0
    for ch, role in cells:
        if ch == " ":
            col += 1
            continue
        joinable = ch.isalnum() or ch == "_"
        if (
            out
            and out[-1][2] == role
            and out[-1][0] + len(out[-1][1]) == col
            and joinable
            and (out[-1][1][-1].isalnum() or out[-1][1][-1] == "_")
        ):
            start, text, _ = out[-1]
            out[-1] = (start, text + ch, role)
        else:
            out.append((col, ch, role))
        col += 1
    return out


def _terminal_runs(lines: list[str], language: str) -> list[list[Run]]:
    """A shell session: prompt lines get a coloured prompt and a lexed command; the rest is output. With no prompt in
    sight every line is a command (a script or a list of commands), drawn after a ``$`` the card adds."""
    prompted = [PROMPT_RE.match(line) for line in lines]
    any_prompt = any(prompted)
    shell = language if language.lower() in SHELL_LANGS else "bash"
    out: list[list[Run]] = []
    continued = False
    for line, found in zip(lines, prompted, strict=True):
        if is_elision(line) or not line.strip():
            out.append([(line, "elision" if line.strip() else "text")])
            continued = False
            continue
        if found or (not any_prompt and not continued):
            if found:
                lead, mark, space = found.group(1), found.group(2), found.group(3)
                command = line[found.end() :]
            elif line.lstrip().startswith("#"):
                out.append([(line, "comment")])
                continue
            else:
                lead, mark, space, command = "", "$", " ", line
            runs: list[Run] = [(lead + mark + space, "prompt")]
            runs += _command_runs(command, shell)
            out.append(runs)
            continued = line.rstrip().endswith(("\\", "`"))
            continue
        if continued:
            out.append(_command_runs(line, shell))
            continued = line.rstrip().endswith(("\\", "`"))
            continue
        out.append([(line, "output")])
    return out


def _command_runs(command: str, shell: str) -> list[Run]:
    runs = tokenize([command], shell)[0]
    out: list[Run] = []
    first = True
    for text, role in runs:
        if role == "text":
            for part in re.split(r"(\s+)", text):
                if not part:
                    continue
                if part.isspace():
                    out.append((part, "text"))
                elif first:
                    out.append((part, "function"))
                    first = False
                elif part.startswith("-"):
                    out.append((part, "keyword"))
                else:
                    out.append((part, "text"))
            continue
        if role not in ("comment",) and not text.isspace():
            first = False
        out.append((text, role))
    return out


@dataclass
class _CodePlan:
    size: int
    rows: list[tuple[int, int, bool, Cells, bool]]  # (line index 1-based, indent, first, cells, elision)
    dropped: int


def _plan_code(
    lines: list[str], runs: list[list[Run]], m: Metrics, width: float, height: float, gutter_cols: int, priority: list[int]
) -> _CodePlan:
    """The largest size at which every line fits unwrapped (or, for much larger type, with a few lines wrapped); else
    the smallest size with long lines wrapped; else the lines that matter most at the smallest size, the rest left
    out behind ``...`` rows."""
    cells = [_cells(r) for r in runs]
    longest = max((len(c) for c in cells), default=1)

    def rows_at(size: int, wrap: bool) -> list[tuple[int, int, bool, Cells, bool]]:
        cols = int((width - (gutter_cols * _advance(size) if gutter_cols else 0)) / _advance(size))
        out: list[tuple[int, int, bool, Cells, bool]] = []
        for i, (line, c) in enumerate(zip(lines, cells, strict=True), start=1):
            if is_elision(line):
                out.append((i, 0, True, c, True))
                continue
            pieces = _wrap_cells(c, cols) if wrap else [(0, c)]
            for k, (indent, piece) in enumerate(pieces):
                out.append((i, indent, k == 0, piece, False))
        return out

    def fits(size: int, n: int) -> bool:
        return n * round(size * LINE_HEIGHT) <= height

    flat: int | None = None
    for size in range(m.max_text, m.min_text - 1, -1):
        cols = (width - (gutter_cols * _advance(size) if gutter_cols else 0)) / _advance(size)
        if longest <= cols and fits(size, len(lines)):
            flat = size
            break
    # A few wrapped lines are worth it when they buy much larger type (a tall canvas, one long line).
    allowance = max(2, len(lines) // 5)
    for size in range(m.max_text, round((flat or m.min_text) * 1.3) - 1, -1):
        if flat is None:
            break
        rows = rows_at(size, True)
        if fits(size, len(rows)) and len(rows) - len(lines) <= allowance:
            return _CodePlan(size, rows, 0)
    if flat is not None:
        return _CodePlan(flat, rows_at(flat, False), 0)
    size = m.min_text
    rows = rows_at(size, True)
    if fits(size, len(rows)):
        # A little larger may still fit once wrapped.
        for bigger in range(size + 1, size + 5):
            more = rows_at(bigger, True)
            if not fits(bigger, len(more)):
                break
            size, rows = bigger, more
        return _CodePlan(size, rows, 0)
    budget = max(2, int(height // round(size * LINE_HEIGHT)))
    chosen = _choose_lines(lines, rows, budget, priority)
    out: list[tuple[int, int, bool, Cells, bool]] = []
    gap = False
    for i in range(1, len(lines) + 1):
        if i in chosen:
            out += [r for r in rows if r[0] == i]
            gap = False
        elif not gap:
            out.append((0, 0, True, [(ch, "elision") for ch in "..."], True))
            gap = True
    dropped = len([i for i in range(1, len(lines) + 1) if i not in chosen and not is_elision(lines[i - 1])])
    return _CodePlan(size, out, dropped)


def _choose_lines(lines: list[str], rows: list[tuple[int, int, bool, Cells, bool]], budget: int, priority: list[int]) -> set[int]:
    """Which lines to keep when not all fit: the highlighted and called-out lines first (with the line above each),
    then the rest from the top; every run left out costs one ``...`` row."""
    cost_of = {i: len([r for r in rows if r[0] == i]) for i in range(1, len(lines) + 1)}

    def cost(kept: set[int]) -> int:
        total, gap = 0, False
        for i in range(1, len(lines) + 1):
            if i in kept:
                total += cost_of[i]
                gap = False
            elif not gap:
                total += 1
                gap = True
        return total

    kept: set[int] = set()
    wanted = [i for i in priority if 1 <= i <= len(lines) and not is_elision(lines[i - 1])]
    for i in [*wanted, *[w - 1 for w in wanted], *range(1, len(lines) + 1)]:
        if i < 1 or i in kept or is_elision(lines[i - 1]):
            continue
        if cost(kept | {i}) <= budget:
            kept.add(i)
    return kept


# -- prompt rows -------------------------------------------------------------------------------------------------------


@dataclass
class _Word:
    text: str
    font: str  # regular | mono
    marked: bool  # inside one of the card's phrases
    start: int  # character offset in the block's text


def _words(text: str, phrases: list[str]) -> list[list[_Word]]:
    """A block's text as lines (its own line breaks) of words, each knowing its font and whether it is marked."""
    spans: list[tuple[int, int]] = []
    low = text.lower()
    for phrase in phrases:
        p = " ".join(phrase.split()).lower()
        if not p:
            continue
        flat = re.sub(r"\s+", " ", low)
        # Map offsets in the whitespace-collapsed text back to the original.
        index = flat.find(p)
        if index < 0:
            continue
        mapping = [i for i, ch in enumerate(low) if not (ch.isspace() and i > 0 and low[i - 1].isspace())]
        start = mapping[index] if index < len(mapping) else 0
        end = mapping[min(len(mapping) - 1, index + len(p) - 1)] + 1
        spans.append((start, end))
    out: list[list[_Word]] = []
    offset = 0
    for line in text.split("\n"):
        words: list[_Word] = []
        for found in re.finditer(r"\S+", line):
            begin = offset + found.start()
            stop = offset + found.end()
            marked = any(begin < e and stop > s for s, e in spans)
            font = "mono" if PLACEHOLDER_RE.search(found.group(0)) else "regular"
            words.append(_Word(found.group(0), font, marked, begin))
        out.append(words)
        offset += len(line) + 1
    return out


def _measure(word: str, font: str, size: int) -> float:
    return float(load_font(font, size).getlength(word))


def _font_of(word: _Word) -> str:
    """The font a word is set in: placeholders in mono, marked words in bold, the rest regular."""
    return "mono" if word.font == "mono" else "bold" if word.marked else "regular"


_BULLET = re.compile(r"^(?:[-*•]|\d+[.)])$")


def _wrap_words(lines: list[list[_Word]], width: float, size: int) -> list[list[tuple[float, _Word]]]:
    """Greedy wrap by measured width; a bullet's later rows hang under its text. Blank lines stay as short gaps."""
    space = _measure(" ", "regular", size)
    rows: list[list[tuple[float, _Word]]] = []
    for words in lines:
        if not words:
            rows.append([])
            continue
        x, hang = 0.0, 0.0
        row: list[tuple[float, _Word]] = []
        for k, word in enumerate(words):
            w = _measure(word.text, _font_of(word), size)
            if row and x + w > width:
                rows.append(row)
                row, x = [], hang
            while w > width - x and len(word.text) > 1:  # a single word wider than the row: break it
                cut = len(word.text) - 1
                while cut > 1 and _measure(word.text[:cut], _font_of(word), size) > width - x:
                    cut -= 1
                row.append((x, _Word(word.text[:cut], word.font, word.marked, word.start)))
                rows.append(row)
                row, x = [], hang
                word = _Word(word.text[cut:], word.font, word.marked, word.start + cut)
                w = _measure(word.text, _font_of(word), size)
            row.append((x, word))
            x += w + space
            if k == 0 and _BULLET.match(word.text):
                hang = x
        rows.append(row)
    return rows


# -- drawing -----------------------------------------------------------------------------------------------------------


def _backdrop(b: Board, sch: Scheme, window: Box) -> None:
    """Two soft glows of the ramp behind the window, so it floats on the page like a polished screenshot."""
    x, y, w, h = window
    deep, warm = sch.at(0.35), sch.at(0.75)
    strength = (0.5, 0.42) if sch.dark else (0.28, 0.34)
    b.add(
        "<defs>"
        f'<radialGradient id="card-glow-a"><stop offset="0" stop-color="{deep}" stop-opacity="{strength[0]}"/>'
        f'<stop offset="1" stop-color="{deep}" stop-opacity="0"/></radialGradient>'
        f'<radialGradient id="card-glow-b"><stop offset="0" stop-color="{warm}" stop-opacity="{strength[1]}"/>'
        f'<stop offset="1" stop-color="{warm}" stop-opacity="0"/></radialGradient>'
        "</defs>"
    )
    r = max(w, h) * 0.62
    b.add(f'<ellipse cx="{x + w * 0.12:.1f}" cy="{y + h * 0.1:.1f}" rx="{r:.1f}" ry="{r * 0.72:.1f}" fill="url(#card-glow-a)"/>')
    b.add(f'<ellipse cx="{x + w * 0.92:.1f}" cy="{y + h * 0.95:.1f}" rx="{r:.1f}" ry="{r * 0.72:.1f}" fill="url(#card-glow-b)"/>')


def _window(b: Board, box: Box, cc: CodeColors, m: Metrics) -> None:
    x, y, w, h = box
    r = m.radius
    b.rect(box, cc.window, rx=r, shadow="soft", stroke=cc.edge, stroke_width=max(1.5, m.px(2)))
    bar = m.bar
    b.path(f"M{x},{y + bar} V{y + r} A{r},{r} 0 0 1 {x + r},{y} H{x + w - r} A{r},{r} 0 0 1 {x + w},{y + r} V{y + bar} Z", fill=cc.bar)
    b.line(x, y + bar, x + w, y + bar, cc.edge, max(1.0, m.px(1.5)))
    b.add(f'<defs><clipPath id="card-body"><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r:.1f}"/></clipPath></defs>')
    dot = m.px(8)
    shades = (mix(cc.edge, cc.ink, 0.25), mix(cc.edge, cc.ink, 0.18), mix(cc.edge, cc.ink, 0.11))
    for i, shade in enumerate(shades):
        b.circle(x + m.px(32) + i * m.px(26), y + bar / 2, dot, shade)


def _title(b: Board, spec: CardSpec, box: Box, cc: CodeColors, m: Metrics, *, tab: bool) -> None:
    x, y, w, _h = box
    bar = m.bar
    title = spec.title.strip()
    size = round(m.px(22))
    if tab and title:
        s = style("mono" if "." in title or "/" in title else "bold", cc.of("text"), size)
        fitted = b.fit(title, w * 0.5, size * 1.3, s)
        left = x + m.px(118)
        tw = fitted.width + m.px(44)
        b.rect((left, y + m.px(10), tw, bar - m.px(10) + 1), cc.window)
        b.rect((left, y + m.px(10), tw, m.px(3.5)), cc.accent, rx=m.px(1.75))
        b.text((left + m.px(22), y + m.px(10), fitted.width + 2, bar - m.px(10)), title, s, align="left")
        name = lexer_for(spec.language).name if spec.language else ""
        if name and name != "Text only":
            label = style("bold", cc.gutter, round(m.px(18)))
            b.text((x + w - m.px(240), y, m.px(212), bar), name, label, align="right")
    elif title:
        s = style("bold", cc.gutter if not cc.dark else mix(cc.ink, cc.window, 0.35), size)
        b.text((x + m.px(120), y, w - m.px(240), bar), title, s)


def _code_text(b: Board, rows: list[Row], cc: CodeColors, size: int) -> None:
    out = []
    for row in rows:
        _x, y, _w, h = row.box
        base = y + h / 2 + size * 0.36
        spans = "".join(f'<tspan x="{x:.1f}" fill="{cc.of(role)}">{esc(t)}</tspan>' for x, t, role in row.runs)
        if spans:
            out.append(f'<text font-family="{MONO}" font-size="{size}" y="{base:.1f}">{spans}</text>')
    b.add("".join(out))


def _code_rows(
    spec: CardSpec, plan: _CodePlan, cc: CodeColors, left: float, top: float, gutter: float, line_h: int, *, numbers: bool
) -> list[Row]:
    adv = _advance(plan.size)
    rows: list[Row] = []
    # A line's number counts the lines before it that are not '...' (so lines left out for room show as a jump).
    numbers_of: dict[int, int] = {}
    count = 0
    for i, text in enumerate(spec.lines, start=1):
        if not is_elision(text):
            count += 1
            numbers_of[i] = count
    for k, (line, indent, first, cells, elision) in enumerate(plan.rows):
        y = top + k * line_h
        x0 = left + gutter
        runs = [(x0 + (indent + col) * adv, text, role) for col, text, role in _runs(cells)]
        text_w = (indent + len(cells)) * adv
        if elision:
            runs = [(x0, "...", "elision")]
            text_w = 3 * adv
        row = Row(line, first, runs, (x0, y, text_w, line_h), elision)
        if numbers and first and not elision:
            row.number = numbers_of.get(line, 0)
        rows.append(row)
    return rows


def _gutter(b: Board, rows: list[Row], cc: CodeColors, size: int, right: float, highlights: set[int]) -> None:
    out = []
    for row in rows:
        if not row.number:
            continue
        number = row.number
        _x, y, _w, h = row.box
        colour = cc.accent if row.line in highlights else cc.gutter
        out.append(
            f'<text font-family="{MONO}" font-size="{size}" fill="{colour}" text-anchor="end" x="{right:.1f}" '
            f'y="{y + h / 2 + size * 0.36:.1f}">{number}</text>'
        )
    b.add("".join(out))


def _bands(b: Board, rows: list[Row], highlights: set[int], window: Box, cc: CodeColors, m: Metrics) -> None:
    x, _y, w, _h = window
    b.add('<g clip-path="url(#card-body)">')
    for line in sorted(highlights):
        mine = [r for r in rows if r.line == line]
        if not mine:
            continue
        top = mine[0].box[1]
        bottom = mine[-1].box[1] + mine[-1].box[3]
        b.rect((x, top, w, bottom - top), cc.band)
        b.rect((x, top, m.px(7), bottom - top), cc.accent)
    b.add("</g>")


def _anchor(rows: list[Row], line: int) -> tuple[float, float] | None:
    """Where a callout's leader starts: just after the end of its line's first row."""
    for row in rows:
        if row.line == line:
            x, y, w, h = row.box
            return x + w, y + h / 2
    return None


def _side_callouts(b: Board, layout: CardLayout, anchors: list[tuple[int, str, tuple[float, float]]], column: Box, m: Metrics) -> None:
    """Pills in the column right of the window, as close to their line as the others allow, each with a leader."""
    cc = layout.colors
    cx, cy0, cw, ch = column
    size = round(m.px(26))
    pad_x, pad_y = m.px(22), m.px(14)
    s = style("bold", cc.accent_ink, size, 1.15)
    boxes: list[list[float]] = []
    for _line, text, (_ax, ay) in anchors:
        fitted = b.fit(text, cw - 2 * pad_x, size * 1.15 * 3 + 2, s)
        h = fitted.height + 2 * pad_y
        w = min(cw, fitted.width + 2 * pad_x + 2)
        boxes.append([cx, ay - h / 2, w, h])
    order = sorted(range(len(boxes)), key=lambda i: boxes[i][1])
    gap = m.px(18)
    last = cy0
    for i in order:
        boxes[i][1] = max(boxes[i][1], last)
        last = boxes[i][1] + boxes[i][3] + gap
    overflow = last - gap - (cy0 + ch)
    if overflow > 0:
        for i in order:
            boxes[i][1] -= overflow
        first = min(boxes[i][1] for i in order)
        if first < cy0:
            for i in order:
                boxes[i][1] += cy0 - first
    wx, _wy, ww, _wh = layout.window
    for (_line, text, (ax, ay)), (bx, by, bw, bh) in zip(anchors, boxes, strict=True):
        mid = by + bh / 2
        elbow = wx + ww + m.gap * 0.45
        start = ax + m.px(14)
        b.circle(start, ay, m.px(5.5), cc.accent)
        b.path(
            f"M{start:.1f},{ay:.1f} H{elbow:.1f} L{bx - m.px(10):.1f},{mid:.1f} H{bx:.1f}",
            stroke=cc.accent,
            width=max(2.0, m.px(2.5)),
        )
        b.rect((bx, by, bw, bh), cc.accent, rx=min(bh / 2, m.px(22)), shadow="lift")
        b.text((bx + pad_x, by + pad_y, bw - 2 * pad_x, bh - 2 * pad_y), text, style("bold", cc.accent_ink, size, 1.15))
        layout.callouts.append((bx, by, bw, bh))


def _legend_height(b: Board, texts: list[str], width: float, m: Metrics) -> float:
    size = round(m.px(26))
    s = style("bold", "#000000", size, 1.15)
    total = 0.0
    for text in texts:
        fitted = b.fit(text, width - m.px(64), size * 1.15 * 2 + 2, s)
        total += max(m.px(44), fitted.height) + m.px(16)
    return total


def _below_callouts(b: Board, layout: CardLayout, anchors: list[tuple[int, str, tuple[float, float]]], top: float, m: Metrics) -> None:
    """Numbered badges at the end of each line, and the notes listed under the window by number."""
    cc = layout.colors
    wx, _wy, ww, _wh = layout.window
    r = m.px(17)
    size = round(m.px(26))
    y = top
    text_colour = layout.board.colors.ink
    for n, (_line, text, (ax, ay)) in enumerate(anchors, start=1):
        bx = min(ax + m.px(18) + r, wx + ww - m.px(12) - r)
        b.circle(bx, ay, r, cc.accent, shadow="lift")
        b.text((bx - r, ay - r, 2 * r, 2 * r), str(n), style("bold", cc.accent_ink, round(m.px(20))))
        s = style("bold", text_colour, size, 1.15)
        fitted = b.fit(text, ww - m.px(64), size * 1.15 * 2 + 2, s)
        h = max(m.px(44), fitted.height)
        b.circle(wx + r, y + h / 2, r, cc.accent)
        b.text((wx, y + h / 2 - r, 2 * r, 2 * r), str(n), style("bold", cc.accent_ink, round(m.px(20))))
        b.text((wx + m.px(52), y, ww - m.px(64), h), text, s, align="left")
        layout.callouts.append((wx, y, ww, h))
        y += h + m.px(16)


def _credit(b: Board, credit: str | None, m: Metrics) -> None:
    if credit and credit.strip():
        c = b.colors
        b.text(
            (b.width - m.margin - m.px(520), b.height - m.px(50), m.px(520), m.px(30)),
            credit.strip(),
            style("regular", c.muted, round(m.px(21))),
            align="right",
        )


# -- layout ------------------------------------------------------------------------------------------------------------


def layout_card(spec: CardSpec, sch: Scheme, canvas: Canvas = (1600, 900), credit: str | None = None) -> CardLayout:
    """Place everything on the board (nothing is written until ``svg()``)."""
    width, height = canvas_size(canvas)
    m = Metrics(width / BASE_W)
    colors = Colors(sch)
    board = Board(colors, height, width)
    dark_window = spec.card == "terminal" or sch.dark
    cc = code_colors(sch, dark_window=dark_window)
    if spec.card == "prompt":
        return _layout_prompt(spec, sch, board, cc, m, credit)
    return _layout_code(spec, sch, board, cc, m, credit)


def _valid_callouts(spec: CardSpec) -> list[tuple[int, str, str]]:
    n = spec.count()
    out = []
    for c in spec.callouts:
        if 1 <= c.line <= n and c.text.strip() and not (spec.card != "prompt" and is_elision(spec.lines[c.line - 1])):
            out.append((c.line, " ".join(c.text.split()), c.phrase))
    return out


def _region(m: Metrics, board: Board, side: bool, credit: str | None) -> Box:
    """The space the window may take: the canvas less its margins and, for side callouts, the callout column."""
    bottom = m.margin + (m.px(24) if credit else 0)
    w = board.width - 2 * m.margin - ((m.column + m.gap) if side else 0)
    return (m.margin, m.margin, w, board.height - m.margin - bottom)


def _layout_code(spec: CardSpec, sch: Scheme, board: Board, cc: CodeColors, m: Metrics, credit: str | None) -> CardLayout:
    lines = spec.lines or ["..."]
    terminal = spec.card == "terminal"
    runs = _terminal_runs(lines, spec.language) if terminal else tokenize(lines, spec.language)
    callouts = _valid_callouts(spec)
    numbers = not terminal
    digits = len(str(max(1, len([ln for ln in lines if not is_elision(ln)]))))
    gutter_cols = digits + 3 if numbers else 0

    def plan_for(mode: str) -> tuple[_CodePlan, Box, float]:
        region = _region(m, board, mode == "side", credit)
        legend = _legend_height(board, [t for _l, t, _p in callouts], region[2] - 2 * m.pad_x, m) + m.px(28) if mode == "below" else 0.0
        badge = m.px(56) if mode == "below" else 0.0
        inner_w = region[2] - 2 * m.pad_x - badge
        inner_h = region[3] - m.bar - 2 * m.pad_y - legend
        priority = [*spec.highlights, *(c.line for c in spec.callouts)]
        return _plan_code(lines, runs, m, inner_w, inner_h, gutter_cols, priority), region, legend

    mode = "none"
    if callouts:
        mode = "side" if board.width / board.height >= 1.25 else "below"
    plan, region, legend = plan_for(mode)
    if mode == "side":
        below = plan_for("below")
        squeezed = plan.dropped > 0 or any(not first for _l, _i, first, _c, _e in plan.rows)
        if (squeezed and below[0].dropped <= plan.dropped) or below[0].size >= plan.size + 4:
            mode, (plan, region, legend) = "below", below
    size = plan.size
    line_h = round(size * LINE_HEIGHT)
    adv = _advance(size)
    gutter = gutter_cols * adv
    content_w = gutter + max((indent + len(cells)) * adv for _l, indent, _f, cells, _e in plan.rows)
    badge = m.px(56) if mode == "below" else 0.0
    win_w = min(region[2], max(region[2] * 0.62, content_w + 2 * m.pad_x + badge))
    win_h = m.bar + 2 * m.pad_y + len(plan.rows) * line_h
    group_w = win_w + ((m.gap + m.column) if mode == "side" else 0)
    total_h = win_h + legend
    wx = (board.width - group_w) / 2
    wy = region[1] + max(0.0, (region[3] - total_h) / 2)
    window = (wx, wy, win_w, win_h)
    layout = CardLayout(spec, sch, board, cc, window, size, mode=mode, dropped=plan.dropped)
    _backdrop(board, sch, window)
    _window(board, window, cc, m)
    _title(board, spec, window, cc, m, tab=not terminal)
    top = wy + m.bar + m.pad_y
    left = wx + m.pad_x
    rows = _code_rows(spec, plan, cc, left, top, gutter, line_h, numbers=numbers)
    highlights = {h for h in spec.highlights if 1 <= h <= len(lines) and not is_elision(lines[h - 1])}
    _bands(board, rows, highlights, window, cc, m)
    _gutter(board, rows, cc, size, left + gutter - adv * 1.6, highlights)
    _phrase_marks(board, rows, spec, callouts, cc, m, adv)
    _code_text(board, rows, cc, size)
    layout.rows = rows
    anchors = [(line, text, a) for line, text, _p in callouts if (a := _anchor(rows, line))]
    if mode == "side":
        column = (wx + win_w + m.gap, region[1], m.column, region[3])
        _side_callouts(board, layout, anchors, column, m)
    elif mode == "below":
        _below_callouts(board, layout, anchors, wy + win_h + m.px(28), m)
    _credit(board, credit, m)
    return layout


def _phrase_marks(
    b: Board, rows: list[Row], spec: CardSpec, callouts: list[tuple[int, str, str]], cc: CodeColors, m: Metrics, adv: float
) -> None:
    """Underline the words a callout is about, on its line."""
    for line, _text, phrase in callouts:
        p = phrase.strip()
        if not p:
            continue
        for row in rows:
            if row.line != line:
                continue
            joined = spec.lines[line - 1] if line - 1 < len(spec.lines) else ""
            col = joined.find(p)
            if col < 0 or not row.first:
                break
            x0 = row.box[0] + col * adv
            y = row.box[1] + row.box[3] - m.px(7)
            b.rect((x0, y, len(p) * adv, max(2.0, m.px(3))), cc.accent, rx=m.px(1.5))
            break


def _layout_prompt(spec: CardSpec, sch: Scheme, board: Board, cc: CodeColors, m: Metrics, credit: str | None) -> CardLayout:
    blocks = spec.prompt_blocks() or [PromptBlock(role="user", text="...")]
    callouts = _valid_callouts(spec)
    mode = "side" if callouts and board.width / board.height >= 1.25 else ("below" if callouts else "none")
    region = _region(m, board, mode == "side", credit)
    legend = _legend_height(board, [t for _l, t, _p in callouts], region[2] - 2 * m.pad_x, m) + m.px(28) if mode == "below" else 0.0
    pill_h = m.px(40)
    block_gap = m.px(30)
    inner_w = region[2] - 2 * m.pad_x - m.px(20)
    inner_h = region[3] - m.bar - 2 * m.pad_y - legend
    words = [_words(blk.text, spec.phrases) for blk in blocks]

    def measure(size: int) -> tuple[list[list[list[tuple[float, _Word]]]], float]:
        line_h = round(size * 1.5)
        wrapped = [_wrap_words(w, inner_w - m.px(14), size) for w in words]
        total = sum(pill_h + m.px(14) + _rows_height(r, line_h) for r in wrapped) + block_gap * (len(blocks) - 1)
        return wrapped, total

    size = m.min_text
    for candidate in range(m.max_text, m.min_text - 1, -1):
        wrapped, total = measure(candidate)
        if total <= inner_h:
            size = candidate
            break
    wrapped, total = measure(size)
    line_h = round(size * 1.5)
    dropped = 0
    if total > inner_h:
        wrapped, dropped = _truncate(wrapped, inner_h, pill_h + m.px(14), block_gap, line_h)
        total = sum(pill_h + m.px(14) + _rows_height(r, line_h) for r in wrapped) + block_gap * (len(wrapped) - 1)
    win_w = region[2]
    win_h = m.bar + 2 * m.pad_y + total
    group_w = win_w + ((m.gap + m.column) if mode == "side" else 0)
    wx = (board.width - group_w) / 2
    wy = region[1] + max(0.0, (region[3] - win_h - legend) / 2)
    window = (wx, wy, win_w, win_h)
    layout = CardLayout(spec, sch, board, cc, window, size, mode=mode, dropped=dropped)
    _backdrop(board, sch, window)
    _window(board, window, cc, m)
    _title(board, spec, window, cc, m, tab=False)
    highlights = {h for h in spec.highlights if 1 <= h <= len(blocks)}
    y = wy + m.bar + m.pad_y
    left = wx + m.pad_x + m.px(20)
    role_fill = {"system": cc.accent, "user": mix(cc.accent, cc.window, 0.78), "assistant": cc.bar}
    rows: list[Row] = []
    for index, (block, block_rows) in enumerate(zip(blocks, wrapped, strict=False), start=1):
        block_h = pill_h + m.px(14) + _rows_height(block_rows, line_h)
        if index in highlights:
            top = wy + m.bar + 1 if index == 1 else y - block_gap / 2
            bottom = wy + win_h if index == len(wrapped) else y + block_h + block_gap / 2
            board.add('<g clip-path="url(#card-body)">')
            board.rect((wx, top, win_w, bottom - top), cc.band)
            board.rect((wx, top, m.px(7), bottom - top), cc.accent)
            board.add("</g>")
        label = block.role.capitalize()
        fill = role_fill[block.role]
        ink = cc.accent_ink if block.role == "system" else (cc.ink if block.role == "user" else cc.of("text"))
        ls = style("bold", ink, round(m.px(20)))
        fitted = board.fit(label.upper(), m.px(220), m.px(26), ls)
        pw = fitted.width + m.px(36)
        board.rect(
            (left, y, pw, pill_h),
            fill,
            rx=pill_h / 2,
            stroke=cc.edge if block.role == "assistant" else "",
            stroke_width=m.px(1.5) if block.role == "assistant" else 0,
        )
        board.text((left, y, pw, pill_h), label.upper(), ls)
        ty = y + pill_h + m.px(14)
        for k, row in enumerate(block_rows):
            ry = ty + _rows_height(block_rows[:k], line_h)
            if not row:
                continue
            rows.append(_prompt_row(board, row, index, k == 0, left, ry, line_h, size, cc))
        y += block_h + block_gap
    layout.rows = rows
    text_rows = [r for r in rows if r.runs]
    anchors: list[tuple[int, str, tuple[float, float]]] = []
    for line, text, phrase in callouts:
        mine = [r for r in text_rows if r.line == line]
        at = _phrase_at(blocks[line - 1].text, phrase)
        target = next((r for r in mine if at is not None and r.span[0] <= at < r.span[1]), mine[0] if mine else None)
        if target is not None:
            x, ry, w, h = target.box
            anchors.append((line, text, (x + w, ry + h / 2)))
    if mode == "side":
        _side_callouts(board, layout, anchors, (wx + win_w + m.gap, region[1], m.column, region[3]), m)
    elif mode == "below":
        _below_callouts(board, layout, anchors, wy + win_h + m.px(28), m)
    _credit(board, credit, m)
    return layout


def _phrase_at(text: str, phrase: str) -> int | None:
    """Where ``phrase`` starts in ``text`` (whitespace and case aside), or None."""
    words = phrase.split()
    if not words:
        return None
    found = re.search(r"\s+".join(re.escape(w) for w in words), text, flags=re.IGNORECASE)
    return found.start() if found else None


def _rows_height(rows: list[list[tuple[float, _Word]]], line_h: int) -> float:
    return sum(line_h if row else line_h * 0.5 for row in rows)


def _truncate(
    wrapped: list[list[list[tuple[float, _Word]]]], inner_h: float, head: float, gap: float, line_h: int
) -> tuple[list[list[list[tuple[float, _Word]]]], int]:
    """Keep the rows that fit; the last kept row ends in an ellipsis. Returns the rows and how many were left out."""
    out: list[list[list[tuple[float, _Word]]]] = []
    used = 0.0
    dropped = 0
    for i, rows in enumerate(wrapped):
        need = head + (gap if i else 0)
        if used + need + line_h > inner_h:
            dropped += sum(1 for r in rows if r)
            continue
        used += need
        kept: list[list[tuple[float, _Word]]] = []
        for row in rows:
            h = line_h if row else line_h * 0.5
            if used + h > inner_h:
                dropped += 1 if row else 0
                continue
            kept.append(row)
            used += h
        out.append(kept)
    for rows in reversed(out):
        filled = [r for r in rows if r]
        if filled:
            last = filled[-1]
            x, word = last[-1]
            last[-1] = (x, _Word(word.text + " …" if dropped else word.text, word.font, word.marked, word.start))
            break
    return out, dropped


def _prompt_row(
    b: Board, row: list[tuple[float, _Word]], line: int, first: bool, left: float, y: float, line_h: int, size: int, cc: CodeColors
) -> Row:
    """One row of prompt text. Words in the same style are written as one string from the first one's measured x, so
    the renderer spaces and kerns them itself; a change of style (a placeholder, a marked phrase) starts a new one."""
    groups: list[tuple[float, str, str, bool]] = []  # (x, text, font, marked)
    for x, word in row:
        font = _font_of(word)
        if groups and groups[-1][2] == font and groups[-1][3] == word.marked:
            gx, text, _f, marked = groups[-1]
            groups[-1] = (gx, f"{text} {word.text}", font, marked)
        else:
            groups.append((x, word.text, font, word.marked))
    out = []
    runs: list[tuple[float, str, str]] = []
    end = left
    base = y + line_h / 2 + size * 0.36
    pad = size * 0.22
    for x, text, font, marked in groups:
        w = _measure(text, font, size)
        colour = cc.of("prompt") if font == "mono" else cc.of("text")
        if marked:
            colour = readable_on(cc.accent, cc.mark, cc.ink, 4.5)
            b.rect((left + x - pad, y + line_h * 0.1, w + 2 * pad, line_h * 0.8), cc.mark, rx=size * 0.25)
        family, weight = (MONO, 400) if font == "mono" else ("Inter", 700 if font == "bold" else 400)
        out.append(
            f'<text font-family="{family}" font-weight="{weight}" font-size="{size}" fill="{colour}" x="{left + x:.1f}" '
            f'y="{base:.1f}">{esc(text)}</text>'
        )
        runs.append((left + x, text, colour))
        end = left + x + w
    b.add("".join(out))
    span = (row[0][1].start, row[-1][1].start + len(row[-1][1].text)) if row else (0, 0)
    return Row(line, first, runs, (left, y, end - left, line_h), span=span)


# -- entry points ------------------------------------------------------------------------------------------------------


def card_svg(spec: CardSpec, sch: Scheme, canvas: Canvas = (1600, 900), credit: str | None = None) -> str:
    return layout_card(spec, sch, canvas, credit).svg()


def render_card(spec: CardSpec, sch: Scheme, canvas: Canvas = (1600, 900), credit: str | None = None) -> tuple[bytes, int, int]:
    """The card as a PNG, with its width and height."""
    return layout_card(spec, sch, canvas, credit).png()
