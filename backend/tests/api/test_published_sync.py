"""Sync from published: preview what the story on the platform changed, apply it as one undo point, undo it."""

from __future__ import annotations

import io

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sqlmodel import Session, select

from inferno_ghostwriter.db import Project, ProjectImage
from inferno_ghostwriter.export.render import body_html, figures_for
from inferno_ghostwriter.published.reader import Fetched, NoPublishedReader
from inferno_ghostwriter.services import Services
from tests.api.test_remix import images, make_post

STORY_URL = "https://medium.com/@writer/pie-charts-are-lame-3f2a9c1b0e7d"


def other_picture() -> bytes:
    img = Image.new("RGB", (900, 500), "white")
    draw = ImageDraw.Draw(img)
    for i in range(8):
        draw.ellipse((i * 100, (i % 3) * 120, i * 100 + 160, (i % 3) * 120 + 200), fill=(30 * i, 200 - 20 * i, 90))
    out = io.BytesIO()
    img.save(out, format="JPEG", quality=85)
    return out.getvalue()


def medium_copy(services: Services, project_id: int, markdown: str | None = None) -> tuple[str, dict[str, bytes]]:
    """The story as Medium would hand it back: Medium's headings, every picture on its CDN (re-encoded)."""
    with Session(services.engine) as session:
        project = session.get(Project, project_id)
        assert project is not None
        rows = list(session.exec(select(ProjectImage).where(ProjectImage.project_id == project_id)))
    figures = figures_for(rows, services.storage.image_dir(project_id))
    html = body_html(
        markdown or project.markdown, figures, src=lambda f: f"https://miro.medium.com/{f.slot_id}.png", heading_shift=1, subtitle_tag="h4"
    )
    pictures: dict[str, bytes] = {}
    for fig in figures.values():
        if fig.path is not None and fig.path.exists():
            out = io.BytesIO()
            with Image.open(fig.path) as img:
                img.convert("RGB").save(out, format="JPEG", quality=85)
            pictures[f"https://miro.medium.com/{fig.slot_id}.png"] = out.getvalue()
    return html, pictures


def test_round_trip_changes_nothing(client: TestClient, services: Services, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    html, pictures = medium_copy(services, project["id"])
    services.published = NoPublishedReader(pictures=pictures)
    preview = client.post(f"/api/projects/{project['id']}/published/preview", json={"html": html})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["source"] == "paste" and body["unchanged"], body
    assert {i["action"] for i in body["images"]} == {"kept"}


def test_preview_apply_and_undo(client: TestClient, services: Services, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    pid = project["id"]
    before = client.get(f"/api/projects/{pid}").json()
    slots = images(client, project)
    body_slots = [s for s in slots if s not in ("hero", "meme")]
    swapped, dropped = body_slots[0], body_slots[1]
    paragraph = next(
        line for line in before["markdown"].splitlines() if len(line) > 60 and not line.startswith(("#", "{", "*", "-", ">", "`", "|"))
    )
    edited = before["markdown"].replace(paragraph, paragraph + " I added this sentence on Medium.").replace(f"{{{{image:{dropped}}}}}", "")
    html, pictures = medium_copy(services, pid, edited)
    pictures[f"https://miro.medium.com/{swapped}.png"] = other_picture()
    services.published = NoPublishedReader({STORY_URL: Fetched(url=STORY_URL + "?source=rss", html=html, source="feed")}, pictures)

    # Read from its address (the RSS item); nothing is saved yet.
    preview = client.post(f"/api/projects/{pid}/published/preview", json={"url": STORY_URL}).json()
    assert preview["source"] == "feed" and preview["url"] == STORY_URL and not preview["unchanged"]
    assert [(c["before"], c["after"]) for c in preview["changes"]] == [(paragraph, paragraph + " I added this sentence on Medium.")]
    actions = {i["slot_id"]: i["action"] for i in preview["images"]}
    assert actions[swapped] == "replace" and actions[dropped] == "remove" and actions["hero"] == "kept"
    replace = next(i for i in preview["images"] if i["action"] == "replace")
    assert client.get(replace["published_url"]).status_code == 200
    assert client.get(f"/api/projects/{pid}").json()["markdown"] == before["markdown"]

    job = client.post(f"/api/projects/{pid}/published/apply", json={"token": preview["token"]}).json()
    assert job["status"] == "succeeded", job
    after = client.get(f"/api/projects/{pid}").json()
    assert "I added this sentence on Medium." in after["markdown"] and f"{{{{image:{dropped}}}}}" not in after["markdown"]
    assert after["stage"] == "published" and after["published_url"] == STORY_URL and after["published_synced_at"]
    assert after["revisions"][0]["kind"] == "sync"
    new_images = images(client, after)
    assert dropped not in new_images and new_images[swapped]["provider"] == "upload"
    assert len(new_images[swapped]["history"]) > len(slots[swapped]["history"])
    # The preview was used up.
    assert client.post(f"/api/projects/{pid}/published/apply", json={"token": preview["token"]}).status_code == 409

    # Undo: the text comes back with the removed image.
    restored = client.post(f"/api/projects/{pid}/revisions/0/restore").json()
    assert "I added this sentence on Medium." not in restored["markdown"] and f"{{{{image:{dropped}}}}}" in restored["markdown"]
    assert dropped in images(client, restored)


def test_refusals(client: TestClient, services: Services, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    pid = project["id"]
    assert client.post(f"/api/projects/{pid}/published/preview", json={}).status_code == 422
    # Demo mode and tests never go online: asked to paste instead.
    refused = client.post(f"/api/projects/{pid}/published/preview", json={"url": STORY_URL})
    assert refused.status_code == 422 and "paste" in refused.json()["detail"]
    assert client.post(f"/api/projects/{pid}/published/preview", json={"html": "<p>Too short.</p>"}).status_code == 422
    # The post changed after the preview: read again.
    html, pictures = medium_copy(services, pid)
    services.published = NoPublishedReader(pictures=pictures)
    preview = client.post(f"/api/projects/{pid}/published/preview", json={"html": html}).json()
    client.patch(f"/api/projects/{pid}", json={"markdown": project["markdown"] + "\nOne more line.\n"})
    stale = client.post(f"/api/projects/{pid}/published/apply", json={"token": preview["token"]})
    assert stale.status_code == 409 and "changed" in stale.json()["detail"]
    assert client.post(f"/api/projects/{pid}/published/apply", json={"token": "x" * 22}).status_code == 409
