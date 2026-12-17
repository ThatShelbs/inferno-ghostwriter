"""Render the sample code, terminal and prompt cards for a visual review, with what the check says about each. Free.

    uv run python scripts/card_gallery.py                         # every sample, three schemes, at 16:9
    uv run python scripts/card_gallery.py --aspects 16:9 1:1 4:5  # other shapes too
    uv run python scripts/card_gallery.py --plain                 # plus the no-model cards ``from_block`` makes
    uv run python scripts/card_gallery.py --post my_post.md       # default cards for every block of a post of yours

Writes PNGs and ``contact.png`` to data/card-gallery/ (git-ignored).
"""

from __future__ import annotations

import argparse
import io
from pathlib import Path

from PIL import Image, ImageDraw

from inferno_ghostwriter.images import cards
from inferno_ghostwriter.images.codeblocks import code_blocks
from inferno_ghostwriter.images.memes.text import load_font
from inferno_ghostwriter.images.palettes import from_id

ROOT = Path(__file__).resolve().parents[2]
THUMB = 560


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--schemes", nargs="+", default=["inferno:white", "viridis:light_gray", "magma:near_black"])
    parser.add_argument("--aspects", nargs="+", default=["16:9"])
    parser.add_argument("--plain", action="store_true", help="also draw the cards from_block makes with no model call")
    parser.add_argument("--post", type=Path, help="a Markdown post: draw a default card for each of its code blocks")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "card-gallery")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    post = cards.SAMPLE_POST
    specs: dict[str, cards.CardSpec] = {}
    if args.post:
        post = args.post.read_text(encoding="utf-8")
        specs.update({f"block{i}": cards.from_block(b) for i, b in enumerate(code_blocks(post), start=1)})
    else:
        specs.update({name: cards.sample(name) for name in cards.SAMPLES})
        if args.plain:
            specs.update({f"plain_{i}": cards.from_block(b) for i, b in enumerate(code_blocks(post), start=1)})

    tiles: list[tuple[str, bytes]] = []
    for name, spec in specs.items():
        found = cards.problems(spec, post)
        print(f"{name} ({spec.card}): {'ok' if not found else '; '.join(found)}")
        for scheme_id in args.schemes:
            sch = from_id(scheme_id)
            assert sch is not None, scheme_id
            for aspect in args.aspects:
                layout = cards.layout_card(spec, sch, aspect, credit="@author · drawn by Claude")
                png, w, h = layout.png()
                label = f"{name}_{scheme_id.replace(':', '-')}_{aspect.replace(':', 'x')}"
                (args.out / f"{label}.png").write_bytes(png)
                print(f"  {label}: {w}x{h}, {layout.size}px text, callouts {layout.mode}, {layout.dropped} left out")
                tiles.append((label, png))
    _contact(tiles, args.out / "contact.png")
    print(f"Wrote {len(tiles)} cards to {args.out}")


def _contact(tiles: list[tuple[str, bytes]], path: Path) -> None:
    per_row = 3
    rows = (len(tiles) + per_row - 1) // per_row
    sheet = Image.new("RGB", (per_row * (THUMB + 20) + 20, rows * (THUMB + 60) + 20), "#f4f4f6")
    draw = ImageDraw.Draw(sheet)
    font = load_font("regular", 16)
    for k, (label, png) in enumerate(tiles):
        with Image.open(io.BytesIO(png)) as img:
            img.thumbnail((THUMB, THUMB))
            x, y = 20 + (k % per_row) * (THUMB + 20), 20 + (k // per_row) * (THUMB + 60)
            sheet.paste(img.convert("RGB"), (x, y))
            draw.text((x, y + img.height + 6), label, fill="#14101f", font=font)
    sheet.save(path)


if __name__ == "__main__":
    main()
