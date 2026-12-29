"""Rolling rainfall totals with explicit coverage; pure functions (#64).

A total is given only when at least 90 % of its window is documented. Below
that, the partial sum is reported as such and the total stays unknown: a gap
is never counted as a dry period.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

MIN_COVERAGE = 0.9
WINDOW_DAYS = {"rainfall_7d": 7, "rainfall_30d": 30, "rainfall_90d": 90}
HOURLY_WINDOWS = {"rainfall_24h": 24, **{key: 24 * days for key, days in WINDOW_DAYS.items()}}
DAILY_WINDOWS = {"rainfall_day": 1, **WINDOW_DAYS}
MAX_HOURS = max(HOURLY_WINDOWS.values())
MAX_DAYS = max(DAILY_WINDOWS.values())
# Daily values appear after one to three days, depending on the access.
MAX_DAILY_AGE = timedelta(days=7)


@dataclass(frozen=True, slots=True)
class RainTotal:
    """``total_mm`` is None with a ``reason`` whenever it would mislead."""

    total_mm: float | None
    reason: str | None
    partial_mm: float | None
    coverage: float
    start: datetime | date | None
    end: datetime | date | None


def _total(values: list[float], expected: int, start, end) -> RainTotal:
    coverage = len(values) / expected
    if not values:
        return RainTotal(None, "no_data", None, 0.0, start, end)
    partial = round(sum(values), 1) + 0.0
    enough = coverage >= MIN_COVERAGE
    return RainTotal(
        partial if enough else None, None if enough else "insufficient_coverage",
        partial, round(coverage, 4), start, end,
    )


def hourly_totals(hours: Mapping[datetime, float], now: datetime) -> dict[str, RainTotal]:
    """Totals up to the last full hour; keys are the UTC starts of each hour."""
    end = now.astimezone(UTC).replace(minute=0, second=0, microsecond=0)
    result = {}
    for key, size in HOURLY_WINDOWS.items():
        start = end - timedelta(hours=size)
        result[key] = _total(
            [value for hour, value in hours.items() if start <= hour < end], size, start, end,
        )
    return result


def daily_totals(days: Mapping[date, float], today: date) -> dict[str, RainTotal]:
    """Totals up to the latest published day; ``end`` is that day, included."""
    if not days:
        return {key: RainTotal(None, "no_data", None, 0.0, None, None) for key in DAILY_WINDOWS}
    last = max(days)
    result = {}
    for key, size in DAILY_WINDOWS.items():
        start = last - timedelta(days=size - 1)
        total = _total([value for day, value in days.items() if start <= day <= last], size, start, last)
        if last > today or today - last > MAX_DAILY_AGE:
            total = RainTotal(None, "outdated", total.partial_mm, total.coverage, start, last)
        result[key] = total
    return result
