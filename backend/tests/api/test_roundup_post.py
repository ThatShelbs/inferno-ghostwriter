"""A visual roundup post gets one image per example (each held to its exact form) plus the opening and closing images."""

from __future__ import annotations

from fastapi.testclient import TestClient

from inferno_ghostwriter.demo import FakeLLM
from tests.api.test_flow import create_persona, upload


def test_a_roundup_post_draws_every_example_as_its_form(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    pid = create_persona(client)["id"]
    upload(client, pid, sample_docx)
    client.post(f"/api/personas/{pid}/voice-profile")
    brief = "Top 4 chart types every analyst should know"
    created = client.post("/api/projects", json={"prompt": brief, "dials": {"revision_passes": 0}}).json()
    project = client.get(f"/api/projects/{created['project']['id']}").json()

    assert project["resolved_dials"]["image_count"] >= 6  # the cadence may already give more
    assert "4 example charts" in project["resolved_dials"]["image_count_reason"]
    images = project["images"]
    assert [i["kind"] for i in images] == ["hero", "chart", "chart", "chart", "chart", "meme"]
    assert all(i["status"] == "ready" for i in images), [i["error"] for i in images]
    # Every example's pitch was held to the chart type the post names.
    pitches = [c["prompt"] for c in fake_llm.calls if c["task"] == "chart image ideas"]
    assert len(pitches) == 4
    assert {p.split("This image must be a **", 1)[1].split("**", 1)[0] for p in pitches} == {
        "Ranked bar chart",
        "Lollipop chart",
        "Dumbbell chart",
        "Slope chart",
    }
