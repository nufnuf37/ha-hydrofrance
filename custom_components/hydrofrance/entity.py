"""Shared station device identity."""
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PiezometryCoordinator


class StationEntity(CoordinatorEntity[PiezometryCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: PiezometryCoordinator, key: str):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.station}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.station)},
            name=f"Piézomètre {coordinator.station}",
            manufacturer="Hub'Eau / BRGM",
            model="Piezometric station",
            entry_type=DeviceEntryType.SERVICE,
        )
