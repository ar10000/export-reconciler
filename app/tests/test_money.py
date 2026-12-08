"""Rule REC-03: exact money, explicit formats, rounding only for display."""

from __future__ import annotations

from decimal import Decimal

import pytest

from app.money import for_display, parse_amount, total


@pytest.mark.parametrize(
    ("text", "sep", "expected"),
    [
        ("1.234,56", ",", "1234.56"),
        ("1234,5", ",", "1234.5"),
        ("-12,00", ",", "-12.00"),
        ("1,234.56", ".", "1234.56"),
        ("0.30", ".", "0.30"),
        ("7", ".", "7"),
    ],
)
def test_parses_declared_format(text: str, sep: str, expected: str) -> None:
    assert parse_amount(text, sep) == Decimal(expected)


@pytest.mark.parametrize(
    ("text", "sep"),
    [
        ("1,234.56", ","),  # the other format: refused, not read as 1.23456
        ("1.234,56", "."),
        ("1.23", ","),  # in 1.234,56 format a dot groups thousands, so this is malformed
        ("1,234", ","),  # three decimals
        ("1.2345", "."),
        ("", ","),
        ("12 €", ","),
        ("abc", "."),
    ],
)
def test_refuses_anything_outside_the_declared_format(text: str, sep: str) -> None:
    with pytest.raises(ValueError, match="not a number"):
        parse_amount(text, sep)


def test_total_is_exact_and_rounding_happens_only_at_display() -> None:
    items = [Decimal("0.005")] * 3
    assert total(items) == Decimal("0.015")
    # Rounding each item first would give 0.03; rounding the exact total gives 0.02.
    assert for_display(total(items)) == "0.02"


def test_display_groups_thousands() -> None:
    assert for_display(Decimal("48210.5")) == "48,210.50"


def test_empty_list_totals_zero() -> None:
    assert total([]) == Decimal(0)
    assert for_display(total([])) == "0.00"
