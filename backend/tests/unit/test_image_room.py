"""The shared image room: pitch, draw candidates, judge, refine, keep finalists (memes, openers and in-body images)."""

from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pytest
from PIL import Image
from pydantic import BaseModel

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import DRAFT, FakeLLM
from inferno_ghostwriter.images import ImageProviderError, likeness, raster
from inferno_ghostwriter.images.body import BodyContext, BodyRoom
from inferno_ghostwriter.images.judge import SheetScore, SheetVerdict, alt_from, judge_sheet, rank_pitches, rejudge
from inferno_ghostwriter.images.memes import ArtDirection, MemeContext, MemeMaker, load_state, scenes
from inferno_ghostwriter.images.memes.formats import get_format, menu
from inferno_ghostwriter.images.opening.room import OpeningContext, OpeningRoom
from inferno_ghostwriter.images.opening.room import load_state as load_opening_state
from inferno_ghostwriter.images.opening.styles import STYLES
from inferno_ghostwriter.images.references import MEME_REFERENCES, ReferenceLibrary, load_png
from inferno_ghostwriter.images.specs import SvgSpec
from inferno_ghostwriter.images.story import anchored, deal, moments
from inferno_ghostwriter.llm import LLMError
from inferno_ghostwriter.llm.base import LLMImagesUnsupportedError
from inferno_ghostwriter.llm.router import image_model

POST = MemeContext(title="Pie Charts Are Lame", markdown="# Pie Charts Are Lame\n\nUse bars.", voice_profile="", brief="Closing laugh")
ART = ArtDirection(visual_style="flat vector")


class NoEyesLLM(FakeLLM):
    """A connection that cannot show Claude an image (like headless Claude Code)."""

    async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
        if kwargs.get("images"):
            raise LLMImagesUnsupportedError()
        return await super().structured(task=task, schema=schema, **kwargs)


class FixingLLM(FakeLLM):
    """The picture judge prefers the third candidate and asks every candidate for a fix."""

    async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
        if schema is SheetVerdict:
            self.calls.append({"kind": "structured", "task": task, "prompt": kwargs["prompt"], "images": len(kwargs.get("images") or [])})
            count = len(kwargs.get("images") or [])
            return SheetVerdict.model_validate(
                {
                    "scores": [
                        {"candidate": i, "reads_as": f"picture {i}", "score": 9 if i == 2 else 5, "fidelity": 0, "fix": "Shorter words"}
                        for i in range(count)
                    ],
                    "why": "The third one lands.",
                }
            )
        return await super().structured(task=task, schema=schema, **kwargs)


# -- the judge -------------------------------------------------------------------------------------------------------


async def test_the_pitch_judge_ranks_with_vetoes_and_never_fails_an_image() -> None:
    ranking = await rank_pitches(FakeLLM(), Settings(), context="c", candidates=["a", "b", "c"])
    assert ranking is not None and ranking.order() == [0, 1, 2] and ranking.entry(0)["vetoed"] is False

    class Down(FakeLLM):
        async def structured(self, **kwargs: Any) -> Any:
            raise LLMError("down")

    assert await rank_pitches(Down(), Settings(), context="c", candidates=["a"]) is None
    assert await judge_sheet(NoEyesLLM(), Settings(), context="c", candidates=["a", "b"], pngs=[b"x", b"y"]) is None
    # One picture is judged too: nothing ships unscored.
    llm = FakeLLM()
    single = await judge_sheet(llm, Settings(), context="c", candidates=["a"], pngs=[b"x"])
    assert single is not None and len(single.scores) == 1 and single.reads_as[0] and llm.tasks() == ["image sheet judge"]
    assert await judge_sheet(llm, Settings(), context="c", candidates=[], pngs=[]) is None


def _png(color: str, size: tuple[int, int] = (160, 90)) -> bytes:
    import io

    out = io.BytesIO()
    Image.new("RGB", size, color).save(out, format="PNG")
    return out.getvalue()


@pytest.mark.usefixtures("judge_in_order")
async def test_a_refined_picture_is_judged_against_the_one_before_its_fix() -> None:
    class Worse(FakeLLM):
        async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
            if schema is SheetVerdict:
                self.calls.append({"task": task, "prompt": kwargs["prompt"], "images": len(kwargs.get("images") or [])})
                return SheetVerdict(
                    scores=[
                        SheetScore(candidate=0, reads_as="a clean loop", score=7, fix=""),
                        SheetScore(candidate=1, reads_as="a cluttered loop", score=4, fix="Fewer labels"),
                    ],
                    why="The first is cleaner.",
                )
            return await super().structured(task=task, schema=schema, **kwargs)

    llm = Worse()
    verdict = await rejudge(llm, Settings(), context="c", candidate="A loop", fix="More labels", before=_png("red"), after=_png("blue"))
    assert verdict is not None and not verdict.keep_after and verdict.score == 7 and verdict.reads_as == "a clean loop"
    assert llm.calls[-1]["task"] == "image refine judge" and llm.calls[-1]["images"] == 2
    # Blind: the judge is not told what changed or which picture carries its own fix.
    assert "More labels" not in llm.calls[-1]["prompt"] and "after the change" not in llm.calls[-1]["prompt"]
    # A tie keeps the refined picture: the judge asked for that change.
    tie = await rejudge(FixingLLM(), Settings(), context="c", candidate="A loop", fix="x", before=_png("red"), after=_png("blue"))
    assert tie is not None and tie.keep_after


async def test_the_opening_sheet_adds_a_feed_size_strip() -> None:
    llm = FixingLLM()
    await judge_sheet(llm, Settings(), context="c", candidates=["a", "b"], pngs=[_png("red"), _png("blue")], feed=True)
    assert llm.calls[-1]["images"] == 3 and "feed size (300px" in llm.calls[-1]["prompt"]


def test_alt_text_comes_from_what_the_judge_saw() -> None:
    assert alt_from("A loop of four steps.", "Designer alt") == "A loop of four steps."
    assert alt_from("", "Designer alt") == "Designer alt"
    meme_alt = "Drake meme. Text: pie / bars."
    assert alt_from("A man waves off pie charts.", meme_alt, words=True) == "A man waves off pie charts. Text: pie / bars."


@pytest.mark.usefixtures("judge_in_order")
async def test_the_sheet_judge_sees_references_first_and_blends_fidelity() -> None:
    llm = FixingLLM()
    sheet = await judge_sheet(
        llm,
        Settings(),
        context="c",
        candidates=["a", "b", "c"],
        pngs=[b"1", b"2", b"3"],
        references=[b"r"],
        reference_note="the original memes",
    )
    assert sheet is not None and sheet.order()[0] == 2 and sheet.fixes[0] == "Shorter words"
    call = llm.calls[-1]
    assert call["images"] == 4 and "first 1 attached image(s) are REFERENCES" in call["prompt"]


# -- memes -----------------------------------------------------------------------------------------------------------


async def test_a_fresh_meme_draws_six_candidates_and_keeps_three_finalists() -> None:
    llm = FakeLLM()
    meme = await MemeMaker(llm, Settings()).make("", POST, ART)
    state = load_state(meme.spec)
    assert state and len(state["concepts"]) == 6 and len(meme.finalists) == 3
    tasks = llm.tasks()
    assert tasks[:3] == ["meme ideas", "image pitch judge", "image sheet judge"] and not any(t.startswith("meme build") for t in tasks)
    assert "Pitch 6 distinct concepts" in llm.calls[0]["prompt"] and "Angle cards" in llm.calls[0]["prompt"]
    # Each finalist is a whole meme with its own chosen pitch, so swapping costs nothing.
    chosen = [load_state(f.spec)["chosen"] for f in meme.finalists]  # type: ignore[index]
    assert len(set(chosen)) == 3 and meme.finalists[0].spec == meme.spec and meme.finalists[0].reads_as


@pytest.mark.usefixtures("judge_in_order")
async def test_the_judges_favourite_wins_and_its_fix_is_applied_by_restaging() -> None:
    llm = FixingLLM()
    meme = await MemeMaker(llm, Settings()).make("", POST, ART)
    state = load_state(meme.spec)
    # The judge's favourite is the third picture drawn, whichever pitch that was.
    assert state and state["chosen"] == state["review"]["candidates"][2] and meme.score == 9
    # A winner that already scores 9 is shown as drawn: no restage call.
    assert not any(c["task"].startswith("meme edit") for c in llm.calls)
    llm = FixingLLM()
    await MemeMaker(llm, Settings(image_refine_below=10)).make("", POST, ART)
    restages = [c for c in llm.calls if c["task"].startswith("meme edit")]
    # Only the winner may be refined (and only when its format is staged), never the runners-up.
    assert len(restages) <= 1 and all("Shorter words" in c["prompt"] for c in restages)


async def test_without_eyes_the_pitch_order_stands_and_finalists_are_still_offered() -> None:
    meme = await MemeMaker(NoEyesLLM(), Settings()).make("", POST, ART)
    state = load_state(meme.spec)
    assert state and state["chosen"] == 0 and state["review"]["skipped"] and len(meme.finalists) == 3


async def test_stored_pitches_and_redraws_need_no_pitching_call() -> None:
    llm = FakeLLM()
    maker = MemeMaker(llm, Settings())
    first = await maker.make("", POST, ART, meme_format="terminal")
    llm.calls.clear()
    picked = await maker.make(first.spec, POST, ART, concept_index=3)
    assert load_state(picked.spec)["chosen"] == 3 and llm.calls == []  # type: ignore[index]
    with pytest.raises(ImageProviderError):
        await maker.make(first.spec, POST, ART, concept_index=40)
    reworded = await maker.reword(picked.spec, {"out3": "fatal: nobody owns this chart"}, ART)
    assert "nobody owns this chart" in reworded.alt and llm.calls == []
    # A remix redraw sends the critique to the meme by restaging its words.
    remixed = await maker.make(first.spec, POST, ArtDirection(visual_style="x", note="angrier"), redraw=True)
    assert load_state(remixed.spec) and "The author asked: angrier" in llm.calls[-1]["prompt"]


async def test_an_opening_meme_is_drawn_once_without_finalists() -> None:
    llm = FakeLLM()
    meme = await MemeMaker(llm, Settings()).make("", MemeContext(**{**POST.__dict__, "position": "opening"}), ART, finalists=False)
    assert meme.finalists == [] and "image sheet judge" not in llm.tasks()


# -- the opening room ------------------------------------------------------------------------------------------------


def opening_context(**changes: Any) -> OpeningContext:
    base = OpeningContext(
        title="Pie Charts Are Lame",
        markdown=DRAFT,
        voice_profile="",
        brief="Thumbnail",
        hook="Admit to hating pie charts.",
        humor=5,
        suggested=("cheat_sheet", "editorial", "data_art"),
        eligible=tuple(s.id for s in STYLES),
    )
    return OpeningContext(**{**base.__dict__, **changes})


async def test_a_fresh_opener_builds_candidates_judges_them_and_keeps_finalists() -> None:
    llm = FakeLLM()
    room = OpeningRoom(llm, Settings(), MemeMaker(llm, Settings()))
    result = await room.make("", opening_context(), ART)
    state = load_opening_state(result.spec)
    assert state is not None and state["mode"] == "auto" and len(state["concepts"]) == 6
    styles = [c["style"] for c in state["concepts"]]
    assert styles.count("editorial") >= 2 and "data_art" in styles
    assert all({"total", "vetoed", "note"} <= set(c["panel"]) for c in state["concepts"])
    tasks = llm.tasks()
    assert tasks[:2] == ["opening ideas", "image pitch judge"] and "image sheet judge" in tasks
    assert len(state["review"]["candidates"]) >= 3 and len(result.finalists) == 3
    assert "Angle cards" in llm.calls[0]["prompt"] and "Pitch exactly 6" in llm.calls[0]["prompt"]


@pytest.mark.usefixtures("judge_in_order")
async def test_data_art_is_drawn_in_three_takes_from_one_call_and_the_judge_picks() -> None:
    from inferno_ghostwriter.images.opening.room import ART_VARIANTS

    class LikesTheLastTake(FakeLLM):
        """The picture judge scores the last candidate highest: a take code drew, not the model's own settings."""

        async def structured(self, **kwargs: Any) -> Any:
            out = await super().structured(**kwargs)
            if kwargs["task"] == "image sheet judge":
                scores = [s.model_copy(update={"score": 9 if s.candidate == len(out.scores) - 1 else 5}) for s in out.scores]
                return out.model_copy(update={"scores": scores})
            return out

    llm = LikesTheLastTake()
    room = OpeningRoom(llm, Settings(), MemeMaker(llm, Settings()))
    result = await room.make("", opening_context(style="data_art"), ART)
    state = load_opening_state(result.spec)
    assert state is not None and state["style"] == "data_art" and result.provider == "claude-art"
    tasks = llm.tasks()
    builds = tasks.count("opening data art")
    assert builds >= 1
    sheet = next(c for c in llm.calls if c["task"] == "image sheet judge")
    # Every build came with its other takes, drawn by code: more pictures on the sheet, no more model calls.
    assert f"take {ART_VARIANTS} of the same idea" in sheet["prompt"]
    assert sheet["images"] >= builds * ART_VARIANTS
    # The pitch named an engine and every take kept it; the winner is a take the model did not set itself.
    pitched = {c["engine"] for c in state["concepts"]}
    assert pitched == {"bar_city"} and state["art"]["engine"] == "bar_city"
    assert state["art"]["seed"] != 7 and state["art"]["colour"] == "turbo"
    # The review lists each concept once, and the finalists show different ideas before other takes of one idea.
    assert len(state["review"]["candidates"]) == len(set(state["review"]["candidates"])) == builds
    chosen = [load_opening_state(f.spec)["chosen"] for f in result.finalists]  # type: ignore[index]
    assert len(set(chosen[:builds])) == min(builds, len(chosen))


async def test_a_redraw_or_a_picked_pitch_skips_the_room() -> None:
    llm = FakeLLM()
    room = OpeningRoom(llm, Settings(), MemeMaker(llm, Settings()))
    first = await room.make("", opening_context(), ART)
    llm.calls.clear()
    picked = await room.make(first.spec, opening_context(), ART, concept_index=1)
    assert picked.finalists == [] and "image sheet judge" not in llm.tasks() and "opening ideas" not in llm.tasks()


# -- in-body images --------------------------------------------------------------------------------------------------


def body_context(**changes: Any) -> BodyContext:
    base = BodyContext(
        kind="diagram",
        slot_id="img1",
        title="Pie Charts Are Lame",
        purpose="Show the four steps",
        brief="A four-step loop",
        visual_style="flat",
        brand="",
        image_guidance="",
        siblings="(none)",
        builds_on="",
        context=DRAFT[:2000],
        markdown=DRAFT,
    )
    return BodyContext(**{**base.__dict__, **changes})


async def test_an_in_body_image_gets_ideas_candidates_and_finalists() -> None:
    llm = FakeLLM()
    room = BodyRoom(llm, Settings())
    ideas = await room.pitch(body_context(), [], None)
    assert len(ideas["concepts"]) == 4 and all(c["kind"] == "diagram" for c in ideas["concepts"])
    drawn, index = await room.run(ideas, body_context(), None)
    assert index == 0 and ideas["tried"] == [0, 1]
    # The first idea fills a code diagram template; the second (no template) is designed as a slide. Code also draws
    # the filled pipeline as a list (no call), so the judge compares three pictures from two design calls.
    assert llm.tasks().count("slide design") == 1 and llm.tasks().count("diagram design") == 1
    assert "diagram image design" not in llm.tasks() and drawn.finalists[2].provider == "claude-slide"
    sheet = next(c for c in llm.calls if c["task"] == "image sheet judge")
    assert "(designed as a slide)" in sheet["prompt"] and "Slides: judge it as a slide" in sheet["prompt"]
    assert [f.layout for f in drawn.finalists] == ["Pipeline, in a row", "Pipeline, as a list", ""]
    assert next(c for c in llm.calls if c["task"] == "image sheet judge")["images"] == 3
    assert drawn.provider == "claude-diagram" and "image sheet judge" in llm.tasks()
    # Every room ranks its pitches, and the shipped alt text is what the judge saw in the picture.
    assert llm.tasks()[:2] == ["diagram image ideas", "image pitch judge"]
    assert drawn.alt == drawn.reads_as == "A clear, friendly picture of the post's point."


async def test_a_body_image_tries_its_other_ideas_before_failing_and_names_a_usage_limit() -> None:
    from unittest.mock import patch

    from inferno_ghostwriter.images.base import ImageProviderError
    from inferno_ghostwriter.llm.base import LLMLimitError

    llm = FakeLLM()
    room = BodyRoom(llm, Settings())
    ideas = await room.pitch(body_context(), [], None)
    real = room.draw
    calls: list[str] = []

    async def first_two_break(idea, ctx, variation, usage):  # type: ignore[no-untyped-def]
        calls.append(idea["concept"])
        if len(calls) <= 2:
            raise ImageProviderError("the design did not render")
        return await real(idea, ctx, variation, usage)

    with patch.object(room, "draw", side_effect=first_two_break):
        drawn, index = await room.run(ideas, body_context(), None)
    # Both picked candidates failed; the third idea drew instead of an error.
    assert index == 2 and drawn.png and len(calls) >= 3

    async def limited(idea, ctx, variation, usage):  # type: ignore[no-untyped-def]
        raise LLMLimitError("Your Claude plan's usage limit is reached.")

    ideas = await room.pitch(body_context(), [], None)
    with patch.object(room, "draw", side_effect=limited), pytest.raises(LLMLimitError, match="usage limit"):
        await room.run(ideas, body_context(), None)


async def test_every_room_reads_the_post_and_menus_from_the_cached_system_prompt() -> None:
    from inferno_ghostwriter.images.story import post_block

    llm = FakeLLM()
    memes = MemeMaker(llm, Settings())
    await OpeningRoom(llm, Settings(), memes).make("", opening_context(), ART)
    await memes.make("", MemeContext(**{**POST.__dict__, "markdown": DRAFT}), ART)
    room = BodyRoom(llm, Settings())
    await room.run(await room.pitch(body_context(), [], None), body_context(), None)
    block = post_block(DRAFT)
    sentence = "A friendly roast of everyone's favorite circle."  # never dealt as an angle card
    assert sentence in block.text
    for call in llm.calls:
        system = call["system"]
        # A 1h block never follows a 5m one, and the post is the last cached block, not in the prompt.
        ttls = [b.ttl for b in system if b.cache]
        assert ttls == sorted(ttls, key=lambda t: t != "1h"), call["task"]
        if call["task"] in ("opening ideas", "meme ideas", "diagram image ideas", "image pitch judge", "image sheet judge"):
            assert system[-1] == block, call["task"]
        if call["task"] in ("opening ideas", "meme ideas"):  # in-body prompts keep only the text around their slot
            assert sentence not in call["prompt"], call["task"]
    from inferno_ghostwriter.images.slides import icon_menu

    designs = [c for c in llm.calls if c["task"] == "slide design"]
    assert designs
    assert icon_menu() in designs[0]["system"][0].text and icon_menu() not in designs[0]["prompt"]


async def test_an_svg_that_fails_its_lint_gets_a_targeted_repair() -> None:
    class Sloppy(FakeLLM):
        async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
            if schema is SvgSpec:
                self.calls.append({"task": task, "prompt": kwargs["prompt"], "max_tokens": kwargs.get("max_tokens")})
                svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 900">'
                svg += '<rect x="0" y="0" width="1600" height="900" fill="#ffffff"/>'
                if "Repair this design" not in kwargs["prompt"]:
                    svg += "".join(f'<rect x="{i}" y="{i}" width="4" height="4" fill="#000004"/>' for i in range(900))
                return SvgSpec(svg=svg + "</svg>", alt="A loop", caption="Steps")
            return await super().structured(task=task, schema=schema, **kwargs)

    llm = Sloppy()
    drawn = await BodyRoom(llm, Settings()).draw({"kind": "screenshot", "concept": "x"}, body_context(kind="screenshot"), "", None)
    first, second = llm.calls
    assert drawn.provider == "claude-svg" and "Repair this design" in second["prompt"] and "<current>" in second["prompt"]
    assert second["max_tokens"] < first["max_tokens"] and "Pie Charts" not in second["prompt"]


def test_the_condensed_post_and_reference_pictures_are_memoized(tmp_path: Path) -> None:
    from inferno_ghostwriter.images.story import _condense, condense

    _condense.cache_clear()
    post = "## A\n\n" + "One sentence. " * 2000
    assert condense(post, 1000) == condense(post, 1000) and _condense.cache_info().hits == 1
    path = tmp_path / "ref.png"
    path.write_bytes(_png("red", (64, 64)))
    assert load_png([path], 32) == load_png([path], 32)


def with_share(share: float, *, meme: float | None = None, art: float | None = None, cheat: float | None = None) -> Settings:
    """Settings whose GPT painting shares are all ``share`` unless ``meme``, ``art`` or ``cheat`` say otherwise."""
    settings = Settings()
    images = settings.secondary.images
    images.native_share = share
    images.meme_share = share if meme is None else meme
    images.art_share = share if art is None else art
    images.cheat_share = share if cheat is None else cheat
    return settings


async def test_native_generation_replaces_drawing_for_a_slot_and_never_adds_a_rival() -> None:
    ctx = body_context(kind="illustration")

    # Claude only (GPT cannot generate): drawn as always.
    llm = FakeLLM()
    room = BodyRoom(llm, with_share(1))
    await room.run(await room.pitch(ctx, [], None), ctx, None)
    assert "raster image" not in llm.tasks() and "illustration image design" in llm.tasks()

    # GPT signed in but the share is 0: still drawn.
    llm = FakeLLM()
    llm.painter = True
    room = BodyRoom(llm, with_share(0))
    await room.run(await room.pitch(ctx, [], None), ctx, None)
    assert "raster image" not in llm.tasks() and "illustration image design" in llm.tasks()

    # Share 1: the slot is generated natively and Claude draws nothing for it (no rival alongside).
    llm = FakeLLM()
    llm.painter = True
    room = BodyRoom(llm, with_share(1))
    drawn, _ = await room.run(await room.pitch(ctx, [], None), ctx, None)
    assert llm.tasks().count("raster image") >= 1 and "illustration image design" not in llm.tasks()
    assert drawn.provider == "gpt-image" and (drawn.width, drawn.height) == (1536, 1024)
    paint_prompt = next(c["prompt"] for c in llm.calls if c["task"] == "raster image")
    assert "Never put any words" in paint_prompt and "Characters:" in paint_prompt and "No real person's likeness" in paint_prompt
    assert "Aspect ratio: 3:2 landscape." in paint_prompt and "ghost" not in paint_prompt.lower()
    # An edit of a native image generates again from its stored prompt, shown the current picture.
    edited = await room.repaint(drawn.spec, "make it night", drawn.png, None)
    assert edited.provider == "gpt-image" and llm.calls[-1]["images"] == 1 and "make it night" in llm.calls[-1]["prompt"]

    # Diagrams are never generated natively.
    llm.calls.clear()
    await room.run(await room.pitch(body_context(), [], None), body_context(), None)
    assert "raster image" not in llm.tasks()

    # A failed generation falls back to Claude drawing the same pitches.
    class Failing(FakeLLM):
        async def paint(self, prompt: str, *, images: list[bytes] | None = None, usage: Any = None) -> bytes:
            raise LLMError("no image")

    llm = Failing()
    llm.painter = True
    room = BodyRoom(llm, with_share(1))
    drawn, _ = await room.run(await room.pitch(ctx, [], None), ctx, None)
    assert drawn.provider != "gpt-image" and "illustration image design" in llm.tasks()


async def test_an_edit_of_an_edit_keeps_the_first_change() -> None:
    """GPT is shown the edited picture with the original brief: the brief must not pull it back to the original."""
    llm = FakeLLM()
    llm.painter = True
    room = BodyRoom(llm, with_share(1))
    ctx = body_context(kind="illustration")
    drawn, _ = await room.run(await room.pitch(ctx, [], None), ctx, None)
    first = await room.repaint(drawn.spec, "make it night", drawn.png, None)
    await room.repaint(first.spec, "add a moon", first.png, None, kept=("make it night",))
    prompt = llm.calls[-1]["prompt"]
    assert "add a moon" in prompt and "make it night" in prompt and "every one of them stays" in prompt
    text, shown = raster.change_request("Subject: a cat.", note="add a hat", current=b"png")
    assert "the picture wins" in text and [a.role for a in shown] == ["current"]


async def test_the_author_chooses_painted_or_drawn_per_job() -> None:
    llm = FakeLLM()
    llm.painter = True
    settings = with_share(0)
    assert not await raster.use_native(llm, settings, "img1")
    with image_model("claude", "paint"):  # Claude pitches, ChatGPT paints
        assert await raster.use_native(llm, settings, "img1")
    with image_model("codex", "draw"):  # ChatGPT designs, code draws
        assert not await raster.use_native(llm, with_share(1), "img1")
    with image_model("codex"):  # ChatGPT with no medium chosen paints, as before
        assert await raster.use_native(llm, settings, "img1")
    with image_model("gemini"):  # Gemini cannot paint, so it draws
        assert not await raster.use_native(llm, with_share(1), "img1")


async def test_an_opener_is_native_or_drawn_never_both() -> None:
    llm = FakeLLM()
    llm.painter = True
    opening = OpeningRoom(llm, with_share(0), MemeMaker(llm, with_share(0)))
    await opening.make("", opening_context(), ART)
    assert "raster image" not in llm.tasks()

    llm = FakeLLM()
    llm.painter = True
    opening = OpeningRoom(llm, with_share(1), MemeMaker(llm, with_share(1)))
    result = await opening.make("", opening_context(), ART)
    state = load_opening_state(result.spec)
    assert state is not None
    candidates = len(state["review"]["candidates"])
    # Each candidate is painted or drawn by its style (metaphors, data art and cheat sheets are painted), never both.
    assert 1 <= llm.tasks().count("raster image") <= candidates
    assert "opening editorial drawing" not in llm.tasks() and "opening data art" not in llm.tasks()
    if result.provider == "gpt-image":
        assert state["medium"] == "raster" and state["prompt"]


def painter(fail: bool = False) -> FakeLLM:
    class Failing(FakeLLM):
        async def paint(self, prompt: str, *, images: list[bytes] | None = None, usage: Any = None) -> bytes:
            raise LLMError("no image")

    llm = Failing() if fail else FakeLLM()
    llm.painter = True
    return llm


def paint_prompts(llm: FakeLLM) -> list[str]:
    return [c["prompt"] for c in llm.calls if c["task"] == "raster image"]


async def test_gpt_paints_a_famous_meme_whole_with_its_words() -> None:
    llm = painter()
    maker = MemeMaker(llm, with_share(0, meme=1))
    result = await maker.make("", POST, ART, meme_format="nope_yep")
    state = load_state(result.spec)
    assert state is not None and result.provider == "gpt-image" and state["painted"]["prompt"]
    prompts = paint_prompts(llm)
    assert 1 <= len(prompts) <= 3 and all("spell every word exactly" in p for p in prompts)
    # The brief names the meme as the internet knows it and carries the original's whole scene, role by role.
    first = prompts[0]
    assert "A meme in the 'Drake Hotline Bling' format" in first and scenes.NAMED_MARK in first
    for part in (
        "Setting:",
        "Light:",
        "Who is in it:",
        "Who does what, beat by beat:",
        "What must stay exactly",
        "Ways a recreation fails",
    ):
        assert part in first, part
    assert "- Top row, left half (" in first and "- Bottom row, left half (" in first and "orange-red bomber jacket" in first
    assert "The remix, the one change from the original: A tiny bar chart is stitched on the jacket." in first
    # It is a homage of the original's own cast, not a re-cast and never photoreal.
    assert likeness.HOMAGE in first and "Characters: The original meme's own cast" in first and likeness.OWN_CAST not in first
    words = [t["text"] for t in state["build"]["texts"] if t["text"]]
    assert words and all(f'"{w}"' in prompts[0] for w in words)  # every word is quoted for GPT
    assert all(f.provider == "gpt-image" for f in result.finalists)  # no code-drawn rival alongside
    judge = next(c for c in llm.calls if c["task"] == "image sheet judge")
    assert "spelled exactly" in str(judge.get("prompt", ""))

    # An edit and a retype paint again, shown the current picture.
    llm.calls.clear()
    edited = await maker.edit(result.spec, "make the dog grin", ART, current_png=result.png)
    assert edited.provider == "gpt-image" and llm.calls[-1]["images"] == 1 and "make the dog grin" in llm.calls[-1]["prompt"]
    slot = state["build"]["texts"][0]["slot"]
    retyped = await maker.reword(edited.spec, {slot: "brand new words"}, ART, current_png=edited.png)
    assert retyped.provider == "gpt-image" and '"brand new words"' in llm.calls[-1]["prompt"] and llm.calls[-1]["images"] == 1

    # A redraw paints the same meme again, and so does another idea of the same kind, whatever the share says.
    again = await MemeMaker(llm, with_share(0, meme=1)).make(result.spec, POST, ART, redraw=True)
    assert again.provider == "gpt-image"
    other = await MemeMaker(llm, with_share(0)).make(result.spec, POST, ART, concept_index=1)
    assert other.provider == "gpt-image"


CODE_FAMILIES = {"chart", "artifact"}


def family_of(spec: str) -> str:
    fmt = get_format(str((load_state(spec) or {}).get("format")))
    assert fmt is not None
    return fmt.family


async def test_chart_and_artifact_memes_stay_code_drawn() -> None:
    llm = painter()
    result = await MemeMaker(llm, with_share(1)).make("", POST, ART, meme_format="terminal")
    assert result.provider == "claude-meme" and not paint_prompts(llm)
    # With painting off for memes, or no ChatGPT, the room pitches only jokes code draws well: nobody is in them.
    for llm in (painter(), FakeLLM()):
        result = await MemeMaker(llm, with_share(0)).make("", POST, ART)
        assert result.provider == "claude-meme" and family_of(result.spec) in CODE_FAMILIES and not paint_prompts(llm)


async def test_a_meme_that_cannot_be_painted_becomes_a_chart_joke_never_a_drawn_figure() -> None:
    llm = painter(fail=True)
    with raster.paint_misses() as misses:
        result = await MemeMaker(llm, with_share(1)).make("", POST, ART)
    state = load_state(result.spec)
    assert state is not None and result.provider == "claude-meme" and family_of(result.spec) in CODE_FAMILIES
    assert "painted" not in state and state["fallback_from"] and misses

    # What the author asked for by name is painted or refused with the reason: never swapped for something else.
    with raster.paint_misses(), pytest.raises(ImageProviderError, match="could not finish the painting"):
        await MemeMaker(painter(fail=True), with_share(1)).make("", POST, ART, meme_format="nope_yep")


async def test_with_only_painted_ideas_on_the_board_the_room_pitches_code_jokes() -> None:
    class OnlyClassics(FakeLLM):
        async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
            out = await super().structured(task=task, schema=schema, **kwargs)
            if task == "meme ideas" and "will be painted whole" in kwargs["prompt"]:
                out = out.model_copy(update={"concepts": [c for c in out.concepts if (f := get_format(c.format)) and f.paint_only]})
            return out

        async def paint(self, prompt: str, *, images: list[bytes] | None = None, usage: Any = None) -> bytes:
            raise LLMError("no image")

    llm = OnlyClassics()
    llm.painter = True
    result = await MemeMaker(llm, with_share(1)).make("", POST, ART)
    assert llm.tasks().count("meme ideas") == 2 and family_of(result.spec) in CODE_FAMILIES


async def test_a_misspelled_meme_is_always_lettered_again() -> None:
    class Garbled(FakeLLM):
        async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
            out = await super().structured(task=task, schema=schema, **kwargs)
            if schema is SheetVerdict:
                out = out.model_copy(update={"scores": [s.model_copy(update={"text_ok": False, "score": 10}) for s in out.scores]})
            return out

    llm = Garbled()
    llm.painter = True
    settings = with_share(1)
    settings.image_refine_below = 0  # the score alone would never ask for a fix
    result = await MemeMaker(llm, settings).make("", POST, ART, meme_format="nope_yep")
    assert result.provider == "gpt-image" and "misspelled or garbled" in paint_prompts(llm)[-1]


async def test_an_old_code_drawn_meme_is_painted_fresh_from_its_words() -> None:
    """Memes older versions drew by code (figures and all) keep their joke: Redraw, Edit and Words paint it."""
    painted = await MemeMaker(painter(), with_share(1)).make("", POST, ART, meme_format="nope_yep")
    state = load_state(painted.spec)
    assert state is not None
    del state["painted"]
    state["build"] |= {"cast": [{"role": "chooser", "kind": "dog"}], "cast_defs": "", "art": [], "panels": []}
    old = json.dumps(state)
    word = state["build"]["texts"][0]
    for change in ("redraw", "edit", "words"):
        llm = painter()
        maker = MemeMaker(llm, with_share(1))
        if change == "redraw":
            out = await maker.make(old, POST, ART, redraw=True)
        elif change == "edit":
            out = await maker.edit(old, "make the sky orange", ART, current_png=b"old picture")
        else:
            out = await maker.reword(old, {word["slot"]: "brand new words"}, ART, current_png=b"old picture")
        assert out.provider == "gpt-image" and (load_state(out.spec) or {})["painted"]["prompt"], change
        paint = next(c for c in llm.calls if c["task"] == "raster image")
        assert paint["images"] == 0, change  # GPT never sees the old figures
        assert ("brand new words" if change == "words" else word["text"]) in paint["prompt"], change


class Prudish(FakeLLM):
    """A painter that turns down any brief asking for a homage of a famous meme's cast."""

    def __init__(self) -> None:
        super().__init__()
        self.painter = True
        self.refused: list[str] = []

    async def paint(self, prompt: str, *, images: list[bytes] | None = None, usage: Any = None) -> bytes:
        if likeness.is_homage(prompt):
            self.refused.append(prompt)
            raise LLMError("The request was refused.")
        return await super().paint(prompt, images=images, usage=usage)


async def test_a_refused_homage_is_painted_once_more_from_the_description_alone(tmp_path: Path) -> None:
    (tmp_path / "Meme").mkdir()
    Image.new("RGB", (60, 60), "red").save(tmp_path / "Meme" / "Drake Hotline Bling.png")
    settings = with_share(0, meme=1)
    settings.image_reference_dir = tmp_path
    llm = Prudish()
    result = await MemeMaker(llm, settings).make("", POST, ART, meme_format="nope_yep")
    state = load_state(result.spec)
    assert state is not None and result.provider == "gpt-image" and llm.refused
    # The first brief named the meme and was shown the original; the retry describes the same scene with our own cast.
    assert all("Drake Hotline Bling" in p and "1. the original meme" in p for p in llm.refused)
    retries = paint_prompts(llm)
    # Each brief gets one quick second try before it is given up, so every candidate was refused twice, painted once.
    assert retries and len(llm.refused) == 2 * len(retries)
    for brief in retries:
        assert "Drake" not in brief and scenes.NAMED_MARK not in brief and "the original meme:" not in brief
        assert "A meme in the 'Nope / Yep' format" in brief and "- Top row, left half (" in brief and "orange-red bomber jacket" in brief
        assert likeness.OWN_CAST in brief and not likeness.is_homage(brief)
    # The brief that worked is the one stored, so a redraw does not ask for the refused one again.
    assert not likeness.is_homage(state["painted"]["prompt"])
    llm.refused.clear()
    again = await MemeMaker(llm, settings).make(result.spec, POST, ART, redraw=True)
    assert again.provider == "gpt-image" and llm.refused == []


async def test_a_homage_that_ran_out_of_time_is_not_painted_twice(monkeypatch: pytest.MonkeyPatch) -> None:
    from inferno_ghostwriter.images.memes import generate

    monkeypatch.setattr(generate, "RETRY_WITHIN", 0.0)  # every failure now counts as a timeout
    llm = Prudish()
    with pytest.raises(ImageProviderError):
        await MemeMaker(llm, with_share(0, meme=1)).make("", POST, ART, meme_format="nope_yep")
    assert llm.refused and not paint_prompts(llm)


async def test_a_meme_with_its_own_cast_is_not_a_homage() -> None:
    # A comic has no original to pay homage to: the house cast plays it, under the old no-likeness rule.
    llm = painter()
    await MemeMaker(llm, with_share(0, meme=1)).make("", POST, ART, meme_format="comic_strip_3")
    brief = paint_prompts(llm)[0]
    assert likeness.OWN_CAST in brief and not likeness.is_homage(brief) and not scenes.names_original(brief)
    assert "Who does what, beat by beat:\n- Panel 1: " in brief
    # A failed painting of one is not tried again without its name: there is none to drop.
    llm = painter(fail=True)
    calls: list[str] = []

    async def failing(prompt: str, *, images: list[bytes] | None = None, usage: Any = None) -> bytes:
        calls.append(prompt)
        raise LLMError("no image")

    llm.paint = failing  # type: ignore[method-assign]
    with pytest.raises(ImageProviderError):
        await MemeMaker(llm, with_share(0, meme=1)).make("", POST, ART, meme_format="comic_strip_3")
    assert 1 <= len(calls) <= 6  # at most three candidates, each with one quick retry of the same brief
    assert len(set(calls)) <= 3


async def test_the_meme_judge_checks_every_candidate_against_its_originals_scene() -> None:
    llm = FixingLLM()
    llm.painter = True
    await MemeMaker(llm, Settings(image_refine_below=10)).make("", POST, ART, meme_format="distracted")
    sheet = next(c for c in llm.calls if c["task"] == "image sheet judge")
    # No reference library here: the written scene is the fidelity checklist.
    assert "<originals>" in sheet["prompt"] and "'Distracted Boyfriend' meme" in sheet["prompt"] and "It fails when:" in sheet["prompt"]
    assert "Score `fidelity` 1-10 for every candidate whose format is listed below" in sheet["prompt"]
    refine = [c for c in llm.calls if c["task"] == "image refine judge"]
    assert all("<originals>" in c["prompt"] for c in refine)


async def test_the_sheet_judge_scores_fidelity_from_a_checklist_with_or_without_pictures() -> None:
    llm = FixingLLM()
    checklist = scenes.checklist(["nope_yep"], {"nope_yep": "Nope / Yep"})
    await judge_sheet(llm, Settings(), context="c", candidates=["a"], pngs=[b"1"], checklist=checklist)
    assert "<originals>" in llm.calls[-1]["prompt"] and "Drake Hotline Bling" in llm.calls[-1]["prompt"]
    await judge_sheet(llm, Settings(), context="c", candidates=["a"], pngs=[b"1"])
    assert "<originals>" not in llm.calls[-1]["prompt"] and "Score `fidelity` 1-10" not in llm.calls[-1]["prompt"]
    await rejudge(
        llm,
        Settings(),
        context="c",
        candidate="a",
        fix="x",
        before=_png("red"),
        after=_png("blue"),
        references=[_png("green")],
        reference_note="the original memes",
        checklist=checklist,
    )
    assert llm.calls[-1]["images"] == 3 and "<originals>" in llm.calls[-1]["prompt"]


async def test_gpt_paints_data_art_openers_from_data_marks() -> None:
    llm = painter()
    opening = OpeningRoom(llm, with_share(0, art=1), MemeMaker(llm, with_share(0)))
    result = await opening.make("", opening_context(style="data_art"), ART)
    state = load_opening_state(result.spec)
    assert state is not None and result.provider == "gpt-image" and state["style"] == "data_art" and state["medium"] == "raster"
    assert all("made only of data marks" in p and "no drawn objects" in p for p in paint_prompts(llm))
    assert all("The form the marks take: A night skyline whose buildings are the bars of a bar chart" in p for p in paint_prompts(llm))
    assert all("Aspect ratio: 3:2 landscape." in p for p in paint_prompts(llm))
    # A redraw paints it again.
    llm.calls.clear()
    again = await opening.make(result.spec, opening_context(style="data_art"), ART, redraw=True)
    assert again.provider == "gpt-image" and paint_prompts(llm)


async def test_gpt_paints_icons_square() -> None:
    llm = painter()
    room = BodyRoom(llm, with_share(1))
    ctx = body_context(kind="icon")
    drawn, _ = await room.run(await room.pitch(ctx, [], None), ctx, None)
    assert drawn.provider == "gpt-image" and (drawn.width, drawn.height) == (1024, 1024)
    assert "1:1 square" in paint_prompts(llm)[0] and "icon" in paint_prompts(llm)[0]
    edited = await room.repaint(drawn.spec, "bolder", drawn.png, None)
    assert (edited.width, edited.height) == (1024, 1024)


async def test_painting_shares_hold_and_each_redraw_rolls_again() -> None:
    llm = painter()
    settings = with_share(0.6, meme=0.8, art=0.8)
    for kind, share in (("illustration", 0.6), ("meme", 0.8), ("data_art", 0.8)):
        hits = [await raster.use_native(llm, settings, f"post {n}", kind) for n in range(400)]  # type: ignore[arg-type]
        assert abs(sum(hits) / len(hits) - share) < 0.08
    # The same slot gives the same answer for the same version, and its redraws do not all agree.
    first = [await raster.use_native(llm, settings, "one slot") for _ in range(3)]
    assert len(set(first)) == 1
    rounds = []
    for n in range(20):
        with raster.paint_round(n):
            rounds.append(await raster.use_native(llm, settings, "one slot"))
    assert len(set(rounds)) == 2
    # Without a signed-in GPT nothing is painted.
    assert not await raster.use_native(FakeLLM(), with_share(1), "x", "meme")


# -- story: anchors, angle cards, references -------------------------------------------------------------------------


def test_anchors_must_quote_the_post_and_cards_vary_with_the_seed() -> None:
    post = "# T\n\nPeople compare **lengths** better than angles, which is why bars win.\n\n" + "Another long paragraph here. " * 8
    assert anchored("people compare lengths better than angles", post)
    assert not anchored("readers adore three dimensional pie charts", post)
    assert anchored("", post) and anchored("bars", post)
    a, b = deal(post, seed=1, families={"x": "X", "y": "Y", "z": "Z"}), deal(post, seed=2, families={"x": "X", "y": "Y", "z": "Z"})
    assert "Moment card 1" in a and "Family card" in a and "Tone card" in a
    assert deal(post, seed=1, families={"x": "X", "y": "Y", "z": "Z"}) == a
    assert a != b or len(moments(post, 2, random.Random(0))) < 3


def test_the_reference_library_is_optional_and_finds_memes_by_name(tmp_path: Path) -> None:
    assert ReferenceLibrary(tmp_path / "missing").for_meme("distracted") is None
    (tmp_path / "Meme").mkdir()
    Image.new("RGB", (40, 20), "red").save(tmp_path / "Meme" / "Distracted Boyfriend.jpg")
    (tmp_path / "Meme" / "notes.txt").write_text("not an image")
    library = ReferenceLibrary(tmp_path)
    found = library.for_meme("distracted")
    assert found is not None and found.name == "Distracted Boyfriend.jpg" and library.for_meme("venn") is None
    # A format may be filed under more than one name, and every famous format has a name to be filed under.
    Image.new("RGB", (40, 20), "red").save(tmp_path / "Meme" / "Suprised Pikachu.png")
    Image.new("RGB", (40, 20), "red").save(tmp_path / "Meme" / "Panik Kalm Panik.png")
    for format_id in ("surprised_face", "shocked_strip"):
        assert (hit := library.for_meme(format_id)) is not None and hit.name == "Suprised Pikachu.png"
    assert (hit := library.for_meme("panik_kalm_panik")) is not None and hit.name == "Panik Kalm Panik.png"
    assert library.for_meme("always_has_been") is None
    # The two astronaut originals never stand in for each other, whichever sorts first.
    for name in ("always has been astronaunt og.png", "always has been astronaut double.png"):
        Image.new("RGB", (40, 20), "red").save(tmp_path / "Meme" / name)
    assert (hit := library.for_meme("always_has_been")) is not None and hit.stem.endswith("og")
    assert (hit := library.for_meme("always_has_been_double")) is not None and hit.stem.endswith("double")
    assert {f for f, scene in scenes.SCENES.items() if scene.staged} <= set(MEME_REFERENCES)
    pngs = load_png([found, tmp_path / "Meme" / "notes.txt"], 16)
    assert len(pngs) == 1 and pngs[0][:4] == b"\x89PNG"


def test_meme_state_round_trips() -> None:
    state = {"version": 2, "concepts": [], "chosen": None}
    assert load_state(json.dumps(state)) == state and load_state("<svg/>") is None


async def test_paint_only_memes_are_painted_whole_or_refused() -> None:
    from inferno_ghostwriter.images.memes.formats import PAINT_ONLY

    assert "`blinking`" not in menu() and "`blinking`" in menu(painted=True) and "(painted)" in menu(painted=True)
    assert all(f.paint_only for f in PAINT_ONLY)

    # A paint-only format is painted whenever ChatGPT is signed in, whatever the meme share says.
    llm = painter()
    result = await MemeMaker(llm, with_share(0)).make("", POST, ART, meme_format="blinking")
    state = load_state(result.spec)
    assert state is not None and result.provider == "gpt-image" and state["format"] == "blinking"
    prompt = paint_prompts(llm)[0]
    assert "A meme in the 'Blinking White Guy' format" in prompt and "close-up on the face" in prompt
    assert "- Frame 2 (" in prompt and "Aspect ratio: 3:2 landscape." in prompt
    ideas = next(c for c in llm.calls if c["task"] == "meme ideas")
    assert "painted whole by an image model" in ideas["prompt"] and "`blinking`" in ideas["prompt"]

    # Code cannot draw it: without ChatGPT it is refused up front, and an edit of an unpainted one says so.
    with pytest.raises(ImageProviderError):
        await MemeMaker(FakeLLM(), with_share(1)).make("", POST, ART, meme_format="blinking")
    unpainted = json.dumps({**state, "painted": None})
    with pytest.raises(ImageProviderError):
        await MemeMaker(FakeLLM(), with_share(1)).reword(unpainted, {"top": "new words"}, ART)


async def test_a_meme_the_room_will_not_paint_never_offers_paint_only_formats() -> None:
    llm = FakeLLM()
    await MemeMaker(llm, with_share(1)).make("", POST, ART)
    ideas = next(c for c in llm.calls if c["task"] == "meme ideas")
    assert "`blinking`" not in ideas["prompt"] and "painted whole" not in ideas["prompt"]


async def test_gpt_paints_cheat_sheet_openers_from_exact_words_with_a_code_fallback() -> None:
    llm = painter()
    room = OpeningRoom(llm, with_share(0, cheat=1), MemeMaker(llm, with_share(0)))
    result = await room.make("", opening_context(style="cheat_sheet"), ART)
    state = load_opening_state(result.spec)
    assert state is not None and result.provider == "gpt-image" and state["style"] == "cheat_sheet"
    assert state["template"] == "cheat_grid" and state["build"]["items"]  # the words are kept for Words and the fallback
    prompt = paint_prompts(llm)[0]
    assert f'"{state["build"]["headline"]}"' in prompt and "Letter every quoted text exactly" in prompt
    judge = next(c for c in llm.calls if c["task"] == "image sheet judge")
    assert "spelled" in str(judge["prompt"])

    # Words: GPT paints it again with the new words, shown the current picture.
    llm.calls.clear()
    retyped = await room.reword(result.spec, {"headline": "Pick the chart by the question"}, ART, current_png=result.png)
    assert retyped.provider == "gpt-image" and '"Pick the chart by the question"' in llm.calls[-1]["prompt"]
    assert llm.calls[-1]["images"] == 1

    # Lettering the judge finds wrong (and no fix mended) gives way to the code-drawn cheat sheet with the same words.
    class Misspelled(FakeLLM):
        async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
            out = await super().structured(task=task, schema=schema, **kwargs)
            if schema is SheetVerdict:
                out = out.model_copy(update={"scores": [s.model_copy(update={"text_ok": False, "fix": ""}) for s in out.scores]})
            return out

    llm = Misspelled()
    llm.painter = True
    room = OpeningRoom(llm, with_share(0, cheat=1), MemeMaker(llm, with_share(0)))
    result = await room.make("", opening_context(style="cheat_sheet"), ART)
    assert result.provider == "claude-opening" and "raster image" in llm.tasks()
