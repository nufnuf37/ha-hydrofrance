"""Read optional groundwater depth trends from imported ADES statistics."""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfLength
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .coordinator import PiezometryCoordinator
from .data_sources import PIEZOMETRY_ATTRIBUTION
from .entity import station_device_info
from .historical_statistics import external_statistic_id
from .trends import WINDOW_TOLERANCES, GroundwaterTrend, trends_from_samples

_LOGGER = logging.getLogger(__name__)
WINDOWS = {
    "24h": timedelta(days=1),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}
# Includes both endpoints of the longest window and its tolerance.
MAX_HOURLY_POINTS = 1 + max(
    (window + tolerance) // timedelta(hours=1)
    for window, tolerance in WINDOW_TOLERANCES.items()
)


async def read_depth_trends(hass: HomeAssistant, station: str) -> dict[timedelta, GroundwaterTrend]:
    """Read the latest imported ADES depth hours using Recorder's public API."""
    from homeassistant.components.recorder import get_instance
    from homeassistant.components.recorder.statistics import get_last_statistics

    statistic_id = external_statistic_id(station, "groundwater_depth")
    recorder = get_instance(hass)
    async with asyncio.timeout(10):
        result = await recorder.async_add_executor_job(
            get_last_statistics, hass, MAX_HOURLY_POINTS, statistic_id, False, {"mean"}
        )
    samples = {
        datetime.fromtimestamp(row["start"], tz=UTC): row["mean"]
        for row in result.get(statistic_id, [])
    }
    return trends_from_samples(samples, positive_on_decrease=True)


class ADESDepthTrendCoordinator(DataUpdateCoordinator[dict[timedelta, GroundwaterTrend]]):
    """Refresh all trend windows together from the local Recorder."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, station: str) -> None:
        super().__init__(
            hass, _LOGGER, config_entry=entry, name="HydroFrance ADES depth trends",
            update_interval=timedelta(hours=1), always_update=False,
        )
        self.station = station

    async def _async_update_data(self) -> dict[timedelta, GroundwaterTrend]:
        if "recorder" not in self.hass.config.components:
            return {}
        try:
            return await read_depth_trends(self.hass, self.station)
        except (KeyError, TimeoutError) as err:
            raise UpdateFailed("Unable to read imported ADES statistics") from err


class ADESDepthTrendSensor(CoordinatorEntity[ADESDepthTrendCoordinator], SensorEntity):
    _attr_attribution = PIEZOMETRY_ATTRIBUTION
    _attr_has_entity_name = True
    _attr_native_unit_of_measurement = UnitOfLength.METERS
    _attr_suggested_display_precision = 3

    def __init__(
        self, coordinator: ADESDepthTrendCoordinator, live: PiezometryCoordinator, label: str
    ) -> None:
        super().__init__(coordinator)
        key = f"ades_depth_trend_{label}"
        self._attr_unique_id = f"{live.station}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = station_device_info(live)
        self._window = WINDOWS[label]

    @property
    def trend(self) -> GroundwaterTrend | None:
        return self.coordinator.data.get(self._window) if self.coordinator.data else None

    @property
    def available(self) -> bool:
        return super().available and self.trend is not None

    @property
    def native_value(self) -> float | None:
        return trend.rise_m if (trend := self.trend) is not None else None

    @property
    def extra_state_attributes(self) -> dict[str, str | int] | None:
        if (trend := self.trend) is None:
            return None
        return {
            "previous_hour_utc": trend.previous_at.isoformat(),
            "latest_hour_utc": trend.latest_at.isoformat(),
            "sampled_hours": trend.sample_count,
        }
