"""In-body pitches keep the judge's verdict like the other rooms: scores and notes on the board, and a vetoed idea is
never drawn while another remains, even when spreading candidates across kinds would have picked it."""

from __future__ import annotations

from typing import Any

import pytest
from pydantic import BaseModel

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images.body import BodyRoom, candidates, ruled_out, spread, usable_first
from inferno_ghostwriter.images.judge import PitchRanking
from tests.unit.test_image_briefs import DETAIL, body_context


class VetoesTheSecondPitch(FakeLLM):
    """The pitch judge vetoes the second pitch."""

    async def structured(self, *, task: str, schema: type[BaseModel], **kwargs: Any) -> Any:
        out = await super().structured(task=task, schema=schema, **kwargs)
        if schema is PitchRanking:
            for s in out.scores:
                s.veto = s.candidate == 1
        return out


@pytest.mark.usefixtures("judge_in_order")
async def test_a_vetoed_idea_is_not_drawn_while_another_remains() -> None:
    llm = VetoesTheSecondPitch()
    room = BodyRoom(llm, Settings())
    ctx = body_context(detail=DETAIL)
    ideas = await room.pitch(ctx, [], None)
    concepts = ideas["concepts"]
    assert all("panel" in c and "total" in c["panel"] and "note" in c["panel"] for c in concepts)
    vetoed = [i for i, c in enumerate(concepts) if ruled_out(c)]
    assert len(vetoed) == 1
    _, index = await room.run(ideas, ctx, None)
    assert index not in vetoed and not set(ideas.get("tried", [])) & set(vetoed)


def test_spreading_for_variety_never_reaches_for_a_vetoed_idea() -> None:
    same = {"kind": "diagram", "template": "pipeline"}
    concepts = [dict(same), dict(same), {"kind": "chart", "template": "", "panel": {"vetoed": True}}]
    assert spread(concepts, [0, 1, 2], 2) == [0, 2]  # what spreading over every idea picked before
    assert candidates(concepts, [0, 1, 2], 2) == [0, 1]
    # Only vetoed ideas left: one is still drawn rather than nothing.
    assert candidates(concepts, [2], 2) == [2]
    assert usable_first(concepts, [2, 0, 1]) == [0, 1, 2] and ruled_out(concepts[2]) and not ruled_out(concepts[0])


async def test_the_board_shows_body_scores_notes_and_vetoes(client, services) -> None:  # type: ignore[no-untyped-def]
    from inferno_ghostwriter.api.image_room import room_info
    from inferno_ghostwriter.db import ProjectImage

    image = ProjectImage(
        project_id=1,
        slot_id="img2",
        kind="diagram",
        provider="claude-diagram",
        status="ready",
        ideas={
            "concepts": [
                {"kind": "diagram", "concept": "a loop", "panel": {"total": 7.5, "vetoed": False, "note": "Clear."}},
                {"kind": "chart", "concept": "a bar", "panel": {"total": 3.0, "vetoed": True, "note": "Off-topic."}},
                {"kind": "diagram", "concept": "older idea, never judged"},
            ],
            "chosen": 0,
            "tried": [0],
        },
    )
    room = room_info(image)
    first, second, third = room.pitches
    assert first.score == 7.5 and first.note == "Clear." and not first.ruled_out
    assert second.ruled_out and second.note == "Off-topic."
    assert third.score is None and not third.ruled_out
    assert room.ideas_left == 1


async def test_a_painted_slot_never_paints_a_vetoed_idea_while_another_remains(monkeypatch: pytest.MonkeyPatch) -> None:
    room = BodyRoom(FakeLLM(), Settings())
    ctx = body_context(kind="illustration")
    painted: list[str] = []

    async def paints(_ctx: Any) -> bool:
        return True

    async def paint(idea: dict[str, Any], _ctx: Any, _usage: Any) -> None:
        painted.append(str(idea.get("concept")))
        return None  # painting failed: the room falls back to drawing

    monkeypatch.setattr(room, "paints", paints)
    monkeypatch.setattr(room, "_painted", paint)
    ideas = {
        "concepts": [
            {"kind": "illustration", "concept": "usable", "anchored": True, "template": ""},
            {"kind": "illustration", "concept": "vetoed", "anchored": True, "template": "", "panel": {"vetoed": True}},
        ],
        "tried": [],
    }
    await room.run(ideas, ctx, None)
    assert painted == ["usable"]
