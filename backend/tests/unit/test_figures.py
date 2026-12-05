"""The figure library: every figure renders, ids are unique and parse back, feet sit on the ground, colors apply."""

from __future__ import annotations

import io

import pytest
from lxml import etree
from PIL import Image

from inferno_ghostwriter.images import figures as fg
from inferno_ghostwriter.images.palettes import scheme
from inferno_ghostwriter.images.render import svg_to_png

ALL = [(s, p) for s in fg.STYLES for p in fg.POSES]


def _alone(sym: fg.SvgSymbol, width: int = 240) -> Image.Image:
    """The symbol placed on a transparent canvas exactly its viewBox in size."""
    x, _y, w, h = sym.view_box
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}"><defs>{sym.svg}</defs>{sym.use(-x, h, h)}</svg>'
    png, _, _ = svg_to_png(svg, width=width, background=None)
    return Image.open(io.BytesIO(png)).convert("RGBA")


@pytest.mark.parametrize(("style", "pose"), ALL)
def test_every_figure_renders_and_stands_on_the_ground(style: str, pose: str) -> None:
    sym = fg.figure(style, pose)
    assert sym.id == f"fig-{style}-{pose}"
    x, y, w, h = sym.view_box
    assert y + h == 0, "the viewBox bottom is the ground"
    assert x == -w / 2, "x = 0 is the centre line"
    img = _alone(sym)
    bbox = img.getchannel("A").point(lambda a: 255 if a > 10 else 0).getbbox()
    assert bbox is not None
    left, top, right, bottom = bbox
    # Something touches the ground line (feet, paws, a desk leg) and nothing is cut off at the edges.
    assert bottom >= img.height - 2
    assert top > 0 and left > 0 and right < img.width


@pytest.mark.parametrize("style", list(fg.STYLES))
def test_left_facing_mirrors(style: str) -> None:
    right = fg.figure(style, "pointing")
    left = fg.figure(style, "pointing", facing="left")
    assert left.id.endswith("-left")
    assert left.anchors["hand"] == (-right.anchors["hand"][0], right.anchors["hand"][1])
    assert right.anchors["hand"][0] > 0


def test_ids_are_unique_and_parse_back() -> None:
    ids = [fg.figure(s, p).id for s, p in ALL]
    variants = [
        fg.figure("line", p, expression=e, outfit=o, hair=h, facing=f, tag=t).id
        for p in ("standing", "nope")
        for e in (None, "crying", "smug")
        for o in (None, "plaid", "dress")
        for h in (None, "long")
        for f in ("right", "left")
        for t in (None, "b")
    ]
    assert len(set(ids)) == len(ids)
    assert len(set(variants)) == len(variants)
    for fid in ids + variants:
        assert fg.parse_id(fid).id == fid
    assert set(fg.CATALOG) == set(ids)


def test_parse_id_rejects_junk() -> None:
    for bad in ("fig-line", "fig-cyborg-standing", "fig-line-dance", "fig-bean-standing-plaid", "fig-line-standing-a-b", "rect-1"):
        with pytest.raises(ValueError):
            fg.parse_id(bad)


def test_recolor() -> None:
    red = fg.FigureColors(shirt="#e0383e", skin="#8d5a3b", accent="#123456")
    for style in fg.STYLES:
        svg = fg.figure(style, "flashlight", colors=red).svg
        assert "#e0383e" in svg
        assert "#123456" in svg
    assert "#8d5a3b" in fg.figure("line", "standing", colors=red).svg
    plaid = fg.figure("line", "looking_back", colors=red.with_(plaid="#0a0b0c"), outfit="plaid").svg
    assert "#0a0b0c" in plaid and "url(#fig-line-looking_back-plaid-plaid)" in plaid
    sch = scheme("viridis", "white")
    c = fg.FigureColors.from_scheme(sch, 2)
    assert c.shirt == sch.accent(2)
    assert c.skin in fg.SKIN_TONES


def test_defs_for_parses_and_renders_claude_svg() -> None:
    colors = {"fig-line-standing-plaid-messy": fg.FigureColors(shirt="#3f6fb0")}
    claude = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 400"><rect width="800" height="400" fill="#fff"/>'
        '<use href="#fig-line-standing-plaid-messy" x="100" y="100" width="290" height="298"/>'
        '<use href="#fig-line-standing-dress-long-left" x="400" y="100" width="290" height="298"/>'
        '<use href="#fig-ghost-laptop" x="0" y="0" width="90" height="80"/>'
        '<use href="#not-a-figure"/></svg>'
    )
    # A retired style (an older design's ghost) still parses and is drawn as a bean person.
    assert fg.ids_in(claude) == ["fig-line-standing-plaid-messy", "fig-line-standing-dress-long-left", "fig-ghost-laptop"]
    defs = fg.defs_for([*fg.ids_in(claude), "fig-ghost-laptop"], colors)
    root = etree.fromstring(defs.replace("<defs>", '<defs xmlns="http://www.w3.org/2000/svg">', 1).encode())
    symbols = root.findall("{http://www.w3.org/2000/svg}symbol")
    assert [s.get("id") for s in symbols] == fg.ids_in(claude)
    assert "#3f6fb0" in defs
    png, w, h = svg_to_png(fg.inject(claude), width=400)
    assert (w, h) == (400, 200) and png


def test_defs_keep_an_id_that_spells_out_the_default_expression() -> None:
    defs = fg.defs_for(["fig-line-nope-disgusted"])
    assert 'id="fig-line-nope-disgusted"' in defs


def test_catalog_text_lists_everything() -> None:
    text = fg.catalog_text()
    for name in [*fg.POSES, *fg.EXPRESSIONS, *fg.OUTFITS, *fg.HAIRS, *fg.STYLES, *fg.ACCESSORIES, *fg.PROPS, *fg.CROPS]:
        assert name in text
    assert "lens" in fg.CATALOG["fig-line-flashlight"]
    assert "ghost" not in text and "robot" not in text


def _pixels(sym: fg.SvgSymbol) -> bytes:
    return _alone(sym).tobytes()


def _top(sym: fg.SvgSymbol) -> int:
    """The first drawn row of the symbol on a canvas of its own viewBox."""
    bbox = _alone(sym).getchannel("A").point(lambda a: 255 if a > 10 else 0).getbbox()
    assert bbox is not None
    return bbox[1]


def test_the_poses_a_meme_needs_are_real_poses() -> None:
    for pose in ("sitting", "sitting_at_table", "floating", "reaching", "facepalm", "holding", "presenting", "arms_up"):
        assert pose in fg.POSES
    for style in fg.STYLES:
        standing = _pixels(fg.figure(style, "standing"))
        seen = {standing}
        for pose in ("sitting", "sitting_at_table", "floating", "reaching", "facepalm", "holding"):
            seen.add(_pixels(fg.figure(style, pose, expression="neutral")))
        assert len(seen) == 7, f"{style}: every new pose is its own drawing"
    # A seated person's head is clearly lower than a standing one's, and the table is where the pose says it is.
    assert _top(fg.figure("line", "sitting")) > _top(fg.figure("line", "standing")) + 15
    assert "table" in fg.figure("line", "sitting_at_table").anchors
    # The dog really sits up at a table: its head is higher than when it stands on four legs.
    assert _top(fg.figure("dog", "sitting_at_table")) < _top(fg.figure("dog", "standing"))


@pytest.mark.parametrize("expression", list(fg.EXPRESSIONS))
def test_every_expression_draws_on_every_style(expression: str) -> None:
    for style in fg.STYLES:
        sym = fg.figure(style, "standing", expression=expression, crop="bust")
        assert _alone(sym).getchannel("A").getbbox() is not None


def test_the_faces_a_meme_needs_are_all_different() -> None:
    faces = ("neutral", "blank_stare", "frozen_smile", "glare", "hopeful", "deadpan", "unbothered", "puzzled", "worried", "glad")
    drawn = {e: _pixels(fg.figure("line", "standing", expression=e, crop="bust")) for e in faces}
    assert len(set(drawn.values())) == len(faces)


EXTRAS = [(s, "accessory", a) for s in fg.STYLES for a in fg.ACCESSORIES] + [(s, "prop", p) for s in fg.STYLES for p in fg.PROPS]


@pytest.mark.parametrize(("style", "slot", "name"), EXTRAS)
def test_every_accessory_and_prop_is_drawn(style: str, slot: str, name: str) -> None:
    plain = fg.figure(style, "holding")
    extra = fg.figure(style, "holding", **{slot: name})
    assert extra.id == f"fig-{style}-holding-{name}"
    assert _pixels(extra) != _pixels(plain), f"{name} changes nothing on {style}"
    ref = fg.parse_id(extra.id)
    assert getattr(ref, slot) == name and ref.id == extra.id
    # Sitting and close-up figures wear and hold the same things.
    png, _, _ = svg_to_png(_scene(fg.figure(style, "sitting_at_table", crop="waist", **{slot: name})), width=200)
    assert png.startswith(b"\x89PNG")


def _scene(sym: fg.SvgSymbol) -> str:
    x, y, w, h = sym.view_box
    use = f'<use href="#{sym.id}" x="{x}" y="{y}" width="{w}" height="{h}"/>'
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x} {y} {w} {h}"><defs>{sym.svg}</defs>{use}</svg>'


@pytest.mark.parametrize("style", list(fg.STYLES))
def test_close_ups_frame_the_head_and_shoulders(style: str) -> None:
    full = fg.figure(style, "standing")
    bust = fg.figure(style, "standing", crop="bust")
    waist = fg.figure(style, "standing", crop="waist")
    assert bust.id.endswith("-bust") and waist.id.endswith("-waist")
    # Both framings start at the top of the figure (a standing dog's head is a little lower) and stop above the
    # ground; the bust is the tighter one.
    assert full.view_box[1] <= bust.view_box[1] == waist.view_box[1] <= full.view_box[1] + 6
    assert bust.height < waist.height < full.height
    for sym in (bust, waist):
        img = _alone(sym)
        alpha = img.getchannel("A").point(lambda a: 255 if a > 10 else 0)
        assert alpha.getbbox() is not None
        # The figure fills its frame down to the bottom edge: the rest of the body hangs below for the panel to clip.
        assert alpha.getbbox()[3] >= img.height - 2
    # Mirroring a close-up mirrors its frame too.
    left = fg.figure(style, "standing", crop="bust", facing="left")
    assert left.view_box[0] == -(bust.view_box[0] + bust.view_box[2])


def test_gaze_view_and_bare_change_the_drawing_and_parse_back() -> None:
    plain = fg.figure("line", "standing")
    front = fg.figure("line", "standing", gaze="front")
    turned = fg.figure("line", "standing", view="three_quarter")
    assert front.id == "fig-line-standing-front" and turned.id == "fig-line-standing-turned"
    assert len({_pixels(plain), _pixels(front), _pixels(turned)}) == 3
    # A bare figure brings no seat, table or ground shadow, so a scene can seat it on its own furniture.
    for style in fg.STYLES:
        seat = fg.figure(style, "sitting_at_table")
        bare = fg.figure(style, "sitting_at_table", bare=True)
        assert bare.id.endswith("-bare") and _pixels(seat) != _pixels(bare)
        assert "table" in bare.anchors
    full = fg.figure_id(
        "line", "holding", expression="glare", outfit="jacket", hair="bald", accessory="scarf", prop="mug", crop="waist", gaze="front",
        view="three_quarter", bare=True, facing="left", tag="b",
    )  # fmt: skip
    assert full == "fig-line-holding-glare-jacket-bald-scarf-mug-waist-front-turned-bare-left-b"
    ref = fg.parse_id(full)
    assert (ref.accessory, ref.prop, ref.crop, ref.gaze, ref.view, ref.bare) == ("scarf", "mug", "waist", "front", "three_quarter", True)
    assert ref.id == full and f'id="{full}"' in fg.defs_for([full])
    # A dog wears an outfit as a coat; a bean person has none, and nothing may be worn twice.
    assert fg.parse_id("fig-dog-sitting-hoodie-bowler").outfit == "hoodie"
    for bad in (
        "fig-bean-standing-hoodie",
        "fig-line-standing-bowler-crown",
        "fig-line-standing-mug-phone",
        "fig-line-standing-bust-waist",
    ):
        with pytest.raises(ValueError):
            fg.parse_id(bad)
    for wrong in ({"accessory": "cape"}, {"prop": "sword"}, {"crop": "feet"}, {"gaze": "up"}, {"view": "back"}):
        with pytest.raises(ValueError):
            fg.figure("line", "standing", **wrong)  # type: ignore[arg-type]
