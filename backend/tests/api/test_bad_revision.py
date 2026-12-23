"""A revision that is not a whole post never replaces the draft."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from inferno_ghostwriter.demo import FakeLLM

from .test_flow import create_persona, upload

LEAK = '<invoke name="Bash">\n<parameter name="command">python sim.py</parameter>\n</invoke>'


@pytest.mark.parametrize(("reply", "tries"), [(LEAK, 2), ("# Only a title\n\nAnd one line.", 1)])
def test_the_draft_survives_a_bad_revision(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, monkeypatch: pytest.MonkeyPatch, reply: str, tries: int
) -> None:
    pid = create_persona(client)["id"]
    upload(client, pid, sample_docx)
    client.post(f"/api/personas/{pid}/voice-profile")
    write = fake_llm.text
    drafts: list[str] = []

    async def text(**kwargs: Any) -> str:
        written = await write(**kwargs)
        if kwargs["task"] == "revision":
            return reply
        if kwargs["task"] == "draft":
            drafts.append(written)
        return written

    monkeypatch.setattr(fake_llm, "text", text)
    dials = {"image_count": 2, "reference_count": 0}
    created = client.post("/api/projects", json={"prompt": "Pie charts", "dials": dials}).json()
    job = client.get(f"/api/jobs/{created['job_id']}").json()
    post = client.get(f"/api/projects/{created['project']['id']}").json()

    assert job["status"] == "succeeded", job
    assert fake_llm.tasks().count("revision") == tries
    assert "<invoke" not in post["markdown"] and "Only a title" not in post["markdown"]
    headings = [line for line in drafts[0].splitlines() if line.startswith("## ")]
    assert headings and all(h in post["markdown"] for h in headings)
