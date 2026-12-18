"""Verify optional quality entities with official source rows in Home Assistant."""

import asyncio
import csv
from pathlib import Path
from unittest.mock import patch

from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.api.http import RateLimited


async def test_quality_entities_keep_censoring_and_official_conclusion(hass):
    root = Path(__file__).parents[1] / "fixtures" / "sise_eaux"
    with (root / "quality_plv.csv").open(encoding="utf-8") as file:
        samples = list(csv.DictReader(file))
    with (root / "quality_result.csv").open(encoding="utf-8") as file:
        results = list(csv.DictReader(file))
    entry = MockConfigEntry(domain=DOMAIN, data={
        "entry_type": "distribution_networks", "commune_code": "75056",
        "edition_year": 2026,
        "networks": {"075000221": {"name": "Centre", "starts": [], "source": None}},
    }, options={"quality_parameters": ["12DCLE", "CA", "PFOS"]})
    entry.add_to_hass(hass)
    with (
        patch("custom_components.hydrofrance.drinking_water_ha.archive_urls",
              return_value={2026: "https://static.data.gouv.fr/dis-2026-dept.zip"}),
        patch("custom_components.hydrofrance.drinking_water_ha.read_department",
              return_value=(samples, results)),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    registry = er.async_get(hass)
    prefix = "udi:75056:075000221:quality:"

    def state(key):
        return hass.states.get(registry.async_get_entity_id("sensor", DOMAIN, prefix + key))

    assert state("12DCLE").state == "<0,10"
    assert state("12DCLE").attributes["reported_bound"] == "0.10"
    assert float(state("CA").state) == 102.0
    assert state("PFOS").state == "unknown"
    assert state("official:conclusion").state == samples[-1]["conclusionprel"]
    coordinator = entry.runtime_data["075000221"]
    with (
        patch("custom_components.hydrofrance.drinking_water_ha.archive_urls",
              return_value={2026: "https://static.data.gouv.fr/dis-2026-dept.zip"}),
        patch("custom_components.hydrofrance.drinking_water_ha.read_department",
              side_effect=[RateLimited(30), (samples, results)]),
    ):
        await coordinator.async_refresh()
        assert not coordinator.last_update_success
        assert state("CA").state == "unavailable"
        await coordinator.async_refresh()
        assert coordinator.last_update_success
        assert float(state("CA").state) == 102.0
    assert await hass.config_entries.async_unload(entry.entry_id)


async def test_dis_networks_are_collected_one_at_a_time(hass):
    """Peak memory (#203): one network at a time, both editions in parallel."""
    networks = ("075000221", "075000222", "075000225")
    entry = MockConfigEntry(domain=DOMAIN, data={
        "entry_type": "distribution_networks", "commune_code": "75056",
        "edition_year": 2026,
        "networks": {code: {"name": code, "starts": [], "source": None} for code in networks},
    }, options={"quality_parameters": ["CA"]})
    entry.add_to_hass(hass)
    active: list[tuple[str, int]] = []
    seen_networks: list[int] = []
    seen_calls: list[int] = []
    calls: list[str] = []

    async def read(session, url, year, department, network, since):
        active.append((network, year))
        seen_networks.append(len({code for code, _ in active}))
        seen_calls.append(len(active))
        calls.append(network)
        try:
            for _ in range(5):
                await asyncio.sleep(0)
            if network == "075000222" and year == 2025:
                raise RateLimited(30)
            return [], []
        finally:
            active.remove((network, year))

    with (
        patch("custom_components.hydrofrance.drinking_water_ha.archive_urls",
              return_value={2025: "https://static.data.gouv.fr/dis-2025-dept.zip",
                            2026: "https://static.data.gouv.fr/dis-2026-dept.zip"}),
        patch("custom_components.hydrofrance.drinking_water_ha.read_department", side_effect=read),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert sorted(calls) == sorted(code for code in networks for _ in range(2))
    assert max(seen_networks) == 1  # never two networks at once
    assert max(seen_calls) == 2  # the two editions of one network in parallel
    # A failed network releases the lock: the others were still collected.
    assert not entry.runtime_data["075000222"].last_update_success
    assert entry.runtime_data["075000221"].last_update_success
    assert entry.runtime_data["075000225"].last_update_success
    assert await hass.config_entries.async_unload(entry.entry_id)
