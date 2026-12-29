"""Switch one chart between its two honest kinds: real data (a code example runs on a real dataset) and illustrative data.

*Illustrative -> real*: Claude writes a short runnable example on a real public dataset, code puts it (with a one-line
lead-in) directly above the image's placeholder, the slot becomes ``hands_on_viz`` and the picture is made by running it.
*Real -> illustrative*: the slot becomes a plain ``chart`` drawn from made-up values that show the idea, and the code block
above it goes with its one-line lead-in (it no longer makes the picture). Either way the sentences that described the old
chart are then matched to the new one (``follow_image_change``). The whole switch is one undo point in the post's text
history: restoring it also brings back the chart's previous picture and kind (``undo_switch``).
"""

from __future__ import annotations

import asyncio
import re
from typing import Any, Literal

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from inferno_ghostwriter.codecheck import problems
from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.db import Persona, Project, ProjectImage
from inferno_ghostwriter.images import ImageService
from inferno_ghostwriter.images.codeblocks import code_before, parse_blocks
from inferno_ghostwriter.jobs import JobContext
from inferno_ghostwriter.llm import LLM, SystemBlock
from inferno_ghostwriter.prompts import render
from inferno_ghostwriter.voice import current_voice_profile
from inferno_ghostwriter.writer.image_text import (
    describe_image,
    failed_sync_result,
    follow_image_change,
    save_text_change,
    snapshot,
)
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


# The last sentence of a paragraph that introduces the code below it ("Here is the code that draws it.").
_INTRODUCES = re.compile(
    r"\b(?:here(?:'|’)?s|here (?:is|are)|below|the (?:code|script|example|snippet)|this (?:code|script|example|snippet)|"
    r"dataset|let(?:'|’)?s (?:plot|draw|chart|load)|try it)\b",
    re.I,
)
_SENTENCES = re.compile(r"(?<=[.!?:])\s+")


def without_example(markdown: str, slot_id: str) -> str:
    """The post without the code block right above the image and the sentence that introduces it (the whole paragraph
    when that is all it is). Prose that does more than introduce the code stays; the text sync fixes the rest."""
    lines = markdown.split("\n")
    blocks = parse_blocks(lines)
    tag = f"{{{{image:{slot_id}}}}}"
    at = next((i for i, b in enumerate(blocks) if b.kind == "image" and b.text.strip() == tag), None)
    if at is None or at == 0 or blocks[at - 1].kind != "code":
        return markdown
    code = blocks[at - 1]
    drop = set(range(code.start, code.end + 1))
    replace: dict[int, str] = {}
    lead = blocks[at - 2] if at >= 2 and blocks[at - 2].kind == "prose" else None
    if lead is not None:
        sentences = [x for x in _SENTENCES.split(lead.text.strip()) if x]
        last = sentences[-1] if sentences else ""
        if last and (last.rstrip(" *_").endswith(":") or _INTRODUCES.search(last)):
            if len(sentences) == 1:
                drop |= set(range(lead.start, lead.end + 1))
            else:
                drop |= set(range(lead.start + 1, lead.end + 1))
                replace[lead.start] = " ".join(sentences[:-1])
    kept = [replace.get(i, line) for i, line in enumerate(lines) if i not in drop or i in replace]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(kept))


def undo_switch(session: Session, project: Project, entry: dict[str, Any]) -> None:
    """Restoring the text from before a chart switch: the chart's slot kind and its picture go back too."""
    switched = entry.get("switched_image")
    if not isinstance(switched, dict):
        return
    slot_id, kind = str(switched.get("slot_id", "")), str(switched.get("kind", ""))
    if not slot_id or kind not in ("chart", "hands_on_viz"):
        return
    project.plan = _set_slot_kind(project.plan, slot_id, kind)
    image = session.get(ProjectImage, switched.get("image_id"))
    if image is None or image.project_id != project.id:
        return
    version = switched.get("version")
    entry_fields = image.history[version] if isinstance(version, int) and 0 <= version < len(image.history) else None
    if entry_fields is not None:
        from inferno_ghostwriter.images.service import HISTORY_FIELDS

        for key in HISTORY_FIELDS:
            if key in entry_fields:
                setattr(image, key, entry_fields[key])
        image.status, image.error = "ready", None
    image.kind = kind
    image.edits, image.ideas, image.finalists, image.remix = [], {}, [], {}
    session.add(image)


def _take_back_switch(engine: Engine, images: ImageService, project_id: int, label: str) -> None:
    from inferno_ghostwriter.writer.undo import go_back  # it imports this module

    with Session(engine) as session:
        project = session.get(Project, project_id)
        if project is None or not project.revisions or project.revisions[0].get("label") != label:
            return
        entry, *rest = project.revisions
        go_back(session, images.storage, project, entry)
        project.revisions = rest
        session.commit()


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
    summaries = [str(r.get("text_summary") or "") for r in results if r.get("text_summary")]
    return {
        **results[0],
        "image_ids": [r["image_id"] for r in results],
        "results": results,
        "errors": errors,
        "text_edits": sum(int(r.get("text_edits") or 0) for r in results),
        "text_summary": " ".join(summaries),
        # Each switched chart is one text version, newest first: restoring the oldest of them undoes them all.
        "undo_revisions": len(results),
    }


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
    before = snapshot(image)
    switched = {
        "image_id": image_id,
        "slot_id": slot_id,
        "kind": image.kind,
        "version": len(image.history) - 1 if image.file_name and image.history else None,
    }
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
        final = without_example(markdown, slot_id)
        summary = "The chart now uses made-up values that show the idea" + (
            ", and the code that drew it is out of the post." if final != markdown else "."
        )
        kind = "chart"
        label = f"Before making {slot_id} illustrative"

    def store(session: Session, row: Project) -> None:
        row.plan = _set_slot_kind(row.plan, slot_id, kind)
        stored = session.get(ProjectImage, image_id)
        if stored is not None:
            stored.kind = kind
            # What belonged to the old way of drawing it must not leak into the new one.
            stored.edits, stored.ideas, stored.finalists, stored.remix = [], {}, [], {}
            stored.data_origin = "real" if kind == "hands_on_viz" else "illustrative"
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
        extra={"switched_image": switched},
    )
    await ctx.progress(0.55, "Running the code on the dataset" if mode == "real" else "Drawing the chart")
    try:
        drawn = await images.create(
            image_id,
            persona=persona,
            title=project.title,
            markdown=final,
            voice_profile=voice_profile.markdown,
            brand_kit=project.brand_kit,
            usage=ctx.add_usage,
            # The text already changed for the other kind of chart: a failure must not leave the old picture looking right.
            keep_on_failure=False,
        )
    except asyncio.CancelledError:
        # Stopped half way: the text and the chart's kind go back, so the chart on show is the one the post describes.
        _take_back_switch(engine, images, project_id, label)
        raise
    await ctx.emit("image_ready", {"image_id": image_id})
    synced: dict[str, Any] = {"text_edits": 0, "text_summary": ""}
    if drawn.status != "error":
        await ctx.progress(0.85, "Updating the text around the chart")
        try:
            # Folded into the switch's own undo point, so one Undo brings back the text, the picture and the kind.
            synced = await follow_image_change(
                engine=engine,
                llm=llm,
                settings=settings,
                project_id=project_id,
                before=before,
                after=drawn,
                usage=ctx.add_usage,
                push=False,
            )
        except Exception as exc:  # noqa: BLE001 - the chart is switched; a failed text check must not undo that
            synced = failed_sync_result(exc)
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
        # The switch is the newest text version: restoring it is the Undo (picture, kind and text together).
        "undo": "revision",
        **synced,
    }
