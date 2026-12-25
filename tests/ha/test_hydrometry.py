"""Native Home Assistant coverage for river collection and entities (#49, #50).

Public station codes; observations are simulated around the real values of
16 December 2026 (Loire at Tours: 1.144 m, 196 m³/s).
"""
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.http import ApiUnavailable
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.diagnostics import async_get_config_entry_diagnostics
from custom_components.hydrofrance.hydrometry_ha import ATTRIBUTION, RUNTIME_KEY
from custom_components.hydrofrance.models import (
    HydrometricObservation,
    HydrometricReading,
)
from custom_components.hydrofrance.polling import SharedPolling

CLIENT = "custom_components.hydrofrance.hydrometry_ha.create_hydrometry_client"
POLLING = "custom_components.hydrofrance.hydrometry_ha.SharedPolling"


def reading(value, age=timedelta(minutes=10), status="Brute"):
    return HydrometricReading(value, datetime.now(UTC) - age, "Non qualifiée", status, "Mesurée")


def observation(code, height=1.144, flow=196.0, with_reference=True, age=timedelta(minutes=10)):
    day = timedelta(hours=24)
    return HydrometricObservation(
        code, datetime.now(UTC),
        reading(height, age) if height is not None else None,
        reading(flow, age) if flow is not None else None,
        reading(1.0, age + day) if with_reference and height is not None else None,
        reading(180.0, age + day) if with_reference and flow is not None else None,
    )


def entry(code, name, minutes=None, river="la Loire", extra=None):
    return MockConfigEntry(
        domain=DOMAIN, unique_id=f"hydrometry:{code}", title=name,
        data={"entry_type": "hydrometry", "code_station": code, "code_site": code[:8],
              "name": name, "river": river, **(extra or {})},
        options={"scan_interval_minutes": minutes} if minutes else {},
    )


def entity_id(hass, code, platform, key):
    result = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"hydrometry:{code}:{key}")
    assert result, key
    return result


async def test_entities_values_attribution_and_device(hass):
    client = AsyncMock()
    client.latest.side_effect = lambda code: observation(code)
    # Sentinel private values must never reach diagnostics.
    loire = entry("K490003010", "La Loire à Tours - Pont Mirabeau",
                  extra={"latitude": 45.0123, "longitude": 1.0456})
    loire.add_to_hass(hass)
    with patch(CLIENT, return_value=client):
        assert await hass.config_entries.async_setup(loire.entry_id)
        await hass.async_block_till_done()

    height = hass.states.get(entity_id(hass, "K490003010", "sensor", "river_height"))
    flow = hass.states.get(entity_id(hass, "K490003010", "sensor", "river_flow"))
    assert float(height.state) == 1.144 and height.attributes["unit_of_measurement"] == "m"
    assert float(flow.state) == 196.0 and flow.attributes["unit_of_measurement"] == "m³/s"
    assert height.attributes["attribution"] == ATTRIBUTION
    assert height.attributes["qualification"] == "Non qualifiée"
    assert height.attributes["status"] == "Brute"
    assert height.attributes["method"] == "Mesurée"
    change = hass.states.get(entity_id(hass, "K490003010", "sensor", "river_height_change_24h"))
    assert round(float(change.state), 3) == 0.144
    assert change.attributes["covered_hours"] == 24.0
    flow_change = hass.states.get(entity_id(hass, "K490003010", "sensor", "river_flow_change_24h"))
    assert float(flow_change.state) == 16.0
    last = hass.states.get(entity_id(hass, "K490003010", "sensor", "river_last_observation"))
    assert last.attributes["code_station"] == "K490003010"
    assert hass.states.get(entity_id(hass, "K490003010", "binary_sensor", "source_unavailable")).state == "off"
    assert hass.states.get(entity_id(hass, "K490003010", "binary_sensor", "stale_data")).state == "off"

    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, "hydrometry:K490003010"), loire.entry_id,
    )
    assert device.configuration_url == "https://www.hydro.eaufrance.fr/stationhydro/K490003010/fiche"
    client.latest.assert_awaited_once_with("K490003010")

    diagnostics = await async_get_config_entry_diagnostics(hass, loire)
    assert diagnostics["collection_status"] == "ok"
    assert diagnostics["quantities"]["flow"]["available"] is True
    assert diagnostics["collection_interval_minutes"] == 30
    for private in ("latitude", "longitude", "45.0123", "1.0456"):
        assert private not in str(diagnostics)


async def test_missing_discharge_and_reference_stay_unknown(hass):
    client = AsyncMock()
    client.latest.side_effect = lambda code: observation(code, flow=None, with_reference=False)
    choisille = entry("K493000201", "La Choisille à Fondettes", river="la Choisille")
    choisille.add_to_hass(hass)
    with patch(CLIENT, return_value=client):
        assert await hass.config_entries.async_setup(choisille.entry_id)
        await hass.async_block_till_done()
    assert float(hass.states.get(entity_id(hass, "K493000201", "sensor", "river_height")).state) == 1.144
    # No discharge: unknown, never zero.
    assert hass.states.get(entity_id(hass, "K493000201", "sensor", "river_flow")).state == "unknown"
    for key in ("river_height_change_24h", "river_flow_change_24h"):
        assert hass.states.get(entity_id(hass, "K493000201", "sensor", key)).state == "unavailable"


async def test_stale_quantity_is_unavailable(hass):
    client = AsyncMock()
    client.latest.side_effect = lambda code: observation(code, age=timedelta(hours=8))
    cher = entry("K671091001", "Le Cher à Tours", river="le Cher")
    cher.add_to_hass(hass)
    with patch(CLIENT, return_value=client):
        assert await hass.config_entries.async_setup(cher.entry_id)
        await hass.async_block_till_done()
    assert hass.states.get(entity_id(hass, "K671091001", "sensor", "river_height")).state == "unavailable"
    assert hass.states.get(entity_id(hass, "K671091001", "binary_sensor", "stale_data")).state == "on"

    # A wider freshness threshold applies without reloading the entry.
    hass.config_entries.async_update_entry(cher, options={"stale_hours": 12})
    await hass.async_block_till_done()
    assert float(hass.states.get(entity_id(hass, "K671091001", "sensor", "river_height")).state) == 1.144
    assert hass.states.get(entity_id(hass, "K671091001", "binary_sensor", "stale_data")).state == "off"
    assert client.latest.await_count == 1


async def test_height_and_discharge_freshness_are_independent(hass):
    now = datetime.now(UTC)
    day = timedelta(hours=24)
    old, recent = timedelta(hours=8), timedelta(minutes=10)
    client = AsyncMock()
    client.latest.return_value = HydrometricObservation(
        "K490003010", now, reading(1.144, old), reading(196.0, recent),
        reading(1.0, old + day), reading(180.0, recent + day),
    )
    loire = entry("K490003010", "La Loire à Tours")
    loire.add_to_hass(hass)
    with patch(CLIENT, return_value=client):
        assert await hass.config_entries.async_setup(loire.entry_id)
        await hass.async_block_till_done()

    def state(key):
        return hass.states.get(entity_id(hass, "K490003010", "sensor", key)).state

    assert state("river_height") == "unavailable"
    assert state("river_height_change_24h") == "unavailable"
    assert float(state("river_flow")) == 196.0
    assert float(state("river_flow_change_24h")) == 16.0
    diagnostics = await async_get_config_entry_diagnostics(hass, loire)
    assert diagnostics["quantities"]["height"]["fresh"] is False
    assert diagnostics["quantities"]["flow"]["fresh"] is True


async def test_long_outage_turns_cached_data_stale(hass, freezer):
    from pytest_homeassistant_custom_component.common import async_fire_time_changed

    client = AsyncMock()
    calls = []

    def latest(code):
        calls.append(code)
        if len(calls) == 1:
            return observation(code)
        raise ApiUnavailable()

    client.latest.side_effect = latest
    loire = entry("K490003010", "La Loire à Tours")
    loire.add_to_hass(hass)

    def polling(fetch, **kwargs):
        # Follow the frozen wall clock instead of time.monotonic.
        return SharedPolling(fetch, **kwargs, clock=lambda: datetime.now(UTC).timestamp())

    with patch(CLIENT, return_value=client), patch(POLLING, side_effect=polling):
        assert await hass.config_entries.async_setup(loire.entry_id)
        await hass.async_block_till_done()
        stale = entity_id(hass, "K490003010", "binary_sensor", "stale_data")
        assert hass.states.get(stale).state == "off"
        # A failed collection marks the source unavailable; afterwards Home
        # Assistant no longer notifies entities on repeated failures.
        freezer.tick(timedelta(minutes=30))
        await loire.runtime_data.async_refresh()
        source = entity_id(hass, "K490003010", "binary_sensor", "source_unavailable")
        assert hass.states.get(source).state == "on"
        assert hass.states.get(stale).state == "off"
        assert len(calls) == 2
        # Only the periodic freshness check can now turn the cached data stale.
        for _ in range(16):
            freezer.tick(timedelta(minutes=30))
            async_fire_time_changed(hass)
            await hass.async_block_till_done()
    assert hass.states.get(stale).state == "on"
    assert hass.states.get(source).state == "on"


async def test_two_stations_outage_recovery_and_stable_ids(hass):
    clock = 0.0
    client = AsyncMock()
    client.latest.side_effect = [
        observation("K490003010"), observation("K671091001", height=0.567, flow=26.2),
        ApiUnavailable("Simulated outage lat=47.39 token=fake"), observation("K490003010", height=1.2),
    ]
    loire = entry("K490003010", "La Loire à Tours", minutes=30)
    cher = entry("K671091001", "Le Cher à Tours", minutes=120, river="le Cher")
    created = []

    def polling(fetch, **kwargs):
        created.append(SharedPolling(fetch, **kwargs, clock=lambda: clock))
        created[-1].close = AsyncMock(wraps=created[-1].close)
        return created[-1]

    with patch(CLIENT, return_value=client) as factory, patch(POLLING, side_effect=polling):
        for item in (loire, cher):
            item.add_to_hass(hass)
            assert await hass.config_entries.async_setup(item.entry_id)
            await hass.async_block_till_done()
        factory.assert_called_once_with(hass)
        assert loire.runtime_data.polling is cher.runtime_data.polling
        loire_height = entity_id(hass, "K490003010", "sensor", "river_height")
        cher_height = entity_id(hass, "K671091001", "sensor", "river_height")
        problem = entity_id(hass, "K490003010", "binary_sensor", "source_unavailable")

        clock = 1800  # Loire due (30 min); Cher cached (120 min).
        await loire.runtime_data.async_refresh()
        await cher.runtime_data.async_refresh()
        assert hass.states.get(loire_height).state == "unavailable"
        assert hass.states.get(problem).state == "on"
        assert float(hass.states.get(cher_height).state) == 0.567
        failed = await async_get_config_entry_diagnostics(hass, loire)
        assert failed["collection_status"] == "unavailable"
        assert "fake" not in str(failed) and "47.39" not in str(failed)

        clock = 2100  # Error retry after 5 minutes.
        await loire.runtime_data.async_refresh()
        assert float(hass.states.get(loire_height).state) == 1.2
        assert hass.states.get(problem).state == "off"
        assert client.latest.await_count == 4

        assert await hass.config_entries.async_unload(loire.entry_id)
        assert float(hass.states.get(cher_height).state) == 0.567
        assert hass.data[RUNTIME_KEY].entries == {cher.entry_id}
        created[0].close.assert_not_awaited()
        assert await hass.config_entries.async_setup(loire.entry_id)
        await hass.async_block_till_done()
        assert entity_id(hass, "K490003010", "sensor", "river_height") == loire_height

        assert await hass.config_entries.async_unload(loire.entry_id)
        assert await hass.config_entries.async_unload(cher.entry_id)
        assert RUNTIME_KEY not in hass.data
        created[0].close.assert_awaited_once()
        assert len(created) == 1


async def test_first_refresh_failure_retries_and_releases_runtime(hass):
    client = AsyncMock()
    client.latest.side_effect = ApiUnavailable()
    loire = entry("K490003010", "La Loire à Tours")
    loire.add_to_hass(hass)
    created = []

    def polling(fetch, **kwargs):
        created.append(SharedPolling(fetch, **kwargs))
        created[-1].close = AsyncMock(wraps=created[-1].close)
        return created[-1]

    with patch(CLIENT, return_value=client), patch(POLLING, side_effect=polling):
        await hass.config_entries.async_setup(loire.entry_id)
        await hass.async_block_till_done()
    assert loire.state is config_entries.ConfigEntryState.SETUP_RETRY
    assert RUNTIME_KEY not in hass.data
    created[0].close.assert_awaited_once()


async def test_invalid_entry_does_not_leak_runtime(hass):
    broken = MockConfigEntry(domain=DOMAIN, unique_id="hydrometry:broken", data={
        "entry_type": "hydrometry", "code_site": "K4900030",
    })
    broken.add_to_hass(hass)
    with patch(CLIENT, return_value=AsyncMock()):
        await hass.config_entries.async_setup(broken.entry_id)
        await hass.async_block_till_done()
    assert broken.state is config_entries.ConfigEntryState.SETUP_ERROR
    assert RUNTIME_KEY not in hass.data


async def test_river_and_groundwater_entries_coexist(hass):
    from custom_components.hydrofrance.models import GroundwaterObservation

    now = datetime.now(UTC)
    groundwater_client = AsyncMock()
    groundwater_client.latest.return_value = GroundwaterObservation(
        "BSS999TEST", "09999X0999/P", now - timedelta(hours=1), now, 24.153, 61.407,
    )
    groundwater_client.station_by_id.return_value = None
    river_client = AsyncMock()
    river_client.latest.side_effect = lambda code: observation(code)
    piezometer = MockConfigEntry(domain=DOMAIN, unique_id="BSS999TEST", data={
        "bss_id": "BSS999TEST", "code_bss": "09999X0999/P",
    })
    loire = entry("K490003010", "La Loire à Tours")
    with patch("custom_components.hydrofrance.runtime.create_client", return_value=groundwater_client), \
            patch(CLIENT, return_value=river_client):
        for item in (piezometer, loire):
            item.add_to_hass(hass)
            assert await hass.config_entries.async_setup(item.entry_id)
            await hass.async_block_till_done()
        registry = er.async_get(hass)
        depth = registry.async_get_entity_id("sensor", DOMAIN, "BSS999TEST_groundwater_depth")
        assert float(hass.states.get(depth).state) == 24.153
        assert hass.data[DOMAIN].entries == {piezometer.entry_id}
        assert hass.data[RUNTIME_KEY].entries == {loire.entry_id}
        assert await hass.config_entries.async_unload(loire.entry_id)
        assert float(hass.states.get(depth).state) == 24.153
        assert await hass.config_entries.async_unload(piezometer.entry_id)


# --- #247: gauge zero, rounded changes, 7-day height change ----------------

RIVER = "Z990000001"


def example_station(altitude=34.509, code=3):
    from custom_components.hydrofrance.api.hydrometry import HydrometricStation
    return HydrometricStation(
        RIVER, RIVER[:8], "La Loire à Ville-Exemple", "la Loire", "Ville-Exemple", "99123",
        None, None, True, None, "STD", zero_altitude_m=altitude, altitude_system_code=code,
    )


def example_observation(code):
    # Real values of 23-24 December 2026, heights below the gauge zero.
    age, day = timedelta(minutes=10), timedelta(hours=24)
    return HydrometricObservation(
        code, datetime.now(UTC), reading(-1.227, age), reading(220.0, age),
        reading(-1.287, age + day), reading(224.0, age + day),
    )


async def setup_example_river(hass, client):
    river_entry = entry(RIVER, "La Loire à Ville-Exemple")
    river_entry.add_to_hass(hass)
    with patch(CLIENT, return_value=client):
        assert await hass.config_entries.async_setup(river_entry.entry_id)
        await hass.async_block_till_done()
    return river_entry


async def test_gauge_zero_week_change_and_rounding(hass):
    client = AsyncMock()
    client.latest.side_effect = example_observation
    client.station_by_code.return_value = example_station()

    async def reference_at(code, quantity, target):
        assert (code, quantity) == (RIVER, "H")
        return HydrometricReading(-1.393, target + timedelta(minutes=5), "Non qualifiée", "Brute", "Mesurée")

    client.reference_at.side_effect = reference_at
    river_entry = await setup_example_river(hass, client)

    def state(platform, key):
        return hass.states.get(entity_id(hass, RIVER, platform, key))

    height = state("sensor", "river_height")
    assert float(height.state) == -1.227
    assert height.attributes["height_reference"] == "gauge_zero"
    assert height.attributes["zero_altitude_m"] == 34.509
    assert height.attributes["altitude_system_code"] == 3
    # No binary-float residue such as 0.0599999999999998 in the state.
    assert state("sensor", "river_height_change_24h").state == "0.06"
    assert state("sensor", "river_flow_change_24h").state == "-4.0"
    assert "height_reference" not in state("sensor", "river_flow").attributes
    week = state("sensor", "river_height_change_7d")
    assert week.state == "0.166"
    assert week.attributes["unit_of_measurement"] == "m"
    assert week.attributes["covered_hours"] == round(7 * 24 - 5 / 60, 2)
    zero = state("sensor", "river_zero_altitude")
    assert float(zero.state) == 34.509 and zero.attributes["altitude_system_code"] == 3
    assert er.async_get(hass).async_get(zero.entity_id).entity_category == "diagnostic"

    # A coordinator refresh without a new height reads neither reference again.
    await river_entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert client.reference_at.await_count == 1
    assert client.station_by_code.await_count == 1


async def test_existing_unique_ids_are_kept(hass):
    client = AsyncMock()
    client.latest.side_effect = example_observation
    client.station_by_code.return_value = example_station()
    client.reference_at.return_value = None
    river_entry = await setup_example_river(hass, client)
    unique_ids = {
        e.unique_id for e in er.async_entries_for_config_entry(er.async_get(hass), river_entry.entry_id)
    }
    before = {f"hydrometry:{RIVER}:{key}" for key in (
        "river_height", "river_flow", "river_height_change_24h", "river_flow_change_24h",
        "river_last_observation", "source_unavailable", "stale_data",
    )}
    added = {f"hydrometry:{RIVER}:{key}" for key in ("river_height_change_7d", "river_zero_altitude")}
    assert unique_ids == before | added


async def test_week_and_station_failures_only_affect_their_entities(hass):
    client = AsyncMock()
    client.latest.side_effect = example_observation
    client.station_by_code.side_effect = ApiUnavailable()
    client.reference_at.side_effect = ApiUnavailable()
    await setup_example_river(hass, client)

    def state(key):
        return hass.states.get(entity_id(hass, RIVER, "sensor", key))

    assert float(state("river_height").state) == -1.227
    assert state("river_height").attributes["height_reference"] == "gauge_zero"
    assert "zero_altitude_m" not in state("river_height").attributes
    assert state("river_height_change_24h").state == "0.06"
    assert state("river_height_change_7d").state == "unavailable"
    assert state("river_zero_altitude").state == "unavailable"
    assert hass.states.get(entity_id(hass, RIVER, "binary_sensor", "source_unavailable")).state == "off"


async def test_station_without_published_altitude(hass):
    client = AsyncMock()
    client.latest.side_effect = example_observation
    client.station_by_code.return_value = example_station(altitude=None, code=None)
    client.reference_at.return_value = None
    await setup_example_river(hass, client)
    zero = hass.states.get(entity_id(hass, RIVER, "sensor", "river_zero_altitude"))
    assert zero.state == "unavailable"
    # Missing 7-day reference: unavailable, never a guessed change.
    week = hass.states.get(entity_id(hass, RIVER, "sensor", "river_height_change_7d"))
    assert week.state == "unavailable"


async def test_week_reference_is_not_requested_again_after_a_failure(hass):
    """One request per new height; after a failure, a new try only after 30 min."""
    client = AsyncMock()
    client.latest.side_effect = example_observation
    client.station_by_code.return_value = example_station()
    client.reference_at.side_effect = ApiUnavailable()
    river_entry = await setup_example_river(hass, client)
    coordinator = river_entry.runtime_data
    assert client.reference_at.await_count == 1
    for _ in range(3):
        await coordinator.async_refresh()
        await hass.async_block_till_done()
    assert client.reference_at.await_count == 1

    # A new height is read at once, even right after a failure.
    newer = example_observation(RIVER)
    newer = HydrometricObservation(
        RIVER, newer.retrieved_at, reading(-1.220, timedelta(minutes=5)), newer.flow,
        newer.height_24h, newer.flow_24h,
    )
    client.reference_at.side_effect = None
    client.reference_at.return_value = reading(-1.393, timedelta(days=7, minutes=5))
    await coordinator._read_week_reference(newer)
    assert client.reference_at.await_count == 2
    assert coordinator.height_7d is not None

    # Same height after a failure: retried once the 30-minute delay has passed.
    client.reference_at.side_effect = ApiUnavailable()
    coordinator._height_7d_for = None
    await coordinator._read_week_reference(newer)
    assert client.reference_at.await_count == 3
    await coordinator._read_week_reference(newer)
    assert client.reference_at.await_count == 3
    coordinator._height_7d_failed_at -= timedelta(minutes=31)
    await coordinator._read_week_reference(newer)
    assert client.reference_at.await_count == 4


@pytest.mark.registry_defaults
async def test_river_collection_diagnostics_are_disabled_by_default(hass):
    """#246 lot B: source and freshness problems start disabled; dates and zero stay enabled."""
    client = AsyncMock()
    client.latest.side_effect = example_observation
    client.station_by_code.return_value = example_station()
    client.reference_at.return_value = None
    await setup_example_river(hass, client)
    registry = er.async_get(hass)
    for key in ("source_unavailable", "stale_data"):
        found = registry.async_get_entity_id("binary_sensor", DOMAIN, f"hydrometry:{RIVER}:{key}")
        assert registry.async_get(found).disabled_by is er.RegistryEntryDisabler.INTEGRATION, key
    for key in ("river_height", "river_last_observation", "river_zero_altitude"):
        assert registry.async_get(entity_id(hass, RIVER, "sensor", key)).disabled_by is None, key


async def test_unchanged_height_and_flow_show_a_positive_zero(hass):
    """#255: a change rounding to zero reads 0.0; before, round(-0.0004, 3) showed -0.0."""
    client = AsyncMock()
    # The 24-hour references of observation() are 1.0 m and 180.0 m³/s.
    client.latest.side_effect = lambda code: observation(code, height=0.9996, flow=179.9996)
    loire = entry("K490003010", "La Loire à Tours - Pont Mirabeau")
    loire.add_to_hass(hass)
    with patch(CLIENT, return_value=client):
        assert await hass.config_entries.async_setup(loire.entry_id)
        await hass.async_block_till_done()
    for key in ("river_height_change_24h", "river_flow_change_24h"):
        assert hass.states.get(entity_id(hass, "K490003010", "sensor", key)).state == "0.0", key
