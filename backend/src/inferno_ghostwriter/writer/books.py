"""Book links: clean addresses and an honest "(affiliate link)" or "(non-affiliate link)" label on every one.

A book is linked to its publisher's page when there is one and to its Amazon page otherwise (the research prompts ask
for that order). A link the search found never keeps somebody else's affiliate or tracking code; the author's own
Amazon Associates tag (``Persona.amazon_affiliate_tag``) is added to Amazon links only. A link the author pasted is
kept exactly as pasted. The label is decided from the final address, so it is always true.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

AFFILIATE = "(affiliate link)"
NON_AFFILIATE = "(non-affiliate link)"
TAG_RE = re.compile(r"^[A-Za-z0-9._-]{1,40}$")
# Query parameters that carry an affiliate code ...
AFFILIATE_PARAMS = {"tag", "aff", "affid", "aff_id", "affiliate", "affiliate_id", "a_aid", "partner", "ascsubtag"}
# ... and ones that only track the click.
TRACKING_PARAMS = {"ref", "ref_", "linkcode", "linkid", "camp", "creative", "creativeasin", "psc", "th", "qid", "sr", "keywords"}
_ASIN_RE = re.compile(r"/(?:dp|gp/product|gp/aw/d|exec/obidos/asin)/([A-Z0-9]{10})(?:[/?]|$)", re.IGNORECASE)
_LABEL_RE = re.compile(r"\s*[(\[]\s*(?:non-?\s*)?affiliate(?:\s+link)?\s*[)\]]", re.IGNORECASE)


def clean_tag(tag: str | None) -> str:
    """The author's Amazon Associates tag, or "" when empty. Raises ValueError for anything that is not a tag."""
    tag = (tag or "").strip()
    if tag and not TAG_RE.match(tag):
        raise ValueError("An Amazon Associates tag is letters, digits, dots, dashes or underscores (e.g. yourname-20).")
    return tag


def is_amazon(url: str) -> bool:
    host = urlsplit(url).netloc.lower().split(":")[0]
    return bool(re.search(r"(^|\.)amazon\.[a-z.]+$", host) or host in {"amzn.to", "a.co"})


def is_affiliate(url: str) -> bool:
    """True when the address carries an affiliate code. Amazon short links hide theirs, so they count as affiliate."""
    if urlsplit(url).netloc.lower() in {"amzn.to", "a.co"}:
        return True
    return any(key.lower() in AFFILIATE_PARAMS or key.lower().startswith("aff") for key, _ in parse_qsl(urlsplit(url).query))


def clean_book_url(url: str) -> str:
    """A found book link without anyone's affiliate or tracking code; an Amazon one reduced to its /dp/ page."""
    parts = urlsplit(url)
    if is_amazon(url):
        match = _ASIN_RE.search(parts.path + "/")
        if match:
            return urlunsplit(("https", parts.netloc.lower(), f"/dp/{match.group(1).upper()}", "", ""))
    query = [
        (k, v)
        for k, v in parse_qsl(parts.query, keep_blank_values=True)
        if not (k.lower() in AFFILIATE_PARAMS or k.lower() in TRACKING_PARAMS or k.lower().startswith(("aff", "utm_")))
    ]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(query), parts.fragment))


def with_tag(url: str, tag: str) -> str:
    """Add the author's Associates tag to an Amazon link (no other site)."""
    if not tag or not is_amazon(url):
        return url
    parts = urlsplit(url)
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True) if k.lower() != "tag"]
    return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode([*query, ("tag", tag)]), parts.fragment))


def final_url(url: str, *, tag: str, pasted: bool) -> str:
    """What a book link becomes in the post: pasted links as they are, found ones cleaned and (on Amazon) tagged."""
    return url if pasted else with_tag(clean_book_url(url), tag)


def label_for(url: str) -> str:
    return AFFILIATE if is_affiliate(url) else NON_AFFILIATE


def label_book_link(text: str, old_url: str, new_url: str) -> str:
    """Point the link at ``new_url`` and put exactly one true label right after it (any label the model wrote goes)."""
    target = f"]({old_url})"
    at = text.find(target)
    if at < 0:
        return text
    end = at + len(target)
    tail = _LABEL_RE.sub("", text[end:], count=1) if _LABEL_RE.match(text[end:]) else text[end:]
    return f"{text[:at]}]({new_url}) {label_for(new_url)}{tail}"


def is_book_link(kind: str, url: str, flagged: bool) -> bool:
    """Book references, links the weave marked as a book's page, and any Amazon product page get a label."""
    return kind == "book" or flagged or is_amazon(url)
