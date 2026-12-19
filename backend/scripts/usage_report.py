"""Count the model calls one post costs, per task, for free.

    uv run python scripts/usage_report.py              # the demo post, printed as a table
    uv run python scripts/usage_report.py --json out.json
    uv run python scripts/usage_report.py --with-chatgpt   # as if ChatGPT were signed in: what still reaches Claude
    uv run python scripts/usage_report.py --actions        # the calls each image card action makes (Redraw, Ideas, Edit...)

Runs the example persona's voice profile and post through ``demo.FakeLLM`` in a temporary data folder and
reports, for each task, the number of calls, how many characters of system prompt and prompt were sent, and
how many images were shown. Characters are a stand-in for input tokens (about four per token), so a change
that trims a prompt or drops a call shows up here before any real run. Real runs record the same breakdown per
provider in each job's ``usage.by_model``.

``cached kB`` is the part of the system prompt up to its last cache marker (read from the prompt cache after the
first call over the same prefix); ``fresh kB`` is everything else, paid in full on every call. The last line gives
the image calls' sequential depth: how many rounds of calls one after another the images of a post take (every
fake call takes a moment, so calls in flight together count as one round; approximate, an upper bound).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import tempfile
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from inferno_ghostwriter import example
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.llm.auth import ClaudeAuth
from inferno_ghostwriter.llm.router import RoutingLLM
from inferno_ghostwriter.llm.secondary import SecondaryCLI
from inferno_ghostwriter.secrets import MemorySecretStore
from inferno_ghostwriter.services import build_services

IMAGE_WORDS = ("image", "meme", "opening", "pitch", "judge", "diagram", "chart", "art", "restage", "sheet", "remix")
SETUP_WORDS = ("voice", "sample", "insight")


MADE: list[FakeLLM] = []


CODEX: list[FakeLLM] = []


class _StubCodex(SecondaryCLI):
    """A signed-in ChatGPT stand-in: answers with the demo's canned payloads and records what it was sent."""

    def __init__(self) -> None:
        super().__init__("codex", discover=False)
        self.fake = FakeLLM(showcase=True)
        self.fake.painter = True
        CODEX.append(self.fake)

    async def signed_in(self, *, fresh: bool = False) -> bool:
        return True

    async def complete(
        self, *, system: Any, prompt: str, schema: Any = None, images: Any = None, usage: Any = None, timeout: float = 240
    ) -> Any:
        if schema is None:
            return await self.fake.text(task="text", system=system, prompt=prompt, effort="medium", usage=usage)
        task = f"{schema.__name__}"
        return await self.fake.structured(
            task=task, system=system, prompt=prompt, schema=schema, effort="medium", usage=usage, images=images
        )

    async def paint(self, prompt: str, *, images: Any = None, usage: Any = None, timeout: float = 360) -> bytes:
        return await self.fake.paint(prompt, images=images, usage=usage)


# How long every recorded call takes, so calls in flight together overlap and sequential ones do not.
STEP = 0.02


class _Recorder(FakeLLM):
    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        MADE.append(self)

    async def _timed(self, call: Any) -> Any:
        start = time.perf_counter()
        await asyncio.sleep(STEP)
        result = await call()  # the fake records the call and answers without awaiting, so calls[-1] is this one
        self.calls[-1].update(start=start, end=time.perf_counter())
        return result

    async def structured(self, **kwargs: Any) -> Any:
        return await self._timed(lambda: super(_Recorder, self).structured(**kwargs))

    async def text(self, **kwargs: Any) -> Any:
        return await self._timed(lambda: super(_Recorder, self).text(**kwargs))


def _area(task: str) -> str:
    lowered = task.lower()
    if any(word in lowered for word in SETUP_WORDS):
        return "setup"
    return "images" if any(word in lowered for word in IMAGE_WORDS) else "text"


def _cached_chars(system: list[Any]) -> int:
    """Characters of the system prompt up to and including its last cache marker."""
    last = max((i for i, block in enumerate(system) if getattr(block, "cache", False)), default=-1)
    return sum(len(block.text) for block in system[: last + 1])


def depth(calls: list[dict[str, Any]]) -> int:
    """Rounds of calls one after another: a call is one round after the deepest call that ended before it started."""
    timed = sorted((c for c in calls if "start" in c), key=lambda c: c["start"])
    rounds: list[tuple[float, int]] = []
    deepest = 0
    for call in timed:
        level = 1 + max((d for end, d in rounds if end <= call["start"]), default=0)
        rounds.append((call["end"], level))
        deepest = max(deepest, level)
    return deepest


def tally(calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rows: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"calls": 0, "system_chars": 0, "prompt_chars": 0, "cached_chars": 0, "fresh_chars": 0, "images": 0}
    )
    for call in calls:
        row = rows[call["task"]]
        system = list(call.get("system") or [])
        total = sum(len(block.text) for block in system) + len(call.get("prompt") or "")
        row["calls"] += 1
        row["system_chars"] += sum(len(block.text) for block in system)
        row["prompt_chars"] += len(call.get("prompt") or "")
        row["cached_chars"] += _cached_chars(system)
        row["fresh_chars"] += total - _cached_chars(system)
        row["images"] += int(call.get("images") or 0)
    out = [{"task": task, "area": _area(task), **row} for task, row in rows.items()]
    return sorted(out, key=lambda r: (r["area"], -(r["system_chars"] + r["prompt_chars"])))


async def run(with_chatgpt: bool = False) -> list[dict[str, Any]]:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "seed").mkdir()
        settings = Settings(data_dir=root / "data", seed_samples_dir=root / "seed", frontend_dist=root / "dist", _env_file=None)  # type: ignore[call-arg]
        secrets = MemorySecretStore()
        auth = ClaudeAuth(secrets, env={"APPDATA": str(root / "appdata"), "ANTHROPIC_CONFIG_DIR": str(root / "ant")}, discover_ant=False)
        services = build_services(settings, secrets=secrets, llm=FakeLLM(), auth=auth, inline_jobs=True)
        original = example.FakeLLM
        codex = _StubCodex()

        def routed(*args: Any, **kwargs: Any) -> Any:
            claude = _Recorder(*args, **kwargs)
            return RoutingLLM(settings, api=claude, subscription=claude, secondary={"codex": codex})

        example.FakeLLM = routed if with_chatgpt else _Recorder  # type: ignore[assignment,misc]
        try:
            await example.seed_example(services, activate=True)
        finally:
            example.FakeLLM = original  # type: ignore[misc]
            services.engine.dispose()
        claude_rows = tally([call for fake in MADE for call in fake.calls])
        codex_rows = tally([call for fake in CODEX for call in fake.calls])
        image_calls = [call for fake in MADE for call in fake.calls if _area(call["task"]) == "images"]
    rows = [{"model": "claude", **r} for r in claude_rows] + [{"model": "chatgpt", **r} for r in codex_rows]
    return [*rows, {"model": "all", "area": "images", "task": "sequential depth", "depth": depth(image_calls)}]


def print_table(rows: list[dict[str, Any]]) -> None:
    print(
        f"{'model':<8} {'area':<7} {'task':<34} {'calls':>5} {'system kB':>10} {'prompt kB':>10} {'cached kB':>10} "
        f"{'fresh kB':>9} {'images':>6}"
    )
    totals: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    keys = ("calls", "system_chars", "prompt_chars", "cached_chars", "fresh_chars", "images")
    depths = [r for r in rows if "depth" in r]
    for r in rows:
        if "depth" in r:
            continue
        kb = [r[k] / 1000 for k in keys[1:5]]
        print(
            f"{r['model']:<8} {r['area']:<7} {r['task'][:34]:<34} {r['calls']:>5} {kb[0]:>10.1f} {kb[1]:>10.1f} {kb[2]:>10.1f} "
            f"{kb[3]:>9.1f} {r['images']:>6}"
        )
        t = totals[f"{r['model']:<8} {r['area']}"]
        for k, key in enumerate(keys):
            t[k] += r[key]
    print()
    for area, (calls, system, prompt, cached, fresh, images) in sorted(totals.items()):
        print(
            f"{area:<16} {'TOTAL':<34} {calls:>5} {system / 1000:>10.1f} {prompt / 1000:>10.1f} {cached / 1000:>10.1f} "
            f"{fresh / 1000:>9.1f} {images:>6}"
        )
    for r in depths:
        print(f"\nImage calls in a row (sequential depth, approximate): {r['depth']}")


def run_actions() -> list[dict[str, Any]]:
    """Every image card action once, on a fresh demo post, through the real API: the model calls each one makes."""
    from fastapi.testclient import TestClient

    from inferno_ghostwriter.demo import png_bytes
    from inferno_ghostwriter.main import create_app

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "seed").mkdir()
        settings = Settings(data_dir=root / "data", seed_samples_dir=root / "seed", frontend_dist=root / "dist", _env_file=None)  # type: ignore[call-arg]
        secrets = MemorySecretStore()
        auth = ClaudeAuth(secrets, env={"APPDATA": str(root / "appdata"), "ANTHROPIC_CONFIG_DIR": str(root / "ant")}, discover_ant=False)
        llm = FakeLLM()
        services = build_services(settings, secrets=secrets, llm=llm, auth=auth, inline_jobs=True)
        rows: list[dict[str, Any]] = []
        with TestClient(create_app(settings, services)) as client:
            pid = client.post("/api/personas", json={"name": "Report"}).json()["id"]
            client.post(f"/api/personas/{pid}/samples/import-sample-writing")
            client.post(f"/api/personas/{pid}/voice-profile")
            llm.calls.clear()
            created = client.post("/api/projects", json={"prompt": "Pie charts", "dials": {"revision_passes": 0}}).json()
            project_id = created["project"]["id"]
            rows.append({"action": "write the post (all images)", "tasks": [c["task"] for c in llm.calls], **_sizes(llm.calls)})

            def image(slot: str) -> dict[str, Any]:
                found = client.get(f"/api/projects/{project_id}").json()["images"]
                return next(i for i in found if i["slot_id"] == slot or i["kind"] == slot)

            def act(name: str, method: str, path: str, **kwargs: Any) -> None:
                llm.calls.clear()
                response = client.request(method, path, **kwargs)
                status = response.json().get("status", response.status_code) if response.status_code < 400 else response.status_code
                rows.append({"action": name, "tasks": [c["task"] for c in llm.calls], "status": status, **_sizes(llm.calls)})

            body = next(i for i in client.get(f"/api/projects/{project_id}").json()["images"] if i["kind"] == "diagram")
            slot = body["slot_id"]
            meme = image("meme")
            other = next(p for p in meme["room"]["pitches"] if not p["current"])
            body_other = next(p for p in body["room"]["pitches"] if not p["current"])
            act("Redraw (in-body)", "POST", f"/api/images/{body['id']}/redraw", json={})
            act("Redraw again (critique)", "POST", f"/api/images/{body['id']}/redraw", json={})
            act("Redraw options: pinned colors", "POST", f"/api/images/{body['id']}/redraw", json={"tweaks": {"palette": "viridis"}})
            act("Ideas: pick an idea (in-body)", "POST", f"/api/images/{body['id']}/redraw", json={"concept": body_other["index"]})
            act("Ideas: pick an idea (meme)", "POST", f"/api/images/{meme['id']}/redraw", json={"concept": other["index"]})
            act(
                "Ideas: adjust words, draw (meme)",
                "POST",
                f"/api/images/{meme['id']}/redraw",
                json={"concept": other["index"], "concept_edit": {"hook": "Sharper"}},
            )
            act("Ideas: draw next idea", "POST", f"/api/images/{body['id']}/redraw", json={"rethink": True})
            act("Ideas: pitch new ideas", "POST", f"/api/images/{body['id']}/redraw", json={"rethink": True, "pitch": True})
            act("Ideas: another format", "POST", f"/api/images/{body['id']}/redraw", json={"format": "illustration"})
            act("Edit", "POST", f"/api/images/{body['id']}/edit", json={"instruction": "Make the arrows orange"})
            # The opening image and the closing meme are where authors spend most of their actions (see LOOP.md).
            act("Redraw (opening image)", "POST", f"/api/images/{image('hero')['id']}/redraw", json={})
            act("Edit (opening image)", "POST", f"/api/images/{image('hero')['id']}/edit", json={"instruction": "Bolder colors"})
            act("Redraw (meme)", "POST", f"/api/images/{meme['id']}/redraw", json={})
            act("Edit (meme)", "POST", f"/api/images/{meme['id']}/edit", json={"instruction": "Make the cast look more smug"})
            act(
                "Ideas: pitch new ideas (opening)",
                "POST",
                f"/api/images/{image('hero')['id']}/redraw",
                json={"rethink": True, "pitch": True},
            )
            finalists = image("hero")["finalists"]
            if len(finalists) > 1:
                act("Finalist pick", "POST", f"/api/images/{image('hero')['id']}/pick", json={"index": 1})
            act("Words (meme)", "PUT", f"/api/images/{meme['id']}/words", json={"words": {"top": "Retyped"}})
            chart = next((i for i in client.get(f"/api/projects/{project_id}").json()["images"] if i["kind"] == "chart"), None)
            if chart is not None:
                spec = json.loads(client.get(f"/api/images/{chart['id']}/source").json()["text"])
                act(
                    "Source: apply an edited chart",
                    "PUT",
                    f"/api/images/{chart['id']}/source",
                    json={"text": json.dumps({**spec, "title": "Retitled"})},
                )
                act(
                    "Source: its own colors",
                    "PUT",
                    f"/api/images/{chart['id']}/source",
                    json={"palette": ["#0b3954", "#087e8b", "#bfd7ea"]},
                )
                act("Redraw with Freeform", "POST", f"/api/images/{chart['id']}/redraw", json={"freeform": True})
            act("Replace (upload)", "POST", f"/api/images/{body['id']}/upload", files={"file": ("mine.png", png_bytes(), "image/png")})
            act("Edit an upload", "POST", f"/api/images/{body['id']}/edit", json={"instruction": "Make it cleaner"})
            act("Redraw an upload", "POST", f"/api/images/{body['id']}/upload", files={"file": ("mine.png", png_bytes(), "image/png")})
            rows[-1]["action"] = "Replace again (upload)"
            act("Redraw an upload", "POST", f"/api/images/{body['id']}/redraw", json={})
            later = [i for i in client.get(f"/api/projects/{project_id}").json()["images"] if i["position"] > body["position"]]
            target = next((i for i in later if i["kind"] in ("chart", "diagram", "illustration")), None)
            if target is not None:
                act("Builds on (from the upload)", "POST", f"/api/images/{target['id']}/build-on", json={"slot_id": slot})
            versions = image(slot)["history"]
            act("Undo (restore a version)", "POST", f"/api/images/{body['id']}/revert", json={"index": max(0, len(versions) - 2)})
        services.engine.dispose()
    return rows


def _sizes(calls: list[dict[str, Any]]) -> dict[str, float]:
    """Kilobytes of prompt (fresh every call) and of system prompt (mostly read from the cache), and pictures sent."""

    def system_chars(call: dict[str, Any]) -> int:
        return sum(len(getattr(block, "text", "") or "") for block in call.get("system") or [])

    return {
        "prompt_kb": round(sum(len(str(c.get("prompt") or "")) for c in calls) / 1000, 1),
        "system_kb": round(sum(system_chars(c) for c in calls) / 1000, 1),
        "images": sum(int(c.get("images") or 0) for c in calls),
    }


def print_actions(rows: list[dict[str, Any]]) -> None:
    print(f"{'action':<34} {'calls':>5} {'prompt kB':>9} {'system kB':>9} {'imgs':>4}  tasks")
    for r in rows:
        counts: dict[str, int] = defaultdict(int)
        for task in r["tasks"]:
            counts[task] += 1
        tasks = ", ".join(f"{t} x{n}" if n > 1 else t for t, n in counts.items()) or "(no model call)"
        sizes = f"{r.get('prompt_kb', 0):>9} {r.get('system_kb', 0):>9} {r.get('images', 0):>4}"
        print(f"{r['action'][:34]:<34} {len(r['tasks']):>5} {sizes}  {tasks}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", type=Path, help="also write the rows to this file")
    parser.add_argument("--with-chatgpt", action="store_true", help="route as if ChatGPT (Codex) were signed in, painting on")
    parser.add_argument("--actions", action="store_true", help="the calls each image card action makes (Redraw, Ideas, Edit...)")
    args = parser.parse_args()
    if args.actions:
        actions = run_actions()
        print_actions(actions)
        if args.json:
            args.json.write_text(json.dumps(actions, indent=2), encoding="utf-8")
        return
    rows = asyncio.run(run(args.with_chatgpt))
    print_table(rows)
    if args.json:
        args.json.write_text(json.dumps(rows, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
