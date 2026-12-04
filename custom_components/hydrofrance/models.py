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
