"""Home Assistant adapters for the explicit ADES import."""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import date, timedelta
from math import isclose
from typing import Literal

import probatio
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.storage import Store
from homeassistant.util.unit_conversion import DistanceConverter

from .api.http import ApiError
from .api.piezometry import PiezometryClient
from .const import DOMAIN
from .historical_import import HistoricalImporter, ImportRange
from .historical_statistics import HistoricalStatistics, external_statistic_id

_LOGGER = logging.getLogger(__name__)


class HistoryCheckpoints:
    """Store one versioned checkpoint per station and exact UTC range."""

    def __init__(self, hass: HomeAssistant) -> None:
        self._hass = hass

    def _store(self, request: ImportRange) -> Store[dict[str, str]]:
        key = f"{DOMAIN}.history.{request.station}.{request.start}.{request.end}"
        return Store(self._hass, 1, key, atomic_writes=True)

    async def load(self, request: ImportRange) -> date | None:
        value = await self._store(request).async_load()
        if value is None:
            return None
        if not isinstance(value, dict) or not isinstance(value.get("next_date"), str):
            raise ValueError("Invalid history checkpoint data")
        return date.fromisoformat(value["next_date"])

    async def save(self, request: ImportRange, next_date: date) -> None:
        # Keep the station locked until the atomic Store write settles, even on cancel.
        async def persist() -> None:
            await self._store(request).async_save({"next_date": next_date.isoformat()})
            if await self.load(request) != next_date:
                raise OSError("History checkpoint could not be read back")

        save = self._hass.async_create_task(
            persist(),
            "Save HydroFrance history checkpoint",
        )
        try:
            await asyncio.shield(save)
        except asyncio.CancelledError:
            await save
            raise


async def write_statistics(
    hass: HomeAssistant, station: str, statistics: HistoricalStatistics
) -> None:
    """Write and confirm both external series before allowing a checkpoint."""
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.models import (
        StatisticData,
        StatisticMeanType,
    )
    from homeassistant.components.recorder.statistics import (
        async_add_external_statistics,
        statistics_during_period,
    )

    recorder = get_instance(hass)
    expected: dict[str, list[StatisticData]] = {}
    for quantity, rows in (
        ("groundwater_depth", statistics.depth),
        ("groundwater_elevation", statistics.elevation),
    ):
        if not rows:
            continue
        statistic_id = external_statistic_id(station, quantity)
        points: list[StatisticData] = [
            {"start": row.start, "mean": row.mean, "min": row.minimum, "max": row.maximum}
            for row in rows
        ]
        expected[statistic_id] = points
        async_add_external_statistics(hass, {
            "statistic_id": statistic_id,
            "source": DOMAIN,
            "name": f"ADES {station} {quantity.replace('_', ' ')}",
            "unit_class": DistanceConverter.UNIT_CLASS,
            "unit_of_measurement": "m",
            "mean_type": StatisticMeanType.ARITHMETIC,
            "has_sum": False,
        }, points)

    if not expected:
        return
    start = min(points[0]["start"] for points in expected.values())
    end = max(points[-1]["start"] for points in expected.values()) + timedelta(hours=1)

    def matches(actual) -> bool:
        for statistic_id, points in expected.items():
            by_time = {row["start"]: row for row in actual.get(statistic_id, [])}
            for point in points:
                stored = by_time.get(point["start"].timestamp(), {})
                if any(
                    stored.get(key) is None
                    or not isclose(stored[key], point[key], rel_tol=1e-12, abs_tol=1e-12)
                    for key in ("mean", "min", "max")
                ):
                    return False
        return True

    async with asyncio.timeout(30):
        await recorder.async_block_till_done()
        # The queue can be empty while Recorder is still committing the dequeued write.
        for delay in (0, 0.05, 0.1, 0.2):
            if delay:
                await asyncio.sleep(delay)
            actual = await recorder.async_add_executor_job(
                statistics_during_period, hass, start, end, set(expected), "hour",
                None, {"mean", "min", "max"},
            )
            if matches(actual):
                return

    raise HomeAssistantError(
        translation_domain=DOMAIN, translation_key="history_unconfirmed"
    )


@dataclass(slots=True)
class HistoryJob:
    request: ImportRange
    next_date: date | None = None

    def advance(self, next_date: date) -> None:
        self.next_date = next_date


@dataclass(frozen=True, slots=True)
class HistoryResult:
    request: ImportRange
    next_date: date | None
    outcome: Literal["completed", "cancelled", "failed"]


class HistoryJobs:
    """Own service jobs independently of the live polling tasks."""

    def __init__(self, hass: HomeAssistant, client: PiezometryClient) -> None:
        self._hass = hass
        self._jobs: dict[str, tuple[HistoryJob, asyncio.Task[None]]] = {}
        self._results: dict[str, HistoryResult] = {}

        async def write(station: str, statistics: HistoricalStatistics) -> None:
            await write_statistics(hass, station, statistics)

        self._importer = HistoricalImporter(client, HistoryCheckpoints(hass), write)

    def start(self, request: ImportRange) -> asyncio.Task[None]:
        """Reserve the station before scheduling its import."""
        request.validate()
        station = request.station
        if station in self._jobs:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="history_busy"
            )
        job = HistoryJob(request)
        task = self._hass.async_create_background_task(
            self._importer.run(request, on_checkpoint=job.advance), "Import HydroFrance history"
        )
        if task.done():
            # Eager start can finish the import here; a done callback would only be
            # scheduled, leaving the station reserved for the next call (#215).
            self._finish(job, task)
            return task
        self._jobs[station] = (job, task)
        task.add_done_callback(lambda done: self._finish(job, done))
        return task

    def _finish(self, job: HistoryJob, task: asyncio.Task[None]) -> None:
        station = job.request.station
        self._jobs.pop(station, None)
        outcome: Literal["completed", "cancelled", "failed"]
        if task.cancelled():
            outcome = "cancelled"
        elif (error := task.exception()) is not None:
            outcome = "failed"
            _LOGGER.warning("ADES history import failed: %s", type(error).__name__)
        else:
            outcome = "completed"
        self._results[station] = HistoryResult(job.request, job.next_date, outcome)

    def last_result(self, station: str) -> HistoryResult | None:
        return self._results.get(station)

    async def release_station(self, station: str) -> None:
        """Stop the job and drop its in-memory result on entry unload."""
        await self.cancel(station)
        self._results.pop(station, None)

    async def run(self, request: ImportRange) -> None:
        try:
            await self.start(request)
        except asyncio.CancelledError:
            caller = asyncio.current_task()
            if caller is not None and caller.cancelling():
                raise
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="history_cancelled"
            ) from None
        except (ApiError, OSError, TimeoutError, ValueError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="history_failed"
            ) from err

    def status(self, station: str) -> ServiceResponse:
        if (active := self._jobs.get(station)) is None:
            return {"active": False}
        job, _ = active
        start, end = job.request.start, job.request.end
        cursor = job.next_date
        return {
            "active": True,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "next_date": cursor.isoformat() if cursor is not None else None,
            "completed_days": (cursor - start).days if cursor is not None else None,
            "total_days": (end - start).days,
        }

    def active_task(self, station: str) -> asyncio.Task[None] | None:
        active = self._jobs.get(station)
        return active[1] if active is not None else None

    async def cancel(
        self, station: str, *, expected: asyncio.Task[None] | None = None
    ) -> bool:
        task = self.active_task(station)
        if task is None or (expected is not None and task is not expected):
            return False
        if not task.cancelling():
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return True


def register_actions(hass: HomeAssistant) -> None:
    """Register actions without performing any historical work at startup."""
    def resolve(call: ServiceCall) -> tuple[HistoryJobs, str]:
        station = call.data["station"].strip().upper()
        runtime = hass.data.get(DOMAIN)
        if runtime is not None:
            for entry in hass.config_entries.async_entries(DOMAIN):
                if (
                    entry.entry_id in runtime.entries
                    and entry.state is ConfigEntryState.LOADED
                    and entry.data["bss_id"] == station
                ):
                    return runtime.history, station
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="history_station_not_loaded"
        )

    async def import_history(call: ServiceCall) -> None:
        jobs, station = resolve(call)
        if "recorder" not in hass.config.components:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="history_recorder_required"
            )
        await jobs.run(ImportRange(station, call.data["start"], call.data["end"]))

    async def cancel_history(call: ServiceCall) -> None:
        jobs, station = resolve(call)
        await jobs.cancel(station)

    async def history_status(call: ServiceCall) -> ServiceResponse:
        jobs, station = resolve(call)
        return jobs.status(station)

    station_field = {probatio.Required("station"): cv.string}
    async_register_admin_service(
        hass, DOMAIN, "history_status", history_status,
        schema=probatio.Schema(station_field), supports_response=SupportsResponse.ONLY,
    )
    async_register_admin_service(
        hass, DOMAIN, "import_history", import_history,
        schema=probatio.Schema({
            **station_field,
            probatio.Required("start"): cv.date,
            probatio.Required("end"): cv.date,
        }),
    )
    async_register_admin_service(
        hass, DOMAIN, "cancel_history", cancel_history, schema=probatio.Schema(station_field)
    )
