"""From a repo: scan a repository with no model call, write an intro post with checked facts, plan a course series
in notebook order, put the repository's own figures into a post and swap them."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.repos.canned import course_files
from tests.api.test_interview import ready_persona

COURSE = "https://github.com/someone/uplift-course"
LIGHT = {"image_count": 3, "target_words": 600, "revision_passes": 1, "reference_count": 0, "opening_style": "editorial"}


def scan(client: TestClient, ref: str = COURSE) -> dict:
    response = client.post("/api/repos/scan", json={"ref": ref})
    assert response.status_code == 200, response.text
    return response.json()


def course_folder(tmp_path: Path) -> Path:
    root = tmp_path / "my-course"
    for rel, data in course_files("my-course").items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))
    return root


def test_a_scan_finds_notebooks_figures_and_data_without_a_model(client: TestClient, fake_llm: FakeLLM) -> None:
    found = scan(client)
    assert found["kind"] == "github" and found["suggested"] == "course_repo"
    assert [n["number"] for n in found["notebooks"]] == [1, 2, 10]
    assert {d["kind"] for d in found["datasets"]} >= {"flat_file", "synthetic"}
    assert found["figures"] and found["facts"]["stars"] >= 0
    picture = client.get(found["figures"][0]["url"])
    assert picture.status_code == 200 and picture.headers["content-type"].startswith("image/")
    assert fake_llm.calls == []
    styles = {s["id"]: s for s in client.get("/api/repo-styles").json()}
    assert styles["intro"]["makes"] == "post" and styles["course_repo"]["makes"] == "series"


def test_a_missing_repo_is_refused(client: TestClient) -> None:
    response = client.post("/api/repos/scan", json={"ref": "https://github.com/someone/missing-repo"})
    assert response.status_code == 422
    assert client.post("/api/repos/scan", json={"ref": "https://gitlab.com/a/b"}).status_code == 422


def test_an_intro_post_gets_facts_and_a_checked_comparison(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    started = client.post("/api/repos/start", json={"ref": COURSE, "style": "intro", "dials": LIGHT})
    assert started.status_code == 201, started.text
    project = client.get(f"/api/projects/{started.json()['project_id']}").json()
    assert project["status"] == "ready", project.get("error")
    source = project["sources"][0]
    assert source["style"] == "intro" and source["compare"] is True
    plan = next(c["prompt"] for c in fake_llm.calls if c["task"] == "post plan")
    assert "Made by:" in plan and "Similar projects" in plan and "example.com/alternative-a" in plan
    assert "repo comparison" in fake_llm.tasks()
    critique = next(c["prompt"] for c in fake_llm.calls if c["task"] == "critique")
    assert "Check every claim" in critique and "star" in critique.lower()


def test_a_course_series_follows_the_notebooks_with_a_part_zero(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    started = client.post("/api/repos/start", json={"ref": COURSE, "style": "course_repo", "dials": LIGHT})
    assert started.status_code == 201, started.text
    body = started.json()
    assert client.get(f"/api/jobs/{body['job_id']}").json()["status"] == "succeeded"
    series = client.get(f"/api/series/{body['series_id']}").json()
    assert series["repo"]["style"] == "course_repo" and series["repo"]["part0"] is True
    notebooks = [p["plan"].get("notebook") for p in series["parts"]]
    assert notebooks == ["__part0__", "notebooks/01_first_look.ipynb", "notebooks/02_first_model.ipynb", "notebooks/10_going_further.ipynb"]
    assert series["parts"][0]["plan"]["level"] == "000"
    first = client.get(f"/api/projects/{series['parts'][1]['project_id']}").json()
    assert first["sources"][0]["focus"] == ["notebooks/01_first_look.ipynb"]
    assert first["dials"]["article_type"] == "tutorial"


def test_a_chosen_order_and_no_part_zero(client: TestClient, sample_docx: bytes) -> None:
    ready_persona(client, sample_docx)
    order = ["notebooks/02_first_model.ipynb", "notebooks/01_first_look.ipynb"]
    body = client.post(
        "/api/repos/start", json={"ref": COURSE, "style": "course_repo", "notebooks": order, "part0": False, "dials": LIGHT}
    ).json()
    series = client.get(f"/api/series/{body['series_id']}").json()
    assert [p["plan"].get("notebook") for p in series["parts"]] == order


def test_a_course_part_uses_the_repos_figures_and_they_can_be_swapped(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    ready_persona(client, sample_docx)
    body = client.post("/api/repos/start", json={"ref": COURSE, "style": "course_repo", "part0": False, "dials": LIGHT}).json()
    series = client.get(f"/api/series/{body['series_id']}").json()
    project_id = series["parts"][1]["project_id"]
    written = client.post(f"/api/projects/{project_id}/generate").json()
    assert client.get(f"/api/jobs/{written['id']}").json()["status"] == "succeeded"
    project = client.get(f"/api/projects/{project_id}").json()
    plan = next(c["prompt"] for c in fake_llm.calls if c["task"] == "post plan")
    assert "Figures from the repository" in plan
    figures = [i for i in project["images"] if i["asset"]]
    assert figures, [(i["kind"], i["provider"]) for i in project["images"]]
    figure = figures[0]
    assert figure["provider"] == "upload" and "uplift-course" in figure["credit"]
    assert all(not i["asset"] for i in project["images"] if i["kind"] in ("hero", "meme"))

    offered = client.get(f"/api/projects/{project_id}/repo-figures").json()
    other = next(f for f in offered if f["id"] != figure["asset"])
    swapped = client.post(f"/api/images/{figure['id']}/repo-figure", json={"asset": other["id"]})
    assert swapped.status_code == 200, swapped.text
    assert swapped.json()["asset"] == other["id"]
    # Undo brings the first figure back, asset and all.
    earlier = next(i for i, v in enumerate(swapped.json()["history"]) if not v["current"])
    undone = client.post(f"/api/images/{figure['id']}/revert", json={"index": earlier}).json()
    assert undone["asset"] == figure["asset"]
    assert client.post(f"/api/images/{figure['id']}/repo-figure", json={"asset": "nope.png"}).status_code == 404


def test_a_local_folder_works_too(client: TestClient, sample_docx: bytes, tmp_path: Path) -> None:
    root = course_folder(tmp_path)
    found = scan(client, str(root))
    assert found["kind"] == "folder" and len(found["notebooks"]) == 3 and found["facts"] is None


def test_rescan_adds_a_part_for_a_new_notebook(client: TestClient, sample_docx: bytes, tmp_path: Path) -> None:
    ready_persona(client, sample_docx)
    root = course_folder(tmp_path)
    body = client.post("/api/repos/start", json={"ref": str(root), "style": "course_repo", "part0": False, "dials": LIGHT}).json()
    series = client.get(f"/api/series/{body['series_id']}").json()
    assert len(series["parts"]) == 3
    extra = root / "notebooks" / "11_extra.ipynb"
    extra.write_bytes((root / "notebooks" / "10_going_further.ipynb").read_bytes())
    rescanned = client.post(f"/api/series/{series['id']}/repo/rescan")
    assert rescanned.status_code == 200, rescanned.text
    assert rescanned.json()["added"] == ["notebooks/11_extra.ipynb"]
    assert len(rescanned.json()["series"]["parts"]) == 4
