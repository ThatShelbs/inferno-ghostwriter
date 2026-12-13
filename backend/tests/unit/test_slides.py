"""Images designed as one presentation slide: the spec, the drawing, the PowerPoint file and the slop check."""

from __future__ import annotations

import io
import json
import re
from typing import Any

import pytest
from PIL import Image
from pydantic import BaseModel

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images import slides
from inferno_ghostwriter.images.body import BodyRoom, as_slide, templates_line
from inferno_ghostwriter.images.palettes import scheme
from inferno_ghostwriter.images.slides.icons import ICONS, icon_svg
from inferno_ghostwriter.images.slides.samples import SAMPLES, sample
from inferno_ghostwriter.images.slides.spec import SlideSpec
from tests.unit.test_image_room import body_context

LIGHT, DARK = scheme("inferno", "white"), scheme("viridis", "near_black")


def spec(*elements: dict[str, Any], canvas: str = "16:9", **more: Any) -> SlideSpec:
    return SlideSpec.model_validate({"canvas": canvas, "elements": list(elements), **more})


def el(id_: str, type_: str = "text", x: float = 200, y: float = 200, w: float = 300, h: float = 60, **more: Any) -> dict[str, Any]:
    return {"id": id_, "type": type_, "x": x, "y": y, "w": w, "h": h, **more}


def check(s: SlideSpec, **kw: Any) -> list[str]:
    s, _ = slides.clean(s)
    return slides.problems(s, slides.layout(s, LIGHT), **kw)


# -- drawing ---------------------------------------------------------------------------------------------------------


@pytest.mark.parametrize("name", list(SAMPLES))
@pytest.mark.parametrize("canvas", ["", "1:1", "4:5", "3:2"])
def test_every_sample_is_clean_and_draws_at_its_canvas_size(name: str, canvas: str) -> None:
    s = sample(name, canvas)
    cleaned, removed = slides.clean(s)
    assert removed == []
    for sch in (LIGHT, DARK):
        laid = slides.layout(cleaned, sch)
        png, w, h = laid.png()
        assert (w, h) == slides.CANVASES[cleaned.canvas]
        assert Image.open(io.BytesIO(png)).size == (w, h)
    if not canvas:  # moved onto another canvas a sample may crowd an edge; as designed it is spotless
        kind = "icon" if name == "icons" else "chart" if name == "number" else "diagram"
        assert slides.problems(cleaned, slides.layout(cleaned, LIGHT), kind=kind) == []


def test_the_focus_is_the_strong_color_and_everything_else_is_quiet() -> None:
    laid = slides.layout(sample("number"), LIGHT)
    fills = {m.element: m.fill for m in laid.marks if m.kind == "shape" and m.element.startswith("b") and m.box[2] < 700}
    assert fills["b1"] != fills["b2"] == fills["b3"]  # the focus bar alone is in the strong color
    svg = laid.svg()
    assert "62%" in svg and "<text" in svg and "font-family" in svg
    # Bars share one scale: 23 is drawn about a third as long as 62.
    widths = {m.element: m.box[2] for m in laid.marks if m.kind == "shape" and m.box[2] < 700}
    assert abs(widths["b2"] / widths["b1"] - 23 / 62) < 0.02


def test_connectors_run_between_the_edges_of_the_boxes_they_join() -> None:
    laid = slides.layout(sample("flow"), LIGHT)
    lines = [m for m in laid.marks if m.kind == "line"]
    assert len(lines) == 3 and all(m.heads == (False, True) for m in lines)
    first = lines[0].points
    assert first[0] > 170 + 120 and first[2] < 520  # from the right edge of the first icon to the left of the second


def test_every_icon_draws_and_none_is_a_creature_or_a_brand() -> None:
    for name in ICONS:
        png, _, _ = slides.render_slide_png(spec(el("i", "icon", 100, 100, 200, 200, icon=name)), LIGHT)
        image = Image.open(io.BytesIO(png)).convert("L")
        assert image.getextrema()[0] < 200, f"{name} draws nothing"
        assert "<svg" in icon_svg(name, "#000000")
    banned = re.compile(r"\b(?:robot|ghost|cat|dog|mascot|logo|github|python|aws|snowflake)\b", re.IGNORECASE)
    assert not any(banned.search(f"{name} {meaning}") for name, (meaning, _) in ICONS.items())
    assert all(f"`{name}`" in slides.icon_menu() for name in ICONS)


# -- the PowerPoint file ----------------------------------------------------------------------------------------------


def test_the_pptx_is_one_clean_slide_built_from_the_same_marks() -> None:
    from pptx import Presentation

    s = sample("flow")
    data = slides.slide_pptx(slides.layout(s, LIGHT))
    deck = Presentation(io.BytesIO(data))
    assert len(deck.slides) == 1 and deck.slide_width == 1600 * 7620 and deck.slide_height == 900 * 7620
    shapes = list(deck.slides[0].shapes)
    names = [shape.name for shape in shapes]
    texts = " ".join(shape.text_frame.text for shape in shapes if shape.has_text_frame)
    for word in ("Validation takes longer than training", "Raw logs", "Shipped model", "approved"):
        assert word in texts
    # Icons as pictures, connectors with arrowheads, element ids as shape names; no placeholders, footer or number.
    assert sum(1 for shape in shapes if shape.shape_type == 13) == 4  # MSO_SHAPE_TYPE.PICTURE
    assert "b3" in names and any(n.startswith("i1") for n in names)
    assert any(b"tailEnd" in part for part in _parts(data))
    assert not any(shape.is_placeholder for shape in shapes)


def _parts(data: bytes) -> list[bytes]:
    import zipfile

    with zipfile.ZipFile(io.BytesIO(data)) as z:
        return [z.read(n) for n in z.namelist() if n.startswith("ppt/slides/slide")]


def test_text_in_the_pptx_is_set_at_the_size_it_was_fitted_to() -> None:
    from pptx import Presentation

    laid = slides.layout(sample("number"), DARK)
    deck = Presentation(io.BytesIO(slides.slide_pptx(laid)))
    big = next(s for s in deck.slides[0].shapes if s.has_text_frame and s.text_frame.text == "62%" and s.name.startswith("big"))
    fitted = next(laid.placed(m) for m in laid.marks if m.kind == "text" and m.element == "big")
    assert fitted is not None and big.text_frame.paragraphs[0].runs[0].font.size.pt == pytest.approx(fitted.fitted.size * 0.6, abs=0.1)


# -- the slop check ----------------------------------------------------------------------------------------------------


def test_code_removes_footers_page_numbers_bands_emoji_and_broken_parts() -> None:
    s = spec(
        el("a", "shape", 200, 300, 300, 200, text="Cache 🚀"),
        el("b", "icon", 700, 300, 150, 150, icon="database"),
        el("big", "text", 900, 300, 300, 150, text="42", role="number"),  # a number, not a page number
        el("pg", "text", 1480, 840, 60, 40, text="7"),
        el("src", "text", 200, 700, 600, 40, text="Source: internal analysis", role="note"),
        el("conf", "text", 200, 760, 600, 40, text="Confidential - internal use only", role="note"),
        el("bar", "shape", 0, 0, 1600, 70, shape="rect", fill="accent"),
        el("ghost", "icon", 1100, 300, 100, 100, icon="unicorn"),
        el("c", "connector", start="a", end="ghost"),
        el("off", "shape", 1500, 500, 400, 100),
    )
    cleaned, removed = slides.clean(s)
    ids = [e.id for e in cleaned.elements]
    assert ids == ["a", "b", "big", "off"]
    assert cleaned.elements[0].text == "Cache"
    off = cleaned.elements[-1]
    assert off.x + off.w <= 1600 and len(removed) == 7
    # An author's own edit keeps the words they asked for; only what cannot be drawn goes.
    kept, _ = slides.clean(s, strict=False)
    assert {"pg", "src", "conf", "bar"} <= {e.id for e in kept.elements} and "ghost" not in {e.id for e in kept.elements}


@pytest.mark.parametrize(
    ("elements", "expected"),
    [
        ([el(f"t{i}", y=60 + i * 90, w=600, text="one two three four five six") for i in range(9)], "words on the slide"),
        ([el("t", w=800, h=200, text="Ingest\n- clean\n- model\n- ship", role="body")], "bullet list"),
        ([el("t", w=900, h=80, text="Leverage seamless pipelines", role="headline")], "buzzword 'Leverage'"),
        ([el("t", w=900, h=80, text="Not just faster, but cheaper", role="body")], '"not just X, but Y"'),
        ([el("t", w=900, h=80, text="Faster. Cheaper. Better.", role="body")], "three-beat slogan"),
        ([el("t", w=900, h=80, text="Key takeaways", role="headline")], "topic label"),
        ([el("t", w=900, h=80, text="Data quality: the hidden engine", role="headline")], "colon title"),
        ([el("t", w=900, h=80, text="Ship it today!", role="body")], "exclamation"),
        ([el("t", w=900, h=80, text="Every Model Needs A Monitor", role="body")], "Title Case"),
        ([el("a", "shape", 200, 200, 400, 300), el("b", "shape", 450, 350, 400, 300)], "overlap"),
        ([el("t", x=10, y=10, w=300, h=60, text="Edge")], "too close to the edge"),
        ([el("t", w=120, h=30, text="A long label that cannot fit", role="body")], "had to shrink"),
        ([el("a", "shape", 100, 100, 1400, 700, fill="soft")], "cover"),
        (
            [el(f"c{i}", "shape", 100 + i * 360, 300, 320, 300, text="A card with six words inside") for i in range(4)],
            "identical cards",
        ),
        ([el(f"t{i}", x=100 + i * 360, w=320, text=f"Data {w}", focus=True) for i, w in enumerate("abc")], "Too many focus"),
        ([el(f"t{i}", x=100 + i * 360, w=320, text=f"x{i}") for i in range(4)], "Nothing is the focus"),
        ([el(f"t{i}", x=100 + (i % 3) * 460, y=150 + (i // 3) * 200, w=320, text=f"Better {c}") for i, c in enumerate("abcd")], "start"),
        ([el(f"i{i}", "icon", 100 + i * 200, 400, 120, 120, icon="star") for i in range(7)], "icons"),
    ],
)
def test_the_tells_of_a_generated_slide_are_named(elements: list[dict[str, Any]], expected: str) -> None:
    found = check(spec(*elements))
    assert any(expected in line for line in found), found


def test_a_word_the_author_uses_is_theirs_not_a_buzzword() -> None:
    s = spec(el("t", w=900, h=80, text="Leverage ratio by quarter", role="body"))
    assert any("buzzword" in line for line in check(s))
    assert not any("buzzword" in line for line in check(s, post="Our leverage ratio fell for the third quarter."))


def test_an_icon_image_has_a_tighter_word_budget() -> None:
    s = spec(*[el(f"t{i}", x=100 + (i % 3) * 480, y=150 + (i // 3) * 200, w=420, text="one two three four five") for i in range(4)])
    assert not any("words on the slide" in line for line in check(s))
    assert any("keep it to 18" in line for line in check(s, kind="icon"))


def test_hand_edits_are_checked_only_for_collisions() -> None:
    loud = spec(el("a", "shape", 200, 200, 400, 300, text="Unlock synergy!"), el("b", "shape", 450, 350, 400, 300))
    laid = slides.layout(loud, LIGHT)
    found = slides.problems(loud, laid, strict=False)
    assert len(found) == 1 and "overlap" in found[0]


# -- the room -----------------------------------------------------------------------------------------------------------


def test_which_ideas_are_designed_as_slides() -> None:
    assert as_slide("diagram", "") and as_slide("icon", "slide") and as_slide("chart", "slide")
    assert not as_slide("icon", "") and not as_slide("chart", "") and not as_slide("illustration", "slide")
    assert not as_slide("diagram", "pipeline") and not as_slide("diagram", "", builds_on="It extends img1")
    assert "`slide`" in templates_line(("diagram", "chart")) and "slide" not in templates_line(("screenshot",))


async def test_a_slide_idea_is_designed_once_and_drawn_by_code() -> None:
    llm = FakeLLM()
    room = BodyRoom(llm, Settings())
    idea = {"kind": "icon", "template": "slide", "concept": "Three checks before shipping", "reader_takeaway": "x"}
    drawn = await room.draw(idea, body_context(kind="icon"), "", None)
    assert drawn.provider == "claude-slide" and (drawn.width, drawn.height) == (1600, 600)
    assert llm.tasks() == ["slide design"]
    call = llm.calls[0]
    assert "Design the **icon** image" in call["prompt"] and "Built as: one presentation slide" in call["prompt"]
    assert "Footers, page or slide numbers" in call["system"][0].text or "footers, page or slide numbers" in call["system"][0].text
    assert json.loads(drawn.spec)["canvas"] == "banner"


async def test_a_chart_slide_says_where_its_numbers_come_from() -> None:
    room = BodyRoom(FakeLLM(), Settings())
    drawn = await room.draw({"kind": "chart", "template": "slide", "concept": "62% cleaning"}, body_context(kind="chart"), "", None)
    assert drawn.provider == "claude-slide" and drawn.data_origin == "illustrative"
    assert drawn.caption.endswith("(illustrative data)")


class Sloppy(FakeLLM):
    """Designs a slide full of tells first, then fixes it when the problems are quoted back."""

    async def structured(self, *, schema: type[BaseModel], prompt: str, **kw: Any) -> Any:
        result = await super().structured(schema=schema, prompt=prompt, **kw)
        if schema is slides.SlideDesign and "Repair this design" in prompt:
            return slides.SlideDesign.model_validate({"slide": sample("flow").model_dump(), "caption": "Steps"})
        if schema is slides.SlideDesign:
            bad = sample("flow").model_dump()
            bad["elements"].append(el("tag", x=120, y=740, w=900, h=60, text="Faster. Smarter. Better.", role="body"))
            return slides.SlideDesign.model_validate({"slide": bad, "caption": "Steps"})
        return result


async def test_a_sloppy_slide_gets_one_targeted_repair_with_the_problems_quoted() -> None:
    llm = Sloppy()
    room = BodyRoom(llm, Settings())
    drawn = await room.draw({"kind": "diagram", "template": "slide", "concept": "Four steps"}, body_context(), "", None)
    assert llm.tasks() == ["slide design", "slide design"]
    repair = llm.calls[1]["prompt"]
    assert "Repair this design" in repair and "three-beat slogan" in repair and '"tag"' in repair
    assert "Faster. Smarter" not in drawn.spec


async def test_an_edit_keeps_what_the_author_asked_for() -> None:
    llm = FakeLLM()
    room = BodyRoom(llm, Settings())
    original = sample("flow")
    original.elements.append(slides.SlideElement.model_validate(el("me", x=1200, y=780, w=280, h=40, text="by Ada", role="note")))
    drawn = await room.edit_slide(original.model_dump_json(), "Sign it with my name", LIGHT, None)
    assert llm.tasks() == ["slide edit"] and "Sign it with my name" in llm.calls[0]["prompt"]
    assert "by Ada" in drawn.spec  # no slop rule removes what the author asked for
