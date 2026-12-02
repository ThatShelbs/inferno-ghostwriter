"""Reading a local folder as a source: what is read, what is never touched, and what is blanked."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from inferno_ghostwriter.sources.folder import clean_path, read_path, render_notebook
from inferno_ghostwriter.sources.guard import is_secret_name, redact
from inferno_ghostwriter.sources.types import Limits, SourceError

KEY = "sk-abcdefghijklmnopqrstuvwxyz123456"


def notebook() -> str:
    return json.dumps(
        {
            "metadata": {"language_info": {"name": "python"}},
            "cells": [
                {"cell_type": "markdown", "source": ["# Tutorial\n", "Plot a chart."]},
                {
                    "cell_type": "code",
                    "source": ["import pandas as pd\n", "df = pd.DataFrame({'a': [1, 2]})\n", "df.sum()"],
                    "outputs": [
                        {"output_type": "execute_result", "data": {"text/plain": ["a    3"], "image/png": "iVBORw0KGgo="}},
                        {"output_type": "display_data", "data": {"image/png": "iVBORw0KGgo="}},
                    ],
                },
            ],
        }
    )


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "my-tool"
    (root / "src").mkdir(parents=True)
    (root / "node_modules" / "dep").mkdir(parents=True)
    (root / "README.md").write_text("# My tool\n\nTurns a CSV into a summary.\n", encoding="utf-8")
    (root / "src" / "app.py").write_text("def summarize(rows):\n    return len(rows)\n", encoding="utf-8")
    (root / "src" / "config.py").write_text(f'API_KEY = "{KEY}"\nDEBUG = True\n', encoding="utf-8")
    (root / "tutorial.ipynb").write_text(notebook(), encoding="utf-8")
    (root / ".env").write_text(f"ANTHROPIC_API_KEY={KEY}\n", encoding="utf-8")
    (root / "id_rsa").write_text("-----BEGIN OPENSSH PRIVATE KEY-----\nabc\n-----END OPENSSH PRIVATE KEY-----\n", encoding="utf-8")
    (root / "node_modules" / "dep" / "index.js").write_text("module.exports = 1\n", encoding="utf-8")
    (root / "logo.png").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00")
    (root / "data.bin.txt").write_bytes(b"abc\x00def")
    return root


def test_reads_what_matters_and_lists_it(project: Path) -> None:
    material = read_path(project, "write about the tool", Limits())
    assert material.title == "my-tool"
    assert {"README.md", "tutorial.ipynb", "src/app.py", "src/config.py"} <= set(material.files_read)
    assert material.files_read[0] == "README.md"
    assert "Turns a CSV into a summary." in material.text and "def summarize(rows)" in material.text
    # The notebook is rendered as prose and fenced code with a short result, without the pictures.
    assert "# Tutorial" in material.text and "df.sum()" in material.text and "a    3" in material.text
    assert "iVBORw0" not in material.text


def test_never_reads_secrets_dependencies_or_binaries(project: Path) -> None:
    material = read_path(project, "", Limits())
    assert ".env" not in material.files_read and "id_rsa" not in material.files_read
    assert not any(name.startswith("node_modules") for name in material.files_read)
    assert "logo.png" not in material.files_read and "data.bin.txt" not in material.files_read
    assert KEY not in material.text and "BEGIN OPENSSH" not in material.text
    assert material.skipped["looks like secrets"] == 2
    # The key written into a source file is blanked, and counted.
    assert "API_KEY" in material.text and "[redacted]" in material.text and material.redacted >= 1


def test_limits_cap_the_files_and_say_so(project: Path) -> None:
    material = read_path(project, "", Limits(max_files=2))
    assert len(material.files_read) == 2
    assert material.skipped["over the size budget"] >= 1 and material.truncated


def test_a_single_file_can_be_the_source(project: Path) -> None:
    material = read_path(project / "tutorial.ipynb", "", Limits())
    assert material.files_read == ["tutorial.ipynb"] and "# Tutorial" in material.text


def test_a_link_out_of_the_folder_is_not_followed(project: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside.txt"
    outside.write_text("private diary", encoding="utf-8")
    try:
        (project / "diary.txt").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("this machine cannot create symbolic links")
    material = read_path(project, "", Limits())
    assert "diary.txt" not in material.files_read and "private diary" not in material.text
    assert material.skipped.get("link", 0) == 1


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_gitignore_is_honoured(project: Path) -> None:
    (project / ".gitignore").write_text("scratch.py\n", encoding="utf-8")
    (project / "scratch.py").write_text("print('private experiment')\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q"], cwd=project, check=True)
    material = read_path(project, "", Limits())
    assert "scratch.py" not in material.files_read and "private experiment" not in material.text
    assert "README.md" in material.files_read


def test_problems_are_explained(tmp_path: Path) -> None:
    with pytest.raises(SourceError, match="doesn't exist"):
        read_path(tmp_path / "nope", "", Limits())
    (tmp_path / "only-binary").mkdir()
    (tmp_path / "only-binary" / "a.png").write_bytes(b"\x89PNG")
    with pytest.raises(SourceError, match="Nothing in there"):
        read_path(tmp_path / "only-binary", "", Limits())
    with pytest.raises(SourceError, match="Paste"):
        clean_path("   ")


def test_pasted_paths_are_cleaned() -> None:
    assert clean_path('"C:\\Users\\me\\proj"') == Path("C:\\Users\\me\\proj")
    assert clean_path("  '/tmp/x'  ") == Path("/tmp/x")


def test_secret_names_and_redaction() -> None:
    assert all(is_secret_name(n) for n in (".env", ".env.local", "server.pem", "id_rsa", "credentials.json", "my-secrets.json"))
    assert not any(is_secret_name(n) for n in ("secrets.py", "environment.py", "README.md"))
    text, count = redact(f"token = ghp_{'a' * 36}\nkey: {KEY}\nnormal = 3")
    assert count == 2 and "normal = 3" in text and KEY not in text and "ghp_" not in text


def test_notebook_must_be_json() -> None:
    with pytest.raises(SourceError):
        render_notebook("not json")
