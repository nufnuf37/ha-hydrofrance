"""HydroFrance custom integration."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigEntry
    from homeassistant.core import HomeAssistant


async def async_setup(hass: HomeAssistant, config: dict) -> bool:
    from .history_ha import register_actions

    register_actions(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    from .runtime import setup_entry

    return await setup_entry(hass, entry)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    from .runtime import unload_entry

    return await unload_entry(hass, entry)


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    from .const import LOCATION_ENTRY_TYPE

    if entry.data.get("entry_type") == LOCATION_ENTRY_TYPE:
        from .restrictions_ha import remove_location_entry

        # Repairs of a removed place; Recorder history is left to its purge.
        remove_location_entry(hass, entry)
