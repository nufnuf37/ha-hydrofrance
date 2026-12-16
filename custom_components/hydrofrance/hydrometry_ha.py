"""River station collection and entities (Hub'Eau Hydrometry, #49 #50)."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import logging

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform, UnitOfLength, UnitOfVolumeFlowRate
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity, DataUpdateCoordinator, UpdateFailed,
)

from .api.hydrometry import HydrometryClient
from .const import (
    CONF_SCAN_INTERVAL_MINUTES,
    CONF_STALE_HOURS,
    DEFAULT_HYDROMETRY_SCAN_INTERVAL_MINUTES,
    DEFAULT_HYDROMETRY_STALE_HOURS,
    DOMAIN,
)
from .hydrometry_flow import create_hydrometry_client
from .models import HydrometricObservation, HydrometricReading
from .polling import PollResult, SharedPolling

_LOGGER = logging.getLogger(__name__)
RUNTIME_KEY = f"{DOMAIN}_hydrometry"
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
ATTRIBUTION = "Hub’Eau – Service central Vigicrues (PHyC), Licence Ouverte Etalab"
FRESHNESS_CHECK = timedelta(minutes=5)
HYDROPORTAIL_URL = "https://www.hydro.eaufrance.fr/stationhydro/{code}/fiche"


@dataclass
class HydrometryRuntime:
    polling: SharedPolling[HydrometricObservation]
    client: HydrometryClient
    entries: set[str] = field(default_factory=set)


class HydrometryCoordinator(DataUpdateCoordinator[PollResult[HydrometricObservation]]):
    """Refresh one river station from the shared, rate-limited collector."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry,
                 polling: SharedPolling[HydrometricObservation]):
        super().__init__(
            hass, _LOGGER, config_entry=entry,
            name="HydroFrance hydrometry", update_interval=timedelta(minutes=5),
        )
        self.station = entry.data["code_station"]
        self.polling = polling
        self.collection_result: PollResult[HydrometricObservation] | None = None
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
        age = datetime.now(timezone.utc) - reading.measured_at
        return timedelta(0) <= age <= self.freshness_limit

    async def _async_update_data(self) -> PollResult[HydrometricObservation]:
        result = await self.polling.get(self.station, interval=self.polling_interval)
        self.collection_result = result
        if result.status not in ("ok", "empty"):
            raise UpdateFailed("River data source temporarily unavailable")
        return result


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    coordinator: HydrometryCoordinator = entry.runtime_data
    coordinator.apply_options(entry.options)
    coordinator.async_update_listeners()


async def _release(hass: HomeAssistant, entry: ConfigEntry, runtime: HydrometryRuntime) -> None:
    runtime.entries.discard(entry.entry_id)
    if not runtime.entries and hass.data.get(RUNTIME_KEY) is runtime:
        hass.data.pop(RUNTIME_KEY)
        await runtime.polling.close()


def _freshness_recheck(coordinator: HydrometryCoordinator):
    @callback
    def recheck(_now: datetime) -> None:
        # Runs in the event loop; only re-renders states from cached data.
        coordinator.async_update_listeners()

    return recheck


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
        coordinator = HydrometryCoordinator(hass, entry, runtime.polling)
        entry.runtime_data = coordinator
        await coordinator.async_config_entry_first_refresh()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        entry.async_on_unload(entry.add_update_listener(_async_options_updated))
        # Home Assistant stops notifying entities after repeated failures:
        # re-evaluate freshness so a long outage still turns data stale.
        entry.async_on_unload(async_track_time_interval(
            hass, _freshness_recheck(coordinator), FRESHNESS_CHECK,
        ))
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


class RiverEntity(CoordinatorEntity[HydrometryCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: HydrometryCoordinator, key: str):
        super().__init__(coordinator)
        entry = coordinator.config_entry
        assert entry is not None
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
        attributes = {
            "measured_at": reading.measured_at.isoformat(),
            "qualification": reading.qualification,
            "status": reading.status,
            "method": reading.method,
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
        return pair[0].value - pair[1].value if pair else None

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
        assert entry is not None
        attributes = {
            "code_station": self.coordinator.station,
            "code_site": entry.data.get("code_site"),
            "river": entry.data.get("river"),
        }
        return {key: value for key, value in attributes.items() if value is not None}


class RiverSourceProblem(RiverEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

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
        freshness = observation.freshness(datetime.now(timezone.utc), self.coordinator.freshness_limit)
        return None if freshness == "unknown" else freshness == "stale"


def river_sensors(coordinator: HydrometryCoordinator) -> list[SensorEntity]:
    return [
        RiverValueSensor(coordinator, "river_height", "height"),
        RiverValueSensor(coordinator, "river_flow", "flow"),
        RiverChangeSensor(coordinator, "river_height_change_24h", "height"),
        RiverChangeSensor(coordinator, "river_flow_change_24h", "flow"),
        RiverObservationDateSensor(coordinator, "river_last_observation"),
    ]


def river_binary_sensors(coordinator: HydrometryCoordinator) -> list[BinarySensorEntity]:
    return [
        RiverSourceProblem(coordinator, "source_unavailable"),
        RiverStaleProblem(coordinator, "stale_data"),
    ]
