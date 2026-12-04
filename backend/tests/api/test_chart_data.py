"""Charts have two honest kinds: real data (example code run on a real dataset) and illustrative data (made-up values)."""

from __future__ import annotations

from fastapi.testclient import TestClient
from sqlmodel import Session

from inferno_ghostwriter.db import ProjectImage
from inferno_ghostwriter.images.body import clean_chart_caption
from inferno_ghostwriter.images.codeblocks import code_before
from inferno_ghostwriter.services import Services
from inferno_ghostwriter.writer.chart_data import with_example, without_example
from inferno_ghostwriter.writer.dials import Dials, hands_on_decision, resolve, wants_real_data
from tests.api.test_flow import ready_post


def _make_chart(services: Services, project: dict) -> dict:
    """Turn the post's first middle image into a plain chart (the demo post has none)."""
    image = next(i for i in project["images"] if i["kind"] not in ("hero", "meme"))
    with Session(services.engine) as session:
        row = session.get(ProjectImage, image["id"])
        assert row is not None
        row.kind = "chart"
        session.add(row)
        session.commit()
    return image


def test_the_brief_decides_real_or_illustrative() -> None:
    real = "Build 10 distinct data viz from a real dataset using 5 Python packages, via vega_datasets"
    assert wants_real_data(real) and wants_real_data("Analyze the public dataset of NYC taxi rides")
    assert not wants_real_data("Why pie charts mislead: an opinion") and not wants_real_data("A data scientist's guide to dashboards")
    # A real-dataset brief is hands-on whatever the article type, and says why.
    level, reason, blocked = hands_on_decision("auto", "opinion", "Data Visualization", real, code_runs=True, include_code="auto")
    assert (level, blocked) == ("lots", False) and "real dataset" in reason
    # Everything else is illustrative on purpose, and says so without apologizing.
    level, reason, blocked = hands_on_decision("auto", "opinion", "Data Visualization", "My take", code_runs=True, include_code="auto")
    assert (level, blocked) == ("none", False) and "Illustrative" in reason
    # Real data wanted but code may not run: illustrative for now, and the app can say how to fix it.
    level, _, blocked = hands_on_decision("auto", "opinion", "Data Visualization", real, code_runs=False, include_code="auto")
    assert (level, blocked) == ("none", True)
    assert hands_on_decision("none", "tutorial", "", real, code_runs=True, include_code="auto")[0] == "none"


def test_resolve_carries_the_reason(client: TestClient) -> None:
    from inferno_ghostwriter.db import Persona

    on = resolve(Dials(), Persona(name="Me"), "Explore a real dataset with seaborn", default_revisions=1, code_runs=True)
    assert on.hands_on_charts == "lots" and on.hands_on_reason and not on.hands_on_blocked
    off = resolve(Dials(), Persona(name="Me"), "Explore a real dataset with seaborn", default_revisions=1)
    assert off.hands_on_charts == "none" and off.hands_on_blocked


def test_an_illustrative_caption_never_names_a_dataset() -> None:
    caption = "Iteration 2; data: Vega Movies via vega_datasets (illustrative data)"
    assert clean_chart_caption(caption, True) == "Iteration 2 (illustrative data)"
    assert clean_chart_caption("The original illustrative values are shown because the Vega Movies records were unavailable.", True) == (
        "Illustrative data"
    )
    assert clean_chart_caption("Quarterly signups", True) == "Quarterly signups (illustrative data)"
    assert clean_chart_caption("Signups, from the table above", False) == "Signups, from the table above"


def test_the_example_goes_right_above_the_image() -> None:
    post = "## A\n\nText.\n\n{{image:img2}}\n\nMore.\n"
    out = with_example(post, "img2", "Here it is on real data.", "import altair as alt\nalt.Chart().show()")
    assert code_before(out, "img2") is not None and "Here it is on real data.\n\n```python" in out and out.endswith("More.\n")


def test_a_chart_switches_to_real_data_and_back(client: TestClient, services: Services, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    url = f"/api/projects/{project['id']}"
    chart = _make_chart(services, project)

    # Off by default: the author is told what to switch on, and nothing changes.
    refused = client.post(f"{url}/chart-data", json={"mode": "real", "image_ids": [chart["id"]]})
    assert refused.status_code == 409 and "Run example code" in refused.json()["detail"]

    services.settings.allow_code_execution = True
    job = client.post(f"{url}/chart-data", json={"mode": "real", "image_ids": [chart["id"]]}).json()
    assert job["status"] == "succeeded", job
    after = client.get(url).json()
    image = next(i for i in after["images"] if i["id"] == chart["id"])
    assert image["kind"] == "hands_on_viz" and image["status"] == "ready" and image["data_origin"] == "real"
    assert code_before(after["markdown"], chart["slot_id"]) is not None
    assert after["revisions"][0]["kind"] == "image"
    assert next(s for s in after["plan"]["image_slots"] if s["slot_id"] == chart["slot_id"])["kind"] == "hands_on_viz"

    # Already real: nothing to do.
    assert client.post(f"{url}/chart-data", json={"mode": "real", "image_ids": [chart["id"]]}).json()["status"] == "failed"

    back = client.post(f"{url}/chart-data", json={"mode": "illustrative", "image_ids": [chart["id"]]}).json()
    assert back["status"] == "succeeded", back
    assert back["result"]["undo_revisions"] == 1
    post = client.get(url).json()
    final = next(i for i in post["images"] if i["id"] == chart["id"])
    assert final["kind"] == "chart" and final["status"] == "ready" and len(final["history"]) >= 2
    assert final["data_origin"] == "illustrative"
    # The code no longer makes the picture, so it leaves the post with its lead-in.
    assert code_before(post["markdown"], chart["slot_id"]) is None and "vega_datasets" not in post["markdown"]

    # One Undo brings back the text, the picture and the slot's kind together.
    undone = client.post(f"{url}/revisions/0/restore").json()
    restored = next(i for i in undone["images"] if i["id"] == chart["id"])
    assert restored["kind"] == "hands_on_viz" and restored["data_origin"] == "real"
    assert code_before(undone["markdown"], chart["slot_id"]) is not None
    assert next(s for s in undone["plan"]["image_slots"] if s["slot_id"] == chart["slot_id"])["kind"] == "hands_on_viz"


def test_switching_to_illustrative_takes_out_the_code_and_its_lead_in() -> None:
    fence = "```python\nprint(1)\n```"
    post = f"## A\n\nWhy it matters. Here is the code on the movies dataset.\n\n{fence}\n\n{{{{image:img2}}}}\n\nMore.\n"
    out = without_example(post, "img2")
    assert "```" not in out and "Here is the code" not in out and "Why it matters." in out and "{{image:img2}}" in out
    # A paragraph that is only the lead-in goes whole; prose that does not introduce the code stays.
    assert without_example(f"Intro:\n\n{fence}\n\n{{{{image:img2}}}}\n", "img2").strip() == "{{image:img2}}"
    kept = without_example(f"We measured it twice.\n\n{fence}\n\n{{{{image:img2}}}}\n", "img2")
    assert kept.startswith("We measured it twice.") and "```" not in kept
    assert without_example("No code.\n\n{{image:img2}}\n", "img2") == "No code.\n\n{{image:img2}}\n"


def test_an_unknown_image_is_refused(client: TestClient, sample_docx: bytes) -> None:
    project = ready_post(client, sample_docx)
    assert client.post(f"/api/projects/{project['id']}/chart-data", json={"mode": "illustrative", "image_ids": [999999]}).status_code == 404
