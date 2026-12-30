"""Text version history: the post as it was before each tweak, rewrite, edit or restore (see ``undo`` for going back)."""

from __future__ import annotations

from typing import Any, Literal

from inferno_ghostwriter.db import Project, utcnow
from inferno_ghostwriter.images import PLACEHOLDER_RE

RevisionKind = Literal["tweak", "rewrite", "section", "edit", "title", "restore", "reference", "image", "sync", "generate", "humanize"]
MAX_REVISIONS = 30


def revision_entry(project: Project, label: str, kind: str) -> dict[str, Any]:
    """The post's current text as one step of its history."""
    return {
        "markdown": project.markdown,
        "title": project.title,
        "subtitle": project.subtitle,
        "label": " ".join(label.split())[:160],
        "kind": kind,
        "created_at": utcnow().isoformat(),
    }


def push_revision(project: Project, label: str, kind: RevisionKind) -> None:
    """Remember the project's current text (newest first) before changing it. The caller saves the project.

    A new change ends the redo line: what was undone before it can no longer be made again."""
    if not project.markdown:
        return
    # Reassign (not mutate) so SQLAlchemy notices the JSON change.
    project.revisions = [revision_entry(project, label, kind), *(project.revisions or [])][:MAX_REVISIONS]
    project.undone = []


def word_count(markdown: str) -> int:
    return len(PLACEHOLDER_RE.sub("", markdown).split())
