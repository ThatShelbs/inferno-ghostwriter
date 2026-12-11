"""The kinds of series: the only place one is described (the outline, the writer and the editor all read it here)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

SeriesKindId = Literal["progression", "recurring", "chapters"]
BuildMode = Literal["linear", "parallel"]


@dataclass(frozen=True)
class SeriesKind:
    id: SeriesKindId
    label: str
    hint: str
    example: str
    # What the outline planner is told about this kind.
    outline_guide: str
    # What the writer of one part is told.
    writer_guide: str
    # What the editor checks a part against.
    critique_guide: str
    default_build_mode: BuildMode
    # Parts get more advanced as they go (education ramps from beginner to expert).
    ramps: bool = False


KINDS: dict[str, SeriesKind] = {
    kind.id: kind
    for kind in (
        SeriesKind(
            id="progression",
            label="Progression",
            hint="Each part builds on the last and gets more advanced: 101, 102, 103, then 201.",
            example="Data visualization 101, 102, 201",
            outline_guide=(
                "A course in parts. Give every part a level label (101, 102, 103, 201, 202, ...: the first digit is the "
                "stage, the rest the step within it) and let the difficulty climb: early parts define the basics, later "
                "parts assume them and go deeper into trade-offs, edge cases and real-world mess. Each part has one job "
                "and teaches what the next part needs. Set the education level per part (beginner, intermediate, expert) "
                "so it rises with the levels."
            ),
            writer_guide=(
                "This is one level of a course. Assume what earlier parts taught (refer back in a line, with the part's "
                "title, instead of teaching it again), teach exactly this part's job, and leave the next level's material "
                "to the next part (you may point to it at the end)."
            ),
            critique_guide=(
                "Flag anything earlier parts already taught that this part explains again at length, anything it uses "
                "before a part taught it, and material that belongs to a later level."
            ),
            default_build_mode="linear",
            ramps=True,
        ),
        SeriesKind(
            id="recurring",
            label="Recurring",
            hint="The same recipe, a new subject each time: the same build in Seaborn, then Matplotlib, then Altair.",
            example="Building AI visualizations with each Python package",
            outline_guide=(
                "A recurring format: the same recipe applied to a different subject in every part. Name each part's "
                "subject, keep the titles parallel (the same pattern with the subject swapped), and write one recurring "
                "structure (the sections every part has, in order) in the bible. Every part stands alone, so a reader "
                "can start anywhere; the comparison between subjects is the series' payoff, so give each part the same "
                "yardsticks and a distinct verdict."
            ),
            writer_guide=(
                "This is one episode of a recurring format. Follow the recurring structure section by section so readers "
                "know what to expect, judge this subject by the same yardsticks as the other parts, and make it stand on "
                "its own (no 'as we saw last time' that a new reader cannot follow)."
            ),
            critique_guide=(
                "Flag sections of the recurring structure that are missing, renamed beyond recognition or out of order, "
                "and comparisons that use different yardsticks from the other parts."
            ),
            default_build_mode="parallel",
        ),
        SeriesKind(
            id="chapters",
            label="Chapters",
            hint="One story or argument told in order, like a mini book.",
            example="Owning your career path in AI/ML",
            outline_guide=(
                "Chapters of a mini book: one continuous arc from the first chapter to the last. Each chapter moves the "
                "story or argument forward, ends on a hook into the next, and carries the threads (characters, running "
                "examples, open questions) the bible names. The last chapter pays off what the first one promised."
            ),
            writer_guide=(
                "This is one chapter of a mini book. Pick up where the previous chapter left off, carry its threads "
                "forward, keep its promises, and end on a hook into the next chapter (the last chapter pays off the arc "
                "instead)."
            ),
            critique_guide=(
                "Flag dropped threads, promises earlier chapters made that this one ignores, a missing hook into the next "
                "chapter, and contradictions with what earlier chapters said."
            ),
            default_build_mode="linear",
        ),
    )
}

MAX_PARTS = 10
MIN_PARTS = 2
DEFAULT_PARTS = 5


def kind_of(kind_id: str | None) -> SeriesKind:
    """The kind for an id (an unknown or missing one is a progression)."""
    return KINDS.get(kind_id or "", KINDS["progression"])
