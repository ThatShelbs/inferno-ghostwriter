"""Read a local folder (or one file) into text a model can digest: guarded, ranked, and bounded.

The read is read-only and stays inside the folder: links out are never followed, dependency and build folders, secret
files and binaries are skipped, anything shaped like a key is blanked, and the result lists every file that was read.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any

from inferno_ghostwriter.ingest.parsers import parse_file
from inferno_ghostwriter.ingest.similarity import rank_by_similarity
from inferno_ghostwriter.sandbox import scrubbed_env
from inferno_ghostwriter.sources.guard import (
    DOCUMENT_SUFFIXES,
    SKIP_DIRS,
    TEXT_SUFFIXES,
    looks_binary,
    redact,
    skip_reason,
    within,
)
from inferno_ghostwriter.sources.types import Limits, Material, SourceError

MAX_FILE_BYTES = 1_000_000
MAX_NOTEBOOK_BYTES = 6_000_000
MAX_LISTED = 400
# Files worth reading first, whatever the brief says.
MANIFESTS = frozenset({"pyproject.toml", "package.json", "cargo.toml", "go.mod", "requirements.txt", "setup.py", "pom.xml", "dockerfile"})
ENTRY_POINTS = frozenset(
    {"main.py", "app.py", "__main__.py", "index.js", "index.ts", "main.ts", "main.go", "main.rs", "cli.py", "server.py"}
)
FENCE_LANG = {
    ".py": "python", ".js": "javascript", ".jsx": "jsx", ".ts": "typescript", ".tsx": "tsx", ".json": "json", ".yaml": "yaml",
    ".yml": "yaml", ".toml": "toml", ".sh": "bash", ".bat": "bat", ".ps1": "powershell", ".sql": "sql", ".r": "r", ".java": "java",
    ".go": "go", ".rs": "rust", ".c": "c", ".h": "c", ".cpp": "cpp", ".cs": "csharp", ".rb": "ruby", ".php": "php", ".css": "css",
    ".html": "html", ".xml": "xml", ".csv": "csv", ".tsv": "tsv",
}  # fmt: skip
PROSE_SUFFIXES = frozenset({".md", ".markdown", ".rst", ".txt", ".qmd", ".rmd", ".tex"})


def clean_path(raw: str) -> Path:
    """The path as the author pasted it: quotes from "Copy as path" and ``~`` are handled."""
    text = raw.strip().strip("\"'").strip()
    if not text:
        raise SourceError("Paste the folder's path.")
    return Path(os.path.expandvars(os.path.expanduser(text)))


def _git_listing(root: Path) -> list[Path] | None:
    """Tracked and not-ignored files of a git work tree (so .gitignore is honoured); None when that isn't possible."""
    git = shutil.which("git")
    if git is None or not (root / ".git").exists():
        return None
    try:
        done = subprocess.run(
            [git, "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            timeout=30,
            check=False,
            env=scrubbed_env(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    names = [n for n in done.stdout.decode("utf-8", errors="replace").split("\0") if n]
    return [root / n for n in names]


def _walk(root: Path) -> list[Path]:
    found: list[Path] = []
    for current, dirs, files in os.walk(root, followlinks=False):
        # Prune in place: dependency folders and links to folders are never entered.
        dirs[:] = sorted(d for d in dirs if d.lower() not in SKIP_DIRS and not (Path(current) / d).is_symlink())
        found.extend(Path(current) / name for name in sorted(files))
    return found


def list_files(root: Path) -> list[Path]:
    listed = _git_listing(root)
    return listed if listed is not None else _walk(root)


def render_notebook(raw: str) -> str:
    """A notebook as Markdown: prose cells, fenced code cells, and a short text result under a cell; images are dropped."""
    try:
        nb = json.loads(raw)
    except ValueError as exc:
        raise SourceError("That notebook isn't valid JSON.") from exc
    language = (nb.get("metadata", {}).get("language_info", {}) or {}).get("name", "python")
    parts: list[str] = []
    for cell in nb.get("cells", []):
        source = "".join(cell.get("source", [])) if isinstance(cell.get("source"), list) else str(cell.get("source", ""))
        if not source.strip():
            continue
        if cell.get("cell_type") == "markdown":
            parts.append(source.strip())
        elif cell.get("cell_type") == "code":
            parts.append(f"```{language}\n{source.rstrip()}\n```")
            result = _short_output(cell.get("outputs", []))
            if result:
                parts.append(f"Output:\n```\n{result}\n```")
    return "\n\n".join(parts)


def _short_output(outputs: list[dict[str, Any]]) -> str:
    chunks: list[str] = []
    for out in outputs:
        if out.get("output_type") == "stream":
            chunks.append("".join(out.get("text", [])))
        elif out.get("output_type") in ("execute_result", "display_data"):
            plain = out.get("data", {}).get("text/plain")
            if plain:
                chunks.append("".join(plain) if isinstance(plain, list) else str(plain))
    return "".join(chunks).strip()[:400]


def _read_one(path: Path, root: Path, max_chars: int) -> tuple[str, int] | None:
    """One file as (Markdown, redacted values), or None when it can't be read as text."""
    suffix = path.suffix.lower()
    size = path.stat().st_size
    if size > (MAX_NOTEBOOK_BYTES if suffix == ".ipynb" else MAX_FILE_BYTES):
        return None
    data = path.read_bytes()
    if suffix in DOCUMENT_SUFFIXES:
        text = parse_file(path.name, data).to_markdown()
    else:
        if looks_binary(data):
            return None
        text = data.decode("utf-8", errors="replace")
        if suffix == ".ipynb":
            text = render_notebook(text)
        elif suffix in (".csv", ".tsv"):
            text = "\n".join(text.splitlines()[:30])
    text, count = redact(text.strip())
    if not text:
        return None
    clipped = len(text) > max_chars
    text = text[:max_chars].rstrip()
    relative = path.relative_to(root).as_posix()
    if suffix in PROSE_SUFFIXES or suffix in DOCUMENT_SUFFIXES or suffix == ".ipynb":
        body = text
    else:
        body = f"```{FENCE_LANG.get(suffix, '')}\n{text}\n```"
    note = "\n[…file cut here]" if clipped else ""
    return f"### {relative}\n\n{body}{note}", count


def _priority(path: Path, root: Path) -> float:
    name, suffix = path.name.lower(), path.suffix.lower()
    depth = len(path.relative_to(root).parts) - 1
    score = max(0.0, 6 - depth)
    if name.startswith("readme"):
        score += 100
    elif name in MANIFESTS:
        score += 60
    elif suffix == ".ipynb":
        score += 55
    elif name in ENTRY_POINTS:
        score += 35
    elif "docs" in path.relative_to(root).parts[:-1] and suffix in PROSE_SUFFIXES:
        score += 40
    elif suffix in PROSE_SUFFIXES:
        score += 25
    elif suffix in DOCUMENT_SUFFIXES:
        score += 30
    elif name.startswith(("test_", "conftest")) or "tests" in path.relative_to(root).parts[:-1]:
        score -= 20
    return score


def _tree(paths: list[Path], root: Path) -> str:
    names = [p.relative_to(root).as_posix() for p in paths[:MAX_LISTED]]
    more = f"\n… and {len(paths) - MAX_LISTED} more files" if len(paths) > MAX_LISTED else ""
    return "\n".join(names) + more


def read_path(path: Path, brief: str, limits: Limits) -> Material:
    """Read a folder or one file. Raises ``SourceError`` with a message for the author when there is nothing to read."""
    if not path.exists():
        raise SourceError(f"That path doesn't exist on this computer: {path}")
    if path.is_symlink() and path.is_dir():
        raise SourceError("That folder is a shortcut (a link). Paste the real folder's path.")
    if path.is_file():
        root = path.resolve().parent
        candidates = [path.resolve()]
    elif path.is_dir():
        root = path.resolve()
        candidates = list_files(root)
    else:
        raise SourceError("That path is neither a file nor a folder.")

    skipped: Counter[str] = Counter()
    usable: list[Path] = []
    for candidate in candidates:
        why = skip_reason(root, candidate)
        if why:
            skipped[why] += 1
        elif candidate.is_file():
            usable.append(candidate)
    if not usable:
        raise SourceError("Nothing in there can be read as text (only dependencies, secrets or binary files were found).")

    # Order: the files every project has first (README, manifests, notebooks, docs), then by closeness to the brief.
    heads = []
    for p in usable[:300]:
        try:
            heads.append(f"{p.relative_to(root).as_posix()} {p.read_bytes()[:2000].decode('utf-8', errors='ignore')}")
        except OSError:
            heads.append(p.name)
    similarity = dict(rank_by_similarity(brief, heads)) if brief.strip() and heads else {}
    scored = sorted(enumerate(usable), key=lambda pair: _priority(pair[1], root) + 40 * similarity.get(pair[0], 0.0), reverse=True)
    ordered = [p for _, p in scored]

    read: list[str] = []
    blocks: list[str] = []
    redacted = 0
    used = 0
    for p in ordered:
        if len(read) >= limits.max_files or used >= limits.max_chars:
            skipped["over the size budget"] += 1
            continue
        try:
            one = _read_one(p, root, min(limits.max_file_chars, limits.max_chars - used))
        except (OSError, SourceError, ValueError):
            skipped["couldn't be read"] += 1
            continue
        if one is None:
            skipped["empty, binary or too large"] += 1
            continue
        block, count = one
        redacted += count
        used += len(block)
        read.append(p.relative_to(root).as_posix())
        blocks.append(block)
    if not blocks:
        raise SourceError("Nothing in there could be read as text.")

    heading = f"Files in {root.name or root}:\n{_tree(ordered if path.is_dir() else [ordered[0]], root)}"
    return Material(
        text=heading + "\n\n" + "\n\n".join(blocks),
        title=root.name if path.is_dir() else path.name,
        files_read=read,
        skipped=dict(skipped),
        redacted=redacted,
        truncated=bool(skipped.get("over the size budget")),
    )


def read_inside(root: Path, sub: str, brief: str, limits: Limits) -> Material:
    """Read ``sub`` of a checked-out repository, refusing anything that resolves outside it."""
    target = (root / sub) if sub else root
    if not within(root, target):
        raise SourceError("That path is outside the repository.")
    return read_path(target, brief, limits)


__all__ = ["TEXT_SUFFIXES", "clean_path", "list_files", "read_inside", "read_path", "render_notebook"]
