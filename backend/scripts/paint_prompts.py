"""Show exactly what GPT is asked to paint, for free: every brief, the art-director request and the pictures attached.

    uv run python scripts/paint_prompts.py                    # the house briefs, without style sheets
    uv run python scripts/paint_prompts.py --refs ../examples # also attach the reference library's style sheets
    uv run python scripts/paint_prompts.py --only meme        # one room: opening, body or meme
    uv run python scripts/paint_prompts.py --only meme --format distracted   # one meme format

Runs the opening room (a visual metaphor, data art and a cheat sheet), an in-body illustration and icon, and every meme
format GPT can paint (the famous classics, the comics, the caption meme and the paint-only formats) against the demo
model with every painting share at 100%, so nothing is drawn and nothing costs money. Each meme is shown once: the
brief of its first candidate, which carries the format's whole scene from the scene bible (``images/memes/scenes.py``),
its internet name and, with ``--refs``, the original meme as a ``composition`` picture. Writes each brief, the request
Codex receives (``llm/secondary.paint_request``) and the attached pictures to data/paint-prompts/ with an index.html
(git-ignored). Use it to review prompt changes and to check the crop boxes of the character kit and the meme settings
(``images/paint_refs.py``, ``images/memes/settings.py``).
"""

from __future__ import annotations

import argparse
import asyncio
import html
import shutil
import sys
from pathlib import Path
from typing import Any

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import DRAFT, FakeLLM
from inferno_ghostwriter.images import raster
from inferno_ghostwriter.images.body import BodyContext, BodyRoom
from inferno_ghostwriter.images.memes import ArtDirection, MemeContext, MemeMaker
from inferno_ghostwriter.images.memes.formats import ALL_FORMATS, paint_name
from inferno_ghostwriter.images.memes.generate import PAINTED_FAMILIES
from inferno_ghostwriter.images.opening.room import OpeningContext, OpeningRoom
from inferno_ghostwriter.images.opening.styles import STYLES
from inferno_ghostwriter.llm.secondary import paint_request

ROOT = Path(__file__).resolve().parents[2]
TITLE = "Pie Charts Are Lame"
ROOMS = ("opening", "body", "meme")


def settings_for(refs: Path | None) -> Settings:
    settings = Settings(image_reference_dir=refs or ROOT / "no-reference-library")
    images = settings.secondary.images
    images.native_share = images.meme_share = images.art_share = images.cheat_share = 1.0
    images.style_refs = refs is not None
    return settings


def painter() -> FakeLLM:
    llm = FakeLLM()
    llm.painter = True
    return llm


async def opening(settings: Settings, style: str) -> None:
    llm = painter()
    ctx = OpeningContext(
        title=TITLE,
        markdown=DRAFT,
        voice_profile="",
        brief="Thumbnail",
        hook="Admit to hating pie charts.",
        humor=5,
        style=style,
        eligible=tuple(s.id for s in STYLES),
    )
    await OpeningRoom(llm, settings, MemeMaker(llm, settings)).make("", ctx, ArtDirection(visual_style=""))


async def body(settings: Settings, kind: str) -> None:
    llm = painter()
    ctx = BodyContext(
        kind=kind,
        slot_id="img1",
        title=TITLE,
        purpose="Show why readers compare lengths better than angles",
        brief="Someone squinting at a pie chart while a bar chart reads at a glance",
        visual_style="",
        brand="",
        image_guidance="",
        siblings="(none)",
        builds_on="",
        context=DRAFT[:2000],
        markdown=DRAFT,
    )
    room = BodyRoom(llm, settings)
    await room.run(await room.pitch(ctx, [], None), ctx, None)


async def meme(settings: Settings, fmt: str) -> None:
    llm = painter()
    post = MemeContext(title=TITLE, markdown=DRAFT, voice_profile="", brief="Closing laugh")
    await MemeMaker(llm, settings).make("", post, ArtDirection(visual_style=""), meme_format=fmt)


RUNS: dict[str, list[tuple[str, Any, str]]] = {
    "opening": [
        ("Opener: visual metaphor", opening, "editorial"),
        ("Opener: data art", opening, "data_art"),
        ("Opener: cheat sheet", opening, "cheat_sheet"),
    ],
    "body": [("In-body illustration", body, "illustration"), ("In-body icon", body, "icon")],
    # Every format GPT may paint whole: famous, comic and caption formats plus the paint-only ones.
    "meme": [
        (f"Meme: {paint_name(f)} (`{f.id}`{', paint-only' if f.paint_only else ''})", meme, f.id)
        for f in ALL_FORMATS
        if f.paint_only or f.family in PAINTED_FAMILIES
    ],
}


async def collect(settings: Settings, only: str | None, meme_format: str | None = None) -> list[tuple[str, dict[str, Any]]]:
    out: list[tuple[str, dict[str, Any]]] = []
    for room in ROOMS:
        if only and room != only:
            continue
        for label, run, arg in RUNS[room]:
            if room == "meme" and meme_format and arg != meme_format:
                continue
            log: list[dict[str, Any]] = []
            token = raster.paint_log.set(log)
            try:
                await run(settings, arg)
            finally:
                raster.paint_log.reset(token)
            if room == "meme":
                # One brief per format says it all: the other candidates differ only in the demo's canned joke.
                log = log[:1]
            out += [(f"{label} #{n}", entry) for n, entry in enumerate(log, 1)]
    return out


def write(out: Path, entries: list[tuple[str, dict[str, Any]]]) -> Path:
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    cards = []
    for k, (label, entry) in enumerate(entries):
        pictures = []
        for n, (png, (role, source)) in enumerate(zip(entry["pngs"], entry["attachments"], strict=True), 1):
            name = f"{k:02d}-{n}-{role}.png"
            (out / name).write_bytes(png)
            pictures.append(f'<figure><img src="{name}"><figcaption>{n}. {html.escape(role)}: {html.escape(source)}</figcaption></figure>')
        request = paint_request(entry["brief"])
        (out / f"{k:02d}-request.txt").write_text(request, encoding="utf-8")
        cards.append(
            f"<section><h2>{html.escape(label)}</h2><div class='pics'>{''.join(pictures) or '<p>No pictures attached.</p>'}</div>"
            f"<h3>Brief</h3><pre>{html.escape(entry['brief'])}</pre>"
            f"<details><summary>What Codex receives</summary><pre>{html.escape(request)}</pre></details></section>"
        )
    page = out / "index.html"
    page.write_text(
        "<!doctype html><meta charset='utf-8'><title>Paint prompts</title><style>"
        "body{font:14px system-ui;margin:24px;max-width:1100px}pre{white-space:pre-wrap;background:#f6f6f6;padding:12px}"
        ".pics{display:flex;gap:12px;flex-wrap:wrap}img{max-width:320px;border:1px solid #ccc}</style>"
        f"<h1>What GPT is asked to paint ({len(entries)} paintings)</h1>" + "".join(cards),
        encoding="utf-8",
    )
    return page


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--refs", type=Path, help="A reference library to attach style sheets from (e.g. ../examples).")
    parser.add_argument("--only", choices=ROOMS, help="Only this room.")
    parser.add_argument("--format", dest="meme_format", help="Only this meme format id (with or without --only meme).")
    parser.add_argument("--out", type=Path, default=ROOT / "backend" / "data" / "paint-prompts")
    args = parser.parse_args(argv)
    if args.refs is not None and not args.refs.is_dir():
        print(f"No reference library at {args.refs}", file=sys.stderr)
        return 1
    if args.meme_format and args.meme_format not in {arg for _, _, arg in RUNS["meme"]}:
        print(f"GPT does not paint a meme format called {args.meme_format!r}.", file=sys.stderr)
        return 1
    entries = asyncio.run(collect(settings_for(args.refs), args.only, args.meme_format))
    page = write(args.out, entries)
    for label, entry in entries:
        roles = ", ".join(role for role, _ in entry["attachments"]) or "none"
        print(f"{label}: {len(entry['brief'])} chars, attached: {roles}")
    print(f"Wrote {page}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
