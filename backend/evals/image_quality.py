# ruff: noqa: E501
"""Image-quality eval: opening images, closing memes and in-body diagrams for a fixed set of posts, judged and timed.

    uv run python evals/image_quality.py --demo              # wiring check with canned responses (free)
    uv run python evals/image_quality.py --yes               # real Claude (costs money: about 8 posts x 2 images)
    uv run python evals/image_quality.py --yes --posts 3 --only meme
    uv run python evals/image_quality.py --yes --posts 4 --only body   # in-body diagrams only
    uv run python evals/image_quality.py --demo --only body --mix      # a whole post's in-body set: how varied is it?

Each post is the bundled sample content (the three sample posts) plus short briefs on the blog's core topics. For every
post the eval makes a fresh opening image, a fresh closing meme and one in-body diagram through the same rooms the app
uses, then writes:

- a contact sheet (``index.html``) with each opener and each meme (and their finalists),
- per image: the judge's pick and what it saw in each finalist, the pitch judge's spread, and seconds taken,
- ``results.json`` with the same numbers, so two runs (before and after a change) can be compared.

With ``--mix`` the body part draws one image per section (up to ``--slots``) the way a post does, each told the visual
mix's suggested shape and what its siblings are, and reports the set: the kinds of picture, distinct templates,
same-kind neighbours, the share painted, and the mean score. Compare two runs' ``results.json`` before and after a change.

Output goes to data/image-eval/<timestamp>/ (git-ignored).
"""

from __future__ import annotations

import argparse
import asyncio
import html
import itertools
import json
import re
import sys
import time
from datetime import datetime
from importlib import resources
from pathlib import Path
from typing import Any

from inferno_ghostwriter.config import Settings, get_settings
from inferno_ghostwriter.images import mix as visual_mix
from inferno_ghostwriter.images.body import BodyContext, BodyRoom
from inferno_ghostwriter.images.memes import ArtDirection, MemeContext, MemeMaker
from inferno_ghostwriter.images.memes.generate import load_state
from inferno_ghostwriter.images.opening.room import OpeningContext, OpeningRoom
from inferno_ghostwriter.images.opening.room import load_state as load_opening_state
from inferno_ghostwriter.images.opening.styles import STYLES
from inferno_ghostwriter.images.palettes import scheme as house_scheme

ROOT = Path(__file__).resolve().parents[2]

BRIEFS = [
    (
        "Your A/B test is lying because you peeked",
        "Peeking at running experiments inflates false positives; use sequential tests or fix the sample size.",
    ),
    ("The dashboard nobody opens", "Most dashboards die unread; build for one decision and one reader instead."),
    (
        "From notebook to production without tears",
        "The six things that break when a notebook becomes a service, and how to catch them early.",
    ),
    ("Agents need evals, not vibes", "Building an LLM agent? Write the eval before the prompt; here is a cheap harness."),
    (
        "Correlation is not causation, but it is a clue",
        "How to go from an observed correlation to a causal claim with DAGs and a natural experiment.",
    ),
    (
        "Snowflake costs are a data model problem",
        "Most warehouse bills come from a handful of bad joins and full scans; fix the model, not the warehouse.",
    ),
    ("Leading a data team through the AI hype", "How a data leader decides what to build, what to buy and what to ignore."),
    (
        "Why your chart needs one less color",
        "Every extra color is a question the reader has to answer; design for the one comparison that matters.",
    ),
]


def diagram_quality(provider: str, spec: str) -> dict[str, Any]:
    """What a code-drawn diagram filled in: template, item count, notes, highlight, takeaway, edge labels ({} otherwise)."""
    if provider != "claude-diagram":
        return {}
    try:
        data = json.loads(spec)
    except ValueError:
        return {}
    items = next(
        (
            data[k]
            for k in ("items", "options", "steps", "layers", "spokes", "quadrants", "events", "sets", "stages", "rows", "branches")
            if k in data
        ),
        [],
    )
    return {
        "template": data.get("template"),
        "items": len(items),
        "notes": sum(1 for item in items if isinstance(item, dict) and str(item.get("note") or "").strip()),
        "highlight": data.get("highlight", data.get("winner")) is not None,
        "takeaway": str(data.get("takeaway") or ""),
        "edge_labels": len([e for e in data.get("edge_labels") or [] if e]),
    }


def picture_kind(provider: str, spec: str) -> str:
    """What kind of picture a drawn body image is, as ``family[:variant]`` (the mix's vocabulary)."""
    family = {
        "claude-diagram": "diagram",
        "vega-lite": "chart",
        "python-chart": "chart",
        "claude-slide": "slide",
        "claude-card": "card",
        "gpt-image": "painted",
    }.get(provider, "illustration")
    try:
        data = json.loads(spec)
    except ValueError:
        return family
    if not isinstance(data, dict):
        return family
    variant = str(data.get("template") or data.get("layout") or (data.get("usermeta") or {}).get("recipe") or data.get("card") or "")
    if family == "chart" and provider == "python-chart":
        variant = "python"
    return f"{family}:{variant}" if variant else family


def sections(markdown: str, limit: int) -> list[str]:
    """The post's ``##`` sections (the whole post when it has none), at most ``limit``."""
    parts = [p.strip() for p in re.split(r"\n(?=## )", markdown) if p.strip().startswith("## ")]
    return (parts or [markdown])[:limit]


def mix_report(kinds: list[str], scores: list[float], painted: int) -> dict[str, Any]:
    families = [k.split(":")[0] for k in kinds]
    variants = [k for k in kinds if ":" in k]
    return {
        "kinds": kinds,
        "families": {f: families.count(f) for f in sorted(set(families))},
        "distinct_variants": len(set(variants)),
        "repeated_variants": len(variants) - len(set(variants)),
        "same_kind_neighbours": sum(1 for a, b in itertools.pairwise(families) if a == b),
        "painted_share": round(painted / len(kinds), 2) if kinds else 0,
        "mean_score": round(sum(scores) / len(scores), 2) if scores else 0,
    }


async def body_set(
    body: BodyRoom, title: str, brief: str, markdown: str, art: ArtDirection, slots: int, out: Path, k: int
) -> dict[str, Any]:
    """One post's in-body set, drawn the way the app draws it (a mix suggestion per slot, siblings told)."""
    parts = sections(markdown, slots)
    views = [visual_mix.SlotView(slot_id=f"img{i + 1}", kind="diagram") for i in range(len(parts))]
    planned = visual_mix.suggest(views, markdown=markdown, seed=title)
    kinds: list[str] = []
    scores: list[float] = []
    painted = 0
    started = time.monotonic()
    for i, text in enumerate(parts):
        slot = f"img{i + 1}"
        ctx = BodyContext(
            kind="diagram",
            slot_id=slot,
            title=title,
            purpose=f"Show the point of this section at a glance: {text.splitlines()[0].lstrip('# ')}",
            brief="A picture of the section's central idea",
            visual_style=art.visual_style,
            brand="",
            image_guidance="",
            siblings="\n".join(f"- {kind}" for kind in kinds) or "(none)",
            builds_on="",
            context=text[:3000],
            markdown=markdown,
            scheme=house_scheme("inferno", "white"),
            planned_shape=planned.get(slot, ""),
            sibling_shapes=tuple(kinds),
        )
        ideas = await body.pitch(ctx, [], None)
        drawn, _ = await body.run(ideas, ctx, None)
        (out / f"{k}-body{i + 1}.png").write_bytes(drawn.png)
        kinds.append(picture_kind(drawn.provider, drawn.spec))
        scores.append(float(drawn.score or 0))
        painted += drawn.provider == "gpt-image"
    return {"seconds": round(time.monotonic() - started, 1), "planned": planned, **mix_report(kinds, scores, painted)}


def posts(limit: int) -> list[tuple[str, str, str]]:
    """(title, brief, markdown): the bundled sample posts first, then the short briefs."""
    out = []
    package = resources.files("inferno_ghostwriter.sample_content")
    for name in ("peeking-at-your-ab-test.md", "dashboards-nobody-opens.md", "notebook-to-production.md"):
        text = package.joinpath(name).read_text(encoding="utf-8")
        title = next((line.lstrip("# ").strip() for line in text.splitlines() if line.startswith("# ")), name)
        out.append((title, "", text))
    for title, brief in BRIEFS[3:]:
        out.append((title, brief, f"# {title}\n\n{brief}\n"))
    return out[:limit]


async def run(args: argparse.Namespace) -> int:
    if not args.demo and not args.yes:
        print("A real run calls Claude for every image and costs money. Re-run with --yes (or --demo for a free wiring check).")
        return 2
    if args.demo:
        from inferno_ghostwriter.demo import FakeLLM

        settings = Settings(_env_file=None)  # type: ignore[call-arg]
        llm: Any = FakeLLM()
    else:
        from inferno_ghostwriter.services import build_services

        services = build_services(get_settings())
        settings, llm = services.settings, services.llm

    out = ROOT / "data" / "image-eval" / datetime.now().strftime("%Y%m%d-%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    memes = MemeMaker(llm, settings)
    body = BodyRoom(llm, settings)
    room = OpeningRoom(llm, settings, memes)
    art = ArtDirection(visual_style="clean, warm, modern editorial illustration")
    voice = resources.files("inferno_ghostwriter.sample_content").joinpath("voice_profile.md").read_text(encoding="utf-8")
    results: list[dict[str, Any]] = []
    eligible = tuple(s.id for s in STYLES if s.id != "meme")

    for k, (title, brief, markdown) in enumerate(posts(args.posts)):
        row: dict[str, Any] = {"title": title}
        if args.only in ("", "opening"):
            ctx = OpeningContext(
                title=title, markdown=markdown, voice_profile=voice, brief="", post_brief=brief, humor=5, eligible=eligible
            )
            started = time.monotonic()
            result = await room.make("", ctx, art)
            state = load_opening_state(result.spec) or {}
            (out / f"{k}-opening.png").write_bytes(result.png)
            for f, finalist in enumerate(result.finalists[1:], start=1):
                (out / f"{k}-opening-finalist{f}.png").write_bytes(finalist.png)
            review = state.get("review") or {}
            row["opening"] = {
                "seconds": round(time.monotonic() - started, 1),
                "style": state.get("style"),
                "engine": (state.get("art") or {}).get("engine", ""),
                "shape": (state.get("art") or {}).get("shape", ""),
                "scheme": state.get("scheme"),
                "judged": not review.get("skipped"),
                "why": review.get("why", ""),
                "finalists": [{"label": f.label, "score": f.score, "reads_as": f.reads_as} for f in result.finalists],
                "pitch_totals": [round(float((c.get("panel") or {}).get("total", 0)), 1) for c in state.get("concepts", [])],
            }
        if args.only in ("", "meme"):
            post = MemeContext(title=title, markdown=markdown, voice_profile=voice, brief="", humor=6)
            started = time.monotonic()
            meme = await memes.make("", post, art)
            state = load_state(meme.spec) or {}
            (out / f"{k}-meme.png").write_bytes(meme.png)
            review = state.get("review") or {}
            row["meme"] = {
                "seconds": round(time.monotonic() - started, 1),
                "format": state.get("format"),
                "scheme": state.get("scheme"),
                "judged": not review.get("skipped"),
                "why": review.get("why", ""),
                # How faithfully the best candidate reads as its original (the scene checklist); 0 = not scored.
                "fidelity": max(review.get("fidelity") or [0]),
                "finalists": [{"label": f.label, "score": f.score, "reads_as": f.reads_as} for f in meme.finalists],
                "alt": meme.alt,
            }
        if args.only in ("", "body") and args.mix:
            row["body_set"] = await body_set(body, title, brief, markdown, art, args.slots, out, k)
        elif args.only in ("", "body"):
            body_ctx = BodyContext(
                kind="diagram",
                slot_id="img1",
                title=title,
                purpose=brief or f"Show the core mechanism of '{title}' at a glance",
                brief="A diagram of the post's central process or structure",
                visual_style=art.visual_style,
                brand="",
                image_guidance="",
                siblings="(none)",
                builds_on="",
                context=markdown[:3000],
                markdown=markdown,
                scheme=house_scheme("inferno", "white"),
            )
            started = time.monotonic()
            ideas = await body.pitch(body_ctx, [], None)
            drawn, _ = await body.run(ideas, body_ctx, None)
            (out / f"{k}-body.png").write_bytes(drawn.png)
            row["body"] = {
                "seconds": round(time.monotonic() - started, 1),
                "provider": drawn.provider,
                "score": drawn.score,
                "reads_as": drawn.reads_as,
                "fill": diagram_quality(drawn.provider, drawn.spec),
                # Does the picture deliver the claim read from the post? 0 = not scored.
                "concept_fit": max((int(c.get("concept_fit") or 0) for c in ideas.get("concepts") or [] if isinstance(c, dict)), default=0),
                "finalists": [{"label": f.label, "score": f.score, "reads_as": f.reads_as} for f in drawn.finalists],
                "alt": drawn.alt,
            }
        results.append(row)
        print(json.dumps(row)[:300])

    (out / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    cards = []
    for k, row in enumerate(results):
        for i, kind in enumerate((row.get("body_set") or {}).get("kinds", []), start=1):
            cards.append(
                f'<figure><img src="{k}-body{i}.png"><figcaption><b>{html.escape(row["title"])}</b> (body {i}: {html.escape(kind)})</figcaption></figure>'
            )
        for part in ("opening", "meme", "body"):
            if part in row:
                info = row[part]
                facts = html.escape(json.dumps({key: info[key] for key in info if key not in ("alt",)}, indent=1))
                cards.append(
                    f'<figure><img src="{k}-{part}.png"><figcaption><b>{html.escape(row["title"])}</b> ({part})<pre>{facts}</pre></figcaption></figure>'
                )
    times = [row[p]["seconds"] for row in results for p in ("opening", "meme", "body") if p in row]
    times += [row["body_set"]["seconds"] / max(1, len(row["body_set"]["kinds"])) for row in results if "body_set" in row]
    sets = [row["body_set"] for row in results if "body_set" in row]
    if sets:
        totals = mix_report([kind for s in sets for kind in s["kinds"]], [], 0)
        print("Body sets:", json.dumps({key: totals[key] for key in ("families", "distinct_variants")}))
        print("Same-kind neighbours per post:", [s["same_kind_neighbours"] for s in sets], "mean scores:", [s["mean_score"] for s in sets])
    summary = f"{len(results)} posts, {len(times)} images, median {sorted(times)[len(times) // 2] if times else 0}s per image"
    (out / "index.html").write_text(
        "<!doctype html><meta charset=utf-8><title>Image eval</title><style>body{font:14px sans-serif;background:#f4f4f6}"
        "figure{display:inline-block;width:46%;margin:1%;vertical-align:top}img{width:100%;border:1px solid #ccc}"
        f"pre{{white-space:pre-wrap;font-size:11px}}</style><h1>Image eval</h1><p>{summary}</p>{''.join(cards)}",
        encoding="utf-8",
    )
    print(f"{summary}. Wrote {out / 'index.html'}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="Canned responses; checks the wiring for free.")
    parser.add_argument("--yes", action="store_true", help="Confirm a real (paid) run.")
    parser.add_argument("--posts", type=int, default=8)
    parser.add_argument("--only", choices=("", "opening", "meme", "body"), default="")
    parser.add_argument("--mix", action="store_true", help="Draw a whole post's in-body set and report how varied it is.")
    parser.add_argument("--slots", type=int, default=5, help="In-body images per post with --mix.")
    sys.exit(asyncio.run(run(parser.parse_args())))


if __name__ == "__main__":
    main()
