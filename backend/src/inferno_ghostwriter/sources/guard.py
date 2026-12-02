"""What a folder or repo read must never touch or send: dependencies, secrets, binaries, links out of the folder."""

from __future__ import annotations

import fnmatch
import re
from pathlib import Path

SKIP_DIRS = frozenset(
    {
        ".git", ".hg", ".svn", "node_modules", ".venv", "venv", "env", "__pycache__", ".mypy_cache", ".ruff_cache", ".pytest_cache",
        ".tox", ".nox", ".idea", ".vscode", ".next", ".nuxt", ".cache", ".gradle", ".terraform", "dist", "build", "target", "out",
        "site-packages", "vendor", "coverage", "htmlcov", ".ipynb_checkpoints", ".claude", ".worktrees",
    }
)  # fmt: skip

# Files that hold credentials, whatever they are called inside: never read.
SECRET_PATTERNS = (
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore", "id_rsa*", "id_ed25519*", "id_ecdsa*",
    "*.ppk", "credentials*", "*secret*.json", "*secret*.y*ml", "*secret*.toml", "*secret*.txt", "*secret*.ini", "*.kdbx",
    ".netrc", ".npmrc", ".pypirc", "terraform.tfstate*", "*.tfvars", "service-account*.json",
)  # fmt: skip

LOCKFILES = frozenset(
    {
        "package-lock.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "uv.lock",
        "poetry.lock",
        "pipfile.lock",
        "cargo.lock",
        "gemfile.lock",
        "composer.lock",
        "go.sum",
    }
)

TEXT_SUFFIXES = frozenset(
    {
        ".md", ".markdown", ".rst", ".txt", ".py", ".ipynb", ".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".json", ".yaml", ".yml",
        ".toml", ".cfg", ".ini", ".sh", ".bash", ".bat", ".ps1", ".sql", ".r", ".java", ".go", ".rs", ".c", ".h", ".cpp", ".hpp", ".cs",
        ".rb", ".php", ".swift", ".kt", ".scala", ".css", ".scss", ".html", ".htm", ".xml", ".csv", ".tsv", ".qmd", ".rmd", ".tex",
        ".vue", ".svelte",
    }
)  # fmt: skip
DOCUMENT_SUFFIXES = frozenset({".pdf", ".docx"})
# Names that are text without a suffix.
TEXT_NAMES = frozenset({"dockerfile", "makefile", "readme", "procfile", "justfile"})

_REDACTIONS = (
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----", re.DOTALL),
    re.compile(r"\bsk-(?:ant-|proj-)?[A-Za-z0-9_\-]{20,}"),
    re.compile(r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"),
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b"),
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}\b"),
    re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\b"),
    # api_key = "...", password: '...', token=... with a long-ish literal value
    re.compile(r"""(?i)\b(?:api[_-]?key|secret|passw(?:or)?d|token|auth)\b\s*[:=]\s*["']?[A-Za-z0-9_\-/+=.]{16,}["']?"""),
)
REDACTED = "[redacted]"


def is_secret_name(name: str) -> bool:
    lowered = name.lower()
    return any(fnmatch.fnmatch(lowered, pattern) for pattern in SECRET_PATTERNS)


def redact(text: str) -> tuple[str, int]:
    """Blank anything shaped like a key, token or private key; returns the text and how many values were blanked."""
    count = 0
    for pattern in _REDACTIONS:
        text, n = pattern.subn(REDACTED, text)
        count += n
    return text, count


def looks_binary(data: bytes) -> bool:
    return b"\x00" in data[:4096]


def within(root: Path, path: Path) -> bool:
    """True when ``path`` really lives inside ``root`` once links are resolved (a link out of the folder never does)."""
    try:
        return path.resolve().is_relative_to(root.resolve())
    except OSError:
        return False


def skip_reason(root: Path, path: Path) -> str | None:
    """Why this file is not read, or None when it may be. Never opens the file."""
    try:
        relative = path.relative_to(root)
    except ValueError:
        return "outside the folder"
    parts = relative.parts
    if any(part.lower() in SKIP_DIRS for part in parts[:-1]):
        return "dependency or build folder"
    name = path.name
    if is_secret_name(name):
        return "looks like secrets"
    if name.lower() in LOCKFILES:
        return "lockfile"
    if path.is_symlink():
        return "link"
    if not within(root, path):
        return "outside the folder"
    suffix = path.suffix.lower()
    if suffix not in TEXT_SUFFIXES and suffix not in DOCUMENT_SUFFIXES and name.lower() not in TEXT_NAMES:
        return "binary or unsupported"
    return None
