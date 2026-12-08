"""Rule REC-02: a file loads completely or is refused with every problem listed."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from app.load import LoadError, load_bank, load_crm, load_processor

CRM_HEADER = "record_id,date,amount,currency,payer,processor_ref\n"
PROC_HEADER = "id,created,type,gross,fee,net,currency,payout_id,source_id\n"
BANK_HEADER = "date,amount,description\n"


def write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_crm_loads_eu_amounts_and_day_first_dates(tmp_path: Path) -> None:
    path = write(tmp_path, "crm.csv", CRM_HEADER + 'R1,01/09/2026,"1.234,56",EUR,Ana,ch_1\n')
    [payment] = load_crm(path)
    assert payment.day == date(2026, 9, 1)
    assert payment.amount == Decimal("1234.56")
    assert payment.processor_ref == "ch_1"


def test_processor_loads_utc_timestamps_and_refunds(tmp_path: Path) -> None:
    rows = (
        "ch_1,2026-09-30T23:30:00Z,charge,50.00,1.00,49.00,EUR,po_1,\n"
        "re_1,2026-09-30T10:00:00+00:00,refund,-20.00,0.00,-20.00,EUR,,ch_1\n"
    )
    charge, refund = load_processor(write(tmp_path, "processor.csv", PROC_HEADER + rows))
    assert charge.created == datetime(2026, 9, 30, 23, 30, tzinfo=UTC)
    assert charge.payout_id == "po_1"
    assert refund.payout_id is None
    assert refund.source_id == "ch_1"


def test_bank_finds_payout_reference_in_description(tmp_path: Path) -> None:
    rows = '2026-09-03,"1.049,00",STRIPE PAYOUT po_7Ab9 REF 1\n2026-09-04,"-12,00",BANK FEE\n'
    payout, fee = load_bank(write(tmp_path, "bank.csv", BANK_HEADER + rows))
    assert payout.payout_id == "po_7Ab9"
    assert payout.amount == Decimal("1049.00")
    assert fee.payout_id is None


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "file is empty"),
        (CRM_HEADER, "header but no rows"),
        ("record_id,date,amount\nR1,01/09/2026,1\n", "missing column(s) currency, payer"),
    ],
)
def test_empty_and_incomplete_files_are_refused(tmp_path: Path, text: str, message: str) -> None:
    with pytest.raises(LoadError, match=message.replace("(", r"\(").replace(")", r"\)")):
        load_crm(write(tmp_path, "crm.csv", text))


def test_every_problem_is_reported_not_just_the_first(tmp_path: Path) -> None:
    rows = (
        'R1,2026-09-01,"1,234.56",EUR,Ana,ch_1\n'  # US date and US amount in an EU file
        "R2,02/09/2026,,USD,Bo,\n"  # blank amount, other currency, blank ref
        'R3,03/09/2026,"10,00",EUR,Cy,ch_3\n'  # fine
    )
    with pytest.raises(LoadError) as refused:
        load_crm(write(tmp_path, "crm.csv", CRM_HEADER + rows))
    problems = refused.value.problems
    assert len(problems) == 5
    assert any("line 2: date '2026-09-01'" in p for p in problems)
    assert any("line 2: amount:" in p for p in problems)
    assert any("line 3: amount is blank" in p for p in problems)
    assert any("line 3: currency 'USD'" in p for p in problems)
    assert any("line 3: processor_ref is blank" in p for p in problems)
    assert not any("line 4" in p for p in problems)


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("ch_1,2026-09-30T23:30:00,charge,50.00,1.00,49.00,EUR,po_1,", "has no timezone"),
        ("ch_1,2026-09-30T23:30:00Z,charge,50.00,1.00,48.00,EUR,po_1,", "is not gross"),
        ("ch_1,2026-09-30T23:30:00Z,refund,-5.00,0.00,-5.00,EUR,,", "must have a negative"),
        ("ch_1,2026-09-30T23:30:00Z,payout,5.00,0.00,5.00,EUR,,", "not charge or refund"),
        ("ch_1,2026-09-30T23:30:00Z,charge,-5.00,0.00,-5.00,EUR,,", "positive gross"),
    ],
)
def test_processor_rows_that_cannot_be_true_are_refused(
    tmp_path: Path, row: str, message: str
) -> None:
    with pytest.raises(LoadError, match=message):
        load_processor(write(tmp_path, "processor.csv", PROC_HEADER + row + "\n"))


def test_repeated_ids_are_refused(tmp_path: Path) -> None:
    row = "ch_1,2026-09-01T10:00:00Z,charge,5.00,0.00,5.00,EUR,,\n"
    with pytest.raises(LoadError, match="'ch_1' appears more than once"):
        load_processor(write(tmp_path, "processor.csv", PROC_HEADER + row + row))
    crm = 'R1,01/09/2026,"5,00",EUR,Ana,ch_1\n'
    with pytest.raises(LoadError, match="record_id 'R1' appears more than once"):
        load_crm(write(tmp_path, "crm.csv", CRM_HEADER + crm + crm))


def test_same_processor_ref_twice_in_crm_loads_because_it_is_a_finding(tmp_path: Path) -> None:
    rows = 'R1,01/09/2026,"5,00",EUR,Ana,ch_1\nR2,01/09/2026,"5,00",EUR,Ana,ch_1\n'
    assert len(load_crm(write(tmp_path, "crm.csv", CRM_HEADER + rows))) == 2


def test_crm_refund_or_zero_line_is_refused(tmp_path: Path) -> None:
    rows = 'R1,01/09/2026,"-5,00",EUR,Ana,ch_1\nR2,01/09/2026,"0,00",EUR,Bo,ch_2\n'
    with pytest.raises(LoadError) as refused:
        load_crm(write(tmp_path, "crm.csv", CRM_HEADER + rows))
    assert len(refused.value.problems) == 2
    assert all("must be positive" in p for p in refused.value.problems)
