"""Synthetic month of payments with known, planted errors.

Writes crm.csv, processor.csv and bank.csv in the formats app/load.py declares, plus
planted.json: the answer key the reconciliation must reproduce exactly. Everything is
fictional and seeded, so the same seed always gives the same files.
"""

from __future__ import annotations

import csv
import json
import random
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from app.periods import ORG_TIMEZONE, Month

PRICES = [Decimal(p) for p in ("5", "10", "15", "20", "25", "35", "50", "75", "100", "150", "250")]
FEE_RATE, FEE_FIXED = Decimal("0.015"), Decimal("0.25")
SEPTEMBER = Month(2026, 9)
NAMES = ["Ana", "Bruno", "Carla", "Diogo", "Eva", "Filipe", "Graça", "Hugo", "Inês", "João"]


@dataclass
class Charge:
    id: str
    created: datetime
    gross: Decimal
    payout_id: str | None = None

    @property
    def fee(self) -> Decimal:
        return (self.gross * FEE_RATE + FEE_FIXED).quantize(Decimal("0.01"), ROUND_HALF_UP)


@dataclass
class CrmRow:
    record_id: str
    charge: Charge
    amount: Decimal


def _eu(amount: Decimal) -> str:
    """1234.5 -> '1.234,50' (the CRM's and the bank's format)."""
    return f"{amount:,.2f}".replace(",", " ").replace(".", ",").replace(" ", ".")


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _days(month: Month) -> list[date]:
    first = date(month.year, month.month, 1)
    return [first + timedelta(n) for n in range(31) if (first + timedelta(n)).month == month.month]


def _charges(rng: random.Random, month: Month, count: int) -> list[Charge]:
    days = _days(month)
    charges = []
    for n in range(count):
        local = datetime.combine(rng.choice(days), time(rng.randint(7, 22), rng.randint(0, 59)))
        created = local.replace(tzinfo=ORG_TIMEZONE).astimezone(UTC)
        gross = rng.choice(PRICES) + (
            Decimal(rng.randint(0, 99)) / 100 if rng.random() < 0.2 else 0
        )
        charges.append(Charge(f"ch_{n + 1:04d}", created, gross))
    return sorted(charges, key=lambda c: c.created)


def generate(out: Path, month: Month = SEPTEMBER, seed: int = 7, count: int = 1000) -> None:
    rng = random.Random(seed)  # noqa: S311 (synthetic data, not security)
    charges = _charges(rng, month, count)
    planted: list[dict[str, str]] = []

    def plant(reason: str, ref: str) -> None:
        planted.append({"reason": reason, "ref": ref})

    # CRM rows: one per charge, in Lisbon dates.
    crm = [CrmRow(f"R{n + 1:04d}", c, c.gross) for n, c in enumerate(charges)]

    def clean() -> list[CrmRow]:
        return [r for r in crm if r.amount == r.charge.gross and r.charge in charges]

    # Errors between CRM and processor.
    for row in rng.sample(crm, 2):
        row.amount += Decimal(10)  # typed by hand, ten euros too much
        plant("amount_differs", row.charge.id)
    for row in rng.sample(clean(), 2):
        crm.remove(row)
        plant("missing_in_crm", row.charge.id)
    for row in rng.sample(clean(), 2):
        charges.remove(row.charge)
        plant("missing_in_processor", row.record_id)
    twice = rng.choice(clean())
    crm.insert(crm.index(twice) + 1, CrmRow("R9001", twice.charge, twice.amount))
    plant("duplicate_in_crm", "R9001")

    # A late charge on the last evening: still this month in UTC, next month in Lisbon.
    last_day = _days(month)[-1]
    late_utc = datetime.combine(last_day, time(23, 40), tzinfo=UTC)
    charges.append(Charge("ch_late", late_utc, Decimal("40")))
    plant("other_month", "ch_late")

    # One refund of a charge the CRM keeps counting.
    refunded = rng.choice([r for r in clean() if r.charge is not twice.charge])
    refund_of = refunded.charge
    plant("refunded_still_counted", refunded.record_id)

    payouts = _assign_payouts(charges, month)
    refund_moment = refund_of.created + timedelta(days=1)
    refund = Charge("re_0001", refund_moment, -refund_of.gross, refund_of.payout_id)

    _write_crm(out / "crm.csv", crm)
    _write_processor(out / "processor.csv", charges, refund, refund_of.id)
    bank_planted = _write_bank(out / "bank.csv", rng, [*charges, refund], payouts)
    planted += bank_planted
    (out / "planted.json").write_text(json.dumps(planted, indent=1) + "\n", encoding="utf-8")


def _assign_payouts(charges: list[Charge], month: Month) -> dict[str, date]:
    """One payout per Lisbon day, paid two days later; the last two days are not paid out yet."""
    days = _days(month)
    payouts: dict[str, date] = {}
    for c in charges:
        day = c.created.astimezone(ORG_TIMEZONE).date()
        if day in days[:-2]:
            c.payout_id = f"po_{day:%m%d}"
            payouts[c.payout_id] = day + timedelta(days=2)
    return payouts


def _write_crm(path: Path, rows: list[CrmRow]) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["record_id", "date", "amount", "currency", "payer", "processor_ref"])
        for n, r in enumerate(rows):
            day = r.charge.created.astimezone(ORG_TIMEZONE)
            payer = NAMES[n % len(NAMES)]
            w.writerow([r.record_id, f"{day:%d/%m/%Y}", _eu(r.amount), "EUR", payer, r.charge.id])


def _write_processor(path: Path, charges: list[Charge], refund: Charge, of: str) -> None:
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(
            ["id", "created", "type", "gross", "fee", "net", "currency", "payout_id", "source_id"]
        )
        for c in charges:
            amounts = [f"{x:.2f}" for x in (c.gross, c.fee, c.gross - c.fee)]
            w.writerow([c.id, _iso(c.created), "charge", *amounts, "EUR", c.payout_id or "", ""])
        gross = f"{refund.gross:.2f}"
        w.writerow(
            [
                refund.id,
                _iso(refund.created),
                "refund",
                gross,
                "0.00",
                gross,
                "EUR",
                refund.payout_id or "",
                of,
            ]
        )


def _write_bank(
    path: Path, rng: random.Random, txns: list[Charge], payouts: dict[str, date]
) -> list[dict[str, str]]:
    net: dict[str, Decimal] = dict.fromkeys(payouts, Decimal(0))
    for t in txns:
        if t.payout_id:
            net[t.payout_id] += t.gross - (t.fee if t.gross > 0 else 0)
    lines = [(payouts[p], net[p], f"PROCESSOR PAYOUT {p}") for p in payouts]

    missing, short = rng.sample(sorted(payouts), 2)
    lines = [ln for ln in lines if not ln[2].endswith(missing)]
    lines = [(d, a - Decimal(15) if s.endswith(short) else a, s) for d, a, s in lines]
    fee_day = max(payouts.values())
    lines.append((fee_day, Decimal("-7.50"), "MONTHLY ACCOUNT FEE"))
    lines.sort(key=lambda ln: (ln[0], ln[2]))

    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["date", "amount", "description"])
        for d, a, s in lines:
            w.writerow([f"{d:%Y-%m-%d}", _eu(a), s])
    fee_line = next(n for n, ln in enumerate(lines, start=2) if ln[2] == "MONTHLY ACCOUNT FEE")
    return [
        {"reason": "payout_missing_in_bank", "ref": missing},
        {"reason": "payout_amount_differs", "ref": short},
        {"reason": "unknown_bank_line", "ref": f"bank line {fee_line}"},
    ]
