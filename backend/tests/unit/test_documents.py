"""The article as one file: PDF, Word and a self-contained web page."""

from __future__ import annotations

import io
import unicodedata
from pathlib import Path

import pymupdf
import pytest
from docx import Document
from docx.oxml.ns import qn
from PIL import Image

from inferno_ghostwriter.db import Project, ProjectImage
from inferno_ghostwriter.export import build_document
from inferno_ghostwriter.export.documents import article_pdf

MARKDOWN = """# Pie Charts Are Lame

*A short roast of the office favourite.*

{{image:hero}}

Pie charts are **everywhere**, and `plt.pie` is *one line* away. Read [the docs](https://example.com/docs) first.

## Why they fail

1. Angles are hard
2. Slices multiply
   - even nested ones

> Bars are honest.

1. Start again

| Chart | Verdict |
| --- | --- |
| Pie | **No** |
| Bar | Yes |

```python
plt.barh(names, values)
print("a < b")
```

{{image:tall}}

{{image:lost}}

### The end

Go make a bar chart.
"""


@pytest.fixture
def post(tmp_path: Path) -> tuple[Project, list[ProjectImage], Path]:
    rows = []
    for position, (slot, size) in enumerate([("hero", (1600, 900)), ("tall", (800, 1600)), ("lost", None)]):
        if size:
            Image.new("RGB", size, "purple").save(tmp_path / f"{slot}.png")
        rows.append(
            ProjectImage(
                project_id=1,
                slot_id=slot,
                kind="hero" if slot == "hero" else "diagram",
                position=position,
                file_name=f"{slot}.png",  # "lost" is on record, but its file is gone
                caption=f"The {slot} picture",
                credit="Author: Test Writer",
                alt=f"{slot} alt",
                width=800,
                height=450,
            )
        )
    return Project(id=1, persona_id=1, title="Pie Charts Are Lame", markdown=MARKDOWN), rows, tmp_path


def test_pdf_has_the_text_pictures_links_and_page_numbers(post: tuple[Project, list[ProjectImage], Path]) -> None:
    name, data = build_document(*post, "pdf", author="Test Writer")
    assert name == "pie-charts-are-lame.pdf"
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        assert doc.metadata["title"] == "Pie Charts Are Lame" and doc.metadata["author"] == "Test Writer"
        text = "".join(page.get_text() for page in doc)
        assert "Bars are honest." in text and 'print("a < b")' in text and "Go make a bar chart." in text
        assert "The tall picture; Author: Test Writer" in text and "The lost picture" not in text and "{{image" not in text
        assert [link["uri"] for page in doc for link in page.get_links()] == ["https://example.com/docs"]
        assert doc[-1].get_text().strip().endswith(str(len(doc)))
        boxes = [page.get_image_rects(image[0])[0] for page in doc for image in page.get_images()]
        assert len(boxes) == 2
        assert all(b.width <= 469 and b.height <= 561 for b in boxes)  # a tall picture is never cut off
        assert boxes[1].height / boxes[1].width == pytest.approx(2, abs=0.02)


@pytest.mark.parametrize("before", range(12, 30, 3))
def test_pdf_never_loses_text_at_a_page_break(before: int) -> None:
    """PyMuPDF's own page breaking drops whatever straddles the edge, so every block is placed by us."""
    code = "\n".join(f"code{i} = {i}" for i in range(130))
    items = "\n".join(f"{i}. item{i} text" for i in range(1, 80))
    rows = "\n".join(f"| row{i} | value |" for i in range(60))
    filler = "\n\n".join(f"filler{i} words" for i in range(before))
    long = " ".join(f"word{i}" for i in range(1500))
    markdown = (
        f"# T\n\n{filler}\n\n## Code\n\n```\n{code}\n```\n\n{items}\n\n| Name | V |\n| --- | --- |\n{rows}\n\n{long}\n\n[a](#x) END\n"
    )
    with pymupdf.open(stream=article_pdf(markdown, {}, "T"), filetype="pdf") as doc:
        pages = [unicodedata.normalize("NFKC", page.get_text()) for page in doc]  # the font joins "fi"
        assert [entry[1] for entry in doc.get_toc()] == ["Code"]
    words = set(" ".join(pages).split())
    wanted = {f"code{i}" for i in range(130)} | {f"item{i}" for i in range(1, 80)} | {f"row{i}" for i in range(60)}
    wanted |= {f"filler{i}" for i in range(before)} | {f"word{i}" for i in range(1500)} | {"END", "79."}
    assert wanted <= words
    # A heading stays with what it introduces.
    assert next(p for p in pages if "Code\n" in p).split("Code\n")[1].startswith("code0")


def test_word_keeps_formatting_lists_tables_and_alt_text(post: tuple[Project, list[ProjectImage], Path]) -> None:
    name, data = build_document(*post, "docx", author="Test Writer")
    assert name == "pie-charts-are-lame.docx"
    document = Document(io.BytesIO(data))
    assert document.core_properties.author == "Test Writer"
    by_text = {p.text: p for p in document.paragraphs}
    assert by_text["Pie Charts Are Lame"].style.name == "Title"
    assert by_text["A short roast of the office favourite."].style.name == "Subtitle"
    assert by_text["Why they fail"].style.name == "Heading 1" and by_text["The end"].style.name == "Heading 2"
    assert by_text["Bars are honest."].style.name == "Quote"
    assert by_text["even nested ones"].style.name == "List Bullet 2"
    assert by_text['plt.barh(names, values)\nprint("a < b")'].style.name == "Code Block"

    intro = by_text["Pie charts are everywhere, and plt.pie is one line away. Read the docs first."]
    runs = {r.text: r for r in intro.runs}
    assert runs["everywhere"].bold and runs["one line"].italic and runs["plt.pie"].font.name == "Consolas"
    assert [(link.text, link.address) for link in intro.hyperlinks] == [("the docs", "https://example.com/docs")]

    # A second numbered list starts at 1 again rather than carrying on from the first.
    numbers = [by_text[t]._p.pPr.numPr.numId.val for t in ("Angles are hard", "Slices multiply", "Start again")]
    assert numbers[0] == numbers[1] != numbers[2]

    [table] = document.tables
    assert [[c.text for c in row.cells] for row in table.rows] == [["Chart", "Verdict"], ["Pie", "No"], ["Bar", "Yes"]]
    assert [s._inline.docPr.get("descr") for s in document.inline_shapes] == ["hero alt", "tall alt"]
    assert document.inline_shapes[1].height.inches <= 7.51
    assert by_text["The hero picture; Author: Test Writer"].style.name == "Caption"
    assert not any("{{image" in t or "lost" in t for t in by_text)
    assert document.element.body.findall(".//" + qn("w:hyperlink"))


def test_html_is_one_self_contained_page(post: tuple[Project, list[ProjectImage], Path]) -> None:
    name, data = build_document(*post, "html")
    page = data.decode("utf-8")
    assert name == "pie-charts-are-lame.html" and page.startswith("<!doctype html>")
    assert "<title>Pie Charts Are Lame</title>" in page and page.count("data:image/") == 2
    assert 'src="images/' not in page and 'alt="tall alt"' in page and "<table>" in page and "lost picture" not in page
