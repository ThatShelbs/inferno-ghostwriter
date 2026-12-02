"""Read a public GitHub repository: a shallow ``git clone`` into a scratch folder, read like any other folder, then deleted.

Only public repositories on github.com are read, and only through plain ``git`` with no credentials: the author's own
GitHub sign-in is never used. Tests and demo mode use ``NoRepoCloner`` and never go online.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import stat
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol
from urllib.parse import unquote, urlsplit

from inferno_ghostwriter.sandbox import scrubbed_env
from inferno_ghostwriter.sources.folder import read_inside
from inferno_ghostwriter.sources.types import Limits, Material, SourceError

CLONE_TIMEOUT = 120
_OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
_NAME = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_REF = re.compile(r"^[A-Za-z0-9._\-/]{1,100}$")
NOT_PUBLIC = "That repository wasn't found. It may be private, or the address may be wrong (only public repositories are read)."


@dataclass(frozen=True)
class RepoRef:
    owner: str
    name: str
    ref: str = ""
    path: str = ""

    @property
    def label(self) -> str:
        return f"{self.owner}/{self.name}"


def parse_repo_url(url: str) -> RepoRef:
    """``https://github.com/owner/repo[/tree|blob/<branch>/<path>]``; anything else raises ``SourceError``."""
    parts = urlsplit(url.strip())
    host = (parts.hostname or "").lower().removeprefix("www.")
    if parts.scheme not in ("http", "https") or host != "github.com":
        raise SourceError("Only github.com repository addresses can be read (for example https://github.com/owner/repo).")
    segments = [unquote(s) for s in parts.path.split("/") if s]
    if len(segments) < 2:
        raise SourceError("That address needs an owner and a repository (for example https://github.com/owner/repo).")
    owner, name = segments[0], segments[1].removesuffix(".git")
    if not _OWNER.match(owner) or not _NAME.match(name) or name in (".", ".."):
        raise SourceError("That doesn't look like a GitHub repository address.")
    ref = path = ""
    if len(segments) >= 4 and segments[2] in ("tree", "blob"):
        ref = segments[3]
        path = "/".join(segments[4:])
        if not _REF.match(ref) or ".." in path.split("/"):
            raise SourceError("That doesn't look like a GitHub repository address.")
    return RepoRef(owner, name, ref, path)


class RepoCloner(Protocol):
    async def read(self, url: str, brief: str, limits: Limits) -> Material: ...


class NoRepoCloner:
    """Never goes online (tests, demo mode): answers with a small canned repository."""

    async def read(self, url: str, brief: str, limits: Limits) -> Material:
        repo = parse_repo_url(url)
        if "missing" in repo.name.lower():
            raise SourceError(NOT_PUBLIC)
        return Material(
            text=(
                f"Files in {repo.name}:\nREADME.md\nsrc/app.py\n\n### README.md\n\n# {repo.name}\n\n"
                "A small tool that turns a CSV file into a one-page summary.\n\n### src/app.py\n\n"
                "```python\ndef summarize(rows):\n    return {'rows': len(rows)}\n```"
            ),
            title=repo.label,
            files_read=["README.md", "src/app.py"],
        )


def _no_config() -> str:
    return os.devnull


def _force_remove(function: object, path: str, _error: BaseException) -> None:
    """Git's object files are read-only, which Windows refuses to delete: clear the flag and try once more."""
    try:
        os.chmod(path, stat.S_IWRITE)
        os.remove(path) if os.path.isfile(path) else os.rmdir(path)
    except OSError:
        pass


class GitRepoCloner:
    """Clones with ``git`` (no shell, no credentials, no hooks, no prompts) and reads the checkout."""

    def __init__(
        self, git: str | None, *, base_url: str = "https://github.com", allow_file: bool = False, timeout: int = CLONE_TIMEOUT
    ) -> None:
        self.git = git
        self.base_url = base_url.rstrip("/")
        self.allow_file = allow_file  # tests clone a local repository instead of github.com
        self.timeout = timeout

    @classmethod
    def discover(cls) -> GitRepoCloner:
        return cls(shutil.which("git"))

    def _command(self, repo: RepoRef, target: Path) -> list[str]:
        assert self.git is not None
        command = [
            self.git,
            "-c", "core.hooksPath=" + _no_config(),
            "-c", "credential.helper=",
            "-c", "core.symlinks=false",
            "-c", "protocol.file.allow=" + ("always" if self.allow_file else "never"),
            "-c", "protocol.ext.allow=never",
            "clone", "--depth", "1", "--single-branch", "--no-tags", "--quiet", "--no-recurse-submodules",
        ]  # fmt: skip
        if repo.ref:
            command += ["--branch", repo.ref]
        command += ["--", f"{self.base_url}/{repo.owner}/{repo.name}.git", str(target)]
        return command

    def _clone(self, repo: RepoRef, target: Path) -> None:
        env = scrubbed_env(
            {
                "GIT_TERMINAL_PROMPT": "0",
                "GIT_CONFIG_GLOBAL": _no_config(),
                "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_ASKPASS": "",
                "GCM_INTERACTIVE": "never",
            }
        )
        try:
            done = subprocess.run(
                self._command(repo, target),
                capture_output=True,
                timeout=self.timeout,
                check=False,
                env=env,
                stdin=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except subprocess.TimeoutExpired as exc:
            raise SourceError("Cloning that repository took too long. Try a smaller repository or a folder path.") from exc
        except OSError as exc:
            raise SourceError("Git could not be run on this computer.") from exc
        if done.returncode != 0:
            message = done.stderr.decode("utf-8", errors="replace").lower()
            if "remote branch" in message and "not found" in message:
                raise SourceError(f"That repository has no branch called '{repo.ref}'.")
            raise SourceError(NOT_PUBLIC)

    async def read(self, url: str, brief: str, limits: Limits) -> Material:
        repo = parse_repo_url(url)
        if self.git is None:
            raise SourceError(
                "Reading a GitHub repository needs git, which was not found on this computer. Install git or paste a folder path."
            )

        def work() -> Material:
            scratch = Path(tempfile.mkdtemp(prefix="ghostwriter-repo-"))
            try:
                target = scratch / repo.name
                self._clone(repo, target)
                material = read_inside(target, repo.path, brief, limits)
                material.title = repo.label
                return material
            finally:
                shutil.rmtree(scratch, onexc=_force_remove)

        return await asyncio.to_thread(work)
