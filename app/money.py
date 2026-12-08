"""Exact money (rule REC-03).

Amounts are parsed with the number format their export declares, never guessed, and are
kept as exact decimals. Rounding happens only when an amount is shown or exported.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import ROUND_HALF_UP, Decimal


def _amount_pattern(decimal_sep: str) -> re.Pattern[str]:
    thousands = "." if decimal_sep == "," else ","
    t, d = re.escape(thousands), re.escape(decimal_sep)
    # Either plain digits, or digits grouped by three; then at most two decimals.
    return re.compile(rf"^-?(\d{{1,3}}({t}\d{{3}})+|\d+)({d}\d{{1,2}})?$")


_PATTERNS = {",": _amount_pattern(","), ".": _amount_pattern(".")}


def parse_amount(text: str, decimal_sep: str) -> Decimal:
    """Rule REC-03: parse an amount written as `1.234,56` (decimal_sep ",") or `1,234.56` (".").

    Anything that does not fit the declared format exactly is refused, so a file exported
    in the other format fails instead of being read a thousand times too big or too small.
    """
    if decimal_sep not in _PATTERNS:
        raise ValueError(f"unknown decimal separator {decimal_sep!r}")
    cleaned = text.strip()
    if not _PATTERNS[decimal_sep].fullmatch(cleaned):
        example = "1.234,56" if decimal_sep == "," else "1,234.56"
        raise ValueError(f"amount {text!r} is not a number in the format {example}")
    thousands = "." if decimal_sep == "," else ","
    return Decimal(cleaned.replace(thousands, "").replace(decimal_sep, "."))


def total(amounts: Iterable[Decimal]) -> Decimal:
    """Exact sum; an empty list is zero, not an error."""
    return sum(amounts, Decimal(0))


def for_display(amount: Decimal) -> str:
    """Rule REC-03: round half up to cents, with thousands separators, for display only."""
    return f"{amount.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):,}"
