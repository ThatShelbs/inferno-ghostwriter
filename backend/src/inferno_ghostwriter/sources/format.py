"""The ``<source_material>`` block the plan, draft and editor prompts carry (same convention as the author's interview)."""

from __future__ import annotations

from typing import Any

from inferno_ghostwriter.sources.schemas import SourceDigest

ROLE_RULES = {
    "mine": 'The author made this. Write about it in the first person ("I built", "my"), as its builder.',
    "about": (
        'The author did not make this. Write about it as something they studied or used, and attribute it to its makers (never "I built").'
    ),
    "react": "The author is reacting to this. Quote or describe the part they are responding to, then give their take.",
    "auto": "Decide from the brief whether the author made this, is explaining it, or is reacting to it, and write accordingly.",
}

INTRO = (
    "The author attached the material below because the post is about it. Treat it as ground truth: state facts about it "
    "accurately, use its real names, numbers and wording, and never invent features, behavior, quotes or results it does not "
    "show. Where the post shows code from it, copy the code exactly. Name and link the source where a reader would want to "
    "follow up. Still write everything around it (the story, the stakes, the humor, the opinions) the way the author would."
)


def ready(sources: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    return [s for s in sources or [] if s.get("status") == "ready" and (s.get("digest") or s.get("verbatim"))]


def _digest_text(digest: dict[str, Any]) -> str:
    d = SourceDigest.model_validate(digest)
    lines = [f"What it is: {d.what_it_is}"]
    if d.how_it_works:
        lines.append(f"How it works: {d.how_it_works}")
    if d.key_points:
        lines.append("Key points:\n" + "\n".join(f"- {p}" for p in d.key_points))
    for snippet in d.code_snippets:
        lines.append(f"Code from {snippet.file} ({snippet.why}):\n```\n{snippet.code}\n```")
    if d.quotes:
        lines.append("Lines worth quoting (exact):\n" + "\n".join(f'- "{q}"' for q in d.quotes))
    if d.caveats:
        lines.append("Limits and gaps:\n" + "\n".join(f"- {c}" for c in d.caveats))
    if d.angles:
        lines.append("Possible angles:\n" + "\n".join(f"- {a}" for a in d.angles))
    return "\n".join(lines)


def format_source_material(sources: list[dict[str, Any]] | None) -> str:
    """The sources that were read, for the plan and draft prompts; empty when there are none."""
    items = ready(sources)
    if not items:
        return ""
    blocks = []
    for source in items:
        role = str(source.get("role") or "auto")
        head = f'<source kind="{source.get("kind", "")}" name="{source.get("label", "")}"'
        if source.get("kind") in ("github", "web"):
            head += f' link="{source.get("ref", "")}"'
        head += ">"
        note = f"The author says: {source['note']}\n" if source.get("note") else ""
        body = _digest_text(source["digest"]) if source.get("digest") else str(source.get("verbatim", ""))
        blocks.append(f"{head}\n{ROLE_RULES.get(role, ROLE_RULES['auto'])}\n{note}{body}\n</source>")
    return "\n<source_material>\n" + INTRO + "\n\n" + "\n\n".join(blocks) + "\n</source_material>\n"


def source_material_check(sources: list[dict[str, Any]] | None) -> str:
    """The editor's version: the same material, with what to check it against."""
    block = format_source_material(sources)
    if not block:
        return ""
    return (
        "\nThe post is about the source material below. Check every claim the draft makes about it against the material: flag "
        "anything invented, wrong, exaggerated or contradicted, any code that was changed or does not appear in the material, "
        "and any important thing from the material the post leaves out. Facts about the source must be right; the author's "
        "stories and opinions around it are theirs to invent.\n" + block
    )
