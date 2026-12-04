"""Native Home Assistant coverage for distribution-network configuration."""

from datetime import date
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.hydrofrance.api.udi import UDI_URL, NetworkLink
from custom_components.hydrofrance.const import DOMAIN


async def _start(hass, manual=False):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "udi"},
    )
    assert result["step_id"] == "udi"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"commune_code": "75056", "edition_year": 2025, "manual": manual},
    )


async def test_explicit_multiple_networks_and_reconfiguration(hass):
    links = (
        NetworkLink("75056", "PARIS", "075000221", "CENTRE", date(2010, 9, 2), 2025),
        NetworkLink("75056", "PARIS", "075000222", "NORD OUEST", None, 2025),
    )
    with patch("custom_components.hydrofrance.udi_flow.discover_networks", return_value=links):
        result = await _start(hass)
        assert result["step_id"] == "udi_selection"
        rejected = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"networks": []},
        )
        assert rejected["type"] is FlowResultType.FORM
        assert hass.config_entries.async_entries(DOMAIN) == []
        created = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"networks": ["075000221", "075000222"]},
        )
        assert created["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        entry = created["result"]
        registry = er.async_get(hass)
        first = registry.async_get_entity_id("sensor", DOMAIN, "udi:75056:075000221")
        second = registry.async_get_entity_id("sensor", DOMAIN, "udi:75056:075000222")
        assert first and second
        assert hass.states.get(first).attributes["source"] == UDI_URL

        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"edition_year": 2025, "manual": False},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"networks": ["075000221"]},
        )
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "reconfigure_successful"
        await hass.async_block_till_done()
        assert registry.async_get_entity_id("sensor", DOMAIN, "udi:75056:075000221") == first
        assert registry.async_get_entity_id("sensor", DOMAIN, "udi:75056:075000222") == second
        assert hass.states.get(first).state == "075000221"


async def test_manual_network_is_a_user_declaration(hass):
    result = await _start(hass, manual=True)
    assert result["step_id"] == "udi_manual"
    rejected = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"network_codes": "123"},
    )
    assert rejected["errors"] == {"network_codes": "udi_invalid_network_codes"}
    created = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"network_codes": "075000221, 075000221, 075000222"},
    )
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert list(created["data"]["networks"]) == ["075000221", "075000222"]
    assert created["data"]["networks"]["075000221"]["source"] is None
