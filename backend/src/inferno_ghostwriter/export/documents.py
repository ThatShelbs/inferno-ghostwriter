"""The article as one file to keep, send or print: PDF, Word (which Google Docs opens too) and a self-contained web page.

These are platform-neutral, unlike the bundles in ``bundle.py`` (which reuse the PDF and Word writers here)."""

from __future__ import annotations

import html
import io
import re
import threading
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from markdown_it import MarkdownIt
from markdown_it.token import Token
from PIL import Image

from inferno_ghostwriter.db import Project, ProjectImage
from inferno_ghostwriter.export.render import Figure, body_html, figures_for, standalone_html, strip_title, web_png_bytes, web_uri
from inferno_ghostwriter.images import PLACEHOLDER_RE
from inferno_ghostwriter.storage import slugify
from inferno_ghostwriter.writer import split_title

if TYPE_CHECKING:
    from docx.document import Document as WordDocument
    from docx.text.paragraph import Paragraph

DocumentFormat = Literal["pdf", "docx", "html"]
MEDIA_TYPES: dict[DocumentFormat, str] = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "html": "text/html; charset=utf-8",
}
DOCUMENT_FORMATS: tuple[DocumentFormat, ...] = tuple(MEDIA_TYPES)


def build_document(
    project: Project, images: list[ProjectImage], image_dir: Path, fmt: DocumentFormat, *, author: str = ""
) -> tuple[str, bytes]:
    """The file name and contents of the whole article, pictures and captions included."""
    figures = figures_for(images, image_dir)
    title, subtitle = split_title(project.markdown)
    title = title or project.title or "Untitled post"
    if fmt == "pdf":
        data = article_pdf(project.markdown, figures, title, author=author)
    elif fmt == "docx":
        data = article_docx(project.markdown, figures, title, subtitle or project.subtitle, author=author)
    else:
        data = standalone_html(title, body_html(project.markdown, on_disk(figures), src=web_uri)).encode("utf-8")
    return f"{slugify(title)}.{fmt}", data


def on_disk(figures: dict[str, Figure]) -> dict[str, Figure]:
    """Only the figures whose picture exists, so a lost file leaves a gap rather than a broken image."""
    return {slot: fig for slot, fig in figures.items() if fig.path is not None and fig.path.exists()}


def _picture(fig: Figure, max_width: float, max_height: float) -> tuple[bytes, float, float]:
    """The picture's bytes (sized for a document) and the box it fills without passing either limit."""
    assert fig.path is not None
    data, _ = web_png_bytes(fig.path.read_bytes())
    with Image.open(io.BytesIO(data)) as img:
        scale = min(max_width / img.width, max_height / img.height)
        return data, img.width * scale, img.height * scale


_md = MarkdownIt("commonmark").enable(["table", "strikethrough"])
_LINKABLE = re.compile(r"(https?://|mailto:)", re.IGNORECASE)


def _parse(markdown: str) -> list[Token]:
    """The body's Markdown tokens, without the title and with every picture a block of its own, as in the HTML."""
    return _md.parse(PLACEHOLDER_RE.sub(lambda m: f"\n\n{m.group(0)}\n\n", strip_title(markdown)))


def _groups(tokens: Sequence[Token]) -> list[list[Token]]:
    """The tokens cut into sibling blocks (an opening token up to its matching close)."""
    out: list[list[Token]] = []
    depth = 0
    for tok in tokens:
        if depth == 0:
            out.append([])
        out[-1].append(tok)
        depth += tok.nesting
    return out


def _html(tokens: Sequence[Token]) -> str:
    return str(_md.renderer.render(tokens, _md.options, {}))


# -- PDF -----------------------------------------------------------------------------------
# PyMuPDF's own page breaking (``Story.write``) silently loses text when a block straddles a page edge, so each block is
# measured, then placed whole; only code, lists, quotes and tables longer than a page are split, by us.

PDF_MARGIN = 72
PDF_TEXT_WIDTH = 468  # US Letter less an inch on each side, in points
PDF_IMAGE_HEIGHT = 560  # leaves room for the caption on the same page
_PDF_LOCK = threading.Lock()  # PyMuPDF is not thread-safe, and routes run in a thread pool

PDF_CSS = """
body, p, h1, h2, h3, h4, h5, h6, ul, ol, table, pre, blockquote { margin: 0; }
body { font-family: serif; font-size: 11pt; line-height: 1.5; color: #1b0c41; }
h1 { font-family: sans-serif; font-size: 24pt; line-height: 1.2; color: #000004; }
h2 { font-family: sans-serif; font-size: 16pt; line-height: 1.25; color: #4a0c6b; }
h3, h4, h5, h6 { font-family: sans-serif; font-size: 13pt; line-height: 1.25; color: #4a0c6b; }
.subtitle { color: #781c6d; font-size: 13pt; }
.figure { text-align: center; }
.caption { font-family: sans-serif; font-size: 9pt; line-height: 1.35; color: #5b4a6b; text-align: center; margin-top: 6pt; }
pre { font-family: monospace; font-size: 9pt; line-height: 1.35; background-color: #f4effa; padding: 6pt; white-space: pre-wrap; }
code { font-family: monospace; font-size: 9pt; }
blockquote { color: #4a0c6b; margin-left: 24pt; }
a { color: #a12f10; }
td, th { border: 1px solid #cbbfd6; padding: 4pt; font-size: 10pt; }
"""
_CODE_COLUMNS = 84  # monospace characters across the text width


@dataclass
class _Block:
    html: str
    before: float = 0
    after: float = 9
    keep_next: bool = False
    bookmark: tuple[int, str] | None = None
    # The same content in smaller pieces, for a block taller than a page.
    split: Callable[[], list[_Block]] | None = None


def article_pdf(markdown: str, figures: dict[str, Figure], title: str, *, author: str = "") -> bytes:
    import pymupdf

    with _PDF_LOCK:
        archive = pymupdf.Archive()
        blocks = _pdf_blocks(markdown, on_disk(figures), title, archive)
        return _lay_out(blocks, archive, {"title": title, "author": author, "creator": "Inferno Ghostwriter"})


def _pdf_blocks(markdown: str, figures: dict[str, Figure], title: str, archive: Any) -> list[_Block]:
    found, subtitle = split_title(markdown)
    blocks = [_Block(f"<h1>{html.escape(found or title)}</h1>", after=6)]
    if subtitle:
        blocks.append(_Block(f'<p class="subtitle"><em>{html.escape(subtitle)}</em></p>', after=14))
    for group in _groups(_parse(markdown)):
        first = group[0]
        if first.type == "paragraph_open" and (match := PLACEHOLDER_RE.fullmatch(group[1].content.strip())):
            if fig := figures.get(match.group(1)):
                data, width, height = _picture(fig, PDF_TEXT_WIDTH, PDF_IMAGE_HEIGHT)
                archive.add(data, fig.slot_id)
                caption = f'<p class="caption">{html.escape(fig.full_caption)}</p>' if fig.full_caption else ""
                picture = f'<div class="figure"><img src="{fig.slot_id}" width="{width:.0f}" height="{height:.0f}"/></div>'
                blocks.append(_Block(picture + caption, before=5, after=14))
        elif first.type == "heading_open":
            level = int(first.tag[1])
            text = "".join(c.content for c in group[1].children or [] if c.type in ("text", "code_inline"))
            blocks.append(_Block(_html(group), before=10, after=5, keep_next=True, bookmark=(1 if level <= 2 else 2, text)))
        else:
            blocks.append(_pdf_block(group))
    return blocks


def _pdf_block(group: list[Token]) -> _Block:
    first, inner = group[0], group[1:-1]
    if first.type in ("fence", "code_block"):
        lines = [part for line in first.content.rstrip("\n").split("\n") for part in _wrap_code(line)]
        return _code(lines)
    if first.type in ("bullet_list_open", "ordered_list_open"):
        number = int(first.attrGet("start") or 1)

        def items() -> list[_Block]:
            tag = first.tag
            return [
                _Block(f"<{tag}{f' start="{number + i}"' if tag == 'ol' else ''}>{_html(item)}</{tag}>", after=3)
                for i, item in enumerate(_groups(inner))
            ]

        return _Block(_html(group), split=items)
    if first.type == "blockquote_open":
        return _Block(_html(group), split=lambda: [_Block(f"<blockquote>{_html(g)}</blockquote>") for g in _groups(inner)])
    if first.type == "table_open":
        return _Block(_html(group), split=lambda: _table_parts(group))
    return _Block(_html(group))


def _code(lines: list[str]) -> _Block:
    half = len(lines) // 2
    return _Block(
        f"<pre>{html.escape(chr(10).join(lines))}</pre>",
        split=(lambda: [replace(_code(lines[:half]), after=0), _code(lines[half:])]) if half else None,
    )


def _wrap_code(line: str) -> list[str]:
    return [line[i : i + _CODE_COLUMNS] for i in range(0, len(line), _CODE_COLUMNS)] or [""]


def _table_parts(group: list[Token], size: int = 10) -> list[_Block]:
    """The table a few rows at a time, its header repeated over each part."""
    head: list[Token] = []
    rows: list[list[Token]] = []
    for part in _groups(group[1:-1]):
        if part[0].type == "thead_open":
            head = part
        else:
            rows += _groups(part[1:-1])
    return [
        _Block("<table>" + _html(head) + "".join(_html(row) for row in rows[i : i + size]) + "</table>") for i in range(0, len(rows), size)
    ]


def _lay_out(blocks: list[_Block], archive: Any, metadata: dict[str, str]) -> bytes:
    import pymupdf

    page = pymupdf.paper_rect("letter")
    left, top, bottom = PDF_MARGIN, PDF_MARGIN, page.height - PDF_MARGIN

    def placed(block: _Block, y: float) -> tuple[Any, float]:
        """The block laid out at ``y``, and its height. The box never ends, so nothing is ever left over."""
        story = pymupdf.Story(html=f"<body>{block.html}</body>", user_css=PDF_CSS, archive=archive)
        _, filled = story.place(pymupdf.Rect(left, y, left + PDF_TEXT_WIDTH, y + 1_000_000))
        return story, pymupdf.Rect(filled).y1 - y

    queue = deque(blocks)
    sized: list[tuple[_Block, float]] = []
    while queue:
        block = queue.popleft()
        _, height = placed(block, 0)
        if height > bottom - top and block.split is not None and len(parts := block.split()) > 0 and parts[0].html != block.html:
            queue.extendleft(reversed(parts))
        else:
            sized.append((block, height))

    out = io.BytesIO()
    writer = pymupdf.DocumentWriter(out)
    device, pages, y = writer.begin_page(page), 1, float(top)
    links: list[tuple[int, Any, str]] = []
    bookmarks: list[list[Any]] = []
    for i, (block, height) in enumerate(sized):
        y += block.before if y > top else 0
        need = height
        if block.keep_next and i + 1 < len(sized):  # a heading never ends a page
            following, next_height = sized[i + 1]
            need += block.after + following.before + min(next_height, bottom - top - height - block.after - following.before)
        if y > top and y + need > bottom + 0.5:
            writer.end_page()
            device, pages, y = writer.begin_page(page), pages + 1, float(top)
        story, _ = placed(block, y)
        shrink = min(1.0, (bottom - top) / height)  # one paragraph longer than a page: smaller, never cut off
        matrix = pymupdf.Matrix(shrink, 0, 0, shrink, left * (1 - shrink), y * (1 - shrink))

        positions: list[Any] = []
        story.element_positions(lambda position, *, into=positions: into.append(position))
        for position in positions:
            if position.open_close & 1 and position.href and _LINKABLE.match(position.href):
                box = pymupdf.Rect(position.rect) * matrix
                if links and links[-1][0] == pages and links[-1][2] == position.href and abs(links[-1][1].y0 - box.y0) < 1:
                    box |= links.pop()[1]  # each word is reported on its own: one box per line of a link
                links.append((pages, box, position.href))
        story.draw(device, matrix)
        if block.bookmark:
            level, text = block.bookmark
            bookmarks.append([level if bookmarks else 1, text, pages])
        y += height * shrink + block.after
    writer.end_page()
    writer.close()

    with pymupdf.open(stream=out.getvalue(), filetype="pdf") as doc:
        for number, box, uri in links:
            doc[number - 1].insert_link({"kind": pymupdf.LINK_URI, "from": box, "uri": uri})
        for number, sheet in enumerate(doc, start=1):
            footer = pymupdf.Rect(left, page.height - 50, left + PDF_TEXT_WIDTH, page.height - 30)
            sheet.insert_textbox(footer, str(number), fontsize=9, fontname="helv", color=(0.36, 0.29, 0.42), align=1)
        doc.set_toc(bookmarks)
        doc.set_metadata(metadata)
        return bytes(doc.tobytes(garbage=3, deflate=True))


# -- Word ----------------------------------------------------------------------------------

_TAG = re.compile(r"<[^>]+>")
WORD_IMAGE = (6.0, 7.5)  # inches: the text width, and a height that leaves the caption on the same page
_HEADING_COLOR = "4A0C6B"
_LINK_COLOR = "A12F10"


def article_docx(markdown: str, figures: dict[str, Figure], title: str, subtitle: str, *, author: str = "") -> bytes:
    from docx import Document

    document = Document()
    document.core_properties.title = title
    document.core_properties.author = author
    _word_styles(document)
    document.add_heading(title, level=0)
    if subtitle:
        document.add_paragraph(subtitle, style="Subtitle")
    _WordWriter(document, on_disk(figures)).write(_parse(markdown))
    out = io.BytesIO()
    document.save(out)
    return out.getvalue()


def _word_styles(document: WordDocument) -> None:
    from docx.enum.style import WD_STYLE_TYPE
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    styles: Any = document.styles
    for name in ("Title", "Subtitle", "Heading 1", "Heading 2", "Heading 3"):
        styles[name].font.color.rgb = RGBColor.from_string(_HEADING_COLOR)
    caption = styles["Caption"]
    caption.font.size, caption.font.bold, caption.font.italic = Pt(9), False, True
    caption.font.color.rgb = RGBColor.from_string("5B4A6B")
    caption.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER

    code = styles.add_style("Code Block", WD_STYLE_TYPE.PARAGRAPH)
    code.base_style = styles["Normal"]
    shade = OxmlElement("w:shd")
    for key, value in (("w:val", "clear"), ("w:color", "auto"), ("w:fill", "F4EFFA")):
        shade.set(qn(key), value)
    code.element.get_or_add_pPr().append(shade)
    code.font.name, code.font.size = "Consolas", Pt(9)


class _WordWriter:
    """Walks Markdown tokens and writes Word paragraphs that keep their emphasis, links, lists and tables."""

    def __init__(self, document: WordDocument, figures: dict[str, Figure]) -> None:
        self.document = document
        self.figures = figures
        self.lists: list[tuple[str, int | None]] = []  # (style, numbering id for an ordered list)
        self.item_started = True  # False until the open list item has its first paragraph
        self.quotes = 0

    def write(self, tokens: Sequence[Token]) -> None:
        i = 0
        while i < len(tokens):
            tok = tokens[i]
            if tok.type == "table_open":
                end = next(j for j in range(i, len(tokens)) if tokens[j].type == "table_close")
                self._table(tokens[i:end])
                i = end
            elif tok.type == "heading_open":
                # The title is the post's only h1, so "##" is Word's Heading 1.
                self._inline(self.document.add_heading(level=min(3, max(1, int(tok.tag[1]) - 1))), tokens[i + 1])
                i += 1
            elif tok.type == "inline":
                self._paragraph(tok)
            elif tok.type in ("fence", "code_block"):
                self.document.add_paragraph(tok.content.rstrip("\n"), style="Code Block")
                self.item_started = True
            elif tok.type == "hr":
                self.document.add_paragraph("* * *").alignment = 1  # type: ignore[assignment]  # centred
            elif tok.type == "html_block":
                if text := html.unescape(_TAG.sub("", tok.content)).strip():
                    self.document.add_paragraph(text)
            elif tok.type in ("bullet_list_open", "ordered_list_open"):
                self._open_list(ordered=tok.type == "ordered_list_open", start=int(tok.attrGet("start") or 1))
            elif tok.type in ("bullet_list_close", "ordered_list_close"):
                self.lists.pop()
            elif tok.type == "list_item_open":
                self.item_started = False
            elif tok.type == "blockquote_open":
                self.quotes += 1
            elif tok.type == "blockquote_close":
                self.quotes -= 1
            i += 1

    def _suffix(self) -> str:
        depth = min(3, len(self.lists))  # Word's built-in list styles stop at three levels
        return f" {depth}" if depth > 1 else ""

    def _open_list(self, *, ordered: bool, start: int) -> None:
        self.lists.append(("", None))
        style = f"List {'Number' if ordered else 'Bullet'}{self._suffix()}"
        self.lists[-1] = (style, self._numbering(style, start) if ordered else None)

    def _numbering(self, style: str, start: int) -> int:
        """A numbering of its own for this list: Word would otherwise carry on counting from the list before."""
        numbering: Any = self.document.part.numbering_part.element
        styled: Any = self.document.styles[style].element
        base = numbering.num_having_numId(styled.pPr.numPr.numId.val)
        num = numbering.add_num(base.abstractNumId.val)
        num.add_lvlOverride(ilvl=0).add_startOverride(start)
        return int(num.numId)

    def _paragraph(self, tok: Token) -> None:
        if match := PLACEHOLDER_RE.fullmatch(tok.content.strip()):
            self._figure(match.group(1))
            return
        style: str | None = "Quote" if self.quotes else None
        numbering = None
        if self.lists:
            style, numbering = self.lists[-1]
            if self.item_started:
                style, numbering = f"List Continue{self._suffix()}", None
        self.item_started = True
        paragraph = self.document.add_paragraph(style=style)
        if numbering is not None:
            properties: Any = paragraph._p.get_or_add_pPr()
            num = properties.get_or_add_numPr()
            num.get_or_add_ilvl().val = 0
            num.get_or_add_numId().val = numbering
        self._inline(paragraph, tok)

    def _figure(self, slot_id: str) -> None:
        from docx.shared import Inches

        fig = self.figures.get(slot_id)
        if fig is None:
            return
        data, width, height = _picture(fig, *WORD_IMAGE)
        paragraph = self.document.add_paragraph()
        paragraph.alignment = 1  # type: ignore[assignment]  # centred
        shape: Any = paragraph.add_run().add_picture(io.BytesIO(data), width=Inches(width), height=Inches(height))
        shape._inline.docPr.set("descr", fig.alt)
        if fig.full_caption:
            paragraph.paragraph_format.keep_with_next = True
            self.document.add_paragraph(fig.full_caption, style="Caption")

    def _table(self, tokens: Sequence[Token]) -> None:
        rows: list[list[tuple[Token, bool]]] = []
        for i, tok in enumerate(tokens):
            if tok.type == "tr_open":
                rows.append([])
            elif tok.type in ("th_open", "td_open"):
                rows[-1].append((tokens[i + 1], tok.type == "th_open"))
        table = self.document.add_table(rows=len(rows), cols=max(len(row) for row in rows), style="Table Grid")
        for cells, row in zip(rows, table.rows, strict=True):
            for (content, header), cell in zip(cells, row.cells, strict=False):
                self._inline(cell.paragraphs[0], content, bold=header)
        self.document.add_paragraph()  # Word glues a table to whatever follows it

    def _inline(self, paragraph: Paragraph, tok: Token, *, bold: bool = False) -> None:
        strong, em, strike = int(bold), 0, 0
        href = ""
        for child in tok.children or []:
            text = ""
            if child.type == "strong_open":
                strong += 1
            elif child.type == "strong_close":
                strong -= 1
            elif child.type == "em_open":
                em += 1
            elif child.type == "em_close":
                em -= 1
            elif child.type == "s_open":
                strike += 1
            elif child.type == "s_close":
                strike -= 1
            elif child.type == "link_open":
                href = str(child.attrGet("href") or "")
            elif child.type == "link_close":
                href = ""
            elif child.type in ("text", "code_inline"):
                text = child.content
            elif child.type == "image":
                text = child.content  # an outside picture: its alt text
            elif child.type == "softbreak":
                text = " "
            elif child.type == "hardbreak" or (child.type == "html_inline" and child.content.lower().startswith("<br")):
                text = "\n"
            if text:
                self._run(paragraph, text, bold=strong > 0, italic=em > 0, strike=strike > 0, code=child.type == "code_inline", href=href)

    def _run(self, paragraph: Paragraph, text: str, *, bold: bool, italic: bool, strike: bool, code: bool, href: str) -> None:
        from docx.shared import RGBColor

        run: Any = paragraph.add_run(text)
        run.bold, run.italic, run.font.strike = bold or None, italic or None, strike or None
        if code:
            run.font.name = "Consolas"
        if _LINKABLE.match(href):
            run.font.underline = True
            run.font.color.rgb = RGBColor.from_string(_LINK_COLOR)
            self._link(paragraph, run, href)

    def _link(self, paragraph: Paragraph, run: Any, href: str) -> None:
        from docx.opc.constants import RELATIONSHIP_TYPE
        from docx.oxml import OxmlElement
        from docx.oxml.ns import qn

        link = OxmlElement("w:hyperlink")
        link.set(qn("r:id"), paragraph.part.relate_to(href, RELATIONSHIP_TYPE.HYPERLINK, is_external=True))
        paragraph._p.append(link)
        link.append(run._r)
