"""Tests for the repo structure checks."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.check_architecture import (
    PLANNED,
    ROOT,
    check,
    check_boundaries,
    check_shadowing,
    importable_names,
)

# Two modules that must not import each other, as a real project might have.
TWO = ("worker", "mcp_server")


def write(root: Path, relative: str, text: str = "") -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_real_repo_passes() -> None:
    assert check(ROOT) == []


# Module boundaries


def test_no_python_files_fails(tmp_path: Path) -> None:
    assert check_boundaries(tmp_path, TWO) == [
        f"no Python files found in worker, mcp_server under {tmp_path}"
    ]


def test_folders_without_python_fail(tmp_path: Path) -> None:
    write(tmp_path, "worker/README.md", "# worker")
    assert len(check_boundaries(tmp_path, TWO)) == 1


@pytest.mark.parametrize(
    "source",
    [
        "import mcp_server",
        "import mcp_server.tools",
        "from mcp_server import tools",
        "from mcp_server.db import x",
    ],
)
def test_worker_importing_mcp_server_fails(tmp_path: Path, source: str) -> None:
    write(tmp_path, "worker/run.py", source)
    assert check_boundaries(tmp_path, TWO) == ["worker/run.py: imports mcp_server/, another module"]


def test_mcp_server_importing_worker_fails(tmp_path: Path) -> None:
    write(tmp_path, "mcp_server/server.py", "def f() -> None:\n    from worker.budget import g\n")
    assert check_boundaries(tmp_path, TWO) == [
        "mcp_server/server.py: imports worker/, another module"
    ]


def test_importing_the_mcp_sdk_passes(tmp_path: Path) -> None:
    write(tmp_path, "mcp_server/server.py", "from mcp.server import Server\n")
    write(tmp_path, "worker/run.py", "import mcp\n")
    assert check_boundaries(tmp_path, TWO) == []


def test_own_and_relative_imports_pass(tmp_path: Path) -> None:
    write(tmp_path, "worker/__init__.py")
    write(
        tmp_path, "worker/run.py", "import os\nfrom worker import budget\nfrom . import sandbox\n"
    )
    assert check_boundaries(tmp_path, TWO) == []


# Shadowing


def test_importable_names_include_installed_stdlib_and_planned() -> None:
    names = importable_names()
    assert {"pytest", "yaml", "json", "email"} <= names
    assert names >= PLANNED


def test_mcp_folder_is_flagged(tmp_path: Path) -> None:
    write(tmp_path, "mcp/README.md", "# mcp")
    assert check_shadowing(tmp_path, importable_names() | {"mcp"}) == [
        "mcp/ shadows the installed or planned package mcp"
    ]


@pytest.mark.parametrize("name", ["yaml/README.md", "pytest/x.txt", "email/x.txt", "json.py"])
def test_installed_or_stdlib_name_is_flagged(tmp_path: Path, name: str) -> None:
    write(tmp_path, "worker/x.txt")
    write(tmp_path, name)
    assert len(check_shadowing(tmp_path, importable_names())) == 1


def test_distinct_names_pass(tmp_path: Path) -> None:
    for folder in ("worker", "mcp_server", "agents", "docs", "scripts"):
        write(tmp_path, f"{folder}/x.txt")
    assert check_shadowing(tmp_path, importable_names()) == []


def test_hidden_and_non_python_files_are_ignored(tmp_path: Path) -> None:
    write(tmp_path, "worker/x.txt")
    write(tmp_path, ".venv/x.txt")
    write(tmp_path, "json.md")
    assert check_shadowing(tmp_path, importable_names()) == []


def test_empty_repo_fails(tmp_path: Path) -> None:
    assert check_shadowing(tmp_path, importable_names()) == [
        f"no top-level folders found under {tmp_path}"
    ]


def test_nothing_to_compare_against_fails(tmp_path: Path) -> None:
    write(tmp_path, "worker/x.txt")
    assert check_shadowing(tmp_path, []) == ["no importable names to compare against"]
