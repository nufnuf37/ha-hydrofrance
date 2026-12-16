"""Native Home Assistant coverage for river station configuration (#48, #51).

Station names and codes are public Hub'Eau references; clients are simulated.
"""
import asyncio
from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock, patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType

from custom_components.hydrofrance.api.http import ApiUnavailable
from custom_components.hydrofrance.api.hydrometry import HydrometricStation
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.diagnostics import async_get_config_entry_diagnostics
from custom_components.hydrofrance.models import HydrometricObservation, HydrometricReading

CLIENT = "custom_components.hydrofrance.hydrometry_flow.create_hydrometry_client"


def station(code, name, river, distance=None, in_service=True):
    return HydrometricStation(
        code, code[:8], name, river, "TOURS", "37261", 0.7, 47.4, in_service, None, "STD", distance,
    )


LOIRE = station("K490003010", "La Loire à Tours - Pont Mirabeau", "la Loire", 1.1)
CHER = station("K671091001", "Le Cher à Tours - Pont Saint-Sauveur", "le Cher", 2.3)
CHOISILLE = station("K493000201", "La Choisille à Fondettes", "la Choisille", 8.0)
MONTLOUIS = station("K664001010", "Le Cher à Montlouis-sur-Loire", "le Cher", 9.0)
NO_RIVER = station("K488000301", "[La Brenne] à Vernou-sur-Brenne", None, 12.0)


def observation(code, age=timedelta(minutes=10), flow=True):
    measured = datetime.now(timezone.utc) - age
    return HydrometricObservation(
        code, datetime.now(timezone.utc), HydrometricReading(1.144, measured),
        HydrometricReading(196.0, measured) if flow else None,
    )


def fake_client(stations=(), latest=None, by_code=None):
    client = MagicMock()
    client.discover = AsyncMock(return_value=list(stations))
    client.latest = AsyncMock(side_effect=latest or (lambda code, **kw: observation(code)))
    client.station_by_code = AsyncMock(return_value=by_code)
    return client


async def _menu(hass, step):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert "hydrometry" in result["menu_options"]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "hydrometry"})
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": step})


async def test_coordinates_discovery_with_river_filter_creates_entry(hass):
    client = fake_client([LOIRE, CHER, CHOISILLE])
    with patch(CLIENT, return_value=client):
        result = await _menu(hass, "hydrometry_coordinates")
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "latitude": 47.394, "longitude": 0.684, "radius_km": 20, "river": "loire",
        })
        assert result["step_id"] == "hydrometry_station"
        choices = result["data_schema"].schema["code_station"].container
        assert list(choices) == ["K490003010"]
        assert "H 1.14 m" in choices["K490003010"] and "Q 196.0 m³/s" in choices["K490003010"]
        # Probes read few rows; the window still reaches stale measurements.
        assert client.latest.await_args.kwargs["max_rows"] <= 4
        assert client.latest.await_args.kwargs["window"] >= timedelta(hours=24)
        created = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"code_station": "K490003010"},
        )
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert created["title"] == "La Loire à Tours - Pont Mirabeau"
    assert created["data"] == {
        "entry_type": "hydrometry", "code_station": "K490003010", "code_site": "K4900030",
        "name": "La Loire à Tours - Pont Mirabeau", "river": "la Loire",
    }
    entry = created["result"]
    assert entry.unique_id == "hydrometry:K490003010"
    assert "latitude" not in entry.data and "longitude" not in entry.data
    await hass.async_block_till_done()
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["code_station"] == "K490003010"
    assert "latitude" not in str(diagnostics)


async def test_accents_and_case_are_ignored_in_river_filter(hass):
    with patch(CLIENT, return_value=fake_client([CHER, LOIRE])):
        result = await _menu(hass, "hydrometry_home")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"radius_km": 20, "river": "  LE CHÉR "},
        )
    assert list(result["data_schema"].schema["code_station"].container) == ["K671091001"]


async def test_river_filter_uses_station_name_only_without_river(hass):
    with patch(CLIENT, return_value=fake_client([LOIRE, MONTLOUIS, NO_RIVER])):
        result = await _menu(hass, "hydrometry_home")
        loire = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"radius_km": 20, "river": "Loire"},
        )
        assert list(loire["data_schema"].schema["code_station"].container) == ["K490003010"]
        result = await _menu(hass, "hydrometry_home")
        brenne = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"radius_km": 20, "river": "brenne"},
        )
    assert list(brenne["data_schema"].schema["code_station"].container) == ["K488000301"]


async def test_all_probes_failing_is_a_connection_error(hass):
    def latest(code, **kwargs):
        raise ApiUnavailable()

    with patch(CLIENT, return_value=fake_client([LOIRE, CHER], latest=latest)):
        result = await _menu(hass, "hydrometry_home")
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"radius_km": 20})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_time_budget_keeps_partial_results(hass):
    async def latest(code, **kwargs):
        if code == "K490003010":
            return observation(code)
        await asyncio.sleep(10)

    with patch(CLIENT, return_value=fake_client([LOIRE, CHER], latest=latest)), patch(
        "custom_components.hydrofrance.hydrometry_flow.HYDROMETRY_DISCOVERY_TIMEOUT", 0.2,
    ):
        result = await _menu(hass, "hydrometry_home")
        partial = await hass.config_entries.flow.async_configure(result["flow_id"], {"radius_km": 20})
        assert list(partial["data_schema"].schema["code_station"].container) == ["K490003010"]

    async def slow(code, **kwargs):
        await asyncio.sleep(10)

    with patch(CLIENT, return_value=fake_client([LOIRE], latest=slow)), patch(
        "custom_components.hydrofrance.hydrometry_flow.HYDROMETRY_DISCOVERY_TIMEOUT", 0.2,
    ):
        result = await _menu(hass, "hydrometry_home")
        empty = await hass.config_entries.flow.async_configure(result["flow_id"], {"radius_km": 20})
    assert empty["errors"] == {"base": "cannot_connect"}


async def test_stale_empty_and_failed_probes_are_not_offered(hass):
    def latest(code, **kwargs):
        if code == "K490003010":
            return observation(code, age=timedelta(hours=7))
        if code == "K671091001":
            return None
        raise ApiUnavailable()

    with patch(CLIENT, return_value=fake_client([LOIRE, CHER], latest=latest)):
        result = await _menu(hass, "hydrometry_home")
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"radius_km": 20})
    assert result["errors"] == {"base": "no_recent_stations"}

    with patch(CLIENT, return_value=fake_client([CHOISILLE, LOIRE], latest=lambda code, **kw: (
        observation(code, flow=False) if code == "K493000201" else (_ for _ in ()).throw(ApiUnavailable())
    ))):
        result = await _menu(hass, "hydrometry_home")
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"radius_km": 20})
    # A station without discharge remains a valid height station.
    choices = result["data_schema"].schema["code_station"].container
    assert list(choices) == ["K493000201"] and "Q " not in choices["K493000201"]


async def test_no_station_and_unavailable_source(hass):
    with patch(CLIENT, return_value=fake_client([])):
        result = await _menu(hass, "hydrometry_home")
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"radius_km": 5})
    assert result["errors"] == {"base": "no_stations"}
    client = fake_client()
    client.discover.side_effect = ApiUnavailable()
    with patch(CLIENT, return_value=client):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"radius_km": 5})
    assert result["errors"] == {"base": "cannot_connect"}
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_code_entry_validation_and_duplicates(hass):
    with patch(CLIENT, return_value=fake_client(by_code=None)):
        result = await _menu(hass, "hydrometry_code")
        bad = await hass.config_entries.flow.async_configure(result["flow_id"], {"code_station": "K49"})
        assert bad["errors"] == {"code_station": "invalid_hydrometry_code"}
        missing = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"code_station": "Z999999999"},
        )
        assert missing["errors"] == {"base": "hydrometry_not_found"}
    closed = station("K490003101", "La Loire à Tours - ANCIENNE", None, in_service=False)
    with patch(CLIENT, return_value=fake_client(by_code=closed)):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"code_station": "K490003101"},
        )
    assert result["errors"] == {"base": "hydrometry_closed"}

    MockConfigEntry(
        domain=DOMAIN, unique_id="hydrometry:K490003010",
        data={"entry_type": "hydrometry", "code_station": "K490003010", "code_site": "K4900030"},
    ).add_to_hass(hass)
    with patch(CLIENT, return_value=fake_client(by_code=LOIRE)):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"code_station": " k490003010 "},
        )
        assert result["step_id"] == "hydrometry_station"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"code_station": "K490003010"},
        )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_selected_station_rechecked_before_creation(hass):
    client = fake_client(by_code=LOIRE)
    with patch(CLIENT, return_value=client):
        result = await _menu(hass, "hydrometry_code")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"code_station": "K490003010"},
        )
        client.latest.side_effect = lambda code, **kw: observation(code, age=timedelta(hours=8))
        stale = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"code_station": "K490003010"},
        )
        assert stale["errors"] == {"base": "hydrometry_stale_station"}
        client.latest.side_effect = lambda code, **kw: None
        empty = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"code_station": "K490003010"},
        )
    assert empty["errors"] == {"base": "no_measurements"}
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_options_reconfigure_and_unload_with_groundwater_untouched(hass):
    groundwater = MockConfigEntry(
        domain=DOMAIN, unique_id="BSS003FVEA", title="Piézomètre BSS003FVEA",
        data={"bss_id": "BSS003FVEA", "code_bss": "04573X0099/P", "aquifer_codes": []},
        options={"scan_interval_minutes": 240},
    )
    groundwater.add_to_hass(hass)
    entry = MockConfigEntry(
        domain=DOMAIN, unique_id="hydrometry:K671091001", title="Le Cher à Tours",
        data={"entry_type": "hydrometry", "code_station": "K671091001", "code_site": "K6710910",
              "name": "Le Cher à Tours", "river": "le Cher"},
    )
    entry.add_to_hass(hass)
    collector = AsyncMock()
    collector.latest.side_effect = lambda code: observation(code)
    with patch("custom_components.hydrofrance.hydrometry_ha.create_hydrometry_client",
               return_value=collector):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "hydrometry_collection"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"scan_interval_minutes": 60, "stale_hours": 6},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"scan_interval_minutes": 60}

    result = await hass.config_entries.options.async_init(entry.entry_id)
    rejected = None
    try:
        rejected = await hass.config_entries.options.async_configure(
            result["flow_id"], {"scan_interval_minutes": 5, "stale_hours": 6},
        )
    except Exception as err:  # voluptuous rejects values outside the bounds
        assert "scan_interval_minutes" in str(err) or "value must be" in str(err)
    assert rejected is None or rejected["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    assert result["type"] is FlowResultType.ABORT

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is config_entries.ConfigEntryState.NOT_LOADED

    # The groundwater entry keeps its own options flow, data and options.
    result = await hass.config_entries.options.async_init(groundwater.entry_id)
    assert result["type"] is FlowResultType.MENU and result["step_id"] == "init"
    assert "collection" in result["menu_options"]
    hass.config_entries.options.async_abort(result["flow_id"])
    assert groundwater.data["bss_id"] == "BSS003FVEA"
    assert groundwater.options == {"scan_interval_minutes": 240}
