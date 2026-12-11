"""Read a repository the way a post made from it needs: an overview, then only the paths this post or part is about
(``focus``), plus what code alone can say (its figures, where its data comes from) and its facts.

A source made by the From-a-repo start carries ``style`` (``repos.styles``), ``focus`` (repo paths; empty = the whole
repository, ranked as a plain source is), ``figures_off`` (figure ids the author left out) and ``compare``.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Any

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.llm import LLM
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.repos.facts import GitHubFacts, compare_repo, github_ref, stale
from inferno_ghostwriter.repos.scan import IMAGE_SUFFIXES, Dataset, Figure, RepoMap
from inferno_ghostwriter.repos.snapshot import RepoSnapshot, RepoStore
from inferno_ghostwriter.repos.styles import style_of
from inferno_ghostwriter.sources.folder import read_one, read_path
from inferno_ghostwriter.sources.guard import skip_reason, within
from inferno_ghostwriter.sources.types import Limits, Material, SourceError

# A focused read can be longer than a plain source: a whole notebook is the post's material.
FOCUS_CHARS = 60_000
FOCUS_FILE_CHARS = 40_000
OVERVIEW_CHARS = 3_000
MENU_MAX = 24
TREE_LINES = 120


@dataclass
class RepoReaders:
    """What reads repositories for posts: the kept checkouts and the public facts."""

    store: RepoStore
    facts: GitHubFacts


def menu_entry(figure: Figure) -> dict[str, Any]:
    """A figure as the planner and the image card see it (no paths on disk)."""
    return {
        "id": figure.id,
        "notebook": figure.notebook,
        "context": figure.context,
        "alt": figure.alt,
        "kind": figure.kind_guess,
        "code": figure.code,
        "width": figure.width,
        "height": figure.height,
    }


def dataset_entry(dataset: Dataset) -> dict[str, Any]:
    data = dataset.model_dump()
    data["sample"] = data["sample"][:3]
    return data


def focus_notebooks(focus: list[str], repo: RepoMap) -> list[str]:
    return [p for p in focus if repo.notebook(p) is not None]


def figures_for(repo: RepoMap, focus: list[str], off: list[str]) -> list[Figure]:
    """The figures a post may use: its notebooks' and any it names in ``focus``; all of them when its focus names
    neither (the whole repository, a course's Part 0, a docs page)."""
    blocked = set(off)
    notebooks = set(focus_notebooks(focus, repo))
    named = set(focus) & {f.id for f in repo.figures}
    chosen = [f for f in repo.figures if f.notebook in notebooks or f.id in named] if notebooks or named else repo.figures
    return [f for f in chosen if f.id not in blocked][:MENU_MAX]


def datasets_for(repo: RepoMap, focus: list[str]) -> list[Dataset]:
    notebooks = set(focus_notebooks(focus, repo))
    if not notebooks:
        return repo.datasets[:12]
    return [d for d in repo.datasets if notebooks & set(d.notebooks)][:12]


def overview(snapshot: RepoSnapshot, repo: RepoMap) -> str:
    """What every focused read starts with: the README's opening, the notebooks in order and the top of the tree."""
    lines = [f"Repository: {repo.label}"]
    if repo.meta.readme:
        try:
            head = (snapshot.top / repo.meta.readme).read_text(encoding="utf-8", errors="ignore")[:OVERVIEW_CHARS]
        except OSError:
            head = ""
        if head:
            lines.append(f"### {repo.meta.readme} (opening)\n\n{head.strip()}")
    if repo.notebooks:
        lines.append("Notebooks, in course order:\n" + "\n".join(f"{i}. {n.path}: {n.title}" for i, n in enumerate(repo.notebooks, 1)))
    shown = repo.tree[:TREE_LINES]
    more = f"\n… and {len(repo.tree) - len(shown)} more files" if len(repo.tree) > len(shown) else ""
    lines.append("Files:\n" + "\n".join(shown) + more)
    return "\n\n".join(lines)


def _read_focus(snapshot: RepoSnapshot, repo: RepoMap, focus: list[str], brief: str, limits: Limits) -> Material:
    top = snapshot.top
    blocks = [overview(snapshot, repo)]
    used = len(blocks[0])
    read: list[str] = []
    redacted = 0
    skipped: dict[str, int] = {}
    budget = max(limits.max_chars, FOCUS_CHARS)
    for path in focus:
        if "#" in path or PurePosixPath(path).suffix.lower() in IMAGE_SUFFIXES:
            continue  # a figure: it is shown, not read
        target = top / path
        if not within(top, target) or not target.exists():
            skipped["not in the repository"] = skipped.get("not in the repository", 0) + 1
            continue
        if used >= budget:
            skipped["over the size budget"] = skipped.get("over the size budget", 0) + 1
            continue
        if target.is_dir():
            sub = read_path(target, brief, Limits(limits.max_files, min(limits.max_chars, budget - used), limits.max_file_chars))
            text = sub.text
            read += [f"{path}/{f}" for f in sub.files_read]
            redacted += sub.redacted
            blocks.append(text)
            used += len(text)
            continue
        if skip_reason(top, target):
            skipped["looks like secrets or binary"] = skipped.get("looks like secrets or binary", 0) + 1
            continue
        try:
            one = read_one(target, top, min(FOCUS_FILE_CHARS, budget - used))
        except (OSError, SourceError, ValueError):
            one = None
        if one is None:
            skipped["empty, binary or too large"] = skipped.get("empty, binary or too large", 0) + 1
            continue
        text, count = one
        blocks.append(text)
        used += len(text)
        redacted += count
        read.append(path)
    if not read:
        raise SourceError("None of the files this post is about could be read from the repository. Scan it again.")
    return Material(
        text="\n\n".join(blocks),
        title=repo.label,
        files_read=read,
        skipped=skipped,
        redacted=redacted,
        truncated=bool(skipped.get("over the size budget")),
    )


async def read_repo_source(
    source: dict[str, Any],
    readers: RepoReaders,
    *,
    brief: str,
    limits: Limits,
    llm: LLM | None = None,
    settings: Settings | None = None,
    usage: UsageSink | None = None,
) -> Material:
    """Read a repo source. ``llm`` and ``settings`` allow the comparison search (never during a preview). The
    returned material's ``extras`` hold ``snapshot``, ``figure_menu``, ``datasets``, ``history`` and ``repo`` (facts and
    comparison, reused while a week fresh)."""
    style = style_of(source.get("style"))
    snapshot = await readers.store.open(str(source.get("ref", "")))
    focus = [str(p) for p in source.get("focus") or [] if str(p).strip()]
    await readers.store.widen(snapshot, focus)
    repo = await readers.store.scan(snapshot, history=bool(style and style.history))
    if focus:
        material = await asyncio.to_thread(_read_focus, snapshot, repo, focus, brief, limits)
    else:
        material = await asyncio.to_thread(read_path, snapshot.top, brief, limits)
        material = replace(material, title=repo.label)
    material.extras = {
        "snapshot": snapshot.key,
        "label": snapshot.label,
        "figure_menu": [menu_entry(f) for f in figures_for(repo, focus, [str(x) for x in source.get("figures_off") or []])],
        "datasets": [dataset_entry(d) for d in datasets_for(repo, focus)],
        "history": repo.history.model_dump() if repo.history.commits else {},
        "repo": await _facts(
            source, readers, snapshot, repo, style_compare=bool(source.get("compare")), llm=llm, settings=settings, usage=usage
        ),
    }
    return material


async def _facts(
    source: dict[str, Any],
    readers: RepoReaders,
    snapshot: RepoSnapshot,
    repo: RepoMap,
    *,
    style_compare: bool,
    llm: LLM | None,
    settings: Settings | None,
    usage: UsageSink | None,
) -> dict[str, Any]:
    """The repo's public facts (GitHub only) and, when asked, the comparison: reused from the source while fresh."""
    before = dict(source.get("repo") or {})
    url = source["ref"] if snapshot.kind == "github" else repo.meta.remote
    ref = github_ref(url)
    want_commits = bool(style_of(source.get("style")) and style_of(source.get("style")).history)  # type: ignore[union-attr]
    out: dict[str, Any] = {"facts": before.get("facts"), "comparison": before.get("comparison"), "fetched_at": before.get("fetched_at", "")}
    if ref is not None and (not out["facts"] or stale(out["fetched_at"])):
        facts = await readers.facts.fetch(ref, commits=want_commits and snapshot.kind == "github")
        out["facts"] = facts.model_dump() if facts else out["facts"]
        out["fetched_at"] = datetime.now(UTC).isoformat()
    if not style_compare:
        out["comparison"] = None
    elif llm is not None and settings is not None and (not out["comparison"] or stale(before.get("compared_at", ""))):
        about = (out["facts"] or {}).get("description") or repo.meta.about or repo.meta.title
        found = await compare_repo(llm=llm, settings=settings, label=repo.label, url=url, about=about, usage=usage)
        out["comparison"] = found.model_dump() if found else None
        out["compared_at"] = datetime.now(UTC).isoformat()
    elif before.get("compared_at"):
        out["compared_at"] = before["compared_at"]
    return out


async def _repo_of(readers: RepoReaders, source: dict[str, Any]) -> tuple[RepoSnapshot, RepoMap] | None:
    try:
        snapshot = readers.store.by_key(str(source.get("snapshot") or "")) or await readers.store.open(str(source.get("ref", "")))
        return snapshot, await readers.store.scan(snapshot)
    except SourceError:
        return None


async def all_figures(readers: RepoReaders, sources: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """Every figure the post's repositories hold, as (snapshot key, menu entry): the ones the post was written from
    first, then the rest of the repository (the author may want any of them), minus figures the author turned off."""
    out: list[tuple[str, dict[str, Any]]] = []
    seen: set[str] = set()
    for source in sources:
        if not source.get("style"):
            continue
        opened = await _repo_of(readers, source)
        if opened is None:
            continue
        snapshot, repo = opened
        off = set(source.get("figures_off") or [])
        menu = {str(f.get("id")) for f in source.get("figure_menu") or []}
        ordered = sorted(repo.figures, key=lambda f: f.id not in menu)
        for figure in ordered:
            if figure.id in seen or figure.id in off:
                continue
            seen.add(figure.id)
            out.append((snapshot.key, menu_entry(figure)))
    return out


async def figure_data(readers: RepoReaders, sources: list[dict[str, Any]], asset: str) -> tuple[bytes, dict[str, Any], str] | None:
    """The picture of one of the post's repo figures: (bytes, menu entry, repository label), or None when it is gone
    (the checkout is opened again when it was pruned)."""
    for source in sources:
        if not source.get("style"):
            continue
        opened = await _repo_of(readers, source)
        if opened is None:
            continue
        snapshot, repo = opened
        figure = repo.figure(asset)
        path = snapshot.figure_file(figure) if figure is not None else None
        if figure is None or path is None:
            continue
        try:
            return await asyncio.to_thread(path.read_bytes), menu_entry(figure), str(source.get("label") or snapshot.label)
        except OSError:
            return None
    return None
