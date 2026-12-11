"""What a repository holds, found with no model call: its facts on file, its notebooks in course order, the figures each
notebook made or shows, and where its data comes from (a package's loader, a generator, or flat files it ships).

The scan reads only what the source guard allows (``sources.guard``): no secrets, dependencies or links out of the
folder. Pictures a notebook drew are extracted into the snapshot's work folder (``RepoSnapshot.work``), never into the
author's own folder.
"""

from __future__ import annotations

import ast
import hashlib
import io
import re
import subprocess
from collections import Counter
from pathlib import Path, PurePosixPath
from typing import Any, Literal

from PIL import Image, UnidentifiedImageError
from pydantic import BaseModel, Field

from inferno_ghostwriter.sandbox import scrubbed_env
from inferno_ghostwriter.sources.folder import Cell, figure_id, list_files, notebook_cells
from inferno_ghostwriter.sources.guard import SKIP_DIRS, is_secret_name, redact, within
from inferno_ghostwriter.sources.types import SourceError

IMAGE_SUFFIXES = frozenset({".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg"})
DATA_SUFFIXES = frozenset({".csv", ".tsv", ".parquet", ".xlsx", ".xls", ".json", ".feather", ".jsonl"})
# Folders whose pictures are figures of the project (anything else, like a logo in the root, is left out).
FIGURE_DIRS = frozenset(
    {"images", "image", "img", "imgs", "figures", "figure", "figs", "plots", "charts", "assets", "screenshots", "media"}
)
DATA_DIRS = frozenset({"datasets", "dataset", "data", "raw_data"})
AGENT_FILES = ("CLAUDE.md", "AGENTS.md", "GEMINI.md", ".cursorrules", ".claude", ".cursor", ".codex")
MAX_FIGURES = 200
MAX_NOTEBOOKS = 40
MAX_TREE = 4000
MIN_SIDE = 120
MAX_IMAGE_BYTES = 20 * 1024 * 1024
MAX_SCAN_NOTEBOOK_BYTES = 40 * 1024 * 1024
CODE_CHARS = 1500

DatasetKind = Literal["package_loader", "synthetic", "flat_file", "download"]


class Figure(BaseModel):
    """A picture the posts may use as it is: a file in the repo or a picture a notebook cell drew."""

    id: str = Field(description="Repo path of the file, or '<notebook>#cell<N>-<k>' for a picture a cell drew.")
    path: str = Field(description="Where the picture lives: the repo path, or the extracted file in the work folder.")
    notebook: str = ""
    cell: int = -1
    # The code that drew it (a notebook cell, or the code that saved the file), clipped.
    code: str = ""
    # The nearest Markdown above it (a heading or a sentence) and an alt text the repo gives it.
    context: str = ""
    alt: str = ""
    kind_guess: Literal["chart", "diagram", "screenshot", "illustration"] = "chart"
    width: int = 0
    height: int = 0


class Dataset(BaseModel):
    id: str
    kind: DatasetKind
    name: str
    # How it is loaded or made (the call as written).
    detail: str = ""
    notebooks: list[str] = Field(default_factory=list)
    size_bytes: int = 0
    columns: list[str] = Field(default_factory=list)
    sample: list[str] = Field(default_factory=list)
    rows: int | None = None


class Notebook(BaseModel):
    path: str
    title: str
    number: int | None = None
    headings: list[str] = Field(default_factory=list)
    summary: str = ""
    cells: int = 0
    code_cells: int = 0
    libraries: list[str] = Field(default_factory=list)
    figures: list[str] = Field(default_factory=list)
    datasets: list[str] = Field(default_factory=list)


class RepoMeta(BaseModel):
    name: str = ""
    title: str = ""
    about: str = ""
    readme: str = ""
    license: str = ""
    languages: list[str] = Field(default_factory=list)
    manifests: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    agent_files: list[str] = Field(default_factory=list)
    docs_dirs: list[str] = Field(default_factory=list)
    package_dirs: list[str] = Field(default_factory=list)
    remote: str = ""
    file_count: int = 0


class History(BaseModel):
    commits: int = 0
    first: str = ""
    last: str = ""
    subjects: list[str] = Field(default_factory=list)


class RepoMap(BaseModel):
    label: str
    meta: RepoMeta
    notebooks: list[Notebook] = Field(default_factory=list)
    figures: list[Figure] = Field(default_factory=list)
    datasets: list[Dataset] = Field(default_factory=list)
    history: History = Field(default_factory=History)
    # Every path in the repository (checked out or not, for a sparse checkout), for picking what a part reads.
    tree: list[str] = Field(default_factory=list)

    def figure(self, figure_id: str) -> Figure | None:
        return next((f for f in self.figures if f.id == figure_id), None)

    def notebook(self, path: str) -> Notebook | None:
        return next((n for n in self.notebooks if n.path == path), None)


# -- ordering ----------------------------------------------------------------------------------------------------------------


def natural_key(path: str) -> list[Any]:
    """Course order: ``01_x`` < ``2_y`` < ``10_z`` (numbers compare as numbers, the rest as lower-case text)."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path)]


def leading_number(name: str) -> int | None:
    found = re.match(r"^\D{0,12}?(\d{1,4})", PurePosixPath(name).stem)
    return int(found.group(1)) if found else None


def course_key(path: str) -> tuple[bool, int, list[Any]]:
    """A notebook's place in the course: by the number its file name starts with (``01_``, ``lesson3``, ``101-``), then by
    path; unnumbered notebooks come last."""
    number = leading_number(path)
    return (number is None, number or 0, natural_key(path))


# -- small readers -------------------------------------------------------------------------------------------------------------


def _first_heading(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()
    return ""


def _first_paragraph(text: str, limit: int = 500) -> str:
    for block in re.split(r"\n\s*\n", text):
        clean = block.strip()
        if not clean or clean.startswith(("#", "!", "[!", "<", "```", "|", "---", "[![")):
            continue
        clean = " ".join(clean.split())
        return clean[: limit - 1] + "…" if len(clean) > limit else clean
    return ""


def _license(root: Path, names: list[str]) -> str:
    lic = next((n for n in names if n.lower().split(".")[0] in ("license", "licence", "copying")), "")
    if not lic:
        return ""
    head = (root / lic).read_text(encoding="utf-8", errors="ignore")[:1500].lower()
    for key, label in (
        ("mit license", "MIT"),
        ("apache license", "Apache-2.0"),
        ("bsd 3-clause", "BSD-3-Clause"),
        ("redistribution and use in source", "BSD"),
        ("gnu affero", "AGPL"),
        ("gnu lesser", "LGPL"),
        ("gnu general public", "GPL"),
        ("mozilla public", "MPL-2.0"),
        ("unlicense", "Unlicense"),
        ("creative commons", "CC"),
    ):
        if key in head:
            return label
    return "See LICENSE"


def _dependencies(root: Path, manifests: list[str]) -> tuple[str, list[str]]:
    name, deps = "", []
    if "pyproject.toml" in manifests:
        try:
            import tomllib

            data = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8", errors="ignore"))
            project = data.get("project", {}) or {}
            name = str(project.get("name") or "")
            deps += [re.split(r"[\s<>=!~\[;]", str(d), maxsplit=1)[0] for d in project.get("dependencies", []) or []]
        except (ValueError, OSError):
            pass
    if "requirements.txt" in manifests:
        for line in (root / "requirements.txt").read_text(encoding="utf-8", errors="ignore").splitlines():
            line = line.strip()
            if line and not line.startswith(("#", "-")):
                deps.append(re.split(r"[\s<>=!~\[;]", line, maxsplit=1)[0])
    if "package.json" in manifests:
        import json

        try:
            data = json.loads((root / "package.json").read_text(encoding="utf-8", errors="ignore"))
            name = name or str(data.get("name") or "")
            deps += list((data.get("dependencies") or {}).keys())
        except ValueError:
            pass
    seen: list[str] = []
    for dep in deps:
        if dep and dep not in seen:
            seen.append(dep)
    return name, seen[:40]


def _git(root: Path, *args: str) -> str:
    import shutil

    git = shutil.which("git")
    if git is None or not (root / ".git").exists():
        return ""
    try:
        done = subprocess.run(
            [git, "-c", "core.hooksPath=", "-C", str(root), *args],
            capture_output=True,
            timeout=30,
            check=False,
            env=scrubbed_env({"GIT_TERMINAL_PROMPT": "0"}),
            stdin=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    return done.stdout.decode("utf-8", errors="replace") if done.returncode == 0 else ""


def _remote(root: Path) -> str:
    """The folder's public GitHub address, when its ``origin`` is one (so a local checkout can get the repo's facts)."""
    url = _git(root, "remote", "get-url", "origin").strip()
    found = re.match(r"^(?:https://github\.com/|git@github\.com:)([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?/?$", url)
    return f"https://github.com/{found.group(1)}/{found.group(2)}" if found else ""


def read_history(root: Path) -> History:
    log = _git(root, "log", "--no-merges", "--format=%ad%x09%s", "--date=short", "-n", "400")
    rows = [line.split("\t", 1) for line in log.splitlines() if "\t" in line]
    if not rows:
        return History()
    subjects = [s for _, s in rows if len(s) > 12 and not re.match(r"(?i)^(wip|fix typo|typo|update readme|merge)\b", s)]
    # The most telling: spread across the whole history, oldest first.
    step = max(1, len(subjects) // 15)
    picked = list(reversed(subjects))[::step][:15]
    return History(commits=len(rows), first=rows[-1][0], last=rows[0][0], subjects=[redact(s)[0][:160] for s in picked])


def _listed(root: Path) -> tuple[list[str], list[str]]:
    """(every repo path, the ones on disk). A sparse checkout lists files it has not fetched yet."""
    paths = list_files(root)
    all_paths, present = [], []
    for path in paths:
        try:
            relative = path.relative_to(root).as_posix()
        except ValueError:
            continue
        parts = relative.split("/")
        if any(p.lower() in SKIP_DIRS for p in parts[:-1]) or is_secret_name(parts[-1]):
            continue
        all_paths.append(relative)
        if path.is_file() and not path.is_symlink() and within(root, path):
            present.append(relative)
    return sorted(all_paths, key=natural_key), sorted(present, key=natural_key)


# -- code: datasets and saved figures --------------------------------------------------------------------------------------

_MAGIC = re.compile(r"^\s*[%!].*$", re.MULTILINE)
_LOADER = re.compile(
    r"(?:^|\.)(?:datasets\.(?:load|fetch)_\w+|(?:load|fetch)_(?:iris|digits|wine|diabetes|breast_cancer|linnerud|"
    r"california_housing|openml|20newsgroups\w*|covtype|kddcup99|lfw_\w+|olivetti_faces|rcv1|species_distributions)"
    r"|load_dataset|data\.(?:iris|tips|gapminder|stocks|wind|election|medals_\w+|experiment|carshare|tips)|get_rdataset|"
    r"datasets\.\w+\.load(?:_pandas)?)$"
)
_SYNTHETIC = re.compile(r"(?:^|\.)(?:random\.\w+|default_rng|make_(?:classification|regression|blobs|moons|circles|friedman\d|"
                        r"swiss_roll|s_curve|sparse_\w+|low_rank_matrix|multilabel_classification|gaussian_quantiles|biclusters|"
                        r"checkerboard|hastie_10_2)|Faker)$")  # fmt: skip
_READERS = re.compile(
    r"(?:^|\.)(?:read_(?:csv|parquet|excel|json|feather|table|orc|stata|sas|spss|pickle)|scan_(?:csv|parquet)|loadtxt|genfromtxt)$"
)
_SAVERS = re.compile(r"(?:^|\.)(?:savefig|write_image|write_html|save|imwrite|to_file)$")


def _parse(code: str) -> ast.AST | None:
    try:
        return ast.parse(_MAGIC.sub("", code))
    except (SyntaxError, ValueError):
        return None


def _call_name(node: ast.Call) -> str:
    try:
        return ast.unparse(node.func)
    except Exception:  # noqa: BLE001 - any odd node simply has no name
        return ""


def _first_string(node: ast.Call) -> str:
    for arg in [*node.args, *(k.value for k in node.keywords if k.arg in ("fname", "filepath_or_buffer", "path", "file", "io"))]:
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            return arg.value
    return ""


class CodeFinds(BaseModel):
    loaders: list[str] = Field(default_factory=list)
    generators: list[str] = Field(default_factory=list)
    reads: list[str] = Field(default_factory=list)
    saves: list[str] = Field(default_factory=list)
    libraries: list[str] = Field(default_factory=list)


def read_code(code: str) -> CodeFinds:
    """What one piece of Python loads, generates, reads and saves (no code is run)."""
    tree = _parse(code)
    finds = CodeFinds()
    if tree is None:
        return finds
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            finds.libraries += [a.name.split(".")[0] for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            finds.libraries.append(node.module.split(".")[0])
        elif isinstance(node, ast.Call):
            name = _call_name(node)
            if not name:
                continue
            try:
                call = ast.unparse(node)
            except Exception:  # noqa: BLE001
                call = name
            call = call if len(call) <= 160 else call[:159] + "…"
            if _READERS.search(name):
                target = _first_string(node)
                if target:
                    finds.reads.append(target)
            elif _LOADER.search(name):
                finds.loaders.append(call)
            elif _SYNTHETIC.search(name) and ("random" in name or "make_" in name or "rng" in name or "Faker" in name):
                finds.generators.append(call)
            elif _SAVERS.search(name):
                target = _first_string(node)
                if target and PurePosixPath(target.replace("\\", "/")).suffix.lower() in IMAGE_SUFFIXES:
                    finds.saves.append(target)
            elif re.search(r"(?:^|\.)(?:normal|uniform|integers|choice|poisson|binomial|exponential)$", name) and "rng" in name.lower():
                finds.generators.append(call)
    finds.libraries = sorted(set(finds.libraries))
    return finds


def _resolve(target: str, base: str, present: set[str], by_name: dict[str, list[str]]) -> str:
    """A path written in code or Markdown, as a repo path: relative to the notebook, then the root, then by file name."""
    target = target.replace("\\", "/").strip().strip("\"'")
    if not target or target.startswith(("http://", "https://", "data:", "/")):
        return ""
    candidates = [str(PurePosixPath(base) / target), target]
    for candidate in candidates:
        parts: list[str] = []
        for part in candidate.split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                if parts:
                    parts.pop()
                continue
            parts.append(part)
        joined = "/".join(parts)
        if joined in present:
            return joined
    matches = by_name.get(PurePosixPath(target).name.lower(), [])
    return matches[0] if len(matches) == 1 else ""


# -- pictures ----------------------------------------------------------------------------------------------------------------


def picture_size(data: bytes, suffix: str) -> tuple[int, int] | None:
    """(width, height) of a raster picture or an SVG's declared size; None when it cannot be read."""
    if suffix == ".svg":
        head = data[:4000].decode("utf-8", errors="ignore")
        width = re.search(r'\bwidth="([\d.]+)', head)
        height = re.search(r'\bheight="([\d.]+)', head)
        box = re.search(r'viewBox="[\d.\-]+[ ,]+[\d.\-]+[ ,]+([\d.]+)[ ,]+([\d.]+)"', head)
        if width and height:
            return int(float(width.group(1))), int(float(height.group(1)))
        if box:
            return int(float(box.group(1))), int(float(box.group(2)))
        return 800, 600
    try:
        with Image.open(io.BytesIO(data)) as opened:
            return opened.width, opened.height
    except (UnidentifiedImageError, OSError, ValueError):
        return None


def _guess_kind(path: str, context: str, code: str) -> Literal["chart", "diagram", "screenshot", "illustration"]:
    text = f"{path} {context}".lower()
    if "screenshot" in text or "screen" in PurePosixPath(path).name.lower():
        return "screenshot"
    if any(w in text for w in ("diagram", "architecture", "flow", "pipeline", "dag", "graph_structure")):
        return "diagram"
    if code or any(w in text for w in ("chart", "plot", "curve", "hist", "scatter", "bar", "heatmap", "distribution", "fig")):
        return "chart"
    return "illustration"


def _md_images(markdown: str) -> list[tuple[str, str]]:
    """(alt, target) of every picture a Markdown cell shows."""
    found = [(m.group(1), m.group(2)) for m in re.finditer(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)", markdown)]
    found += [("", m.group(1)) for m in re.finditer(r"<img[^>]+src=[\"']([^\"']+)[\"']", markdown, re.IGNORECASE)]
    return found


def _context_before(cells: list[Cell], position: int) -> str:
    for cell in reversed(cells[:position]):
        if cell.kind == "markdown":
            text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", cell.source).strip()
            lines = [line.strip() for line in text.splitlines() if line.strip()]
            if not lines:
                continue
            heading = next((line.lstrip("#").strip() for line in reversed(lines) if line.startswith("#")), "")
            sentence = next((line for line in reversed(lines) if not line.startswith("#")), "")
            joined = " - ".join(p for p in (heading, sentence) if p)
            return joined[:300]
    return ""


def _is_figure_dir(relative: str) -> bool:
    parts = [p.lower() for p in relative.split("/")[:-1]]
    return any(p in FIGURE_DIRS for p in parts) or (parts[:1] == ["docs"] and "screenshot" in relative.lower())


def _figure_dir_note(relative: str) -> str:
    stem = PurePosixPath(relative).stem.replace("_", " ").replace("-", " ")
    return re.sub(r"^\d+\s*", "", stem).strip()


def _stem_number(name: str) -> int | None:
    found = re.match(r"^(\d{1,4})(?:[_\-. ]|$)", PurePosixPath(name).name)
    return int(found.group(1)) if found else None


# -- the scan -------------------------------------------------------------------------------------------------------------------


def scan(root: Path, label: str, work: Path, *, history: bool = False) -> RepoMap:
    """Scan a checkout or folder. ``work`` is where pictures drawn inside notebooks are extracted to. Raises
    ``SourceError`` when there is nothing to read."""
    if not root.is_dir():
        raise SourceError(f"That folder doesn't exist on this computer: {root}")
    tree, present_list = _listed(root)
    if not tree:
        raise SourceError("Nothing in there can be read (only dependencies, secrets or binary files were found).")
    present = set(present_list)
    by_name: dict[str, list[str]] = {}
    for path in present_list:
        by_name.setdefault(PurePosixPath(path).name.lower(), []).append(path)

    top = [p for p in present_list if "/" not in p]
    readme = next((p for p in top if p.lower().startswith("readme")), "")
    readme_text = (root / readme).read_text(encoding="utf-8", errors="ignore") if readme else ""
    manifests = [p for p in top if p.lower() in ("pyproject.toml", "package.json", "requirements.txt", "setup.py", "environment.yml")]
    name, deps = _dependencies(root, manifests)
    suffixes = Counter(PurePosixPath(p).suffix.lower() for p in tree if PurePosixPath(p).suffix)
    language_of = {
        ".py": "Python", ".ipynb": "Jupyter", ".ts": "TypeScript", ".tsx": "TypeScript", ".js": "JavaScript",
        ".jsx": "JavaScript", ".r": "R", ".sql": "SQL", ".go": "Go", ".rs": "Rust", ".java": "Java", ".cs": "C#",
        ".cpp": "C++", ".rb": "Ruby", ".swift": "Swift", ".kt": "Kotlin", ".scala": "Scala", ".jl": "Julia",
    }  # fmt: skip
    languages: list[str] = []
    for suffix, _ in suffixes.most_common():
        language = language_of.get(suffix)
        if language and language not in languages:
            languages.append(language)
    first_dirs = sorted({p.split("/", 1)[0] for p in tree if "/" in p}, key=natural_key)
    meta = RepoMeta(
        name=name or label.rsplit("/", 1)[-1],
        title=_first_heading(readme_text),
        about=redact(_first_paragraph(readme_text))[0],
        readme=readme,
        license=_license(root, top),
        languages=languages[:5],
        manifests=manifests,
        dependencies=deps,
        agent_files=[f for f in AGENT_FILES if f in top or any(p.startswith(f + "/") for p in tree)],
        docs_dirs=[d for d in first_dirs if d.lower() in ("docs", "doc", "documentation", "guide", "guides", "tutorials", "examples")],
        package_dirs=sorted(
            {str(PurePosixPath(p).parent) for p in tree if p.endswith("/__init__.py") and p.count("/") <= 2 and "test" not in p.lower()},
            key=natural_key,
        )[:12],
        remote=_remote(root),
        file_count=len(tree),
    )

    notebooks: list[Notebook] = []
    figures: dict[str, Figure] = {}
    datasets: dict[str, Dataset] = {}
    work.mkdir(parents=True, exist_ok=True)

    def add_dataset(key: str, kind: DatasetKind, label_: str, detail: str, notebook: str) -> str:
        found = datasets.get(key)
        if found is None:
            found = datasets[key] = Dataset(id=key, kind=kind, name=label_, detail=detail)
        if notebook and notebook not in found.notebooks:
            found.notebooks.append(notebook)
        return key

    notebook_paths = [p for p in present_list if p.endswith(".ipynb")][:MAX_NOTEBOOKS]
    for path in notebook_paths:
        file = root / path
        if file.stat().st_size > MAX_SCAN_NOTEBOOK_BYTES:
            continue
        try:
            cells = notebook_cells(file.read_text(encoding="utf-8", errors="replace"))
        except SourceError:
            continue
        base = str(PurePosixPath(path).parent) if "/" in path else ""
        markdown = [c for c in cells if c.kind == "markdown"]
        code = [c for c in cells if c.kind == "code"]
        headings = [line.lstrip("#").strip() for c in markdown for line in c.source.splitlines() if line.startswith("#")]
        intro = next((_first_paragraph(c.source, 300) for c in markdown if _first_paragraph(c.source, 300)), "")
        book = Notebook(
            path=path,
            title=(headings[0] if headings else PurePosixPath(path).stem.replace("_", " ").replace("-", " ")).strip()[:160],
            number=leading_number(PurePosixPath(path).name),
            headings=[h[:120] for h in headings[:14]],
            summary=redact(intro)[0],
            cells=len(cells),
            code_cells=len(code),
        )
        libraries: set[str] = set()
        for position, cell in enumerate(cells):
            if cell.kind == "markdown":
                for alt, target in _md_images(cell.source):
                    resolved = _resolve(target, base, present, by_name)
                    if resolved and PurePosixPath(resolved).suffix.lower() in IMAGE_SUFFIXES:
                        _add_file_figure(root, figures, resolved, notebook=path, alt=alt, context=_context_before(cells, position + 1))
                        if resolved not in book.figures:
                            book.figures.append(resolved)
                continue
            if cell.kind != "code":
                continue
            finds = read_code(cell.source)
            libraries |= set(finds.libraries)
            for call in finds.loaders:
                book.datasets.append(add_dataset(_loader_key(call), "package_loader", _loader_name(call), call, path))
            if finds.generators:
                book.datasets.append(
                    add_dataset(
                        f"synthetic:{path}",
                        "synthetic",
                        f"Synthetic data in {PurePosixPath(path).name}",
                        "; ".join(dict.fromkeys(finds.generators))[:300],
                        path,
                    )
                )
            for target in finds.reads:
                if target.startswith(("http://", "https://")):
                    book.datasets.append(add_dataset(f"download:{target}", "download", PurePosixPath(target).name or target, target, path))
                    continue
                resolved = _resolve(target, base, present, by_name)
                key = resolved or target
                book.datasets.append(add_dataset(key, "flat_file", PurePosixPath(key).name, target, path))
            for target in finds.saves:
                resolved = _resolve(target, base, present, by_name)
                if resolved:
                    _add_file_figure(root, figures, resolved, notebook=path, code=cell.source, context=_context_before(cells, position))
                    if resolved not in book.figures:
                        book.figures.append(resolved)
            for number, (mime, payload) in enumerate(cell.images, 1):
                fid = figure_id(path, cell.index, number)
                extracted = _extract(work, fid, mime, payload)
                if extracted is None:
                    continue
                file_name, width, height = extracted
                context = _context_before(cells, position)
                figures[fid] = Figure(
                    id=fid,
                    path=file_name,
                    notebook=path,
                    cell=cell.index,
                    code=redact(cell.source.strip())[0][:CODE_CHARS],
                    context=context,
                    kind_guess=_guess_kind(path, context, cell.source),
                    width=width,
                    height=height,
                )
                book.figures.append(fid)
                if len(figures) >= MAX_FIGURES:
                    break
        book.libraries = sorted(libraries)[:20]
        book.datasets = list(dict.fromkeys(book.datasets))
        notebooks.append(book)

    # Pictures in figure folders nobody showed yet: matched to a notebook by a shared number or a folder named after it.
    for path in present_list:
        if len(figures) >= MAX_FIGURES:
            break
        if path in figures or PurePosixPath(path).suffix.lower() not in IMAGE_SUFFIXES or not _is_figure_dir(path):
            continue
        owner = _owner_by_name(path, notebooks)
        if _add_file_figure(root, figures, path, notebook=owner.path if owner else "", context=_figure_dir_note(path)) and owner:
            owner.figures.append(path)

    # Data files the repository ships, read or not.
    for path in present_list:
        parts = [p.lower() for p in path.split("/")[:-1]]
        if PurePosixPath(path).suffix.lower() in DATA_SUFFIXES and any(p in DATA_DIRS for p in parts):
            datasets.setdefault(path, Dataset(id=path, kind="flat_file", name=PurePosixPath(path).name, detail=path))
    for dataset in datasets.values():
        if dataset.kind == "flat_file" and dataset.id in present:
            _describe_file(root / dataset.id, dataset)

    notebooks.sort(key=lambda n: course_key(n.path))
    return RepoMap(
        label=label,
        meta=meta,
        notebooks=notebooks,
        figures=list(figures.values()),
        datasets=sorted(datasets.values(), key=lambda d: (d.kind, natural_key(d.id))),
        history=read_history(root) if history else History(),
        tree=tree[:MAX_TREE],
    )


def _loader_key(call: str) -> str:
    return re.sub(r"\s+", "", call.split("(", 1)[0]) + ("(" + _first_arg(call) + ")" if _first_arg(call) else "")


def _first_arg(call: str) -> str:
    found = re.search(r"\(\s*['\"]([^'\"]{1,80})['\"]", call)
    return found.group(1) if found else ""


def _loader_name(call: str) -> str:
    head = call.split("(", 1)[0].rsplit(".", 1)[-1]
    arg = _first_arg(call)
    return f"{head}('{arg}')" if arg else head


def _owner_by_name(path: str, notebooks: list[Notebook]) -> Notebook | None:
    parts = path.split("/")
    for book in notebooks:
        stem = PurePosixPath(book.path).stem
        if stem in parts[:-1]:
            return book
    number = _stem_number(parts[-1])
    if number is None:
        for folder in reversed(parts[:-1]):
            number = _stem_number(folder)
            if number is not None:
                break
    if number is None:
        return None
    owners = [b for b in notebooks if b.number == number]
    return owners[0] if len(owners) == 1 else None


def _add_file_figure(
    root: Path, figures: dict[str, Figure], path: str, *, notebook: str, alt: str = "", code: str = "", context: str = ""
) -> bool:
    if path in figures:
        figure = figures[path]
        figure.notebook = figure.notebook or notebook
        figure.alt = figure.alt or alt
        figure.code = figure.code or redact(code.strip())[0][:CODE_CHARS]
        figure.context = figure.context or context
        return True
    file = root / path
    try:
        if not file.is_file() or file.stat().st_size > MAX_IMAGE_BYTES or not within(root, file):
            return False
        data = file.read_bytes()
    except OSError:
        return False
    size = picture_size(data, file.suffix.lower())
    if size is None or min(size) < MIN_SIDE:
        return False
    figures[path] = Figure(
        id=path,
        path=path,
        notebook=notebook,
        code=redact(code.strip())[0][:CODE_CHARS],
        context=context,
        alt=alt.strip()[:200],
        kind_guess=_guess_kind(path, f"{alt} {context}", code),
        width=size[0],
        height=size[1],
    )
    return True


def extracted_name(fid: str, mime: str) -> str:
    suffix = {"image/png": ".png", "image/jpeg": ".jpg", "image/svg+xml": ".svg"}.get(mime, ".png")
    return "_figures/" + hashlib.sha1(fid.encode()).hexdigest()[:16] + suffix


def _extract(work: Path, fid: str, mime: str, payload: bytes | str) -> tuple[str, int, int] | None:
    """Save a picture a notebook drew into the work folder; (relative file, width, height), or None when too small."""
    data = payload.encode("utf-8") if isinstance(payload, str) else payload
    suffix = {"image/png": ".png", "image/jpeg": ".jpg", "image/svg+xml": ".svg"}.get(mime, ".png")
    size = picture_size(data, suffix)
    if size is None or min(size) < MIN_SIDE or len(data) > MAX_IMAGE_BYTES:
        return None
    name = extracted_name(fid, mime)
    target = work / name
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file() or target.stat().st_size != len(data):
        target.write_bytes(data)
    return name, size[0], size[1]


def _describe_file(file: Path, dataset: Dataset) -> None:
    """Size, columns, a few rows and (for small text files) the row count of a data file the repo ships."""
    try:
        dataset.size_bytes = file.stat().st_size
        if file.suffix.lower() not in (".csv", ".tsv"):
            return
        with file.open("r", encoding="utf-8", errors="replace") as handle:
            head = [handle.readline().rstrip("\n") for _ in range(6)]
        sep = "\t" if file.suffix.lower() == ".tsv" else ","
        if head and head[0]:
            dataset.columns = [c.strip().strip('"')[:60] for c in head[0].split(sep)][:40]
            dataset.sample = [redact(line[:300])[0] for line in head[1:] if line][:5]
        if dataset.size_bytes <= 30 * 1024 * 1024:
            with file.open("rb") as handle:
                dataset.rows = max(0, sum(1 for _ in handle) - 1)
    except OSError:
        return


# -- style suggestion -----------------------------------------------------------------------------------------------------------


def suggest_style(repo: RepoMap) -> tuple[str, str]:
    """The likeliest way to write about this repo, and why (one line for the author)."""
    meta = repo.meta
    if len(repo.notebooks) >= 2:
        return "course_repo", f"Found {len(repo.notebooks)} notebooks in order: one part each, in that order."
    if meta.agent_files:
        return "build_story", f"It has {', '.join(meta.agent_files[:2])}: a good fit for how it was built."
    if meta.file_count > 400 and meta.package_dirs:
        return "package_course", "A large package: a series from the basics to advanced use fits it best."
    return "intro", "A single post that introduces the repo, who made it and how it differs."
