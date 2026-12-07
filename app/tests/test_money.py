"""Tests for the example rule APP-01."""

from __future__ import annotations

from decimal import Decimal

from app.money import for_display, total


def test_total_is_exact() -> None:
    assert total([Decimal("0.005")] * 3) == Decimal("0.015")


def test_rounding_happens_only_at_display() -> None:
    # Rounding each item first would give 0.03; rounding the exact total gives 0.02.
    items = [Decimal("0.005"), Decimal("0.005"), Decimal("0.005")]
    assert for_display(total(items)) == "0.02"


def test_empty_list_totals_zero() -> None:
    assert total([]) == Decimal(0)
    assert for_display(total([])) == "0.00"
