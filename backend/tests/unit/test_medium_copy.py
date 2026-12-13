"""The Medium copy: title and subtitle land in Medium's own fields, and every picture is a marker line to paste over."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from inferno_ghostwriter.db import Project, ProjectImage
from inferno_ghostwriter.export.bundle import copy_html
from inferno_ghostwriter.export.paste import PASTE_MAX_WIDTH, paste_png, paste_steps

MARKDOWN = """# Pie Charts Are Lame

*A short roast of the office favourite, the circle.*

{{image:hero}}

Pie charts are everywhere.

## Why they fail

{{image:img1}}

Angles are hard.

### A footnote

{{image:img2}}

{{image:meme}}
"""


def _png(path: Path, size: tuple[int, int], colour: str = "purple") -> None:
    Image.new("RGB", size, colour).save(path, format="PNG")


def _images(tmp_path: Path) -> list[ProjectImage]:
    rows = []
    for position, (slot, kind, caption) in enumerate(
        [("hero", "hero", "The opener"), ("img1", "chart", "Slices"), ("img2", "diagram", ""), ("meme", "meme", "Ha")]
    ):
        name = f"{slot}.png" if slot != "img2" else None  # img2 has no picture yet
        if name:
            _png(tmp_path / name, (2000, 1000) if slot == "img1" else (800, 450))
        rows.append(
            ProjectImage(
                project_id=1,
                slot_id=slot,
                kind=kind,
                position=position,
                file_name=name,
                caption=caption,
                credit="Author: Test Writer",
                alt=f"{slot} alt",
                width=800,
                height=450,
                data_origin="illustrative" if kind == "chart" else "",
                provider="claude-svg",
                status="ready",
            )
        )
    return rows


def test_medium_copy_puts_subtitle_under_title_and_markers_for_pictures(tmp_path: Path) -> None:
    project = Project(id=1, persona_id=1, title="Pie Charts Are Lame", markdown=MARKDOWN)
    html = copy_html(project, _images(tmp_path), tmp_path, "medium")
    assert html.startswith("<h1>Pie Charts Are Lame</h1>\n<h4>A short roast of the office favourite, the circle.</h4>\n")
    # Sections are Medium's large heading, subsections its small one.
    assert "<h3>Why they fail</h3>" in html and "<h4>A footnote</h4>" in html and "<h2>" not in html
    # Pictures are marker lines (numbered among pictures that exist), never data URIs or orphaned captions.
    assert "data:image" not in html and "<figure" not in html and "<figcaption" not in html
    assert html.count("paste it here") == 3
    assert html.index("[Image 1 of 3") < html.index("[Image 2 of 3") < html.index("[Image 3 of 3")
    assert "Slices" not in html


def test_other_platforms_keep_embedded_pictures(tmp_path: Path) -> None:
    project = Project(id=1, persona_id=1, title="Pie Charts Are Lame", markdown=MARKDOWN)
    html = copy_html(project, _images(tmp_path), tmp_path, "substack")
    assert "data:image/png;base64," in html and "<figcaption>Slices. Illustrative data; Author: Test Writer</figcaption>" in html


def test_paste_steps_and_pngs(tmp_path: Path) -> None:
    project = Project(id=1, persona_id=1, title="Pie Charts Are Lame", markdown=MARKDOWN)
    images = _images(tmp_path)
    steps = paste_steps(project, images, tmp_path)
    assert [(s.slot_id, s.number, s.total) for s in steps] == [("hero", 1, 3), ("img1", 2, 3), ("meme", 3, 3)]
    assert steps[1].caption == "Slices. Illustrative data; Author: Test Writer"
    assert steps[1].marker == "[Image 2 of 3: paste it here]"
    big = paste_png(images, tmp_path, "medium", "img1")
    assert big is not None
    with Image.open(io.BytesIO(big)) as img:
        assert img.format == "PNG" and img.width == PASTE_MAX_WIDTH
    assert paste_png(images, tmp_path, "medium", "img2") is None
    assert paste_png(images, tmp_path, "medium", "nope") is None


def test_medium_pads_an_opener_that_must_stay_whole(tmp_path: Path) -> None:
    images = _images(tmp_path)
    images[0].provider = "gpt-image"  # a painting is never cropped
    png = paste_png(images, tmp_path, "medium", "hero")
    assert png is not None
    with Image.open(io.BytesIO(png)) as img:
        assert img.size == (1600, 640)
    plain = paste_png(images, tmp_path, "substack", "hero")
    assert plain is not None
    with Image.open(io.BytesIO(plain)) as img:
        assert img.size == (800, 450)
