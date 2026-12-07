"""No private file or secret can be committed (rule REP-02).

Two layers, both tested in a throwaway git repo that uses this repo's real patterns:
1. .gitignore keeps personal files out of `git add`.
2. The pre-commit hooks no-personal-files and no-env-files block them even when force-added.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
GUARD_HOOKS = ("no-personal-files", "no-env-files")

PERSONAL = [
    "private/anything.md",
    "private/notes/client.md",
    ".env",
    ".env.local",
    "app/.env",
]
ALLOWED = [
    ".env.example",
    "README.md",
    "docs/notes.md",
    "app/private_helpers.py",
]


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


def guard_hooks() -> list[dict[str, Any]]:
    """The guard hooks exactly as configured in this repo's .pre-commit-config.yaml."""
    config = yaml.safe_load((ROOT / ".pre-commit-config.yaml").read_text(encoding="utf-8"))
    hooks = [
        hook
        for repo in config["repos"]
        if repo["repo"] == "local"
        for hook in repo["hooks"]
        if hook["id"] in GUARD_HOOKS
    ]
    return hooks


@pytest.fixture(scope="module")
def shared_repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One repo with the guards installed; building it per test is slow."""
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    base = tmp_path_factory.mktemp("guard")
    work = base / "work"
    assert git(base, "init", "-q", "-b", "main", str(work)).returncode == 0
    shutil.copy(ROOT / ".gitignore", work / ".gitignore")
    config = {"repos": [{"repo": "local", "hooks": guard_hooks()}]}
    (work / ".pre-commit-config.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    for args in (
        ("config", "user.email", "test@example.invalid"),
        ("config", "user.name", "Test"),
        ("add", "."),
        ("commit", "-q", "-m", "init"),
    ):
        result = git(work, *args)
        assert result.returncode == 0, result.stderr
    install = subprocess.run(
        [sys.executable, "-m", "pre_commit", "install", "-t", "pre-commit"],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
    )
    assert install.returncode == 0, install.stderr
    return work


@pytest.fixture
def repo(shared_repo: Path) -> Path:
    """The shared repo, back at its first commit with every untracked file removed."""
    root = git(shared_repo, "rev-list", "--max-parents=0", "HEAD").stdout.strip()
    for args in (("reset", "-q", "--hard", root), ("clean", "-q", "-fdx")):
        assert git(shared_repo, *args).returncode == 0
    assert git(shared_repo, "status", "--porcelain").stdout == ""
    return shared_repo


def make(repo: Path, relative: str) -> None:
    path = repo / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("placeholder\n", encoding="utf-8")


def test_both_guard_hooks_are_configured() -> None:
    assert sorted(hook["id"] for hook in guard_hooks()) == sorted(GUARD_HOOKS)


def test_guard_hooks_run_at_commit() -> None:
    for hook in guard_hooks():
        assert hook.get("stages", ["pre-commit"]) == ["pre-commit"]
        assert hook["language"] == "fail"


@pytest.mark.parametrize("relative", PERSONAL)
def test_personal_file_is_ignored(repo: Path, relative: str) -> None:
    make(repo, relative)
    assert git(repo, "check-ignore", "-q", relative).returncode == 0


@pytest.mark.parametrize("relative", PERSONAL)
def test_force_added_personal_file_is_blocked(repo: Path, relative: str) -> None:
    make(repo, relative)
    assert git(repo, "add", "-f", relative).returncode == 0
    result = git(repo, "commit", "-m", "try to commit a personal file")
    assert result.returncode != 0, f"{relative} was committed"
    assert git(repo, "log", "--oneline").stdout.count("\n") == 1


@pytest.mark.parametrize("relative", ALLOWED)
def test_public_file_is_not_ignored(repo: Path, relative: str) -> None:
    make(repo, relative)
    assert git(repo, "check-ignore", "-q", relative).returncode == 1


def test_public_files_commit(repo: Path) -> None:
    for relative in ALLOWED:
        make(repo, relative)
    assert git(repo, "add", *ALLOWED).returncode == 0
    result = git(repo, "commit", "-m", "public files")
    assert result.returncode == 0, result.stdout + result.stderr
