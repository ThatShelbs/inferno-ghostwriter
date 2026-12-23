"""How often the first picture is the one that ships, from your own history, for free.

    uv run python scripts/image_history.py                 # the app's database (Settings.db_path)
    uv run python scripts/image_history.py --db path/to/inferno_ghostwriter.db --recent 12
    uv run python scripts/image_history.py --since 2026-12-19     # only posts started on or after a date
    uv run python scripts/image_history.py --json out.json

Reads a **copy** of the database (made in a temporary folder, with its write-ahead log, so the running app is never
touched) and prints, with no model call and nothing sent anywhere:

- **Kept first**, per kind of image: the share of images whose picture on show is still the first draft. The headline
  number for "the right image on the first attempt". Over every post and over the most recent ``--recent`` posts.
- **By first maker**: the same, split by what made the first draft (a GPT painting, Claude SVG, a code diagram...).
- **Kept first, bulk aside**: the same, counting an image as kept when every later version of it came from a bulk run
  (``BULK_IMAGES`` or more images of the post changed within ``BULK_SECONDS``: *Redraw all*, Image studio). A bulk
  redraw says the author wanted the set redone, not that this picture missed; one post's *Redraw all* once made
  real-data charts look like the weakest kind (LOOP.md, loop 2 round 3).
- **Kept first, judged or not**: openers and memes split by whether the picture judge compared the
  first draft's candidates (a skipped review is recorded since loop 2 round 7: no model could see the pictures, or the
  judge did not answer). The free check of whether judging helps first attempts; it needs a few unjudged posts.
- **Judge agreement**: in rooms that kept finalists, how often the author ended on a runner-up the judge ranked lower.
- **Taste**: per persona, the opening styles and meme formats it keeps and passes over (``opening/taste.py``,
  ``memes/taste.py``), the same reading the rooms use.

A version is an author's action when it is not a runner-up or an earlier full-post draft; versions saved within 20
seconds of each other count as one action (finalists are saved together).
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import tempfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.images.memes import taste as meme_taste
from inferno_ghostwriter.images.opening import taste as opening_taste

# Versions of this many images of one post made within this many seconds of each other are one bulk run.
BULK_IMAGES = 3
BULK_SECONDS = 120

GROUPS = {"hero": "opening", "meme": "meme", "hands_on_viz": "chart (real data)", "chart": "chart"}


def group(kind: str) -> str:
    return GROUPS.get(kind, kind)


def _json(value: str | None, default: Any) -> Any:
    try:
        return json.loads(value) if value else default
    except ValueError:
        return default


def author_versions(history: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The versions an author made (or the first draft they replaced): runner-ups and earlier post drafts left out."""
    return [e for e in history if isinstance(e, dict) and not e.get("runner_up") and not e.get("earlier_draft")]


def actions(versions: list[dict[str, Any]]) -> int:
    """Versions clustered by time: a burst saved within 20 seconds is one action."""
    count, last = 0, None
    for stamp in sorted(str(e.get("created_at") or "") for e in versions):
        try:
            when = datetime.fromisoformat(stamp)
        except ValueError:
            count += 1
            continue
        if last is None or (when - last).total_seconds() > 20:
            count += 1
        last = when
    return count


def kept_first(history: list[dict[str, Any]], file_name: str | None) -> tuple[bool, dict[str, Any] | None]:
    """Whether the picture on show is the first draft, and that first draft (None when nothing replaced it)."""
    versions = author_versions(history)
    if not versions:
        return True, None
    first = next((e for e in versions if e.get("how") == "First draft"), versions[0])
    return first.get("file_name") == file_name, first


def _when(entry: dict[str, Any]) -> datetime | None:
    try:
        return datetime.fromisoformat(str(entry.get("created_at") or ""))
    except ValueError:
        return None


def bulk_times(images: list[list[dict[str, Any]]]) -> set[datetime]:
    """The times of later versions (not first drafts) that belong to a bulk run over one post's images."""
    stamped = [
        (n, when) for n, versions in enumerate(images) for e in versions if e.get("how") != "First draft" and (when := _when(e)) is not None
    ]
    bulk = set()
    for n, when in stamped:
        others = {m for m, other in stamped if m != n and abs((other - when).total_seconds()) <= BULK_SECONDS}
        if len(others) + 1 >= BULK_IMAGES:
            bulk.add(when)
    return bulk


def _style(spec: str | None) -> str:
    state = _json(spec, {})
    return str(state.get("style") or "") if isinstance(state, dict) and state.get("room") == "opening" else ""


def judging(kind: str, first: dict[str, Any] | None, spec: str | None) -> str:
    """Whether an opener's or meme's first draft had its candidates compared by the picture judge: "judged",
    "unjudged", or "" when its state does not say. In-body images are left out: they keep only their latest room
    record, so only the ones never replaced could be read, and those are kept first by definition (survivorship)."""
    if kind not in ("hero", "meme"):
        return ""
    state = _json((first or {}).get("spec") if first else spec, {})
    review = state.get("review") if isinstance(state, dict) else None
    if not isinstance(review, dict):
        return ""
    return "unjudged" if review.get("skipped") else "judged"


def _format(spec: str | None) -> str:
    state = _json(spec, {})
    return str(state.get("format") or "") if isinstance(state, dict) else ""


def report(db: Path, recent: int, since: str = "") -> dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="gw-history-") as tmp:
        copy = Path(tmp) / db.name
        for suffix in ("", "-wal", "-shm"):
            source = db.with_name(db.name + suffix)
            if source.exists():
                shutil.copy2(source, copy.with_name(copy.name + suffix))
        con = sqlite3.connect(copy)
        try:
            rows = con.execute(
                "select p.id, p.created_at, p.persona_id, i.kind, i.provider, i.history, i.file_name, i.finalists, i.spec "
                "from projectimage i join project p on p.id = i.project_id "
                "where p.variant is null and i.status = 'ready' order by p.created_at"
            ).fetchall()
        finally:
            con.close()

    if since:
        rows = [r for r in rows if str(r[1] or "")[:10] >= since]
    posts = list(dict.fromkeys(r[0] for r in rows))
    by_post: dict[int, list[list[dict[str, Any]]]] = defaultdict(list)
    for r in rows:
        by_post[r[0]].append(author_versions([e for e in _json(r[5], []) if isinstance(e, dict)]))
    bulk = {post: bulk_times(images) for post, images in by_post.items()}
    latest = set(posts[-recent:]) if recent > 0 else set(posts)
    kinds: dict[str, dict[str, list[int]]] = {
        "all": defaultdict(lambda: [0, 0, 0]),
        "recent": defaultdict(lambda: [0, 0, 0]),
        "bulk_aside": defaultdict(lambda: [0, 0]),
    }
    makers: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    judged: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    agreement: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    openers: dict[int, list[tuple[str, list[str]]]] = defaultdict(list)
    memes: dict[int, list[tuple[str, list[str]]]] = defaultdict(list)

    for post, _, persona, kind, provider, history_json, file_name, finalists_json, spec in rows:
        history = [e for e in _json(history_json, []) if isinstance(e, dict)]
        name = group(kind)
        kept, first = kept_first(history, file_name)
        n = actions(author_versions(history))
        # A first draft still on show is described by the room record on show.
        if seen := judging(kind, None if kept else first, spec):
            row = judged[f"{name} | {seen}"]
            row[0] += 1
            row[1] += kept
        later = [e for e in author_versions(history) if e is not first and e.get("how") != "First draft"]
        alone = [e for e in later if _when(e) not in bulk[post]]
        aside = kinds["bulk_aside"][name]
        aside[0] += 1
        aside[1] += kept or not alone
        scopes = ["all", "recent"] if post in latest else ["all"]
        for scope in scopes:
            row = kinds[scope][name]
            row[0] += 1
            row[1] += kept
            row[2] += n
        if post in latest:
            maker = makers[f"{name} | {(first or {}).get('provider') or provider}"]
            maker[0] += 1
            maker[1] += kept
        runner_ups = [e for e in history if e.get("runner_up")]
        if runner_ups or len(_json(finalists_json, [])) > 1:
            room = agreement[name]
            room[0] += 1
            room[1] += any(e.get("file_name") == file_name for e in runner_ups)
        if kind == "hero":
            final = "" if provider == "upload" else _style(spec)
            shown = [s for s in (_style(e.get("spec")) for e in history) if s]
            if final or shown:
                openers[persona].append((final, shown))
        elif kind == "meme":
            final = "" if provider == "upload" else _format(spec)
            shown = [f for f in (_format(e.get("spec")) for e in history) if f]
            if final or shown:
                memes[persona].append((final, shown))

    def table(data: dict[str, list[int]]) -> list[dict[str, Any]]:
        out = [
            {"kind": k, "images": v[0], "kept_first": v[1], "share": round(v[1] / v[0], 3) if v[0] else 0.0}
            | ({"actions_per_image": round(v[2] / v[0], 2)} if len(v) > 2 and v[0] else {})
            for k, v in data.items()
        ]
        return sorted(out, key=lambda r: -r["images"])

    tastes = {}
    for persona in sorted({*openers, *memes}):
        o, m = opening_taste.read(openers[persona]), meme_taste.read(memes[persona])
        tastes[str(persona)] = {
            "openers": len(openers[persona]),
            "opening_liked": list(o.liked),
            "opening_passed": list(o.passed),
            "memes": len(memes[persona]),
            "meme_liked": list(m.liked),
            "meme_passed": list(m.passed),
        }
    return {
        "images": len(rows),
        "posts": len(posts),
        "recent_posts": len(latest),
        "kept_first": table(kinds["all"]),
        "kept_first_recent": table(kinds["recent"]),
        "kept_first_bulk_aside": table(kinds["bulk_aside"]),
        "by_first_maker_recent": table(makers),
        "kept_first_by_judging": table(judged),
        "judge_agreement": [{"kind": k, "rooms_with_finalists": v[0], "ended_on_a_runner_up": v[1]} for k, v in sorted(agreement.items())],
        "taste": tastes,
    }


def _print_table(title: str, rows: list[dict[str, Any]]) -> None:
    print(f"\n{title}")
    for r in rows:
        extra = f"  actions/image {r['actions_per_image']:.2f}" if "actions_per_image" in r else ""
        print(f"  {r['kind']:<34} {r['images']:>4} images  kept first {r['kept_first']:>4} ({r['share']:.0%}){extra}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("--db", type=Path, default=None, help="the database file (default: the app's own)")
    parser.add_argument("--recent", type=int, default=12, help="how many latest posts count as recent (default 12)")
    parser.add_argument("--since", default="", help="only posts started on or after this date (YYYY-MM-DD)")
    parser.add_argument("--json", type=Path, default=None, help="also write the report as JSON here")
    args = parser.parse_args()
    db = args.db or Settings().db_path
    if not db.exists():
        raise SystemExit(f"No database at {db}")
    data = report(db, args.recent, args.since)
    print(f"{data['images']} ready images in {data['posts']} posts (recent = the last {data['recent_posts']})")
    _print_table("Kept first, every post", data["kept_first"])
    _print_table(f"Kept first, last {data['recent_posts']} posts", data["kept_first_recent"])
    _print_table("Kept first, every post, bulk redraws aside", data["kept_first_bulk_aside"])
    _print_table("By first maker, recent posts", data["by_first_maker_recent"])
    _print_table("Kept first, judged or not (first drafts the judge compared vs skipped)", data["kept_first_by_judging"])
    print("\nJudge agreement (rooms with finalists that ended on a runner-up the judge ranked lower)")
    for r in data["judge_agreement"]:
        print(f"  {r['kind']:<34} {r['ended_on_a_runner_up']:>3} of {r['rooms_with_finalists']}")
    print("\nTaste per persona (what the rooms will be told)")
    for persona, t in data["taste"].items():
        print(f"  persona {persona}: openers {t['openers']} keeps {t['opening_liked'] or '-'} passes {t['opening_passed'] or '-'}")
        print(f"  {'':<10} memes {t['memes']} keeps {t['meme_liked'] or '-'} passes {t['meme_passed'] or '-'}")
    if args.json:
        args.json.write_text(json.dumps(data, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
