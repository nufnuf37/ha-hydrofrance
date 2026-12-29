"""Seasonal position of a daily river discharge, in seven descriptive classes (#242).

The mean discharge of one day is compared with the daily means published for
the same station and the same time of year (15 days either side) over the
previous 30 years. The class bounds are the frequencies of the seven classes
used for groundwater levels in France. This is a description of past data: it
is neither an official index, nor a drought threshold, nor a flood warning.
"""
from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta

LEVELS = (
    "very_low", "low", "moderately_low", "normal", "moderately_high", "high", "very_high",
)
# Non-exceedance frequencies: 1 year in 10, 1 in 5, 2 in 5 on each side.
LEVEL_BOUNDS = (0.1, 0.2, 0.4, 0.6, 0.8, 0.9)
REFERENCE_YEARS = 30
MIN_REFERENCE_YEARS = 15
SEASON_HALF_WIDTH = timedelta(days=15)
# A reference year counts with at least 20 of its 31 days.
MIN_SEASON_DAYS = 20
# Daily means are published the next day; older ones no longer describe today.
MAX_AGE = timedelta(days=4)


@dataclass(frozen=True, slots=True)
class FlowLevel:
    """A class, or the reason why there is none; never a default class."""

    level: str | None
    reason: str | None = None
    day: date | None = None
    flow_m3s: float | None = None
    percentile: float | None = None
    reference_years: int = 0
    first_year: int | None = None
    last_year: int | None = None


def reference_start(today: date) -> date:
    """First day to read so that every reference season is complete."""
    return date(today.year - REFERENCE_YEARS - 1, 12, 1)


def _anchor(day: date, year: int) -> date:
    try:
        return day.replace(year=year)
    except ValueError:  # 29 February
        return date(year, 2, 28)


def season_values(daily: Mapping[date, float], day: date) -> dict[int, list[float]]:
    """Reference values around the same calendar day, for years with enough days."""
    seasons = {}
    for year in range(day.year - REFERENCE_YEARS, day.year):
        start = _anchor(day, year) - SEASON_HALF_WIDTH
        values = [
            value for offset in range(2 * SEASON_HALF_WIDTH.days + 1)
            if (value := daily.get(start + timedelta(days=offset))) is not None
        ]
        if len(values) >= MIN_SEASON_DAYS:
            seasons[year] = values
    return seasons


def flow_level(daily: Mapping[date, float], today: date) -> FlowLevel:
    """Classify the latest published daily mean."""
    if not daily:
        return FlowLevel(None, "no_daily_discharge")
    day = max(daily)
    flow = daily[day]
    if day > today or today - day > MAX_AGE:
        return FlowLevel(None, "outdated", day, flow)
    seasons = season_values(daily, day)
    if len(seasons) < MIN_REFERENCE_YEARS:
        return FlowLevel(None, "short_history", day, flow, reference_years=len(seasons))
    values = sorted(value for season in seasons.values() for value in season)
    # Mid-rank: on a river that is usually dry at this season, zero reads normal.
    rank = (bisect_left(values, flow) + bisect_right(values, flow)) / 2 / len(values)
    return FlowLevel(
        LEVELS[bisect_right(LEVEL_BOUNDS, rank)], None, day, flow, round(100 * rank, 1),
        len(seasons), min(seasons), max(seasons),
    )
