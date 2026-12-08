"""Command line.

    python -m app.cli reconcile --month 2026-09 --data data/sample --out out
    python -m app.cli generate --out data/sample

Exit codes for reconcile: 0 both bridges close; 1 a bridge does not close; 2 input refused.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from app.load import LoadError, load_bank, load_crm, load_processor
from app.periods import Month
from app.reconcile import reconcile
from app.report import render, write_exceptions
from app.synthetic import generate


def run_reconcile(month: Month, data: Path, out: Path) -> int:
    try:
        crm = load_crm(data / "crm.csv")
        processor = load_processor(data / "processor.csv")
        bank = load_bank(data / "bank.csv")
        result = reconcile(crm, processor, bank, month)
    except LoadError as refused:
        print("Input refused:", *refused.problems, sep="\n  ", file=sys.stderr)
        return 2
    except ValueError as refused:
        print(f"Input refused: {refused}", file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.md").write_text(render(result), encoding="utf-8")
    write_exceptions(out / "exceptions.csv", result)
    verdict = "closes" if result.closes else "DOES NOT CLOSE"
    print(f"{month}: {verdict}. Report: {out / 'report.md'}")
    return 0 if result.closes else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="export-reconciler")
    commands = parser.add_subparsers(dest="command", required=True)
    rec = commands.add_parser("reconcile", help="reconcile one month")
    rec.add_argument("--month", required=True, type=Month.parse, help="for example 2026-09")
    rec.add_argument("--data", required=True, type=Path, help="folder with the three CSVs")
    rec.add_argument("--out", required=True, type=Path)
    gen = commands.add_parser("generate", help="write a synthetic month with planted errors")
    gen.add_argument("--out", required=True, type=Path)
    gen.add_argument("--seed", type=int, default=7)
    args = parser.parse_args(argv)

    if args.command == "generate":
        args.out.mkdir(parents=True, exist_ok=True)
        generate(args.out, seed=args.seed)
        print(f"Synthetic month written to {args.out}")
        return 0
    return run_reconcile(args.month, args.data, args.out)


if __name__ == "__main__":
    sys.exit(main())
