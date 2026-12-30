"""Generate a full post: plan -> streamed draft -> critique/revise -> references -> images."""

from __future__ import annotations

import asyncio
import json
import logging
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol

from sqlalchemy import Engine
from sqlmodel import Session, col, delete, select

from inferno_ghostwriter.authenticity import analyze, author_profile, scan
from inferno_ghostwriter.authenticity.passages import section_anchors
from inferno_ghostwriter.authenticity.texture import texture_report
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.db import Persona, Project, ProjectImage, Sample, VoiceProfile, utcnow
from inferno_ghostwriter.experiments.compose import writer_notes
from inferno_ghostwriter.experiments.models import load as load_experiment
from inferno_ghostwriter.images import PLACEHOLDER_RE, ImageService
from inferno_ghostwriter.images import briefs as image_briefs
from inferno_ghostwriter.images import mix as visual_mix
from inferno_ghostwriter.images import priorities as image_priorities
from inferno_ghostwriter.images.codeblocks import code_blocks
from inferno_ghostwriter.images.schedule import ImageJob, draw_images, stage_events
from inferno_ghostwriter.images.service import STOPPED_PENDING
from inferno_ghostwriter.ingest import parse_markdown
from inferno_ghostwriter.ingest.stylometrics import compute, fidelity
from inferno_ghostwriter.jobs import JobContext
from inferno_ghostwriter.llm import LLM, LLMError, SystemBlock
from inferno_ghostwriter.llm.base import UsageSink
from inferno_ghostwriter.llm.prose import write_prose
from inferno_ghostwriter.prompts import raw, render
from inferno_ghostwriter.sandbox import Sandbox
from inferno_ghostwriter.sources.format import format_figure_menu, format_source_material, repo_figures, source_material_check
from inferno_ghostwriter.sources.types import SourceError
from inferno_ghostwriter.voice import current_voice_profile, format_exemplars, select_exemplars
from inferno_ghostwriter.voice.lessons import format_lessons
from inferno_ghostwriter.voice.playbook import format_playbook
from inferno_ghostwriter.writer import handson_slots, roundup, undo, verbatim
from inferno_ghostwriter.writer.dials import Dials, ResolvedDials, resolve
from inferno_ghostwriter.writer.examples import add_example_slots, format_missing_examples
from inferno_ghostwriter.writer.humanize import humanize_post
from inferno_ghostwriter.writer.links import LinkChecker, NoLinkChecker
from inferno_ghostwriter.writer.schemas import ArticlePlan, Critique, ImageSlot, TitleOptions

if TYPE_CHECKING:
    from inferno_ghostwriter.sources.service import SourceContext

log = logging.getLogger(__name__)

# Image kinds that read no brief detail or visual mix: they start drawing before the image briefs call returns.
BRIEFLESS = ("hero", "meme")


class WriterError(ValueError):
    pass


@dataclass
class _Run:
    """How far a generation got, and the post as it was before it: what a stop or a failure can go back to."""

    before: dict[str, Any]
    revisions: list[dict[str, Any]]
    undone: list[dict[str, Any]]
    # The first draft replaced the old text; the finished text (edited, with its references) replaced the draft.
    drafted: bool = False
    written: bool = False


# A revision edits the draft. One much shorter than it lost sections, so the draft is kept.
MIN_REVISION_SHARE = 0.5


@dataclass
class Variation:
    """What an A/B test's challenger changes beyond its dials (see abtest.perturb): the examples and the emphasis."""

    exemplar_ids: list[int]
    emphasis: str = ""


def writer_system(voice_profile: str, exemplars: str, lessons: str = "", playbook: str = "", emphasis: str = "") -> list[SystemBlock]:
    """Stable prefix shared by every call in a project, cached after the exemplars.

    ``emphasis`` is an A/B challenger's "lean on this, ease off that" block; empty for every normal post.
    """
    blocks = [SystemBlock(raw("writer_system")), SystemBlock(f"# Voice profile\n\n{voice_profile}")]
    if lessons:
        blocks.append(
            SystemBlock(
                "# Edits the author keeps making to generated posts\n\n"
                "The author made these changes to earlier drafts. Write so they would not need to make them again.\n\n" + lessons
            )
        )
    if playbook:
        blocks.append(
            SystemBlock(
                "# What has landed with this author's readers\n\n"
                "These moves made the author's best-received posts work. Use them where they fit this post; never force them.\n\n"
                + playbook
            )
        )
    if emphasis:
        blocks.append(SystemBlock(emphasis))
    # One-hour lifetime: the author reads, then tweaks, rewrites or redraws minutes later, and this is the big prefix.
    return [*blocks, SystemBlock(exemplars, cache=True, ttl="1h")]


def normalize_slots(slots: list[ImageSlot], count: int, section_count: int) -> list[ImageSlot]:
    """Guarantee: hero first, meme last, exactly ``count`` slots, unique ids."""
    hero = next((s for s in slots if s.kind == "hero"), None) or ImageSlot(
        slot_id="hero", kind="hero", section_index=-1, purpose="Thumbnail and opening image", brief="The post's central idea"
    )
    meme = next((s for s in slots if s.kind == "meme"), None) or ImageSlot(
        slot_id="meme", kind="meme", section_index=max(0, section_count - 1), purpose="Closing laugh", brief="A joke about the post's topic"
    )
    middle = [s for s in slots if s is not hero and s is not meme and s.kind not in ("hero", "meme")]
    room = max(0, count - 2)
    if len(middle) > room:
        # Too many: drop slots from the end, but keep every one that must be an exact form (a roundup's examples).
        keep = {id(s) for s in [s for s in middle if s.form][:room]}
        keep |= {id(s) for s in [s for s in middle if not s.form][: room - len(keep)]}
        middle = [s for s in middle if id(s) in keep]
    hero = hero.model_copy(update={"slot_id": "hero", "section_index": -1, "asset": ""})
    meme = meme.model_copy(update={"slot_id": "meme", "section_index": max(0, section_count - 1), "asset": ""})
    new_ids = {s.slot_id: f"img{i + 2}" for i, s in enumerate(middle)}
    # An image can only build on an earlier one that is still in the post.
    renamed = [
        s.model_copy(
            update={
                "slot_id": f"img{i + 2}",
                "builds_on": new_ids[s.builds_on] if s.builds_on in new_ids and list(new_ids).index(s.builds_on) < i else "",
            }
        )
        for i, s in enumerate(middle)
    ]
    return [hero, *renamed, meme]


def clean_assets(slots: list[ImageSlot], allowed: set[str]) -> list[ImageSlot]:
    """Repo figures only where they may go: a known id, in-body slots only, each figure once."""
    seen: set[str] = set()
    out = []
    for slot in slots:
        asset = slot.asset.strip()
        if asset and (slot.kind in ("hero", "meme", "hands_on_viz") or asset not in allowed or asset in seen):
            asset = ""
        seen.add(asset)
        out.append(slot if asset == slot.asset else slot.model_copy(update={"asset": asset}))
    return out


def _placeholder_note(slot: ImageSlot, figures: dict[str, dict[str, Any]]) -> str:
    """How the draft is told about one image slot (a repo figure brings the code that drew it)."""
    note = f"`{{{{image:{slot.slot_id}}}}}` ({slot.kind}: {slot.purpose})"
    figure = figures.get(slot.asset) if slot.asset else None
    if figure is None:
        return note
    note += f" [a figure from the repository, shown as it is: {figure.get('alt') or figure.get('context') or slot.brief}"
    if figure.get("code"):
        note += (
            "; when the post shows code here, put the code that drew it directly above the placeholder, copied exactly:\n"
            f"```\n{figure['code']}\n```\n"
        )
    return note + "]"


def ensure_placeholders(markdown: str, slots: list[ImageSlot]) -> str:
    """Insert any placeholder the draft forgot, in a sensible spot."""
    present = set(PLACEHOLDER_RE.findall(markdown))
    lines = markdown.rstrip().splitlines()
    for slot in slots:
        if slot.slot_id in present:
            continue
        tag = f"{{{{image:{slot.slot_id}}}}}"
        if slot.kind == "hero":
            insert_at = _after_title_block(lines)
        elif slot.kind == "meme":
            insert_at = len(lines)
        elif slot.kind == "hands_on_viz":
            insert_at = _after_plot_code(lines, slot.section_index)
        else:
            insert_at = _end_of_section(lines, slot.section_index)
        lines[insert_at:insert_at] = ["", tag, ""]
    # Drop placeholders that do not match a slot.
    valid = {s.slot_id for s in slots}
    text = "\n".join(lines)
    text = PLACEHOLDER_RE.sub(lambda m: m.group(0) if m.group(1) in valid else "", text)
    text = strip_todos(strip_image_captions(text))
    return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"


# Notes to the author ("[TODO: verify the number]", "(TODO: add link)", "TODO: ...") never belong in a finished post.
_TODO_RE = re.compile(r"\s*[\[(]\s*TODO\b[^\])]*[\])]|^\s*[*_>-]*\s*TODO\s*:.*$", re.IGNORECASE | re.MULTILINE)


def strip_todos(markdown: str) -> str:
    """Remove TODO notes outside code blocks; a line left empty is dropped."""
    out: list[str] = []
    in_code = False
    for line in markdown.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if in_code or "todo" not in line.lower():
            out.append(line)
            continue
        cleaned = _TODO_RE.sub("", line).rstrip()
        if cleaned.strip() or not line.strip():
            out.append(cleaned)
    return "\n".join(out)


# A caption or credit line the writer copied from the author's habits ("Photo by X on Unsplash",
# "Visualization: Jane, made with a BI tool"). Images carry their own caption and credit.
_CAPTION_RE = re.compile(
    r"^[*_\s>]*(?:photo|image|illustration|visuali[sz]ation|chart|diagram|graphic|figure|fig\.|source|credit|screenshot|meme)s?"
    r"\b\s*(?:by\b|from\b|:|-|–|—|\|)"
    r"|unsplash|made with|\[todo:\s*(?:photographer|image|credit|caption)",
    re.IGNORECASE,
)
_EMPHASIS_LINE_RE = re.compile(r"^\s*(\*[^*].*[^*]\*|_[^_].*[^_]_|\*\*.+\*\*)\s*$")


def _is_caption(line: str, *, allow_emphasis: bool) -> bool:
    if not line.strip() or len(line.split()) > 30 or line.lstrip().startswith(("#", "```", "{{")):
        return False
    if line.rstrip(" *_").endswith(":"):
        return False  # a lead-in ("**Memes:** ... Here is one of the early ones:"), not a caption
    return bool(_CAPTION_RE.search(line)) or (allow_emphasis and bool(_EMPHASIS_LINE_RE.match(line)))


def strip_image_captions(markdown: str) -> str:
    """Drop caption/credit lines written next to image placeholders."""
    lines = markdown.split("\n")
    drop: set[int] = set()
    for i, line in enumerate(lines):
        if not PLACEHOLDER_RE.fullmatch(line.strip()):
            continue
        after = next((j for j in range(i + 1, len(lines)) if lines[j].strip()), None)
        if after is not None and _is_caption(lines[after], allow_emphasis=True):
            drop.add(after)
        # Above the image only obvious credits: an italic line there is usually the subtitle.
        before = next((j for j in range(i - 1, -1, -1) if lines[j].strip()), None)
        if before is not None and _is_caption(lines[before], allow_emphasis=False):
            drop.add(before)
    return "\n".join(line for i, line in enumerate(lines) if i not in drop)


def _after_title_block(lines: list[str]) -> int:
    index = 0
    for i, line in enumerate(lines[:6]):
        if line.startswith("# ") or (line.startswith("*") and line.endswith("*") and len(line) > 2):
            index = i + 1
    return index


def _after_plot_code(lines: list[str], section_index: int) -> int:
    """Just after the last plotting example in a section (the picture is that code's output); the section's end if none."""
    end = _end_of_section(lines, section_index)
    headings = [i for i, line in enumerate(lines) if line.startswith("## ")]
    start = headings[min(max(section_index, 0), len(headings) - 1)] if headings else 0
    inside = "\n".join(lines[start:end])
    plots = [b for b in code_blocks(inside) if handson_slots.draws_chart(b)]
    return start + plots[-1].end + 1 if plots else end


def _end_of_section(lines: list[str], section_index: int) -> int:
    headings = [i for i, line in enumerate(lines) if line.startswith("## ")]
    if not headings:
        return len(lines)
    target = min(max(section_index, 0), len(headings) - 1)
    return headings[target + 1] if target + 1 < len(headings) else len(lines)


def split_title(markdown: str) -> tuple[str, str]:
    title = subtitle = ""
    for line in markdown.splitlines()[:6]:
        stripped = line.strip()
        if stripped.startswith("# ") and not title:
            title = stripped[2:].strip()
        elif title and stripped.startswith("*") and stripped.endswith("*") and len(stripped) > 2:
            subtitle = stripped.strip("*_ ").strip()
            break
    return title, subtitle


def set_title(markdown: str, title: str) -> str:
    lines = markdown.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("# "):
            lines[i] = f"# {title}"
            return "\n".join(lines) + ("\n" if markdown.endswith("\n") else "")
    return f"# {title}\n\n{markdown}"


def format_callbacks(plan: ArticlePlan) -> str:
    """The plan's running jokes and key concepts, with section headings, for the editor."""

    def where(index: int) -> str:
        if index < 0:
            return "the opening"
        return f'"{plan.sections[index].heading}"' if index < len(plan.sections) else f"section {index + 1}"

    lines = [
        f"- {c.kind.replace('_', ' ')}: {c.idea} (set up in {where(c.introduce_in)}; "
        f"revisited in {', '.join(where(i) for i in c.revisit_in) or 'no later section'}; payoff: {c.payoff})"
        for c in plan.callbacks
    ]
    return "\n".join(lines) or "(none planned)"


def measure(markdown: str, baseline: dict[str, Any]) -> dict[str, Any]:
    as_images = PLACEHOLDER_RE.sub(lambda m: f"![{m.group(1)}](image)", markdown)
    doc = parse_markdown(as_images)
    return {**fidelity(baseline, compute(doc)), "word_count": doc.word_count}


async def generate_article(
    *,
    engine: Engine,
    llm: LLM,
    settings: Settings,
    images: ImageService,
    project_id: int,
    ctx: JobContext | Reporter,
    links: LinkChecker | None = None,
    variation: Variation | None = None,
    sandbox: Sandbox | None = None,
    sources: SourceContext | None = None,
) -> dict[str, Any]:
    """Write the project's post and draw its images. ``variation`` is set only for an A/B test's challenger.

    ``sandbox`` runs example code (hands-on images, library experiments); None means code is never run.
    ``sources`` reads the repos, folders and pages the post is about; None means a post's sources are not read."""
    # expire_on_commit=False: these rows are read for the rest of the (long) job after the session closes.
    with Session(engine, expire_on_commit=False) as session:
        project = session.get(Project, project_id)
        if project is None:
            raise WriterError("Project not found.")
        persona = session.get(Persona, project.persona_id)
        voice_profile = current_voice_profile(session, project.persona_id)
        samples = list(session.exec(select(Sample).where(Sample.persona_id == project.persona_id)))
        # The whole post as it is now, images included: "Undo" after the new text is in, or a stop before it is.
        before = undo.checkpoint(session, images.storage, project, label="Regenerate post", kind="generate", slots=undo.ALL)
        run = _Run(before, list(project.revisions or []), list(project.undone or []))
        project.status = "generating"
        project.error = None
        session.add(project)
        session.commit()
        session.refresh(project)
    if persona is None:
        raise WriterError("The project's persona no longer exists.")
    if voice_profile is None:
        raise WriterError("Generate a voice profile for this persona before writing a post.")

    try:
        result = await _generate(
            engine,
            llm,
            settings,
            images,
            project,
            persona,
            voice_profile,
            samples,
            ctx,
            links or NoLinkChecker(),
            variation,
            sandbox,
            sources,
            run=run,
        )
    except asyncio.CancelledError:
        _stopped(engine, images, project_id, run)
        raise
    except Exception as exc:
        if not run.drafted and before["markdown"]:
            # Nothing new was written: the old post (its title, plan and references too) stays as it was.
            _put_back(engine, images, project_id, run)
        with Session(engine) as session:
            row = session.get(Project, project_id)
            if row is not None:
                row.status = "error"
                row.error = str(exc)[:2000]
                session.add(row)
                session.commit()
        images.fail_pending(project_id)
        raise
    with Session(engine) as session:
        if (row := session.get(Project, project_id)) is not None:
            undo.prune(images.storage, row)
    return result


class Reporter(Protocol):
    """Where pipeline progress goes: a JobContext in the app, a silent stub in evals."""

    async def progress(self, fraction: float, message: str) -> None: ...
    async def emit(self, event_type: str, data: Any) -> None: ...
    def add_usage(self, usage: dict[str, int]) -> None: ...


def answered(interview: list[dict[str, Any]] | None) -> list[dict[str, str]]:
    """The interview questions the author answered (skipped ones are left out)."""
    return [
        {"question": str(q.get("question", "")).strip(), "answer": str(q.get("answer", "")).strip()}
        for q in interview or []
        if str(q.get("answer", "")).strip()
    ]


def format_author_material(interview: list[dict[str, Any]] | None) -> str:
    """The author's interview answers for the plan and draft prompts; empty when there are none."""
    answers = answered(interview)
    if not answers:
        return ""
    body = "\n\n".join(f"Q: {a['question']}\nA: {a['answer']}" for a in answers)
    return (
        "\n<author_material>\nThe author answered a few questions for this post. These are their own stories, opinions and "
        "details: build the post around them and keep their wording close to verbatim (fix only grammar and flow), each in the "
        "section where it fits. Fill everything around them the way the author would.\n\n"
        f"{body}\n</author_material>\n"
    )


def format_anchor_block(anchors: str) -> str:
    if not anchors:
        return ""
    return (
        "\n<author_paragraphs>\nReal paragraphs the author wrote, picked for each part of this plan (openings for the hook, "
        "the closest body paragraphs for each section, closings for the ending). Write each part in the same hand: their "
        "sentence rhythm, how they start sentences, how specific they get, their asides. Never copy their sentences, stories or "
        f"jokes.\n\n{anchors}\n</author_paragraphs>\n"
    )


def author_material_check(interview: list[dict[str, Any]] | None) -> str:
    if not answered(interview):
        return ""
    return (
        "\nThe author gave their own material for this post (below). Check that each answer made it into the post close to "
        "their wording; flag any that was dropped or smoothed into generic prose.\n" + format_author_material(interview)
    )


@dataclass
class WrittenPost:
    markdown: str
    plan: ArticlePlan
    critique: Critique | None
    fidelity: dict[str, Any]
    authenticity: dict[str, Any]


async def write_post(
    *,
    llm: LLM,
    settings: Settings,
    voice_profile: VoiceProfile,
    samples: list[Sample],
    prompt: str,
    dials: ResolvedDials,
    reporter: Reporter,
    lessons: str = "",
    playbook: str = "",
    on_plan: Callable[[ArticlePlan], None] | None = None,
    on_draft: Callable[[str, dict[str, Any]], None] | None = None,
    enrich: Callable[[str, ArticlePlan, list[SystemBlock]], Awaitable[str]] | None = None,
    variation: Variation | None = None,
    interview: list[dict[str, Any]] | None = None,
    extra_material: str = "",
    sources: list[dict[str, Any]] | None = None,
    source_block: str = "",
    keep_brief_blocks: bool = True,
    series_material: str = "",
    series_check: Callable[[str], str] | None = None,
) -> WrittenPost:
    """Plan -> streamed draft -> critique/revise -> optional ``enrich`` pass (references). Images are a separate step.

    ``source_block`` is the digested material the post is about (``sources.format``); ``sources`` are the same sources
    again, for the editor's check against them. ``series_material`` is the ``<series>`` block of a post that is part of a
    series (``series.context``) and ``series_check`` what the editor checks each draft against for it."""
    exemplars = select_exemplars(prompt, samples)
    if variation is not None and variation.exemplar_ids:
        by_id = {s.id: s for s in samples}
        exemplars = [by_id[i] for i in variation.exemplar_ids if i in by_id] or exemplars
    system = writer_system(voice_profile.markdown, format_exemplars(exemplars), lessons, playbook, variation.emphasis if variation else "")
    settings_text = prompt_settings(dials)
    profile = author_profile(samples, voice_profile.baseline_stylometrics)
    # ``extra_material`` is facts the writer must build on (an experiment's results); it rides with the author's own material.
    material = format_author_material(interview) + extra_material
    # The sources sit apart from the author's own words: those are copied near verbatim, these are facts to get right.
    source_material = source_block or format_source_material(sources)
    # Figures the repository already has (see repos/): the planner may place them as they are instead of drawing.
    figures = {f["id"]: f for f in repo_figures(sources)}

    # 1. Plan
    await reporter.progress(0.03, "Planning the post")
    plan = await llm.structured(
        task="post plan",
        system=system,
        prompt=render(
            "plan",
            prompt=prompt,
            author_material=material,
            source_material=source_material,
            series_material=series_material,
            repo_figures=format_figure_menu(list(figures.values())),
            **settings_text,
        ),
        schema=ArticlePlan,
        effort=settings.effort_plan,
        usage=reporter.add_usage,
    )
    # A roundup gets one slot per example the planner named (plus the opening and closing images), unless the author
    # chose the count for this post.
    image_count = roundup.count_for_plan(dials.image_count, plan.visual_examples, chosen=dials.image_count_chosen)
    slots = clean_assets(normalize_slots(plan.image_slots, image_count, len(plan.sections)), set(figures))
    # Real-data charts the hands-on backstop may add: room for every roundup example.
    extra = max(handson_slots.MAX_EXTRA, len(plan.visual_examples), dials.visual_examples)
    plan = plan.model_copy(update={"image_slots": slots})
    await reporter.emit("plan", plan.model_dump())
    if on_plan:
        on_plan(plan)

    # 2. Draft (streamed)
    await reporter.progress(0.12, "Writing the first draft")

    async def stream_delta(text: str) -> None:
        await reporter.emit("draft_delta", {"text": text})

    async def reset_preview() -> None:
        await reporter.emit("draft_reset", {})

    placeholders = ", ".join(_placeholder_note(s, figures) for s in slots)
    draft = await write_prose(
        llm,
        task="draft",
        system=system,
        prompt=render(
            "draft",
            prompt=prompt,
            plan=json.dumps(plan.model_dump(exclude={"image_slots"}), indent=1),
            placeholders=placeholders,
            author_material=material,
            source_material=source_material,
            series_material=series_material,
            anchors=format_anchor_block(
                section_anchors(
                    plan.hook,
                    [(section.heading, "; ".join(section.key_points)) for section in plan.sections],
                    plan.closing,
                    profile.passages,
                )
            ),
            **settings_text,
        ),
        effort=settings.effort_draft,
        on_delta=stream_delta,
        on_reset=reset_preview,
        usage=reporter.add_usage,
    )
    # A placeholder the writer added for an example becomes a real slot instead of being dropped.
    draft, slots = add_example_slots(draft, slots, fill_dangling=False)
    draft, slots = handson_slots.settle_slots(draft, slots, dials.hands_on_charts, extra=extra)
    draft = ensure_placeholders(draft, slots)
    measured = measure(draft, voice_profile.baseline_stylometrics)
    if on_draft:
        on_draft(draft, measured)

    # 3. Critique and revise (the editor also sees the AI-writing tells the scan found and the texture gaps)
    critique: Critique | None = None
    try:
        for round_number in range(dials.revision_passes):
            await reporter.progress(0.45 + 0.1 * round_number, "Editor reviewing the draft for voice fidelity and AI tells")
            critique = await llm.structured(
                task="critique",
                system=system,
                prompt=render(
                    "critique",
                    draft=draft,
                    fidelity=json.dumps(measured, indent=1),
                    ai_tells=scan(draft, profile).tells_text(),
                    texture=texture_report(draft, profile.texture).text(),
                    author_material_check=author_material_check(interview),
                    source_material_check=source_material_check(sources) if source_block else "",
                    series_check=series_check(draft) if series_check else "",
                    verbatim_missing=verbatim.format_missing(draft, prompt) if keep_brief_blocks else "",
                    callbacks=format_callbacks(plan),
                    missing_examples=format_missing_examples(draft),
                    **settings_text,
                ),
                schema=Critique,
                effort=settings.effort_critique,
                usage=reporter.add_usage,
            )
            await reporter.emit("critique", critique.model_dump())
            if critique.overall >= 9 and not critique.revision_instructions:
                break
            await reporter.progress(0.5 + 0.1 * round_number, "Revising to sound more like you")
            await reporter.emit("draft_reset", {})
            revised = await write_prose(
                llm,
                task="revision",
                system=system,
                prompt=render("revise", draft=draft, critique=json.dumps(critique.model_dump(), indent=1)),
                effort=settings.effort_draft,
                on_delta=stream_delta,
                on_reset=reset_preview,
                usage=reporter.add_usage,
            )
            if (kept := len(revised.split()) / max(1, len(draft.split()))) < MIN_REVISION_SHARE:
                raise LLMError(f"the revision came back with only {kept:.0%} of the draft's words")
            draft, slots = add_example_slots(revised, slots, fill_dangling=False)
            draft, slots = handson_slots.settle_slots(draft, slots, dials.hands_on_charts, extra=extra)
            draft = ensure_placeholders(draft, slots)
            measured = measure(draft, voice_profile.baseline_stylometrics)
    except LLMError as exc:
        # The first draft is already good enough to keep; a failed editing pass should not lose it.
        log.warning("Editing pass failed; keeping the current draft: %s", exc)
        await reporter.emit("draft_reset", {})
        await reporter.emit("draft_delta", {"text": draft})

    # Anything the post still introduces without showing becomes an image, drawn with the others.
    draft, slots = add_example_slots(draft, slots)
    draft, slots = handson_slots.settle_slots(draft, slots, dials.hands_on_charts, extra=extra)
    draft = ensure_placeholders(draft, slots)
    if slots != plan.image_slots:
        plan = plan.model_copy(update={"image_slots": slots})
        measured = measure(draft, voice_profile.baseline_stylometrics)
        await reporter.emit("plan", plan.model_dump())
        await reporter.emit("draft_reset", {})
        await reporter.emit("draft_delta", {"text": draft})

    # 4. Humanize: rewrite only what the detector models, the twin test and texture flag; keep the better version.
    checked: dict[str, Any] | None = None

    async def humanize_round(round_number: int, _count: int) -> None:
        await reporter.progress(0.6 + 0.03 * round_number, "Humanizing the passages that read as machine-written")

    try:
        humanized, checked = await humanize_post(
            llm=llm,
            settings=settings,
            system=system,
            markdown=draft,
            voice_profile=voice_profile.markdown,
            profile=profile,
            finish=lambda text: ensure_placeholders(text, slots),
            usage=reporter.add_usage,
            on_round=humanize_round,
        )
    except Exception:
        # Humanizing makes a post better; failing must never cost the author the post.
        log.exception("Humanize pass failed; keeping the edited draft")
        humanized = draft
    if humanized != draft:
        draft = humanized
        measured = measure(draft, voice_profile.baseline_stylometrics)
        await reporter.emit("draft_reset", {})
        await reporter.emit("draft_delta", {"text": draft})
    checked_text = draft

    # 5. References: a later pass over the finished text, so they never get in the way of the voice edit.
    if enrich is not None:
        try:
            enriched = await enrich(draft, plan, system)
        except Exception:
            # References make a post stronger; failing to find them must never cost the author the post.
            log.exception("Adding references failed; keeping the post without them")
        else:
            if enriched != draft:
                draft = enriched
                measured = measure(draft, voice_profile.baseline_stylometrics)
                await reporter.emit("draft_reset", {})
                await reporter.emit("draft_delta", {"text": draft})

    # Blocks the brief shows (a prompt, a script) go back in word for word if any went missing along the way.
    if keep_brief_blocks:
        restored = verbatim.restore(draft, prompt)
        if restored != draft:
            draft = restored
            measured = measure(draft, voice_profile.baseline_stylometrics)
            await reporter.emit("draft_reset", {})
            await reporter.emit("draft_delta", {"text": draft})

    # 6. AI-generation detection report (the humanize check is reused when nothing changed since)
    await reporter.progress(0.69, "Checking how human the post reads")
    authenticity = (
        checked
        if checked is not None and checked_text == draft
        else await analyze(
            llm=llm,
            settings=settings,
            markdown=draft,
            voice_profile=voice_profile.markdown,
            profile=profile,
            use_judge=settings.ai_detection,
            usage=reporter.add_usage,
        )
    )
    await reporter.emit("authenticity", authenticity)

    return WrittenPost(markdown=draft, plan=plan, critique=critique, fidelity=measured, authenticity=authenticity)


async def _generate(
    engine: Engine,
    llm: LLM,
    settings: Settings,
    images: ImageService,
    project: Project,
    persona: Persona,
    voice_profile: VoiceProfile,
    samples: list[Sample],
    ctx: JobContext | Reporter,
    links: LinkChecker,
    variation: Variation | None = None,
    sandbox: Sandbox | None = None,
    sources: SourceContext | None = None,
    *,
    run: _Run,
) -> dict[str, Any]:
    from inferno_ghostwriter.writer import references  # imports this module

    assert project.id is not None
    project_id = project.id

    # What the post is about is read first (and fails the post early, before any writing is paid for, if it cannot be).
    source_block = ""
    if project.sources:
        if sources is None:
            raise WriterError("This post has sources, but nothing is set up to read them.")
        from inferno_ghostwriter.sources.service import prepare_sources  # it reads pages through this package

        try:
            source_block = await prepare_sources(ctx=sources, project_id=project_id, reporter=ctx)
        except SourceError as exc:
            raise WriterError(str(exc)) from exc
        with Session(engine) as session:
            fresh = session.get(Project, project_id)
            if fresh is not None:
                project = fresh
    assert project.id is not None
    # A part of a series is told what the other parts did and will do (earlier written parts are digested first).
    series_material, series_check = "", None
    if project.series_id is not None:
        from inferno_ghostwriter.series.context import series_context  # the series package imports this one

        await ctx.progress(0.02, "Reading the earlier parts of the series")
        series_material, series_check = await series_context(engine, llm, settings, project, usage=ctx.add_usage)
    dials = resolve(
        Dials(**(project.dials or {})),
        persona,
        project.prompt,
        default_revisions=settings.revision_passes,
        words_per_image=(voice_profile.baseline_stylometrics or {}).get("words_per_image"),
        code_runs=settings.allow_code_execution,
    )

    async def add_references(draft: str, plan: ArticlePlan, system: list[SystemBlock]) -> str:
        from inferno_ghostwriter.writer.own_posts import links_from
        from inferno_ghostwriter.writer.voices import context_for

        markdown, woven = await references.weave_references(
            llm=llm,
            settings=settings,
            links=links,
            system=system,
            markdown=draft,
            title=plan.chosen_title,
            dials=dials,
            image_plan=plan.model_dump(),
            reporter=ctx,
            count=dials.reference_count,
            kinds=list(dials.reference_kinds),
            voices=context_for(engine, persona, project_id, note=dials.reference_note),
            own=links_from(
                list(persona.own_sites or []),
                [s for s in samples if s.kind == "own"],
                query=f"{plan.chosen_title}\n{draft}",
                exclude_title=plan.chosen_title,
            ),
            affiliate_tag=persona.amazon_affiliate_tag or "",
        )
        references.replace_references(engine, project_id, woven)
        return markdown

    # A library bake-off runs first (every scenario is asked and its code run), so the writer can build on real results.
    experiment = load_experiment(project.experiment)
    pngs: dict[str, bytes] = {}
    experiment_notes = ""
    if experiment is not None:
        from inferno_ghostwriter.experiments import service as experiments  # it imports this package

        await ctx.progress(0.02, "Running the experiment")
        # A regeneration keeps the answers already on file (no new model calls); only the code runs again.
        experiment, pngs = await experiments.execute(
            llm=llm,
            settings=settings,
            sandbox=sandbox,
            experiment=experiment,
            reporter=ctx,
            reuse=any(s.code for s in experiment.scenarios),
        )
        experiments.save(engine, project_id, experiment)
        experiment_notes = "\n" + writer_notes(experiment) + "\n"

    def save_draft(draft: str, measured: dict[str, Any]) -> None:
        # The post being replaced is one step back in the history, with its images and references.
        steps = [run.before, *run.revisions][: undo.MAX_REVISIONS] if run.before["markdown"] else run.revisions
        _save(engine, project_id, markdown=draft, fidelity=measured, revisions=steps, undone=[])
        run.drafted = True

    # Old references belong to the old text.
    references.replace_references(engine, project_id, [])
    post = await write_post(
        llm=llm,
        settings=settings,
        voice_profile=voice_profile,
        samples=samples,
        prompt=project.prompt,
        dials=dials,
        reporter=ctx,
        lessons=format_lessons(persona.edit_lessons),
        playbook=format_playbook(persona.playbook),
        on_plan=lambda plan: _save(
            engine,
            project_id,
            # Pinned titles survive "Regenerate post" and lead the new options.
            plan={**plan.model_dump(), "title_options": merge_titles(project.pinned_titles or [], plan.title_options)},
            title=plan.chosen_title,
            subtitle=plan.subtitle,
            voice_profile_version=voice_profile.version,
        ),
        on_draft=save_draft,
        enrich=add_references,
        variation=variation,
        interview=project.interview or None,
        extra_material=experiment_notes,
        sources=project.sources or None,
        source_block=source_block,
        keep_brief_blocks=experiment is None,
        series_material=series_material,
        series_check=series_check,
    )
    draft, plan, slots = post.markdown, post.plan, post.plan.image_slots
    if experiment is not None:
        # Code, not the writer, puts each prompt, its exact code and its chart in the post, and adds the charts' slots.
        draft, expanded = experiments.expand_into(plan.model_dump(), draft, experiment)
        plan = ArticlePlan.model_validate(expanded)
        slots = plan.image_slots

    title, subtitle = split_title(draft)
    _save(
        engine,
        project.id,
        markdown=draft,
        # The plan again: examples found while editing may have added image slots.
        plan={**plan.model_dump(), "title_options": merge_titles(project.pinned_titles or [], plan.title_options)},
        title=title or plan.chosen_title,
        subtitle=subtitle or plan.subtitle,
        critique=post.critique.model_dump() if post.critique else None,
        fidelity=post.fidelity,
        authenticity=post.authenticity,
        # The pure generated text, to compare with what the author publishes (see evolution).
        baseline_markdown=draft,
        baseline_title=title or plan.chosen_title,
    )

    # 6. Images
    image_ids = _create_image_rows(engine, project.id, slots)
    run.written = True  # from here on a stop keeps the new post; only the images still to come are missing
    await ctx.progress(0.7, f"Creating {len(slots)} images")
    finished = 0
    # An experiment's charts were already drawn by the code that ran; the side-by-side image waits for all of them.
    charts = {s.slot_id: s for s in experiment.scenarios if s.slot_id} if experiment is not None else {}
    post_id = project.id
    assert post_id is not None

    async def prepare_body() -> None:
        # The planner briefed each image before the text existed: now that it is written, say what each in-body picture
        # has to deliver (one short call for all of them; without it the planned briefs stand).
        await refresh_image_briefs(
            engine,
            llm,
            settings,
            post_id,
            title=title or plan.chosen_title,
            markdown=draft,
            slots=[s for s in slots if s.slot_id not in charts and not s.asset],
            usage=ctx.add_usage,
        )
        # Suggest a shape for each in-body image so the set varies (no model call; the pitch may ignore it).
        plan_visual_mix(
            engine,
            post_id,
            markdown=draft,
            priorities=image_priorities.merge(getattr(persona, "default_image_priorities", None), project.image_priorities),
        )

    # The opening image and the closing meme read no briefs: they start now, while the in-body images wait for them.
    body_ready = asyncio.create_task(prepare_body())
    assets = {s.slot_id: s.asset for s in slots if s.asset}
    after = {experiment.montage_slot: list(charts)} if experiment is not None else {}

    async def make(job: ImageJob) -> None:
        if job.slot_id in charts and experiment is not None and charts[job.slot_id].id in pngs:
            images.save_experiment_image(job.image_id, pngs[charts[job.slot_id].id], charts[job.slot_id], persona, experiment.model)
            return
        if job.kind not in BRIEFLESS:
            await asyncio.shield(body_ready)
        if job.slot_id in assets and await _place_repo_figure(
            images, sources, project.sources or [], job.image_id, assets[job.slot_id], persona, title or plan.chosen_title, ctx
        ):
            return
        await images.create(
            job.image_id,
            persona=persona,
            title=title or plan.chosen_title,
            markdown=draft,
            voice_profile=voice_profile.markdown,
            brand_kit=project.brand_kit,
            usage=ctx.add_usage,
            progress=stage_events(ctx, job.image_id),
        )

    async def ready(job: ImageJob) -> None:
        nonlocal finished
        finished += 1
        await ctx.emit("image_ready", {"image_id": job.image_id})
        await ctx.progress(0.7 + 0.28 * finished / len(image_ids), f"Created {finished} of {len(image_ids)} images")

    jobs = [ImageJob(i, s.kind, s.slot_id, s.builds_on) for i, s in zip(image_ids, slots, strict=True)]
    # The closing meme waits only for the opener's decision (meme or not), and only when the opener could be a meme.
    may_be_meme = any(s.kind == "hero" for s in slots) and images.opening_may_be_meme(project.id, persona)
    try:
        await draw_images(jobs, make, opener_may_be_meme=may_be_meme, on_ready=ready, after=after)
    except BaseException:
        body_ready.cancel()  # a failed or cancelled run does not wait for (or pay for) the briefs call
        raise
    finally:
        await asyncio.gather(body_ready, return_exceptions=True)  # never left running (a post with no body image)
    _save(engine, project.id, status="ready")
    if project.series_id is not None and project.variant is None:
        await _digest_part(engine, llm, settings, project.id, ctx)
    await ctx.progress(1.0, "Your post is ready")
    return {"project_id": project.id}


def _put_back(engine: Engine, images: ImageService, project_id: int, run: _Run) -> None:
    """Make the post what it was before this generation."""
    with Session(engine) as session:
        project = session.get(Project, project_id)
        if project is None:
            return
        undo.go_back(session, images.storage, project, run.before)
        project.revisions, project.undone = run.revisions, run.undone
        session.commit()
        undo.prune(images.storage, project)


def _stopped(engine: Engine, images: ImageService, project_id: int, run: _Run) -> None:
    """The author stopped a generation (or the app is closing). A finished text is kept, with only its missing images to
    draw; before that a post that existed goes back to what it was, and a new one keeps its first draft if it has one."""
    if not run.written and (run.before["markdown"] or not run.drafted):
        _put_back(engine, images, project_id, run)
    elif not run.written:
        with Session(engine) as session:
            row = session.get(Project, project_id)
            slots = [ImageSlot.model_validate(s) for s in (row.plan or {}).get("image_slots") or []] if row is not None else []
            draft = ensure_placeholders(row.markdown, slots) if row is not None else ""
        _save(engine, project_id, markdown=draft, baseline_markdown=draft, baseline_title=split_title(draft)[0])
        _create_image_rows(engine, project_id, slots)
    images.fail_pending(project_id, STOPPED_PENDING)
    with Session(engine) as session:
        row = session.get(Project, project_id)
        if row is None:
            return
        # A hidden post of an A/B test is written again from the start ("Try again"), so it counts as unfinished.
        row.status = "error" if row.variant else "ready" if row.markdown else "new"
        row.error = "Stopped." if row.variant else None
        session.add(row)
        session.commit()


async def _place_repo_figure(
    images: ImageService,
    sources: SourceContext | None,
    project_sources: list[dict[str, Any]],
    image_id: int,
    asset: str,
    persona: Persona,
    title: str,
    ctx: JobContext | Reporter,
) -> bool:
    """Show a figure from the post's repository in this slot (then read it, so its alt text and the text around it can be
    checked). False when the figure is gone: the slot is then drawn like any other."""
    if sources is None or sources.readers.repos is None:
        return False
    from inferno_ghostwriter.repos.reader import figure_data  # repos imports the sources this package reads

    found = await figure_data(sources.readers.repos, project_sources, asset)
    if found is None:
        log.info("Repo figure %s is gone; drawing slot %s instead", asset, image_id)
        return False
    data, entry, label = found
    try:
        images.save_repo_figure(image_id, data, entry, persona, source=label)
    except Exception as exc:  # noqa: BLE001 - an unreadable picture is drawn instead, never a failed post
        log.info("Repo figure %s could not be read (%s); drawing it instead", asset, exc)
        return False
    await images.describe_upload(image_id, title=title, usage=ctx.add_usage)
    return True


async def _digest_part(engine: Engine, llm: LLM, settings: Settings, project_id: int, ctx: JobContext | Reporter) -> None:
    """Read a finished series part for the parts after it (never fails the post: a later part reads it again)."""
    from inferno_ghostwriter.series.digest import ensure_digest  # the series package imports this one

    try:
        await ensure_digest(engine, llm, settings, project_id, usage=ctx.add_usage)
    except Exception:
        log.exception("Reading part %s for the rest of its series failed", project_id)


TITLE_OPTION_COUNT = 5


def merge_titles(*groups: list[str]) -> list[str]:
    """Concatenate title lists, dropping blanks and case-insensitive duplicates (first wins)."""
    seen: set[str] = set()
    out: list[str] = []
    for title in (t.strip() for group in groups for t in group):
        if title and title.casefold() not in seen:
            seen.add(title.casefold())
            out.append(title)
    return out


async def regenerate_titles(*, llm: LLM, settings: Settings, engine: Engine, project_id: int) -> list[str]:
    """Replace the title options the author did not keep; the current and pinned titles stay."""
    with Session(engine) as session:
        project = session.get(Project, project_id)
        if project is None:
            raise WriterError("Project not found.")
        voice_profile = current_voice_profile(session, project.persona_id)
        samples = list(session.exec(select(Sample).where(Sample.persona_id == project.persona_id)))
        persona = session.get(Persona, project.persona_id)
    if voice_profile is None:
        raise WriterError("This persona has no voice profile yet.")
    lessons = format_lessons(persona.edit_lessons if persona else None)
    playbook = format_playbook(persona.playbook if persona else None)
    plan = dict(project.plan or {})
    keep = merge_titles([project.title], project.pinned_titles or [])
    rejected = [t for t in plan.get("title_options", []) if t.casefold() not in {k.casefold() for k in keep}]
    count = max(1, TITLE_OPTION_COUNT - len(keep))

    system = writer_system(voice_profile.markdown, format_exemplars(select_exemplars(project.prompt, samples)), lessons, playbook)
    result = await llm.structured(
        task="title options",
        system=system,
        prompt=render(
            "titles",
            count=count,
            prompt=project.prompt,
            outline=_outline(project.markdown) or project.prompt,
            keep="\n".join(f"- {t}" for t in keep) or "(none)",
            rejected="\n".join(f"- {t}" for t in rejected) or "(none)",
        ),
        schema=TitleOptions,
        effort=settings.effort_plan,
        max_tokens=8000,
    )
    fresh = [t for t in merge_titles(result.title_options) if t.casefold() not in {r.casefold() for r in rejected}]
    options = merge_titles(keep, fresh)[: max(TITLE_OPTION_COUNT, len(keep))]
    plan["title_options"] = options
    _save(engine, project_id, plan=plan)
    return options


def _outline(markdown: str) -> str:
    """Title, subtitle, headings and the opening paragraph: enough to title the post without resending it."""
    lines = [line for line in markdown.splitlines() if line.strip() and not PLACEHOLDER_RE.fullmatch(line.strip())]
    head = lines[:2]
    body = [line for line in lines[2:] if not line.startswith(("#", "```"))]
    headings = [line for line in lines if line.startswith("## ")]
    return "\n".join([*head, *(body[:1]), "", *headings]).strip()


def prompt_settings(dials: ResolvedDials) -> dict[str, Any]:
    include_code = {
        "auto": "include where they genuinely help the reader",
        "yes": "include key code snippets and/or LLM prompts",
        "no": "do not include code",
    }[dials.include_code]
    if dials.hands_on_charts == "lots":
        include_code = "include complete, runnable examples (each one draws a chart) and the LLM prompts the post is about"
    return {
        "topic": dials.topic,
        "audience": dials.audience or "the author's usual readers",
        "target_words": dials.target_words,
        "humor": dials.humor,
        "humor_guide": dials.humor_guide,
        "education": dials.education,
        "education_guide": dials.education_guide,
        "style_guide": dials.style_guide,
        "formula_guide": dials.formula_guide,
        "include_code": include_code,
        "platform": dials.platform,
        "platform_guide": dials.platform_guide,
        "image_count": dials.image_count,
        "hands_on_guide": handson_slots.guide(dials.hands_on_charts),
        "visual_examples_guide": roundup.guide(roundup.from_dials(dials.visual_examples, dials.visual_subject, dials.visual_items)),
    }


def _save(engine: Engine, project_id: int, **fields: Any) -> None:
    with Session(engine) as session:
        project = session.get(Project, project_id)
        if project is None:
            return
        for key, value in fields.items():
            setattr(project, key, value)
        project.updated_at = utcnow()
        session.add(project)
        session.commit()


async def refresh_image_briefs(
    engine: Engine,
    llm: LLM,
    settings: Settings,
    project_id: int,
    *,
    title: str,
    markdown: str,
    slots: list[ImageSlot],
    usage: UsageSink | None = None,
) -> int:
    """Read from the written post what each in-body image must deliver (``images/briefs.py``) and store it on the
    image rows; returns how many were stored. Never fails the post: on any error the planned briefs stand."""
    from inferno_ghostwriter.images.service import image_context

    asks = [
        image_briefs.SlotAsk(s.slot_id, s.kind, s.purpose, s.brief, image_context(markdown, s.slot_id, 1200, 600), s.form)
        for s in slots
        if image_briefs.wants_detail(s.kind)
    ]
    if not asks:
        return 0
    try:
        details = await image_briefs.refresh(llm, settings, title=title, markdown=markdown, slots=asks, usage=usage)
    except (LLMError, ValueError) as exc:  # a schema the model could not fill is no reason to lose the post
        log.info("Image briefs were not refreshed: %s", exc)
        return 0
    if not details:
        return 0
    with Session(engine) as session:
        rows = session.exec(select(ProjectImage).where(ProjectImage.project_id == project_id)).all()
        stored = 0
        for row in rows:
            if row.slot_id in details:
                row.brief_detail = details[row.slot_id]
                session.add(row)
                stored += 1
        session.commit()
    return stored


def plan_visual_mix(engine: Engine, project_id: int, *, markdown: str, priorities: dict[str, str] | None = None) -> dict[str, str]:
    """Store a suggested shape on every in-body image row (``images/mix.py``), from the relations the briefs read and
    the slots' exact forms; returns slot id -> shape. Never fails the post."""
    with Session(engine) as session:
        rows = session.exec(select(ProjectImage).where(ProjectImage.project_id == project_id).order_by(col(ProjectImage.position))).all()
        body = [r for r in rows if image_briefs.wants_detail(r.kind) and not r.asset]
        views = [
            visual_mix.SlotView(
                r.slot_id,
                r.kind,
                relation=str((r.brief_detail or {}).get("relation") or ""),
                form=image_briefs.form_of(r.form, r.brief_detail or {}),
                builds_on=r.builds_on,
            )
            for r in body
        ]
        shapes = visual_mix.suggest(views, markdown=markdown, priorities=priorities, seed=project_id)
        for row in body:
            row.planned_shape = shapes.get(row.slot_id, "")
            session.add(row)
        session.commit()
    return shapes


# Versions of a slot carried into a new draft of the post (the newest; older ones stay on disk).
MAX_EARLIER_VERSIONS = 30


def _create_image_rows(engine: Engine, project_id: int, slots: list[ImageSlot]) -> list[int]:
    with Session(engine) as session:
        # A new draft gets new image rows, but no picture is lost: each slot keeps the versions drawn for it in earlier
        # drafts (marked, so Versions can say so), and the files stay where they are.
        earlier = {
            old.slot_id: [{**entry, "earlier_draft": True} for entry in old.history or []]
            for old in session.exec(select(ProjectImage).where(ProjectImage.project_id == project_id))
        }
        session.exec(delete(ProjectImage).where(col(ProjectImage.project_id) == project_id))  # type: ignore[call-overload]
        rows = [
            ProjectImage(
                project_id=project_id,
                slot_id=slot.slot_id,
                position=i,
                kind=slot.kind,
                purpose=slot.purpose,
                prompt=slot.brief,
                builds_on=slot.builds_on,
                asset=slot.asset,
                form=slot.form[:80],
                history=earlier.get(slot.slot_id, [])[-MAX_EARLIER_VERSIONS:],
            )
            for i, slot in enumerate(slots)
        ]
        session.add_all(rows)
        session.commit()
        return [row.id for row in rows if row.id is not None]
