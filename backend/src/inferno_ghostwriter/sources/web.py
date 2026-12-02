"""Read a web page, an article, a PDF link or a post on X as a source.

Pages go through the guarded page reader (public http(s) only, no local addresses). A post on X is read through X's own
public embed endpoint, which shares the text of a public post without a login; when that fails the author is told to
paste the text or attach a screenshot instead. Tests and demo mode use the canned page reader and never go online.
"""

from __future__ import annotations

import logging
import re
from typing import Protocol
from urllib.parse import urlsplit

import httpx

from inferno_ghostwriter.sources.guard import redact
from inferno_ghostwriter.sources.types import Limits, Material, SourceError
from inferno_ghostwriter.writer.pages import Page, PageReader, PageReadError, extract_page

log = logging.getLogger(__name__)

OEMBED = "https://publish.twitter.com/oembed"
_X_HOSTS = frozenset({"x.com", "twitter.com", "mobile.twitter.com", "mobile.x.com"})
_STATUS = re.compile(r"^/([A-Za-z0-9_]{1,15})/status(?:es)?/(\d{1,25})/?$")
PASTE_HINT = " You can paste its text or attach a screenshot instead."


class SocialReader(Protocol):
    def handles(self, url: str) -> bool: ...
    async def read(self, url: str) -> Page: ...


class HttpSocialReader:
    """A public post on X, through its oEmbed endpoint (a fixed public address)."""

    def __init__(self, *, timeout: float = 10.0, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.timeout = timeout
        self.transport = transport

    @staticmethod
    def _status(url: str) -> tuple[str, str] | None:
        parts = urlsplit(url.strip())
        host = (parts.hostname or "").lower().removeprefix("www.")
        match = _STATUS.match(parts.path) if parts.scheme in ("http", "https") and host in _X_HOSTS else None
        return (match.group(1), match.group(2)) if match else None

    def handles(self, url: str) -> bool:
        return self._status(url) is not None

    async def read(self, url: str) -> Page:
        status = self._status(url)
        if status is None:
            raise PageReadError("That isn't the address of a post on X.")
        user, post_id = status
        canonical = f"https://twitter.com/{user}/status/{post_id}"
        failure = "X wouldn't share that post (it may be deleted, protected or need a login)."
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport, follow_redirects=False) as client:
                response = await client.get(OEMBED, params={"url": canonical, "omit_script": "true", "dnt": "true"})
        except httpx.HTTPError as exc:
            log.debug("oEmbed failed for %s: %s", canonical, exc)
            raise PageReadError("Couldn't reach X to read that post.") from exc
        if response.status_code != 200:
            raise PageReadError(failure)
        try:
            data = response.json()
            html = str(data["html"])
        except (ValueError, KeyError, TypeError) as exc:
            raise PageReadError(failure) from exc
        text = extract_page(canonical, f"<html><body>{html}</body></html>").text
        author = str(data.get("author_name", "")).strip()
        if not text:
            raise PageReadError(failure)
        handle = f"@{user}"
        return Page(url=canonical, title=f"{author} ({handle}) on X" if author else f"{handle} on X", description="", text=text)


class WebSourceReader:
    def __init__(self, pages: PageReader, social: SocialReader | None = None) -> None:
        self.pages = pages
        self.social = social

    async def read(self, url: str, limits: Limits) -> Material:
        try:
            if self.social is not None and self.social.handles(url):
                page = await self.social.read(url)
            else:
                page = await self.pages.read(url, max_text=limits.max_chars, allow_pdf=True)
        except PageReadError as exc:
            raise SourceError(str(exc).rstrip() + PASTE_HINT) from exc
        body = "\n\n".join(part for part in (f"# {page.title}" if page.title else "", page.description, page.text) if part)
        text, redacted = redact(f"Source: {page.url}\n\n{body}")
        return Material(text=text, title=page.title, redacted=redacted)
