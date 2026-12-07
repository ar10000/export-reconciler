"""Check that rules trace to code and tests (docs/rules/README.md).

- Every rule has an id, a rule text and a stage; ids are unique.
- Every rule from a finished stage (stage < current_stage) names code and tests.
- Every code or test reference that is named exists: a file, and for Python an optional
  `::name` or `::Class::name` defined in it.
- Every rule id cited in source (outside tests) exists.

`current_stage` is the stage being built, from [tool.repo_checks] in pyproject.toml. Moving it
to the next stage closes the current one, and fails while any of its rules is incomplete.
Run: python scripts/check_rules.py
"""

from __future__ import annotations

import ast
import re
import sys
import tomllib
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
RULE_ID = re.compile(r"\b[A-Z]{3}-\d{2}\b")
SOURCE_DIRS = ("app", "scripts", "supabase")
SOURCE_SUFFIXES = frozenset({".py", ".sql"})


def current_stage(pyproject: Path) -> int:
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    stage = data.get("tool", {}).get("repo_checks", {}).get("current_stage")
    if not isinstance(stage, int) or isinstance(stage, bool):
        raise ValueError(f"{pyproject.name}: [tool.repo_checks] current_stage must be an integer")
    return stage


def load_rules(folder: Path) -> tuple[list[dict[str, Any]], list[str]]:
    files = sorted(folder.glob("*.yaml")) if folder.is_dir() else []
    if not files:
        return [], [f"no rule files found in {folder}"]
    rules: list[dict[str, Any]] = []
    errors: list[str] = []
    for path in files:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        if not isinstance(data, list) or not data:
            errors.append(f"{path.name}: must be a non-empty list of rules")
            continue
        for entry in data:
            if not isinstance(entry, dict):
                errors.append(f"{path.name}: every rule must be a mapping")
                continue
            rules.append(entry)
    return rules, errors


def defined_names(tree: ast.Module) -> set[str]:
    """Top-level functions and classes, plus Class::method for their methods."""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            names.add(node.name)
        if isinstance(node, ast.ClassDef):
            for child in node.body:
                if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef):
                    names.add(f"{node.name}::{child.name}")
    return names


def check_reference(ref: object, root: Path) -> str | None:
    if not isinstance(ref, str) or not ref.strip():
        return f"empty or invalid reference {ref!r}"
    path_part, _, name = ref.partition("::")
    path = root / path_part
    if not path.is_file():
        return f"{path_part} does not exist"
    if name:
        if path.suffix != ".py":
            return f"{ref}: only Python files can name a function"
        tree = ast.parse(path.read_text(encoding="utf-8"))
        if name not in defined_names(tree):
            return f"{ref}: {name} is not defined in {path_part}"
    return None


def as_refs(value: object) -> list[object]:
    if value is None:
        return []
    return list(value) if isinstance(value, list) else [value]


def check_rule(rule: dict[str, Any], stage_now: int, root: Path) -> list[str]:
    rule_id = rule.get("id")
    label = rule_id if isinstance(rule_id, str) else "<no id>"
    # stage 0 is falsy, so test for presence, not truthiness.
    errors = [
        f"{label}: missing {key}"
        for key in ("id", "rule", "stage")
        if rule.get(key) is None or (key != "stage" and not str(rule[key]).strip())
    ]
    if errors:
        return errors
    if not isinstance(rule["stage"], int) or isinstance(rule["stage"], bool):
        return [f"{label}: stage must be an integer"]
    code, tests = as_refs(rule.get("code")), as_refs(rule.get("tests"))
    if rule["stage"] < stage_now:
        if not code:
            errors.append(f"{label}: stage {rule['stage']} is finished but no code is named")
        if not tests:
            errors.append(f"{label}: stage {rule['stage']} is finished but no tests are named")
    for ref in code + tests:
        problem = check_reference(ref, root)
        if problem:
            errors.append(f"{label}: {problem}")
    return errors


def cited_ids(root: Path) -> dict[str, set[str]]:
    """Rule ids cited in source files outside tests, mapped to the files citing them."""
    cited: dict[str, set[str]] = {}
    for folder in SOURCE_DIRS:
        for path in sorted((root / folder).rglob("*")):
            relative = path.relative_to(root)
            if path.suffix not in SOURCE_SUFFIXES or "tests" in relative.parts:
                continue
            for rule_id in RULE_ID.findall(path.read_text(encoding="utf-8")):
                cited.setdefault(rule_id, set()).add(str(relative))
    return cited


def check(root: Path, stage_now: int) -> list[str]:
    rules, errors = load_rules(root / "docs" / "rules")
    ids = [str(r["id"]) for r in rules if r.get("id") is not None]
    errors += [
        f"{i}: id is used more than once" for i in sorted({i for i in ids if ids.count(i) > 1})
    ]
    for rule in rules:
        errors += check_rule(rule, stage_now, root)
    known = set(ids)
    for rule_id, files in sorted(cited_ids(root).items()):
        if rule_id not in known:
            errors.append(f"{rule_id}: cited in {', '.join(sorted(files))} but not in docs/rules")
    return errors


if __name__ == "__main__":
    problems = check(ROOT, current_stage(ROOT / "pyproject.toml"))
    for problem in problems:
        print(problem)
    sys.exit(1 if problems else 0)
