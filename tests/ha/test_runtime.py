"""Initial tests against the actual Home Assistant runtime."""
import pytest
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.loader import async_get_integration
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.http import JsonClient


@pytest.mark.asyncio
async def test_custom_integration_manifest(hass):
    integration = await async_get_integration(hass, "hydrofrance")
    assert integration.domain == "hydrofrance"
    assert integration.manifest["version"] == "0.6.8"


@pytest.mark.asyncio
async def test_shared_ha_session(hass):
    session = async_get_clientsession(hass)
    client = JsonClient(session, allowed_hosts=frozenset({"hubeau.eaufrance.fr"}))
    assert client is not None
    assert async_get_clientsession(hass) is session
    assert not session.closed


@pytest.mark.asyncio
async def test_native_coordinator(hass):
    import logging

    async def update():
        return {"test": 1}

    entry = MockConfigEntry(domain="hydrofrance", title="Runtime test", data={})
    entry.add_to_hass(hass)
    coordinator = DataUpdateCoordinator(
        hass, logging.getLogger(__name__), name="hydrofrance_test",
        update_method=update, config_entry=entry,
    )
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.data == {"test": 1}
