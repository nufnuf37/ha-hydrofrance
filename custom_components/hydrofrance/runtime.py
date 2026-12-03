"""Integration lifecycle and ownership of the shared collector."""
from __future__ import annotations

from dataclasses import dataclass, field

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api.http import JsonClient
from .api.piezometry import PiezometryClient
from .const import DOMAIN
from .coordinator import PiezometryCoordinator
from .polling import SharedPolling

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


def create_client(hass: HomeAssistant) -> PiezometryClient:
    return PiezometryClient(JsonClient(
        async_get_clientsession(hass),
        allowed_hosts=frozenset({"hubeau.eaufrance.fr"}),
        transport_errors=(aiohttp.ClientError,),
    ))


@dataclass
class Runtime:
    polling: SharedPolling
    entries: set[str] = field(default_factory=set)


async def _release(hass: HomeAssistant, entry: ConfigEntry, runtime: Runtime) -> None:
    runtime.entries.discard(entry.entry_id)
    if not runtime.entries and hass.data.get(DOMAIN) is runtime:
        hass.data.pop(DOMAIN)
        await runtime.polling.close()


async def setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    runtime = hass.data.get(DOMAIN)
    if runtime is None:
        runtime = Runtime(SharedPolling(create_client(hass).latest))
        hass.data[DOMAIN] = runtime
    runtime.entries.add(entry.entry_id)
    coordinator = PiezometryCoordinator(hass, entry, runtime.polling)
    entry.runtime_data = coordinator
    try:
        await coordinator.async_config_entry_first_refresh()
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    except BaseException:
        await coordinator.async_shutdown()
        await _release(hass, entry, runtime)
        raise
    return True


async def unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_shutdown()
    runtime = hass.data.get(DOMAIN)
    if runtime is not None:
        await _release(hass, entry, runtime)
    return True
