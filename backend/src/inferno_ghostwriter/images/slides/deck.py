"""The same slide as an editable PowerPoint file (*Download PowerPoint* on the image card).

Built from the marks ``slides/render.py`` drew, so the file matches the picture: real shapes, connectors with
arrowheads and text boxes (named after the element ids, so the Selection Pane reads like the spec), text at the size
it was fitted to, the post's colors, and icons placed as pictures. One blank slide, nothing else: no title placeholder,
footer, slide number or notes. Fonts: the picture is set in Inter (bundled); the file names Aptos, which Office
substitutes when it is missing.
"""

from __future__ import annotations

import io

from inferno_ghostwriter.images.render import svg_to_png
from inferno_ghostwriter.images.slides.icons import icon_svg
from inferno_ghostwriter.images.slides.render import Laid, Mark

# 1600 canvas px = 13.333 in (PowerPoint's 16:9), so 1 px = 7620 EMU and a px of type is 0.6 pt.
EMU_PER_PX = 7620
PT_PER_PX = 0.6
FONT = "Aptos"
_ROLE_BOLD = {"headline": True, "number": True, "label": True, "body": False, "note": False}


def _rgb(color: str):  # type: ignore[no-untyped-def]
    from pptx.dml.color import RGBColor

    return RGBColor.from_string(color.lstrip("#")[:6].upper())


def _emu(px: float) -> int:
    return round(px * EMU_PER_PX)


def _arrowheads(line, start: bool, end: bool) -> None:  # type: ignore[no-untyped-def]
    from pptx.oxml.ns import qn

    ln = line._get_or_add_ln()
    for tag, wanted in (("a:headEnd", start), ("a:tailEnd", end)):
        if wanted:
            head = ln.makeelement(qn(tag), {"type": "triangle", "w": "lg", "len": "med"})
            ln.append(head)


def _text(frame, laid: Laid, mark: Mark) -> None:  # type: ignore[no-untyped-def]
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.util import Pt

    placed = laid.placed(mark)
    if placed is None:
        return
    frame.word_wrap = True
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = {"center": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}.get(mark.valign, MSO_ANCHOR.TOP)
    paragraph = frame.paragraphs[0]
    paragraph.alignment = {"center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}.get(mark.align, PP_ALIGN.LEFT)
    paragraph.line_spacing = placed.style.line_spacing * 0.9
    run = paragraph.add_run()
    run.text = " ".join(placed.fitted.lines)
    run.font.size = Pt(max(6, round(placed.fitted.size * PT_PER_PX, 1)))
    run.font.name = FONT
    run.font.bold = _ROLE_BOLD.get(mark.role, False)
    run.font.color.rgb = _rgb(placed.style.fill)


def slide_pptx(laid: Laid) -> bytes:
    """A one-slide .pptx of the laid-out slide."""
    from pptx import Presentation
    from pptx.enum.dml import MSO_LINE_DASH_STYLE
    from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
    from pptx.util import Emu

    laid.svg()  # fit the words first
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(_emu(laid.width)), Emu(_emu(laid.height))
    slide = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    background = slide.background.fill
    background.solid()
    background.fore_color.rgb = _rgb(laid.colors.bg)
    shapes = slide.shapes
    autoshape = {
        "rect": MSO_SHAPE.RECTANGLE,
        "rounded": MSO_SHAPE.ROUNDED_RECTANGLE,
        "pill": MSO_SHAPE.ROUNDED_RECTANGLE,
        "circle": MSO_SHAPE.OVAL,
        "ring": MSO_SHAPE.OVAL,
        "chevron": MSO_SHAPE.CHEVRON,
    }
    # A text mark that belongs to a shape goes into that shape's own text frame, as a person would type it.
    holders: dict[str, tuple[object, tuple[float, float, float, float]]] = {}
    for mark in laid.marks:
        x, y, w, h = mark.box
        if mark.kind in ("shape", "backdrop"):
            shape = shapes.add_shape(autoshape.get(mark.shape, MSO_SHAPE.RECTANGLE), _emu(x), _emu(y), _emu(w), _emu(h))
            shape.name = mark.element
            shape.shadow.inherit = False
            if mark.shape in ("rounded", "pill") and min(w, h) > 0:
                shape.adjustments[0] = min(0.5, mark.radius / min(w, h))
            if mark.shape == "chevron" and w > 0:
                shape.adjustments[0] = min(h * 0.42, w * 0.3) / max(1.0, h)
            if mark.fill:
                shape.fill.solid()
                shape.fill.fore_color.rgb = _rgb(mark.fill)
            else:
                shape.fill.background()
            if mark.stroke:
                shape.line.color.rgb = _rgb(mark.stroke)
                shape.line.width = _emu(mark.stroke_width)
            else:
                shape.line.fill.background()
            holders[mark.element] = (shape, mark.box)
        elif mark.kind == "line":
            x1, y1, x2, y2 = mark.points
            line = shapes.add_connector(MSO_CONNECTOR.STRAIGHT, _emu(x1), _emu(y1), _emu(x2), _emu(y2))
            line.name = mark.element
            line.line.color.rgb = _rgb(mark.stroke)
            line.line.width = _emu(mark.stroke_width)
            if mark.dashed:
                line.line.dash_style = MSO_LINE_DASH_STYLE.DASH
            _arrowheads(line.line, *mark.heads)
        elif mark.kind == "icon":
            png, _, _ = svg_to_png(icon_svg(mark.icon, mark.stroke, 256), width=256, background=None)
            picture = shapes.add_picture(io.BytesIO(png), _emu(x), _emu(y), _emu(w), _emu(h))
            picture.name = f"{mark.element} ({mark.icon})"
        elif mark.kind == "text":
            holder = holders.get(mark.element)
            element = next((e for e in laid.spec.elements if e.id == mark.element), None)
            if holder is not None and element is not None and element.type == "shape":
                shape, (bx, by, bw, bh) = holder
                frame = shape.text_frame  # type: ignore[attr-defined]
                _text(frame, laid, mark)
                # The shape's text inset is the gap code left around its words.
                frame.margin_left, frame.margin_top = _emu(x - bx), _emu(y - by)
                frame.margin_right, frame.margin_bottom = _emu(bx + bw - x - w), _emu(by + bh - y - h)
                continue
            box = shapes.add_textbox(_emu(x), _emu(y), _emu(w), _emu(h))
            box.name = f"{mark.element} text"
            _text(box.text_frame, laid, mark)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()
