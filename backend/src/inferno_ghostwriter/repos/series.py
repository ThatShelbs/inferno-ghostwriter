"""A series made from a repository: the parts a course repo fixes (one per notebook, after an optional Part 0), what the
outline is told about the repository, and the source each part reads (``focus`` = only its own slice).

``Series.repo`` holds ``{style, ref, label, part0, compare, notebooks (ordered paths), figures_off, scanned_at}``.
"""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

from inferno_ghostwriter.repos.scan import RepoMap
from inferno_ghostwriter.repos.styles import style_of

# Part 0 of a course plus ten notebooks.
MAX_REPO_PARTS = 11
SOURCE_ID = "repo"
PART0 = "__part0__"
LEVELS = ("101", "102", "103", "201", "202", "203", "301", "302", "303", "401", "402")


def clean_repo(repo: dict[str, Any] | None) -> dict[str, Any]:
    repo = dict(repo or {})
    style = style_of(repo.get("style"))
    if style is None:
        return {}
    return {
        "style": style.id,
        "ref": str(repo.get("ref") or ""),
        "label": str(repo.get("label") or ""),
        "part0": bool(repo.get("part0", True)),
        "compare": bool(repo.get("compare", style.compare)),
        "notebooks": [str(n) for n in repo.get("notebooks") or []][:MAX_REPO_PARTS],
        "figures_off": [str(f) for f in repo.get("figures_off") or []][:200],
        "scanned_at": str(repo.get("scanned_at") or ""),
    }


def ordered_notebooks(repo_map: RepoMap, chosen: list[str] | None) -> list[str]:
    """The notebooks a course series uses, in the author's order (their pick, else every notebook in course order)."""
    known = {n.path for n in repo_map.notebooks}
    if chosen:
        picked = [p for p in dict.fromkeys(chosen) if p in known]
        if picked:
            return picked[: MAX_REPO_PARTS - 1]
    return [n.path for n in repo_map.notebooks][: MAX_REPO_PARTS - 1]


def part0_focus(repo_map: RepoMap) -> list[str]:
    focus = [repo_map.meta.readme] if repo_map.meta.readme else []
    return focus + [m for m in repo_map.meta.manifests if m != "setup.py"]


def fixed_parts(repo_map: RepoMap, notebooks: list[str], *, part0: bool) -> list[dict[str, Any]]:
    """A course series' parts, fixed by code: an optional Part 0 that introduces the course, then one per notebook."""
    parts: list[dict[str, Any]] = []
    if part0:
        parts.append(
            {
                "notebook": PART0,
                "title": f"{repo_map.meta.title or repo_map.meta.name}: the course",
                "focus": part0_focus(repo_map),
                "about": "Introduces the course: what it covers notebook by notebook, who it is for, the data it uses, and how to run it.",
            }
        )
    for path in notebooks:
        book = repo_map.notebook(path)
        if book is None:
            continue
        parts.append(
            {
                "notebook": path,
                "title": book.title,
                "focus": [path],
                "about": book.summary,
                "headings": book.headings[:10],
                "datasets": book.datasets[:6],
                "figures": len(book.figures),
            }
        )
    return parts


def fixed_note(parts: list[dict[str, Any]]) -> str:
    """The fixed parts as the outline planner reads them."""
    lines = ["", "The parts are fixed. Plan exactly these, in this order (never add, drop or reorder one):"]
    for i, part in enumerate(parts, 1):
        if part["notebook"] == PART0:
            lines.append(f"{i}. Part 0, the course introduction: {part['about']}")
            continue
        line = f'{i}. Notebook {part["notebook"]}: "{part["title"]}"'
        if part.get("about"):
            line += f". {part['about']}"
        if part.get("headings"):
            line += " Sections: " + "; ".join(part["headings"])
        if part.get("datasets"):
            line += ". Data: " + ", ".join(part["datasets"])
        if part.get("figures"):
            line += f". It has {part['figures']} figures."
        lines.append(line)
    return "\n".join(lines) + "\n"


def repo_note(repo_map: RepoMap, style_id: str) -> str:
    """What the outline planner is told about the repository (the map it picks each part's ``focus`` from)."""
    style = style_of(style_id)
    if style is None:
        return ""
    meta = repo_map.meta
    tree = [p for p in repo_map.tree if PurePosixPath(p).suffix.lower() in (".md", ".rst", ".ipynb", ".py", ".txt", ".qmd")]
    shown = tree[:400]
    lines = [
        "",
        f"The series is written from the repository {repo_map.label}. {style.outline_guide}",
        f"What it is: {meta.about or meta.title or meta.name}",
    ]
    if meta.dependencies:
        lines.append("It depends on: " + ", ".join(meta.dependencies[:20]))
    if repo_map.notebooks:
        lines.append("Notebooks: " + "; ".join(f"{n.path} ({n.title})" for n in repo_map.notebooks))
    if style.id != "course_repo":
        lines.append(
            "Repository map (paths a part's `focus` may name):\n"
            + "\n".join(shown)
            + (f"\n… and {len(tree) - len(shown)} more" if len(tree) > len(shown) else "")
        )
    return "\n".join(lines) + "\n"


def fit_focus(focus: list[str], repo_map: RepoMap) -> list[str]:
    """Only paths the repository has (a folder counts when files live under it); at most four. Nothing real left: the
    README and manifests (``part0_focus``)."""
    tree = repo_map.tree
    known = set(tree)
    out: list[str] = []
    for raw in focus:
        path = str(raw).strip().strip("/").replace("\\", "/")
        if not path or ".." in path.split("/"):
            continue
        if path in known or any(t.startswith(path + "/") for t in tree):
            out.append(path)
    return list(dict.fromkeys(out))[:4] or part0_focus(repo_map)


def fit_parts(planned: list[dict[str, Any]], repo_map: RepoMap, repo: dict[str, Any], *, skip: int = 0) -> list[dict[str, Any]]:
    """The outline's parts with their repository slice: a course repo's parts zipped onto its fixed notebooks (the
    planner may not add, drop or reorder them; ``skip`` = parts already written), any other style's ``focus`` checked
    against the repository."""
    if repo.get("style") != "course_repo":
        out = []
        for part in planned:
            focus = fit_focus(part.get("focus") or [], repo_map)
            out.append({**part, "focus": focus})
        return out
    every = fixed_parts(repo_map, ordered_notebooks(repo_map, repo.get("notebooks")), part0=bool(repo.get("part0", True)))
    has_part0 = bool(every) and every[0]["notebook"] == PART0
    out = []
    for i, base in enumerate(every[skip:]):
        part = dict(planned[i]) if i < len(planned) else {}
        position = i + skip
        title = str(part.get("title") or "").strip() or base["title"]
        notebook = base["notebook"]
        out.append(
            {
                **part,
                "title": title,
                "brief": str(part.get("brief") or "").strip() or base.get("about") or title,
                "covers": part.get("covers") or base.get("headings", [])[:6],
                "level": "000" if notebook == PART0 else LEVELS[min(len(LEVELS) - 1, position - (1 if has_part0 else 0))],
                "notebook": notebook,
                "focus": base["focus"],
            }
        )
    return out


def repo_source(repo: dict[str, Any], part: dict[str, Any]) -> dict[str, Any]:
    """The source a part reads: the series' repository, focused on the part's own slice."""
    style = style_of(repo.get("style"))
    kind = "github" if str(repo.get("ref", "")).startswith("https://") else "folder"
    focus = [p for p in part.get("focus") or [] if p != PART0]
    whole_course = part.get("notebook") == PART0  # Part 0: the README and manifests, and any figure of the course
    return {
        "id": SOURCE_ID,
        "kind": kind,
        "ref": repo.get("ref", ""),
        "role": style.role if style else "auto",
        "style": repo.get("style", ""),
        # Part 0 reads the README and manifests, and may use any figure of the course.
        "focus": focus,
        "figures_off": repo.get("figures_off", []),
        # The course introduction places the course among similar ones when the author asked.
        "compare": bool(repo.get("compare")) and (whole_course or repo.get("style") != "course_repo"),
    }
