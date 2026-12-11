"""Read a public GitHub repository: a shallow ``git clone`` into a scratch folder, read like any other folder, then deleted.

Only public repositories on github.com are read, and only through plain ``git`` with no credentials: the author's own
GitHub sign-in is never used. Tests and demo mode use ``NoRepoCloner`` and never go online.

A post or series made *from* a repository (see ``repos/``) keeps its checkout instead (``materialize``), so its parts and
figures are read again without cloning again; a big repository starts sparse and fetches folders as parts need them.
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
# A repository with at most this many files is checked out whole; a bigger one starts sparse (see ``materialize``).
WHOLE_REPO_FILES = 4000
# What a sparse checkout of a big repository starts with besides the top-level files.
SPARSE_START = ("docs", "doc", "examples", "notebooks", "tutorials", "images", "figures", "assets", "datasets", "data")
_OWNER = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
_NAME = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
_REF = re.compile(r"^[A-Za-z0-9._\-/]{1,100}$")
_FOLDER = re.compile(r"^[A-Za-z0-9._\-/ ]{1,300}$")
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

    def materialize(self, repo: RepoRef, target: Path, *, sparse: bool) -> str:
        """Check the repository out into ``target`` and keep it; returns the commit it is at."""
        ...

    def widen(self, target: Path, paths: list[str]) -> None:
        """Check out more of a sparse checkout (folders, or the folders of files; what is there already stays)."""
        ...

    def remote_sha(self, repo: RepoRef) -> str | None:
        """The commit the remote branch is at now (None when that cannot be told)."""
        ...


class NoRepoCloner:
    """Never goes online (tests, demo mode): answers with a small canned repository (a three-notebook mini course when
    a checkout is kept, see ``repos.canned``)."""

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

    def materialize(self, repo: RepoRef, target: Path, *, sparse: bool) -> str:
        from inferno_ghostwriter.repos.canned import course_files  # only tests and demo mode need it

        if "missing" in repo.name.lower():
            raise SourceError(NOT_PUBLIC)
        for relative, content in course_files(repo.name).items():
            path = target / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if isinstance(content, bytes):
                path.write_bytes(content)
            else:
                path.write_text(content, encoding="utf-8")
        return "0" * 40

    def widen(self, target: Path, paths: list[str]) -> None:
        return None

    def remote_sha(self, repo: RepoRef) -> str | None:
        return "0" * 40


def _no_config() -> str:
    return os.devnull


def _force_remove(function: object, path: str, _error: BaseException) -> None:
    """Git's object files are read-only, which Windows refuses to delete: clear the flag and try once more."""
    try:
        os.chmod(path, stat.S_IWRITE)
        os.remove(path) if os.path.isfile(path) else os.rmdir(path)
    except OSError:
        pass


def remove_tree(path: Path) -> None:
    """Delete a checkout (read-only git objects included)."""
    shutil.rmtree(path, onexc=_force_remove)


def _folders_of(paths: list[str]) -> list[str]:
    """The folders a sparse checkout needs for these paths (a file brings its own folder)."""
    folders: set[str] = set()
    for raw in paths:
        path = raw.split("#", 1)[0].strip().strip("/")
        if not path or path.startswith("-") or ".." in path.split("/") or not _FOLDER.match(path):
            continue
        last = path.rsplit("/", 1)[-1]
        folder = path.rsplit("/", 1)[0] if "." in last else path
        if "/" in path or "." not in last:
            folders.add(folder)
    return sorted(folders)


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

    def _guard(self) -> list[str]:
        """What every git command starts with: no hooks, no credentials, no links, no local or ext transports."""
        assert self.git is not None
        return [
            self.git,
            "-c", "core.hooksPath=" + _no_config(),
            "-c", "credential.helper=",
            "-c", "core.symlinks=false",
            "-c", "protocol.file.allow=" + ("always" if self.allow_file else "never"),
            "-c", "protocol.ext.allow=never",
        ]  # fmt: skip

    def _url(self, repo: RepoRef) -> str:
        return f"{self.base_url}/{repo.owner}/{repo.name}.git"

    def _command(self, repo: RepoRef, target: Path, *, sparse: bool = False) -> list[str]:
        command = [
            *self._guard(),
            "clone", "--depth", "1", "--single-branch", "--no-tags", "--quiet", "--no-recurse-submodules",
        ]  # fmt: skip
        if sparse:
            # Only the top-level files come down now; folders are fetched when a post needs them (``widen``).
            command += ["--filter=blob:none", "--sparse"]
        if repo.ref:
            command += ["--branch", repo.ref]
        command += ["--", self._url(repo), str(target)]
        return command

    def _run(self, command: list[str]) -> subprocess.CompletedProcess[bytes]:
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
            return subprocess.run(
                command,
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

    def _clone(self, repo: RepoRef, target: Path, *, sparse: bool = False) -> None:
        done = self._run(self._command(repo, target, sparse=sparse))
        if done.returncode != 0:
            message = done.stderr.decode("utf-8", errors="replace").lower()
            if "remote branch" in message and "not found" in message:
                raise SourceError(f"That repository has no branch called '{repo.ref}'.")
            raise SourceError(NOT_PUBLIC)

    def _need_git(self) -> None:
        if self.git is None:
            raise SourceError(
                "Reading a GitHub repository needs git, which was not found on this computer. Install git or paste a folder path."
            )

    async def read(self, url: str, brief: str, limits: Limits) -> Material:
        repo = parse_repo_url(url)
        self._need_git()

        def work() -> Material:
            scratch = Path(tempfile.mkdtemp(prefix="ghostwriter-repo-"))
            try:
                target = scratch / repo.name
                self._clone(repo, target)
                material = read_inside(target, repo.path, brief, limits)
                material.title = repo.label
                return material
            finally:
                remove_tree(scratch)

        return await asyncio.to_thread(work)

    def materialize(self, repo: RepoRef, target: Path, *, sparse: bool) -> str:
        """Clone into ``target`` and keep it. With ``sparse`` only the top-level files come first; a small repository is
        then checked out whole and a big one gets ``SPARSE_START`` (more through ``widen``). Returns the commit."""
        self._need_git()
        self._clone(repo, target, sparse=sparse)
        if sparse:
            listed = self._run([*self._guard(), "-C", str(target), "ls-files"])
            count = len(listed.stdout.splitlines()) if listed.returncode == 0 else 0
            if count <= WHOLE_REPO_FILES:
                self._run([*self._guard(), "-C", str(target), "sparse-checkout", "disable"])
            else:
                self._run([*self._guard(), "-C", str(target), "sparse-checkout", "set", *SPARSE_START])
        head = self._run([*self._guard(), "-C", str(target), "rev-parse", "HEAD"])
        return head.stdout.decode("ascii", errors="ignore").strip() if head.returncode == 0 else ""

    def widen(self, target: Path, paths: list[str]) -> None:
        if self.git is None or not (target / ".git").exists():
            return
        folders = _folders_of(paths)
        if folders:
            self._run([*self._guard(), "-C", str(target), "sparse-checkout", "add", *folders])

    def remote_sha(self, repo: RepoRef) -> str | None:
        if self.git is None:
            return None
        try:
            done = self._run([*self._guard(), "ls-remote", "--", self._url(repo), repo.ref or "HEAD"])
        except SourceError:
            return None
        if done.returncode != 0:
            return None
        first = done.stdout.decode("ascii", errors="ignore").split()
        return first[0] if first else None
