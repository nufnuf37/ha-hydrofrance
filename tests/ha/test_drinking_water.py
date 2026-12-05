"""Verify optional quality entities with official source rows in Home Assistant."""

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
