"""Tests for the rules check (docs/rules/README.md)."""

from __future__ import annotations

from pathlib import Path

import pytest

from scripts.check_rules import ROOT, check, current_stage

CODE = "app/guard.py"
TEST = "app/tests/test_guard.py"


def write(root: Path, relative: str, text: str) -> None:
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def make_repo(root: Path, rules: str) -> Path:
    write(root, "docs/rules/core.yaml", rules)
    write(
        root,
        CODE,
        "def guard() -> None:\n    pass\n\n\n"
        "class Gate:\n    def open(self) -> None:\n        pass\n",
    )
    write(root, TEST, "def test_guard() -> None:\n    pass\n")
    return root


COMPLETE = f"""\
- id: BUD-01
  rule: A rule.
  stage: 0
  code: {CODE}::guard
  tests: [{TEST}::test_guard]
"""


def test_real_repo_passes() -> None:
    assert check(ROOT, current_stage(ROOT / "pyproject.toml")) == []


def test_missing_rules_folder_fails(tmp_path: Path) -> None:
    assert check(tmp_path, 0) == [f"no rule files found in {tmp_path / 'docs' / 'rules'}"]


def test_folder_without_yaml_fails(tmp_path: Path) -> None:
    write(tmp_path, "docs/rules/README.md", "# Rules")
    assert len(check(tmp_path, 0)) == 1


@pytest.mark.parametrize("text", ["", "[]\n", "# only a comment\n"])
def test_empty_rule_file_fails(tmp_path: Path, text: str) -> None:
    write(tmp_path, "docs/rules/core.yaml", text)
    assert check(tmp_path, 0) == ["core.yaml: must be a non-empty list of rules"]


def test_complete_rule_passes(tmp_path: Path) -> None:
    assert check(make_repo(tmp_path, COMPLETE), 1) == []


def test_stage_zero_counts_as_present(tmp_path: Path) -> None:
    rules = "- id: BUD-01\n  rule: A rule.\n  stage: 0\n"
    assert check(make_repo(tmp_path, rules), 0) == []


@pytest.mark.parametrize("missing", ["id", "rule", "stage"])
def test_missing_field_fails(tmp_path: Path, missing: str) -> None:
    fields = {"id": "BUD-01", "rule": "A rule.", "stage": "0"}
    del fields[missing]
    rules = "- " + "\n  ".join(f"{k}: {v}" for k, v in fields.items()) + "\n"
    assert any(f"missing {missing}" in e for e in check(make_repo(tmp_path, rules), 0))


@pytest.mark.parametrize("stage", ["one", "true", "1.5"])
def test_non_integer_stage_fails(tmp_path: Path, stage: str) -> None:
    rules = f"- id: BUD-01\n  rule: A rule.\n  stage: {stage}\n"
    assert check(make_repo(tmp_path, rules), 0) == ["BUD-01: stage must be an integer"]


def test_duplicate_id_fails(tmp_path: Path) -> None:
    assert "BUD-01: id is used more than once" in check(make_repo(tmp_path, COMPLETE * 2), 0)


def test_rule_of_current_stage_may_be_incomplete(tmp_path: Path) -> None:
    rules = "- id: BUD-01\n  rule: A rule.\n  stage: 1\n"
    assert check(make_repo(tmp_path, rules), 1) == []


def test_rule_of_finished_stage_must_be_complete(tmp_path: Path) -> None:
    rules = "- id: BUD-01\n  rule: A rule.\n  stage: 0\n"
    assert check(make_repo(tmp_path, rules), 1) == [
        "BUD-01: stage 0 is finished but no code is named",
        "BUD-01: stage 0 is finished but no tests are named",
    ]


@pytest.mark.parametrize(
    ("ref", "problem"),
    [
        ("app/nope.py", "app/nope.py does not exist"),
        (f"{CODE}::missing", f"{CODE}::missing: missing is not defined in {CODE}"),
        (
            "docs/rules/core.yaml::x",
            "docs/rules/core.yaml::x: only Python files can name a function",
        ),
        ("''", "empty or invalid reference ''"),
    ],
)
def test_broken_reference_fails(tmp_path: Path, ref: str, problem: str) -> None:
    rules = f"- id: BUD-01\n  rule: A rule.\n  stage: 1\n  code: {ref}\n"
    assert check(make_repo(tmp_path, rules), 0) == [f"BUD-01: {problem}"]


def test_named_reference_is_checked_before_its_stage(tmp_path: Path) -> None:
    rules = "- id: BUD-01\n  rule: A rule.\n  stage: 5\n  tests: [app/gone.py]\n"
    assert check(make_repo(tmp_path, rules), 0) == ["BUD-01: app/gone.py does not exist"]


def test_class_method_reference_passes(tmp_path: Path) -> None:
    rules = f"- id: BUD-01\n  rule: A rule.\n  stage: 1\n  code: {CODE}::Gate::open\n"
    assert check(make_repo(tmp_path, rules), 0) == []


def test_unknown_cited_id_fails(tmp_path: Path) -> None:
    make_repo(tmp_path, COMPLETE)
    write(tmp_path, "supabase/migrations/1_x.sql", "-- Rule QQQ-42 holds here.\n")
    assert check(tmp_path, 0) == [
        "QQQ-42: cited in supabase/migrations/1_x.sql but not in docs/rules"
    ]


def test_ids_cited_in_tests_are_ignored(tmp_path: Path) -> None:
    make_repo(tmp_path, COMPLETE)
    write(tmp_path, "app/tests/test_other.py", "# QQQ-42 is a made-up id\n")
    assert check(tmp_path, 0) == []


def test_current_stage_must_be_an_integer(tmp_path: Path) -> None:
    write(tmp_path, "pyproject.toml", '[tool.repo_checks]\ncurrent_stage = "zero"\n')
    with pytest.raises(ValueError, match="current_stage must be an integer"):
        current_stage(tmp_path / "pyproject.toml")


def test_current_stage_missing_fails(tmp_path: Path) -> None:
    write(tmp_path, "pyproject.toml", "[project]\nname = 'x'\n")
    with pytest.raises(ValueError, match="current_stage must be an integer"):
        current_stage(tmp_path / "pyproject.toml")
