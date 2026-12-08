"""Rule REC-01: every difference is named and both bridges close to the cent."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from app.load import BankLine, CrmPayment, ProcessorTxn
from app.periods import Month
from app.reconcile import Bridge, Difference, crm_to_processor, processor_to_bank, reconcile

SEPT = Month(2026, 9)
D = Decimal


def crm(record_id: str, ref: str, amount: str, day: int = 10) -> CrmPayment:
    return CrmPayment(0, record_id, date(2026, 9, day), D(amount), "payer", ref)


def charge(
    id_: str, gross: str, fee: str = "0", payout: str | None = "po_1", when: datetime | None = None
) -> ProcessorTxn:
    created = when or datetime(2026, 9, 10, 12, tzinfo=UTC)
    return ProcessorTxn(
        0, id_, created, "charge", D(gross), D(fee), D(gross) - D(fee), payout, None
    )


def refund(id_: str, of: str, gross: str, payout: str | None = "po_1") -> ProcessorTxn:
    when = datetime(2026, 9, 20, 12, tzinfo=UTC)
    return ProcessorTxn(0, id_, when, "refund", D(gross), D(0), D(gross), payout, of)


def bank(amount: str, description: str, line: int = 2) -> BankLine:
    ref = description.split()[-1] if "po_" in description else None
    return BankLine(line, date(2026, 9, 25), D(amount), description, ref)


def reasons(bridge: Bridge) -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for d in bridge.differences:
        found.setdefault(d.reason, []).append(d.ref)
    return found


def test_clean_month_has_no_differences_and_closes() -> None:
    bridge = crm_to_processor([crm("R1", "ch_1", "10.00")], [charge("ch_1", "10.00")], SEPT)
    assert bridge.differences == []
    assert bridge.closes


def test_each_crm_processor_difference_is_named_and_the_bridge_closes() -> None:
    payments = [
        crm("R1", "ch_1", "10.00"),
        crm("R2", "ch_2", "20.00"),  # amount differs
        crm("R3", "ch_3", "30.00"),  # missing in processor
        crm("R4", "ch_1", "10.00"),  # duplicate of R1
    ]
    charges = [
        charge("ch_1", "10.00"),
        charge("ch_2", "25.00"),
        charge("ch_4", "40.00"),  # missing in CRM
        charge("ch_5", "50.00", when=datetime(2026, 9, 30, 23, 30, tzinfo=UTC)),  # 1 Oct, Lisbon
    ]
    bridge = crm_to_processor(payments, charges, SEPT)
    assert reasons(bridge) == {
        "duplicate_in_crm": ["R4"],
        "amount_differs": ["ch_2"],
        "missing_in_processor": ["R3"],
        "missing_in_crm": ["ch_4"],
        "other_month": ["ch_5"],
    }
    assert (bridge.start, bridge.end) == (D("70.00"), D("125.00"))
    assert bridge.closes


def test_each_payout_difference_is_named_and_the_bridge_closes() -> None:
    txns = [
        charge("ch_1", "100.00", fee="2.00", payout="po_1"),
        refund("re_1", "ch_1", "-10.00", payout="po_1"),  # po_1 expects 88.00
        charge("ch_2", "50.00", fee="1.00", payout="po_2"),  # po_2 expects 49.00, not in bank
        charge("ch_3", "30.00", fee="1.00", payout="po_3"),  # po_3 expects 29.00
        charge("ch_4", "20.00", fee="0.50", payout=None),  # not paid out yet
    ]
    lines = [
        bank("88.00", "PAYOUT po_1", 2),
        bank("28.00", "PAYOUT po_3", 3),  # one euro short
        bank("-5.00", "BANK FEE", 4),  # unknown line
    ]
    bridge = processor_to_bank(txns, lines)
    assert reasons(bridge) == {
        "not_paid_out_yet": ["ch_4"],
        "unknown_bank_line": ["bank line 4"],
        "payout_missing_in_bank": ["po_2"],
        "payout_amount_differs": ["po_3"],
    }
    assert bridge.closes


def test_same_payout_twice_in_the_bank_is_an_unknown_line() -> None:
    lines = [bank("10.00", "PAYOUT po_1", 2), bank("10.00", "PAYOUT po_1", 3)]
    bridge = processor_to_bank([charge("ch_1", "10.00")], lines)
    assert reasons(bridge) == {"unknown_bank_line": ["bank line 3"]}
    assert bridge.closes


def test_refund_of_a_counted_charge_is_flagged() -> None:
    result = reconcile(
        [crm("R1", "ch_1", "10.00")],
        [charge("ch_1", "10.00"), refund("re_1", "ch_1", "-10.00")],
        [bank("0.00", "PAYOUT po_1")],
        SEPT,
    )
    assert [(f.reason, f.ref) for f in result.flags] == [("refunded_still_counted", "R1")]
    assert result.closes


def test_empty_exports_give_a_closed_bridge_of_zero() -> None:
    bridge = crm_to_processor([], [], SEPT)
    assert (bridge.start, bridge.end, bridge.differences) == (D(0), D(0), [])
    assert bridge.closes


def test_a_bridge_with_an_unexplained_cent_does_not_close() -> None:
    bridge = Bridge("a", D("10.00"), "b", D("10.01"), [])
    assert bridge.unexplained == D("0.01")
    assert not bridge.closes
    bridge.differences.append(Difference("amount_differs", D("0.01"), "x"))
    assert bridge.closes


def test_crm_payment_outside_the_month_is_refused() -> None:
    late = crm("R1", "ch_1", "10.00")
    early = CrmPayment(7, "R2", date(2026, 8, 31), D("5.00"), "payer", "ch_2")
    with pytest.raises(ValueError, match=r"outside 2026-09 \(lines 7\)"):
        reconcile([late, early], [], [], SEPT)
