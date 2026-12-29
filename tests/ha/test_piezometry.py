"""Native HA configuration and setup/unload tests with mocked upstream."""
import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType, UnknownFlow
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.bdlisa import BdlisaLog
from custom_components.hydrofrance.api.geo import CommuneCentre
from custom_components.hydrofrance.api.http import ApiUnavailable, RateLimited
from custom_components.hydrofrance.api.piezometry import Station, StationReference
from custom_components.hydrofrance.const import (
    CONF_SCAN_INTERVAL_MINUTES,
    CONF_STALE_HOURS,
)
from custom_components.hydrofrance.data_sources import PIEZOMETRY_ATTRIBUTION
from custom_components.hydrofrance.diagnostics import async_get_config_entry_diagnostics
from custom_components.hydrofrance.models import GroundwaterObservation
from custom_components.hydrofrance.polling import SharedPolling

DOMAIN = "hydrofrance"
STATION = Station("BSS001FHPZ", "04578X0102/FAEP", 0.684, 47.394, ("123AE05",), 0.35)


def observation():
    now = datetime.now(UTC)
    return GroundwaterObservation(STATION.bss_id, STATION.code_bss, now, now, 12.5, 65.2)


@pytest.mark.asyncio
async def test_config_flow(hass):
    client = AsyncMock()
    client.discover.return_value = [STATION]
    client.latest.return_value = observation()
    with patch("custom_components.hydrofrance.config_flow.create_client", return_value=client), patch(
        "custom_components.hydrofrance.async_setup_entry", new=AsyncMock(return_value=True)
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        assert result["type"] == FlowResultType.MENU
        assert result["menu_options"] == ["my_home", "home", "coordinates", "commune", "aquifer", "bss", "udi", "hydrometry", "rainfall", "location"]
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "next_step_id": "coordinates",
        })
        assert result["step_id"] == "coordinates"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "latitude": 47.394, "longitude": 0.684, "radius_km": 20,
        })
        assert result["step_id"] == "station"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "bss_id": STATION.bss_id,
        })
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert result["data"]["bss_id"] == STATION.bss_id
        assert "latitude" not in result["data"]
        await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_abort_before_confirming_station_leaves_no_entry(hass):
    client = AsyncMock()
    client.discover.return_value = [STATION]
    client.latest.return_value = observation()
    flow = hass.config_entries.flow

    with patch("custom_components.hydrofrance.config_flow.create_client", return_value=client):
        result = await flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
        flow_id = result["flow_id"]
        await flow.async_configure(flow_id, {"next_step_id": "coordinates"})
        result = await flow.async_configure(flow_id, {
            "latitude": 47.394, "longitude": 0.684, "radius_km": 20,
        })
        assert result["step_id"] == "station"

        flow.async_abort(flow_id)
        with pytest.raises(UnknownFlow):
            await flow.async_configure(flow_id, {"bss_id": STATION.bss_id})
        assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.asyncio
@pytest.mark.parametrize("with_metadata", [False, True])
async def test_setup_entities_and_unload(hass, with_metadata):
    client = AsyncMock()
    client.latest.return_value = observation()
    if with_metadata:
        client.station_by_id.return_value = StationReference(
            STATION.bss_id, STATION.code_bss, STATION.aquifer_codes, "Tours",
            name="Station de test", commune_insee="37261", investigation_depth_m=41,
        )
    else:
        client.station_by_id.side_effect = ApiUnavailable("Reference data unavailable")
    entry = MockConfigEntry(domain=DOMAIN, title="Test station", unique_id=STATION.bss_id, data={
        "bss_id": STATION.bss_id, "code_bss": STATION.code_bss, "aquifer_codes": ["123AE05"],
    })
    entry.add_to_hass(hass)
    with patch("custom_components.hydrofrance.runtime.create_client", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        registry = er.async_get(hass)
        for key, platform, expected in (
            ("groundwater_depth", "sensor", "12.5"),
            ("groundwater_elevation", "sensor", "65.2"),
            ("source_unavailable", "binary_sensor", "off"),
            ("stale_data", "binary_sensor", "off"),
        ):
            entity_id = registry.async_get_entity_id(platform, DOMAIN, f"{STATION.bss_id}_{key}")
            assert entity_id
            assert hass.states.get(entity_id).state == expected
            assert hass.states.get(entity_id).attributes["attribution"] == PIEZOMETRY_ATTRIBUTION
        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        assert [item["source"] for item in diagnostics["data_sources"]] == [
            "Hub’Eau Piézométrie – ADES (BRGM)",
        ]
        timestamp_id = registry.async_get_entity_id("sensor", DOMAIN, f"{STATION.bss_id}_last_observation")
        attributes = hass.states.get(timestamp_id).attributes
        device = dr.async_get(hass).async_get(registry.async_get(timestamp_id).device_id)
        if with_metadata:
            assert attributes["station_name"] == "Station de test"
            assert attributes["station_commune"] == "Tours"
            assert attributes["station_commune_insee"] == "37261"
            assert attributes["investigation_depth_m"] == 41
            assert list(attributes["aquifer_codes"]) == ["123AE05"]
            assert device.configuration_url == "https://ades.eaufrance.fr/Fiche/PtEau?Code=04578X0102%2FFAEP"
        else:
            assert "station_name" not in attributes
            assert device.configuration_url is None
        client.historical_window.assert_not_awaited()
        assert hass.services.has_service(DOMAIN, "import_history")
        assert hass.services.has_service(DOMAIN, "cancel_history")
        assert await hass.services.async_call(
            DOMAIN, "history_status", {"station": STATION.bss_id},
            blocking=True, return_response=True,
        ) == {"active": False}
        await hass.services.async_call(
            DOMAIN, "cancel_history", {"station": STATION.bss_id.lower()}, blocking=True
        )
        with pytest.raises(ServiceValidationError) as error:
            await hass.services.async_call(
                DOMAIN, "import_history",
                {"station": STATION.bss_id, "start": "2025-11-25", "end": "2025-11-26"},
                blocking=True,
            )
        assert error.value.translation_key == "history_recorder_required"
        client.historical_window.assert_not_awaited()
        client.station_by_id.assert_awaited_once_with(STATION.bss_id)
        assert client.latest.await_count == 1
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
        assert DOMAIN not in hass.data


@pytest.mark.asyncio
async def test_no_recent_stations(hass):
    client = AsyncMock()
    client.discover.return_value = [STATION]
    client.latest.return_value = None
    with patch("custom_components.hydrofrance.config_flow.create_client", return_value=client):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "next_step_id": "coordinates",
        })
        assert result["step_id"] == "coordinates"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "latitude": 47.394, "longitude": 0.684, "radius_km": 20,
        })
        assert result["step_id"] == "coordinates"
        assert result["errors"]["base"] == "no_recent_stations"


@pytest.mark.asyncio
@pytest.mark.parametrize("error", [TimeoutError(), RateLimited(60)])
async def test_partial_discovery_keeps_confirmed_station(hass, error):
    other = replace(STATION, bss_id="BSS001FJZJ")
    client = AsyncMock()
    client.discover.return_value = [STATION, other]
    client.latest.side_effect = [observation(), error, observation()]
    with patch("custom_components.hydrofrance.config_flow.create_client", return_value=client), patch(
        "custom_components.hydrofrance.async_setup_entry", new=AsyncMock(return_value=True)
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "next_step_id": "coordinates",
        })
        assert result["step_id"] == "coordinates"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "latitude": 47.394, "longitude": 0.684, "radius_km": 20,
        })
        assert result["step_id"] == "station"
        assert client.latest.await_count == 2
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "bss_id": STATION.bss_id,
        })
        assert result["type"] == FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_discovery_deadline_covers_station_lookup(hass):
    client = AsyncMock()

    async def delayed_discovery(*args):
        await asyncio.sleep(10)

    client.discover.side_effect = delayed_discovery
    with patch("custom_components.hydrofrance.config_flow.create_client", return_value=client), patch(
        "custom_components.hydrofrance.config_flow.DISCOVERY_TIMEOUT", 0
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "next_step_id": "coordinates",
        })
        assert result["step_id"] == "coordinates"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "latitude": 47.394, "longitude": 0.684, "radius_km": 20,
        })
        assert result["step_id"] == "coordinates"
        assert result["errors"]["base"] == "cannot_connect"
        client.latest.assert_not_awaited()


@pytest.mark.asyncio
async def test_home_location_waits_for_confirmation(hass):
    hass.config.latitude = 47.394
    hass.config.longitude = 0.684
    client = AsyncMock()
    client.discover.return_value = []
    with patch("custom_components.hydrofrance.config_flow.create_client", return_value=client):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "next_step_id": "home",
        })
        assert result["step_id"] == "home"
        assert {field.schema for field in result["data_schema"].schema} == {"radius_km"}
        client.discover.assert_not_awaited()

        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"radius_km": 35})
        assert result["step_id"] == "home"
        assert result["errors"]["base"] == "no_stations"
        client.discover.assert_awaited_once_with(47.394, 0.684, 35)


async def open_commune_form(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(result["flow_id"], {
        "next_step_id": "commune",
    })


@pytest.mark.asyncio
async def test_commune_selection_is_explicit(hass):
    results = [
        CommuneCentre("37014", "Azay-le-Rideau", "37", 47.2737, 0.4616),
        CommuneCentre("37067", "Cheillé", "37", 47.2388, 0.4343),
    ]
    client = AsyncMock()
    client.discover.return_value = [STATION]
    client.latest.return_value = observation()
    with (
        patch("custom_components.hydrofrance.config_flow.search_communes", return_value=results),
        patch("custom_components.hydrofrance.config_flow.create_client", return_value=client),
    ):
        result = await open_commune_form(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"query": "37190"})
        assert result["step_id"] == "commune_selection"
        client.discover.assert_not_awaited()
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "commune_code": "37067", "radius_km": 10,
        })
        assert result["step_id"] == "station"
        client.discover.assert_awaited_once_with(47.2388, 0.4343, 10)
        hass.config_entries.flow.async_abort(result["flow_id"])


@pytest.mark.asyncio
@pytest.mark.parametrize("lookup", ["off", "match", "empty", "unavailable"])
async def test_commune_bdlisa_ranking_is_optional(hass, lookup, caplog):
    commune = CommuneCentre("37261", "Tours", "37", 47.394, 0.684)
    nearest = replace(STATION, aquifer_codes=("121AB05",), distance_km=1)
    matching = replace(STATION, bss_id="BSS001HMAP", distance_km=3)
    client = AsyncMock()
    client.discover.return_value = [nearest, matching]
    client.latest.side_effect = lambda station, code: replace(observation(), bss_id=station)

    with (
        patch("custom_components.hydrofrance.config_flow.search_communes", return_value=[commune]),
        patch("custom_components.hydrofrance.config_flow.create_client", return_value=client),
        patch(
            "custom_components.hydrofrance.config_flow.fetch_bdlisa_log", new_callable=AsyncMock
        ) as fetch,
    ):
        fetch.return_value = BdlisaLog("3", frozenset({"123AE05"}))
        if lookup == "empty":
            fetch.return_value = BdlisaLog("3", frozenset())
        if lookup == "unavailable":
            fetch.side_effect = ApiUnavailable("Simulated outage at 47.394,0.684 token=fake-token")
        form = await open_commune_form(hass)
        form = await hass.config_entries.flow.async_configure(form["flow_id"], {"query": "Tours"})
        form = await hass.config_entries.flow.async_configure(form["flow_id"], {
            "commune_code": commune.code, "radius_km": 10, "match_bdlisa": lookup != "off",
        })
        assert form["step_id"] == "station"
        selector = next(iter(form["data_schema"].schema.values()))
        choices = selector.container
        if lookup == "off":
            fetch.assert_not_awaited()
        else:
            assert fetch.await_count == 1
            assert fetch.await_args.args[1:] == (commune.latitude, commune.longitude)
        if lookup == "match":
            assert list(choices) == [matching.bss_id, nearest.bss_id]
            assert "BDLISA: 123AE05" in choices[matching.bss_id]
        else:
            assert list(choices) == [nearest.bss_id, matching.bss_id]
        if lookup == "unavailable":
            messages = [
                record.getMessage() for record in caplog.records
                if record.name == "custom_components.hydrofrance.config_flow"
            ]
            assert "BDLISA lookup failed: ApiUnavailable" in messages
            assert all("47.394" not in msg and "0.684" not in msg and "fake-token" not in msg for msg in messages)
        assert not hass.config_entries.async_entries(DOMAIN)
        hass.config_entries.flow.async_abort(form["flow_id"])


@pytest.mark.asyncio
@pytest.mark.parametrize(("error", "message"), [(None, "no_communes"), (ApiUnavailable(), "geo_unavailable")])
async def test_commune_search_keeps_form_on_failure(hass, error, message):
    with (
        patch("custom_components.hydrofrance.config_flow.search_communes", return_value=[], side_effect=error),
        patch("custom_components.hydrofrance.config_flow.create_client") as create_piezometry_client,
    ):
        result = await open_commune_form(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"query": "00000"})
        assert result["step_id"] == "commune"
        assert result["errors"] == {"base": message}
        create_piezometry_client.assert_not_called()
        hass.config_entries.flow.async_abort(result["flow_id"])


async def open_bss_form(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    return await hass.config_entries.flow.async_configure(result["flow_id"], {
        "next_step_id": "bss",
    })


@pytest.mark.asyncio
@pytest.mark.parametrize("configured", [False, True])
async def test_direct_bss_reuses_confirmation_and_identity(hass, configured):
    if configured:
        MockConfigEntry(domain=DOMAIN, unique_id=STATION.bss_id, data={
            "bss_id": STATION.bss_id,
            "code_bss": STATION.code_bss,
        }).add_to_hass(hass)
    client = AsyncMock()
    client.station_by_id.return_value = StationReference(
        STATION.bss_id, STATION.code_bss, STATION.aquifer_codes, "Tours"
    )
    client.latest.return_value = observation()
    with (
        patch("custom_components.hydrofrance.config_flow.create_client", return_value=client),
        patch("custom_components.hydrofrance.async_setup_entry", new=AsyncMock(return_value=True)),
    ):
        result = await open_bss_form(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "bss_id": f"  {STATION.bss_id.lower()}  ",
        })
        assert result["step_id"] == "bss_confirmation"
        client.station_by_id.assert_awaited_once_with(STATION.bss_id)
        client.latest.assert_not_awaited()
        client.discover.assert_not_awaited()
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "bss_id": STATION.bss_id,
        })
        client.latest.assert_awaited_once_with(STATION.bss_id, STATION.code_bss)
        if configured:
            assert result["type"] == FlowResultType.ABORT
            assert result["reason"] == "already_configured"
        else:
            assert result["type"] == FlowResultType.CREATE_ENTRY
            assert result["data"] == {
                "bss_id": STATION.bss_id,
                "code_bss": STATION.code_bss,
                "aquifer_codes": list(STATION.aquifer_codes),
            }
        await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_direct_bss_rejects_bad_input_and_unknown_station(hass):
    client = AsyncMock()
    client.station_by_id.return_value = None
    with patch("custom_components.hydrofrance.config_flow.create_client", return_value=client):
        result = await open_bss_form(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"bss_id": "invalid"})
        assert result["errors"] == {"bss_id": "invalid_bss_id"}
        client.station_by_id.assert_not_awaited()
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "bss_id": "BSS000ZZZZ",
        })
        assert result["step_id"] == "bss"
        assert result["errors"] == {"base": "bss_not_found"}
        client.latest.assert_not_awaited()
        hass.config_entries.flow.async_abort(result["flow_id"])


@pytest.mark.asyncio
async def test_station_options_apply_without_reload_or_refetch(hass):
    client = AsyncMock()
    now = datetime.now(UTC)
    client.latest.return_value = replace(observation(), measured_at=now - timedelta(hours=12))
    client.station_by_id.return_value = None
    entry = MockConfigEntry(domain=DOMAIN, unique_id=STATION.bss_id, data={
        "bss_id": STATION.bss_id, "code_bss": STATION.code_bss,
    })
    entry.add_to_hass(hass)
    with patch("custom_components.hydrofrance.runtime.create_client", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        coordinator = entry.runtime_data
        registry = er.async_get(hass)
        depth = registry.async_get_entity_id("sensor", DOMAIN, f"{STATION.bss_id}_groundwater_depth")
        stale = registry.async_get_entity_id("binary_sensor", DOMAIN, f"{STATION.bss_id}_stale_data")
        assert coordinator.polling_interval == 180 * 60
        assert hass.states.get(depth).state == "12.5"
        assert hass.states.get(stale).state == "off"

        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["menu_options"] == ["collection"]
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "collection"}
        )
        assert result["step_id"] == "collection"
        result = await hass.config_entries.options.async_configure(result["flow_id"], {
            CONF_SCAN_INTERVAL_MINUTES: 60, CONF_STALE_HOURS: 6,
        })
        assert result["type"] == FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        assert entry.runtime_data is coordinator
        assert coordinator.polling_interval == 60 * 60
        assert hass.states.get(depth).state == "unavailable"
        assert hass.states.get(stale).state == "on"
        assert client.latest.await_count == 1

        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "collection"}
        )
        await hass.config_entries.options.async_configure(result["flow_id"], {
            CONF_SCAN_INTERVAL_MINUTES: 180, CONF_STALE_HOURS: 48,
        })
        await hass.async_block_till_done()
        assert not entry.options
        assert coordinator.polling_interval == 180 * 60
        assert hass.states.get(depth).state == "12.5"
        assert hass.states.get(stale).state == "off"
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_history_options_start_cancel_and_unload(hass):
    client = AsyncMock()
    client.latest.return_value = observation()
    client.station_by_id.return_value = None
    started = asyncio.Event()

    async def wait_for_cancel(*args):
        started.set()
        await asyncio.Event().wait()

    client.historical_window.side_effect = wait_for_cancel
    options = {CONF_SCAN_INTERVAL_MINUTES: 240}
    entry = MockConfigEntry(domain=DOMAIN, unique_id=STATION.bss_id, data={
        "bss_id": STATION.bss_id, "code_bss": STATION.code_bss,
    }, options=options)
    entry.add_to_hass(hass)
    with patch("custom_components.hydrofrance.runtime.create_client", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        hass.config.components.add("recorder")
        try:
            manager = hass.config_entries.options

            async def select(step):
                menu = await manager.async_init(entry.entry_id)
                assert step in menu["menu_options"]
                return await manager.async_configure(menu["flow_id"], {"next_step_id": step})

            form = await select("history_start")
            assert form["step_id"] == "history_start"
            result = await manager.async_configure(
                form["flow_id"], {"start": "2025-11-25", "end": "2025-11-25"}
            )
            assert result["errors"] == {"base": "history_invalid_range"}
            client.historical_window.assert_not_awaited()

            dates = {"start": "2025-11-25", "end": "2025-11-26"}
            result = await manager.async_configure(form["flow_id"], dates)
            assert result["reason"] == "history_started"
            async with asyncio.timeout(5):
                await started.wait()
            cancel = await select("history_cancel")
            assert cancel["description_placeholders"]["completed"] == "0"
            result = await manager.async_configure(cancel["flow_id"], {})
            assert result["reason"] == "history_cancelled"
            result = await select("history_result")
            assert result["reason"] == "history_result_cancelled"
            assert result["description_placeholders"] == {**dates, "completed": "0", "total": "1"}
            assert entry.options == options

            for response, outcome in ((ApiUnavailable("Simulated outage"), "failed"), ([], "completed")):
                release = asyncio.Event()

                async def fetch(*args, release=release, response=response):
                    await release.wait()
                    if isinstance(response, Exception):
                        raise response
                    return response

                client.historical_window.side_effect = fetch
                form = await select("history_start")
                await manager.async_configure(form["flow_id"], dates)
                job = hass.data[DOMAIN].history.active_task(STATION.bss_id)
                assert job is not None
                release.set()
                await asyncio.gather(job, return_exceptions=True)
                result = await select("history_result")
                assert result["reason"] == f"history_result_{outcome}"
                assert result["description_placeholders"]["completed"] == (
                    "1" if outcome == "completed" else "0"
                )

            client.historical_window.side_effect = wait_for_cancel
            dates = {"start": "2025-11-26", "end": "2025-11-27"}
            started.clear()
            form = await select("history_start")
            await manager.async_configure(form["flow_id"], dates)
            async with asyncio.timeout(5):
                await started.wait()
            history = hass.data[DOMAIN].history
            task = history.active_task(STATION.bss_id)
            assert await hass.config_entries.async_unload(entry.entry_id)
            assert task.cancelled()
            assert history.last_result(STATION.bss_id) is None
            assert entry.options == options
        finally:
            hass.config.components.remove("recorder")


@pytest.mark.asyncio
async def test_ades_trend_sensors_are_opt_in(hass):
    from custom_components.hydrofrance.trends import GroundwaterTrend

    client = AsyncMock()
    client.latest.return_value = observation()
    client.station_by_id.return_value = None
    entry = MockConfigEntry(domain=DOMAIN, unique_id=STATION.bss_id, data={
        "bss_id": STATION.bss_id, "code_bss": STATION.code_bss,
    })
    entry.add_to_hass(hass)
    day = timedelta(days=1)
    hour = datetime(2025, 11, 25, 2, tzinfo=UTC)
    result = {day: GroundwaterTrend(day, hour - day, hour, 1.25, 2)}
    with (
        patch("custom_components.hydrofrance.runtime.create_client", return_value=client),
        patch("custom_components.hydrofrance.trend_ha.read_depth_trends",
              new=AsyncMock(return_value=result)) as read,
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        registry = er.async_get(hass)
        native_ids = {
            entity.entity_id
            for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
        }
        assert len(native_ids) == 5
        assert registry.async_get_entity_id("sensor", DOMAIN, f"{STATION.bss_id}_ades_depth_trend_24h") is None
        read.assert_not_awaited()

        hass.config.components.add("recorder")
        try:
            manager = hass.config_entries.options
            async def set_trends(enabled):
                menu = await manager.async_init(entry.entry_id)
                form = await manager.async_configure(
                    menu["flow_id"], {"next_step_id": "trend_settings"}
                )
                assert form["step_id"] == "trend_settings"
                result = await manager.async_configure(form["flow_id"], {"ades_trends": enabled})
                assert result["type"] == FlowResultType.CREATE_ENTRY
                await hass.async_block_till_done()

            def trend_ids():
                return {
                    key: registry.async_get_entity_id(
                        "sensor", DOMAIN, f"{STATION.bss_id}_ades_depth_trend_{key}"
                    )
                    for key in ("24h", "7d", "30d")
                }

            await set_trends(True)
            read.assert_awaited_once_with(hass, STATION.bss_id)
            first_trend_ids = trend_ids()
            assert all(first_trend_ids.values())
            for key, expected in (("24h", "1.25"), ("7d", "unavailable"), ("30d", "unavailable")):
                state = hass.states.get(first_trend_ids[key])
                assert state is not None and state.state == expected
                if key == "24h":
                    assert state.attributes["sampled_hours"] == 2
                    assert state.attributes["latest_hour_utc"] == hour.isoformat()

            await set_trends(False)
            assert not entry.runtime_data.ades_trends_enabled
            read.assert_awaited_once_with(hass, STATION.bss_id)
            for entity_id in first_trend_ids.values():
                state = hass.states.get(entity_id)
                assert state is None or state.state == "unavailable"

            assert await hass.config_entries.async_unload(entry.entry_id)
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()
            assert not entry.runtime_data.ades_trends_enabled
            read.assert_awaited_once_with(hass, STATION.bss_id)

            await set_trends(True)
            assert entry.runtime_data.ades_trends_enabled
            assert read.await_count == 2
            read.assert_awaited_with(hass, STATION.bss_id)
            assert trend_ids() == first_trend_ids
            assert hass.states.get(first_trend_ids["24h"]).state == "1.25"
            assert {
                entity.entity_id
                for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
            } == native_ids | set(first_trend_ids.values())
            assert all(hass.states.get(entity_id) is not None for entity_id in native_ids)
            client.historical_window.assert_not_awaited()
            assert await hass.config_entries.async_unload(entry.entry_id)
        finally:
            hass.config.components.remove("recorder")


@pytest.mark.asyncio
async def test_two_entries_isolate_failure_and_recover(hass):
    second_station = replace(STATION, bss_id="BSS001HMAP", code_bss="04865X0075/P")
    first = observation()
    second = replace(first, bss_id=second_station.bss_id, code_bss=second_station.code_bss, depth_m=3.0)
    recovered = replace(first, depth_m=13.0)
    client = AsyncMock()
    transport_message = "Simulated outage: lat=45.01 lon=1.02 token=fake-token"
    client.latest.side_effect = [first, second, ApiUnavailable(transport_message), recovered]
    client.station_by_id.return_value = None
    clock = 0.0
    entries = [
        MockConfigEntry(domain=DOMAIN, unique_id=station.bss_id, data={
            "bss_id": station.bss_id, "code_bss": station.code_bss,
        }, options={CONF_SCAN_INTERVAL_MINUTES: minutes})
        for station, minutes in ((STATION, 60), (second_station, 180))
    ]

    with (
        patch("custom_components.hydrofrance.runtime.create_client", return_value=client) as factory,
        patch("custom_components.hydrofrance.runtime.SharedPolling",
              side_effect=lambda fetch, **kwargs: SharedPolling(fetch, **kwargs, clock=lambda: clock)),
    ):
        for entry in entries:
            entry.add_to_hass(hass)
            assert await hass.config_entries.async_setup(entry.entry_id)
            await hass.async_block_till_done()
        factory.assert_called_once_with(hass)
        first_entry, second_entry = entries
        first_coordinator = first_entry.runtime_data
        second_coordinator = second_entry.runtime_data
        assert first_coordinator.polling is second_coordinator.polling

        registry = er.async_get(hass)

        def entity_id(station, platform, key):
            result = registry.async_get_entity_id(platform, DOMAIN, f"{station.bss_id}_{key}")
            assert result
            return result

        first_depth = entity_id(STATION, "sensor", "groundwater_depth")
        second_depth = entity_id(second_station, "sensor", "groundwater_depth")
        source_problem = entity_id(STATION, "binary_sensor", "source_unavailable")
        timestamp = entity_id(STATION, "sensor", "last_observation")
        last_measurement = hass.states.get(timestamp).state
        assert first_depth != second_depth
        assert hass.states.get(first_depth).state == "12.5"
        assert hass.states.get(second_depth).state == "3.0"

        initial = await async_get_config_entry_diagnostics(hass, first_entry)
        assert initial["freshness"] == "fresh"
        assert initial["measurement_age_seconds"] >= 0
        assert initial["retrieved_at"] == first.retrieved_at.isoformat()
        assert initial["collection_interval_minutes"] == 60
        assert initial["freshness_limit_hours"] == 48
        assert initial["collection_status"] == "ok"

        clock = 3600
        await first_coordinator.async_refresh()
        await second_coordinator.async_refresh()
        assert hass.states.get(first_depth).state == "unavailable"
        assert hass.states.get(second_depth).state == "3.0"
        assert hass.states.get(source_problem).state == "on"
        assert hass.states.get(timestamp).state == last_measurement

        failed = await async_get_config_entry_diagnostics(hass, first_entry)
        assert failed["collection_status"] == "unavailable"
        assert failed["source_available"] is False
        assert failed["freshness"] == "fresh"
        assert failed["last_collection_success_at"] == initial["last_collection_success_at"]
        assert failed["last_collection_attempt_at"] >= initial["last_collection_attempt_at"]
        assert failed["measured_at"] == initial["measured_at"]
        assert set(failed) == {
            "data_sources", "source_available", "has_observation", "measured_at", "status",
            "retrieved_at", "freshness", "measurement_age_seconds",
            "freshness_limit_hours", "collection_interval_minutes", "collection_status",
            "last_collection_attempt_at", "last_collection_success_at",
        }
        exported = str(failed)
        for private_value in ("lat=45.01", "lon=1.02", "fake-token", STATION.bss_id):
            assert private_value not in exported

        clock = 3899
        await first_coordinator.async_refresh()
        assert client.latest.await_count == 3
        cached = await async_get_config_entry_diagnostics(hass, first_entry)
        assert cached["last_collection_attempt_at"] == failed["last_collection_attempt_at"]

        clock = 3900
        await first_coordinator.async_refresh()
        assert hass.states.get(first_depth).state == "13.0"
        assert hass.states.get(source_problem).state == "off"
        restored = await async_get_config_entry_diagnostics(hass, first_entry)
        assert restored["collection_status"] == "ok"
        assert restored["last_collection_success_at"] >= failed["last_collection_success_at"]

        assert await hass.config_entries.async_unload(first_entry.entry_id)
        assert hass.states.get(second_depth).state == "3.0"
        assert hass.data[DOMAIN].entries == {second_entry.entry_id}
        assert await hass.config_entries.async_setup(first_entry.entry_id)
        await hass.async_block_till_done()
        assert entity_id(STATION, "sensor", "groundwater_depth") == first_depth
        assert hass.states.get(first_depth).state == "13.0"
        assert [args.args for args in client.latest.await_args_list] == [
            (STATION.bss_id, STATION.code_bss),
            (second_station.bss_id, second_station.code_bss),
            (STATION.bss_id, STATION.code_bss),
            (STATION.bss_id, STATION.code_bss),
        ]
        for entry in entries:
            assert await hass.config_entries.async_unload(entry.entry_id)
        assert DOMAIN not in hass.data

@pytest.mark.asyncio
async def test_original_station_entry_reloads_with_same_entities(hass):
    """The original config shape still loads with the current options defaults."""
    legacy_data = {
        "bss_id": STATION.bss_id,
        "code_bss": STATION.code_bss,
        "aquifer_codes": list(STATION.aquifer_codes),
    }
    entry = MockConfigEntry(
        domain=DOMAIN, version=1, unique_id=STATION.bss_id, data=legacy_data,
    )
    entry.add_to_hass(hass)
    client = AsyncMock()
    client.latest.return_value = observation()
    client.station_by_id.return_value = None

    registry = er.async_get(hass)

    def registered_entities():
        return {
            entity.unique_id: entity.entity_id
            for entity in er.async_entries_for_config_entry(registry, entry.entry_id)
        }

    with patch("custom_components.hydrofrance.runtime.create_client", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        initial = registered_entities()
        assert len(initial) == 5
        assert await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        assert registered_entities() == initial
        assert entry.data == legacy_data
        assert not entry.options
        assert entry.runtime_data.polling_interval == 180 * 60
        assert entry.runtime_data.freshness_limit == timedelta(hours=48)
        assert await hass.config_entries.async_unload(entry.entry_id)

@pytest.mark.asyncio
async def test_long_outage_turns_cached_groundwater_data_stale(hass, freezer):
    """#199: freshness is re-evaluated while the source keeps failing."""
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    client = AsyncMock()
    calls = []

    def latest(*_args):
        calls.append(1)
        if len(calls) == 1:
            return observation()
        raise ApiUnavailable("Simulated outage")

    client.latest.side_effect = latest
    client.station_by_id.return_value = None
    entry = MockConfigEntry(domain=DOMAIN, unique_id=STATION.bss_id, data={
        "bss_id": STATION.bss_id, "code_bss": STATION.code_bss,
    })
    entry.add_to_hass(hass)

    def polling(fetch, **kwargs):
        # Follow the frozen wall clock instead of time.monotonic.
        return SharedPolling(fetch, **kwargs, clock=lambda: datetime.now(UTC).timestamp())

    registry = er.async_get(hass)

    def entity_id(platform, key):
        result = registry.async_get_entity_id(platform, DOMAIN, f"{STATION.bss_id}_{key}")
        assert result
        return result

    with (
        patch("custom_components.hydrofrance.runtime.create_client", return_value=client),
        patch("custom_components.hydrofrance.runtime.SharedPolling", side_effect=polling),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        stale = entity_id("binary_sensor", "stale_data")
        source = entity_id("binary_sensor", "source_unavailable")
        depth = entity_id("sensor", "groundwater_depth")
        elevation = entity_id("sensor", "groundwater_elevation")
        assert hass.states.get(stale).state == "off"
        assert hass.states.get(depth).state == "12.5"
        # Past the default 3 h polling interval, the next collection fails.
        freezer.tick(timedelta(hours=4))
        await entry.runtime_data.async_refresh()
        await hass.async_block_till_done()
        assert len(calls) == 2
        assert hass.states.get(source).state == "on"
        assert hass.states.get(stale).state == "off"
        # Home Assistant no longer notifies entities on repeated failures:
        # only a periodic freshness check can turn the cached data stale.
        for _ in range(100):
            freezer.tick(timedelta(minutes=30))
            async_fire_time_changed(hass)
            await hass.async_block_till_done()
        # Collection kept failing during the outage, not only once.
        assert len(calls) >= 3
        assert hass.states.get(stale).state == "on"
        assert hass.states.get(source).state == "on"
        assert hass.states.get(depth).state == "unavailable"
        assert hass.states.get(elevation).state == "unavailable"
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()

@pytest.mark.asyncio
async def test_freshness_timer_is_removed_on_unload(hass, freezer):
    """#199: unloading the entry cancels the periodic freshness check."""
    from unittest.mock import Mock

    from homeassistant.helpers.event import async_track_time_interval
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    client = AsyncMock()
    client.latest.return_value = observation()
    client.station_by_id.return_value = None
    entry = MockConfigEntry(domain=DOMAIN, unique_id=STATION.bss_id, data={
        "bss_id": STATION.bss_id, "code_bss": STATION.code_bss,
    })
    entry.add_to_hass(hass)
    cancels = []

    def track(*args, **kwargs):
        cancels.append(Mock(wraps=async_track_time_interval(*args, **kwargs)))
        return cancels[-1]

    with (
        patch("custom_components.hydrofrance.runtime.create_client", return_value=client),
        patch("custom_components.hydrofrance.freshness_ha.async_track_time_interval",
              side_effect=track),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        assert len(cancels) == 1
        coordinator = entry.runtime_data
        with patch.object(coordinator, "async_update_listeners") as listeners:
            freezer.tick(timedelta(minutes=6))
            async_fire_time_changed(hass)
            await hass.async_block_till_done()
            assert listeners.call_count >= 1
            cancels[0].assert_not_called()
            assert await hass.config_entries.async_unload(entry.entry_id)
            await hass.async_block_till_done()
            cancels[0].assert_called_once_with()
            listeners.reset_mock()
            freezer.tick(timedelta(minutes=30))
            async_fire_time_changed(hass)
            await hass.async_block_till_done()
            listeners.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.registry_defaults
async def test_station_collection_diagnostics_are_disabled_by_default(hass):
    """#246 lot B: the depth, elevation and measurement date stay enabled."""
    client = AsyncMock()
    client.latest.return_value = observation()
    client.station_by_id.side_effect = ApiUnavailable("Reference data unavailable")
    entry = MockConfigEntry(domain=DOMAIN, title="Test station", unique_id=STATION.bss_id, data={
        "bss_id": STATION.bss_id, "code_bss": STATION.code_bss, "aquifer_codes": ["123AE05"],
    })
    entry.add_to_hass(hass)
    with patch("custom_components.hydrofrance.runtime.create_client", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
        registry = er.async_get(hass)
        for key in ("source_unavailable", "stale_data"):
            found = registry.async_get_entity_id("binary_sensor", DOMAIN, f"{STATION.bss_id}_{key}")
            assert registry.async_get(found).disabled_by is er.RegistryEntryDisabler.INTEGRATION, key
        for key in ("groundwater_depth", "groundwater_elevation", "last_observation"):
            found = registry.async_get_entity_id("sensor", DOMAIN, f"{STATION.bss_id}_{key}")
            assert registry.async_get(found).disabled_by is None, key
        assert await hass.config_entries.async_unload(entry.entry_id)
        await hass.async_block_till_done()
