"""The opener learns which styles this author keeps (``images/opening/taste.py``), like the meme room's formats."""

from __future__ import annotations

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images.memes import MemeMaker
from inferno_ghostwriter.images.opening import taste
from inferno_ghostwriter.images.opening.room import OpeningRoom, load_state, ranking
from tests.unit.test_opening import ART, context

# One author's openers, shaped like the history in LOOP.md (loop 2 round 2): data art kept, receipts passed over.
HISTORY = [
    ("data_art", ["editorial", "receipt"]),
    ("data_art", ["receipt", "big_number"]),
    ("data_art", ["editorial"]),
    ("editorial", ["receipt", "data_art"]),
    ("cheat_sheet", ["receipt", "framework"]),
    ("", ["framework", "data_art"]),  # replaced by the author's own picture: nothing kept
    ("editorial", ["framework", "big_number"]),
    ("meme", ["big_number"]),
]


def test_the_history_says_which_styles_are_kept_and_which_are_passed_over() -> None:
    read = taste.read(HISTORY)
    assert "data_art" in read.liked and {"receipt", "framework", "big_number"} <= set(read.passed)
    assert taste.nudge(read, "receipt") < 0 < taste.nudge(read, "data_art") and taste.nudge(read, "meme") == 0
    assert taste.nudge(None, "receipt") == 0 and not taste.read([])
    note = taste.note(read)
    assert "Data art" in note and "The receipt" in note
    assert taste.shown_note({"liked": ["data_art"], "passed": ["receipt"]}).startswith("Its ideas favored styles you usually keep")
    assert taste.shown_note(None) == "" and taste.shown_note({}) == ""


async def test_auto_nudges_the_order_and_says_so_while_the_board_keeps_the_judges_scores() -> None:
    llm = FakeLLM()
    room = OpeningRoom(llm, Settings(), MemeMaker(llm, Settings()))
    plain = load_state((await room.make("", context(), ART)).spec)
    assert plain and "taste" not in plain
    first_style = plain["concepts"][ranking(plain)[0]]["style"]

    llm = FakeLLM()
    room = OpeningRoom(llm, Settings(), MemeMaker(llm, Settings()))
    against = taste.FormatTaste(passed=(first_style,))
    state = load_state((await room.make("", context(taste=against), ART)).spec)
    assert state and state["taste"] == {"liked": [], "passed": [first_style]}
    assert state["concepts"][ranking(state)[0]]["style"] != first_style
    shifted = [c for c in state["concepts"] if c["style"] == first_style]
    assert shifted and all(c["panel"]["taste"] == -taste.PASSED_PENALTY for c in shifted)
    assert all("taste" not in c["panel"] for c in state["concepts"] if c["style"] != first_style)
    assert "they rarely keep" in llm.calls[0]["prompt"]


async def test_a_chosen_style_is_never_nudged() -> None:
    llm = FakeLLM()
    room = OpeningRoom(llm, Settings(), MemeMaker(llm, Settings()))
    state = load_state((await room.make("", context(style="versus", taste=taste.FormatTaste(passed=("versus",))), ART)).spec)
    assert state and "taste" not in state and all("taste" not in c["panel"] for c in state["concepts"])
    assert "rarely keep" not in llm.calls[0]["prompt"]


async def test_a_liked_style_is_not_one_to_vary_away_from() -> None:
    llm = FakeLLM()
    room = OpeningRoom(llm, Settings(), MemeMaker(llm, Settings()))
    ctx = context(recent_styles=("data_art", "receipt"), taste=taste.FormatTaste(liked=("data_art",)))
    await room.make("", ctx, ART)
    prompt = llm.calls[0]["prompt"]
    assert "last opening images were: The receipt" in prompt
    assert "were: Data art" not in prompt


def test_the_service_reads_the_authors_openers_from_other_posts(services) -> None:  # type: ignore[no-untyped-def]
    """The style on show counts as kept (an upload keeps nothing), every version's style as shown; this post is left out."""
    import json

    from sqlmodel import Session

    from inferno_ghostwriter.db import Persona, Project, ProjectImage

    def state(style: str) -> str:
        return json.dumps({"version": 1, "room": "opening", "style": style, "concepts": []})

    with Session(services.images.engine) as session:
        persona = Persona(name="Taster")
        session.add(persona)
        session.commit()
        projects = [Project(persona_id=persona.id, prompt=f"post {n}") for n in range(5)]
        session.add_all(projects)
        session.commit()
        rows = [
            (projects[0], "data_art", "gpt-image", ["receipt"]),
            (projects[1], "data_art", "claude-art", ["receipt", "editorial"]),
            (projects[2], "editorial", "claude-svg", ["receipt"]),
            (projects[3], "receipt", "upload", ["data_art"]),  # the author replaced it: no style kept
            (projects[4], "receipt", "claude-opening", []),  # the post being drawn: not counted
        ]
        for project, style, provider, shown in rows:
            session.add(
                ProjectImage(
                    project_id=project.id,
                    slot_id="hero",
                    kind="hero",
                    spec=state(style),
                    provider=provider,
                    status="ready",
                    history=[{"spec": state(s), "provider": "x"} for s in shown],
                )
            )
        session.commit()
        persona_id, current = persona.id, projects[4].id
        persona = session.get(Persona, persona_id)
        assert persona is not None and current is not None
        read = services.images._opening_taste(persona, current)
    assert read.passed == ("receipt",) and read.liked == ("data_art",)
