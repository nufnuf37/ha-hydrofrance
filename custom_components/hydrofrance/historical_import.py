"""Run an explicit ADES import with replayable UTC windows."""
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Protocol

from .api.piezometry import PiezometryClient
from .historical_statistics import HistoricalStatistics, prepare_historical_statistics

BATCH_DURATION = timedelta(days=7)
MAX_DURATION = timedelta(days=366)


@dataclass(frozen=True, slots=True)
class ImportRange:
    station: str
    start: date
    end: date

    def validate(self) -> None:
        """Require a bounded range of complete UTC days."""
        if (
            not self.station or self.station != self.station.strip()
            or type(self.start) is not date or type(self.end) is not date
            or not timedelta(0) < self.end - self.start <= MAX_DURATION
            or self.end > datetime.now(timezone.utc).date()
        ):
            raise ValueError("Invalid history range")


class Checkpoints(Protocol):
    """Persist the next UTC date for a station and its requested range."""

    async def load(self, request: ImportRange) -> date | None: ...
    async def save(self, request: ImportRange, next_date: date) -> None: ...


class HistoricalImporter:
    """Import one range at a time per station in the shared runtime.

    The writer must confirm persistence before returning and accept replay of
    the same station, quantity and UTC hour if a checkpoint fails.
    """

    def __init__(
        self,
        client: PiezometryClient,
        checkpoints: Checkpoints,
        write: Callable[[str, HistoricalStatistics], Awaitable[None]],
    ) -> None:
        self._client = client
        self._checkpoints = checkpoints
        self._write = write
        self._active: set[str] = set()

    async def run(
        self, request: ImportRange, *, on_checkpoint: Callable[[date], None] | None = None
    ) -> None:
        """Resume from the saved day and finish only complete UTC windows."""
        request.validate()
        station = request.station
        if station in self._active:
            raise RuntimeError("An import is already running for this station")
        self._active.add(station)
        try:
            cursor = await self._checkpoints.load(request)
            if cursor is None:
                cursor = request.start
            if type(cursor) is not date or not request.start <= cursor <= request.end:
                raise ValueError("Invalid history checkpoint")
            if on_checkpoint is not None:
                on_checkpoint(cursor)

            while cursor < request.end:
                end = cursor + min(BATCH_DURATION, request.end - cursor)
                records = await self._client.historical_window(station, cursor, end)
                statistics = prepare_historical_statistics(station, records)
                if statistics.depth or statistics.elevation:
                    await self._write(station, statistics)
                await self._checkpoints.save(request, end)
                cursor = end
                if on_checkpoint is not None:
                    on_checkpoint(cursor)
        finally:
            self._active.remove(station)
