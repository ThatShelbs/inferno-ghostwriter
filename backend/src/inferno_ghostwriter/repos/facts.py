"""What the files of a repository cannot say: who made it, how popular and active it is (GitHub's public API, no sign-in),
and how it compares with similar projects (a web search, then one structured call; only cited alternatives are kept).

Only the address the author gave is sent, with a generic client name. Tests and demo mode use ``NoGitHubFacts``.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, Protocol
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field

from inferno_ghostwriter.config import Settings
from inferno_ghostwriter.llm import LLM, SystemBlock
from inferno_ghostwriter.llm.base import LLMError, UsageSink
from inferno_ghostwriter.prompts import raw, render
from inferno_ghostwriter.sources.github import RepoRef

USER_AGENT = "inferno-ghostwriter-repo-reader"
API = "https://api.github.com"
FACTS_DAYS = 7


class Contributor(BaseModel):
    login: str
    contributions: int = 0


class Commit(BaseModel):
    date: str
    subject: str


class RepoFacts(BaseModel):
    full_name: str
    url: str
    description: str = ""
    homepage: str = ""
    owner: str = ""
    owner_type: str = ""
    owner_name: str = ""
    owner_company: str = ""
    stars: int = 0
    forks: int = 0
    open_issues: int = 0
    license: str = ""
    language: str = ""
    topics: list[str] = Field(default_factory=list)
    created_at: str = ""
    pushed_at: str = ""
    archived: bool = False
    contributors: list[Contributor] = Field(default_factory=list)
    commits: list[Commit] = Field(default_factory=list)


class GitHubFacts(Protocol):
    async def fetch(self, repo: RepoRef, *, commits: bool = False) -> RepoFacts | None: ...


class NoGitHubFacts:
    """Never goes online (tests, demo mode): invented, generic facts."""

    async def fetch(self, repo: RepoRef, *, commits: bool = False) -> RepoFacts | None:
        if "missing" in repo.name.lower():
            return None
        return RepoFacts(
            full_name=repo.label,
            url=f"https://github.com/{repo.label}",
            description="A hands-on mini course in three notebooks.",
            owner=repo.owner,
            owner_type="User",
            owner_name=repo.owner.replace("-", " ").title(),
            stars=128,
            forks=17,
            license="MIT",
            language="Jupyter Notebook",
            topics=["data-science", "tutorial"],
            created_at="2026-01-12",
            pushed_at="2026-11-30",
            contributors=[Contributor(login=repo.owner, contributions=42)],
            commits=[Commit(date="2026-01-12", subject="First notebook: a first look at the data")] if commits else [],
        )


def _day(value: Any) -> str:
    return str(value or "")[:10]


class HttpGitHubFacts:
    """GitHub's public REST API, unauthenticated (60 requests an hour per computer: a scan uses two to four)."""

    def __init__(self, *, base_url: str = API, timeout: float = 15.0, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    async def fetch(self, repo: RepoRef, *, commits: bool = False) -> RepoFacts | None:
        headers = {"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"}
        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport, headers=headers, follow_redirects=True) as client:
            try:
                answer = await client.get(f"{self.base_url}/repos/{repo.owner}/{repo.name}")
                if answer.status_code != 200:
                    return None
                data = answer.json()
                owner = data.get("owner") or {}
                facts = RepoFacts(
                    full_name=str(data.get("full_name") or repo.label),
                    url=str(data.get("html_url") or f"https://github.com/{repo.label}"),
                    description=str(data.get("description") or ""),
                    homepage=str(data.get("homepage") or ""),
                    owner=str(owner.get("login") or repo.owner),
                    owner_type=str(owner.get("type") or ""),
                    stars=int(data.get("stargazers_count") or 0),
                    forks=int(data.get("forks_count") or 0),
                    open_issues=int(data.get("open_issues_count") or 0),
                    license=str((data.get("license") or {}).get("spdx_id") or ""),
                    language=str(data.get("language") or ""),
                    topics=[str(t) for t in data.get("topics") or []][:12],
                    created_at=_day(data.get("created_at")),
                    pushed_at=_day(data.get("pushed_at")),
                    archived=bool(data.get("archived")),
                )
                who = await client.get(f"{self.base_url}/users/{facts.owner}")
                if who.status_code == 200:
                    person = who.json()
                    facts.owner_name = str(person.get("name") or "")
                    facts.owner_company = str(person.get("company") or "")
                people = await client.get(f"{self.base_url}/repos/{repo.owner}/{repo.name}/contributors", params={"per_page": 5})
                if people.status_code == 200 and isinstance(people.json(), list):
                    facts.contributors = [
                        Contributor(login=str(p.get("login") or ""), contributions=int(p.get("contributions") or 0))
                        for p in people.json()[:5]
                        if p.get("login")
                    ]
                if commits:
                    log = await client.get(f"{self.base_url}/repos/{repo.owner}/{repo.name}/commits", params={"per_page": 100})
                    if log.status_code == 200 and isinstance(log.json(), list):
                        facts.commits = [
                            Commit(
                                date=_day((c.get("commit") or {}).get("author", {}).get("date")),
                                subject=str((c.get("commit") or {}).get("message") or "").split("\n", 1)[0][:160],
                            )
                            for c in log.json()
                        ][::-1]
                return facts
            except (httpx.HTTPError, ValueError, TypeError):
                return None


def format_facts(facts: dict[str, Any] | None) -> str:
    """The facts as the writer reads them (only what is known)."""
    if not facts:
        return ""
    f = RepoFacts.model_validate(facts)
    maker = f.owner_name or f.owner
    if f.owner_name and f.owner_name != f.owner:
        maker += f" (@{f.owner})"
    if f.owner_company:
        maker += f", {f.owner_company}"
    lines = [f"Repository: {f.full_name} ({f.url})", f"Made by: {maker}" + (" (an organization)" if f.owner_type == "Organization" else "")]
    if f.description:
        lines.append(f"Description: {f.description}")
    lines.append(f"Stars: {f.stars:,}; forks: {f.forks:,}; open issues: {f.open_issues:,}")
    if f.license:
        lines.append(f"Licence: {f.license}")
    if f.created_at:
        lines.append(f"Created: {f.created_at}; last pushed: {f.pushed_at}" + ("; archived" if f.archived else ""))
    if f.topics:
        lines.append("Topics: " + ", ".join(f.topics))
    if f.homepage:
        lines.append(f"Homepage: {f.homepage}")
    if f.contributors:
        lines.append("Top contributors: " + ", ".join(f"@{c.login} ({c.contributions})" for c in f.contributors))
    if f.commits:
        step = max(1, len(f.commits) // 12)
        lines.append("Commit history (oldest first, a sample):\n" + "\n".join(f"- {c.date}: {c.subject}" for c in f.commits[::step][:12]))
    return "\n".join(lines)


# -- comparison ------------------------------------------------------------------------------------------------------------


class Alternative(BaseModel):
    name: str = Field(description="The similar project's name.")
    url: str = Field(description="Its link: one of the cited sources, copied exactly.")
    does_better: str = Field(description="What it does better than the repository, in one sentence.")
    does_worse: str = Field(description="Where the repository is the better choice, in one sentence.")


class RepoComparison(BaseModel):
    alternatives: list[Alternative] = Field(description="2-4 similar projects a reader might pick instead.")
    unique: str = Field(description="The one thing that makes the repository different from all of them, in one sentence.")


def _norm(url: str) -> str:
    parts = urlsplit(url.strip())
    return (parts.hostname or "").removeprefix("www.") + parts.path.rstrip("/").lower()


def checked(comparison: RepoComparison, cited: list[str], own_url: str) -> RepoComparison:
    """Only alternatives whose link is a search citation (and not the repository itself)."""
    allowed = {_norm(u) for u in cited}
    own = _norm(own_url)
    keep = [a for a in comparison.alternatives if _norm(a.url) in allowed and _norm(a.url) != own]
    return comparison.model_copy(update={"alternatives": keep[:4]})


async def compare_repo(
    *, llm: LLM, settings: Settings, label: str, url: str, about: str, usage: UsageSink | None = None
) -> RepoComparison | None:
    """Similar projects and how this one differs; None when nothing could be found or the search failed."""
    system = [SystemBlock(raw("repo_system"))]
    try:
        found = await llm.research(
            system=system,
            prompt=render("repo_research", label=label, url=url or "(a local project)", about=about or "(no description)"),
            effort=settings.effort_research,
            max_searches=6,
            usage=usage,
        )
        if not found.citations:
            return None
        cited = [c.url for c in found.citations]
        sources = "\n".join(f"- {c.title or c.url}: {c.url}" for c in found.citations[:20])
        result = await llm.structured(
            task="repo comparison",
            system=system,
            prompt=render("repo_compare", label=label, about=about or "(no description)", research=found.text, sources=sources),
            schema=RepoComparison,
            effort="low",
            max_tokens=4000,
            usage=usage,
        )
    except LLMError:
        return None
    result = checked(result, cited, url)
    return result if result.alternatives else None


def format_comparison(comparison: dict[str, Any] | None) -> str:
    if not comparison:
        return ""
    c = RepoComparison.model_validate(comparison)
    lines = ["Similar projects (from a web search; each link is a real source):"]
    lines += [
        f"- {a.name} ({a.url}): better at {a.does_better.rstrip('.')}; weaker where {a.does_worse.rstrip('.')}" for a in c.alternatives
    ]
    lines.append(f"What sets this repository apart: {c.unique}")
    return "\n".join(lines)


def stale(fetched_at: str, days: int = FACTS_DAYS) -> bool:
    try:
        then = datetime.fromisoformat(fetched_at)
    except (TypeError, ValueError):
        return True
    return (datetime.now(UTC) - then).days >= days


def github_ref(url: str) -> RepoRef | None:
    found = re.match(r"^https://github\.com/([A-Za-z0-9-]+)/([A-Za-z0-9._-]+?)(?:\.git)?(?:/|$)", url or "")
    return RepoRef(found.group(1), found.group(2)) if found else None
