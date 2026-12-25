"""Differences between observed groundwater levels, without interpolation."""
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from .models import GroundwaterObservation

GroundwaterField = Literal["depth_m", "elevation_ngf_m"]
WINDOW_TOLERANCES = {
    timedelta(hours=24): timedelta(hours=3),
    timedelta(days=7): timedelta(hours=12),
    timedelta(days=30): timedelta(hours=24),
}


@dataclass(frozen=True, slots=True)
class GroundwaterTrend:
    """Observed change for a requested lookback and actual endpoints."""

    requested_window: timedelta
    previous_at: datetime
    latest_at: datetime
    rise_m: float
    sample_count: int


def rounded_change(value: float) -> float:
    """A difference at the finest published resolution: 1 mm, or 1 l/s (#247, #255).

    Removes binary-float residue (0.0100000000000016) and never returns -0.0.
    ADES trends compare hourly means of millimetre readings: a gap below
    0.5 mm between two means is not a measured change, so it reads 0.0.
    """
    return round(value, 3) + 0.0


def groundwater_trends(
    observations: Iterable[GroundwaterObservation],
    *,
    station: str,
    field: GroundwaterField,
) -> dict[timedelta, GroundwaterTrend]:
    """Compare measurements from one source feed and station.

    An omitted window has no usable endpoint within its tolerance. A positive
    result always indicates a rise, including for decreasing depth.
    """
    if field not in ("depth_m", "elevation_ngf_m"):
        raise ValueError("Unsupported groundwater quantity")
    samples: dict[datetime, float | None] = {}
    for observation in observations:
        if observation.bss_id != station:
            raise ValueError("Cannot compare observations from different stations")
        measured_at = observation.measured_at.astimezone(UTC)
        value = getattr(observation, field)
        if measured_at in samples and samples[measured_at] != value:
            raise ValueError("Conflicting observations at the same instant")
        samples[measured_at] = value
    return trends_from_samples(samples, positive_on_decrease=field == "depth_m")


def trends_from_samples(
    samples: Mapping[datetime, float | None], *, positive_on_decrease: bool
) -> dict[timedelta, GroundwaterTrend]:
    """Compare UTC samples of one quantity from a single station and feed."""
    if not samples:
        return {}

    latest_at = max(samples)
    latest_value = samples[latest_at]
    if latest_value is None:
        return {}

    previous_samples = sorted(
        (instant, value) for instant, value in samples.items()
        if instant < latest_at and value is not None
    )
    trends = {}
    for window, tolerance in WINDOW_TOLERANCES.items():
        target = latest_at - window
        previous = min(
            previous_samples, key=lambda sample: abs(sample[0] - target), default=None
        )
        if previous is None or abs(previous[0] - target) > tolerance:
            continue
        previous_at, previous_value = previous
        change = latest_value - previous_value
        trends[window] = GroundwaterTrend(
            window, previous_at, latest_at,
            rounded_change(-change if positive_on_decrease else change),
            1 + sum(instant >= previous_at for instant, _ in previous_samples),
        )
    return trends
