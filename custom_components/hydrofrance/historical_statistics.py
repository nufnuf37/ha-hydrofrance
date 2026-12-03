"""Prepare hourly ADES statistics before any Recorder write."""
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from statistics import mean

from .api.piezometry import HistoricalObservation
from .const import DOMAIN

CONTROLLED_STATUSES = frozenset({"Donnée contrôlée niveau 1", "Donnée contrôlée niveau 2"})


def external_statistic_id(station: str, quantity: str) -> str:
    """Identify a station's imported hourly series independently of entity IDs."""
    return f"{DOMAIN}:{station.lower()}_{quantity}"


@dataclass(frozen=True, slots=True)
class HourlyStatistic:
    start: datetime
    mean: float
    minimum: float
    maximum: float
    sample_count: int


@dataclass(frozen=True, slots=True)
class HistoricalStatistics:
    depth: tuple[HourlyStatistic, ...]
    elevation: tuple[HourlyStatistic, ...]
    excluded_observations: int


def prepare_historical_statistics(
    station: str, observations: Iterable[HistoricalObservation]
) -> HistoricalStatistics:
    """Summarize complete UTC hours of a single station's ADES observations."""
    samples: dict[datetime, tuple[str, float | None, float | None, str | None, str | None]] = {}
    for item in observations:
        observation = item.observation
        if observation.bss_id != station:
            raise ValueError("Historical statistics require a single station")
        instant = observation.measured_at.astimezone(timezone.utc)
        sample = (
            observation.code_bss, observation.depth_m, observation.elevation_ngf_m,
            item.qualification, item.status,
        )
        if samples.setdefault(instant, sample) != sample:
            raise ValueError("Conflicting historical observations at the same instant")

    depth_by_hour: dict[datetime, list[float]] = {}
    elevation_by_hour: dict[datetime, list[float]] = {}
    excluded = 0
    for instant, (_, depth, elevation, qualification, status) in sorted(samples.items()):
        if qualification != "Correcte" or status not in CONTROLLED_STATUSES:
            excluded += 1
            continue
        hour = instant.replace(minute=0, second=0, microsecond=0)
        if depth is not None:
            depth_by_hour.setdefault(hour, []).append(depth)
        if elevation is not None:
            elevation_by_hour.setdefault(hour, []).append(elevation)

    return HistoricalStatistics(
        _hourly_statistics(depth_by_hour), _hourly_statistics(elevation_by_hour), excluded
    )


def _hourly_statistics(buckets: dict[datetime, list[float]]) -> tuple[HourlyStatistic, ...]:
    return tuple(
        HourlyStatistic(hour, mean(values), min(values), max(values), len(values))
        for hour, values in buckets.items()
    )
