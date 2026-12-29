"""Seasonal discharge level in Home Assistant (#242)."""
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.helpers import entity_registry as er

from custom_components.hydrofrance.api.http import ApiUnavailable, RateLimited
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.diagnostics import async_get_config_entry_diagnostics
from custom_components.hydrofrance.flow_level import LEVELS
from tests.ha.test_hydrometry import CLIENT, entry, observation

CODE = "K683002001"


def daily_flows(latest=5.0, first_year=1990):
    """31 years around 100 m³/s, then the latest published day."""
    async def read(code, start, end):
        assert code == CODE
        daily, day = {}, max(start, datetime(first_year, 1, 1, tzinfo=UTC).date())
        while day < end - timedelta(days=1):
            daily[day] = 100.0 + day.year % 10
            day += timedelta(days=1)
        if latest is not None:
            daily[end - timedelta(days=1)] = latest
        return daily
    return read


async def setup(hass, client):
    river = entry(CODE, "La Loire à Langeais")
    river.add_to_hass(hass)
    with patch(CLIENT, return_value=client):
        assert await hass.config_entries.async_setup(river.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    return river


def state(hass, key="river_flow_level"):
    entity = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"hydrometry:{CODE}:{key}")
    return hass.states.get(entity)


def river_client(**kwargs):
    client = AsyncMock()
    client.latest.side_effect = lambda code: observation(code)
    client.daily_flows.side_effect = daily_flows(**kwargs)
    return client


async def test_level_attributes_and_diagnostics(hass):
    client = river_client()
    river = await setup(hass, client)
    level = state(hass)
    assert level.state == "very_low"
    assert level.attributes["options"] == list(LEVELS)
    assert level.attributes["method"] == "seasonal_percentile"
    assert level.attributes["reference_years"] == 30
    assert level.attributes["daily_mean_flow_m3s"] == 5.0
    assert "reason" not in level.attributes
    assert "Vigicrues" in level.attributes["attribution"]
    diagnostics = await async_get_config_entry_diagnostics(hass, river)
    assert diagnostics["flow_level"]["level"] == "very_low"

    # The long series is read once; the next refresh only asks for recent days.
    await river.runtime_data.flow_level.async_refresh()
    (_, first, end), (_, second, _) = (call.args for call in client.daily_flows.await_args_list)
    assert (end - first).days > 30 * 365 and (end - second).days == 10
    assert state(hass).state == "very_low"


async def test_unknown_with_a_reason_never_a_default(hass):
    river = await setup(hass, river_client(first_year=datetime.now(UTC).year - 5))
    assert state(hass).state == "unknown"
    assert state(hass).attributes["reason"] == "short_history"
    assert await hass.config_entries.async_unload(river.entry_id)


async def test_station_without_discharge(hass):
    client = river_client()
    client.daily_flows.side_effect = None
    client.daily_flows.return_value = {}
    await setup(hass, client)
    assert state(hass).state == "unknown"
    assert state(hass).attributes["reason"] == "no_daily_discharge"


async def test_failure_leaves_real_time_entities_alone(hass):
    client = river_client()
    client.daily_flows.side_effect = ApiUnavailable()
    river = await setup(hass, client)
    assert state(hass).state == "unavailable"
    assert float(state(hass, "river_flow").state) == 196.0
    assert (await async_get_config_entry_diagnostics(hass, river))["flow_level"] == {"read": False}

    # Recovery, then a rate limit: the last level stays, with its date.
    client.daily_flows.side_effect = daily_flows()
    await river.runtime_data.flow_level.async_refresh()
    client.daily_flows.side_effect = RateLimited(7200)
    await river.runtime_data.flow_level.async_refresh()
    await hass.async_block_till_done()
    assert state(hass).state == "very_low"


async def test_level_expires_during_a_long_outage(hass, freezer):
    client = river_client()
    river = await setup(hass, client)
    freezer.tick(timedelta(days=6))
    client.daily_flows.side_effect = ApiUnavailable()
    await river.runtime_data.flow_level.async_refresh()
    river.runtime_data.flow_level.async_update_listeners()
    await hass.async_block_till_done()
    assert state(hass).state == "unknown"
    assert state(hass).attributes["reason"] == "outdated"
