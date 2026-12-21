"""The weekly report window starts on the ISO Monday of the requested day.

``_iso_monday`` does its own calendar math. It is checked against the standard library
on every day of a span that crosses month ends, a year end and both a leap and a common
February, so a week that starts in the previous month or year lands on the right Monday.
"""

from __future__ import annotations

from datetime import date, timedelta

import pytest

from pumpgrok.reporting.weekly import _iso_monday


def _expected(day: date) -> str:
    return (day - timedelta(days=day.weekday())).isoformat()


@pytest.mark.parametrize(
    ("day", "monday"),
    [
        ("2026-03-01", "2026-02-23"),  # Sunday: the week started in February
        ("2026-01-01", "2025-12-29"),  # Thursday: the week started in the previous year
        ("2024-03-01", "2024-02-26"),  # leap year: February has 29 days
        ("2023-03-01", "2023-02-27"),  # common year: February has 28 days
        ("2026-12-21", "2026-12-21"),  # already a Monday
    ],
)
def test_known_week_starts(day: str, monday: str) -> None:
    assert _iso_monday(day) == monday


@pytest.mark.parametrize(("first", "days"), [("2023-12-20", 90), ("2099-12-20", 80)])
def test_matches_the_standard_library_on_every_day(first: str, days: int) -> None:
    start = date.fromisoformat(first)
    for offset in range(days):
        day = start + timedelta(days=offset)
        assert _iso_monday(day.isoformat()) == _expected(day), day
