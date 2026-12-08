"""End to end: a synthetic month with planted errors, through the command line."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from app import cli
from app.load import load_bank, load_crm, load_processor
from app.periods import Month
from app.reconcile import Result, reconcile
from app.report import ROUTINE, render
from app.synthetic import generate

SEPT = Month(2026, 9)
SAMPLE = Path(__file__).resolve().parents[2] / "data" / "sample"


def run(folder: Path) -> Result:
    return reconcile(
        load_crm(folder / "crm.csv"),
        load_processor(folder / "processor.csv"),
        load_bank(folder / "bank.csv"),
        SEPT,
    )


def found(result: Result) -> set[tuple[str, str]]:
    bridges = (result.crm_to_processor, result.processor_to_bank)
    diffs = [d for b in bridges for d in b.differences if d.reason not in ROUTINE]
    return {(d.reason, d.ref) for d in diffs + result.flags}


@pytest.mark.parametrize("seed", [7, 11, 2026])
def test_finds_exactly_the_planted_errors_and_closes(tmp_path: Path, seed: int) -> None:
    generate(tmp_path, SEPT, seed=seed)
    planted = {(p["reason"], p["ref"]) for p in json.loads((tmp_path / "planted.json").read_text())}
    result = run(tmp_path)
    assert len(planted) == 12
    assert found(result) == planted  # every planted error, and nothing else
    assert result.closes


def test_committed_sample_is_exactly_what_the_generator_writes(tmp_path: Path) -> None:
    generate(tmp_path, SEPT, seed=7)
    for name in ("crm.csv", "processor.csv", "bank.csv", "planted.json"):
        assert (tmp_path / name).read_bytes() == (SAMPLE / name).read_bytes(), name


def test_cli_writes_report_and_exits_0_when_both_bridges_close(tmp_path: Path) -> None:
    code = cli.main(
        ["reconcile", "--month", "2026-09", "--data", str(SAMPLE), "--out", str(tmp_path)]
    )
    assert code == 0
    assert "Both bridges close to the cent" in (tmp_path / "report.md").read_text()
    rows = (tmp_path / "exceptions.csv").read_text().splitlines()
    assert rows[0] == "bridge,reason,reference,effect_eur,note"


def test_cli_exits_2_and_writes_nothing_when_input_is_refused(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    for name in ("crm.csv", "processor.csv", "bank.csv"):
        (data / name).write_text("")
    out = tmp_path / "out"
    assert (
        cli.main(["reconcile", "--month", "2026-09", "--data", str(data), "--out", str(out)]) == 2
    )
    assert not out.exists()


def test_cli_exits_1_and_report_says_so_when_a_bridge_does_not_close(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    good = run(SAMPLE)
    broken = replace(good.processor_to_bank, end=good.processor_to_bank.end + Decimal("0.01"))
    monkeypatch.setattr(cli, "reconcile", lambda *_: replace(good, processor_to_bank=broken))
    code = cli.main(
        ["reconcile", "--month", "2026-09", "--data", str(SAMPLE), "--out", str(tmp_path)]
    )
    assert code == 1
    report = (tmp_path / "report.md").read_text()
    assert "Do not book this month yet" in report
    assert "| Unexplained (**does not close**) | | 0.01 |" in report


def test_report_on_the_sample_matches_the_committed_one() -> None:
    committed = Path(__file__).resolve().parents[2] / "docs" / "sample-output" / "report.md"
    assert render(run(SAMPLE)) == committed.read_text(encoding="utf-8")
