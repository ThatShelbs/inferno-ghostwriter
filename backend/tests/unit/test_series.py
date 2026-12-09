"""The series package: what the writer of a part is told, digests, the look and the outline (no app, no network)."""

from __future__ import annotations

import asyncio
from pathlib import Path

from sqlmodel import Session

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.db import Persona, Project, make_engine
from inferno_ghostwriter.demo import FakeLLM
from inferno_ghostwriter.images import palettes
from inferno_ghostwriter.series.context import PartView, SeriesView, format_series_material, previous_excerpt, repeated_lines, series_check
from inferno_ghostwriter.series.digest import ensure_digest, text_hash, verified
from inferno_ghostwriter.series.kinds import KINDS, kind_of
from inferno_ghostwriter.series.look import apply_dials, apply_look, clean_look, learn_template
from inferno_ghostwriter.series.outline import normalize_outline, part_brief
from inferno_ghostwriter.series.schemas import OutlinePart, PartDigest, SeriesBible, SeriesOutline

POST = """# Bar charts, done right

Most charts fail before the first bar is drawn, because nobody asked what the reader needs.

## Start with the question

Ask what decision the chart supports.

## Sort the bars

Sorted bars read faster than any legend.

## The end

Go sort something.
"""


def view(**overrides: object) -> SeriesView:
    first = PartView(
        position=1,
        title="Bar charts, done right",
        written=True,
        part={"level": "101"},
        digest={"summary": "Why sorted bars win.", "taught": ["Sorting bars"], "quotes": ["Sorted bars read faster than any legend."]},
        markdown=POST,
    )
    later = PartView(position=3, title="Small multiples", written=False, part={"covers": ["Faceting"]})
    base = {
        "title": "Charts 101",
        "description": "From one bar chart to dashboards.",
        "kind": "progression",
        "count": 3,
        "position": 2,
        "part": {
            "level": "102",
            "covers": ["Color scales"],
            "avoids": ["Faceting (part 3)"],
            "callbacks": ["The unsorted chart from part 1"],
        },
        "bible": {
            "journey": "From one chart to many.",
            "shared_terms": [{"term": "the baseline", "meaning": "the simplest chart that works"}],
            "running_jokes": [{"joke": "The legend nobody reads", "introduce_in": 1, "callbacks_in": [2]}],
        },
        "earlier": [first],
        "later": [later],
    }
    base.update(overrides)
    return SeriesView(**base)  # type: ignore[arg-type]


def test_series_block_carries_the_earlier_parts_and_this_parts_job() -> None:
    block = format_series_material(view())
    assert block.strip().startswith("<series>") and block.strip().endswith("</series>")
    assert 'part 2 of 3 in the series "Charts 101"' in block
    assert 'Part 1 101: "Bar charts, done right" (written)' in block and "Why sorted bars win." in block
    assert "Sorted bars read faster than any legend." in block and "<previous_part>" in block
    assert "Faceting (part 3)" in block and "Small multiples" in block
    assert "the baseline: the simplest chart that works" in block
    assert "Call back here with a twist (set up in part 1): The legend nobody reads" in block
    assert KINDS["progression"].writer_guide in block


def test_a_part_not_written_yet_is_given_as_its_plan() -> None:
    planned = PartView(position=1, title="Bar charts", written=False, part={"brief": "Bars first.", "examples": ["Fruit sales"]})
    block = format_series_material(view(earlier=[planned]))
    assert "(planned, not written yet)" in block and "Fruit sales" in block
    assert "<previous_part>" not in block


def test_recurring_template_lists_sections_and_part_ones_headings() -> None:
    template = {"enabled": True, "sections": [{"heading": "The setup", "role": "What we build"}], "notes": ""}
    block = format_series_material(view(kind="recurring", template=template))
    assert "Recurring template" in block and "1. The setup: What we build" in block
    assert "Start with the question | Sort the bars | The end" in block
    assert "Recurring template" not in format_series_material(view(template={**template, "enabled": False}))


def test_previous_excerpt_cuts_long_posts_by_code() -> None:
    code = "```python\n" + "\n".join(f"x = {i}" for i in range(40)) + "\n```"
    body = "\n\n".join(f"## Section {i}\n\nFirst {i}.\n\n" + "Middle. " * 200 + f"\n\nMiddle two.\n\nLast {i}." for i in range(8))
    post = f"# Title\n\n{{{{image:hero}}}}\n\n{code}\n\n{body}"
    excerpt = previous_excerpt(post, limit=6000)
    assert "{{image:hero}}" not in excerpt and "(28 more lines)" in excerpt
    assert "## Section 3" in excerpt and "First 3." in excerpt and "Last 3." in excerpt and "[...]" in excerpt
    assert len(excerpt) <= 6100
    assert previous_excerpt(POST) == POST.strip()


def test_repeated_lines_finds_reused_quotes() -> None:
    earlier = view().earlier
    assert repeated_lines("As I said, sorted bars read faster than any legend.", earlier) == [
        '"Sorted bars read faster than any legend." (part 1)'
    ]
    assert repeated_lines("Something new entirely.", earlier) == []
    check = series_check(view())("Sorted bars read faster than any legend.")
    assert "Series continuity" in check and "rewrite every one" in check


def test_digest_keeps_only_real_quotes() -> None:
    digest = PartDigest(summary="s", taught=["t"], quotes=["Sorted bars read faster than any legend.", "A line it never said."])
    assert verified(digest, POST).quotes == ["Sorted bars read faster than any legend."]


def test_ensure_digest_reads_a_part_once_per_text(tmp_path: Path) -> None:
    engine = make_engine(tmp_path / "db.sqlite")
    llm = FakeLLM()
    settings = Settings(data_dir=tmp_path)
    with Session(engine) as session:
        persona = Persona(name="P")
        session.add(persona)
        session.commit()
        session.refresh(persona)
        assert persona.id is not None
        part = Project(persona_id=persona.id, prompt="p", title="Bar charts", markdown=POST, status="ready")
        draft = Project(persona_id=persona.id, prompt="p", title="Draft", markdown="half", status="generating")
        session.add(part)
        session.add(draft)
        session.commit()
        part_id, draft_id = part.id, draft.id
    assert part_id is not None and draft_id is not None
    first = asyncio.run(ensure_digest(engine, llm, settings, part_id))
    assert first is not None and first["hash"] == text_hash(POST)
    assert first["quotes"] == ["Most charts fail before the first bar is drawn, because nobody asked what the reader needs."]
    asyncio.run(ensure_digest(engine, llm, settings, part_id))
    assert llm.tasks().count("series digest") == 1
    with Session(engine) as session:
        row = session.get(Project, part_id)
        assert row is not None
        row.markdown = POST + "\nOne more line.\n"
        session.add(row)
        session.commit()
    asyncio.run(ensure_digest(engine, llm, settings, part_id))
    assert llm.tasks().count("series digest") == 2
    # A part still being written is never digested.
    assert asyncio.run(ensure_digest(engine, llm, settings, draft_id)) is None


def test_apply_look_and_dials() -> None:
    look = {"enabled": True, "ramp": "viridis", "surface": "white", "opening_style": "data_art", "brand_kit": {"font": "Serif"}}
    assert apply_look(look, {"motif": "a quill"}) == {"motif": "a quill", "font": "Serif", "ramp": "viridis", "surface": "white"}
    assert apply_look({**look, "enabled": False}, {"motif": "a quill"}) == {"motif": "a quill"}
    assert clean_look({"ramp": "rainbow"})["ramp"] == ""
    dials = apply_dials(
        {"target_words": 900, "article_type": "auto"},
        {"article_type": "tutorial", "education": "expert"},
        kind="progression",
        look=look,
    )
    assert dials == {"target_words": 900, "article_type": "tutorial", "education": "expert", "opening_style": "data_art"}
    # A recurring template pins the formula: the part's own article type does not replace it.
    pinned = apply_dials(
        {"article_type": "how_to"}, {"article_type": "tutorial"}, kind="recurring", template={"enabled": True, "sections": []}
    )
    assert pinned["article_type"] == "how_to"
    # Education ramps only in a progression.
    assert "education" not in apply_dials({}, {"education": "expert"}, kind="chapters")


def test_learn_template_reads_headings() -> None:
    markdown = POST + "\n## Go deeper\n\n- a link\n"
    assert [s["heading"] for s in learn_template(markdown)] == ["Start with the question", "Sort the bars", "The end"]


def test_outline_is_trimmed_and_cleaned() -> None:
    parts = [OutlinePart(title=f"  Part   {i} ", brief="b", covers=["a", " ", "b"], article_type="nonsense") for i in range(12)]
    parts.append(OutlinePart(title="", brief="b", covers=["c"]))
    outline = normalize_outline(SeriesOutline(title=' "T" ', description="d", bible=SeriesBible(journey="j"), parts=parts), 4)
    assert outline.title == "T" and len(outline.parts) == 4
    assert outline.parts[0].title == "Part 0" and outline.parts[0].covers == ["a", "b"] and outline.parts[0].article_type == "auto"
    assert part_brief({"title": "Color", "brief": "Scales.", "covers": ["Sequential"]}) == "Color\n\nScales.\n\nCovers:\n- Sequential"


def test_every_kind_is_described() -> None:
    assert set(KINDS) == {"progression", "recurring", "chapters"}
    for kind in KINDS.values():
        assert kind.outline_guide and kind.writer_guide and kind.critique_guide and kind.hint
    assert kind_of("nope").id == "progression"


def test_a_pinned_ramp_and_surface_win() -> None:
    chosen = palettes.pick((), ("viridis:white", "inferno:near_black"), ramp="magma", surface="paper")
    assert (chosen.ramp_id, chosen.surface_id) == ("magma", "paper")
    # Even when a redraw asks for a different scheme, the pin holds.
    again = palettes.pick((), (), ramp="magma", surface="paper", avoid=["magma:paper"])
    assert again.id == "magma:paper"
