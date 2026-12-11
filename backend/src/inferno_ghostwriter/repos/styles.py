"""The ways to write about a repository: the only place one is described (the start page, the outline, the writer and the
editor all read it here)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

RepoStyleId = Literal["intro", "package_course", "course_repo", "build_story"]


@dataclass(frozen=True)
class RepoStyle:
    id: RepoStyleId
    label: str
    hint: str
    # A single post, or a series of parts.
    makes: Literal["post", "series"]
    # The series kind it plans (``series.kinds``); "" for a single post.
    series_kind: str
    # Who made the repository, as the writer is told (``sources.format.ROLE_RULES``).
    role: Literal["mine", "about"]
    # Whether the post looks up similar projects and how this one differs (a web search; the author can switch it).
    compare: bool
    # Read the repository's history (commit dates and messages).
    history: bool
    # Settings every post or part starts from (the author's own choices win).
    dials: dict[str, Any] = field(default_factory=dict)
    # What the writer is told about this kind of post, and what the editor checks.
    writer_guide: str = ""
    critique_guide: str = ""
    # What the series outline is told (series styles only).
    outline_guide: str = ""


STYLES: dict[str, RepoStyle] = {
    style.id: style
    for style in (
        RepoStyle(
            id="intro",
            label="Introduce the repo",
            hint="One post: what it is, who made it, what it is for, and how it differs from similar projects.",
            makes="post",
            series_kind="",
            role="about",
            compare=True,
            history=False,
            dials={"article_type": "tool_review", "include_code": "yes"},
            writer_guide=(
                "This post introduces a repository. Early on, say plainly what it is, who made it (from the repo facts) and the "
                "problem it solves; show it working with its own real code or commands; say who it is for and who should skip "
                "it; and, when a comparison is given, place it among the alternatives fairly, naming the one thing it does "
                "differently. Give the reader the link."
            ),
            critique_guide=(
                "Flag a post that never says who made the repository, what it does in one sentence, or how to try it; "
                "comparisons that are not in the comparison material; and facts (stars, licence, dates, maintainers) that "
                "differ from the repo facts."
            ),
        ),
        RepoStyle(
            id="package_course",
            label="A course on a package",
            hint="A series that climbs from 101 to advanced use of an existing library, each part on its own slice of it.",
            makes="series",
            series_kind="progression",
            role="about",
            compare=False,
            history=False,
            dials={"article_type": "tutorial", "include_code": "yes"},
            writer_guide=(
                "This part teaches one level of a library someone else made. Use its real API exactly as the material shows "
                "it (never invent a function, argument or default), show runnable code, and credit the library's makers."
            ),
            critique_guide="Flag any function, argument, default or behaviour of the library that the material does not show.",
            outline_guide=(
                "The series teaches an existing library, from first use to advanced work. Give each part a `focus`: 1-4 paths "
                "from the repository map (documentation pages, guides or modules) that part teaches from, so no two parts "
                "read the same pages. Early parts take the getting-started and core guides; later parts take the advanced "
                "guides, performance, internals and extension points."
            ),
        ),
        RepoStyle(
            id="course_repo",
            label="A series from my course notebooks",
            hint="One part per notebook, in the notebooks' order, using their figures and data (with an optional Part 0 intro).",
            makes="series",
            series_kind="progression",
            role="mine",
            compare=False,
            history=False,
            dials={"article_type": "tutorial", "include_code": "yes", "hands_on_charts": "none"},
            writer_guide=(
                "This part is written from one notebook of the author's own course. Follow the notebook's path (its "
                "questions, steps and results), keep its code exact, use its figures where they show what the text says, "
                "and say plainly where the data comes from (a package's built-in dataset, a synthetic dataset and why it was "
                "made, or a file in the repository). Point readers to the notebook in the repository to run it themselves."
            ),
            critique_guide=(
                "Flag steps, results or numbers the notebook does not show, code that differs from the notebook, a figure "
                "placed where the text says something else, and a post that never says where its data comes from."
            ),
            outline_guide=(
                "The parts are fixed: one per notebook, in the order given (and a Part 0 that introduces the course, when "
                "listed). Never add, drop or reorder parts. Plan each part from its notebook: title it in the author's style, "
                "say what it teaches, what it leaves to other parts, and how it builds on the part before."
            ),
        ),
        RepoStyle(
            id="build_story",
            label="How I built it",
            hint="The story of building it (with Claude Code, Codex or by hand): the decisions, the dead ends, the result.",
            makes="post",
            series_kind="chapters",
            role="mine",
            compare=False,
            history=True,
            dials={"article_type": "lessons_learned", "include_code": "yes"},
            writer_guide=(
                "This post tells how the author built this repository. Use its history (dates and commit messages) for the "
                "timeline, its agent instructions (files like CLAUDE.md or AGENTS.md) for how they worked with coding agents, "
                "and its real code, screenshots and README for what it does. Be specific about decisions, dead ends and what "
                "they would do differently; never invent features the repository lacks."
            ),
            critique_guide=(
                "Flag features, dates or steps that the repository and its history do not show, and a post that never shows "
                "what the finished thing does."
            ),
            outline_guide=(
                "The series tells how the author built this repository, in order: from the idea and first version through "
                "the big decisions to the result. Give each part a `focus` of 1-4 repository paths it is about."
            ),
        ),
    )
}


def style_of(style_id: str | None) -> RepoStyle | None:
    return STYLES.get(style_id or "")
