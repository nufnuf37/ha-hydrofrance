"""Groundwater measurements and observation timestamp."""
from datetime import datetime, timedelta, timezone

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import UnitOfLength
from homeassistant.helpers.entity import EntityCategory

from .entity import StationEntity


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([
        GroundwaterSensor(entry.runtime_data, "groundwater_depth", "depth_m"),
        GroundwaterSensor(entry.runtime_data, "groundwater_elevation", "elevation_ngf_m"),
        ObservationDateSensor(entry.runtime_data, "last_observation"),
    ])


class GroundwaterSensor(StationEntity, SensorEntity):
    _attr_native_unit_of_measurement = UnitOfLength.METERS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_suggested_display_precision = 3

    def __init__(self, coordinator, key, field):
        super().__init__(coordinator, key)
        self._field = field

    @property
    def available(self):
        observation = self.coordinator.data.observation if self.coordinator.data else None
        return bool(super().available and observation and observation.freshness(
            datetime.now(timezone.utc), timedelta(hours=48)
        ) == "fresh")

    @property
    def native_value(self):
        observation = self.coordinator.data.observation if self.coordinator.data else None
        return getattr(observation, self._field) if observation else None


class ObservationDateSensor(StationEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def available(self):
        return True

    @property
    def native_value(self):
        observation = self.coordinator.data.observation if self.coordinator.data else None
        return observation.measured_at if observation else None
