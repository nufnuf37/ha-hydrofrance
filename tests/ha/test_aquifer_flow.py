"""Piezometers proposed by confirmed aquifer (#240)."""
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.geo import CommuneCentre
from custom_components.hydrofrance.api.http import ApiUnavailable, RateLimited
from custom_components.hydrofrance.api.piezometry import Station
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.models import GroundwaterObservation

CODE = "123AE05"
CENTRE = CommuneCentre("37031", "Bourgueil", "37", 47.28, 0.17)
MODULE = "custom_components.hydrofrance.aquifer_flow"


def station(bss_id, distance):
    return Station(bss_id, f"{bss_id}/F", 0.2, 47.3, (CODE,), distance, "Commune")


def drinking_water(status="user_confirmed"):
    return MockConfigEntry(domain=DOMAIN, unique_id="udi:37031", data={
        "entry_type": "distribution_networks", "commune_code": "37031", "edition_year": 2026, "networks": {},
        "resource": {"kind": "local_aquifer", "status": "user_declaration", "ids": ["BSS001HMAP"],
                     "aquifers": [{"bdlisa_code": CODE, "station_bss_id": "BSS001HMAP", "status": status}]},
    })


def piezometry(ages):
    """Stations by code: (distance in km, age of the latest measurement in hours)."""
    client = AsyncMock()
    client.discover.return_value = [station(key, distance) for key, (distance, _) in ages.items()]

    async def latest(bss_id, code_bss):
        now = datetime.now(UTC)
        return GroundwaterObservation(bss_id, code_bss, now - timedelta(hours=ages[bss_id][1]), now, 3.0, 30.0)

    client.latest.side_effect = latest
    return client


async def start(hass, client, centre=CENTRE):
    lookup = AsyncMock(side_effect=centre) if isinstance(centre, Exception) else AsyncMock(return_value=centre)
    with patch(f"{MODULE}.create_client", return_value=client), patch(f"{MODULE}.commune_by_code", lookup):
        flow = hass.config_entries.flow
        result = await flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        result = await flow.async_configure(result["flow_id"], {"next_step_id": "aquifer"})
        assert result["step_id"] == "aquifer"
        return await flow.async_configure(result["flow_id"], {"aquifer": f"37031:{CODE}"})


def choices(result, key):
    return list(next(v for k, v in result["data_schema"].schema.items() if k == key).container)


async def test_stations_of_the_confirmed_aquifer(hass):
    drinking_water().add_to_hass(hass)
    client = piezometry({
        "BSS001AAAA": (5.0, 30), "BSS001BBBB": (40.0, 2), "BSS001CCCC": (12.0, 5), "BSS001DDDD": (1.0, 90),
    })
    result = await start(hass, client)
    assert result["step_id"] == "aquifer_station"
    # Measured today first, then the nearest; the stale station is not offered.
    assert choices(result, "bss_id") == ["BSS001CCCC", "BSS001BBBB", "BSS001AAAA"]
    # Nothing is preselected.
    assert next(iter(result["data_schema"].schema)).default.__class__.__name__ == "Undefined"
    client.discover.assert_awaited_once_with(47.28, 0.17, 50, bdlisa_code=CODE)

    with patch("custom_components.hydrofrance.config_flow.create_client", return_value=client), patch(
        "custom_components.hydrofrance.async_setup_entry", new=AsyncMock(return_value=True),
    ):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"bss_id": "BSS001BBBB"})
        await hass.async_block_till_done()
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        "bss_id": "BSS001BBBB", "code_bss": "BSS001BBBB/F", "aquifer_codes": [CODE],
    }


@pytest.mark.parametrize("ages", [{}, {"BSS001AAAA": (5.0, 90)}])
async def test_no_station_is_said_and_distance_stays_a_choice(hass, ages):
    drinking_water().add_to_hass(hass)
    result = await start(hass, piezometry(ages))
    assert result["type"] == FlowResultType.MENU and result["step_id"] == "aquifer_none"
    assert result["menu_options"] == ["aquifer", "commune"]
    assert result["description_placeholders"] == {"code": CODE, "radius": "50"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "commune"})
    assert result["step_id"] == "commune"


@pytest.mark.parametrize("status", [None, "candidate"])
async def test_no_confirmed_aquifer(hass, status):
    if status:
        drinking_water(status).add_to_hass(hass)
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "aquifer"})
    assert result["type"] == FlowResultType.ABORT and result["reason"] == "no_confirmed_aquifer"


@pytest.mark.parametrize("centre", [None, ApiUnavailable()])
async def test_town_centre_unavailable(hass, centre):
    drinking_water().add_to_hass(hass)
    client = piezometry({})
    result = await start(hass, client, centre)
    assert result["errors"] == {"base": "geo_unavailable"}
    client.discover.assert_not_awaited()


@pytest.mark.parametrize("error", [ApiUnavailable(), RateLimited(60)])
async def test_provider_failure_is_not_an_empty_aquifer(hass, error):
    drinking_water().add_to_hass(hass)
    client = piezometry({"BSS001AAAA": (5.0, 1)})
    client.latest.side_effect = error
    result = await start(hass, client)
    assert result["step_id"] == "aquifer" and result["errors"] == {"base": "cannot_connect"}
