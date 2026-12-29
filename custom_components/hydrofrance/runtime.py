"""Integration lifecycle and ownership of the shared collector."""
from __future__ import annotations

from dataclasses import dataclass, field

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api.bdlisa import MAX_LOG_BYTES
from .api.http import JsonClient
from .api.piezometry import PiezometryClient
from .const import (
    CONF_ADES_TRENDS,
    DOMAIN,
    HYDROMETRY_ENTRY_TYPE,
    LOCATION_ENTRY_TYPE,
    RAINFALL_ENTRY_TYPE,
)
from .coordinator import PiezometryCoordinator
from .freshness_ha import track_freshness
from .history_ha import HistoryJobs
from .polling import SharedPolling, groundwater_identity
from .udi_flow import UDI_ENTRY_TYPE

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


def create_client(hass: HomeAssistant) -> PiezometryClient:
    return PiezometryClient(JsonClient(
        async_get_clientsession(hass),
        allowed_hosts=frozenset({"hubeau.eaufrance.fr"}),
        transport_errors=(aiohttp.ClientError,),
    ))


def create_geo_client(hass: HomeAssistant) -> JsonClient:
    return JsonClient(
        async_get_clientsession(hass),
        allowed_hosts=frozenset({"geo.api.gouv.fr"}),
        timeout=10,
        attempts=1,
        transport_errors=(aiohttp.ClientError,),
    )


def create_bdlisa_client(hass: HomeAssistant) -> JsonClient:
    return JsonClient(
        async_get_clientsession(hass),
        allowed_hosts=frozenset({"reseau.eaufrance.fr"}),
        timeout=4,
        max_bytes=MAX_LOG_BYTES,
        attempts=1,
        transport_errors=(aiohttp.ClientError,),
    )


@dataclass
class Runtime:
    polling: SharedPolling
    client: PiezometryClient
    history: HistoryJobs
    entries: set[str] = field(default_factory=set)
    station_codes: dict[str, str] = field(default_factory=dict)


async def _release(hass: HomeAssistant, entry: ConfigEntry, runtime: Runtime) -> None:
    runtime.entries.discard(entry.entry_id)
    station = entry.data["bss_id"]
    runtime.station_codes.pop(station, None)
    await runtime.history.release_station(station)
    if not runtime.entries and hass.data.get(DOMAIN) is runtime:
        hass.data.pop(DOMAIN)
        await runtime.polling.close()


async def _async_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    coordinator = entry.runtime_data
    if entry.options.get(CONF_ADES_TRENDS, False) != coordinator.ades_trends_enabled:
        await hass.config_entries.async_reload(entry.entry_id)
        return
    coordinator.apply_options(entry.options)
    coordinator.async_update_listeners()


async def _async_udi_options_updated(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if entry.data.get("entry_type") == HYDROMETRY_ENTRY_TYPE:
        from .hydrometry_ha import setup_hydrometry_entry

        return await setup_hydrometry_entry(hass, entry)
    if entry.data.get("entry_type") == LOCATION_ENTRY_TYPE:
        from .restrictions_ha import setup_location_entry

        return await setup_location_entry(hass, entry)
    if entry.data.get("entry_type") == RAINFALL_ENTRY_TYPE:
        from .rainfall_ha import setup_rainfall_entry

        return await setup_rainfall_entry(hass, entry)
    if entry.data.get("entry_type") == UDI_ENTRY_TYPE:
        await hass.config_entries.async_forward_entry_setups(entry, [Platform.SENSOR])
        entry.async_on_unload(entry.add_update_listener(_async_udi_options_updated))
        return True
    runtime = hass.data.get(DOMAIN)
    if runtime is None:
        client = create_client(hass)
        codes: dict[str, str] = {}

        async def fetch(station: str):
            return await client.latest(station, codes.get(station))

        runtime = Runtime(SharedPolling(fetch, identity=groundwater_identity), client, HistoryJobs(hass, client), station_codes=codes)
        hass.data[DOMAIN] = runtime
    runtime.entries.add(entry.entry_id)
    if code_bss := entry.data.get("code_bss"):
        runtime.station_codes[entry.data["bss_id"]] = code_bss
    coordinator = PiezometryCoordinator(hass, entry, runtime.polling)
    entry.runtime_data = coordinator
    try:
        await coordinator.async_config_entry_first_refresh()
        await coordinator.async_load_station_metadata(runtime.client)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        entry.async_on_unload(entry.add_update_listener(_async_options_updated))
        track_freshness(hass, entry, coordinator)
    except BaseException:
        await coordinator.async_shutdown()
        await _release(hass, entry, runtime)
        raise
    return True


async def unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if entry.data.get("entry_type") == HYDROMETRY_ENTRY_TYPE:
        from .hydrometry_ha import unload_hydrometry_entry

        return await unload_hydrometry_entry(hass, entry)
    if entry.data.get("entry_type") == LOCATION_ENTRY_TYPE:
        from .restrictions_ha import unload_location_entry

        return await unload_location_entry(hass, entry)
    if entry.data.get("entry_type") == RAINFALL_ENTRY_TYPE:
        from .rainfall_ha import unload_rainfall_entry

        return await unload_rainfall_entry(hass, entry)
    if entry.data.get("entry_type") == UDI_ENTRY_TYPE:
        return await hass.config_entries.async_unload_platforms(entry, [Platform.SENSOR])
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    await entry.runtime_data.async_shutdown()
    runtime = hass.data.get(DOMAIN)
    if runtime is not None:
        await _release(hass, entry, runtime)
    return True
