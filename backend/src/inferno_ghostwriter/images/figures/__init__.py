"""A small library of polished, simple figures that Claude-authored SVG places with ``<use href="#fig-...">``.

Styles (bean, line, dog), the same poses each. Characters in post images are people or dogs, never ghosts,
robots or other creatures:

* ``bean``: flat rounded people with dot eyes, for editorial scenes and explainers.
* ``line``: clean line-art people with expressive faces, for meme re-creations (outfits and hair vary).
* ``dog``: a friendly four-legged cartoon dog.

Older designs may still reference retired styles (``LEGACY_STYLES``); they are read as the ``bean`` figure in the
same pose, so an old spec still draws.

A figure id reads ``fig-<style>-<pose>[-<expression>][-<outfit>][-<hair>][-<accessory>][-<prop>][-<crop>][-front]
[-turned][-bare][-left][-<tag>]``; :func:`figure` builds the symbol for one, :func:`defs_for` the ``<defs>`` for a set of ids
(what Claude's SVG references), :data:`CATALOG` describes every base id and :func:`catalog_text` is the block a
drawing prompt reads.

Every symbol's viewBox has its bottom edge on the ground under the feet and x = 0 on the figure's centre line, so a
figure placed with ``<use x y width height>`` (keeping the viewBox's aspect) stands on ``y + height``. A cropped
figure (``bust``, ``waist``) is the exception: its viewBox is that part of the figure, so its bottom edge is the chest
or the waist and the figure is a close-up to be clipped by its panel.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from inferno_ghostwriter.images.figures import bean, dog, line
from inferno_ghostwriter.images.figures.base import SKIN_TONES, FigureColors, Point, SvgSymbol, fmt
from inferno_ghostwriter.images.figures.extras import ACCESSORIES, PROPS
from inferno_ghostwriter.images.figures.faces import EXPRESSIONS
from inferno_ghostwriter.images.figures.poses import CROPS, POSES

__all__ = [
    "ACCESSORIES",
    "CATALOG",
    "CROPS",
    "EXPRESSIONS",
    "HAIRS",
    "OUTFITS",
    "POSES",
    "PROPS",
    "SKIN_TONES",
    "STYLES",
    "FigureColors",
    "FigureRef",
    "SvgSymbol",
    "catalog_text",
    "defs_for",
    "figure",
    "figure_id",
    "ids_in",
    "inject",
    "parse_id",
]

STYLES: dict[str, str] = {
    "bean": "flat rounded person, round head, two white dot eyes, no outline; body in `shirt`",
    "line": "line-art person with an expressive face, ink outlines, flat fills; for memes",
    "dog": "a friendly four-legged cartoon dog in natural fur, floppy ear, snout, collar in `shirt`; sits up for poses that need a paw",
}
# Retired styles an older design may still name, and the style that now draws them.
LEGACY_STYLES = {"ghost": "bean", "robot": "bean"}
OUTFITS = line.OUTFITS
HAIRS = line.HAIRS
GAZES = ("ahead", "front")
VIEWS = ("front", "three_quarter")
_VIEW_BOX = {"bean": bean.VIEW_BOX, "line": line.VIEW_BOX, "dog": dog.VIEW_BOX}
_CROP_BOX = {"bean": bean.crop_box, "line": line.crop_box, "dog": dog.crop_box}
_DRESSED = ("line", "dog")  # styles an outfit applies to (a dog wears it as a knitted coat)
_TAG = re.compile(r"^[a-z0-9]{1,16}$")
_RESERVED = {
    "left",
    "right",
    "front",
    "turned",
    "bare",
    *EXPRESSIONS,
    *OUTFITS,
    *HAIRS,
    *STYLES,
    *LEGACY_STYLES,
    *POSES,
    *ACCESSORIES,
    *PROPS,
    *CROPS,
}
_ID = re.compile(r"#(fig-[a-z0-9_-]+)")


@dataclass(frozen=True)
class FigureRef:
    """A parsed figure id."""

    style: str
    pose: str
    expression: str | None = None
    outfit: str | None = None
    hair: str | None = None
    facing: str = "right"
    tag: str | None = None
    accessory: str | None = None
    prop: str | None = None
    crop: str | None = None
    gaze: str = "ahead"
    view: str = "front"
    bare: bool = False

    @property
    def id(self) -> str:
        return figure_id(
            self.style,
            self.pose,
            expression=self.expression,
            outfit=self.outfit,
            hair=self.hair,
            facing=self.facing,
            tag=self.tag,
            accessory=self.accessory,
            prop=self.prop,
            crop=self.crop,
            gaze=self.gaze,
            view=self.view,
            bare=self.bare,
        )


def figure_id(
    style: str,
    pose: str,
    *,
    expression: str | None = None,
    outfit: str | None = None,
    hair: str | None = None,
    facing: str = "right",
    tag: str | None = None,
    accessory: str | None = None,
    prop: str | None = None,
    crop: str | None = None,
    gaze: str = "ahead",
    view: str = "front",
    bare: bool = False,
) -> str:
    parts = ["fig", style, pose]
    if expression and expression != POSES[pose].expression:
        parts.append(expression)
    if outfit and outfit != "tee":
        parts.append(outfit)
    if hair and hair != "short":
        parts.append(hair)
    if accessory:
        parts.append(accessory)
    if prop:
        parts.append(prop)
    if crop:
        parts.append(crop)
    if gaze == "front":
        parts.append("front")
    if view == "three_quarter":
        parts.append("turned")
    if bare:
        parts.append("bare")
    if facing == "left":
        parts.append("left")
    if tag:
        if not _TAG.match(tag) or tag in _RESERVED:
            raise ValueError(f"A figure tag is 1-16 lowercase letters or digits and not a reserved word: {tag!r}")
        parts.append(tag)
    return "-".join(parts)


def parse_id(fid: str) -> FigureRef:
    """Read a figure id; raises ``ValueError`` for anything that is not one. A retired style (``LEGACY_STYLES``)
    reads as the style that now draws it."""
    tokens = fid.split("-")
    style = LEGACY_STYLES.get(tokens[1], tokens[1]) if len(tokens) > 1 else ""
    if len(tokens) < 3 or tokens[0] != "fig" or style not in STYLES or tokens[2] not in POSES:
        raise ValueError(f"Not a figure id: {fid!r}")
    pose = tokens[2]
    ref: dict[str, str] = {}
    for tok in tokens[3:]:
        if tok == "left" and "facing" not in ref:
            ref["facing"] = "left"
        elif tok == "front" and "gaze" not in ref:
            ref["gaze"] = "front"
        elif tok == "bare" and "bare" not in ref:
            ref["bare"] = "bare"
        elif tok == "turned" and "view" not in ref:
            ref["view"] = "three_quarter"
        elif tok in EXPRESSIONS and "expression" not in ref:
            ref["expression"] = tok
        elif style in _DRESSED and tok in OUTFITS and "outfit" not in ref:
            ref["outfit"] = tok
        elif style == "line" and tok in HAIRS and "hair" not in ref:
            ref["hair"] = tok
        elif tok in ACCESSORIES and "accessory" not in ref:
            ref["accessory"] = tok
        elif tok in PROPS and "prop" not in ref:
            ref["prop"] = tok
        elif tok in CROPS and "crop" not in ref:
            ref["crop"] = tok
        elif _TAG.match(tok) and tok not in _RESERVED and "tag" not in ref:
            ref["tag"] = tok
        else:
            raise ValueError(f"Not a figure id: {fid!r} (unexpected {tok!r})")
    return FigureRef(
        style,
        pose,
        expression=ref.get("expression"),
        outfit=ref.get("outfit"),
        hair=ref.get("hair"),
        facing=ref.get("facing", "right"),
        tag=ref.get("tag"),
        accessory=ref.get("accessory"),
        prop=ref.get("prop"),
        crop=ref.get("crop"),
        gaze=ref.get("gaze", "ahead"),
        view=ref.get("view", "front"),
        bare="bare" in ref,
    )


def figure(
    style: str,
    pose: str,
    *,
    colors: FigureColors | None = None,
    expression: str | None = None,
    facing: str = "right",
    outfit: str | None = None,
    hair: str | None = None,
    tag: str | None = None,
    accessory: str | None = None,
    prop: str | None = None,
    crop: str | None = None,
    gaze: str = "ahead",
    view: str = "front",
    bare: bool = False,
) -> SvgSymbol:
    """The symbol for one figure. ``outfit`` (tee, plaid, dress, hoodie, jacket) and ``hair`` (short, long, messy,
    bun, bald) apply to the ``line`` style (a dog wears an outfit as a knitted coat); ``accessory`` is something worn
    (:data:`ACCESSORIES`) and ``prop`` something held in the front hand (:data:`PROPS`); ``crop`` (``bust``, ``waist``)
    frames a close-up: the symbol's viewBox is the head and shoulders, or the figure from the waist up, and the rest
    hangs below it for the panel to clip; ``gaze`` ``front`` looks at the camera; ``view`` ``three_quarter`` turns a
    line figure's body toward the side it faces; ``tag`` only makes the id unique (two differently colored figures
    in the same pose)."""
    if style not in STYLES:
        raise ValueError(f"Unknown figure style {style!r}")
    if pose not in POSES:
        raise ValueError(f"Unknown pose {pose!r}")
    if expression is not None and expression not in EXPRESSIONS:
        raise ValueError(f"Unknown expression {expression!r}")
    if outfit is not None and outfit not in OUTFITS:
        raise ValueError(f"Unknown outfit {outfit!r}")
    if hair is not None and hair not in HAIRS:
        raise ValueError(f"Unknown hair {hair!r}")
    if accessory is not None and accessory not in ACCESSORIES:
        raise ValueError(f"Unknown accessory {accessory!r}")
    if prop is not None and prop not in PROPS:
        raise ValueError(f"Unknown prop {prop!r}")
    if crop is not None and crop not in CROPS:
        raise ValueError(f"Unknown crop {crop!r}")
    if gaze not in GAZES or view not in VIEWS:
        raise ValueError(f"Unknown gaze or view {gaze!r} {view!r}")
    c = colors or FigureColors()
    info = POSES[pose]
    defaults = {"bean": bean.DEFAULTS, "dog": dog.DEFAULTS}.get(style, {})
    expr = expression or defaults.get(pose, info.expression)
    f_head = -1 if info.looks_back else 1
    sid = figure_id(
        style,
        pose,
        expression=expression,
        outfit=outfit if style in _DRESSED else None,
        hair=hair if style == "line" else None,
        facing=facing,
        tag=tag,
        accessory=accessory,
        prop=prop,
        crop=crop,
        gaze=gaze,
        view=view if style == "line" else "front",
        bare=bare,
    )
    if style == "line":
        body, anchors = line.draw(
            pose,
            c,
            expr,
            sid,
            outfit=outfit or "tee",
            hair=hair or "short",
            f_head=f_head,
            accessory=accessory,
            prop=prop,
            gaze=gaze,
            view=view,
            bare=bare,
        )
    elif style == "dog":
        coat = outfit if outfit not in (None, "tee") else None
        body, anchors = dog.draw(pose, c, expr, sid, f_head=f_head, accessory=accessory, prop=prop, coat=coat, bare=bare)
    else:
        body, anchors = bean.draw(pose, c, expr, sid, f_head=f_head, accessory=accessory, prop=prop, gaze=gaze, bare=bare)
    vb = _CROP_BOX[style](pose, crop) if crop else _VIEW_BOX[style]
    if facing == "left":
        body = f'<g transform="scale(-1 1)">{body}</g>'
        anchors = {k: (-x, y) for k, (x, y) in anchors.items()}
        vb = (-(vb[0] + vb[2]), vb[1], vb[2], vb[3])
    rounded: dict[str, Point] = {k: (round(x, 1), round(y, 1)) for k, (x, y) in anchors.items()}
    return SvgSymbol(sid, vb, body, rounded)


def defs_for(ids: Iterable[str], colors: FigureColors | Mapping[str, FigureColors] | None = None) -> str:
    """``<defs>`` holding a symbol for every figure id in ``ids`` (duplicates once). ``colors`` is one set for all,
    or a mapping from id to colors (ids it lacks get the defaults). Raises ``ValueError`` on an unknown id."""
    symbols: list[str] = []
    seen: set[str] = set()
    for fid in ids:
        if fid in seen:
            continue
        seen.add(fid)
        ref = parse_id(fid)
        c = colors.get(fid) if isinstance(colors, Mapping) else colors
        sym = figure(
            ref.style,
            ref.pose,
            colors=c,
            expression=ref.expression,
            facing=ref.facing,
            outfit=ref.outfit,
            hair=ref.hair,
            tag=ref.tag,
            accessory=ref.accessory,
            prop=ref.prop,
            crop=ref.crop,
            gaze=ref.gaze,
            view=ref.view,
            bare=ref.bare,
        )
        # The symbol keeps the id as written, so a reference that spells a default expression still resolves.
        symbols.append(sym.svg.replace(sym.id, fid))
    return f"<defs>{''.join(symbols)}</defs>"


def ids_in(svg: str) -> list[str]:
    """Figure ids an SVG references, in order of first use, keeping only valid ones."""
    out: list[str] = []
    for fid in _ID.findall(svg):
        if fid in out:
            continue
        try:
            parse_id(fid)
        except ValueError:
            continue
        out.append(fid)
    return out


def inject(svg: str, colors: FigureColors | Mapping[str, FigureColors] | None = None) -> str:
    """Claude's SVG with the ``<defs>`` for every figure it references inserted after the root tag."""
    ids = ids_in(svg)
    if not ids:
        return svg
    m = re.search(r"<svg\b[^>]*>", svg)
    if not m:
        return svg
    return svg[: m.end()] + defs_for(ids, colors) + svg[m.end() :]


def _describe(style: str, pose: str) -> str:
    sym = figure(style, pose)
    x, y, w, h = sym.view_box
    anchors = ", ".join(f"{k} ({fmt(ax)},{fmt(ay)})" for k, (ax, ay) in sym.anchors.items() if k not in ("top",))
    info = POSES[pose]
    return f"{STYLES[style].split(';')[0]}, {info.label}: {info.use}. viewBox {fmt(x)} {fmt(y)} {fmt(w)} {fmt(h)}; anchors {anchors}"


CATALOG: dict[str, str] = {f"fig-{style}-{pose}": _describe(style, pose) for style in STYLES for pose in POSES}


def catalog_text(styles: Iterable[str] = tuple(STYLES)) -> str:
    """The figure library as a drawing prompt reads it."""
    chosen = [s for s in styles if s in STYLES]
    lines = [
        'Figures: place ready-made figures with <use href="#ID" x y width height/>; never draw people or characters yourself.',
        "Ids: fig-<style>-<pose>[-<expression>][-<outfit>][-<hair>][-<accessory>][-<prop>][-<crop>][-front][-bare][-left][-<tag>]. "
        "Add -left to face left and -front to look at the viewer; a short tag (letters/digits) makes a second copy you can "
        "color differently.",
        "Each viewBox's bottom edge is the ground under the feet and x = 0 is the figure's centre: keep the aspect "
        "(height = width * vbH / vbW) and set y = ground - height. Anchors are points in viewBox units (a beam starts at `lens`).",
        f"Poses: {', '.join(POSES)}.",
        f"Expressions: {'; '.join(f'{k} ({v.label})' for k, v in EXPRESSIONS.items())}.",
        f"Accessories (one, worn): {'; '.join(f'{k} ({v})' for k, v in ACCESSORIES.items())}.",
        f"Props (one, in the front hand): {'; '.join(f'{k} ({v})' for k, v in PROPS.items())}.",
        "Close-ups: add -bust (head and shoulders) or -waist (waist up); the viewBox is then that part of the figure "
        f"({'; '.join(_crops(s) for s in chosen)}). Its bottom edge is the chest or the waist and the rest of the body "
        "hangs below it, so rest that edge on the bottom of the picture or panel, or clip the figure with a <clipPath>.",
        "A seated figure brings its own stool (and table); add -bare when the scene has its own furniture.",
    ]
    if "line" in chosen:
        lines.append(
            f"Line outfits: {', '.join(OUTFITS)} (tee default). Line hair: {', '.join(HAIRS)} (short default). "
            "Add -turned for a three-quarter view of a line figure."
        )
    for style in chosen:
        lines.append(f"Style {style}: {STYLES[style]}. viewBox {' '.join(fmt(v) for v in _VIEW_BOX[style])}.")
    return "\n".join(lines)


def _crops(style: str) -> str:
    return f"{style} bust {_box(_CROP_BOX[style]('standing', 'bust'))}, waist {_box(_CROP_BOX[style]('standing', 'waist'))}"


def _box(box: tuple[float, float, float, float]) -> str:
    return " ".join(fmt(v) for v in box)
