"""Kept copies of the repositories posts are written from (``data/repos``): cloned once, reused by every part and figure.

A GitHub repository is cloned (guarded, no credentials: ``sources.github``) into ``data/repos/<key>/checkout`` and kept
until it is 30 days unused or the folder grows past its cap; it is cloned again when the branch moved. A local folder is
read where it is (never written to): only the pictures its notebooks drew are extracted, into ``data/repos/<key>/work``.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

from inferno_ghostwriter.repos.scan import Figure, RepoMap, scan
from inferno_ghostwriter.sources.folder import clean_path
from inferno_ghostwriter.sources.github import RepoCloner, parse_repo_url, remove_tree
from inferno_ghostwriter.sources.guard import within
from inferno_ghostwriter.sources.types import SourceError

# How long a checkout is trusted before the remote is asked whether the branch moved.
RECHECK_SECONDS = 15 * 60
UNUSED_DAYS = 30
CAP_BYTES = 1024 * 1024 * 1024
SCAN_VERSION = 1


@dataclass(frozen=True)
class RepoSnapshot:
    kind: Literal["github", "folder"]
    ref: str
    label: str
    # The repository's root on disk (the checkout or the author's folder) and the part of it the address points at.
    root: Path
    base: str
    work: Path
    sha: str
    key: str

    @property
    def top(self) -> Path:
        return self.root / self.base if self.base else self.root

    def figure_file(self, figure: Figure) -> Path | None:
        """Where a figure's picture is on disk (None when it is gone or would be outside the repository)."""
        if "#" in figure.id:
            path = self.work / figure.path
            return path if path.is_file() and within(self.work, path) else None
        path = self.top / figure.path
        return path if path.is_file() and within(self.top, path) and not path.is_symlink() else None


def normalize_ref(ref: str) -> tuple[Literal["github", "folder"], str]:
    """What the author pasted, as (kind, ref): a github.com address or a folder path. Raises ``SourceError``."""
    text = ref.strip().strip("\"'").strip()
    if not text:
        raise SourceError("Paste a GitHub address or a folder path.")
    if text.lower().startswith(("http://", "https://", "github.com/", "www.github.com/")):
        url = text if text.lower().startswith("http") else "https://" + text
        repo = parse_repo_url(url)
        tail = f"/tree/{repo.ref}/{repo.path}".rstrip("/") if repo.ref else ""
        return "github", f"https://github.com/{repo.owner}/{repo.name}{tail}"
    return "folder", str(clean_path(text))


def snapshot_key(kind: str, ref: str) -> str:
    return hashlib.sha1(f"{kind}:{ref}".encode()).hexdigest()[:16]


def _size(path: Path) -> int:
    total = 0
    for current, _dirs, files in os.walk(path):
        for name in files:
            try:
                total += (Path(current) / name).stat().st_size
            except OSError:
                continue
    return total


class RepoStore:
    """Opens (clones or finds) repositories and scans them; tests and demo mode pass ``NoRepoCloner``."""

    def __init__(self, root: Path, cloner: RepoCloner) -> None:
        self.root = root
        self.cloner = cloner
        self._locks: dict[str, asyncio.Lock] = {}

    # -- the index ---------------------------------------------------------------------------------------------------------

    def _index_path(self) -> Path:
        return self.root / "index.json"

    def _index(self) -> dict[str, dict[str, Any]]:
        try:
            data = json.loads(self._index_path().read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_index(self, index: dict[str, dict[str, Any]]) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self._index_path().with_suffix(".tmp")
        tmp.write_text(json.dumps(index, indent=1), encoding="utf-8")
        tmp.replace(self._index_path())

    def _snapshot(self, key: str, entry: dict[str, Any]) -> RepoSnapshot:
        return RepoSnapshot(
            kind=entry["kind"],
            ref=entry["ref"],
            label=entry["label"],
            root=Path(entry["root"]),
            base=entry.get("base", ""),
            work=self.root / key / "work",
            sha=entry.get("sha", ""),
            key=key,
        )

    def by_key(self, key: str) -> RepoSnapshot | None:
        """A repository opened before (for its figures' pictures), or None."""
        entry = self._index().get(key)
        if not entry:
            return None
        snap = self._snapshot(key, entry)
        return snap if snap.root.is_dir() else None

    # -- opening -------------------------------------------------------------------------------------------------------------

    async def open(self, ref: str) -> RepoSnapshot:
        """The repository at ``ref`` (a GitHub address or a folder path), cloned or found. Raises ``SourceError``."""
        kind, normalized = normalize_ref(ref)
        key = snapshot_key(kind, normalized)
        lock = self._locks.setdefault(key, asyncio.Lock())
        async with lock:
            if kind == "folder":
                return self._open_folder(key, normalized)
            return await asyncio.to_thread(self._open_github, key, normalized)

    def _open_folder(self, key: str, ref: str) -> RepoSnapshot:
        path = Path(ref)
        if not path.exists():
            raise SourceError(f"That path doesn't exist on this computer: {path}")
        if path.is_symlink():
            raise SourceError("That folder is a shortcut (a link). Paste the real folder's path.")
        if not path.is_dir():
            raise SourceError("Paste the folder's path (the repository's top folder), not a file.")
        resolved = path.resolve()
        index = self._index()
        entry = {"kind": "folder", "ref": ref, "label": resolved.name or str(resolved), "root": str(resolved), "base": "", "sha": ""}
        index[key] = {**index.get(key, {}), **entry, "opened_at": time.time()}
        self._save_index(index)
        return self._snapshot(key, index[key])

    def _open_github(self, key: str, url: str) -> RepoSnapshot:
        repo = parse_repo_url(url)
        index = self._index()
        entry = index.get(key)
        checkout = self.root / key / "checkout"
        now = time.time()
        if entry and checkout.is_dir():
            fresh = now - float(entry.get("checked_at", 0)) < RECHECK_SECONDS
            if not fresh:
                remote = self.cloner.remote_sha(repo)
                fresh = remote is None or remote == entry.get("sha")
                entry["checked_at"] = now
            if fresh:
                entry["opened_at"] = now
                self._save_index(index)
                return self._snapshot(key, entry)
            remove_tree(checkout)  # the branch moved: clone it again
        self.prune(keep=key)
        if checkout.exists():
            remove_tree(checkout)
        checkout.parent.mkdir(parents=True, exist_ok=True)
        try:
            sha = self.cloner.materialize(repo, checkout, sparse=True)
        except SourceError:
            if checkout.exists():
                remove_tree(checkout)
            raise
        base = repo.path
        if base and not within(checkout, checkout / base):
            raise SourceError("That path is outside the repository.")
        if base and not (checkout / base).exists():
            self.cloner.widen(checkout, [base])
        entry = {
            "kind": "github",
            "ref": url,
            "label": repo.label,
            "root": str(checkout),
            "base": base,
            "sha": sha,
            "opened_at": now,
            "checked_at": now,
        }
        index = self._index()
        index[key] = entry
        self._save_index(index)
        return self._snapshot(key, entry)

    async def widen(self, snapshot: RepoSnapshot, paths: list[str]) -> None:
        """Fetch more folders of a big repository that started sparse (a folder's own files are never touched)."""
        if snapshot.kind != "github" or not paths:
            return
        prefixed = [f"{snapshot.base}/{p}".strip("/") if snapshot.base else p for p in paths]
        missing = [p for p in prefixed if not (snapshot.root / p.split("#", 1)[0]).exists()]
        if missing:
            async with self._locks.setdefault(snapshot.key, asyncio.Lock()):
                await asyncio.to_thread(self.cloner.widen, snapshot.root, missing)

    # -- scanning ------------------------------------------------------------------------------------------------------------

    def _signature(self, snapshot: RepoSnapshot) -> str:
        """What the cached scan is valid for: the commit of a clone, or the size and time of a folder's notebooks."""
        if snapshot.kind == "github":
            return f"{SCAN_VERSION}:{snapshot.sha}:{snapshot.base}"
        digest = hashlib.sha1(str(SCAN_VERSION).encode())
        for current, dirs, files in os.walk(snapshot.top):
            dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in ("node_modules", "__pycache__", ".venv", "venv"))
            for name in sorted(files):
                path = Path(current) / name
                try:
                    stat = path.stat()
                except OSError:
                    continue
                digest.update(f"{path}:{stat.st_size}:{int(stat.st_mtime)}".encode())
        return digest.hexdigest()

    async def scan(self, snapshot: RepoSnapshot, *, history: bool = False) -> RepoMap:
        """The repository's map (cached in the work folder until the repository changes)."""

        def work() -> RepoMap:
            cache = snapshot.work / "scan.json"
            signature = self._signature(snapshot)
            try:
                stored = json.loads(cache.read_text(encoding="utf-8"))
                if stored.get("signature") == signature and (stored.get("history") or not history):
                    found = RepoMap.model_validate(stored["map"])
                    # The pictures notebooks drew live in the work folder; scan again if any went missing.
                    if all(snapshot.figure_file(f) is not None for f in found.figures if "#" in f.id):
                        return found
            except (OSError, ValueError, KeyError):
                pass
            mapped = scan(snapshot.top, snapshot.label, snapshot.work, history=history)
            snapshot.work.mkdir(parents=True, exist_ok=True)
            cache.write_text(json.dumps({"signature": signature, "history": history, "map": mapped.model_dump()}), encoding="utf-8")
            return mapped

        return await asyncio.to_thread(work)

    # -- housekeeping --------------------------------------------------------------------------------------------------------

    def prune(self, *, keep: str = "") -> None:
        """Forget checkouts unused for ``UNUSED_DAYS``, then the oldest while the folder is over ``CAP_BYTES``."""
        index = self._index()
        now = time.time()
        changed = False
        for key, entry in list(index.items()):
            if key != keep and now - float(entry.get("opened_at", 0)) > UNUSED_DAYS * 86400:
                if (self.root / key).exists():
                    remove_tree(self.root / key)
                index.pop(key)
                changed = True
        clones = sorted(
            ((k, e) for k, e in index.items() if e.get("kind") == "github" and k != keep),
            key=lambda pair: float(pair[1].get("opened_at", 0)),
        )
        sizes = {k: _size(self.root / k) for k, _ in clones}
        total = sum(sizes.values())
        for key, _entry in clones:
            if total <= CAP_BYTES:
                break
            if (self.root / key).exists():
                remove_tree(self.root / key)
            total -= sizes[key]
            index.pop(key)
            changed = True
        if changed:
            self._save_index(index)
