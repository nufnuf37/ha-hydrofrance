"""Freshness and upstream availability diagnostics."""
from datetime import UTC, datetime

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.helpers.entity import EntityCategory

from .const import HYDROMETRY_ENTRY_TYPE, LOCATION_ENTRY_TYPE
from .entity import StationEntity


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data.get("entry_type") == HYDROMETRY_ENTRY_TYPE:
        from .hydrometry_ha import river_binary_sensors

        async_add_entities(river_binary_sensors(entry.runtime_data))
        return
    if entry.data.get("entry_type") == LOCATION_ENTRY_TYPE:
        from .restrictions_ha import restriction_binary_sensors
        from .vigilance_ha import VigilanceCoordinator, vigilance_binary_sensors

        for subentry_id, coordinator in entry.runtime_data.items():
            entities = (
                vigilance_binary_sensors(coordinator) if isinstance(coordinator, VigilanceCoordinator)
                else restriction_binary_sensors(coordinator)
            )
            async_add_entities(entities, config_subentry_id=subentry_id)
        return
    async_add_entities([
        SourceProblem(entry.runtime_data, "source_unavailable"),
        StaleProblem(entry.runtime_data, "stale_data"),
    ])


class SourceProblem(StationEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    @property
    def available(self):
        return True

    @property
    def is_on(self):
        return not self.coordinator.last_update_success


class StaleProblem(SourceProblem):
    @property
    def is_on(self):
        observation = self.coordinator.data.observation if self.coordinator.data else None
        if observation is None:
            return None
        freshness = observation.freshness(datetime.now(UTC), self.coordinator.freshness_limit)
        return None if freshness == "unknown" else freshness == "stale"
