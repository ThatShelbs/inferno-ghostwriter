"""Compose a code-drawn meme (a joke chart or a fake artifact): code draws the layout, the marks and every word.
The SVG is rasterized by resvg, then text is fitted and drawn with Pillow. Memes with people in them are painted
instead (``generate.py``); nothing here draws a character."""

from __future__ import annotations

import io
from collections.abc import Callable
from dataclasses import dataclass, field

from PIL import Image, ImageDraw

from inferno_ghostwriter.images.base import ImageProviderError
from inferno_ghostwriter.images.memes import charts
from inferno_ghostwriter.images.memes.formats import Box, MemeFormat
from inferno_ghostwriter.images.memes.specs import MemeDatum, MemeText
from inferno_ghostwriter.images.memes.text import STYLES, Fitted, draw_fitted, fit_text
from inferno_ghostwriter.images.palettes import INK_DARK, SURFACES, Scheme, brand_scheme, contrast, house_ramp, scheme
from inferno_ghostwriter.images.render import SVG_NS, svg_to_png


@dataclass(frozen=True)
class Theme:
    """The colors the composer paints templates with (chat header, chart marks, alignment bands)."""

    dark: str  # headers, dark surfaces
    paper: str  # light chart and card backgrounds
    ink: str  # outlines
    accents: tuple[str, ...]  # six chart and avatar colors, most vivid first
    bands: tuple[str, str, str]  # three dark colors that carry white text


def theme_for(sch: Scheme) -> Theme:
    """The template colors in a scheme."""
    light = brand_scheme(sch.ramp, "white") if sch.ramp_id == "brand" else scheme(sch.ramp_id, "white")
    dark = sch.bg if sch.dark else mix(sch.ramp[1], "#000000", 0.15)
    paper = sch.bg if not sch.dark else SURFACES["paper"]
    bands = [c for c in reversed(sch.ramp) if contrast(c, "#ffffff") >= 4.5]
    if len(bands) >= 3:
        picked = (bands[0], bands[len(bands) // 2], bands[-1])
    else:
        deep = sorted(sch.ramp, key=lambda c: contrast(c, "#ffffff"))
        picked = (deep[-1], deep[-1], deep[-1]) if len(deep) < 3 else (deep[-3], deep[-2], deep[-1])
    return Theme(dark, paper, INK_DARK, light.accents, picked)


def scheme_for(palette: tuple[str, ...] = (), sch: Scheme | None = None) -> Scheme:
    """The scheme a meme is painted in: a brand palette (3+ colors that are not a house ramp) wins."""
    if len(palette) >= 3 and house_ramp(palette) is None:
        return brand_scheme(palette)
    return sch or scheme("inferno", "near_black")


def mix(a: str, b: str, t: float) -> str:
    """Blend hex color a toward b by t (0..1)."""
    ca, cb = (tuple(int(c[i : i + 2], 16) for i in (1, 3, 5)) for c in (a, b))
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(ca, cb, strict=True))


@dataclass
class Placed:
    """Text the template adds (headers, axis labels, legends), fitted like any slot."""

    box: Box
    text: str
    style: str
    align: str = "center"
    valign: str = "center"
    fill: str | None = None


@dataclass
class Scene:
    under: list[str] = field(default_factory=list)
    texts: list[Placed] = field(default_factory=list)
    boxes: dict[str, Box] = field(default_factory=dict)


# -- Scenes: what the template draws for each format ---------------------------------


def _joke_pie(fmt: MemeFormat, texts: dict[str, str], data: list[MemeDatum], colors: list[str], theme: Theme) -> Scene:
    slices = charts.pie_slices(data)
    scene = Scene(
        under=[
            '<rect x="20" y="150" width="1160" height="660" rx="12" fill="#ffffff" stroke="#d9cfe6" stroke-width="3"/>'
            + charts.pie_svg(slices, colors)
        ]
    )
    for (_, pct), (px, py) in zip(slices, charts.pie_label_points(slices), strict=True):
        if pct >= 5:
            scene.texts.append(Placed((round(px) - 70, round(py) - 28, 140, 56), f"{pct:.0f}%", "outline"))
    top = 480 - len(slices) * 80 // 2
    for i, (label, _) in enumerate(slices):
        y = top + i * 80
        color = colors[i % len(colors)]
        scene.under.append(
            f'<rect x="830" y="{y + 14}" width="40" height="40" rx="8" fill="{color}" stroke="{theme.ink}" stroke-width="2"/>'
        )
        scene.texts.append(Placed((886, y, 280, 68), label, "ui_bold", align="left"))
    return scene


def _by_size(values: list[float], colors: list[str]) -> list[str]:
    """Colors per entry so the biggest one (the punchline) gets the most vivid color, the next the second, and so on."""
    order = sorted(range(len(values)), key=lambda i: values[i], reverse=True)
    out = [""] * len(values)
    for rank, i in enumerate(order):
        out[i] = colors[rank % len(colors)]
    return out


def _flat_pie(fmt: MemeFormat, texts: dict[str, str], data: list[MemeDatum], colors: list[str], theme: Theme) -> Scene:
    """The online-chart-maker pie: title on top, flat pie on the left, a legend of squares on the right."""
    slices = charts.pie_slices(data)
    colors = _by_size([v for _, v in slices], colors)
    scene = Scene(under=[charts.flat_pie_svg(slices, colors, 400, 500, 300)])
    top = 500 - len(slices) * 74 // 2
    for i, (label, _) in enumerate(slices):
        y = top + i * 74
        scene.under.append(
            f'<rect x="760" y="{y + 18}" width="34" height="34" fill="{colors[i % len(colors)]}" stroke="#555555" stroke-width="2"/>'
        )
        scene.texts.append(Placed((810, y + 4, 360, 64), label, "ui", align="left", fill="#333333"))
    return scene


def _joke_bar(fmt: MemeFormat, texts: dict[str, str], data: list[MemeDatum], colors: list[str], theme: Theme) -> Scene:
    """A serious bar chart: light gridlines, labeled bars, values on top."""
    bars = charts.bar_values(data)
    colors = _by_size([v for _, v in bars], colors)
    left, right, base, top = 120, 1140, 740, 220
    peak = max(v for _, v in bars) or 1
    slot = (right - left) / len(bars)
    width = slot * 0.62
    grid = "".join(
        f'<line x1="{left}" y1="{base - (base - top) * k / 4:.0f}" x2="{right}" y2="{base - (base - top) * k / 4:.0f}" '
        f'stroke="#e4e4e4" stroke-width="2"/>'
        for k in range(1, 5)
    )
    scene = Scene(under=[grid + f'<line x1="{left}" y1="{base}" x2="{right}" y2="{base}" stroke="#555555" stroke-width="3"/>'])
    for i, (label, value) in enumerate(bars):
        h = (base - top) * value / peak
        x = left + i * slot + (slot - width) / 2
        scene.under.append(
            f'<rect x="{x:.0f}" y="{base - h:.0f}" width="{width:.0f}" height="{h:.0f}" rx="6" fill="{colors[i % len(colors)]}"/>'
        )
        scene.texts.append(Placed((round(x - 20), round(base - h - 48), round(width + 40), 42), f"{value:g}", "ui_bold", fill="#333333"))
        scene.texts.append(Placed((round(left + i * slot), base + 12, round(slot), 76), label, "ui", fill="#333333"))
    return scene


def _labeled_map(fmt: MemeFormat, texts: dict[str, str], data: list[MemeDatum], colors: list[str], theme: Theme) -> Scene:
    """An unnamed outline landmass with small labels scattered across it, like a hand-annotated map joke."""
    import math
    import zlib

    labels = [d.label.strip() for d in data if d.label.strip()][:8]
    if len(labels) < 3:
        raise ImageProviderError("The map needs 3-8 labels in `data`.")
    seed = zlib.crc32("|".join(labels).encode())
    path = charts.blob_path(seed, 640, 400, 470, 300)
    scene = Scene(under=[f'<path d="{path}" fill="#ffffff" stroke="#222222" stroke-width="5" stroke-linejoin="round"/>'])
    # Labels sit on a ring inside the coast, the last one in the middle.
    ring = labels[:-1]
    for i, label in enumerate(ring):
        t = 2 * math.pi * i / len(ring) - math.pi / 2
        x, y = 640 + 250 * math.cos(t), 400 + 150 * math.sin(t)
        scene.texts.append(Placed((round(x - 130), round(y - 24), 260, 48), label.upper(), "ui_bold", fill="#222222"))
    scene.texts.append(Placed((510, 376, 260, 48), labels[-1].upper(), "ui_bold", fill="#222222"))
    return scene


def _venn(fmt: MemeFormat, texts: dict[str, str], data: list[MemeDatum], colors: list[str], theme: Theme) -> Scene:
    three = bool(texts.get("c", "").strip())
    if three:
        circles = [(470, 450, colors[0]), (730, 450, colors[1]), (600, 660, colors[2])]
        radius, boxes = 270, {}
    else:
        circles = [(450, 560, colors[0]), (750, 560, colors[1])]
        radius = 310
        boxes = {"a": (170, 470, 280, 160), "b": (750, 470, 280, 160), "center": (520, 490, 160, 140)}
    svg = "".join(
        f'<circle cx="{cx}" cy="{cy}" r="{radius}" fill="{color}" fill-opacity="0.55" stroke="{theme.ink}" stroke-width="4"/>'
        for cx, cy, color in circles
    )
    return Scene(under=[svg], boxes=boxes)


def _chat(fmt: MemeFormat, texts: dict[str, str], data: list[MemeDatum], colors: list[str], theme: Theme) -> Scene:
    avatar = [theme.bands[0], theme.bands[1], theme.bands[2], theme.bands[0]]
    scene = Scene(under=[f'<rect width="1080" height="1080" fill="#ffffff"/><rect width="1080" height="120" fill="{theme.dark}"/>'])
    scene.texts.append(Placed((40, 30, 48, 60), "#", "light", fill=theme.accents[2]))
    for i in range(4):
        y = 150 + i * 225
        if i == 3:
            scene.under.append(f'<rect x="0" y="{y - 20}" width="1080" height="225" fill="{mix(theme.accents[2], "#ffffff", 0.82)}"/>')
        if i:
            scene.under.append(f'<line x1="40" y1="{y - 20}" x2="1040" y2="{y - 20}" stroke="#ece6f2" stroke-width="2"/>')
        scene.under.append(f'<rect x="40" y="{y}" width="84" height="84" rx="18" fill="{avatar[i]}"/>')
        name = texts.get(f"m{i + 1}_name", "").strip()
        initials = "".join(part[0] for part in name.split()[:2]).upper() or "?"
        scene.texts.append(Placed((52, y + 18, 60, 48), initials, "light"))
        scene.texts.append(Placed((700, y + 4, 200, 40), f"9:{41 + i * 3:02d} AM", "ui", align="left", fill="#8a8494"))
    return scene


def _terminal(fmt: MemeFormat, texts: dict[str, str], data: list[MemeDatum], colors: list[str], theme: Theme) -> Scene:
    scene = Scene(
        under=[
            f'<rect x="20" y="10" width="1160" height="780" rx="18" fill="{mix(theme.dark, "#000000", 0.3)}" '
            f'stroke="{mix(theme.dark, "#ffffff", 0.2)}" stroke-width="3"/>'
            f'<path d="M20,28 a18,18 0 0 1 18,-18 h1124 a18,18 0 0 1 18,18 v38 h-1160 z" fill="{mix(theme.dark, "#ffffff", 0.08)}"/>'
            '<circle cx="60" cy="38" r="11" fill="#ff5f57"/><circle cx="94" cy="38" r="11" fill="#febc2e"/>'
            '<circle cx="128" cy="38" r="11" fill="#28c840"/>'
        ]
    )
    for slot in ("cmd1", "cmd2", "cmd3"):
        spec = fmt.slot(slot)
        if spec and texts.get(slot, "").strip():
            _x, y, _w, h = spec.box
            scene.texts.append(Placed((60, y, 36, h), "$", "mono", fill="#ed6925"))
    return scene


def _nutrition(fmt: MemeFormat, texts: dict[str, str], data: list[MemeDatum], colors: list[str], theme: Theme) -> Scene:
    rules = [
        '<rect x="40" y="40" width="820" height="1120" fill="#ffffff" stroke="#000" stroke-width="5"/>',
        '<rect x="66" y="158" width="768" height="3" fill="#000"/>',
        '<rect x="66" y="292" width="768" height="20" fill="#000"/>',
        '<rect x="66" y="424" width="768" height="9" fill="#000"/>',
        '<rect x="66" y="476" width="768" height="2" fill="#000"/>',
        '<rect x="66" y="950" width="768" height="12" fill="#000"/>',
    ]
    rules += [f'<rect x="66" y="{480 + (i + 1) * 78 - 7}" width="768" height="2" fill="#000"/>' for i in range(5)]
    return Scene(
        under=["".join(rules)],
        texts=[
            Placed((66, 52, 768, 104), "Nutrition Facts", "title", align="left", fill="#000000"),
            Placed((66, 316, 480, 100), "Calories", "title", align="left", fill="#000000"),
            Placed((430, 438, 404, 32), "% Daily Value*", "ui_bold", align="right", fill="#000000"),
        ],
    )


_ALIGN = (
    ("Lawful Good", "Neutral Good", "Chaotic Good"),
    ("Lawful Neutral", "True Neutral", "Chaotic Neutral"),
    ("Lawful Evil", "Neutral Evil", "Chaotic Evil"),
)


def _alignment(fmt: MemeFormat, texts: dict[str, str], data: list[MemeDatum], colors: list[str], theme: Theme) -> Scene:
    scene = Scene()
    bands = theme.bands
    tints = tuple(mix(b, "#ffffff", 0.82) for b in bands)
    for r, row in enumerate(_ALIGN):
        for c, label in enumerate(row):
            x, y = 24 + c * 388, 130 + r * 352
            scene.under.append(
                f'<rect x="{x}" y="{y}" width="372" height="336" rx="16" fill="{tints[r]}"/>'
                f'<path d="M{x},{y + 16} a16,16 0 0 1 16,-16 h340 a16,16 0 0 1 16,16 v54 h-372 z" fill="{bands[r]}"/>'
            )
            scene.texts.append(Placed((x + 12, y + 8, 348, 56), label.upper(), "light"))
    return scene


SCENES: dict[str, Callable[[MemeFormat, dict[str, str], list[MemeDatum], list[str], Theme], Scene]] = {
    "joke_pie_3d": _joke_pie,
    "joke_pie": _flat_pie,
    "joke_bar": _joke_bar,
    "labeled_map": _labeled_map,
    "venn": _venn,
    "chat_thread": _chat,
    "terminal": _terminal,
    "nutrition_label": _nutrition,
    "alignment_chart": _alignment,
}


# -- Composition ---------------------------------------------------------------------


def compose(
    fmt: MemeFormat,
    texts: dict[str, MemeText],
    data: list[MemeDatum] | None = None,
    *,
    palette: tuple[str, ...] = (),
    sch: Scheme | None = None,
) -> tuple[bytes, int, int]:
    """Render one joke chart or artifact to PNG; raises ImageProviderError when it cannot be drawn.

    A brand ``palette`` (3+ hex colors) recolors the template; otherwise the scheme ``sch`` does (inferno when none)."""
    if fmt.paint_only:
        raise ImageProviderError(f"Code does not draw the {fmt.name!r} meme: it has people in it, so GPT paints it.")
    data = data or []
    sch = scheme_for(palette, sch)
    theme = theme_for(sch)
    colors = list(palette) if len(palette) >= 3 else list(theme.accents)
    words = {name: t.text.strip() for name, t in texts.items()}
    if fmt.id == "spurious_correlation":
        return charts.spurious_png(words, data, (colors[0], colors[1]) if len(palette) >= 3 else (theme.bands[0], theme.bands[1]))

    width, height = fmt.size
    scene = SCENES[fmt.id](fmt, words, data, colors, theme)
    background = {"#1b0c41": theme.dark, "#fffaf0": theme.paper, "#120a24": mix(theme.dark, "#000000", 0.45)}.get(
        fmt.background, fmt.background
    )
    measure = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    drawn: list[tuple[Fitted, Box, str, str, str, str | None]] = []

    # Parallel slots (rows, cells) share the largest size that fits all of them.
    cap: dict[str, int] = {}
    for group in fmt.groups:
        sizes = []
        for name in group:
            spec = fmt.slot(name)
            if spec and words.get(name):
                _, _, w, h = scene.boxes.get(name, spec.box)
                sizes.append(fit_text(measure, words[name], w, h, STYLES[spec.style]).size)
        if sizes:
            cap.update(dict.fromkeys(group, min(sizes)))

    for slot in fmt.slots:
        if text := words.get(slot.name, ""):
            box = scene.boxes.get(slot.name, slot.box)
            fitted = fit_text(measure, text, box[2], box[3], STYLES[slot.style], max_size=cap.get(slot.name))
            drawn.append((fitted, box, slot.style, slot.align, slot.valign, slot.fill))
    for placed in scene.texts:
        fitted = fit_text(measure, placed.text, placed.box[2], placed.box[3], STYLES[placed.style], min_size=10)
        drawn.append((fitted, placed.box, placed.style, placed.align, placed.valign, placed.fill))

    svg = (
        f'<svg xmlns="{SVG_NS}" width="{width}" height="{height}" viewBox="0 0 {width} {height}">'
        f'<rect width="{width}" height="{height}" fill="{background}"/>{"".join(scene.under)}</svg>'
    )
    png, _, _ = svg_to_png(svg, width=width, background=background)

    with Image.open(io.BytesIO(png)) as source:
        img = source.convert("RGB")
    draw = ImageDraw.Draw(img)
    for fitted, box, style_name, align, valign, fill in drawn:
        draw_fitted(draw, fitted, box, STYLES[style_name], align=align, valign=valign, fill=fill)
    out = io.BytesIO()
    img.save(out, format="PNG", optimize=True)
    return out.getvalue(), img.width, img.height
