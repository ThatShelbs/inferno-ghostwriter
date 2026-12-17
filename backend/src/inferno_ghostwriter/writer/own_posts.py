"""Links to the author's own earlier posts: the ``own_post`` reference kind.

The app knows where the author's posts live in two ways: writing samples they imported by URL (``Sample.source_name``
is the address) and the blog or profile pages they list on the persona page (``Persona.own_sites``). Known pages become
research with no web call; listed sites are searched, and only results that sit under one of those sites are kept,
so an own-post link can never point anywhere else. Without either, the kind is simply not offered.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from sqlalchemy import Engine
from sqlmodel import Session, select

from inferno_ghostwriter.db import Sample
from inferno_ghostwriter.ingest.similarity import rank_by_similarity
from inferno_ghostwriter.llm import Citation, ResearchResult

MAX_SITES = 10
MAX_PAGES = 40
# Pages shown to the planner, and offered to one slot's weave.
MENU_SIZE = 8
PER_SLOT = 3
EXCERPT_CHARS = 1200
_URL_RE = re.compile(r"^https?://[^\s/$.?#][^\s]*$", re.IGNORECASE)


@dataclass
class OwnLinks:
    """Where the author's posts live: listed sites (searched) and known pages (used as they are)."""

    sites: list[str] = field(default_factory=list)
    pages: list[Citation] = field(default_factory=list)

    def __bool__(self) -> bool:
        return bool(self.sites or self.pages)


def clean_sites(urls: Iterable[str]) -> list[str]:
    """The author's blog or profile addresses: http(s) only, no repeats, at most ten. Raises ValueError on a bad one."""
    out: list[str] = []
    for raw in urls:
        url = raw.strip()
        if not url:
            continue
        if not url.lower().startswith(("http://", "https://")):
            url = "https://" + url
        if not _URL_RE.match(url) or "." not in urlsplit(url).netloc:
            raise ValueError(f"{raw.strip()!r} is not a web address.")
        url = url.split("#", 1)[0].rstrip("/")
        if url.lower() not in (u.lower() for u in out):
            out.append(url)
    if len(out) > MAX_SITES:
        raise ValueError(f"List at most {MAX_SITES} sites.")
    return out


def _host_path(url: str) -> tuple[str, str]:
    parts = urlsplit(url.strip())
    return parts.netloc.lower().removeprefix("www."), parts.path.rstrip("/").lower()


def on_own_site(url: str, sites: Iterable[str]) -> bool:
    """The address sits under one of the author's sites: the same host and, when the site has a path, under that path."""
    host, path = _host_path(url)
    for site in sites:
        site_host, site_path = _host_path(site)
        if host == site_host and (not site_path or path == site_path or path.startswith(site_path + "/")):
            return True
    return False


def own_links(engine: Engine, persona: Any, *, query: str, exclude_title: str = "") -> OwnLinks:
    """The persona's listed sites and the own samples imported by URL, most related to ``query`` first."""
    sites = [s for s in (getattr(persona, "own_sites", None) or []) if isinstance(s, str) and s.strip()]
    persona_id = getattr(persona, "id", None)
    samples: list[Sample] = []
    if persona_id is not None:
        with Session(engine) as session:
            samples = list(session.exec(select(Sample).where(Sample.persona_id == persona_id, Sample.kind == "own")))
    return links_from(sites, samples, query=query, exclude_title=exclude_title)


def links_from(sites: list[str], samples: list[Sample], *, query: str, exclude_title: str = "") -> OwnLinks:
    skip = " ".join(exclude_title.lower().split())
    known = [
        s
        for s in samples
        if s.source_name.lower().startswith(("http://", "https://")) and (not skip or " ".join(s.title.lower().split()) != skip)
    ]
    if known and query.strip():
        order = [i for i, _ in rank_by_similarity(query, [s.title + "\n" + s.markdown for s in known])]
        known = [known[i] for i in order]
    pages: list[Citation] = []
    seen: set[str] = set()
    for sample in known[:MAX_PAGES]:
        url = sample.source_name.strip()
        if url.lower() in seen:
            continue
        seen.add(url.lower())
        pages.append(Citation(url=url, title=sample.title or url, cited_text=_excerpt(sample.markdown)))
    return OwnLinks(sites=list(sites), pages=pages)


def _excerpt(markdown: str) -> str:
    text = re.sub(r"\s+", " ", re.sub(r"[#>*_`]|!\[[^\]]*\]\([^)]*\)", " ", markdown)).strip()
    return text[:EXCERPT_CHARS]


def menu_block(own: OwnLinks | None) -> str:
    """The plan prompt's list of the author's posts it may link (empty when there are none)."""
    if not own:
        return ""
    lines = [f"- {p.title} ({p.url})" for p in own.pages[:MENU_SIZE]]
    if own.sites:
        lines.append("- anything else the author published on: " + ", ".join(own.sites))
    return "\nThe author's own earlier posts (for `own_post` slots; link only these):\n" + "\n".join(lines) + "\n"


def site_block(sites: list[str]) -> str:
    """The research prompt's lines that keep an own-post search on the author's sites."""
    return (
        "\nThis must be one of the author's OWN earlier posts. Search only these sites (use site: searches), and report only "
        "pages on them: " + ", ".join(sites) + ".\n"
    )


def known_pages(own: OwnLinks, *, query: str, avoid: Iterable[str]) -> list[Citation]:
    """The known pages that best fit one slot, leaving out addresses already tried."""
    skip = {u.strip().rstrip("/").lower() for u in avoid}
    pages = [p for p in own.pages if p.url.strip().rstrip("/").lower() not in skip]
    if pages and query.strip():
        pages = [pages[i] for i, _ in rank_by_similarity(query, [p.title + "\n" + p.cited_text for p in pages])]
    return pages[:PER_SLOT]


def keep_own(result: ResearchResult, sites: list[str]) -> ResearchResult:
    """Only the search results that sit on the author's sites."""
    return ResearchResult(text=result.text, citations=[c for c in result.citations if on_own_site(c.url, sites)])


def pages_research(pages: list[Citation]) -> ResearchResult:
    """Known pages shaped like search research, so the usual weave and checks apply."""
    text = "\n\n".join(f"{p.title} ({p.url}): {p.cited_text[:400]}" for p in pages)
    return ResearchResult(text=f"The author's own earlier posts:\n{text}", citations=list(pages))
