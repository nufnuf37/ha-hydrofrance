"""Groundwater measurements and observation timestamp."""
from datetime import datetime, timezone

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
    if entry.runtime_data.ades_trends_enabled:
        from .trend_ha import ADESDepthTrendCoordinator, ADESDepthTrendSensor, WINDOWS

        live = entry.runtime_data
        trends = ADESDepthTrendCoordinator(hass, entry, live.station)
        await trends.async_refresh()
        async_add_entities([ADESDepthTrendSensor(trends, live, label) for label in WINDOWS])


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
            datetime.now(timezone.utc), self.coordinator.freshness_limit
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


    @property
    def extra_state_attributes(self):
        metadata = self.coordinator.station_metadata
        if metadata is None:
            return None
        attributes = {
            "station_name": metadata.name,
            "station_commune": metadata.commune or None,
            "station_commune_insee": metadata.commune_insee,
            "aquifer_codes": list(metadata.aquifer_codes) or None,
            "investigation_depth_m": metadata.investigation_depth_m,
        }
        return {key: value for key, value in attributes.items() if value is not None}
