"""Example module: replace it with your own code (rule APP-01).

Amounts are stored and added as exact decimals. Rounding happens only when an amount is
shown or exported, never before it is stored or summed.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal


def total(amounts: Iterable[Decimal]) -> Decimal:
    """Exact sum; an empty list is zero, not an error."""
    return sum(amounts, Decimal(0))


def for_display(amount: Decimal, places: int = 2) -> str:
    """Round half up for display only."""
    return str(amount.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))
