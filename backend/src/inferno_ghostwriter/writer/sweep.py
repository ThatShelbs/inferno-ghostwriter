"""Humanize all: every flagged passage of a finished post in one go, as one change the author can undo.

The whole job works on a copy. The post is checked with a longer twin test than usual, the passages the author's report
already shows are added to what that check finds, and ``writer.humanize`` runs a few rounds of checked edits. Only the
best-scoring version is saved, with one entry in the text history; when nothing beats the post as it is, it stays.
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, select

from inferno_ghostwriter.authenticity import author_profile
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.db import Persona, Project, Sample, utcnow
from inferno_ghostwriter.experiments.compose import broken_by
from inferno_ghostwriter.experiments.models import load as load_experiment
from inferno_ghostwriter.jobs import JobContext
from inferno_ghostwriter.llm import LLM
from inferno_ghostwriter.voice import current_voice_profile, format_exemplars, select_exemplars
from inferno_ghostwriter.voice.lessons import format_lessons
from inferno_ghostwriter.voice.playbook import format_playbook
from inferno_ghostwriter.writer.humanize import humanize
from inferno_ghostwriter.writer.pipeline import WriterError, measure, split_title, writer_system
from inferno_ghostwriter.writer.references import project_references
from inferno_ghostwriter.writer.revisions import push_revision
from inferno_ghostwriter.writer.tweak import finish_text

SWEEP_ROUNDS = 3
SWEEP_TARGETS = 24
SWEEP_TWIN_PAIRS = 8  # twice the usual sample, so the blind test covers more of the post
LABEL = "Humanize all"


def _count(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


async def humanize_sweep(*, engine: Engine, llm: LLM, settings: Settings, project_id: int, ctx: JobContext) -> dict[str, Any]:
    with Session(engine, expire_on_commit=False) as session:
        project = session.get(Project, project_id)
        if project is None:
            raise WriterError("Project not found.")
        persona = session.get(Persona, project.persona_id)
        voice_profile = current_voice_profile(session, project.persona_id)
        samples = list(session.exec(select(Sample).where(Sample.persona_id == project.persona_id)))
        quotes = [r.quote for r in project_references(session, project_id) if r.quote]
    if persona is None:
        raise WriterError("The project's persona no longer exists.")
    if voice_profile is None:
        raise WriterError("This persona has no voice profile yet.")
    if not project.markdown:
        raise WriterError("Generate the post before humanizing it.")

    experiment = load_experiment(project.experiment)

    def refuse(before: str, after: str) -> str:
        broken = broken_by(before, after, experiment) if experiment is not None else []
        return "it changed a prompt or code the experiment prints word for word" if broken else ""

    async def on_round(number: int, count: int) -> None:
        what = f"Rewriting {_count(count, 'passage')} next to your own writing"
        await ctx.progress(0.15 + 0.27 * number, what if number == 0 else f"Round {number + 1}: {what[0].lower()}{what[1:]}")

    await ctx.progress(0.03, "Checking the whole post against your own writing")
    result = await humanize(
        llm=llm,
        settings=settings.model_copy(update={"twin_pairs": max(settings.twin_pairs, SWEEP_TWIN_PAIRS)}),
        # Same system blocks as generation, so the voice profile and exemplars come from the prompt cache.
        system=writer_system(
            voice_profile.markdown,
            format_exemplars(select_exemplars(project.prompt, samples)),
            format_lessons(persona.edit_lessons),
            format_playbook(persona.playbook),
        ),
        markdown=project.markdown,
        voice_profile=voice_profile.markdown,
        profile=author_profile(samples, voice_profile.baseline_stylometrics),
        finish=lambda text: finish_text(text, project.plan),
        rounds=SWEEP_ROUNDS,
        limit=SWEEP_TARGETS,
        flagged=(project.authenticity or {}).get("flagged") or [],
        keep=quotes,
        refuse=refuse,
        usage=ctx.add_usage,
        on_round=on_round,
    )
    if result.error and not result.changes:
        raise WriterError(result.error)

    await ctx.progress(0.97, "Saving the version that reads most like you")
    with Session(engine) as session:
        row = session.get(Project, project_id)
        if row is None:
            raise WriterError("Project not found.")
        if row.markdown != project.markdown:
            raise WriterError("The post changed while it was being humanized, so your newer text was kept. Run Humanize all again.")
        if result.changes:
            push_revision(row, LABEL, "humanize")
            title, subtitle = split_title(result.markdown)
            row.markdown = result.markdown
            row.title, row.subtitle = title or row.title, subtitle or row.subtitle
            row.fidelity = measure(result.markdown, voice_profile.baseline_stylometrics)
            row.updated_at = utcnow()
        row.authenticity = result.report
        session.add(row)
        session.commit()
    await ctx.progress(1.0, "Done")
    return {
        "project_id": project_id,
        "score_before": result.before["score"],
        "score_after": result.report["score"],
        "changed": len(result.changes),
        "changes": result.changes,
        "left": result.left,
        "error": result.error,
    }
