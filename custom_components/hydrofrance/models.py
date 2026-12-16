"""Initial immutable observation models, independent of Home Assistant."""
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from math import isfinite


@dataclass(frozen=True, slots=True)
class GroundwaterObservation:
    bss_id: str
    code_bss: str
    measured_at: datetime
    retrieved_at: datetime
    depth_m: float | None
    elevation_ngf_m: float | None

    def __post_init__(self) -> None:
        if not self.bss_id or not self.code_bss:
            raise ValueError("Missing station identity")
        for timestamp in (self.measured_at, self.retrieved_at):
            if timestamp.utcoffset() is None:
                raise ValueError("Timestamp must be timezone aware")
        for value in (self.depth_m, self.elevation_ngf_m):
            if value is not None and (isinstance(value, bool) or not isfinite(value)):
                raise ValueError("Invalid measurement")

    def freshness(self, now: datetime, max_age: timedelta) -> str:
        """Classify observation age independently of transport availability."""
        if now.utcoffset() is None or max_age <= timedelta(0):
            raise ValueError("Invalid freshness inputs")
        age = now.astimezone(timezone.utc) - self.measured_at.astimezone(timezone.utc)
        if age < timedelta(0):
            return "unknown"
        return "stale" if age > max_age else "fresh"


@dataclass(frozen=True, slots=True)
class HydrometricReading:
    """One river value in SI units with its own source timestamp and labels."""

    value: float
    measured_at: datetime
    qualification: str | None = None
    status: str | None = None
    method: str | None = None

    def __post_init__(self) -> None:
        if isinstance(self.value, bool) or not isfinite(self.value):
            raise ValueError("Invalid measurement")
        if self.measured_at.utcoffset() is None:
            raise ValueError("Timestamp must be timezone aware")


@dataclass(frozen=True, slots=True)
class HydrometricObservation:
    """Latest river height (m) and discharge (m³/s) of one station.

    Height and discharge keep separate timestamps; either may be absent.
    The 24-hour references are the readings closest to 24 hours before the
    latest one, or None when the source has no reading close enough.
    """

    code_station: str
    retrieved_at: datetime
    height: HydrometricReading | None
    flow: HydrometricReading | None
    height_24h: HydrometricReading | None = None
    flow_24h: HydrometricReading | None = None

    def __post_init__(self) -> None:
        if not self.code_station:
            raise ValueError("Missing station identity")
        if self.retrieved_at.utcoffset() is None:
            raise ValueError("Timestamp must be timezone aware")
        if self.height is None and self.flow is None:
            raise ValueError("An observation needs a height or a discharge")

    @property
    def measured_at(self) -> datetime:
        """Most recent source timestamp among available quantities."""
        return max(r.measured_at for r in (self.height, self.flow) if r is not None)

    def freshness(self, now: datetime, max_age: timedelta) -> str:
        if now.utcoffset() is None or max_age <= timedelta(0):
            raise ValueError("Invalid freshness inputs")
        age = now.astimezone(timezone.utc) - self.measured_at.astimezone(timezone.utc)
        if age < timedelta(0):
            return "unknown"
        return "stale" if age > max_age else "fresh"
