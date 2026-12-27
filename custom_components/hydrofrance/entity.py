"""Shared station device identity."""
from urllib.parse import urlencode

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PiezometryCoordinator
from .data_sources import PIEZOMETRY_ATTRIBUTION


def station_device_info(coordinator: PiezometryCoordinator) -> DeviceInfo:
    """Use the same device identity for live and historical entities."""
    # Built in one call: device infos are dataclasses from HA 2026.12, and
    # setting a key afterwards stops working in 2027.12 (#244).
    url = None
    if metadata := coordinator.station_metadata:
        url = f"https://ades.eaufrance.fr/Fiche/PtEau?{urlencode({'Code': metadata.code_bss})}"
    return DeviceInfo(
        identifiers={(DOMAIN, coordinator.station)},
        name=f"Piézomètre {coordinator.station}",
        manufacturer="Hub'Eau / BRGM",
        model="Piezometric station",
        entry_type=DeviceEntryType.SERVICE,
        configuration_url=url,
    )


class StationEntity(CoordinatorEntity[PiezometryCoordinator]):
    _attr_attribution = PIEZOMETRY_ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(self, coordinator: PiezometryCoordinator, key: str):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.station}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = station_device_info(coordinator)
