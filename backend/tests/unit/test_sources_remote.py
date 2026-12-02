"""Reading a public GitHub repo, a web page, a PDF link and a post on X as sources (no network: local repos, mock transports)."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
from pathlib import Path

import httpx
import pytest

from inferno_ghostwriter.sources.digest import verified
from inferno_ghostwriter.sources.github import GitRepoCloner, NoRepoCloner, parse_repo_url
from inferno_ghostwriter.sources.schemas import CodeSnippet, SourceDigest
from inferno_ghostwriter.sources.types import Limits, Material, SourceError
from inferno_ghostwriter.sources.web import HttpSocialReader, WebSourceReader
from inferno_ghostwriter.writer.pages import HttpPageReader, NoPageReader, PageReadError

GIT = shutil.which("git")


# -- GitHub ----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/anthropics/anthropic-sdk-python", ("anthropics", "anthropic-sdk-python", "", "")),
        ("https://www.github.com/me/tool.git", ("me", "tool", "", "")),
        ("https://github.com/me/tool/tree/dev/docs/guide", ("me", "tool", "dev", "docs/guide")),
        ("https://github.com/me/tool/blob/main/notebooks/intro.ipynb", ("me", "tool", "main", "notebooks/intro.ipynb")),
    ],
)
def test_repo_urls_are_parsed(url: str, expected: tuple[str, str, str, str]) -> None:
    repo = parse_repo_url(url)
    assert (repo.owner, repo.name, repo.ref, repo.path) == expected


@pytest.mark.parametrize(
    "url",
    [
        "https://gitlab.com/me/tool",
        "https://github.com.evil.example/me/tool",
        "https://github.com/me",
        "ssh://github.com/me/tool",
        "https://github.com/me/tool/tree/main/../../etc",
        "https://github.com/-bad-/tool",
        "file:///etc/passwd",
    ],
)
def test_other_addresses_are_refused(url: str) -> None:
    with pytest.raises(SourceError):
        parse_repo_url(url)


def test_clone_command_has_no_credentials_hooks_or_file_access() -> None:
    cloner = GitRepoCloner("git")
    command = cloner._command(parse_repo_url("https://github.com/me/tool/tree/dev"), Path("target"))
    joined = " ".join(command)
    assert "credential.helper=" in joined and "protocol.file.allow=never" in joined and "core.hooksPath=" in joined
    assert "--depth 1" in joined and "--branch dev" in joined and "--no-recurse-submodules" in joined
    assert command[-2:] == ["https://github.com/me/tool.git", "target"]


def test_without_git_the_author_is_told() -> None:
    with pytest.raises(SourceError, match="needs git"):
        asyncio.run(GitRepoCloner(None).read("https://github.com/me/tool", "", Limits()))


@pytest.mark.skipif(GIT is None, reason="needs git")
def test_a_repo_is_cloned_read_and_removed(tmp_path: Path) -> None:
    def git(*args: str, cwd: Path) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=cwd, check=True, capture_output=True)

    work = tmp_path / "work"
    (work / "notebooks").mkdir(parents=True)
    (work / "README.md").write_text("# Tool\n\nDoes one thing.\n", encoding="utf-8")
    (work / "notebooks" / "intro.py").write_text("print('hello')\n", encoding="utf-8")
    git("init", "-q", "-b", "main", cwd=work)
    git("add", "-A", cwd=work)
    git("commit", "-q", "-m", "init", cwd=work)
    remote = tmp_path / "remote" / "me"
    remote.mkdir(parents=True)
    git("clone", "-q", "--bare", str(work), str(remote / "tool.git"), cwd=tmp_path)

    cloner = GitRepoCloner(GIT, base_url=(tmp_path / "remote").as_uri(), allow_file=True)
    material = asyncio.run(cloner.read("https://github.com/me/tool", "", Limits()))
    assert material.title == "me/tool" and "README.md" in material.files_read and "Does one thing." in material.text
    assert not any(".git/" in f for f in material.files_read)

    sub = asyncio.run(cloner.read("https://github.com/me/tool/tree/main/notebooks", "", Limits()))
    assert sub.files_read == ["intro.py"]

    # A repository that is not there (private looks the same) says so plainly.
    with pytest.raises(SourceError, match="private"):
        asyncio.run(cloner.read("https://github.com/me/not-here", "", Limits()))


def test_the_offline_cloner_is_canned() -> None:
    material = asyncio.run(NoRepoCloner().read("https://github.com/me/tool", "", Limits()))
    assert material.files_read == ["README.md", "src/app.py"]
    with pytest.raises(SourceError, match="private"):
        asyncio.run(NoRepoCloner().read("https://github.com/me/missing-repo", "", Limits()))


# -- Web pages and posts ----------------------------------------------------------------------------


def article_html(paragraphs: int) -> str:
    body = "".join(
        f"<p>Paragraph {i} explains the method in some detail, with enough words to count as prose.</p>" for i in range(paragraphs)
    )
    return f"<html><head><title>The Method</title></head><body><article><h1>The Method</h1>{body}</article></body></html>"


def reader_for(handler: httpx.MockTransport) -> HttpPageReader:
    return HttpPageReader(transport=handler)


def test_a_source_article_is_read_whole_but_a_reference_is_not() -> None:
    html = article_html(200)
    transport = httpx.MockTransport(lambda request: httpx.Response(200, text=html, headers={"content-type": "text/html"}))
    reader = reader_for(transport)
    short = asyncio.run(reader.read("https://blog.example/method"))
    whole = asyncio.run(reader.read("https://blog.example/method", max_text=60_000))
    assert len(short.text) <= 6000
    assert len(whole.text) > 12_000 and "Paragraph 199" in whole.text


def test_a_pdf_link_needs_permission_and_a_readable_pdf() -> None:
    transport = httpx.MockTransport(
        lambda request: httpx.Response(200, content=b"%PDF-1.4 not really", headers={"content-type": "application/pdf"})
    )
    reader = reader_for(transport)
    with pytest.raises(PageReadError, match="isn't a web page"):
        asyncio.run(reader.read("https://papers.example/a.pdf"))
    with pytest.raises(PageReadError, match="PDF couldn't be read"):
        asyncio.run(reader.read("https://papers.example/a.pdf", allow_pdf=True))


def test_web_source_adds_the_paste_hint_when_a_page_is_unreadable() -> None:
    web = WebSourceReader(NoPageReader())
    material = asyncio.run(web.read("https://example.com/post", Limits()))
    assert material.text.startswith("Source: https://example.com/post") and "A guide from example.com" in material.text
    with pytest.raises(SourceError, match="paste its text or attach a screenshot"):
        asyncio.run(web.read("https://unreadable.example/post", Limits()))


OEMBED_HTML = (
    '<blockquote class="twitter-tweet"><p lang="en" dir="ltr">Shipping a tool is easy. Getting anyone to read the README is hard. '
    '<a href="https://t.co/x">pic.twitter.com/x</a></p>&mdash; Dev (@dev) '
    '<a href="https://twitter.com/dev/status/123">May 1, 2026</a></blockquote>'
)


def test_a_post_on_x_is_read_through_its_public_embed() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"html": OEMBED_HTML, "author_name": "Dev"})

    social = HttpSocialReader(transport=httpx.MockTransport(handler))
    web = WebSourceReader(NoPageReader(), social)
    material = asyncio.run(web.read("https://x.com/dev/status/123?s=20", Limits()))
    assert "Getting anyone to read the README is hard." in material.text and "Dev (@dev) on X" in material.text
    assert seen[0].url.host == "publish.twitter.com" and "twitter.com%2Fdev%2Fstatus%2F123" in str(seen[0].url)


def test_a_post_that_x_will_not_share_points_to_text_or_screenshot() -> None:
    social = HttpSocialReader(transport=httpx.MockTransport(lambda request: httpx.Response(404)))
    web = WebSourceReader(NoPageReader(), social)
    with pytest.raises(SourceError, match="screenshot"):
        asyncio.run(web.read("https://twitter.com/dev/status/999", Limits()))
    # Other addresses on those sites are ordinary pages, not posts.
    assert not social.handles("https://x.com/dev") and not social.handles("https://example.com/dev/status/1")


# -- Digest checks ----------------------------------------------------------------------------------


def test_a_digest_keeps_only_code_and_quotes_that_are_in_the_source() -> None:
    material = "```python\ndef summarize(rows):\n    return len(rows)\n```\nThe README says: small tools win."
    digest = SourceDigest(
        what_it_is="x",
        key_points=["y"],
        code_snippets=[
            CodeSnippet(file="app.py", why="entry", code="def summarize(rows):\n    return len(rows)"),
            CodeSnippet(file="app.py", why="made up", code="def summarize(rows):\n    return sum(rows)"),
        ],
        quotes=["small tools win.", "a line that was never there"],
    )
    kept = verified(digest, material)
    assert [s.why for s in kept.code_snippets] == ["entry"] and kept.quotes == ["small tools win."]


def test_material_defaults() -> None:
    assert Material(text="x").files_read == [] and Limits().max_files == 60
