"""Freshness and upstream availability diagnostics."""
from datetime import datetime, timezone

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.helpers.entity import EntityCategory

from .entity import StationEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        SourceProblem(entry.runtime_data, "source_unavailable"),
        StaleProblem(entry.runtime_data, "stale_data"),
    ])


class SourceProblem(StationEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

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
        freshness = observation.freshness(datetime.now(timezone.utc), self.coordinator.freshness_limit)
        return None if freshness == "unknown" else freshness == "stale"
