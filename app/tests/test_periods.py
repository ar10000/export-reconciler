"""Rule REC-04: months are cut in Lisbon time, not UTC."""

from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

from app.periods import Month, local_date


def test_late_utc_payment_on_30_september_is_october_in_lisbon() -> None:
    # Lisbon is UTC+1 in summer time.
    moment = datetime(2026, 9, 30, 23, 30, tzinfo=UTC)
    assert local_date(moment) == date(2026, 10, 1)
    assert not Month(2026, 9).contains(local_date(moment))


def test_same_utc_time_in_winter_stays_on_the_same_day() -> None:
    # Lisbon is UTC+0 in winter, so the cut only matters half the year.
    moment = datetime(2026, 11, 30, 23, 30, tzinfo=UTC)
    assert local_date(moment) == date(2026, 11, 30)


def test_naive_timestamp_is_refused() -> None:
    with pytest.raises(ValueError, match="no timezone"):
        local_date(datetime(2026, 9, 30, 23, 30))


def test_month_parse_and_bounds() -> None:
    assert Month.parse("2026-09") == Month(2026, 9)
    assert str(Month(2026, 9)) == "2026-09"
    for bad in ("2026-13", "2026", "", "sept"):
        with pytest.raises(ValueError, match="must look like"):
            Month.parse(bad)
