"""Native Home Assistant coverage of Vigicrues collection and entities (#59).

The bulletin is the real excerpt tests/fixtures/vigicrues/info_vigicru_excerpt.json
(bulletin 16122026_16, every section green), served through the real adapter.
The clock is frozen one hour after its publication. Yellow, orange and red
levels, failures and moved clocks are marked "synthetic". Section codes are
public (the Loire at Tours) and must never leave the entity unique ids.
"""
import asyncio
import copy
import json
import logging
from datetime import timedelta
from pathlib import Path
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.http import ApiUnavailable
from custom_components.hydrofrance.api.vigicrues import VigicruesClient
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.diagnostics import async_get_config_entry_diagnostics
from custom_components.hydrofrance.polling import SharedPolling
from custom_components.hydrofrance.vigilance_ha import RUNTIME_KEY
from custom_components.hydrofrance.vigilance_state import ATTRIBUTION

FIXTURES = Path(__file__).parents[1] / "fixtures" / "vigicrues"
VFLOW = "custom_components.hydrofrance.vigilance_flow"
POLLING = "custom_components.hydrofrance.vigilance_ha.SharedPolling"
FROZEN = "2026-12-16T15:55:45+00:00"
TOURS = "37261"
SECTIONS = [
    {"code": "LC195", "name": "Loire tourangelle", "origin": "proposed"},
    {"code": "AD1", "name": "Adour amont - Echez", "origin": "manual"},
]


def real_bulletin():
    return json.loads((FIXTURES / "info_vigicru_excerpt.json").read_text(encoding="utf-8"))["response"]


def with_level(payload, code, level):
    # synthetic: one level changed in the real excerpt.
    payload = copy.deepcopy(payload)
    for feature in payload["features"]:
        if feature["properties"]["CdEntCru"] == code:
            feature["properties"]["NivInfViCr"] = level
    return payload


class FakeVigicrues:
    """Serve a payload or raise; record every request."""

    def __init__(self, answer):
        self.answer, self.requests = answer, []

    async def get(self, url, params=None):
        self.requests.append(url)
        answer = self.answer
        if isinstance(answer, Exception):
            raise answer
        return answer


@pytest.fixture
def frozen(freezer):
    freezer.move_to(FROZEN)
    return freezer


def wall_clock_polling(fetch, **kwargs):
    return SharedPolling(fetch, **kwargs, clock=lambda: dt_util.utcnow().timestamp())


def vigilance(sections=SECTIONS):
    return ConfigSubentryData(
        subentry_type="vigilance", title="Vigilance crues", unique_id="vigilance",
        data={"sections": list(sections)},
    )


def place(*subentries, code=TOURS, name="Tours"):
    return MockConfigEntry(
        domain=DOMAIN, unique_id=f"location:{code}", title=f"{name} ({code[:2]})",
        data={"entry_type": "location", "insee": code, "name": name, "department": code[:2]},
        subentries_data=list(subentries),
    )


async def setup(hass, entry, api):
    entry.add_to_hass(hass)
    with patch(f"{VFLOW}.create_vigicrues_client", return_value=VigicruesClient(api)), \
            patch(POLLING, side_effect=wall_clock_polling):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


def sid(entry):
    return next(s.subentry_id for s in entry.subentries.values() if s.subentry_type == "vigilance")


def state(hass, platform, unique_id):
    found = er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)
    assert found, unique_id
    return hass.states.get(found)


async def refresh(hass, entry):
    for coordinator in entry.runtime_data.values():
        await coordinator.async_refresh()
    await hass.async_block_till_done()


async def test_real_green_bulletin_creates_section_entities(hass, frozen):
    entry = place(vigilance())
    await setup(hass, entry, FakeVigicrues(real_bulletin()))
    s = sid(entry)
    lc195 = state(hass, "sensor", f"{s}:section:LC195")
    assert lc195.state == "green"
    assert lc195.attributes["reason"] == "official"
    assert lc195.attributes["section_name"] == "Loire tourangelle"
    assert lc195.attributes["bulletin"] == "16122026_16"
    assert lc195.attributes["attribution"] == ATTRIBUTION
    assert state(hass, "sensor", f"{s}:highest_level").state == "green"
    assert state(hass, "binary_sensor", f"{s}:collection:source_unavailable").state == "off"
    assert state(hass, "binary_sensor", f"{s}:collection:stale_data").state == "off"
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, f"vigilance:{s}"), entry.entry_id)
    assert device is not None and device.manufacturer == "Vigicrues"


async def test_section_absent_from_bulletin_is_unknown_and_blocks_green(hass, frozen):
    # synthetic: GU1 is in the reference list but never in the bulletin.
    entry = place(vigilance([*SECTIONS, {"code": "GU1", "name": "Maroni", "origin": "manual"}]))
    await setup(hass, entry, FakeVigicrues(real_bulletin()))
    s = sid(entry)
    gu1 = state(hass, "sensor", f"{s}:section:GU1")
    assert gu1.state == "unknown"
    assert gu1.attributes["reason"] == "not_covered"
    highest = state(hass, "sensor", f"{s}:highest_level")
    assert (highest.state, highest.attributes["reason"]) == ("unknown", "section_unknown")


async def test_synthetic_level_change_and_highest(hass, frozen):
    api = FakeVigicrues(real_bulletin())
    entry = place(vigilance())
    await setup(hass, entry, api)
    s = sid(entry)
    api.answer = with_level(real_bulletin(), "LC195", 3)
    frozen.tick(timedelta(minutes=16))
    await refresh(hass, entry)
    assert state(hass, "sensor", f"{s}:section:LC195").state == "orange"
    assert state(hass, "sensor", f"{s}:highest_level").state == "orange"
    assert state(hass, "sensor", f"{s}:section:AD1").state == "green"


async def test_synthetic_outage_keeps_warning_hides_green_then_recovers(hass, frozen):
    api = FakeVigicrues(with_level(real_bulletin(), "LC195", 2))
    entry = place(vigilance())
    await setup(hass, entry, api)
    s = sid(entry)
    api.answer = ApiUnavailable("down")
    frozen.tick(timedelta(minutes=16))
    await refresh(hass, entry)
    assert state(hass, "sensor", f"{s}:section:LC195").state == "yellow"
    ad1 = state(hass, "sensor", f"{s}:section:AD1")
    assert (ad1.state, ad1.attributes["reason"]) == ("unknown", "collection_failed")
    assert state(hass, "binary_sensor", f"{s}:collection:source_unavailable").state == "on"
    # Past 3 h without success nothing is shown, not even yellow.
    frozen.tick(timedelta(hours=3))
    await refresh(hass, entry)
    lc195 = state(hass, "sensor", f"{s}:section:LC195")
    assert (lc195.state, lc195.attributes["reason"]) == ("unknown", "stale")
    assert state(hass, "binary_sensor", f"{s}:collection:stale_data").state == "on"
    # Recovery: a fresh bulletin is read again.
    payload = real_bulletin()
    payload["DtHrInfoVigiCru"] = (dt_util.utcnow() - timedelta(hours=1)).isoformat()
    api.answer = payload
    frozen.tick(timedelta(minutes=6))
    await refresh(hass, entry)
    assert state(hass, "sensor", f"{s}:section:AD1").state == "green"
    assert state(hass, "binary_sensor", f"{s}:collection:stale_data").state == "off"


async def test_synthetic_old_bulletin_is_never_green(hass, frozen):
    entry = place(vigilance())
    await setup(hass, entry, FakeVigicrues(real_bulletin()))
    s = sid(entry)
    # The source keeps serving the same bulletin for more than 24 h.
    frozen.tick(timedelta(hours=23, minutes=10))
    await refresh(hass, entry)
    lc195 = state(hass, "sensor", f"{s}:section:LC195")
    assert (lc195.state, lc195.attributes["reason"]) == ("unknown", "bulletin_stale")
    assert state(hass, "binary_sensor", f"{s}:collection:stale_data").state == "on"


async def test_one_request_per_interval_for_every_place(hass, frozen):
    api = FakeVigicrues(real_bulletin())
    first = place(vigilance())
    second = place(vigilance([SECTIONS[1]]), code="65286", name="Tarbes")
    await setup(hass, first, api)
    await setup(hass, second, api)
    assert len(api.requests) == 1
    frozen.tick(timedelta(minutes=5))
    await refresh(hass, first)
    await refresh(hass, second)
    assert len(api.requests) == 1
    frozen.tick(timedelta(minutes=11))
    # Concurrent refreshes of both places share one request.
    await asyncio.gather(*(c.async_refresh() for e in (first, second) for c in e.runtime_data.values()))
    assert len(api.requests) == 2


async def test_no_code_in_attributes_or_diagnostics(hass, frozen):
    entry = place(vigilance())
    await setup(hass, entry, FakeVigicrues(real_bulletin()))
    s = sid(entry)
    for unique_id in (f"{s}:section:LC195", f"{s}:section:AD1", f"{s}:highest_level"):
        assert "LC195" not in json.dumps(dict(state(hass, "sensor", unique_id).attributes))
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    dumped = json.dumps(diagnostics["vigilance"])
    for secret in ("LC195", "AD1", "Loire tourangelle", TOURS):
        assert secret not in dumped
    collection = diagnostics["vigilance"]["collection"]
    assert collection["section_count"] == 2
    assert collection["section_reasons"] == {"official": 2}
    assert collection["highest_level"] == "green"


async def test_removed_section_entity_is_removed_and_runtime_closes(hass, frozen):
    entry = place(vigilance())
    await setup(hass, entry, FakeVigicrues(real_bulletin()))
    s = sid(entry)
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{s}:section:AD1")
    subentry = entry.subentries[s]
    with patch(POLLING, side_effect=wall_clock_polling):
        hass.config_entries.async_update_subentry(entry, subentry, data={"sections": [SECTIONS[0]]})
        await hass.async_block_till_done()
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{s}:section:AD1") is None
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{s}:section:LC195")
    assert await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert RUNTIME_KEY not in hass.data


async def test_synthetic_name_repeating_the_code_never_leaks(hass, frozen, caplog):
    caplog.set_level(logging.DEBUG, logger="custom_components.hydrofrance")
    entry = place(vigilance([{"code": "LC195", "name": "Tronçon LC195", "origin": "manual"}]))
    api = FakeVigicrues(real_bulletin())
    await setup(hass, entry, api)
    s = sid(entry)
    lc195 = state(hass, "sensor", f"{s}:section:LC195")
    assert lc195.state == "green"
    assert "LC195" not in json.dumps(dict(lc195.attributes))
    assert "LC195" not in lc195.entity_id.upper()
    api.answer = ApiUnavailable("down")
    frozen.tick(timedelta(minutes=16))
    await refresh(hass, entry)
    assert "LC195" not in caplog.text


async def test_vigilance_setup_failure_keeps_the_place(hass, frozen):
    # synthetic: the Vigicrues client cannot be built.
    entry = place(vigilance())
    entry.add_to_hass(hass)
    with patch(f"{VFLOW}.create_vigicrues_client", side_effect=RuntimeError("boom")):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    assert entry.runtime_data == {}


async def test_synthetic_reload_during_outage_keeps_known_warning(hass, frozen):
    api = FakeVigicrues(with_level(real_bulletin(), "LC195", 2))
    entry = place(vigilance())
    await setup(hass, entry, api)
    s = sid(entry)
    api.answer = ApiUnavailable("down")
    frozen.tick(timedelta(minutes=16))
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    lc195 = state(hass, "sensor", f"{s}:section:LC195")
    assert (lc195.state, lc195.attributes["reason"]) == ("yellow", "official")


async def test_removing_the_last_vigilance_subentry_closes_the_runtime(hass, frozen):
    entry = place(vigilance())
    await setup(hass, entry, FakeVigicrues(real_bulletin()))
    assert RUNTIME_KEY in hass.data
    hass.config_entries.async_remove_subentry(entry, sid(entry))
    await hass.async_block_till_done()
    assert RUNTIME_KEY not in hass.data


async def test_place_without_vigilance_creates_no_vigicrues_runtime(hass, frozen):
    entry = place()
    await setup(hass, entry, FakeVigicrues(real_bulletin()))
    assert RUNTIME_KEY not in hass.data


@pytest.mark.registry_defaults
async def test_collection_diagnostics_are_disabled_by_default(hass, frozen):
    """#246 lot B: the section and highest-level sensors stay enabled."""
    entry = place(vigilance())
    await setup(hass, entry, FakeVigicrues(real_bulletin()))
    s = sid(entry)
    registry = er.async_get(hass)
    for platform, key in (("binary_sensor", "source_unavailable"), ("binary_sensor", "stale_data"),
                          ("sensor", "last_success")):
        found = registry.async_get_entity_id(platform, DOMAIN, f"{s}:collection:{key}")
        assert registry.async_get(found).disabled_by is er.RegistryEntryDisabler.INTEGRATION, key
    assert state(hass, "sensor", f"{s}:highest_level").state == "green"
    assert state(hass, "sensor", f"{s}:section:LC195").state == "green"
