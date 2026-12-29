"""River station collection and entities (Hub'Eau Hydrometry, #49 #50)."""
from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform, UnitOfLength, UnitOfVolumeFlowRate
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)

from .api.http import ApiError
from .api.hydrometry import WEEK, HydrometricStation, HydrometryClient
from .const import (
    CONF_SCAN_INTERVAL_MINUTES,
    CONF_STALE_HOURS,
    DEFAULT_HYDROMETRY_SCAN_INTERVAL_MINUTES,
    DEFAULT_HYDROMETRY_STALE_HOURS,
    DOMAIN,
)
from .flow_level import LEVELS, MAX_AGE, FlowLevel
from .flow_level_ha import FlowLevelCoordinator
from .freshness_ha import track_freshness
from .hydrometry_flow import create_hydrometry_client
from .models import HydrometricObservation, HydrometricReading
from .polling import PollResult, SharedPolling
from .trends import rounded_change

_LOGGER = logging.getLogger(__name__)
RUNTIME_KEY = f"{DOMAIN}_hydrometry"
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
ATTRIBUTION = "Hub’Eau – Service central Vigicrues (PHyC), Licence Ouverte Etalab"
HYDROPORTAIL_URL = "https://www.hydro.eaufrance.fr/stationhydro/{code}/fiche"
# Heights are published relative to the gauge zero, not to the river bed (#247).
HEIGHT_REFERENCE = "gauge_zero"
STATION_RETRY = timedelta(hours=6)
WEEK_REFERENCE_RETRY = timedelta(minutes=30)


@dataclass
class HydrometryRuntime:
    polling: SharedPolling[HydrometricObservation]
    client: HydrometryClient
    entries: set[str] = field(default_factory=set)


class HydrometryCoordinator(DataUpdateCoordinator[PollResult[HydrometricObservation]]):
    """Refresh one river station from the shared, rate-limited collector."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry,
                 polling: SharedPolling[HydrometricObservation],
                 client: HydrometryClient | None = None):
        super().__init__(
            hass, _LOGGER, config_entry=entry,
            name="HydroFrance hydrometry", update_interval=timedelta(minutes=5),
        )
        self.station = entry.data["code_station"]
        self.polling = polling
        self.collection_result: PollResult[HydrometricObservation] | None = None
        self.client = client
        # Seasonal discharge level, collected on its own (#242).
        self.flow_level: FlowLevelCoordinator | None = None
        # Gauge zero (station reference), read once and retried on failure.
        self.zero_altitude_m: float | None = None
        self.altitude_system_code: int | None = None
        self._station_read_at: datetime | None = None
        self._station_known = False
        # Height closest to 7 days before the latest height, never estimated.
        self.height_7d: HydrometricReading | None = None
        self._height_7d_for: datetime | None = None
        self._height_7d_failed_at: datetime | None = None
        self.apply_options(entry.options)

    def apply_options(self, options: Mapping[str, int]) -> None:
        self.polling_interval = 60 * options.get(
            CONF_SCAN_INTERVAL_MINUTES, DEFAULT_HYDROMETRY_SCAN_INTERVAL_MINUTES
        )
        self.freshness_limit = timedelta(
            hours=options.get(CONF_STALE_HOURS, DEFAULT_HYDROMETRY_STALE_HOURS)
        )

    @property
    def observation(self) -> HydrometricObservation | None:
        return self.data.observation if self.data else None

    def is_fresh(self, reading: HydrometricReading | None) -> bool:
        """Freshness of one quantity: height and discharge keep their own time."""
        if reading is None:
            return False
        age = datetime.now(UTC) - reading.measured_at
        return timedelta(0) <= age <= self.freshness_limit

    async def _async_update_data(self) -> PollResult[HydrometricObservation]:
        result = await self.polling.get(self.station, interval=self.polling_interval)
        self.collection_result = result
        if result.status not in ("ok", "empty"):
            raise UpdateFailed("River data source temporarily unavailable")
        await self._read_station()
        await self._read_week_reference(result.observation)
        return result

    async def _read_station(self) -> None:
        now = datetime.now(UTC)
        if self.client is None or self._station_known or (
            self._station_read_at is not None and now - self._station_read_at < STATION_RETRY
        ):
            return
        self._station_read_at = now
        try:
            station = await self.client.station_by_code(self.station)
        except (ApiError, ValueError) as err:
            _LOGGER.debug("Station reference of %s not read: %s", self.station, err)
            return
        if not isinstance(station, HydrometricStation):
            return
        self._station_known = True
        self.zero_altitude_m = station.zero_altitude_m
        self.altitude_system_code = station.altitude_system_code

    async def _read_week_reference(self, observation: HydrometricObservation | None) -> None:
        """One small request per new height; a failure only affects the 7-day change."""
        height = observation.height if observation else None
        if height is None:
            self.height_7d, self._height_7d_for = None, None
            return
        if self.client is None:
            return
        now = datetime.now(UTC)
        if self._height_7d_for == height.measured_at and (
            self._height_7d_failed_at is None or now - self._height_7d_failed_at < WEEK_REFERENCE_RETRY
        ):
            # Already read for this height, or failed recently: no request.
            return
        if self._height_7d_for != height.measured_at:
            self.height_7d = None
        self._height_7d_for = height.measured_at
        try:
            reference = await self.client.reference_at(self.station, "H", height.measured_at - WEEK)
        except (ApiError, ValueError) as err:
            self._height_7d_failed_at = now
            _LOGGER.debug("7-day reference of %s not read: %s", self.station, err)
            return
        self._height_7d_failed_at = None
        self.height_7d = reference if isinstance(reference, HydrometricReading) else None


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    coordinator: HydrometryCoordinator = entry.runtime_data
    coordinator.apply_options(entry.options)
    coordinator.async_update_listeners()


async def _release(hass: HomeAssistant, entry: ConfigEntry, runtime: HydrometryRuntime) -> None:
    runtime.entries.discard(entry.entry_id)
    if not runtime.entries and hass.data.get(RUNTIME_KEY) is runtime:
        hass.data.pop(RUNTIME_KEY)
        await runtime.polling.close()


async def setup_hydrometry_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    runtime: HydrometryRuntime | None = hass.data.get(RUNTIME_KEY)
    if runtime is None:
        client = create_hydrometry_client(hass)
        runtime = HydrometryRuntime(
            SharedPolling(
                client.latest, identity=lambda obs: obs.code_station,
                interval=DEFAULT_HYDROMETRY_SCAN_INTERVAL_MINUTES * 60,
            ),
            client,
        )
        hass.data[RUNTIME_KEY] = runtime
    runtime.entries.add(entry.entry_id)
    coordinator: HydrometryCoordinator | None = None
    try:
        coordinator = HydrometryCoordinator(hass, entry, runtime.polling, runtime.client)
        entry.runtime_data = coordinator
        await coordinator.async_config_entry_first_refresh()
        coordinator.flow_level = FlowLevelCoordinator(hass, entry, runtime.client)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        entry.async_on_unload(entry.add_update_listener(_async_options_updated))
        track_freshness(hass, entry, coordinator)
        # About 1 MB on the first read: never delays the start of the entry.
        entry.async_create_background_task(
            hass, coordinator.flow_level.async_refresh(), "hydrofrance river level",
        )
    except BaseException:
        if coordinator is not None:
            await coordinator.async_shutdown()
        await _release(hass, entry, runtime)
        raise
    return True


async def unload_hydrometry_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_shutdown()
    if (runtime := hass.data.get(RUNTIME_KEY)) is not None:
        await _release(hass, entry, runtime)
    return True


class RiverEntity(CoordinatorEntity[Any]):
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: HydrometryCoordinator | FlowLevelCoordinator, key: str):
        super().__init__(coordinator)
        entry = coordinator.config_entry
        if entry is None:
            raise RuntimeError("entity without config entry")
        self._attr_unique_id = f"hydrometry:{coordinator.station}:{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"hydrometry:{coordinator.station}")},
            name=entry.data.get("name") or coordinator.station,
            manufacturer="Hub’Eau / Service central Vigicrues",
            model="River station",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=HYDROPORTAIL_URL.format(code=coordinator.station),
        )


class RiverValueSensor(RiverEntity, SensorEntity):
    """Latest height (m) or discharge (m³/s); absent values stay unknown."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, key: str, quantity: str):
        super().__init__(coordinator, key)
        self._quantity = quantity
        if quantity == "flow":
            self._attr_device_class = SensorDeviceClass.VOLUME_FLOW_RATE
            self._attr_native_unit_of_measurement = UnitOfVolumeFlowRate.CUBIC_METERS_PER_SECOND
            self._attr_suggested_unit_of_measurement = UnitOfVolumeFlowRate.CUBIC_METERS_PER_SECOND
            self._attr_suggested_display_precision = 2
        else:
            self._attr_native_unit_of_measurement = UnitOfLength.METERS
            self._attr_suggested_display_precision = 3

    def _reading(self) -> HydrometricReading | None:
        observation = self.coordinator.observation
        return getattr(observation, self._quantity) if observation else None

    @property
    def available(self):
        reading = self._reading()
        return bool(super().available and (reading is None or self.coordinator.is_fresh(reading)))

    @property
    def native_value(self):
        reading = self._reading()
        return reading.value if reading else None

    @property
    def extra_state_attributes(self):
        reading = self._reading()
        if reading is None:
            return None
        attributes: dict[str, object] = {
            "measured_at": reading.measured_at.isoformat(),
            "qualification": reading.qualification,
            "status": reading.status,
            "method": reading.method,
        }
        if self._quantity == "height":
            attributes |= {
                "height_reference": HEIGHT_REFERENCE,
                "zero_altitude_m": self.coordinator.zero_altitude_m,
                "altitude_system_code": self.coordinator.altitude_system_code,
            }
        return {key: value for key, value in attributes.items() if value is not None}


class RiverChangeSensor(RiverValueSensor):
    """Change against the reading closest to 24 hours earlier, never estimated."""

    _attr_state_class = SensorStateClass.MEASUREMENT

    def _pair(self) -> tuple[HydrometricReading, HydrometricReading] | None:
        observation = self.coordinator.observation
        if observation is None:
            return None
        latest = getattr(observation, self._quantity)
        reference = getattr(observation, f"{self._quantity}_24h")
        return (latest, reference) if latest and reference else None

    @property
    def available(self):
        pair = self._pair()
        return bool(
            self.coordinator.last_update_success and pair and self.coordinator.is_fresh(pair[0])
        )

    @property
    def native_value(self):
        pair = self._pair()
        # Source resolution is 1 mm and 1 l/s: no binary-float residue, no -0.0 (#247, #255).
        return rounded_change(pair[0].value - pair[1].value) if pair else None

    @property
    def extra_state_attributes(self):
        pair = self._pair()
        if pair is None:
            return None
        return {
            "measured_at": pair[0].measured_at.isoformat(),
            "reference_measured_at": pair[1].measured_at.isoformat(),
            "covered_hours": round((pair[0].measured_at - pair[1].measured_at).total_seconds() / 3600, 2),
        }


class RiverWeekChangeSensor(RiverChangeSensor):
    """Height change against the reading closest to 7 days earlier (#247)."""

    def _pair(self) -> tuple[HydrometricReading, HydrometricReading] | None:
        observation = self.coordinator.observation
        latest = observation.height if observation else None
        reference = self.coordinator.height_7d
        return (latest, reference) if latest and reference else None


class RiverFlowLevelSensor(RiverEntity, SensorEntity):
    """Latest daily mean discharge against the same season of past years (#242)."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(LEVELS)

    def _level(self) -> FlowLevel | None:
        level: FlowLevel | None = self.coordinator.data
        if level is None or level.day is None or level.level is None:
            return level
        # A long outage must not leave an old class on display.
        if datetime.now(UTC).date() - level.day > MAX_AGE:
            return FlowLevel(None, "outdated", level.day, level.flow_m3s)
        return level

    @property
    def available(self):
        return self.coordinator.data is not None

    @property
    def native_value(self):
        level = self._level()
        return level.level if level else None

    @property
    def extra_state_attributes(self):
        level = self._level()
        if level is None:
            return None
        attributes = {
            "method": "seasonal_percentile",
            "reason": level.reason,
            "day": level.day.isoformat() if level.day else None,
            "daily_mean_flow_m3s": level.flow_m3s,
            "percentile": level.percentile,
            "reference_years": level.reference_years,
            "reference_first_year": level.first_year,
            "reference_last_year": level.last_year,
        }
        return {key: value for key, value in attributes.items() if value is not None}


class RiverZeroAltitudeSensor(RiverEntity, SensorEntity):
    """Altitude of the gauge zero, from which heights are measured (#247)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_native_unit_of_measurement = UnitOfLength.METERS
    _attr_suggested_display_precision = 3

    @property
    def available(self):
        return self.coordinator.zero_altitude_m is not None

    @property
    def native_value(self):
        return self.coordinator.zero_altitude_m

    @property
    def extra_state_attributes(self):
        code = self.coordinator.altitude_system_code
        return None if code is None else {"altitude_system_code": code}


class RiverObservationDateSensor(RiverEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self):
        return True

    @property
    def native_value(self):
        observation = self.coordinator.observation
        return observation.measured_at if observation else None

    @property
    def extra_state_attributes(self):
        entry = self.coordinator.config_entry
        if entry is None:
            raise RuntimeError("entity without config entry")
        attributes = {
            "code_station": self.coordinator.station,
            "code_site": entry.data.get("code_site"),
            "river": entry.data.get("river"),
        }
        return {key: value for key, value in attributes.items() if value is not None}


class RiverSourceProblem(RiverEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    @property
    def available(self):
        return True

    @property
    def is_on(self):
        return not self.coordinator.last_update_success


class RiverStaleProblem(RiverSourceProblem):
    @property
    def is_on(self):
        observation = self.coordinator.observation
        if observation is None:
            return None
        freshness = observation.freshness(datetime.now(UTC), self.coordinator.freshness_limit)
        return None if freshness == "unknown" else freshness == "stale"


def river_sensors(coordinator: HydrometryCoordinator) -> list[SensorEntity]:
    return [
        RiverValueSensor(coordinator, "river_height", "height"),
        RiverValueSensor(coordinator, "river_flow", "flow"),
        RiverChangeSensor(coordinator, "river_height_change_24h", "height"),
        RiverChangeSensor(coordinator, "river_flow_change_24h", "flow"),
        RiverWeekChangeSensor(coordinator, "river_height_change_7d", "height"),
        *([RiverFlowLevelSensor(coordinator.flow_level, "river_flow_level")]
          if coordinator.flow_level is not None else []),
        RiverZeroAltitudeSensor(coordinator, "river_zero_altitude"),
        RiverObservationDateSensor(coordinator, "river_last_observation"),
    ]


def river_binary_sensors(coordinator: HydrometryCoordinator) -> list[BinarySensorEntity]:
    return [
        RiverSourceProblem(coordinator, "source_unavailable"),
        RiverStaleProblem(coordinator, "stale_data"),
    ]
