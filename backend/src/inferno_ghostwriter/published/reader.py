"""Read a published story from its address, and download its pictures.

Medium first: every author and publication has a public RSS feed with the full HTML of their latest stories, a source
made for programs, so the app reads that (no spoofed browser, no sign-in). Otherwise the page itself is read with the
app's own generic client. A draft, a member-only story or a refusal asks the author to paste the story instead.
Only public http(s) addresses are read. Tests and demo mode use ``NoPublishedReader`` and never go online.
"""

from __future__ import annotations

import base64
import logging
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urljoin, urlsplit

import httpx

from inferno_ghostwriter.writer.pages import PageReadError, check_public_url

log = logging.getLogger(__name__)

MAX_FEED_BYTES = 5_000_000
MAX_PAGE_BYTES = 3_000_000
MAX_PICTURE_BYTES = 15_000_000
MAX_REDIRECTS = 4
USER_AGENT = "Mozilla/5.0 (compatible; Inferno Ghostwriter published-post sync)"
PASTE_HINT = "Open the story on Medium, select it all (Ctrl+A), copy it (Ctrl+C) and paste it here instead."
_CONTENT = "{http://purl.org/rss/1.0/modules/content/}encoded"


class PublishedReadError(Exception):
    """The story could not be read; the message is shown to the author."""


@dataclass
class Fetched:
    url: str
    html: str
    title: str = ""
    # Where the HTML came from: "feed" (the RSS item) or "page".
    source: str = "page"


class PublishedReader(Protocol):
    async def read(self, url: str) -> Fetched: ...

    async def picture(self, url: str) -> bytes: ...


def story_id(url: str) -> str:
    """Medium's story id: the hex tail of the slug ("...-3f2a9c1b0e7d") or the id in /p/<id>."""
    path = urlsplit(url).path.rstrip("/")
    if m := re.search(r"/p/([0-9a-f]{8,16})(?:/|$)", path):
        return m.group(1)
    last = path.rsplit("/", 1)[-1]
    m = re.search(r"-([0-9a-f]{8,16})$", last) or re.fullmatch(r"([0-9a-f]{10,16})", last)
    return m.group(1) if m else ""


def feed_urls(url: str) -> list[str]:
    """The RSS feeds that may carry the story: the author's or publication's on medium.com, or the custom domain's."""
    parts = urlsplit(url)
    host = (parts.hostname or "").lower().removeprefix("www.")
    segments = [s for s in parts.path.split("/") if s]
    if host == "medium.com":
        if segments and segments[0] not in ("p", "feed", "m"):
            return [f"https://medium.com/feed/{segments[0]}"]
        return []
    if host.endswith(".medium.com"):
        return [f"https://medium.com/feed/@{host.removesuffix('.medium.com')}", f"https://{host}/feed"]
    return [f"{parts.scheme}://{parts.netloc}/feed"]


def is_draft(url: str) -> bool:
    path = urlsplit(url).path
    return bool(re.search(r"/(edit|new-story|me/stories)(/|$)", path)) or ("/p/" in path and path.rstrip("/").endswith("/edit"))


def find_in_feed(xml: str, url: str) -> Fetched | None:
    """The feed item for this story (matched by its id, else its link), with its full HTML."""
    try:
        root = ET.fromstring(xml)
    except ET.ParseError:
        return None
    wanted_id = story_id(url)
    wanted_path = urlsplit(url).path.rstrip("/")
    for item in root.iter("item"):
        guid = (item.findtext("guid") or "").strip()
        link = (item.findtext("link") or "").strip()
        matches = (wanted_id and (guid.rstrip("/").endswith(f"/p/{wanted_id}") or wanted_id in link)) or (
            wanted_path and urlsplit(link).path.rstrip("/") == wanted_path
        )
        if matches:
            html = item.findtext(_CONTENT) or item.findtext("description") or ""
            if html.strip():
                return Fetched(url=link or url, html=html, title=(item.findtext("title") or "").strip(), source="feed")
    return None


class HttpPublishedReader:
    def __init__(self, *, timeout: float = 15.0, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.timeout = timeout
        self.transport = transport

    async def _get(self, url: str, *, limit: int, accept: str) -> tuple[str, bytes, str]:
        """GET a public address (each redirect is checked too). Returns the final URL, the body and its content type."""
        headers = {"User-Agent": USER_AGENT, "Accept": accept}
        async with httpx.AsyncClient(follow_redirects=False, timeout=self.timeout, transport=self.transport, headers=headers) as client:
            for _ in range(MAX_REDIRECTS + 1):
                try:
                    await check_public_url(url, resolve=self.transport is None)
                except PageReadError as exc:
                    raise PublishedReadError(str(exc)) from exc
                try:
                    async with client.stream("GET", url) as response:
                        location = response.headers.get("location")
                        if response.is_redirect and location:
                            url = urljoin(url, location)
                            continue
                        if response.status_code in (404, 410):
                            raise PublishedReadError("That story doesn't exist (it answered 404 Not Found).")
                        if response.status_code >= 400:
                            status = response.status_code
                            raise PublishedReadError(f"The site wouldn't let the app read it (it answered {status}). {PASTE_HINT}")
                        body = b""
                        async for chunk in response.aiter_bytes():
                            body += chunk
                            if len(body) > limit:
                                raise PublishedReadError("That is too large to read.")
                        return url, body, response.headers.get("content-type", "").lower()
                except httpx.HTTPError as exc:
                    log.debug("Could not read %s: %s", url, exc)
                    raise PublishedReadError(f"Couldn't reach that address. {PASTE_HINT}") from exc
        raise PublishedReadError("That address redirects too many times.")

    async def read(self, url: str) -> Fetched:
        url = url.strip()
        if not re.match(r"^https?://", url):
            raise PublishedReadError("That doesn't look like a web address (it should start with https://).")
        if is_draft(url):
            raise PublishedReadError(f"That is a draft or editor link, which needs your Medium sign-in. {PASTE_HINT}")
        for feed in feed_urls(url):
            try:
                _, body, _ = await self._get(feed, limit=MAX_FEED_BYTES, accept="application/rss+xml,application/xml,text/xml")
            except PublishedReadError as exc:
                log.info("Feed %s unavailable: %s", feed, exc)
                continue
            found = find_in_feed(body.decode("utf-8", errors="replace"), url)
            if found is not None:
                return found
        final, body, kind = await self._get(url, limit=MAX_PAGE_BYTES, accept="text/html")
        if "html" not in kind:
            raise PublishedReadError("That link isn't a web page.")
        return Fetched(url=final, html=body.decode("utf-8", errors="replace"), source="page")

    async def picture(self, url: str) -> bytes:
        if url.startswith("data:"):
            return decode_data_uri(url)
        _, body, kind = await self._get(url, limit=MAX_PICTURE_BYTES, accept="image/*")
        if kind and not kind.startswith("image/"):
            raise PublishedReadError("That picture link isn't a picture.")
        return body


def decode_data_uri(url: str) -> bytes:
    head, _, data = url.partition(",")
    if ";base64" not in head:
        raise PublishedReadError("That picture is not embedded in a form the app can read.")
    try:
        return base64.b64decode(data)
    except ValueError as exc:
        raise PublishedReadError("That embedded picture is damaged.") from exc


class NoPublishedReader:
    """Never goes online (tests, demo mode): reads only the stories and pictures it was given."""

    def __init__(self, stories: dict[str, Fetched] | None = None, pictures: dict[str, bytes] | None = None) -> None:
        self.stories = stories or {}
        self.pictures = pictures or {}

    async def read(self, url: str) -> Fetched:
        if url.strip() in self.stories:
            return self.stories[url.strip()]
        raise PublishedReadError(f"Demo mode doesn't go online. {PASTE_HINT}")

    async def picture(self, url: str) -> bytes:
        if url.startswith("data:"):
            return decode_data_uri(url)
        if url in self.pictures:
            return self.pictures[url]
        raise PublishedReadError("Demo mode doesn't download pictures.")
