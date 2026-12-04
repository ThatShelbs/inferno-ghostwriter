"""The image card's More menu: remove an image, move it up or down, download its SVG, choose its shape, and a
persona's own image quality. Remove and move are text changes with one undo point each."""

from __future__ import annotations

import re

from fastapi.testclient import TestClient

from inferno_ghostwriter.config import Settings, fanout, image_quality
from inferno_ghostwriter.demo import FakeLLM
from tests.api.test_remix import images, make_post

PLACEHOLDER = re.compile(r"\{\{image:([\w-]+)\}\}")


def order(client: TestClient, project: dict) -> list[str]:
    return PLACEHOLDER.findall(client.get(f"/api/projects/{project['id']}").json()["markdown"])


def test_removing_an_image_takes_it_out_and_undo_brings_it_back(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    assert "img2" in order(client, project)

    response = client.delete(f"/api/images/{diagram['id']}")
    assert response.status_code == 200, response.text
    after = response.json()
    assert "img2" not in PLACEHOLDER.findall(after["markdown"])
    assert "img2" not in {i["slot_id"] for i in after["images"]}
    assert after["revisions"][0]["kind"] == "image"

    restored = client.post(f"/api/projects/{project['id']}/revisions/0/restore").json()
    assert "img2" in PLACEHOLDER.findall(restored["markdown"])
    back = next(i for i in restored["images"] if i["slot_id"] == "img2")
    assert back["provider"] == diagram["provider"] and back["caption"] == diagram["caption"]
    assert client.get(back["url"]).status_code == 200
    # Positions follow the text again.
    slots = [i["slot_id"] for i in sorted(restored["images"], key=lambda i: i["position"])]
    assert slots == [s for s in PLACEHOLDER.findall(restored["markdown"]) if s in slots]


def test_the_opening_image_and_the_meme_cannot_be_removed_or_moved(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    shown = images(client, project)
    for slot in ("hero", "meme"):
        assert client.delete(f"/api/images/{shown[slot]['id']}").status_code == 422
        assert client.post(f"/api/images/{shown[slot]['id']}/move", json={"direction": "up"}).status_code == 422


def test_moving_an_image_changes_its_place_with_an_undo_point(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    before = client.get(f"/api/projects/{project['id']}").json()["markdown"]
    chart = images(client, project)["img3"]

    response = client.post(f"/api/images/{chart['id']}/move", json={"direction": "up"})
    assert response.status_code == 200, response.text
    moved = response.json()
    assert moved["markdown"] != before
    assert moved["markdown"].index("{{image:img3}}") < before.index("{{image:img3}}")
    assert moved["revisions"][0]["kind"] == "image"
    # The text is the same apart from where the image sits.
    assert PLACEHOLDER.sub("", moved["markdown"]).split() == PLACEHOLDER.sub("", before).split()

    undone = client.post(f"/api/projects/{project['id']}/revisions/0/restore").json()
    assert undone["markdown"].index("{{image:img3}}") == before.index("{{image:img3}}")


def test_an_image_stops_at_the_end_of_the_post(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    chart = images(client, project)["img3"]
    for _ in range(60):
        response = client.post(f"/api/images/{chart['id']}/move", json={"direction": "down"})
        if response.status_code != 200:
            break
    assert response.status_code == 409
    slots = order(client, project)
    assert slots.index("img3") < slots.index("meme")


def test_svg_download_for_drawn_images_only(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    shown = images(client, project)
    with_svg = [i for i in shown.values() if i["has_svg"]]
    assert with_svg, [(i["slot_id"], i["provider"]) for i in shown.values()]
    for image in with_svg:
        response = client.get(f"/api/images/{image['id']}/svg")
        assert response.status_code == 200, (image["slot_id"], response.text)
        assert response.headers["content-type"].startswith("image/svg+xml")
        assert "<svg" in response.text and "<script" not in response.text.lower()
    for image in shown.values():
        if not image["has_svg"]:
            assert client.get(f"/api/images/{image['id']}/svg").status_code == 404


def test_choosing_a_shape_redraws_the_image_in_it(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    shown = images(client, project)
    chart = shown["img3"]
    assert chart["aspect"] == "" and "1:1" in chart["aspects"]
    assert shown["hero"]["aspects"] == [] and shown["meme"]["aspects"] == []

    fake_llm.calls.clear()
    job = client.post(f"/api/images/{chart['id']}/redraw", json={"aspect": "1:1"}).json()
    assert job["status"] == "succeeded", job
    assert images(client, project)["img3"]["aspect"] == "1:1"
    design = next(c for c in fake_llm.calls if c["task"].endswith("image design"))
    assert "1:1" in design["prompt"]

    hero = shown["hero"]
    assert client.post(f"/api/images/{hero['id']}/redraw", json={"aspect": "4:5"}).status_code == 422


def test_a_persona_can_have_its_own_image_quality(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    persona_id = project["persona_id"]
    assert client.get(f"/api/personas/{persona_id}").json()["image_quality"] == ""
    assert client.patch(f"/api/personas/{persona_id}", json={"image_quality": "max"}).json()["image_quality"] == "max"
    assert client.patch(f"/api/personas/{persona_id}", json={"image_quality": "bogus"}).status_code == 422
    assert client.patch(f"/api/personas/{persona_id}", json={"image_quality": ""}).json()["image_quality"] == ""


def test_versions_mark_the_one_on_show(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    assert client.post(f"/api/images/{diagram['id']}/redraw", json={}).json()["status"] == "succeeded"
    history = images(client, project)["img2"]["history"]
    assert len(history) >= 2 and [h["current"] for h in history].count(True) == 1 and history[-1]["current"]
    client.post(f"/api/images/{diagram['id']}/revert", json={"index": 0})
    history = images(client, project)["img2"]["history"]
    assert history[0]["current"] and not history[-1]["current"]


def test_the_persona_quality_sets_the_fanout_only_inside_its_job() -> None:
    settings = Settings(image_quality="lean")
    settings.apply_image_quality()
    assert fanout(settings).body_candidates == 2
    with image_quality("max"):
        assert fanout(settings).body_candidates == 3 and fanout(settings).builds == 6
    with image_quality(""):
        assert fanout(settings).body_candidates == 2
    assert fanout(settings).refine == 1
