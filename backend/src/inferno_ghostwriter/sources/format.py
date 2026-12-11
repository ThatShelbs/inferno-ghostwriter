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


def _size(n: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024  # type: ignore[assignment]
    return ""


DATA_KINDS = {
    "package_loader": "a dataset that ships with a Python package",
    "synthetic": "synthetic data made in code",
    "flat_file": "a file in the repository",
    "download": "downloaded from the web when the code runs",
}


def format_datasets(datasets: list[dict[str, Any]] | None) -> str:
    """Where the post's data comes from, as code found it (so the writer can say so honestly)."""
    if not datasets:
        return ""
    lines = ["Where the data comes from (found in the code; say so plainly where the post uses it):"]
    for d in datasets:
        line = f"- {d.get('name')}: {DATA_KINDS.get(str(d.get('kind')), d.get('kind'))}"
        if d.get("detail") and d.get("detail") != d.get("name"):
            line += f", `{d['detail']}`"
        facts = []
        if d.get("size_bytes"):
            facts.append(_size(int(d["size_bytes"])))
        if d.get("rows") is not None:
            facts.append(f"{d['rows']:,} rows")
        if d.get("columns"):
            facts.append("columns: " + ", ".join(d["columns"][:20]))
        if facts:
            line += f" ({'; '.join(facts)})"
        if d.get("notebooks"):
            line += "; used in " + ", ".join(d["notebooks"][:4])
        lines.append(line)
    return "\n".join(lines)


def format_history(history: dict[str, Any] | None) -> str:
    if not history or not history.get("commits"):
        return ""
    span = f"{history['commits']} commits from {history.get('first')} to {history.get('last')}"
    lines = [f"History: {span}. Telling commit messages, oldest first:"]
    lines += [f"- {s}" for s in history.get("subjects") or []]
    return "\n".join(lines)


def _repo_text(source: dict[str, Any]) -> str:
    """What a source made from a repository adds: how to write about it, its facts, comparison, data and history."""
    from inferno_ghostwriter.repos.facts import format_comparison, format_facts  # repos imports this package
    from inferno_ghostwriter.repos.styles import style_of

    style = style_of(source.get("style"))
    if style is None:
        return ""
    repo = source.get("repo") or {}
    parts = [
        f"How to write about it: {style.writer_guide}",
        format_facts(repo.get("facts")),
        format_comparison(repo.get("comparison")),
        format_datasets(source.get("datasets")),
        format_history(source.get("history")),
    ]
    return "\n".join(p for p in parts if p) + "\n"


def repo_figures(sources: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """Every figure the post's repo sources offer, once each (see ``repos.reader.menu_entry``)."""
    seen: dict[str, dict[str, Any]] = {}
    for source in ready(sources):
        for entry in source.get("figure_menu") or []:
            if entry.get("id") and entry["id"] not in seen:
                seen[entry["id"]] = {**entry, "source": source.get("label", ""), "snapshot": source.get("snapshot", "")}
    return list(seen.values())


def format_figure_menu(figures: list[dict[str, Any]]) -> str:
    """The planner's menu of figures it may place as they are (``ImageSlot.asset``); empty when there are none."""
    if not figures:
        return ""
    lines = [
        "",
        "Figures from the repository (already made: a slot that sets `asset` to one of these ids shows that picture as "
        "it is, nothing is drawn). Use them for in-body slots where one shows what that section teaches, each at most "
        "once, never for the hero or the meme; give the slot the kind it is (chart for a plot, screenshot for a screen, "
        "diagram or illustration otherwise) and a brief that says what it shows. Plan drawn images only for what no "
        "figure shows.",
    ]
    for f in figures:
        where = f"from {f['notebook']}" if f.get("notebook") else "in the repository"
        about = f.get("alt") or f.get("context") or ""
        line = f"- `{f['id']}` ({f.get('kind', 'chart')}, {where})" + (f": {about}" if about else "")
        code = str(f.get("code") or "").strip().splitlines()
        if code:
            line += f"; drawn by code starting `{code[0][:100]}`"
        lines.append(line)
    return "\n".join(lines) + "\n"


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
        blocks.append(f"{head}\n{ROLE_RULES.get(role, ROLE_RULES['auto'])}\n{note}{_repo_text(source)}{body}\n</source>")
    return "\n<source_material>\n" + INTRO + "\n\n" + "\n\n".join(blocks) + "\n</source_material>\n"


def source_material_check(sources: list[dict[str, Any]] | None) -> str:
    """The editor's version: the same material, with what to check it against."""
    block = format_source_material(sources)
    if not block:
        return ""
    from inferno_ghostwriter.repos.styles import style_of  # repos imports this package

    guides = {g for s in ready(sources) if (style := style_of(s.get("style"))) and (g := style.critique_guide)}
    extra = "".join(f"{g} " for g in sorted(guides))
    return (
        "\nThe post is about the source material below. Check every claim the draft makes about it against the material: flag "
        "anything invented, wrong, exaggerated or contradicted, any code that was changed or does not appear in the material, "
        "and any important thing from the material the post leaves out. Facts about the source must be right; the author's "
        "stories and opinions around it are theirs to invent. " + extra + "\n" + block
    )
