"""The judges are blind and shuffled: no maker labels, a content-seeded order, verdicts mapped back to the rooms' order."""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images import judge
from inferno_ghostwriter.images.judge import PitchRanking, SheetVerdict, judge_sheet, rank_pitches, rejudge, shown_order
from inferno_ghostwriter.images.memes import generate
from inferno_ghostwriter.images.opening import room


def _png(color: str) -> bytes:
    import io

    from PIL import Image

    out = io.BytesIO()
    Image.new("RGB", (40, 30), color).save(out, format="PNG")
    return out.getvalue()


def _shown(prompt: str) -> list[str]:
    block = re.search(r"<candidates>\s*(.*?)\s*</candidates>", prompt, flags=re.DOTALL)
    assert block
    return [m.group(1) for m in re.finditer(r"^\d+\. (.*)$", block.group(1), flags=re.MULTILINE)]


class FirstIsBest(FakeLLM):
    """A judge with pure position bias: whatever it reads first scores 9, the rest 5."""

    async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
        self.calls.append({"task": task, "prompt": kwargs["prompt"]})
        count = len(_shown(kwargs["prompt"]))
        if schema is SheetVerdict:
            return SheetVerdict.model_validate(
                {
                    "scores": [{"candidate": p, "reads_as": f"shown {p}", "score": 9 if p == 0 else 5, "fix": ""} for p in range(count)],
                    "why": "first",
                }
            )
        if schema is PitchRanking:
            return PitchRanking.model_validate(
                {
                    "scores": [
                        {"candidate": p, "story_fit": 9 if p == 0 else 5, "clarity": 5, "surprise": 5, "note": f"shown {p}"}
                        for p in range(count)
                    ],
                    "punch_up": [{"slot": "top", "text": "sharper"}],
                    "punch_for": 0,
                }
            )
        return await super().structured(task=task, schema=schema, **kwargs)


class LikesTheWordBest(FakeLLM):
    """A judge that scores by content: the candidate whose text says 'best' wins, wherever it is shown."""

    async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
        shown = _shown(kwargs["prompt"])
        if schema is SheetVerdict:
            return SheetVerdict.model_validate(
                {
                    "scores": [
                        {"candidate": p, "reads_as": text, "score": 9 if "best" in text else 4, "fix": f"fix {text}"}
                        for p, text in enumerate(shown)
                    ],
                    "why": "the best one",
                }
            )
        return await super().structured(task=task, schema=schema, **kwargs)


def test_the_shown_order_is_a_reproducible_permutation_that_moves_the_favourite() -> None:
    assert shown_order(5, "a", "b") == shown_order(5, "a", "b")
    assert sorted(shown_order(5, "a", "b")) == [0, 1, 2, 3, 4]
    assert shown_order(1, "a") == [0] and shown_order(0) == []
    firsts = {shown_order(4, f"post {n}")[0] for n in range(40)}
    assert firsts == {0, 1, 2, 3}  # the room's first candidate is not always the one read first


async def test_sheet_verdicts_come_back_in_the_rooms_order() -> None:
    texts = ["plain idea", "the best idea", "another idea", "last idea"]
    sheet = await judge_sheet(LikesTheWordBest(), Settings(), context="c", candidates=texts, pngs=[b"0", b"1", b"2", b"3"])
    assert sheet is not None and sheet.order()[0] == 1
    assert sheet.reads_as == texts and sheet.fixes == [f"fix {t}" for t in texts]


async def test_a_position_biased_judge_no_longer_always_crowns_the_first_pitch() -> None:
    winners = set()
    for n in range(12):
        sheet = await judge_sheet(FirstIsBest(), Settings(), context="c", candidates=[f"post {n} a", "b", "c"], pngs=[b"x", b"y", b"z"])
        assert sheet is not None
        winners.add(sheet.order()[0])
    assert len(winners) > 1


async def test_pitch_rankings_and_the_punch_up_map_back_to_the_rooms_order() -> None:
    texts = ["a", "b", "c", "d"]
    ranking = await rank_pitches(FirstIsBest(), Settings(), context="c", candidates=texts, punch_up=True)
    assert ranking is not None
    first_read = shown_order(len(texts), *texts)[0]
    assert ranking.best() == first_read and ranking.punch_for == first_read and ranking.notes[first_read] == "shown 0"


async def test_the_refine_check_is_not_told_which_picture_has_its_fix() -> None:
    llm = FirstIsBest()
    await rejudge(llm, Settings(), context="c", candidate="A loop", fix="Bigger arrows", before=_png("red"), after=_png("blue"))
    prompt = llm.calls[-1]["prompt"]
    assert "Bigger arrows" not in prompt and "before" not in prompt.lower().split("<candidates>")[1]


def test_nothing_the_judge_reads_names_a_maker() -> None:
    assert "GPT" not in judge.criteria_for(["meme", "painted", "editorial", "cheat_sheet"])
    assert "GPT" not in generate.WORDS_CHECK and "GPT" not in room.SPELL_CHECK
    assert "GPT" not in judge.KIND_CRITERIA["painted"]


def test_the_rubric_anchors_every_level_and_no_longer_asks_for_middling_scores() -> None:
    from inferno_ghostwriter.prompts import raw

    system = raw("image_judge_system")
    assert all(level in system for level in ("9-10:", "7-8:", "5-6:", "3-4:", "1-2:"))
    assert "4 to 7" not in system and "never told who or what made a picture" in system
    assert "Most are 4-7" not in (judge.SheetScore.model_fields["score"].description or "")
