"""Contact sheets of the figure library: every style in every pose, plus expressions, accessories, props, close-ups,
outfits and hair.

    uv run python scripts/figure_sheet.py                    # data/figure-sheet/*.png (free, no model calls)
    uv run python scripts/figure_sheet.py --ramp viridis --surface white --out some/dir
    uv run python scripts/figure_sheet.py --page extras      # one page: poses | expressions | extras

Every figure is placed through ``<use href="#fig-...">`` exactly as Claude's SVG will place it, on a ground line, so
the sheets also check the feet anchor. Review them by eye: each figure should look whole and appealing at full size
and at thumbnail size, and every accessory, prop and close-up should sit where it belongs on all three styles.
"""

from __future__ import annotations

import argparse
import html
from pathlib import Path

from inferno_ghostwriter.images.figures import (
    ACCESSORIES,
    CROPS,
    EXPRESSIONS,
    HAIRS,
    OUTFITS,
    POSES,
    PROPS,
    STYLES,
    FigureColors,
    SvgSymbol,
    figure,
)
from inferno_ghostwriter.images.palettes import RAMPS, SURFACES, Scheme, scheme
from inferno_ghostwriter.images.render import svg_to_png

ROOT = Path(__file__).resolve().parents[2]
CELL_W, CELL_H = 210, 270
WRAP = 10  # figures per line of a sheet, so a page stays readable

SCALE = {"bean": 1.7, "dog": 1.5}  # shown near the line figures' height
CROP_SCALE = {"bean": 3.4, "dog": 3.2, "line": 1.9}  # close-ups are shown larger: they are what a panel fills
PAGES = ("poses", "expressions", "extras")

Cell = tuple[SvgSymbol, str]
Row = tuple[str, list[Cell]]


def _colors(sch: Scheme, i: int) -> FigureColors:
    return FigureColors.from_scheme(sch, i, skin=i % 5, hair=i % 4)


def pose_rows(sch: Scheme) -> list[Row]:
    return [
        (f"{style}: poses", [(figure(style, p, colors=_colors(sch, i), tag=f"s{i}"), p) for i, p in enumerate(POSES)]) for style in STYLES
    ]


def expression_rows(sch: Scheme) -> list[Row]:
    rows: list[Row] = []
    for style in STYLES:
        cells = [(figure(style, "standing", colors=_colors(sch, i), expression=e, tag=f"e{i}"), e) for i, e in enumerate(EXPRESSIONS)]
        rows.append((f"{style}: expressions", cells))
    # Faces are read in close-up, so show them the way a meme panel does.
    busts = [
        (figure("line", "standing", colors=_colors(sch, i), expression=e, crop="bust", gaze="front", tag=f"b{i}"), e)
        for i, e in enumerate(EXPRESSIONS)
    ]
    rows.append(("line: expressions in close-up, looking at the camera", busts))
    return rows


def extra_rows(sch: Scheme) -> list[Row]:
    rows: list[Row] = []
    for style in STYLES:
        worn = [(figure(style, "standing", colors=_colors(sch, i), accessory=a, tag=f"a{i}"), a) for i, a in enumerate(ACCESSORIES)]
        rows.append((f"{style}: accessories", worn))
    for style in STYLES:
        cells: list[Cell] = []
        for i, p in enumerate(PROPS):
            cells.append((figure(style, "holding", colors=_colors(sch, i), prop=p, tag=f"p{i}"), f"holding {p}"))
            cells.append((figure(style, "sitting_at_table", colors=_colors(sch, i), prop=p, tag=f"t{i}"), f"at table, {p}"))
        rows.append((f"{style}: props", cells))
    for style in STYLES:
        cells = []
        for i, crop in enumerate(CROPS):
            cells.append((figure(style, "standing", colors=_colors(sch, i), crop=crop, tag=f"c{i}"), crop))
            cells.append(
                (
                    figure(style, "nervous", colors=_colors(sch, i + 2), crop=crop, gaze="front", facing="left", tag=f"d{i}"),
                    f"{crop}, front, left",
                )
            )
            cells.append(
                (
                    figure(style, "sitting_at_table", colors=_colors(sch, i + 3), crop=crop, accessory="bowler", tag=f"g{i}"),
                    f"{crop}, seated",
                )
            )
        rows.append((f"{style}: close-ups", cells))
    looks: list[Cell] = []
    memes = [
        ("plaid", "messy", FigureColors(shirt="#3f6fb0", plaid="#1b2a4a", pants="#33363f"), "plaid, messy"),
        ("dress", "long", FigureColors(shirt="#e0383e", hair="#5a3624"), "dress, long"),
        ("jacket", "short", FigureColors(shirt="#f26b1d", skin="#8d5a3b"), "jacket"),
        ("hoodie", "short", FigureColors(shirt="#7a4a2a"), "hoodie"),
        ("tee", "bald", FigureColors(shirt="#ffffff"), "tee, bald"),
        ("tee", "bun", FigureColors(shirt="#4a0c6b", hair="#c98b3c"), "tee, bun"),
    ]
    for i, (outfit, hair, c, label) in enumerate(memes):
        looks.append((figure("line", "standing", colors=c, outfit=outfit, hair=hair, tag=f"o{i}"), label))
    looks.append((figure("line", "looking_back", colors=memes[0][2], outfit="plaid", hair="messy", tag="db"), "distracted"))
    looks.append((figure("line", "nope", colors=memes[2][2], outfit="jacket", accessory="beard", tag="dn"), "drake nope"))
    looks.append((figure("line", "yep", colors=memes[2][2], outfit="jacket", accessory="beard", tag="dy"), "drake yep"))
    looks.append((figure("line", "nervous", colors=FigureColors(shirt="#3b5998"), hair="short", tag="bt"), "two buttons"))
    looks.append(
        (
            figure("line", "standing", colors=memes[3][2], outfit="hoodie", accessory="hood", expression="calm", facing="left", tag="iq"),
            "hooded, left",
        )
    )
    looks.append((figure("line", "standing", colors=memes[2][2], outfit="jacket", view="three_quarter", tag="tq"), "three-quarter"))
    looks.append((figure("line", "floating", colors=FigureColors(), accessory="space_suit", expression="shocked", tag="as"), "astronaut"))
    looks.append(
        (
            figure("dog", "sitting_at_table", colors=FigureColors(), accessory="bowler", prop="mug", expression="calm", tag="tf"),
            "this is fine",
        )
    )
    looks.append((figure("dog", "standing", colors=FigureColors(shirt="#3f6fb0"), outfit="plaid", tag="dc"), "dog, coat"))
    rows.append(("outfits, hair, views and meme looks", looks))
    assert all(h in HAIRS for _, h, _, _ in memes) and all(o in OUTFITS for o, *_ in memes)
    return rows


ROWS = {"poses": pose_rows, "expressions": expression_rows, "extras": extra_rows}


def _wrapped(rows: list[Row]) -> list[Row]:
    out: list[Row] = []
    for title, cells in rows:
        for start in range(0, len(cells), WRAP):
            out.append((title if start == 0 else "", cells[start : start + WRAP]))
    return out


def _scale(sym: SvgSymbol) -> float:
    style = sym.id.split("-")[1]
    if any(f"-{crop}" in sym.id for crop in CROPS):
        return CROP_SCALE[style]
    return SCALE.get(style, 1.0)


def sheet(sch: Scheme, page: str = "poses") -> bytes:
    rows = _wrapped(ROWS[page](sch))
    cols = max(len(cells) for _, cells in rows)
    head = 34
    width, height = CELL_W * cols, (CELL_H + head) * len(rows)
    defs: list[str] = []
    body: list[str] = []
    ink = sch.ink
    for r, (title, cells) in enumerate(rows):
        top = r * (CELL_H + head)
        body.append(f'<text x="12" y="{top + 24}" font-size="17" font-weight="700" fill="{ink}">{html.escape(title)}</text>')
        for c, (sym, label) in enumerate(cells):
            defs.append(sym.svg)
            cx = c * CELL_W + CELL_W / 2
            ground = top + head + CELL_H - 42
            body.append(f'<line x1="{cx - 80}" y1="{ground}" x2="{cx + 80}" y2="{ground}" stroke="{sch.line}" stroke-width="1.5"/>')
            scale = _scale(sym)
            use = sym.use(cx, ground, sym.height * scale)
            if any(f"-{crop}" in sym.id for crop in CROPS):
                # A close-up is framed the way a meme panel frames it: the rest of the body is clipped off.
                clip = f"clip-{r}-{c}"
                frame = f'x="{cx + sym.view_box[0] * scale}" y="{ground - sym.height * scale}" width="{sym.width * scale}"'
                defs.append(f'<clipPath id="{clip}"><rect {frame} height="{sym.height * scale}"/></clipPath>')
                use = f'<g clip-path="url(#{clip})">{use}</g>'
            body.append(use)
            body.append(
                f'<text x="{cx}" y="{ground + 26}" font-size="14" text-anchor="middle" fill="{sch.muted}">{html.escape(label)}</text>'
            )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f'<rect width="{width}" height="{height}" fill="{sch.bg}"/><defs>{"".join(defs)}</defs>{"".join(body)}</svg>'
    )
    return svg_to_png(svg, width=width, background=sch.bg)[0]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--ramp", default="inferno", choices=sorted(RAMPS))
    ap.add_argument("--surface", default="white", choices=sorted(SURFACES))
    ap.add_argument("--page", default="all", choices=("all", *PAGES))
    ap.add_argument("--out", type=Path, default=ROOT / "data" / "figure-sheet")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    sch = scheme(args.ramp, args.surface)
    for page in PAGES if args.page == "all" else (args.page,):
        path = args.out / f"figures-{page}-{args.ramp}-{args.surface}.png"
        path.write_bytes(sheet(sch, page))
        print(path)


if __name__ == "__main__":
    main()
