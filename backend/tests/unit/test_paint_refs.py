"""What GPT is shown with a painting: the brief's sections, the pictures attached and the author's style sheets."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images import paint_refs, raster
from inferno_ghostwriter.images.memes.settings import KIT_FOLDER as MEME_KIT_FOLDER
from inferno_ghostwriter.images.memes.settings import SHEET as MEME_KIT_SHEET
from inferno_ghostwriter.images.palettes import luminance, scheme


def _png(size: tuple[int, int], colour: str = "#f98e09") -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, colour).save(out, format="PNG")
    return out.getvalue()


def _library(root: Path) -> Path:
    """A tiny reference library laid out like the author's: the kit sheets, data art and a cheat sheet."""
    kit = root / paint_refs.KIT_FOLDER
    kit.mkdir(parents=True)
    (kit / paint_refs.KIT_SHEET).write_bytes(_png((1536, 1024)))
    (kit / "Chartoon character Meme Kit.png").write_bytes(_png((1536, 1024)))  # real likenesses: never shown
    (root / MEME_KIT_FOLDER).mkdir(exist_ok=True)
    (root / MEME_KIT_FOLDER / MEME_KIT_SHEET).write_bytes(_png((1536, 1024), "#3b0f70"))
    (root / "Data Art").mkdir()
    (root / "Data Art" / "Gradient Art.png").write_bytes(_png((1200, 800), "#000004"))
    (root / "Cheatsheets").mkdir()
    (root / "Cheatsheets" / "Data Visualization Cheat Sheet.png").write_bytes(_png((1600, 2000), "#ffffff"))
    return root


def _settings(root: Path | None, *, style_refs: bool = True) -> Settings:
    settings = Settings(image_reference_dir=root or Path("no-such-library"))
    settings.secondary.images.style_refs = style_refs
    return settings


def test_each_look_is_shown_its_own_style_sheet(tmp_path: Path) -> None:
    settings = _settings(_library(tmp_path))
    comic = paint_refs.for_painting(settings, "comic", cast_kind="dog")
    assert [a.role for a in comic] == ["house_style", "house_style"]
    assert "[person]" in comic[0].source and "[dog]" in comic[1].source  # mostly people; the dog adds its own panel
    assert [a.source for a in paint_refs.for_painting(settings, "comic")] == [f"{paint_refs.KIT_SHEET} [person]"]

    glow = paint_refs.for_painting(settings, "glow", seed="post")
    assert [(a.role, a.source) for a in glow] == [("house_style", "Gradient Art.png")]

    (cheat,) = paint_refs.for_painting(settings, "cheat_sheet")
    assert cheat.role == "layout" and max(Image.open(io.BytesIO(cheat.png)).size) <= paint_refs.LAYOUT_SIDE

    meme = paint_refs.for_painting(settings, "meme", meme_format="nope_yep")
    assert [a.role for a in meme] == ["setting", "house_style"] and len(meme) <= paint_refs.MAX_LIBRARY
    assert paint_refs.for_painting(settings, "editorial") == [] and paint_refs.for_painting(settings, "icon") == []


def test_a_homage_of_a_famous_meme_is_shown_its_original_first(tmp_path: Path) -> None:
    root = _library(tmp_path)
    (root / "Meme").mkdir()
    (root / "Meme" / "Drake Hotline Bling.png").write_bytes(_png((800, 800), "#fcffa4"))
    (root / "Data Viz Jokes").mkdir()
    (root / "Data Viz Jokes" / "Drake as a bar chart.png").write_bytes(_png((800, 800)))
    settings = _settings(root)
    # Only when the brief names its original: the description-only retry and every other look never see it.
    assert [a.role for a in paint_refs.for_painting(settings, "meme", meme_format="nope_yep")] == ["setting", "house_style"]
    shown = paint_refs.for_painting(settings, "meme", meme_format="nope_yep", composition=True)
    assert [a.role for a in shown] == ["composition", "setting", "house_style"] and shown[0].source == "Drake Hotline Bling.png"
    assert len(shown) <= paint_refs.MAX_WITH_ORIGINAL and max(Image.open(io.BytesIO(shown[0].png)).size) <= paint_refs.STYLE_SIDE
    # A format with no original on file is painted from its written scene alone, and style sheets can be turned off.
    assert "composition" not in [a.role for a in paint_refs.for_painting(settings, "meme", meme_format="gru_plan", composition=True)]
    assert paint_refs.for_painting(settings, "comic", meme_format="nope_yep", composition=True)[0].role == "house_style"
    assert paint_refs.for_painting(_settings(root, style_refs=False), "meme", meme_format="nope_yep", composition=True) == []
    # The brief tells GPT what the original is for.
    listed = raster.attached("Subject: x", shown)
    assert "1. the original meme: match its composition" in listed and "never trace it" in listed


def test_style_sheets_are_optional(tmp_path: Path) -> None:
    assert paint_refs.for_painting(_settings(None), "comic") == []  # no library
    assert paint_refs.for_painting(_settings(_library(tmp_path), style_refs=False), "glow") == []
    # The pose sheet (real people's likenesses) is never shown, whatever asks for it.
    assert paint_refs.load_crop(tmp_path / paint_refs.KIT_FOLDER / "Chartoon character Meme Kit.png") is None


def test_the_brief_has_labelled_sections_and_house_looks() -> None:
    light = scheme("inferno", "white")
    brief = raster.prompt_for(
        "A team ships a model",
        shape="3:2 landscape",
        look="comic",
        scheme=light,
        style="risograph print",
        motif="a small flame",
        taste="warm, human, a little absurd",
        cast="The main character is a cat.",
        art_direction="low angle, morning light",
    )
    for line in (
        "Subject: A team ships a model",
        "Aspect ratio: 3:2 landscape.",
        "Look: risograph print",
        "Rules: ",
        "Characters: The main character is a cat.",
    ):
        assert line in brief
    assert "Brand motif to weave in: a small flame" in brief and "Art direction: low angle, morning light" in brief
    assert "warm, human" in brief and f"background {light.bg}" in brief

    # Data art keeps its own look and the post's surface (dark or light), is rich in colour and has no characters.
    glow = raster.prompt_for("A pipeline", shape="3:2 landscape", look="glow", scheme=light, style="risograph print")
    assert "Premium data art" in glow and "where it fits this look: risograph print" in glow and "Characters:" not in glow
    assert "made only of data marks" in glow and "no drawn objects" in glow
    assert glow.split("background ")[-1].rstrip(".") == light.bg
    dark = raster.prompt_for("A pipeline", shape="3:2 landscape", look="glow", scheme=scheme(light.ramp_id, "near_black"))
    assert luminance(dark.split("background ")[-1].rstrip(".")) < 0.2
    # Two colour families and the accent code-drawn data art uses, never one hue.
    assert "a second family for depth and contrast: " in glow and "the one focal accent: #" in glow
    assert all(colour in glow for colour in (light.ramp[0], light.ramp[-1], light.partner[-1]))

    assert raster.look_for("data_art") == "glow" and raster.look_for("cheat_sheet") == "cheat_sheet"
    assert raster.look_for("illustration", characters=True) == "comic" and raster.look_for("illustration") == "editorial"


def test_attachments_say_what_each_picture_is_for() -> None:
    library = [raster.Attachment(b"kit", "house_style", "kit"), raster.Attachment(b"set", "setting", "set")]
    text, shown = raster.change_request("Subject: x", reference=b"mine", library=library)
    assert [a.role for a in shown] == ["author_style", "house_style", "setting"] and text == "Subject: x"

    # A change shows only the current picture (and the author's reference): it already carries the style.
    text, shown = raster.change_request("Subject: x", note="make it night", current=b"now", reference=b"mine", library=library)
    assert [a.role for a in shown] == ["current", "author_style"] and text.endswith("keep everything else exactly as it is: make it night")

    listed = raster.attached("Subject: x", shown)
    assert "Attached pictures, in order:\n1. the current picture" in listed and "2. the author's style reference" in listed
    assert raster.attached("Subject: x", []) == "Subject: x"


async def test_paint_sends_the_pictures_and_logs_the_brief() -> None:
    llm = FakeLLM()
    llm.painter = True
    log: list[dict] = []
    token = raster.paint_log.set(log)
    try:
        shown = [raster.Attachment(_png((32, 32)), "house_style", "kit")]
        painted = await raster.paint(llm, "Subject: x\nAspect ratio: 1:1 square.", attachments=shown)
    finally:
        raster.paint_log.reset(token)
    assert painted is not None and llm.calls[-1]["images"] == 1
    assert "1. a house style sheet" in llm.calls[-1]["prompt"]
    assert log and log[0]["attachments"] == [("house_style", "kit")]
