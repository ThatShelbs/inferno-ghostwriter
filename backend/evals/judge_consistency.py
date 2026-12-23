"""Is the picture judge consistent? The same opening-image sheets judged twice: in order, then reversed.

    uv run python evals/judge_consistency.py --demo                      # wiring check on the latest image-eval run (free)
    uv run python evals/judge_consistency.py --yes                       # the real judge: two vision calls per post (costs money)
    uv run python evals/judge_consistency.py --yes --from data/image-eval/20261219-171323

It reads an ``evals/image_quality.py`` run (the latest under ``data/image-eval/`` unless ``--from`` names one): for
each post, its opening image and finalists (pictures and labels). The judge (``judge.judge_sheet``, exactly as the
rooms call it) scores each sheet twice, once in the run's order and once reversed (``judge.shown_order`` pinned for
each pass, so the order is the only change), and the eval reports:

- **winner agreement**: how often both passes crown the same picture (a consistent judge: 100%),
- **mean score change** per picture between the two passes,
- **first-read wins**: how often the picture shown first wins (with three candidates, a judge with no position bias
  lands near a third over many posts).

The app shows candidates in a content-seeded order (loop 2 round 1), so position bias no longer always favours the
top pitch; this eval measures how much order still moves the verdict. Demo answers score every candidate alike, so
``--demo`` only checks the wiring. Writes ``judge-consistency.json`` next to the run.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any

from inferno_ghostwriter.config import Settings, get_settings
from inferno_ghostwriter.images import judge

ROOT = Path(__file__).resolve().parents[2]


def sheets(run: Path) -> list[tuple[str, list[str], list[bytes]]]:
    """Every post's opener sheet in a run: its title, the finalists' labels and their pictures, in the run's order."""
    results = json.loads((run / "results.json").read_text(encoding="utf-8"))
    out = []
    for k, row in enumerate(results):
        finalists = (row.get("opening") or {}).get("finalists") or []
        files = [run / f"{k}-opening.png", *(run / f"{k}-opening-finalist{f}.png" for f in range(1, len(finalists)))]
        if len(finalists) < 2 or not all(f.exists() for f in files):
            continue
        out.append((str(row.get("title") or f"post {k}"), [str(f.get("label") or "") for f in finalists], [f.read_bytes() for f in files]))
    return out


async def judge_in(llm: Any, settings: Settings, title: str, labels: list[str], pngs: list[bytes], order: list[int]) -> list[float] | None:
    """The judge's scores (in the run's order) when the sheet is shown in ``order``."""
    original = judge.shown_order
    judge.shown_order = lambda count, *keys: list(order)  # type: ignore[assignment]
    try:
        sheet = await judge.judge_sheet(
            llm, settings, context=f"The opening image (thumbnail) for the post '{title}'.", candidates=labels, pngs=pngs, feed=True
        )
    finally:
        judge.shown_order = original  # type: ignore[assignment]
    return list(sheet.scores) if sheet is not None else None


def best(scores: list[float]) -> int | None:
    """The winner, or None on a tie for first (a tie says nothing about position)."""
    top = max(scores)
    winners = [i for i, x in enumerate(scores) if x == top]
    return winners[0] if len(winners) == 1 else None


async def run(args: argparse.Namespace) -> int:
    if not args.demo and not args.yes:
        print("A real run asks the picture judge twice per post and costs money. Re-run with --yes (or --demo for free).")
        return 2
    runs = sorted((ROOT / "data" / "image-eval").glob("*")) if args.source is None else [args.source]
    run_dir = next((r for r in reversed(runs) if (r / "results.json").exists()), None)
    if run_dir is None:
        print("No image-eval run found: run evals/image_quality.py first (--demo is free).")
        return 2
    if args.demo:
        from inferno_ghostwriter.demo import FakeLLM

        settings = Settings(_env_file=None)  # type: ignore[call-arg]
        llm: Any = FakeLLM()
    else:
        from inferno_ghostwriter.services import build_services

        services = build_services(get_settings())
        settings, llm = services.settings, services.llm

    rows: list[dict[str, Any]] = []
    for title, labels, pngs in sheets(run_dir)[: args.posts]:
        forward = list(range(len(pngs)))
        a = await judge_in(llm, settings, title, labels, pngs, forward)
        b = await judge_in(llm, settings, title, labels, pngs, forward[::-1])
        if a is None or b is None:
            rows.append({"title": title, "judged": False})
            continue
        rows.append(
            {
                "title": title,
                "judged": True,
                "scores_in_order": [round(x, 2) for x in a],
                "scores_reversed": [round(x, 2) for x in b],
                "same_winner": best(a) is not None and best(a) == best(b),
                "first_read_won": [
                    w
                    for w in (best(a) == 0 if best(a) is not None else None, best(b) == len(pngs) - 1 if best(b) is not None else None)
                    if w is not None
                ],
                "mean_change": round(sum(abs(x - y) for x, y in zip(a, b, strict=True)) / len(a), 2),
            }
        )
    judged = [r for r in rows if r["judged"]]
    summary: dict[str, Any] = {"run": str(run_dir), "posts": len(rows), "judged": len(judged)}
    if judged:
        first_reads = [w for r in judged for w in r["first_read_won"]]
        # A tie for first in either pass says nothing about agreement.
        clear = [r for r in judged if best(r["scores_in_order"]) is not None and best(r["scores_reversed"]) is not None]
        summary |= {
            # Sheets with a tie for first say nothing about agreement or position, so they are counted apart.
            "ties_for_first": len(judged) - len(clear),
            "winner_agreement": round(sum(r["same_winner"] for r in clear) / len(clear), 3) if clear else None,
            "mean_score_change": round(sum(r["mean_change"] for r in judged) / len(judged), 2),
            "first_read_wins": round(sum(first_reads) / len(first_reads), 3) if first_reads else None,
            "candidates_per_sheet": round(sum(len(r["scores_in_order"]) for r in judged) / len(judged), 1),
        }
    (run_dir / "judge-consistency.json").write_text(json.dumps({"summary": summary, "posts": rows}, indent=1), encoding="utf-8")
    print(json.dumps(summary, indent=1))
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="Canned judge; checks the wiring for free.")
    parser.add_argument("--yes", action="store_true", help="Confirm a real (paid) run.")
    parser.add_argument("--from", dest="source", type=Path, default=None, help="An image-eval run folder (default: the latest).")
    parser.add_argument("--posts", type=int, default=8)
    sys.exit(asyncio.run(run(parser.parse_args())))


if __name__ == "__main__":
    main()
