"""Repo structure checks (CLAUDE.md, Stack and layout).

1. Module boundaries: the folders in MODULES never import each other, except through the
   packages listed in SHARED. Fails if it finds no Python files to check. Add a folder to
   MODULES when you split the code into parts that must stay independent.
2. No shadowing: no top-level folder or .py file is named like an installed package, a
   standard-library module, or a dependency we plan to add (PLANNED). Python could import
   ours instead of theirs.
Run: python scripts/check_architecture.py
"""

from __future__ import annotations

import ast
import sys
from collections.abc import Iterable
from importlib.metadata import packages_distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODULES: tuple[str, ...] = ("app",)
SHARED: frozenset[str] = frozenset()
# Dependencies coming in a later stage; remove a name once it is installed.
PLANNED: frozenset[str] = frozenset()


def imported_roots(tree: ast.Module) -> set[str]:
    """Top-level names of absolute imports in a module."""
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.add(node.module.split(".")[0])
    return roots


def check_boundaries(root: Path, modules: tuple[str, ...] = MODULES) -> list[str]:
    errors: list[str] = []
    checked = 0
    for module in modules:
        others = set(modules) - {module} - SHARED
        for path in sorted((root / module).rglob("*.py")):
            checked += 1
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for name in sorted(imported_roots(tree) & others):
                errors.append(f"{path.relative_to(root)}: imports {name}/, another module")
    if checked == 0:
        return [f"no Python files found in {', '.join(modules)} under {root}"]
    return errors


def importable_names() -> frozenset[str]:
    """Names Python could import from outside this repo."""
    return frozenset(packages_distributions()) | sys.stdlib_module_names | PLANNED


def top_level_names(root: Path) -> list[str]:
    entries = (p for p in root.iterdir() if not p.name.startswith((".", "_")))
    return sorted(p.stem for p in entries if p.is_dir() or p.suffix == ".py")


def check_shadowing(root: Path, taken: Iterable[str]) -> list[str]:
    taken = frozenset(taken)
    if not taken:
        return ["no importable names to compare against"]
    names = top_level_names(root)
    if not names:
        return [f"no top-level folders found under {root}"]
    return [f"{n}/ shadows the installed or planned package {n}" for n in names if n in taken]


def check(root: Path) -> list[str]:
    return check_boundaries(root) + check_shadowing(root, importable_names())


if __name__ == "__main__":
    problems = check(ROOT)
    for problem in problems:
        print(problem)
    sys.exit(1 if problems else 0)
