"""Tests for the pre-push guard (rule REP-01)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scripts.block_main_push import blocked_reason

SCRIPT = Path(__file__).resolve().parents[1] / "block_main_push.py"


@pytest.mark.parametrize("target", ["refs/heads/main", "main", " refs/heads/main\n"])
def test_main_is_blocked(target: str) -> None:
    assert blocked_reason(target) is not None


@pytest.mark.parametrize("target", [None, "", "   "])
def test_unknown_target_is_blocked(target: str | None) -> None:
    assert blocked_reason(target) is not None


@pytest.mark.parametrize(
    "target", ["refs/heads/stage0/local-guards", "refs/heads/maintenance", "refs/heads/x/main"]
)
def test_other_branches_pass(target: str) -> None:
    assert blocked_reason(target) is None


def git(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=cwd,
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.fixture
def repo_with_hook(tmp_path: Path) -> Path:
    """A repo with only this hook installed through pre-commit, and a bare remote."""
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    remote = tmp_path / "remote.git"
    work = tmp_path / "work"
    assert git(tmp_path, "init", "-q", "--bare", str(remote)).returncode == 0
    assert git(tmp_path, "init", "-q", "-b", "main", str(work)).returncode == 0
    config = f"""\
repos:
  - repo: local
    hooks:
      - id: no-push-to-main
        name: block pushes to main
        entry: {sys.executable} {SCRIPT}
        language: system
        stages: [pre-push]
        pass_filenames: false
        always_run: true
"""
    (work / ".pre-commit-config.yaml").write_text(config, encoding="utf-8")
    for args in (
        ("config", "user.email", "test@example.invalid"),
        ("config", "user.name", "Test"),
        ("remote", "add", "origin", str(remote)),
        ("add", "."),
        ("commit", "-q", "-m", "init"),
    ):
        assert git(work, *args).returncode == 0
    install = subprocess.run(
        [sys.executable, "-m", "pre_commit", "install", "-t", "pre-push"],
        cwd=work,
        capture_output=True,
        text=True,
        check=False,
    )
    assert install.returncode == 0, install.stderr
    return work


def test_real_push_to_main_is_blocked(repo_with_hook: Path) -> None:
    result = git(repo_with_hook, "push", "origin", "main")
    assert result.returncode != 0
    assert "pushing to main is blocked" in result.stdout + result.stderr


def test_real_push_of_branch_to_main_is_blocked(repo_with_hook: Path) -> None:
    git(repo_with_hook, "switch", "-q", "-c", "feature")
    result = git(repo_with_hook, "push", "origin", "feature:main")
    assert result.returncode != 0


def test_real_push_of_branch_passes(repo_with_hook: Path) -> None:
    git(repo_with_hook, "switch", "-q", "-c", "feature")
    result = git(repo_with_hook, "push", "origin", "feature")
    assert result.returncode == 0, result.stdout + result.stderr
