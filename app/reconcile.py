"""Matching and the two bridges (rule REC-01).

Bridge 1, CRM to processor: the CRM's total for the month, plus or minus every named
difference, must equal the total of charges in the processor's export.
Bridge 2, processor to bank: the processor's net (after fees and refunds), minus what is not
paid out yet, plus or minus every named payout difference, must equal the bank's total.

If either bridge is off by even one cent, the result does not close and the run fails.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from decimal import Decimal

from app.load import BankLine, CrmPayment, ProcessorTxn
from app.money import total
from app.periods import Month, local_date

# Reason -> label shown in the report, in bridge order.
REASONS = {
    "missing_in_processor": "In the CRM, not in the processor",
    "missing_in_crm": "In the processor, not in the CRM",
    "amount_differs": "Amount differs",
    "duplicate_in_crm": "Recorded twice in the CRM",
    "other_month": "Next or previous month in Lisbon time",
    "not_paid_out_yet": "Not paid out yet",
    "payout_missing_in_bank": "Payout not in the bank statement",
    "unknown_bank_line": "Bank line with no matching payout",
    "payout_amount_differs": "Payout amount differs from the bank",
    "refunded_still_counted": "Refunded, still counted in the CRM",
}


@dataclass(frozen=True)
class Difference:
    reason: str
    effect: Decimal  # how this difference moves the bridge, in euros
    ref: str  # the record, transaction, payout or bank line it concerns
    note: str = ""


@dataclass
class Bridge:
    start_label: str
    start: Decimal
    end_label: str
    end: Decimal
    differences: list[Difference] = field(default_factory=list)

    @property
    def unexplained(self) -> Decimal:
        return self.end - self.start - total(d.effect for d in self.differences)

    @property
    def closes(self) -> bool:
        """Rule REC-01: the bridge closes to the cent, with nothing left unexplained."""
        return self.unexplained == 0


@dataclass
class Result:
    month: Month
    crm_to_processor: Bridge
    processor_to_bank: Bridge
    flags: list[Difference]  # worth acting on, but not part of either bridge

    @property
    def closes(self) -> bool:
        return self.crm_to_processor.closes and self.processor_to_bank.closes


def reconcile(
    crm: list[CrmPayment], processor: list[ProcessorTxn], bank: list[BankLine], month: Month
) -> Result:
    """Rule REC-01: build both bridges for the month."""
    outside = [p for p in crm if not month.contains(p.day)]
    if outside:
        lines = ", ".join(str(p.line) for p in outside)
        raise ValueError(f"crm.csv has payments outside {month} (lines {lines})")
    return Result(
        month,
        crm_to_processor(crm, processor, month),
        processor_to_bank(processor, bank),
        refunded_still_counted(crm, processor),
    )


def crm_to_processor(crm: list[CrmPayment], processor: list[ProcessorTxn], month: Month) -> Bridge:
    charges = {t.id: t for t in processor if t.type == "charge"}
    by_ref: dict[str, list[CrmPayment]] = defaultdict(list)
    for payment in crm:
        by_ref[payment.processor_ref].append(payment)

    diffs: list[Difference] = []
    for ref, payments in by_ref.items():
        first, *copies = payments
        diffs += [
            Difference(
                "duplicate_in_crm", -c.amount, c.record_id, f"same charge as {first.record_id}"
            )
            for c in copies
        ]
        charge = charges.get(ref)
        if charge is None:
            diffs.append(Difference("missing_in_processor", -first.amount, first.record_id))
        elif charge.gross != first.amount:
            note = f"CRM {first.amount}, processor {charge.gross}"
            diffs.append(Difference("amount_differs", charge.gross - first.amount, ref, note))

    for charge in charges.values():
        if charge.id in by_ref:
            continue
        day = local_date(charge.created)
        if month.contains(day):
            diffs.append(Difference("missing_in_crm", charge.gross, charge.id))
        else:
            diffs.append(Difference("other_month", charge.gross, charge.id, f"{day} in Lisbon"))

    return Bridge(
        f"CRM payments, {month}",
        total(p.amount for p in crm),
        "Processor charges in its export",
        total(c.gross for c in charges.values()),
        diffs,
    )


def processor_to_bank(processor: list[ProcessorTxn], bank: list[BankLine]) -> Bridge:
    expected: dict[str, Decimal] = defaultdict(Decimal)
    diffs: list[Difference] = []
    for txn in processor:
        if txn.payout_id is None:
            diffs.append(Difference("not_paid_out_yet", -txn.net, txn.id))
        else:
            expected[txn.payout_id] += txn.net

    received: dict[str, BankLine] = {}
    for line in bank:
        if line.payout_id in expected and line.payout_id not in received:
            received[line.payout_id] = line
        else:
            diffs.append(
                Difference(
                    "unknown_bank_line", line.amount, f"bank line {line.line}", line.description
                )
            )

    for payout_id, amount in expected.items():
        got = received.get(payout_id)
        if got is None:
            diffs.append(Difference("payout_missing_in_bank", -amount, payout_id))
        elif got.amount != amount:
            note = f"expected {amount}, bank {got.amount}"
            diffs.append(Difference("payout_amount_differs", got.amount - amount, payout_id, note))

    return Bridge(
        "Processor net, after fees and refunds",
        total(t.net for t in processor),
        "Bank statement",
        total(line.amount for line in bank),
        diffs,
    )


def refunded_still_counted(
    crm: list[CrmPayment], processor: list[ProcessorTxn]
) -> list[Difference]:
    """Refunds of charges the CRM still counts in full: money the CRM thinks it kept."""
    counted = {p.processor_ref: p for p in crm}
    return [
        Difference(
            "refunded_still_counted",
            t.gross,
            counted[t.source_id].record_id,
            f"refund {t.id} of {t.source_id}",
        )
        for t in processor
        if t.type == "refund" and t.source_id in counted
    ]
