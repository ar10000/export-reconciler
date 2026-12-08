"""Strict loading of the three exports (rule REC-02).

A file either loads completely or is refused with every problem listed, by line. Nothing
is skipped silently and nothing is half-loaded. Each export declares its own number and
date format (FORMATS); nothing is guessed.
"""

from __future__ import annotations

import csv
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from app.money import parse_amount

CURRENCY = "EUR"
PAYOUT_REF = re.compile(r"\bpo_[A-Za-z0-9]+\b")

Row = dict[str, str]


@dataclass(frozen=True)
class Format:
    columns: tuple[str, ...]
    decimal_sep: str
    date_format: str  # strptime format; "iso" means an ISO 8601 timestamp with offset


FORMATS = {
    "crm": Format(
        ("record_id", "date", "amount", "currency", "payer", "processor_ref"), ",", "%d/%m/%Y"
    ),
    "processor": Format(
        ("id", "created", "type", "gross", "fee", "net", "currency", "payout_id", "source_id"),
        ".",
        "iso",
    ),
    "bank": Format(("date", "amount", "description"), ",", "%Y-%m-%d"),
}


@dataclass(frozen=True)
class CrmPayment:
    line: int
    record_id: str
    day: date
    amount: Decimal
    payer: str
    processor_ref: str


@dataclass(frozen=True)
class ProcessorTxn:
    line: int
    id: str
    created: datetime
    type: str  # "charge" or "refund"
    gross: Decimal
    fee: Decimal
    net: Decimal
    payout_id: str | None
    source_id: str | None  # for a refund, the charge it refunds


@dataclass(frozen=True)
class BankLine:
    line: int
    day: date
    amount: Decimal
    description: str
    payout_id: str | None


class LoadError(Exception):
    """Raised with every problem found in a file, not just the first."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("\n".join(problems))
        self.problems = problems


class _Problems(Exception):
    """One row's problems, collected by the field parsers below."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def read_rows(path: Path, fmt: Format) -> list[tuple[int, Row]]:
    """Rule REC-02: rows with their line numbers; refuses empty files and missing columns."""
    name = path.name
    with path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        header = reader.fieldnames or []
        missing = [c for c in fmt.columns if c not in header]
        if not header:
            raise LoadError([f"{name}: file is empty"])
        if missing:
            raise LoadError([f"{name}: missing column(s) {', '.join(missing)}"])
        rows = [
            (i, {k: (v or "").strip() for k, v in row.items() if k})
            for i, row in enumerate(reader, start=2)
        ]
    if not rows:
        raise LoadError([f"{name}: has a header but no rows"])
    return rows


def _load[T](path: Path, fmt: Format, parse: Callable[[int, Row, Format], T]) -> list[T]:
    rows = read_rows(path, fmt)
    records: list[T] = []
    problems: list[str] = []
    for line, row in rows:
        try:
            records.append(parse(line, row, fmt))
        except _Problems as found:
            problems += [f"{path.name} line {line}: {p}" for p in found.problems]
    if problems:
        raise LoadError(problems)
    return records


class _Fields:
    """Parses one row's fields, collecting every problem before failing."""

    def __init__(self, row: Row, fmt: Format) -> None:
        self.row, self.fmt = row, fmt
        self.problems: list[str] = []

    def text(self, column: str, required: bool = True) -> str:
        value = self.row.get(column, "")
        if required and not value:
            self.problems.append(f"{column} is blank")
        return value

    def amount(self, column: str) -> Decimal:
        value = self.text(column)
        if not value:
            return Decimal(0)  # already reported as blank
        try:
            return parse_amount(value, self.fmt.decimal_sep)
        except ValueError as error:
            self.problems.append(f"{column}: {error}")
            return Decimal(0)

    def day(self, column: str) -> date:
        value = self.text(column)
        if not value:
            return date.min
        try:
            return datetime.strptime(value, self.fmt.date_format).date()
        except ValueError:
            self.problems.append(f"{column} {value!r} does not match {self.fmt.date_format}")
            return date.min

    def moment(self, column: str) -> datetime:
        value = self.text(column)
        if not value:
            return datetime.min
        try:
            parsed = datetime.fromisoformat(value)
        except ValueError:
            self.problems.append(f"{column} {value!r} is not an ISO 8601 timestamp")
            return datetime.min
        if parsed.tzinfo is None:
            self.problems.append(f"{column} {value!r} has no timezone")
        return parsed

    def currency(self) -> None:
        value = self.text("currency")
        if value and value != CURRENCY:
            self.problems.append(f"currency {value!r} is not {CURRENCY}; not converted")

    def done(self) -> None:
        if self.problems:
            raise _Problems(self.problems)


def _crm(line: int, row: Row, fmt: Format) -> CrmPayment:
    f = _Fields(row, fmt)
    payment = CrmPayment(
        line,
        f.text("record_id"),
        f.day("date"),
        f.amount("amount"),
        f.text("payer", False),
        f.text("processor_ref"),
    )
    f.currency()
    amount_parsed = not any(p.startswith("amount") for p in f.problems)
    if amount_parsed and payment.amount <= 0:
        f.problems.append("amount must be positive; the CRM export lists payments only")
    f.done()
    return payment


def _processor(line: int, row: Row, fmt: Format) -> ProcessorTxn:
    f = _Fields(row, fmt)
    txn = ProcessorTxn(
        line,
        f.text("id"),
        f.moment("created"),
        f.text("type"),
        f.amount("gross"),
        f.amount("fee"),
        f.amount("net"),
        f.text("payout_id", False) or None,
        f.text("source_id", False) or None,
    )
    f.currency()
    f.problems += _processor_checks(txn)
    f.done()
    return txn


def _processor_checks(txn: ProcessorTxn) -> list[str]:
    problems = []
    if txn.type not in ("charge", "refund"):
        problems.append(f"type {txn.type!r} is not charge or refund")
    if txn.type == "charge" and txn.gross <= 0:
        problems.append("a charge must have a positive gross")
    if txn.type == "refund" and (txn.gross >= 0 or not txn.source_id):
        problems.append("a refund must have a negative gross and a source_id")
    if txn.gross - txn.fee != txn.net:
        problems.append(f"net {txn.net} is not gross {txn.gross} minus fee {txn.fee}")
    return problems


def _bank(line: int, row: Row, fmt: Format) -> BankLine:
    f = _Fields(row, fmt)
    description = f.text("description", False)
    match = PAYOUT_REF.search(description)
    bank_line = BankLine(
        line, f.day("date"), f.amount("amount"), description, match.group() if match else None
    )
    f.done()
    return bank_line


def _unique[T](records: list[T], key: Callable[[T], str], what: str, name: str) -> list[T]:
    seen: dict[str, int] = {}
    problems = []
    for index, record in enumerate(records):
        value = key(record)
        if value in seen:
            problems.append(f"{name}: {what} {value!r} appears more than once")
        seen[value] = index
    if problems:
        raise LoadError(problems)
    return records


def load_crm(path: Path) -> list[CrmPayment]:
    """Rule REC-02: CRM payments. A repeated processor_ref is allowed: it is a finding."""
    rows = _load(path, FORMATS["crm"], _crm)
    return _unique(rows, lambda p: p.record_id, "record_id", path.name)


def load_processor(path: Path) -> list[ProcessorTxn]:
    """Rule REC-02: processor charges and refunds; transaction ids must be unique."""
    rows = _load(path, FORMATS["processor"], _processor)
    return _unique(rows, lambda t: t.id, "transaction id", path.name)


def load_bank(path: Path) -> list[BankLine]:
    """Rule REC-02: bank statement lines."""
    return _load(path, FORMATS["bank"], _bank)
