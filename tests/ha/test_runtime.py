"""Initial tests against the actual Home Assistant runtime."""
import pytest

from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.loader import async_get_integration
from custom_components.hydrofrance.api.http import JsonClient


@pytest.mark.asyncio
async def test_custom_integration_manifest(hass):
    integration = await async_get_integration(hass, "hydrofrance")
    assert integration.domain == "hydrofrance"
    assert integration.manifest["version"] == "0.0.1"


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

    coordinator = DataUpdateCoordinator(
        hass, logging.getLogger(__name__), name="hydrofrance_test",
        update_method=update,
    )
    await coordinator.async_refresh()
    assert coordinator.last_update_success
    assert coordinator.data == {"test": 1}
