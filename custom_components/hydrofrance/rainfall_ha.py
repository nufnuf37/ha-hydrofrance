"""Rainfall totals from a local sensor or Météo-France (#62, #63, #65)."""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

import aiohttp
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_API_KEY,
    Platform,
    UnitOfPrecipitationDepth,
    UnitOfVolumetricFlux,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api.http import ApiError, JsonClient, RateLimited
from .api.meteofrance import HOST, ApiKeyRefused, MeteoFranceClient
from .api.meteofrance_open import HOSTS, OpenRainClient
from .const import DOMAIN, RAIN_SOURCE_METEOFRANCE
from .data_sources import METEOFRANCE_ATTRIBUTION
from .rainfall import (
    DAILY_WINDOWS,
    HOURLY_WINDOWS,
    MAX_DAYS,
    MAX_HOURS,
    RainTotal,
    daily_totals,
    hourly_totals,
)

_LOGGER = logging.getLogger(__name__)
PLATFORMS = [Platform.SENSOR]
# Local statistics are hourly; reading them is cheap.
SENSOR_INTERVAL = timedelta(minutes=15)
METEOFRANCE_INTERVAL = timedelta(hours=6)
RETRY_SECONDS = 1800
DEPTH_UNITS = frozenset(UnitOfPrecipitationDepth)
INTENSITY_UNITS = frozenset(UnitOfVolumetricFlux)


def create_meteofrance_client(hass: HomeAssistant, api_key: str) -> MeteoFranceClient:
    return MeteoFranceClient(JsonClient(
        async_get_clientsession(hass), allowed_hosts=frozenset({HOST}),
        # One attempt: an ordered file can only be delivered once.
        attempts=1, transport_errors=(aiohttp.ClientError,),
    ), api_key)


def create_open_rain_client(hass: HomeAssistant) -> OpenRainClient:
    return OpenRainClient(JsonClient(
        async_get_clientsession(hass), allowed_hosts=HOSTS, transport_errors=(aiohttp.ClientError,),
    ))


def create_rain_client(hass: HomeAssistant, api_key: str | None) -> MeteoFranceClient | OpenRainClient:
    """Direct access with the user's key, open data without one."""
    return create_meteofrance_client(hass, api_key) if api_key else create_open_rain_client(hass)


def rain_sensor_kind(state_class: Any, unit: Any) -> str | None:
    """Meaning of a rain sensor, or None when it is ambiguous (#61).

    - ``counter``: a depth that only grows, resets included (total, total_increasing);
    - ``intensity``: a depth per time, averaged by the Recorder.

    A depth declared as ``measurement`` may be a daily total, a rolling window
    or one tip of the gauge: it is refused rather than guessed.
    """
    if state_class in (SensorStateClass.TOTAL, SensorStateClass.TOTAL_INCREASING) and unit in DEPTH_UNITS:
        return "counter"
    if state_class == SensorStateClass.MEASUREMENT and unit in INTENSITY_UNITS:
        return "intensity"
    return None


class RainCoordinator(DataUpdateCoordinator[dict[str, RainTotal]]):
    """Totals by window; subclasses only differ by their source."""

    windows: tuple[str, ...] = ()


class SensorRainCoordinator(RainCoordinator):
    """Totals from the hourly statistics Home Assistant already keeps.

    The Recorder compiles them for any sensor with a state class: resets, unit
    changes and restarts are handled there, and the past is available at once.
    """

    windows = tuple(HOURLY_WINDOWS)

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry):
        super().__init__(hass, _LOGGER, config_entry=entry, name="HydroFrance rainfall",
                         update_interval=SENSOR_INTERVAL)
        self._entity_id: str = entry.data["entity_id"]
        self._registry_id: str | None = entry.data.get("registry_id")

    def source_entity_id(self) -> str | None:
        """Current entity_id, followed through renames; None once removed."""
        if self._registry_id is None:
            return self._entity_id
        source = er.async_get(self.hass).entities.get_entry(self._registry_id)
        return source.entity_id if source else None

    async def _async_update_data(self) -> dict[str, RainTotal]:
        from homeassistant.components.recorder import get_instance

        entity_id = self.source_entity_id()
        if entity_id is None:
            raise UpdateFailed("The rain sensor no longer exists")
        if "recorder" not in self.hass.config.components:
            raise UpdateFailed("Rainfall totals need the Recorder")
        now = datetime.now(UTC)
        try:
            async with asyncio.timeout(20):
                hours = await get_instance(self.hass).async_add_executor_job(
                    _read_hours, self.hass, entity_id, now,
                )
        except TimeoutError as err:
            raise UpdateFailed("Local statistics not read in time") from err
        return hourly_totals(hours, now)


def _read_hours(hass: HomeAssistant, entity_id: str, now: datetime) -> dict[datetime, float]:
    """Millimetres by hour; runs in the Recorder executor."""
    from homeassistant.components.recorder.statistics import (
        get_metadata,
        statistics_during_period,
    )

    metadata = get_metadata(hass, statistic_ids={entity_id}).get(entity_id)
    if metadata is None:
        return {}
    has_sum = metadata[1]["has_sum"]
    unit = metadata[1]["unit_of_measurement"]
    if unit not in (DEPTH_UNITS if has_sum else INTENSITY_UNITS):
        return {}
    # The mean intensity of one hour, in mm/h, is the depth of that hour in mm.
    kind: Literal["change", "mean"] = "change" if has_sum else "mean"
    rows = statistics_during_period(
        hass, now - timedelta(hours=MAX_HOURS + 1), None, {entity_id}, "hour",
        {"distance": UnitOfPrecipitationDepth.MILLIMETERS,
         "speed": UnitOfVolumetricFlux.MILLIMETERS_PER_HOUR},
        {kind},
    )
    hours = {}
    for row in rows.get(entity_id, []):
        value = row.get(kind)
        # A negative change is a correction or a wrong state class: not rain.
        if isinstance(value, (int, float)) and value >= 0:
            hours[datetime.fromtimestamp(row["start"], tz=UTC)] = float(value)
    return hours


class MeteoFranceRainCoordinator(RainCoordinator):
    windows = tuple(DAILY_WINDOWS)

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry):
        super().__init__(hass, _LOGGER, config_entry=entry, name="HydroFrance rainfall",
                         update_interval=METEOFRANCE_INTERVAL)
        self._station: str = entry.data["station_id"]
        self._client = create_rain_client(hass, entry.data.get(CONF_API_KEY))

    async def _async_update_data(self) -> dict[str, RainTotal]:
        today = datetime.now(UTC).date()
        end = today - timedelta(days=1)
        try:
            # The whole period each time: recent days may be revised or filled in.
            days = await self._client.daily_rain(
                self._station, end - timedelta(days=MAX_DAYS + 5), end,
            )
        except ApiKeyRefused as err:
            raise ConfigEntryAuthFailed("Météo-France refused the API key") from err
        except (ApiError, ValueError) as err:
            delay = float(RETRY_SECONDS)
            if isinstance(err, RateLimited):
                delay = max(delay, err.retry_after or 0)
            raise UpdateFailed("Daily rainfall temporarily unavailable", retry_after=delay) from err
        return daily_totals(days, today)


async def setup_rainfall_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    remote = entry.data["source"] == RAIN_SOURCE_METEOFRANCE
    coordinator: RainCoordinator = (
        MeteoFranceRainCoordinator(hass, entry) if remote else SensorRainCoordinator(hass, entry)
    )
    entry.runtime_data = coordinator
    if not remote:
        # A removed or late sensor leaves the entities unavailable, not the entry.
        await coordinator.async_refresh()
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if remote:
        # Ordering a file takes up to a minute: never delays the start.
        entry.async_create_background_task(
            hass, coordinator.async_refresh(), "hydrofrance rainfall",
        )
    return True


async def unload_rainfall_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


class RainTotalSensor(CoordinatorEntity[RainCoordinator], SensorEntity):
    """A rolling total: never a growing counter, hence ``measurement``."""

    _attr_has_entity_name = True
    _attr_device_class = SensorDeviceClass.PRECIPITATION
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_native_unit_of_measurement = UnitOfPrecipitationDepth.MILLIMETERS
    _attr_suggested_display_precision = 1

    def __init__(self, coordinator: RainCoordinator, entry: ConfigEntry, key: str):
        super().__init__(coordinator)
        self._key = key
        self._attr_unique_id = f"{entry.unique_id}:{key}"
        self._attr_translation_key = key
        remote = entry.data["source"] == RAIN_SOURCE_METEOFRANCE
        if remote:
            self._attr_attribution = METEOFRANCE_ATTRIBUTION
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, str(entry.unique_id))}, name=entry.title,
            manufacturer="Météo-France" if remote else None,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _total(self) -> RainTotal | None:
        return self.coordinator.data.get(self._key) if self.coordinator.data else None

    @property
    def native_value(self) -> float | None:
        return total.total_mm if (total := self._total) else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if (total := self._total) is None:
            return None
        attributes = {
            "reason": total.reason,
            "coverage_percent": round(100 * total.coverage, 1),
            "partial_total_mm": total.partial_mm if total.total_mm is None else None,
            "window_start": total.start.isoformat() if total.start else None,
            "window_end": total.end.isoformat() if total.end else None,
        }
        return {key: value for key, value in attributes.items() if value is not None}


def rainfall_sensors(entry: ConfigEntry) -> list[SensorEntity]:
    coordinator: RainCoordinator = entry.runtime_data
    return [RainTotalSensor(coordinator, entry, key) for key in coordinator.windows]
