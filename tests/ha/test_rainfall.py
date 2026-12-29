"""Rainfall setup, entities and key handling in Home Assistant (#62, #63, #65)."""
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.geo import CommuneCentre
from custom_components.hydrofrance.api.http import ApiUnavailable, RateLimited
from custom_components.hydrofrance.api.meteofrance import (
    ApiKeyRefused,
    MeteoFranceClient,
    RainStation,
)
from custom_components.hydrofrance.api.meteofrance_open import OpenRainClient
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.data_sources import METEOFRANCE_ATTRIBUTION
from custom_components.hydrofrance.diagnostics import async_get_config_entry_diagnostics
from custom_components.hydrofrance.rainfall_ha import (
    create_rain_client,
    rain_sensor_kind,
)

KEY = "synthetic-key-for-tests-only"
NEW_KEY = "another-synthetic-key-for-tests"
STATION = RainStation("37000001", "Exemple", 47.4, 0.7, 1.2)
TOURS = CommuneCentre("37261", "Tours", "37", 47.39, 0.69)
FLOW = "custom_components.hydrofrance.rainfall_flow"
RUNTIME = "custom_components.hydrofrance.rainfall_ha"
READ = f"{RUNTIME}._read_hours"
GAUGE = {"device_class": "precipitation", "state_class": "total_increasing",
         "unit_of_measurement": "mm", "friendly_name": "Jardin"}


def rain_days(count=100, value=1.0):
    end = datetime.now(UTC).date() - timedelta(days=1)
    return {end - timedelta(days=n): value for n in range(count)}


def meteofrance(**methods):
    client = AsyncMock()
    client.daily_rain.return_value = rain_days()
    client.rain_stations.return_value = [STATION]
    for name, effect in methods.items():
        getattr(client, name).side_effect = effect
    return client


def station_entry(station="37000001", key=KEY):
    return MockConfigEntry(domain=DOMAIN, unique_id=f"rainfall:meteofrance:{station}", title="Pluie · Exemple", data={
        "entry_type": "rainfall", "source": "meteofrance", "station_id": station, "name": "Exemple",
        **({"api_key": key} if key else {}),
    })


def total(hass, entry, key):
    entity = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.unique_id}:{key}")
    return hass.states.get(entity)


async def setup_station(hass, client, entry=None):
    entry = entry or station_entry()
    entry.add_to_hass(hass)
    with patch(f"{RUNTIME}.create_rain_client", return_value=client):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    return entry


@pytest.fixture
def local_statistics(hass):
    """The Recorder itself is covered by test_rainfall_recorder.py."""
    end = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    recorder = MagicMock()
    recorder.async_add_executor_job = hass.async_add_executor_job
    hass.config.components.add("recorder")
    with patch(READ, return_value={end - timedelta(hours=n): 0.5 for n in range(1, 25)}) as read, patch(
        "homeassistant.components.recorder.get_instance", return_value=recorder,
    ):
        yield read


async def menu(hass, step):
    flow = hass.config_entries.flow
    result = await flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await flow.async_configure(result["flow_id"], {"next_step_id": "rainfall"})
    assert result["menu_options"] == [
        "rainfall_sensor", "rainfall_open", "rainfall_station",
    ]
    return await flow.async_configure(result["flow_id"], {"next_step_id": step})


@pytest.mark.parametrize(("state_class", "unit", "kind"), [
    ("total_increasing", "mm", "counter"), ("total", "in", "counter"), ("measurement", "mm/h", "intensity"),
    ("measurement", "mm", None), (None, "mm", None), ("total", "mm/h", None), ("total", "L", None),
])
def test_ambiguous_sensors_are_refused(state_class, unit, kind):
    assert rain_sensor_kind(state_class, unit) == kind


async def test_local_gauge_from_setup_to_rename_and_removal(hass, local_statistics):
    registry = er.async_get(hass)
    gauge = registry.async_get_or_create("sensor", "test", "gauge", suggested_object_id="gauge")
    hass.states.async_set(gauge.entity_id, "12.5", GAUGE)
    result = await menu(hass, "rainfall_sensor")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"entity_id": gauge.entity_id})
    await hass.async_block_till_done()
    assert result["type"] == FlowResultType.CREATE_ENTRY and result["title"] == "Pluie · Jardin"
    entry = result["result"]
    assert entry.unique_id == f"rainfall:ha_sensor:{gauge.id}"

    day = total(hass, entry, "rainfall_24h")
    assert float(day.state) == 12.0
    assert day.attributes["state_class"] == "measurement" and day.attributes["coverage_percent"] == 100
    # A local gauge is credited to nobody.
    assert "attribution" not in day.attributes
    week = total(hass, entry, "rainfall_7d")
    assert week.state == "unknown"
    assert (week.attributes["reason"], week.attributes["partial_total_mm"]) == ("insufficient_coverage", 12.0)

    registry.async_update_entity(gauge.entity_id, new_entity_id="sensor.renamed")
    await entry.runtime_data.async_refresh()
    assert local_statistics.call_args.args[1] == "sensor.renamed"

    registry.async_remove("sensor.renamed")
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert total(hass, entry, "rainfall_24h").state == "unavailable"
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize(("attributes", "state", "error"), [
    ({**GAUGE, "state_class": "measurement"}, "1", "rain_sensor_unsupported"),
    (GAUGE, "unavailable", "rain_sensor_unavailable"),
])
async def test_unusable_gauge(hass, attributes, state, error):
    hass.states.async_set("sensor.gauge", state, attributes)
    result = await menu(hass, "rainfall_sensor")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"entity_id": "sensor.gauge"})
    assert result["errors"] == {"entity_id": error}


async def choose_station(hass, client, station_input, step="rainfall_station"):
    flow = hass.config_entries.flow
    result = await menu(hass, step)
    result = await flow.async_configure(result["flow_id"], station_input)
    assert result["step_id"] == "rainfall_commune"
    result = await flow.async_configure(result["flow_id"], {"commune_code": "37261"})
    if result["step_id"] == "rainfall_choice":
        result = await flow.async_configure(result["flow_id"], {"station_id": STATION.station_id})
    return result


async def test_station_setup_and_key_reuse(hass):
    client = meteofrance()
    with patch(f"{FLOW}.create_rain_client", return_value=client) as create, patch(
        f"{RUNTIME}.create_rain_client", return_value=client,
    ), patch(f"{FLOW}.search_communes", AsyncMock(return_value=[TOURS])):
        result = await choose_station(hass, client, {"api_key": KEY, "query": "Tours"})
        await hass.async_block_till_done(wait_background_tasks=True)
        assert result["type"] == FlowResultType.CREATE_ENTRY
        assert result["data"] == {"entry_type": "rainfall", "source": "meteofrance",
                                  "station_id": "37000001", "name": "Exemple", "api_key": KEY}
        entry = result["result"]
        assert float(total(hass, entry, "rainfall_30d").state) == 30.0
        assert total(hass, entry, "rainfall_day").attributes["attribution"] == METEOFRANCE_ATTRIBUTION

        # Second station: the key is not asked again, and the first is not duplicated.
        form = await menu(hass, "rainfall_station")
        assert [str(key) for key in form["data_schema"].schema] == ["query"]
        result = await choose_station(hass, client, {"query": "Tours"})
        assert result["type"] == FlowResultType.ABORT and result["reason"] == "already_configured"
        assert create.call_args.args[1] == KEY


async def test_station_without_a_key(hass):
    client = meteofrance()
    # A keyed station already exists: the open choice must not borrow its key.
    station_entry("37000009").add_to_hass(hass)
    with patch(f"{FLOW}.create_rain_client", return_value=client) as create, patch(
        f"{RUNTIME}.create_rain_client", return_value=client,
    ) as runtime, patch(f"{FLOW}.search_communes", AsyncMock(return_value=[TOURS])):
        result = await choose_station(hass, client, {"query": "Tours"}, "rainfall_open")
        await hass.async_block_till_done(wait_background_tasks=True)
    assert result["type"] == FlowResultType.CREATE_ENTRY
    assert "api_key" not in result["data"]
    assert {call.args[1] for call in create.call_args_list} == {None}
    assert None in {call.args[1] for call in runtime.call_args_list}
    entry = result["result"]
    assert float(total(hass, entry, "rainfall_7d").state) == 7.0
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["has_api_key"] is False


async def test_the_access_decides_which_provider_is_asked(hass):
    assert isinstance(create_rain_client(hass, None), OpenRainClient)
    assert isinstance(create_rain_client(hass, KEY), MeteoFranceClient)


async def test_town_errors_without_a_key(hass):
    result = await menu(hass, "rainfall_open")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"query": "1"})
    assert result["step_id"] == "rainfall_open" and result["errors"] == {"query": "invalid_commune_query"}


async def test_refused_key_is_asked_again_and_never_shown(hass):
    client = meteofrance(rain_stations=ApiKeyRefused("refused"))
    with patch(f"{FLOW}.create_rain_client", return_value=client), patch(
        f"{FLOW}.search_communes", AsyncMock(return_value=[TOURS]),
    ):
        result = await choose_station(hass, client, {"api_key": KEY, "query": "Tours"})
    assert result["step_id"] == "rainfall_station"
    assert result["errors"] == {"api_key": "meteofrance_key_refused"}
    assert KEY not in str([(key, key.description) for key in result["data_schema"].schema])


async def test_malformed_key_and_query(hass):
    result = await menu(hass, "rainfall_station")
    flow = hass.config_entries.flow
    result = await flow.async_configure(result["flow_id"], {"api_key": "short", "query": "Tours"})
    assert result["errors"] == {"api_key": "meteofrance_key_invalid"}
    result = await flow.async_configure(result["flow_id"], {"api_key": KEY, "query": "1"})
    assert result["errors"] == {"query": "invalid_commune_query"}


@pytest.mark.parametrize(("effect", "error"), [
    (ApiUnavailable(), "cannot_connect"), (lambda *args: {}, "no_recent_rain_data"),
])
async def test_station_without_usable_data(hass, effect, error):
    client = meteofrance(daily_rain=effect)
    with patch(f"{FLOW}.create_rain_client", return_value=client), patch(
        f"{FLOW}.search_communes", AsyncMock(return_value=[TOURS]),
    ):
        result = await choose_station(hass, client, {"api_key": KEY, "query": "Tours"})
    assert result["step_id"] == "rainfall_choice" and result["errors"] == {"base": error}


@pytest.mark.parametrize("error", [ApiUnavailable(), RateLimited(7200)])
async def test_outage_keeps_the_entry_and_hides_the_key(hass, caplog, error):
    client = meteofrance(daily_rain=error)
    entry = await setup_station(hass, client)
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert total(hass, entry, "rainfall_day").state == "unavailable"
    client.daily_rain.side_effect = None
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert float(total(hass, entry, "rainfall_day").state) == 1.0
    diagnostics = str(await async_get_config_entry_diagnostics(hass, entry))
    assert KEY not in diagnostics + caplog.text and "37000001" not in diagnostics
    assert "Licence Ouverte 2.0" in diagnostics


async def test_expired_key_starts_reauth_and_updates_every_station(hass):
    entry = await setup_station(hass, meteofrance(daily_rain=ApiKeyRefused("refused")))
    other = station_entry("37000002")
    other.add_to_hass(hass)
    unrelated = station_entry("37000003", "a-key-of-someone-else-here")
    unrelated.add_to_hass(hass)
    flows = hass.config_entries.flow.async_progress()
    assert [(flow["step_id"], flow["context"]["source"]) for flow in flows] == [("reauth_confirm", "reauth")]
    client = meteofrance(rain_stations=ApiKeyRefused("refused"))
    with patch(f"{FLOW}.create_rain_client", return_value=client), patch(
        f"{RUNTIME}.create_rain_client", return_value=client,
    ):
        configure = hass.config_entries.flow.async_configure
        result = await configure(flows[0]["flow_id"], {"api_key": NEW_KEY})
        assert result["errors"] == {"api_key": "meteofrance_key_refused"}
        client.rain_stations.side_effect = None
        result = await configure(flows[0]["flow_id"], {"api_key": NEW_KEY})
        await hass.async_block_till_done(wait_background_tasks=True)
    assert result["reason"] == "reauth_successful"
    assert [e.data["api_key"] for e in (entry, other, unrelated)] == [NEW_KEY, NEW_KEY, "a-key-of-someone-else-here"]


async def reconfigure(hass, entry, user_input, client=None):
    client = client or meteofrance()
    with patch(f"{FLOW}.create_rain_client", return_value=client), patch(
        f"{RUNTIME}.create_rain_client", return_value=client,
    ):
        result = await entry.start_reconfigure_flow(hass)
        assert result["step_id"] == "rainfall_key"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], user_input)
        await hass.async_block_till_done(wait_background_tasks=True)
    return result


async def test_key_added_then_removed_keeps_the_entities(hass):
    entry = await setup_station(hass, meteofrance(), station_entry(key=None))
    before = {(e.entity_id, e.unique_id) for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    result = await reconfigure(hass, entry, {"api_key": KEY})
    assert result["reason"] == "reauth_successful" and entry.data["api_key"] == KEY

    # Without the key, the stations that shared it follow; keyless ones are left alone.
    other = station_entry("37000002")
    other.add_to_hass(hass)
    result = await reconfigure(hass, entry, {})
    assert result["reason"] == "reauth_successful"
    assert "api_key" not in entry.data and "api_key" not in other.data
    after = {(e.entity_id, e.unique_id) for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)}
    assert before == after and len(after) == 4


async def test_refused_new_key_changes_nothing(hass):
    entry = await setup_station(hass, meteofrance(), station_entry(key=None))
    result = await reconfigure(hass, entry, {"api_key": KEY}, meteofrance(rain_stations=ApiKeyRefused("refused")))
    assert result["errors"] == {"api_key": "meteofrance_key_refused"}
    assert "api_key" not in entry.data


async def test_local_gauge_cannot_be_reconfigured(hass):
    gauge = MockConfigEntry(domain=DOMAIN, unique_id="rainfall:ha_sensor:x", data={
        "entry_type": "rainfall", "source": "ha_sensor", "entity_id": "sensor.gauge", "registry_id": None,
    })
    gauge.add_to_hass(hass)
    result = await gauge.start_reconfigure_flow(hass)
    assert result["type"] == FlowResultType.ABORT and result["reason"] == "rainfall_sensor_fixed"
