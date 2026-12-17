"""Render every chart recipe with its sample fill into a contact sheet for a visual review.

    uv run python scripts/chart_gallery.py                                   # every recipe in two schemes, free
    uv run python scripts/chart_gallery.py --aspects 16:9 1:1 4:5            # also other shapes
    uv run python scripts/chart_gallery.py --only waterfall waffle --schemes viridis:near_black

Writes one PNG per recipe, scheme and shape and ``contact.png`` to data/chart-gallery/ (git-ignored).
"""

from __future__ import annotations

import argparse
import io
import sys
from pathlib import Path

from PIL import Image, ImageDraw

from inferno_ghostwriter.images.aspect import ASPECTS
from inferno_ghostwriter.images.charts import RECIPES, build
from inferno_ghostwriter.images.charts.samples import sample
from inferno_ghostwriter.images.memes.text import load_font
from inferno_ghostwriter.images.palettes import from_id
from inferno_ghostwriter.images.render import vega_to_png

ROOT = Path(__file__).resolve().parents[2]
THUMB = 700
PAD = 28
LABEL = 44


def _thumb(png: bytes) -> Image.Image:
    with Image.open(io.BytesIO(png)) as img:
        img = img.convert("RGB")
    scale = THUMB / max(img.width, img.height * 16 / 9)
    return img.resize((round(img.width * scale), round(img.height * scale)), Image.Resampling.LANCZOS)


def contact_sheet(rows: list[tuple[str, list[Image.Image]]], columns: int) -> Image.Image:
    heights = [LABEL + max(i.height for i in imgs) + PAD for _, imgs in rows]
    sheet = Image.new("RGB", (PAD + columns * (THUMB + PAD), PAD + sum(heights)), "#ffffff")
    draw = ImageDraw.Draw(sheet)
    font = load_font("bold", 24)
    y = PAD
    for (title, imgs), h in zip(rows, heights, strict=True):
        draw.text((PAD, y + 6), title, font=font, fill="#14101f")
        for i, img in enumerate(imgs):
            sheet.paste(img, (PAD + i * (THUMB + PAD), y + LABEL))
        y += h
    return sheet


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--schemes", nargs="+", default=["inferno:white", "viridis:white"], help="ramp:surface ids")
    parser.add_argument("--aspects", nargs="+", default=["16:9"], choices=list(ASPECTS), help="canvas shapes")
    parser.add_argument("--only", nargs="*", default=[], help="recipe ids to render (default: all)")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "chart-gallery")
    args = parser.parse_args(argv)

    schemes = [s for s in (from_id(i) for i in args.schemes) if s is not None]
    if not schemes:
        print("No valid scheme ids; use ramp:surface, e.g. inferno:white.", file=sys.stderr)
        return 2
    args.out.mkdir(parents=True, exist_ok=True)
    rows: list[tuple[str, list[Image.Image]]] = []
    for recipe in RECIPES.values():
        if args.only and recipe.id not in args.only:
            continue
        fill = sample(recipe.id)
        for aspect in args.aspects:
            width, height = ASPECTS[aspect]
            imgs = []
            for sch in schemes:
                spec = build(fill, sch, width, height)
                png, w, h = vega_to_png(spec, scheme=sch, illustrative=fill.data_is_illustrative)
                name = f"{recipe.id}__{aspect.replace(':', 'x')}__{sch.id.replace(':', '_')}.png"
                (args.out / name).write_bytes(png)
                if (w, h) != (width, height):
                    print(f"  {name}: {w}x{h} (canvas {width}x{height})")
                imgs.append(_thumb(png))
            rows.append((f"{recipe.name} ({recipe.id}, {aspect})", imgs))
    sheet = contact_sheet(rows, max(len(schemes), 1))
    path = args.out / "contact.png"
    sheet.save(path, optimize=True)
    print(f"Wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
