"""Months are cut in the organisation's timezone (rule REC-04).

The payment processor exports timestamps in UTC. A payment at 23:30 UTC on 30 September is
already 1 October in Lisbon in summer, so it belongs to October's books.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

ORG_TIMEZONE = ZoneInfo("Europe/Lisbon")


@dataclass(frozen=True)
class Month:
    year: int
    month: int

    @classmethod
    def parse(cls, text: str) -> Month:
        """`2026-09` -> Month(2026, 9)."""
        try:
            year, month = (int(part) for part in text.split("-"))
        except ValueError:
            raise ValueError(f"month {text!r} must look like 2026-09") from None
        if not 1 <= month <= 12:
            raise ValueError(f"month {text!r} must look like 2026-09")
        return cls(year, month)

    def contains(self, day: date) -> bool:
        return (day.year, day.month) == (self.year, self.month)

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"


def local_date(moment: datetime, tz: ZoneInfo = ORG_TIMEZONE) -> date:
    """Rule REC-04: the organisation's calendar date for a timezone-aware moment."""
    if moment.tzinfo is None:
        raise ValueError("timestamp has no timezone; refusing to guess one")
    return moment.astimezone(tz).date()
