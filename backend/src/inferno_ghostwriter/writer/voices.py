"""Who a post may quote: a wide, topic-matched bench of voices that rotates from post to post.

Left alone, the reference planner reaches for the same two or three famous quotes in every post. Code (no model call)
deals each post a bench of candidate people from ``voices.json``, weighted by the post's topic, mixed across roles
(researchers, practitioners, executives, authors, educators), with the author's favourites always in and the
people they blocked, or quoted in their last few posts, left out. The bench is only a lead for the web search:
every quote is still verified word for word by ``references.check_edit``.

``voices.json`` is the only place a quotable person is named in code; prompts get names from it, from the author's
own lists, or from research.
"""

from __future__ import annotations

import json
import math
import random
import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from functools import cache
from importlib import resources

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from inferno_ghostwriter.db import Project, ProjectReference
from inferno_ghostwriter.writer.dials import TOPICS, classify_topic

TOPIC_CODES: dict[str, str] = {
    "ds": "Data Science",
    "py": "Python Programming",
    "viz": "Data Visualization",
    "ml": "Machine Learning",
    "causal": "Causality, Experimentation & Causal Inference",
    "lead": "Leading Analytics & Data Science Teams",
    "enterprise": "Advanced Analytics at Large Companies",
    "ai": "AI, LLMs & Agents",
    "platforms": "AI/ML Platforms (AWS, Snowflake)",
    "agentic": "Building with Agentic Coding Tools",
}
ROLES = ("researcher", "practitioner", "executive", "author", "educator")
VOICE_KINDS = ("quote", "social_post")

MAX_NAMES = 40
BENCH_SIZE = 10
# People quoted in this many of the persona's latest posts are left out; older ones (up to RECENT_POSTS) count less.
SKIP_POSTS = 3
RECENT_POSTS = 10
OVERUSED_WEIGHT = 0.12
RECENT_WEIGHT = 0.3
OFF_TOPIC_WEIGHT = 0.08
SECOND_TOPIC_WEIGHT = 0.5


@dataclass(frozen=True)
class Voice:
    name: str
    topics: tuple[str, ...]
    role: str
    platforms: tuple[str, ...] = ()
    overused: bool = False


@dataclass
class VoiceContext:
    """What steers who gets quoted in one post (or one redraw)."""

    favorites: list[str] = field(default_factory=list)
    blocked: list[str] = field(default_factory=list)
    # Speakers in the persona's other posts, newest post first.
    recent: list[list[str]] = field(default_factory=list)
    # The author's note for this post ("practitioners, not academics").
    note: str = ""
    seed: int = 0


@cache
def catalog() -> tuple[Voice, ...]:
    text = resources.files(__package__).joinpath("voices.json").read_text(encoding="utf-8")
    rows = json.loads(text)["voices"]
    return tuple(
        Voice(
            name=row["name"],
            topics=tuple(TOPIC_CODES[t] for t in row["topics"]),
            role=row["role"],
            platforms=tuple(row.get("platforms", ())),
            overused=bool(row.get("overused", False)),
        )
        for row in rows
    )


def clean_names(names: Iterable[str]) -> list[str]:
    """Trimmed, de-duplicated (ignoring case) names, at most ``MAX_NAMES``."""
    seen: dict[str, str] = {}
    for name in names:
        name = " ".join(str(name).split())[:80]
        if name and name.lower() not in seen:
            seen[name.lower()] = name
    return list(seen.values())[:MAX_NAMES]


def _tokens(name: str) -> list[str]:
    name = re.sub(r"\([^)]*\)|@\w+", " ", name.lower())
    return re.findall(r"[^\W\d_]+", name)


def same_person(a: str, b: str) -> bool:
    """Loose match for names written differently ("George E. P. Box" and "George Box"; "Karpathy (@karpathy)")."""
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return False
    if ta == tb:
        return True
    if len(ta) == 1 or len(tb) == 1:
        return ta[-1] == tb[-1]
    return ta[0] == tb[0] and ta[-1] == tb[-1]


def mentions(name: str, names: Iterable[str]) -> bool:
    return any(same_person(name, other) for other in names)


def _topic_weight(voice: Voice, topic: str, second: str) -> float:
    if topic in voice.topics:
        return 1.0
    if second and second in voice.topics:
        return SECOND_TOPIC_WEIGHT
    return OFF_TOPIC_WEIGHT


def bench(
    *,
    topic: str,
    text: str = "",
    kind: str = "quote",
    context: VoiceContext | None = None,
    size: int = BENCH_SIZE,
    exclude: Sequence[str] = (),
) -> list[str]:
    """A seeded, weighted pick of people who could be quoted for this post.

    Favourites come first (never blocked ones); blocked people, anyone in ``exclude`` and people quoted in the persona's
    last ``SKIP_POSTS`` posts are left out; older recent speakers and ``overused`` voices count less. No role takes more
    than a third of the bench, so researchers, practitioners, executives, authors and educators all get a turn.
    """
    context = context or VoiceContext()
    rng = random.Random(f"{context.seed}:{kind}:{topic}")
    blocked = [*context.blocked, *exclude]
    skip = [name for post in context.recent[:SKIP_POSTS] for name in post]
    older = [name for post in context.recent[SKIP_POSTS:RECENT_POSTS] for name in post]
    second = classify_topic(text) if text else ""
    if second == topic or second not in TOPICS:
        second = ""

    out: list[str] = []
    for name in context.favorites:
        if len(out) >= max(1, size // 2):
            break
        if not mentions(name, blocked) and not mentions(name, out):
            out.append(name)

    keyed: list[tuple[float, Voice]] = []
    for voice in catalog():
        if kind == "social_post" and not voice.platforms:
            continue
        if mentions(voice.name, blocked) or mentions(voice.name, skip) or mentions(voice.name, out):
            continue
        weight = _topic_weight(voice, topic, second)
        if voice.overused:
            weight *= OVERUSED_WEIGHT
        if mentions(voice.name, older):
            weight *= RECENT_WEIGHT
        # Weighted sampling without replacement (Efraimidis-Spirakis): sort by u ** (1 / w).
        keyed.append((rng.random() ** (1 / weight), voice))
    keyed.sort(key=lambda pair: pair[0], reverse=True)

    cap = max(2, math.ceil(size / 3))
    roles: Counter[str] = Counter()
    spare: list[Voice] = []
    for _, voice in keyed:
        if len(out) >= size:
            break
        if roles[voice.role] >= cap:
            spare.append(voice)
            continue
        roles[voice.role] += 1
        out.append(voice.name)
    for voice in spare:
        if len(out) >= size:
            break
        out.append(voice.name)
    return out


def _handles(name: str) -> str:
    voice = next((v for v in catalog() if same_person(v.name, name)), None)
    return f" ({', '.join(voice.platforms)})" if voice and voice.platforms else ""


def avoid_list(context: VoiceContext, extra: Sequence[str] = ()) -> list[str]:
    """Blocked people, the speakers of the persona's latest posts, and ``extra`` (e.g. this reference's last speakers)."""
    recent = [n for post in context.recent[:SKIP_POSTS] for n in post if not mentions(n, context.favorites)]
    return clean_names([*context.blocked, *recent, *extra])


def plan_block(*, topic: str, text: str, kinds: Sequence[str], context: VoiceContext) -> str:
    """The plan prompt's block of candidate voices, people to avoid and the author's note."""
    lines: list[str] = []
    if "quote" in kinds:
        lines.append("Candidate voices for quotes: " + "; ".join(bench(topic=topic, text=text, kind="quote", context=context)) + ".")
    if "social_post" in kinds:
        names = bench(topic=topic, text=text, kind="social_post", context=context)
        lines.append("Candidate voices for social posts: " + "; ".join(f"{n}{_handles(n)}" for n in names) + ".")
    if not lines:
        return ""
    lines.append(
        "These are leads, not requirements: pick whoever has said something sharp about this exact point, and anyone else "
        "who fits is welcome. Quote a different person in every quote and social post, and prefer an apt, less-quoted "
        "voice over the most famous line on the topic."
    )
    if context.favorites:
        lines.append("The author likes quoting: " + "; ".join(context.favorites) + ".")
    avoid = avoid_list(context)
    if avoid:
        lines.append("Do not quote: " + "; ".join(avoid) + ".")
    if context.note:
        lines.append(f"The author's note on who to quote: {context.note}")
    return "\nWho to quote:\n" + "\n".join(f"- {line}" for line in lines) + "\n"


def recent_speakers(engine: Engine, persona_id: int, *, exclude_project: int | None = None, posts: int = RECENT_POSTS) -> list[list[str]]:
    """Who the persona's latest posts quoted (quotes and social posts), newest post first."""
    with Session(engine) as session:
        projects = list(
            session.exec(
                select(Project.id)
                .where(Project.persona_id == persona_id, Project.id != (exclude_project or -1))
                .order_by(col(Project.created_at).desc())
                .limit(posts * 2)
            )
        )
        if not projects:
            return []
        rows = list(
            session.exec(
                select(ProjectReference.project_id, ProjectReference.speaker).where(
                    col(ProjectReference.project_id).in_(projects),
                    col(ProjectReference.kind).in_(VOICE_KINDS),
                    ProjectReference.status == "ready",
                    ProjectReference.speaker != "",
                )
            )
        )
    by_project: dict[int, list[str]] = {}
    for project_id, speaker in rows:
        by_project.setdefault(project_id, []).append(speaker)
    return [by_project[p] for p in projects if p in by_project][:posts]


def context_for(engine: Engine, persona: object, project_id: int | None, *, note: str = "", seed: int | None = None) -> VoiceContext:
    """The voice context for one of the persona's posts: their lists, their recent speakers, a fresh seed."""
    persona_id = getattr(persona, "id", None)
    return VoiceContext(
        favorites=clean_names(getattr(persona, "favorite_voices", None) or []),
        blocked=clean_names(getattr(persona, "blocked_voices", None) or []),
        recent=recent_speakers(engine, persona_id, exclude_project=project_id) if persona_id is not None else [],
        note=" ".join(note.split())[:300],
        seed=random.randrange(1 << 30) if seed is None else seed,
    )


def suggestions(topic: str = "", *, query: str = "", limit: int = 300) -> list[Voice]:
    """Catalog people for a picker: topic matches first, then everyone, filtered by ``query``."""
    q = query.strip().lower()
    voices = [v for v in catalog() if not q or q in v.name.lower()]
    voices.sort(key=lambda v: (topic not in v.topics, v.overused, v.name))
    return voices[:limit]
