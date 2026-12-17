"""Render the sample slides (and the icon set) for a visual review, with what the slop check says about each. Free.

    uv run python scripts/slide_gallery.py                    # every sample in two schemes, plus .pptx files
    uv run python scripts/slide_gallery.py --icons            # plus a sheet of every icon
    uv run python scripts/slide_gallery.py --layouts --canvases 16:9 1:1 4:5   # only the named layouts, on these canvases
    uv run python scripts/slide_gallery.py --schemes inferno:white magma:near_black
    uv run python scripts/slide_gallery.py --spec my_slide.json   # check and draw one slide spec of your own

Writes PNGs, one-slide .pptx files and ``contact.png`` to data/slide-gallery/ (git-ignored). Open a .pptx in
PowerPoint to see the editable version of the same slide.
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path

from PIL import Image, ImageDraw

from inferno_ghostwriter.images import slides
from inferno_ghostwriter.images.memes.text import load_font
from inferno_ghostwriter.images.palettes import from_id
from inferno_ghostwriter.images.slides.samples import LAYOUT_SAMPLES, SAMPLES, kind_of, layout_of, sample

ROOT = Path(__file__).resolve().parents[2]
THUMB = 640


def _icon_sheet() -> slides.SlideSpec:
    names = list(slides.ICONS)
    per_row = 8
    elements = []
    for k, name in enumerate(names):
        col, row = k % per_row, k // per_row
        x, y = 40 + col * 142, 40 + row * 142
        elements.append({"id": f"i{k}", "type": "icon", "x": x + 24, "y": y, "w": 72, "h": 72, "icon": name})
        label = {"id": f"t{k}", "type": "text", "x": x - 10, "y": y + 82, "w": 140, "h": 30, "text": name, "role": "note"}
        elements.append({**label, "align": "center"})
    # A sheet, not a slide: more elements than a slide may hold, so it skips the spec's limit.
    return slides.SlideSpec.model_construct(canvas="1:1", elements=[slides.SlideElement.model_validate(e) for e in elements])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--schemes", nargs="+", default=["inferno:white", "viridis:near_black"])
    parser.add_argument("--icons", action="store_true", help="also draw a sheet of every icon")
    parser.add_argument("--spec", type=Path, help="a slide spec (JSON) to check and draw instead of the samples")
    parser.add_argument("--layouts", action="store_true", help="only the named layouts' samples (slides/archetypes.py)")
    parser.add_argument("--canvases", nargs="+", default=["16:9", "1:1"], help="canvases each layout sample is placed on")
    parser.add_argument("--out", type=Path, default=ROOT / "data" / "slide-gallery")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)

    specs: dict[str, tuple[str, slides.SlideSpec]] = {}
    if args.spec:
        data = json.loads(args.spec.read_text(encoding="utf-8"))
        specs[args.spec.stem] = ("", slides.SlideSpec.model_validate(data.get("slide", data)))
    else:
        for name in SAMPLES:
            if name in LAYOUT_SAMPLES:
                for canvas in dict.fromkeys(args.canvases):
                    spec = sample(name, canvas)
                    if spec.canvas == canvas:  # a layout that does not take this canvas is shown on its own once
                        specs[f"{name}-{canvas.replace(':', 'x')}"] = (name, spec)
                specs.setdefault(f"{name}-{sample(name).canvas.replace(':', 'x')}", (name, sample(name)))
            elif not args.layouts:
                specs[name] = (name, sample(name))
    tiles: list[tuple[str, bytes]] = []
    for name, (source, spec) in specs.items():
        cleaned, removed = slides.clean(spec)
        for scheme_id in args.schemes:
            sch = from_id(scheme_id)
            laid = slides.layout(cleaned, sch)
            png, _, _ = laid.png()
            stem = f"{name}-{scheme_id.replace(':', '-')}"
            (args.out / f"{stem}.png").write_bytes(png)
            (args.out / f"{stem}.pptx").write_bytes(slides.slide_pptx(slides.layout(cleaned, sch)))
            tiles.append((stem, png))
        laid = slides.layout(cleaned, from_id(args.schemes[0]))
        found = slides.problems(cleaned, laid, kind=kind_of(source), archetype=layout_of(source))
        print(f"{name}: " + ("clean" if not found and not removed else ""))
        for line in removed:
            print(f"  removed by code: {line}")
        for line in found:
            print(f"  to fix: {line}")
    if args.icons:
        for scheme_id in args.schemes:
            png, _, _ = slides.render_slide_png(_icon_sheet(), from_id(scheme_id))
            stem = f"icons-sheet-{scheme_id.replace(':', '-')}"
            (args.out / f"{stem}.png").write_bytes(png)
            tiles.append((stem, png))

    cols = 2
    thumbs = []
    for label, png in tiles:
        img = Image.open(io.BytesIO(png)).convert("RGB")
        img = img.resize((THUMB, round(img.height * THUMB / img.width)))
        thumbs.append((label, img))
    row_h = max(img.height for _, img in thumbs) + 40
    sheet = Image.new("RGB", (cols * (THUMB + 20) + 20, ((len(thumbs) + cols - 1) // cols) * row_h + 20), "#f4f4f6")
    draw = ImageDraw.Draw(sheet)
    font = load_font("regular", 18)
    for k, (label, img) in enumerate(thumbs):
        x, y = 20 + (k % cols) * (THUMB + 20), 20 + (k // cols) * row_h
        sheet.paste(img, (x, y))
        draw.text((x, y + img.height + 6), label, fill="#333333", font=font)
    sheet.save(args.out / "contact.png")
    print(f"Wrote {len(tiles)} pictures and contact.png to {args.out}")


if __name__ == "__main__":
    main()
