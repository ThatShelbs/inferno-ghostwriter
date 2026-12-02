"""Switch one chart between its two honest kinds: real data (a code example runs on a real dataset) and illustrative data.

*Illustrative -> real*: Claude writes a short runnable example on a real public dataset, code puts it (with a one-line
lead-in) directly above the image's placeholder, the slot becomes ``hands_on_viz`` and the picture is made by running it.
*Real -> illustrative*: the slot becomes a plain ``chart`` drawn from made-up values that show the idea; the code block
stays in the post (the author decides about it). Both are one undo point in the post's text history, and the image keeps
its own versions.
"""

from __future__ import annotations

import re
from typing import Any, Literal

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from inferno_ghostwriter.codecheck import problems
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.db import Persona, Project, ProjectImage
from inferno_ghostwriter.images import ImageService
from inferno_ghostwriter.images.codeblocks import code_before
from inferno_ghostwriter.jobs import JobContext
from inferno_ghostwriter.llm import LLM, SystemBlock
from inferno_ghostwriter.prompts import render
from inferno_ghostwriter.voice import current_voice_profile
from inferno_ghostwriter.writer.image_text import describe_image, save_text_change
from inferno_ghostwriter.writer.pipeline import WriterError, writer_system
from inferno_ghostwriter.writer.schemas import ExampleCode

Mode = Literal["real", "illustrative"]
CONTEXT_CHARS = 1800
NEEDS_CODE_SETTING = "Real-dataset charts are drawn by running example code. Turn on “Run example code” in Settings first."


def _set_slot_kind(plan: dict[str, Any] | None, slot_id: str, kind: str) -> dict[str, Any]:
    """The plan with one slot's kind changed (a plan with no slots is returned as it is)."""
    plan = dict(plan or {})
    slots = plan.get("image_slots")
    if isinstance(slots, list):
        plan["image_slots"] = [{**s, "kind": kind} if isinstance(s, dict) and s.get("slot_id") == slot_id else s for s in slots]
    return plan


def _context_around(markdown: str, slot_id: str) -> str:
    """The text just before the image (what the example has to match), trimmed to a readable size."""
    at = markdown.find(f"{{{{image:{slot_id}}}}}")
    before = markdown[:at] if at >= 0 else markdown
    return before[-CONTEXT_CHARS:].strip()


def with_example(markdown: str, slot_id: str, lead_in: str, code: str) -> str:
    """Put the lead-in and the fenced code on the lines right above the image's placeholder."""
    tag = f"{{{{image:{slot_id}}}}}"
    lines = markdown.split("\n")
    index = next((i for i, line in enumerate(lines) if line.strip() == tag), None)
    if index is None:
        raise WriterError("The image's placeholder is no longer in the post.")
    block = [lead_in.strip(), "", "```python", code.strip("\n"), "```", "", tag]
    lines[index : index + 1] = block
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


async def _write_example(
    *, llm: LLM, settings: Settings, system: list[SystemBlock], image: ProjectImage, markdown: str, instruction: str, ctx: JobContext
) -> ExampleCode:
    prompt = render(
        "handson_convert",
        purpose=image.purpose or image.prompt or "a chart that makes the point of this section",
        brief=image.prompt or image.purpose or "the idea the text is making",
        context=_context_around(markdown, image.slot_id),
        libraries="",
        instruction=instruction.strip() or "(none)",
    )
    for attempt in range(2):
        made = await llm.structured(
            task="hands-on example",
            system=system,
            prompt=prompt,
            schema=ExampleCode,
            effort=settings.effort_images,
            max_tokens=16000,
            usage=ctx.add_usage,
        )
        code = "\n".join(line for line in made.code.splitlines() if not line.strip().startswith("```")).strip("\n")
        found = problems(code)
        if code.strip() and not found:
            return made.model_copy(update={"code": code})
        prompt += "\n\nThe last script was refused: " + ("; ".join(found) or "it was empty") + ". Write a different one that avoids this."
        if attempt:
            raise WriterError("Could not write a safe example for this chart: " + ("; ".join(found) or "no code came back."))
    raise WriterError("Could not write an example for this chart.")  # pragma: no cover


async def switch_charts(
    *,
    engine: Engine,
    llm: LLM,
    settings: Settings,
    images: ImageService,
    project_id: int,
    image_ids: list[int],
    mode: Mode,
    instruction: str = "",
    ctx: JobContext,
) -> dict[str, Any]:
    """Switch the given charts (every chart of the post when none are named) to ``mode``; charts already there are left alone."""
    with Session(engine) as session:
        rows = list(
            session.exec(select(ProjectImage).where(col(ProjectImage.project_id) == project_id).order_by(col(ProjectImage.position)))
        )
    from_kind = "chart" if mode == "real" else "hands_on_viz"
    targets = [r for r in rows if r.kind == from_kind and r.id is not None and (not image_ids or r.id in image_ids)]
    if mode == "real" and targets and not images.handson.can_run():
        raise WriterError(NEEDS_CODE_SETTING)
    if not targets:
        raise WriterError("Every chart here already uses " + ("real data." if mode == "real" else "illustrative data."))
    results: list[dict[str, Any]] = []
    errors: list[str] = []
    for done, row in enumerate(targets):
        assert row.id is not None
        try:
            results.append(
                await switch_chart_data(
                    engine=engine,
                    llm=llm,
                    settings=settings,
                    images=images,
                    project_id=project_id,
                    image_id=row.id,
                    mode=mode,
                    instruction=instruction,
                    ctx=ctx,
                )
            )
        except WriterError as exc:
            if len(targets) == 1:
                raise
            errors.append(f"{row.slot_id}: {exc}")
        await ctx.progress((done + 1) / len(targets), f"Switched {done + 1} of {len(targets)} charts")
    if not results:
        raise WriterError(errors[0] if errors else "No chart could be switched.")
    return {**results[0], "image_ids": [r["image_id"] for r in results], "results": results, "errors": errors}


async def switch_chart_data(
    *,
    engine: Engine,
    llm: LLM,
    settings: Settings,
    images: ImageService,
    project_id: int,
    image_id: int,
    mode: Mode,
    instruction: str = "",
    ctx: JobContext,
) -> dict[str, Any]:
    """Turn the chart ``image_id`` into a real-data (hands-on) or an illustrative chart and draw it."""
    with Session(engine, expire_on_commit=False) as session:
        project = session.get(Project, project_id)
        image = session.get(ProjectImage, image_id)
        if project is None or image is None or image.project_id != project_id:
            raise WriterError("That image is no longer part of this post.")
        persona = session.get(Persona, project.persona_id)
        voice_profile = current_voice_profile(session, project.persona_id)
    if persona is None or voice_profile is None:
        raise WriterError("The post's persona or its voice profile no longer exists.")
    if not project.markdown:
        raise WriterError("Generate the post before changing its images.")
    if image.kind not in ("chart", "hands_on_viz") or image.slot_id in ("hero", "meme"):
        raise WriterError("Only charts can switch between real and illustrative data.")
    markdown = project.markdown
    slot_id = image.slot_id
    now_real = image.kind == "hands_on_viz"
    if (mode == "real") == now_real:
        raise WriterError("This chart already uses " + ("real data." if now_real else "illustrative data."))

    if mode == "real":
        if not images.handson.can_run():
            raise WriterError(NEEDS_CODE_SETTING)
        await ctx.progress(0.1, "Choosing a real dataset")
        final = markdown
        summary = "The example above the chart is already in the post."
        if code_before(markdown, slot_id) is None:
            system = writer_system(voice_profile.markdown, "", "", "")
            example = await _write_example(
                llm=llm, settings=settings, system=system, image=image, markdown=markdown, instruction=instruction, ctx=ctx
            )
            final = with_example(markdown, slot_id, example.lead_in, example.code)
            summary = example.summary.strip()
        kind = "hands_on_viz"
        label = f"Before drawing {slot_id} from a real dataset"
    else:
        await ctx.progress(0.1, "Switching to an illustrative chart")
        final, summary, kind = markdown, "The chart now uses made-up values that show the idea.", "chart"
        label = f"Before making {slot_id} illustrative"

    def store(session: Session, row: Project) -> None:
        row.plan = _set_slot_kind(row.plan, slot_id, kind)
        stored = session.get(ProjectImage, image_id)
        if stored is not None:
            stored.kind = kind
            # What belonged to the old way of drawing it must not leak into the new one.
            stored.edits, stored.ideas, stored.finalists, stored.remix = [], {}, [], {}
            if kind == "chart":
                stored.spec = ""
            session.add(stored)

    await ctx.progress(0.35, "Saving the post")
    await save_text_change(
        engine=engine,
        llm=llm,
        settings=settings,
        project_id=project_id,
        markdown=final,
        label=label,
        kind="image",
        usage=ctx.add_usage,
        also=store,
    )
    await ctx.progress(0.55, "Running the code on the dataset" if mode == "real" else "Drawing the chart")
    drawn = await images.create(
        image_id,
        persona=persona,
        title=project.title,
        markdown=final,
        voice_profile=voice_profile.markdown,
        brand_kit=project.brand_kit,
        usage=ctx.add_usage,
    )
    await ctx.emit("image_ready", {"image_id": image_id})
    await ctx.progress(1.0, "Chart switched")
    return {
        "project_id": project_id,
        "image_id": image_id,
        "slot_id": slot_id,
        "kind": kind,
        "mode": mode,
        "summary": summary,
        "image_error": drawn.error if drawn.status == "error" else None,
        "description": describe_image(drawn),
    }
