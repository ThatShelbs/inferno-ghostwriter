"""Repositories: the scan (course order, figures, data), the kept snapshot, course series that follow the notebooks,
repo figures only in body slots, and comparisons that keep only cited projects."""

from __future__ import annotations

import asyncio
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from inferno_ghostwriter.repos import series as repo_series
from inferno_ghostwriter.repos.canned import chart_png, course_files
from inferno_ghostwriter.repos.facts import Alternative, RepoComparison, checked, format_facts, github_ref
from inferno_ghostwriter.repos.scan import course_key, read_code, scan, suggest_style
from inferno_ghostwriter.repos.snapshot import RepoStore, normalize_ref
from inferno_ghostwriter.sources.folder import notebook_cells, render_notebook
from inferno_ghostwriter.sources.github import GitRepoCloner, NoRepoCloner
from inferno_ghostwriter.sources.types import SourceError
from inferno_ghostwriter.writer.pipeline import clean_assets, normalize_slots
from inferno_ghostwriter.writer.schemas import ImageSlot

GIT = shutil.which("git")


def write_course(root: Path) -> Path:
    for rel, data in course_files("uplift-course").items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return root


@pytest.fixture
def course(tmp_path: Path) -> Path:
    return write_course(tmp_path / "course")


def test_notebooks_follow_course_order_not_text_order() -> None:
    names = ["10_advanced.ipynb", "2_basics.ipynb", "01_intro.ipynb", "lesson3.ipynb", "101-start.ipynb"]
    assert sorted(names, key=course_key) == ["01_intro.ipynb", "2_basics.ipynb", "lesson3.ipynb", "10_advanced.ipynb", "101-start.ipynb"]


def test_the_scan_finds_order_figures_and_where_the_data_comes_from(course: Path, tmp_path: Path) -> None:
    repo = scan(course, "someone/uplift-course", tmp_path / "work")
    assert [n.path for n in repo.notebooks] == [
        "notebooks/01_first_look.ipynb",
        "notebooks/02_first_model.ipynb",
        "notebooks/10_going_further.ipynb",
    ]
    assert repo.notebooks[0].title and repo.notebooks[2].number == 10
    by_id = {f.id: f for f in repo.figures}
    # A picture drawn inside a notebook is extracted; a saved file is matched to the notebook that saved it.
    drawn = by_id["notebooks/01_first_look.ipynb#cell3-1"]
    assert drawn.notebook == "notebooks/01_first_look.ipynb" and drawn.code and drawn.width > 0
    assert (tmp_path / "work" / drawn.path).is_file() or (course / drawn.path).is_file()
    assert by_id["images/02_model_lift.png"].notebook == "notebooks/02_first_model.ipynb"
    kinds = {d.kind: d for d in repo.datasets}
    assert kinds["flat_file"].id == "datasets/customers.csv" and kinds["flat_file"].columns and kinds["flat_file"].rows
    assert "notebooks/02_first_model.ipynb" in kinds["synthetic"].notebooks
    assert suggest_style(repo)[0] == "course_repo"


def test_package_loaders_and_generators_are_recognized() -> None:
    found = read_code(
        "import seaborn as sns\nfrom sklearn.datasets import make_classification\n"
        "tips = sns.load_dataset('tips')\nX, y = make_classification(n_samples=500)\n%matplotlib inline\n"
        "plt.savefig('images/tips.png')\n"
    )
    loaders = json.dumps(found, default=str)
    assert "tips" in loaders and "make_classification" in loaders and "images/tips.png" in loaders


def test_a_notebook_keeps_its_pictures_and_marks_where_they_sit() -> None:
    notebook = json.loads(course_files("x")["notebooks/01_first_look.ipynb"])
    cells = notebook_cells(notebook)
    assert any(c.images for c in cells)
    marked = render_notebook(json.dumps(notebook), rel="notebooks/01_first_look.ipynb")
    assert "[figure: notebooks/01_first_look.ipynb#cell3-1]" in marked
    assert "[figure:" not in render_notebook(json.dumps(notebook))


def test_styles_suggested_for_other_repos(tmp_path: Path) -> None:
    app = tmp_path / "app"
    (app / "src").mkdir(parents=True)
    (app / "README.md").write_text("# My app\n\nBuilt with an agent.\n", encoding="utf-8")
    (app / "CLAUDE.md").write_text("# Rules\n", encoding="utf-8")
    (app / "src" / "main.py").write_text("print('hi')\n", encoding="utf-8")
    assert suggest_style(scan(app, "app", tmp_path / "w1"))[0] == "build_story"
    (app / "CLAUDE.md").unlink()
    assert suggest_style(scan(app, "app", tmp_path / "w2"))[0] == "intro"


def test_refs_are_public_github_or_a_folder(tmp_path: Path) -> None:
    assert normalize_ref("github.com/Someone/Tool.git")[0] == "github"
    assert normalize_ref(str(tmp_path))[0] == "folder"
    with pytest.raises(SourceError):
        normalize_ref("https://gitlab.com/a/b")
    assert github_ref("https://github.com/someone/tool") is not None and github_ref(str(tmp_path)) is None


def test_the_store_keeps_a_checkout_and_reuses_its_scan(tmp_path: Path) -> None:
    store = RepoStore(tmp_path / "repos", NoRepoCloner())
    first = asyncio.run(store.open("https://github.com/someone/uplift-course"))
    again = asyncio.run(store.open("https://github.com/someone/uplift-course"))
    assert first.root == again.root and (first.root / "README.md").is_file()
    repo = asyncio.run(store.scan(first))
    assert (first.work / "scan.json").is_file() and asyncio.run(store.scan(first)).notebooks == repo.notebooks
    assert store.by_key(first.key) is not None
    with pytest.raises(SourceError):
        asyncio.run(store.open("https://github.com/someone/missing-repo"))


def test_a_folder_is_read_in_place(course: Path, tmp_path: Path) -> None:
    store = RepoStore(tmp_path / "repos", NoRepoCloner())
    snapshot = asyncio.run(store.open(str(course)))
    assert snapshot.kind == "folder" and snapshot.root == course.resolve()
    asyncio.run(store.scan(snapshot))
    # Extracted pictures go to the app's own work folder, never into the author's folder.
    assert not (course / "_figures").exists() and snapshot.work.is_relative_to(tmp_path / "repos")


@pytest.mark.skipif(GIT is None, reason="needs git")
def test_a_real_clone_is_kept_and_widened(tmp_path: Path) -> None:
    def git(*args: str, cwd: Path) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True, capture_output=True)

    work = write_course(tmp_path / "work")
    git("init", "-q", "-b", "main", cwd=work)
    git("add", "-A", cwd=work)
    git("commit", "-q", "-m", "First notebooks", cwd=work)
    remote = tmp_path / "remote" / "me"
    remote.mkdir(parents=True)
    git("clone", "-q", "--bare", str(work), str(remote / "course.git"), cwd=tmp_path)
    git("config", "uploadpack.allowFilter", "true", cwd=remote / "course.git")

    store = RepoStore(tmp_path / "repos", GitRepoCloner(GIT, base_url=(tmp_path / "remote").as_uri(), allow_file=True))
    snapshot = asyncio.run(store.open("https://github.com/me/course"))
    assert len(snapshot.sha) == 40 and (snapshot.root / "notebooks" / "01_first_look.ipynb").is_file()
    repo = asyncio.run(store.scan(snapshot, history=True))
    assert [n.number for n in repo.notebooks] == [1, 2, 10]
    assert repo.history is not None and repo.history.commits >= 1
    assert asyncio.run(store.open("https://github.com/me/course")).sha == snapshot.sha


def test_a_course_keeps_the_notebook_order_and_adds_part_zero(course: Path, tmp_path: Path) -> None:
    repo = scan(course, "someone/uplift-course", tmp_path / "work")
    chosen = repo_series.ordered_notebooks(repo, ["notebooks/10_going_further.ipynb", "nope.ipynb", "notebooks/01_first_look.ipynb"])
    assert chosen == ["notebooks/10_going_further.ipynb", "notebooks/01_first_look.ipynb"]
    assert repo_series.ordered_notebooks(repo, None) == [n.path for n in repo.notebooks]
    fixed = repo_series.fixed_parts(repo, chosen, part0=True)
    assert [p["notebook"] for p in fixed] == [repo_series.PART0, *chosen]

    # The model may rename and brief the parts but never reorder, drop or add them.
    planned = [
        {"title": "Intro", "brief": "b0", "notebook": "notebooks/01_first_look.ipynb"},
        {"title": "Further", "brief": "b1"},
        {"title": "Extra part", "brief": "b2"},
        {"title": "Another", "brief": "b3"},
    ]
    repo_info = {"style": "course_repo", "part0": True, "notebooks": chosen}
    fitted = repo_series.fit_parts(planned, repo, repo_info)
    assert [p["notebook"] for p in fitted] == [repo_series.PART0, *chosen]
    assert fitted[0]["level"] == "000" and fitted[1]["focus"][0] == "notebooks/10_going_further.ipynb"
    short = repo_series.fit_parts(planned[:1], repo, repo_info)
    assert len(short) == 3 and short[2]["title"]  # missing entries fall back to the notebook title


def test_a_package_course_keeps_only_real_paths(course: Path, tmp_path: Path) -> None:
    repo = scan(course, "someone/uplift-course", tmp_path / "work")
    focus = repo_series.fit_focus(["README.md", "../etc/passwd", "made/up.py", "datasets"], repo)
    assert "README.md" in focus and "../etc/passwd" not in focus and "made/up.py" not in focus
    assert repo_series.fit_focus(["made/up.py"], repo)  # nothing real left: falls back to the README


def test_repo_figures_go_only_in_body_slots() -> None:
    slots = [
        ImageSlot(slot_id=sid, kind=kind, section_index=i - 1, purpose="p", brief="b", asset=asset)  # type: ignore[arg-type]
        for i, (sid, kind, asset) in enumerate(
            [
                ("hero", "hero", "a.png"),
                ("img1", "chart", "a.png"),
                ("img2", "chart", "a.png"),
                ("img3", "diagram", "ghost.png"),
                ("meme", "meme", "b.png"),
            ]
        )
    ]
    normalized = normalize_slots(slots, 5, 4)
    assert all(not s.asset for s in normalized if s.kind in ("hero", "meme"))
    cleaned = [(s.kind, s.asset) for s in clean_assets(normalized, {"a.png", "b.png"})]
    # A known figure once, in a body slot; an unknown id and a second use are dropped.
    assert [a for _k, a in cleaned].count("a.png") == 1 and "ghost.png" not in [a for _k, a in cleaned]
    assert all(not a for k, a in cleaned if k in ("hero", "meme"))


def test_a_comparison_keeps_only_cited_projects() -> None:
    comparison = RepoComparison(
        alternatives=[
            Alternative(name="A", url="https://www.example.com/a/", does_better="x", does_worse="y"),
            Alternative(name="Made up", url="https://invented.example.org", does_better="x", does_worse="y"),
            Alternative(name="Itself", url="https://github.com/someone/tool", does_better="x", does_worse="y"),
        ],
        unique="It is small.",
    )
    kept = checked(comparison, ["https://example.com/a", "https://github.com/someone/tool"], "https://github.com/someone/tool")
    assert [a.name for a in kept.alternatives] == ["A"]


def test_facts_read_plainly() -> None:
    text = format_facts({"full_name": "someone/tool", "url": "https://github.com/someone/tool", "owner": "someone", "stars": 1234})
    assert "someone/tool" in text and "1,234" in text
    assert chart_png(1)[:8] == b"\x89PNG\r\n\x1a\n"
