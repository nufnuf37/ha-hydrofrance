"""Groundwater measurements and observation timestamp."""
from datetime import UTC, datetime

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import UnitOfLength
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityCategory

from .const import (
    DOMAIN,
    HYDROMETRY_ENTRY_TYPE,
    LOCATION_ENTRY_TYPE,
    RAINFALL_ENTRY_TYPE,
)
from .data_sources import (
    AQUIFER_ATTRIBUTION,
    DIS_ATTRIBUTION,
    DIS_PAGE_URL,
    DOCUMENTED_RESOURCE_ATTRIBUTION,
)
from .entity import StationEntity
from .provenance import EvidenceKind
from .resource_evidence import BRGM_URL, DOCUMENTED_LABELS, EAU_DE_PARIS_URL
from .sise_upstream import PLV_URL
from .udi_flow import UDI_ENTRY_TYPE


async def async_setup_entry(hass, entry, async_add_entities):
    if entry.data.get("entry_type") == HYDROMETRY_ENTRY_TYPE:
        from .hydrometry_ha import river_sensors

        async_add_entities(river_sensors(entry.runtime_data))
        return
    if entry.data.get("entry_type") == RAINFALL_ENTRY_TYPE:
        from .rainfall_ha import rainfall_sensors

        async_add_entities(rainfall_sensors(entry))
        return
    if entry.data.get("entry_type") == LOCATION_ENTRY_TYPE:
        from .restrictions_ha import restriction_sensors
        from .vigilance_ha import VigilanceCoordinator, vigilance_sensors

        for subentry_id, coordinator in entry.runtime_data.items():
            entities = (
                vigilance_sensors(coordinator) if isinstance(coordinator, VigilanceCoordinator)
                else restriction_sensors(coordinator)
            )
            async_add_entities(entities, config_subentry_id=subentry_id)
        return
    if entry.data.get("entry_type") == UDI_ENTRY_TYPE:
        from .drinking_water_ha import quality_sensors

        async_add_entities([
            *(
                DistributionNetworkSensor(entry.data, code, network)
                for code, network in entry.data["networks"].items()
            ),
            *_configured_resource_sensors(entry.data),
        ])
        async_add_entities(await quality_sensors(hass, entry))
        return
    async_add_entities([
        GroundwaterSensor(entry.runtime_data, "groundwater_depth", "depth_m"),
        GroundwaterSensor(entry.runtime_data, "groundwater_elevation", "elevation_ngf_m"),
        ObservationDateSensor(entry.runtime_data, "last_observation"),
    ])
    if entry.runtime_data.ades_trends_enabled:
        from .trend_ha import WINDOWS, ADESDepthTrendCoordinator, ADESDepthTrendSensor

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
            datetime.now(UTC), self.coordinator.freshness_limit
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


class DistributionNetworkSensor(SensorEntity):
    """Describe a configured UDI with its stated source."""

    _attr_has_entity_name = True
    _attr_translation_key = "distribution_network"

    def __init__(self, data, code, network):
        commune = data["commune_code"]
        self._attr_unique_id = f"udi:{commune}:{code}"
        self._attr_native_value = code
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, self._attr_unique_id)},
            name=network["name"],
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=DIS_PAGE_URL,
        )
        # A code typed by the user is not credited to the ministry.
        if network["source"]:
            self._attr_attribution = DIS_ATTRIBUTION
        self._attr_extra_state_attributes = {
            "commune_code": commune,
            "edition_year": data["edition_year"],
            "supply_start_dates": network["starts"],
            "source": network["source"],
            "provenance": "official" if network["source"] else "user_declaration",
        }


def _configured_resource_sensors(data):
    resource = data.get("resource", {})
    network = resource.get("network")
    if network is not None and network not in data["networks"]:
        return []
    kind = resource.get("kind", "unknown")
    if resource.get("status") == "user_declaration":
        return [
            WaterResourceSensor(data, kind, code=code)
            for code in resource.get("ids", ())
        ]
    if kind == "distributed" and network is not None:
        if resource.get("status") == "documented":
            documented = [
                WaterResourceSensor(data, kind, network=network, code=code)
                for code in resource.get("ids", ()) if code in DOCUMENTED_LABELS
            ]
            if documented:
                return documented
        return [WaterResourceSensor(data, kind, network=network)]
    if resource:
        return [WaterResourceSensor(data, "unknown")]
    return []


class WaterResourceSensor(SensorEntity):
    """Describe a configured resource without changing the existing UDI sensor."""

    _attr_has_entity_name = True
    _attr_translation_key = "water_resource"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, data, kind, *, network=None, code=None):
        commune = data["commune_code"]
        scope = network if network is not None else kind
        if network is not None:
            device_id = f"udi:{commune}:{network}"
            device_name = data["networks"][network]["name"]
        else:
            device_id = f"resource:{commune}:{scope}:{code or 'unknown'}"
            device_name = code or f"HydroFrance · {commune}"
        self._attr_unique_id = f"resource:{commune}:{scope}:{code or 'unknown'}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            name=device_name,
            entry_type=DeviceEntryType.SERVICE,
        )
        self._attr_native_value = DOCUMENTED_LABELS.get(code, code) if network else code
        attributes = {"resource_kind": kind}
        if network is not None:
            self._attr_attribution = DIS_ATTRIBUTION if code is None else DOCUMENTED_RESOURCE_ATTRIBUTION
            attributes.update({
                "dis_sample_date": data["resource"]["sample_date"],
                "dis_source": PLV_URL,
            })
        if network is not None and code is not None:
            attributes.update({
                "source": EAU_DE_PARIS_URL,
                "reference": BRGM_URL,
                "provenance": EvidenceKind.DATED_DOCUMENT.value,
                "confidence": "documented",
                "active_abstractions": "unknown",
                "aquifer_proportions": "unknown",
            })
        else:
            attributes.update({
                "provenance": (
                    EvidenceKind.USER_DECLARATION.value if code else EvidenceKind.UNKNOWN.value
                ),
                "confidence": "unknown",
            })
        if code is not None and network is None and kind in ("local_aquifer", "personal_well"):
            confirmed = sorted(
                aquifer["bdlisa_code"] for aquifer in data["resource"].get("aquifers", ())
                if aquifer.get("status") == "user_confirmed" and aquifer.get("station_bss_id") == code
            )
            attributes["aquifer_status"] = "user_confirmed" if confirmed else "unknown"
            if confirmed:
                self._attr_attribution = AQUIFER_ATTRIBUTION
                attributes.update({"aquifer_codes": confirmed, "aquifer_source_station": code})
        self._attr_extra_state_attributes = attributes
