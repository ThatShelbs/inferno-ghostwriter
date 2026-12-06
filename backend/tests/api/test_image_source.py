"""Tools that bend: the author can read and change what made a picture (Source), turn the house style rules off for one
image (Freeform), give it its own colors, and trust that an edit survives the next redraw.

A hand edit of a code-drawn picture is validated and drawn again with no model call; a bad one is a 422 that says what
is wrong and changes nothing; the card's Undo (a version restore) brings the earlier picture back."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from inferno_ghostwriter.db import ProjectImage
from inferno_ghostwriter.demo import FakeLLM, png_bytes
from inferno_ghostwriter.images import houserules, raster
from inferno_ghostwriter.images.lint import lint
from inferno_ghostwriter.images.palettes import scheme
from inferno_ghostwriter.images.service import EDITED_SOURCE, HAND_EDIT, _readable_svg
from inferno_ghostwriter.services import Services
from tests.api.test_image_actions import TEXT_SYNC, calls_besides_sync, redraw
from tests.api.test_remix import images, make_post

GREEN = "#00ff00"


def source(client: TestClient, image: dict) -> dict:
    response = client.get(f"/api/images/{image['id']}/source")
    assert response.status_code == 200, response.text
    return response.json()


def apply(client: TestClient, image: dict, text: str | None = None, **body: object) -> dict:
    response = client.put(f"/api/images/{image['id']}/source", json={"text": text, **body})
    assert response.status_code == 200, response.text
    return response.json()


def refused(client: TestClient, image: dict, text: str) -> str:
    response = client.put(f"/api/images/{image['id']}/source", json={"text": text})
    assert response.status_code == 422, response.text
    return str(response.json()["detail"])


def row(services: Services, image: dict) -> ProjectImage:
    with Session(services.engine) as session:
        found = session.get(ProjectImage, image["id"])
        assert found is not None
        return found


def shown_version(image: dict) -> int:
    return next(v["index"] for v in image["history"] if v["current"])


def assert_unchanged(client: TestClient, project: dict, before: dict) -> None:
    after = images(client, project)[before["slot_id"]]
    assert after["url"] == before["url"] and len(after["history"]) == len(before["history"])


def assert_undo_restores(client: TestClient, project: dict, before: dict, edited: dict) -> None:
    """The card's Undo: restore the version that was on show before the change."""
    assert edited["url"] != before["url"]
    assert next(v for v in edited["history"] if v["current"])["how"] == EDITED_SOURCE
    restored = client.post(f"/api/images/{before['id']}/revert", json={"index": shown_version(before)})
    assert restored.status_code == 200, restored.text
    assert images(client, project)[before["slot_id"]]["url"] == before["url"]


def test_every_drawn_image_says_what_its_source_is(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    slots = images(client, project)
    assert {slot: image["source"]["kind"] for slot, image in slots.items()} == {
        "hero": "svg",
        "img2": "diagram",
        "img3": "vega",
        "meme": "meme",
    }
    diagram = source(client, slots["img2"])
    assert diagram["editable"] and diagram["language"] == "json" and "No model call" in diagram["hint"]
    assert json.loads(diagram["text"])["template"]  # the filled template, as JSON the author can read
    # Beside the source: the brief the image was designed from and what the judge said about the picture on show.
    assert diagram["brief"] == slots["img2"]["prompt"] and diagram["score"] == 8.0 and diagram["reads_as"]
    assert diagram["recolors"] and not source(client, slots["hero"])["recolors"]


def test_a_diagram_edited_by_hand_is_drawn_again_with_no_model_call(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    text = source(client, diagram)["text"]
    assert '"Eval"' in text

    fake_llm.calls.clear()
    edited = apply(client, diagram, text.replace('"Eval"', '"Evaluate twice"'))
    assert fake_llm.calls == []  # code lays it out again: no design call, and the same idea needs no text check
    assert edited["provider"] == "claude-diagram" and edited["text_job_id"] is None
    assert '"Evaluate twice"' in source(client, edited)["text"]
    assert edited["credit"] == diagram["credit"]  # a change by hand does not change who designed it
    assert_undo_restores(client, project, diagram, edited)
    assert '"Evaluate twice"' not in source(client, images(client, project)["img2"])["text"]


def test_a_bad_diagram_source_is_refused_with_a_helpful_message_and_changes_nothing(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    spec = json.loads(source(client, diagram)["text"])

    assert "not valid JSON" in refused(client, diagram, "{ this is not json")
    assert "must be a JSON object" in refused(client, diagram, "[1, 2]")
    # A schema error names the field that is wrong.
    message = refused(client, diagram, json.dumps({**spec, "template": "spaghetti"}))
    assert "Diagram is not valid" in message and "template" in message
    assert client.put(f"/api/images/{diagram['id']}/source", json={"text": "  "}).status_code == 422
    assert_unchanged(client, project, diagram)


def test_a_chart_spec_edited_by_hand_keeps_inline_data_and_its_label(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    chart = images(client, project)["img3"]
    spec = json.loads(source(client, chart)["text"])
    spec["data"]["values"][0]["accuracy"] = 48
    spec["title"] = "Pie charts lose"

    fake_llm.calls.clear()
    edited = apply(client, chart, json.dumps(spec))
    assert fake_llm.calls == []
    assert edited["provider"] == "vega-lite" and edited["data_origin"] == chart["data_origin"]  # still an Illustrative chart
    assert json.loads(source(client, edited)["text"])["data"]["values"][0]["accuracy"] == 48
    assert_undo_restores(client, project, chart, edited)

    # The same preparation as a designed chart: data stays inline, and the spec must be drawable.
    assert "inline" in refused(client, chart, json.dumps({**spec, "data": {"url": "https://example.com/data.csv"}}))
    assert "mark" in refused(client, chart, json.dumps({"data": spec["data"]}))
    # A chart with nothing to plot is refused, not drawn as an empty frame.
    for empty in ({"mark": "bar"}, {**spec, "data": {"values": []}}):
        assert "inline" in refused(client, chart, json.dumps(empty))
    assert "not valid JSON" in refused(client, chart, "mark: bar")
    assert_unchanged(client, project, images(client, project)["img3"])


def test_a_chart_download_is_a_themed_vega_lite_spec(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    slots = images(client, project)
    response = client.get(f"/api/images/{slots['img3']['id']}/source/file")
    assert response.status_code == 200 and 'filename="img3.vl.json"' in response.headers["content-disposition"]
    spec = response.json()
    # As drawn: the post's colors and the Illustrative label travel with it, so it renders the same in any Vega-Lite tool.
    assert spec["$schema"] and spec["config"]["range"]["category"] and "llustrative" in json.dumps(spec["title"])
    diagram = client.get(f"/api/images/{slots['img2']['id']}/source/file")
    assert 'filename="img2.json"' in diagram.headers["content-disposition"]
    assert client.get(f"/api/images/{slots['img2']['id']}/svg").status_code == 200  # a diagram's SVG


def test_an_svg_edited_by_hand_is_sanitized_and_keeps_its_colors(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services
) -> None:
    project = make_post(client, sample_docx)
    hero = images(client, project)["hero"]
    svg = source(client, hero)["text"]
    mine = svg.replace(
        "</svg>", f'<rect x="40" y="40" width="90" height="90" fill="{GREEN}" onclick="x()"/><script>alert(1)</script></svg>'
    )

    fake_llm.calls.clear()
    edited = apply(client, hero, mine)
    assert fake_llm.calls == []
    stored = source(client, edited)["text"]
    assert GREEN in stored and "<script" not in stored and "onclick" not in stored  # rendered as written, minus anything unsafe
    # The author's color is kept: no later redraw snaps it back to the palette.
    assert GREEN in edited["kept_colors"] and HAND_EDIT in row(services, hero).edits
    assert_undo_restores(client, project, hero, edited)
    assert images(client, project)["hero"]["kept_colors"] == []

    assert "<svg>" in refused(client, hero, "<html><body/></html>")
    # The opening image stays 16:9 unless the author turned Freeform on.
    assert "16:9" in refused(client, hero, svg.replace('viewBox="0 0 1600 900"', 'viewBox="0 0 900 900"'))


def test_a_redraw_builds_on_a_hand_edited_source(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    apply(client, diagram, source(client, diagram)["text"].replace('"Eval"', '"Evaluate twice"'))

    fake_llm.calls.clear()
    redraw(client, diagram, improve=False)
    draw = next(c for c in fake_llm.calls if c["task"] == "diagram design")
    # The redraw is shown the edited design and told to keep it, instead of going back to the original idea.
    assert "Evaluate twice" in draw["prompt"] and HAND_EDIT in draw["prompt"]


def test_a_meme_edited_by_hand_is_drawn_again_and_the_text_follows(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    meme = images(client, project)["meme"]
    build = json.loads(source(client, meme)["text"])
    build["texts"][0]["text"] = "A dashboard with 14 gauges"

    fake_llm.calls.clear()
    edited = apply(client, meme, json.dumps(build))
    assert calls_besides_sync(fake_llm) == []  # code draws it; only the text around it is checked, as after Words
    assert edited["text_job_id"] and set(fake_llm.tasks()) <= set(TEXT_SYNC)
    after = images(client, project)["meme"]
    assert "A dashboard with 14 gauges" in [slot["text"] for slot in after["room"]["slots"]]
    assert_undo_restores(client, project, meme, after)

    build["texts"][0]["text"] = ""
    assert "empty" in refused(client, meme, json.dumps(build))
    assert "Meme" in refused(client, meme, json.dumps({"texts": "nope"}))


def test_a_painting_is_painted_from_the_authors_prompt_exactly(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services
) -> None:
    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    with Session(services.engine) as session:  # a painting, as GPT would have left it
        painting = session.get(ProjectImage, diagram["id"])
        assert painting is not None
        painting.provider = raster.PROVIDER
        painting.spec = raster.spec(
            "Subject: a lighthouse.\nLook: flat editorial.", alt="A lighthouse", size=[1536, 1024], look="editorial"
        )
        painting.edits = ["make it night"]
        session.add(painting)
        session.commit()
    shown = source(client, diagram)
    assert shown["kind"] == "paint_prompt" and shown["text"].startswith("Subject: a lighthouse.")

    # Without ChatGPT nothing can paint: refused before anything changes.
    assert client.put(f"/api/images/{diagram['id']}/source", json={"text": "A red barn"}).status_code == 422

    fake_llm.painter = True
    fake_llm.calls.clear()
    prompt = "A red barn at dawn, gouache, no people. #ff0000 roof."
    answer = apply(client, diagram, prompt)
    assert answer["job_id"]  # a painting takes minutes: it runs as a job the card follows
    paints = [c for c in fake_llm.calls if c["kind"] == "paint"]
    assert len(paints) == 1 and paints[0]["prompt"] == prompt and paints[0]["images"] == 0  # no house brief, no style sheets
    after = images(client, project)["img2"]
    assert after["provider"] == raster.PROVIDER and source(client, after)["text"] == prompt
    stored = row(services, diagram)
    assert stored.edits == [] and (raster.load(stored.spec) or {}).get("look") == "editorial"
    assert next(v for v in after["history"] if v["current"])["how"] == EDITED_SOURCE


def test_source_is_refused_while_the_image_is_being_drawn(client: TestClient, sample_docx: bytes, services: Services) -> None:
    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    text = source(client, diagram)["text"]
    with Session(services.engine) as session:
        busy = session.get(ProjectImage, diagram["id"])
        assert busy is not None
        busy.status = "pending"
        session.add(busy)
        session.commit()
    assert client.put(f"/api/images/{diagram['id']}/source", json={"text": text.replace("Eval", "Check")}).status_code == 409
    assert client.get(f"/api/images/{diagram['id']}/source").status_code == 404  # nothing to show until it is drawn


def test_an_image_can_have_its_own_palette(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    chart = images(client, project)["img3"]
    mine = ["#0b3954", "#087e8b", "#bfd7ea", "#ff5a5f"]

    for bad in (["#0b3954", "#087e8b"], ["teal", "#087e8b", "#bfd7ea"]):
        assert client.put(f"/api/images/{chart['id']}/source", json={"palette": bad}).status_code == 422
    assert images(client, project)["img3"]["palette"] == []

    fake_llm.calls.clear()
    recolored = apply(client, chart, palette=mine)
    # Code colors a chart: the new palette is on the picture at once, with no model call.
    assert fake_llm.calls == [] and recolored["palette"] == mine and recolored["url"] != chart["url"]
    spec = client.get(f"/api/images/{chart['id']}/source/file").json()
    assert spec["config"]["range"]["category"] == mine

    # A redraw takes this image's colors in the request too (with or without Freeform) and draws it in them.
    diagram = images(client, project)["img2"]
    assert not any(color in client.get(f"/api/images/{diagram['id']}/svg").text.lower() for color in mine)
    redraw(client, diagram, improve=False, palette=mine)
    assert images(client, project)["img2"]["palette"] == mine
    assert any(color in client.get(f"/api/images/{diagram['id']}/svg").text.lower() for color in mine)
    # An empty list goes back to the post's colors.
    assert apply(client, chart, palette=[])["palette"] == []
    assert client.post(f"/api/images/{diagram['id']}/redraw", json={"palette": ["#12"]}).status_code == 422
    # The colors belong to the version: bringing back the picture from before them brings back the post's colors.
    assert client.post(f"/api/images/{diagram['id']}/revert", json={"index": 0}).json()["palette"] == []


def test_freeform_turns_the_house_rules_off_for_one_image(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    hero = images(client, project)["hero"]
    assert hero["freeform"] is False and hero["aspects"] == []  # the opening image is locked to 16:9

    fake_llm.calls.clear()
    redraw(client, hero, improve=False, freeform=True, note="put the title in the picture")
    free = images(client, project)["hero"]
    assert free["freeform"] is True and free["aspects"]  # the lock lifts: the author may choose its shape
    drawing = next(c for c in fake_llm.calls if c["task"].startswith("opening") and c["task"].endswith("drawing"))
    assert "FREEFORM" in drawing["prompt"] and "put the title in the picture" in drawing["prompt"]
    # The judge is told not to mark it down for breaking the house style.
    judges = [c for c in fake_llm.calls if "judge" in c["task"]]
    assert all("house style rules off" in c["prompt"] for c in judges if c["task"] == "image sheet judge")

    # It stays on for the image until the author turns it off; an Edit can turn it off again.
    redraw(client, hero, improve=False)
    assert images(client, project)["hero"]["freeform"] is True
    job = client.post(f"/api/images/{hero['id']}/edit", json={"instruction": "make the sun bigger", "freeform": False}).json()
    assert job["status"] == "succeeded", job
    locked = images(client, project)["hero"]
    assert locked["freeform"] is False and locked["aspects"] == []


def test_a_freeform_diagram_edit_goes_freehand(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    fake_llm.calls.clear()
    job = client.post(f"/api/images/{diagram['id']}/edit", json={"instruction": "add a hand-drawn cloud above it", "freeform": True}).json()
    assert job["status"] == "succeeded", job
    edit = next(c for c in fake_llm.calls if c["task"] == "diagram image edit")
    assert "<svg" in edit["prompt"] and "FREEFORM" in edit["prompt"]  # the laid-out drawing, not the template's slots
    after = images(client, project)["img2"]
    assert after["provider"] == "claude-svg" and after["source"]["kind"] == "svg"


def test_freeform_lints_nothing_but_safety() -> None:
    crowded = "".join(f'<rect x="{i % 40 * 20}" y="{i // 40 * 20}" width="9" height="9" fill="#12ab34"/>' for i in range(600))
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900">{crowded}<text x="20" y="20">Words</text></svg>'
    allowed = scheme("inferno", "white").allowed
    strict = lint(svg, size=(1600, 900), allowed_colors=houserules.allowed(allowed), safe_band=(270, 630))
    assert strict.problems and "#12ab34" not in strict.svg  # too many shapes, words out of the band, colors snapped
    with houserules.using(freeform=True):
        free = lint(svg, size=(1600, 900), allowed_colors=houserules.allowed(allowed), safe_band=(270, 630))
    assert not free.problems and "#12ab34" in free.svg


def test_kept_colors_pass_the_snap_and_an_edit_is_not_snapped() -> None:
    allowed = scheme("inferno", "white").allowed
    assert houserules.allowed(allowed) == tuple(allowed)
    with houserules.using(kept_colors=["#0F0", "not a color", GREEN]):
        assert houserules.allowed(allowed)[-1] == GREEN and len(houserules.allowed(allowed)) == len(allowed) + 1
        with houserules.editing():
            assert houserules.allowed(allowed) == ()  # the edit's own colors are only known once it is drawn
        assert houserules.allowed(allowed)[-1] == GREEN
    assert houserules.named_in("make the arrows #FF7A00 and the box #0f0") == ["#ff7a00", GREEN]


def test_an_edit_survives_the_next_redraw_with_its_colors(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, services: Services
) -> None:
    project = make_post(client, sample_docx)
    hero = images(client, project)["hero"]
    job = client.post(f"/api/images/{hero['id']}/edit", json={"instruction": f"make the sun {GREEN}"}).json()
    assert job["status"] == "succeeded", job
    edited = images(client, project)["hero"]
    assert GREEN in edited["kept_colors"]  # a color the author asked for is kept

    fake_llm.calls.clear()
    redraw(client, hero, improve=False)
    drawing = next(c for c in fake_llm.calls if c["task"].startswith("opening") and c["task"].endswith("drawing"))
    # The redraw is told to keep the edit and its color; the snap then lets that color through.
    assert f"make the sun {GREEN}" in drawing["prompt"] and "kept exactly as they are" in drawing["prompt"]
    after = images(client, project)["hero"]
    assert GREEN in after["kept_colors"] and f"make the sun {GREEN}" in row(services, hero).edits
    # Another idea starts over: the color belonged to the edited picture.
    redraw(client, hero, rethink=True)
    assert images(client, project)["hero"]["kept_colors"] == []


def test_an_edited_chart_keeps_the_posts_colors(client: TestClient, sample_docx: bytes, services: Services) -> None:
    project = make_post(client, sample_docx)
    chart = images(client, project)["img3"]
    before = client.get(f"/api/images/{chart['id']}/source/file").json()["config"]["range"]["category"]
    job = client.post(f"/api/images/{chart['id']}/edit", json={"instruction": "sort the bars"}).json()
    assert job["status"] == "succeeded", job
    # The edit is drawn in the post's own scheme (it used to fall back to the default ramp).
    seen: list[object] = []
    real = services.images.body.design

    async def spy(*args: object, **kwargs: object):  # type: ignore[no-untyped-def]
        seen.append(kwargs.get("scheme"))
        return await real(*args, **kwargs)  # type: ignore[arg-type]

    services.images.body.design = spy  # type: ignore[method-assign]
    job = client.post(f"/api/images/{chart['id']}/edit", json={"instruction": "bolder title"}).json()
    assert job["status"] == "succeeded", job
    assert seen and seen[0] is not None and list(seen[0].chart_colors) == before  # type: ignore[attr-defined]


def test_picking_a_finalist_keeps_each_ones_own_edits(client: TestClient, sample_docx: bytes, services: Services) -> None:
    project = make_post(client, sample_docx)
    hero = images(client, project)["hero"]
    assert len(hero["finalists"]) >= 2
    job = client.post(f"/api/images/{hero['id']}/edit", json={"instruction": "make the sun bigger"}).json()
    assert job["status"] == "succeeded", job
    edited = images(client, project)["hero"]
    mine = next(f for f in edited["finalists"] if f["current"])
    other = next(f for f in edited["finalists"] if not f["current"])

    assert client.post(f"/api/images/{hero['id']}/pick", json={"index": other["index"]}).status_code == 200
    assert row(services, hero).edits == []  # the other finalist was never edited
    assert client.post(f"/api/images/{hero['id']}/pick", json={"index": mine["index"]}).status_code == 200
    assert row(services, hero).edits == ["make the sun bigger"]  # coming back brings the edit chain with it


def test_long_notes_and_instructions_are_accepted(client: TestClient, sample_docx: bytes) -> None:
    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    long = "Keep the boxes in a row. " * 70  # about 1,750 characters
    assert client.post(f"/api/images/{diagram['id']}/edit", json={"instruction": long}).json()["status"] == "succeeded"
    assert client.post(f"/api/images/{diagram['id']}/redraw", json={"note": long, "improve": False}).json()["status"] == "succeeded"
    assert client.post(f"/api/images/{diagram['id']}/redraw", json={"note": "x" * 2001}).status_code == 422


SVG_UPLOAD = (
    b'<?xml version="1.0"?><svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 400 300">'
    b'<script>alert(1)</script><rect width="400" height="300" fill="#123456"/><circle cx="200" cy="150" r="80" fill="#abcdef"/></svg>'
)


def test_an_uploaded_svg_stays_a_vector(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM) -> None:
    project = make_post(client, sample_docx)
    diagram = images(client, project)["img2"]
    response = client.post(f"/api/images/{diagram['id']}/upload", files={"file": ("mine.svg", SVG_UPLOAD, "image/svg+xml")})
    assert response.status_code == 200, response.text
    mine = response.json()
    assert mine["provider"] == "upload" and mine["has_svg"] and mine["source"]["kind"] == "svg"
    kept = source(client, mine)["text"]
    assert "#abcdef" in kept and "<script" not in kept  # its sanitized source is kept beside the PNG
    assert "#abcdef" in client.get(f"/api/images/{diagram['id']}/svg").text  # and downloads as SVG again

    # Edited by hand it is still the author's own picture.
    fake_llm.calls.clear()
    edited = apply(client, mine, kept.replace("#abcdef", "#fedcba"))
    assert calls_besides_sync(fake_llm) == [] and edited["provider"] == "upload" and edited["url"] != mine["url"]
    assert "#fedcba" in source(client, edited)["text"]

    # An Edit changes the drawing itself (its SVG), not a recreation from the pixels.
    fake_llm.calls.clear()
    job = client.post(f"/api/images/{diagram['id']}/edit", json={"instruction": "make the circle bigger"}).json()
    assert job["status"] == "succeeded", job
    edit = next(c for c in fake_llm.calls if c["task"] == "diagram image edit")
    assert "#fedcba" in edit["prompt"] and edit.get("images", 0) in (0, None)
    after = images(client, project)["img2"]
    assert after["provider"] == "claude-svg" and after["source"]["kind"] == "svg"

    # A photo has no source to show.
    photo = client.post(f"/api/images/{diagram['id']}/upload", files={"file": ("mine.png", png_bytes(), "image/png")}).json()
    assert photo["source"] is None and not photo["has_svg"]
    assert client.get(f"/api/images/{diagram['id']}/source").status_code == 404


def test_an_edit_of_an_uploaded_photo_changes_its_pixels_when_chatgpt_can_paint(
    client: TestClient, sample_docx: bytes, fake_llm: FakeLLM
) -> None:
    project = make_post(client, sample_docx)
    chart = images(client, project)["img3"]
    client.post(f"/api/images/{chart['id']}/upload", files={"file": ("mine.png", png_bytes(), "image/png")})
    fake_llm.painter = True
    fake_llm.calls.clear()
    job = client.post(f"/api/images/{chart['id']}/edit", json={"instruction": "blur the customer names"}).json()
    assert job["status"] == "succeeded", job
    paints = [c for c in fake_llm.calls if c["kind"] == "paint"]
    # GPT is shown the picture and asked for that change only: no recreation as a chart, no house restyle.
    assert len(paints) == 1 and paints[0]["images"] == 1
    assert "blur the customer names" in paints[0]["prompt"] and "not a new picture" in paints[0]["prompt"]
    assert "chart image design" not in fake_llm.tasks()
    assert images(client, project)["img3"]["provider"] == raster.PROVIDER


def test_a_redraw_of_an_edited_painting_starts_from_the_picture_on_show() -> None:
    base = "Subject: a lighthouse."
    plain, shown = raster.change_request(base, note="bolder", kept=("make it night",))
    assert shown == [] and "Redraw note: bolder" in plain
    with raster.starting_from(png_bytes()):
        text, shown = raster.change_request(base, note="bolder", kept=("make it night",))
        assert [a.role for a in shown] == ["current"]
        assert "make it night" in text and "starting point" in text and "bolder" in text
        # A painting nobody edited is still painted fresh from its brief.
        assert raster.change_request(base, note="bolder")[1] == []


@pytest.mark.parametrize("slot", ["img2", "img3", "hero", "meme"])
def test_applying_the_source_unchanged_changes_nothing(client: TestClient, sample_docx: bytes, fake_llm: FakeLLM, slot: str) -> None:
    project = make_post(client, sample_docx)
    image = images(client, project)[slot]
    fake_llm.calls.clear()
    same = apply(client, image, source(client, image)["text"])
    assert fake_llm.calls == [] and same["url"] == image["url"] and len(same["history"]) == len(image["history"])


def test_a_minified_svg_is_shown_one_element_per_line_and_draws_the_same() -> None:
    words = '<text x="10" y="20">Ship <tspan font-weight="700">it</tspan><tspan> now</tspan></text>'
    rects = '<rect width="9" height="9"/>' * 60
    minified = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900"><g>{rects}</g>{words}</svg>'
    shown = _readable_svg(minified)
    assert shown.count("\n") > 60 and max(len(line) for line in shown.splitlines()) < 200
    # Tags inside a text element stay on one line: a break there would be drawn as a space.
    assert words in shown
    assert shown.replace("\n", "") == minified
    # An SVG that already has lines is left as the author wrote it.
    assert _readable_svg(shown) == shown
