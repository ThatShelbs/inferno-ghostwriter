"""``scripts/image_history.py``: first attempts measured from the author's own history, bulk runs kept apart."""

from __future__ import annotations

from datetime import datetime

from scripts.image_history import bulk_times, judging, kept_first, report
from sqlmodel import Session

from inferno_ghostwriter.db import Persona, Project, ProjectImage


def _at(minute: int, second: int = 0) -> str:
    return datetime(2026, 12, 17, 4, minute, second).isoformat()


def test_a_picture_is_kept_first_when_its_first_draft_is_on_show() -> None:
    first = {"how": "First draft", "file_name": "a.png", "created_at": _at(0)}
    assert kept_first([first], "a.png") == (True, first)
    assert kept_first([first, {"how": "Redraw", "file_name": "b.png", "created_at": _at(5)}], "b.png")[0] is False
    assert kept_first([first, {"runner_up": True, "file_name": "c.png"}], "a.png")[0] is True
    assert kept_first([], "z.png") == (True, None)


def test_versions_of_several_images_made_together_are_one_bulk_run() -> None:
    together = [[{"how": "Redraw", "created_at": _at(6, s)}] for s in (0, 20, 50)]
    alone = [{"how": "Edit: bigger", "created_at": _at(30)}]
    times = bulk_times([*together, alone])
    assert datetime.fromisoformat(_at(6, 20)) in times and datetime.fromisoformat(_at(30)) not in times
    # First drafts are always made together; they are never a bulk redraw.
    assert not bulk_times([[{"how": "First draft", "created_at": _at(1, s)}] for s in range(5)])


def test_the_report_sets_a_bulk_redraw_aside(services, settings) -> None:  # type: ignore[no-untyped-def]
    with Session(services.images.engine) as session:
        persona = Persona(name="Measured")
        session.add(persona)
        session.commit()
        project = Project(persona_id=persona.id, prompt="post")
        session.add(project)
        session.commit()
        for n in range(3):  # three charts redrawn together (Redraw all)
            session.add(
                ProjectImage(
                    project_id=project.id,
                    slot_id=f"img{n}",
                    kind="chart",
                    provider="vega-lite",
                    status="ready",
                    file_name=f"new{n}.png",
                    history=[
                        {"how": "First draft", "file_name": f"old{n}.png", "provider": "vega-lite", "created_at": _at(0)},
                        {"how": "Redraw", "file_name": f"new{n}.png", "provider": "vega-lite", "created_at": _at(6, 10 * n)},
                    ],
                )
            )
        session.add(  # the opener redone on its own
            ProjectImage(
                project_id=project.id,
                slot_id="hero",
                kind="hero",
                provider="gpt-image",
                status="ready",
                file_name="hero2.png",
                history=[
                    {"how": "First draft", "file_name": "hero1.png", "provider": "gpt-image", "created_at": _at(0)},
                    {"how": "Redraw", "file_name": "hero2.png", "provider": "gpt-image", "created_at": _at(40)},
                ],
            )
        )
        session.commit()
    data = report(settings.db_path, 12)
    plain = {r["kind"]: r for r in data["kept_first"]}
    aside = {r["kind"]: r for r in data["kept_first_bulk_aside"]}
    assert plain["chart"]["kept_first"] == 0 and aside["chart"]["kept_first"] == 3
    assert plain["opening"]["kept_first"] == 0 and aside["opening"]["kept_first"] == 0
    assert report(settings.db_path, 12, since="2999-01-01")["images"] == 0


def test_the_report_tells_a_judged_first_draft_from_a_skipped_one() -> None:
    import json

    def state(**review: object) -> str:
        return json.dumps({"room": "opening", "review": review})

    assert judging("hero", {"spec": state(why="clear")}, None) == "judged"
    assert judging("meme", {"spec": state(skipped=True, note="x")}, None) == "unjudged"
    assert judging("hero", None, state(skipped=True)) == "unjudged"  # still on show: the state on show
    assert judging("hero", {"spec": "a painting prompt"}, None) == ""  # no room state to read
    # In-body images keep only their latest room record: only never-replaced ones could be read (survivorship).
    assert judging("diagram", None, state(skipped=True)) == ""
