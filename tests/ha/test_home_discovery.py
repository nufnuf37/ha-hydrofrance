"""Shared searches and entry data (#246, lot D, step 1).

The expert flows keep their own tests; these cover what the "my home" flow
will rely on: searches that take their client and deadline as arguments, and
entries created through ``async_step_import`` exactly as the expert flows
create them. Codes are public references; clients are simulated.
"""
import asyncio
import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.geo import CommuneCentre
from custom_components.hydrofrance.api.http import ApiUnavailable, RateLimited
from custom_components.hydrofrance.api.hydrometry import (
    LATEST_WINDOW,
    HydrometricStation,
)
from custom_components.hydrofrance.api.piezometry import Station
from custom_components.hydrofrance.api.sandre_vic import WFS_URL, SandreVicClient
from custom_components.hydrofrance.api.udi import UDI_URL, NetworkLink
from custom_components.hydrofrance.api.vigicrues import TRONCONS_URL, VigicruesClient
from custom_components.hydrofrance.config_flow import HOME_BUNDLE
from custom_components.hydrofrance.const import DOMAIN, HYDROMETRY_ENTRY_TYPE
from custom_components.hydrofrance.home_discovery import (
    MAX_HYDROMETRY_PROBES,
    MAX_PROBES,
    EntrySpec,
    canonical_import,
    deadline_in,
    find_groundwater_stations,
    find_river_stations,
    find_vigilance_sections,
    groundwater_entry,
    load_vigicrues_referential,
    nearest_groundwater,
    nearest_rivers,
    river_entry,
)
from custom_components.hydrofrance.models import (
    GroundwaterObservation,
    HydrometricObservation,
    HydrometricReading,
)
from custom_components.hydrofrance.udi_flow import (
    UDI_ENTRY_TYPE,
    find_udi_networks,
    udi_entry,
    udi_network_label,
    udi_networks_data,
)

FIXTURES = Path(__file__).parents[1] / "fixtures"
SETUP = "custom_components.hydrofrance.async_setup_entry"
NEAR = Station("BSS001FHPZ", "04578X0102/FAEP", 0.684, 47.394, ("123AE05",), 0.35, "TOURS", "2026-12-01")
FAR = Station("BSS000SYKG", "04565X0010/P1", 0.5, 47.5, ("999ZZ99",), 12.0, "LANGEAIS", "2026-12-20")
TOURS = CommuneCentre("37261", "Tours", "37", 47.3943, 0.6949)
NETWORK = {"037000123": {"name": "Tours", "starts": [], "source": None}}


def river(code, name, distance):
    return HydrometricStation(code, code[:8], name, "la Loire", "TOURS", "37261", 0.7, 47.4, True, None, "STD", distance)


LOIRE = river("K490003010", "La Loire à Tours - Pont Mirabeau", 1.1)
LOIRE_B = river("K490003020", "La Loire à Tours - aval", 1.1)
FAR_RIVER = river("K490009999", "La Loire à Langeais", None)


# --- Groundwater -----------------------------------------------------------------

def groundwater(station, age=timedelta(hours=2), depth=12.5, elevation=65.2):
    measured = datetime.now(UTC) - age
    return GroundwaterObservation(station.bss_id, station.code_bss, measured, datetime.now(UTC), depth, elevation)


def piezometry_client(stations, latest):
    client = MagicMock()
    client.discover = AsyncMock(return_value=list(stations))
    client.latest = AsyncMock(side_effect=latest)
    return client


def probed(client):
    return [call.args[0] for call in client.latest.await_args_list]


async def test_groundwater_probes_recent_references_first_and_keeps_fresh_ones():
    stale = Station("BSS000STAL", "00000X0000/S", 0.6, 47.4, (), 3.0, "", "2026-12-25")
    by_id = {NEAR.bss_id: groundwater(NEAR), FAR.bss_id: groundwater(FAR),
             stale.bss_id: groundwater(stale, timedelta(days=30))}
    client = piezometry_client([NEAR, FAR, stale], lambda bss, code: by_id[bss])
    found = await find_groundwater_stations(client, 47.39, 0.68, 20)
    assert probed(client) == [stale.bss_id, FAR.bss_id, NEAR.bss_id]
    assert found.error is None and list(found.items) == [FAR.bss_id, NEAR.bss_id]
    assert found.labels[NEAR.bss_id] == f"TOURS · 0.3 km · {NEAR.bss_id} · 2 h · 123AE05"
    assert [s.bss_id for s in nearest_groundwater(found.items.values())] == [NEAR.bss_id, FAR.bss_id]


async def test_groundwater_shared_aquifer_comes_first_and_is_labelled():
    client = piezometry_client([NEAR, FAR], lambda bss, code: groundwater(NEAR if bss == NEAR.bss_id else FAR))
    found = await find_groundwater_stations(client, 47.39, 0.68, 20, frozenset({"123AE05"}))
    assert probed(client) == [NEAR.bss_id, FAR.bss_id]
    assert found.labels[NEAR.bss_id].endswith(" · BDLISA: 123AE05")
    assert "BDLISA" not in found.labels[FAR.bss_id]
    assert nearest_groundwater(found.items.values(), frozenset({"999ZZ99"}))[0] is FAR


async def test_groundwater_level_alone_is_usable_and_empty_is_not():
    values = {NEAR.bss_id: groundwater(NEAR, depth=None, elevation=None),
              FAR.bss_id: groundwater(FAR, depth=None, elevation=61.4)}
    found = await find_groundwater_stations(
        piezometry_client([NEAR, FAR], lambda bss, code: values[bss]), 47.39, 0.68, 20)
    assert list(found.items) == [FAR.bss_id]


async def test_groundwater_probe_failures():
    def flaky(bss, code):
        if bss == FAR.bss_id:
            raise ApiUnavailable()
        return groundwater(NEAR)

    found = await find_groundwater_stations(piezometry_client([NEAR, FAR], flaky), 47.39, 0.68, 20)
    assert found.error is None and list(found.items) == [NEAR.bss_id]

    def limited_after_first(bss, code):
        if bss == NEAR.bss_id:
            raise RateLimited()
        return groundwater(FAR)

    client = piezometry_client([NEAR, FAR], limited_after_first)
    found = await find_groundwater_stations(client, 47.39, 0.68, 20)
    # FAR (newer reference) is probed first; the rate limit then stops probing.
    assert probed(client) == [FAR.bss_id, NEAR.bss_id] and list(found.items) == [FAR.bss_id]

    def always_limited(bss, code):
        raise RateLimited()

    client = piezometry_client([NEAR, FAR], always_limited)
    found = await find_groundwater_stations(client, 47.39, 0.68, 20)
    assert len(probed(client)) == 1 and found.error == "cannot_connect"


async def test_groundwater_errors_match_the_expert_flow():
    assert (await find_groundwater_stations(piezometry_client([], None), 47.39, 0.68, 20)).error == "no_stations"
    stale = await find_groundwater_stations(
        piezometry_client([NEAR], lambda *a: groundwater(NEAR, timedelta(days=30))), 47.39, 0.68, 20)
    assert stale.error == "no_recent_stations"
    down = MagicMock()
    down.discover = AsyncMock(side_effect=ApiUnavailable())
    assert (await find_groundwater_stations(down, 47.39, 0.68, 20)).error == "cannot_connect"

    def invalid_after_first(bss, code):
        if bss == NEAR.bss_id:
            raise ValueError("invalid answer")
        return groundwater(FAR)

    # A provider answer that cannot be read offers nothing, even after a usable station.
    broken = await find_groundwater_stations(piezometry_client([NEAR, FAR], invalid_after_first), 47.39, 0.68, 20)
    assert broken.error == "cannot_connect"


async def test_groundwater_probes_at_most_max_probes():
    stations = [Station(f"BSS{index:07d}", f"X/{index}", 0.6, 47.4, (), float(index)) for index in range(MAX_PROBES + 5)]
    client = piezometry_client(stations, lambda bss, code: None)
    found = await find_groundwater_stations(client, 47.39, 0.68, 20)
    assert len(probed(client)) == MAX_PROBES and found.error == "no_recent_stations"


async def test_groundwater_deadline_keeps_what_was_found():
    async def latest(bss, code):
        if bss == NEAR.bss_id:
            await asyncio.sleep(1)
        return groundwater(FAR)

    client = piezometry_client([NEAR, FAR], latest)
    found = await find_groundwater_stations(client, 47.39, 0.68, 20, deadline=deadline_in(0.2))
    assert probed(client) == [FAR.bss_id, NEAR.bss_id]
    assert found.error is None and list(found.items) == [FAR.bss_id]

    async def slow(bss, code):
        await asyncio.sleep(1)

    nothing = await find_groundwater_stations(piezometry_client([NEAR], slow), 47.39, 0.68, 20, deadline=deadline_in(0.1))
    assert nothing.items == {} and nothing.error == "cannot_connect"


# --- Rivers ---------------------------------------------------------------------------

def reading(value, age=timedelta(minutes=10)):
    return HydrometricReading(value, datetime.now(UTC) - age)


def river_client(stations, latest=None):
    client = MagicMock()
    client.discover = AsyncMock(return_value=list(stations))
    client.latest = AsyncMock(side_effect=latest or (
        lambda code, **kw: HydrometricObservation(code, datetime.now(UTC), reading(1.144), reading(196.0))))
    return client


async def test_river_search_labels_and_probe_window():
    client = river_client([LOIRE])
    found = await find_river_stations(client, 47.39, 0.68, 20)
    assert found.error is None and list(found.items) == [LOIRE.code_station]
    assert found.labels[LOIRE.code_station] == (
        "La Loire à Tours - Pont Mirabeau · 1.1 km · K490003010 · H 1.14 m / Q 196.0 m³/s · 0.2 h")
    assert client.latest.await_args.kwargs == {"window": LATEST_WINDOW, "max_rows": 4}

    flow_only = await find_river_stations(river_client([FAR_RIVER], lambda code, **kw: HydrometricObservation(
        code, datetime.now(UTC), None, reading(42.0))), 47.39, 0.68, 20)
    assert flow_only.labels[FAR_RIVER.code_station] == "La Loire à Langeais · K490009999 · Q 42.0 m³/s · 0.2 h"


async def test_river_search_errors_and_filter():
    none = await find_river_stations(river_client([LOIRE]), 47.39, 0.68, 20, keep=lambda s: False)
    assert none.items == {} and none.error == "no_stations"
    stale = await find_river_stations(river_client([LOIRE], lambda code, **kw: HydrometricObservation(
        code, datetime.now(UTC), reading(1.0, timedelta(days=5)), None)), 47.39, 0.68, 20)
    assert stale.error == "no_recent_stations"
    down = MagicMock()
    down.discover = AsyncMock(side_effect=ApiUnavailable())
    assert (await find_river_stations(down, 47.39, 0.68, 20)).error == "cannot_connect"

    def limited(code, **kw):
        raise RateLimited()

    client = river_client([LOIRE, LOIRE_B], limited)
    found = await find_river_stations(client, 47.39, 0.68, 20)
    assert client.latest.await_count == 1 and found.error == "cannot_connect"


async def test_river_search_offers_partial_results_and_caps_probes():
    async def latest(code, **kw):
        if code == LOIRE_B.code_station:
            await asyncio.sleep(1)
        return HydrometricObservation(code, datetime.now(UTC), reading(1.0), None)

    found = await find_river_stations(river_client([LOIRE, LOIRE_B], latest), 47.39, 0.68, 20, deadline=deadline_in(0.2))
    assert found.error is None and list(found.items) == [LOIRE.code_station]

    stations = [river(f"K49{index:07d}", f"Station {index}", float(index)) for index in range(MAX_HYDROMETRY_PROBES + 3)]
    client = river_client(stations, lambda code, **kw: None)
    await find_river_stations(client, 47.39, 0.68, 20)
    assert client.latest.await_count == MAX_HYDROMETRY_PROBES


def test_nearest_rivers_by_distance_then_code():
    assert nearest_rivers([LOIRE_B, FAR_RIVER, LOIRE]) == [FAR_RIVER, LOIRE, LOIRE_B]


# --- Flood-vigilance sections ---------------------------------------------------------

def response(path):
    return json.loads((FIXTURES / path).read_text(encoding="utf-8"))["response"]


class FakeHttp:
    def __init__(self, answers):
        self.answers, self.requests = answers, []

    async def get(self, url, params=None):
        self.requests.append(url)
        answer = self.answers[url]
        if isinstance(answer, Exception):
            raise answer
        return answer


def referential():
    payload = response("vigicrues/troncons_list_excerpt.json")
    rows = list(payload["ListEntVigiCru"])
    for code, name in (("LC185", "Loire blaisoise"), ("LC285", "Cher dans le Val de Cher"),
                       ("LC295", "Cher tourangeau")):
        rows.append({"CdEntVigiCru": code, "TypEntVigiCru": "8", "LbEntVigiCru": name})
    return {**payload, "ListEntVigiCru": rows}


async def test_vigilance_sections_near_tours():
    known = await load_vigicrues_referential(VigicruesClient(FakeHttp({TRONCONS_URL: referential()})))
    assert known is not None and {"LC195", "LC295"} <= set(known)
    sandre = SandreVicClient(FakeHttp({WFS_URL: response("sandre_vic/troncons_tours_bbox.json")}))
    search = await find_vigilance_sections(known, sandre, TOURS)
    assert search.error is None
    assert set(search.candidates) == {"LC195", "LC295", "LC185", "LC285"}
    # Unreferenced sections are not offered.
    partial = await find_vigilance_sections({"LC195": "Loire tourangelle"}, sandre, TOURS)
    assert list(partial.candidates) == ["LC195"]
    empty = await find_vigilance_sections({}, sandre, TOURS)
    assert empty.candidates == {} and empty.error == "no_section_nearby"


async def test_vigilance_failures():
    assert await load_vigicrues_referential(VigicruesClient(FakeHttp({TRONCONS_URL: ApiUnavailable()}))) is None
    sandre = SandreVicClient(FakeHttp({WFS_URL: ApiUnavailable()}))
    assert (await find_vigilance_sections({"LC195": "x"}, sandre, TOURS)).error == "section_search_unavailable"

    slow = MagicMock()
    async def never_answers(*box):
        await asyncio.sleep(1)

    slow.sections_in_box = never_answers
    late = await find_vigilance_sections({"LC195": "x"}, slow, TOURS, deadline=deadline_in(0.1))
    assert late.error == "section_search_unavailable"


# --- Distribution networks -----------------------------------------------------------

LINKS = [
    NetworkLink("37261", "TOURS", "037000123", "TOURS CENTRE", date(2010, 9, 2), 2026),
    NetworkLink("37261", "TOURS", "037000123", "TOURS CENTRE", date(2012, 1, 5), 2026),
    NetworkLink("37261", "TOURS", "037000456", "TOURS NORD", None, 2026),
]


async def test_udi_networks_grouped_labelled_and_stored(hass):
    with patch("custom_components.hydrofrance.udi_flow.discover_networks", AsyncMock(return_value=LINKS)):
        grouped = await find_udi_networks(hass, "37261", 2026)
    assert list(grouped) == ["037000123", "037000456"] and len(grouped["037000123"]) == 2
    assert udi_network_label("037000123", grouped["037000123"]) == (
        "TOURS CENTRE · TOURS · 037000123 · 2010-09-02 / TOURS CENTRE · TOURS · 037000123 · 2012-01-05")
    assert udi_network_label("037000456", grouped["037000456"]) == "TOURS NORD · TOURS · 037000456 · —"
    data = udi_networks_data(grouped, ["037000456", "037000123"])
    assert list(data) == ["037000456", "037000123"]
    assert data["037000123"] == {"name": "TOURS CENTRE", "starts": ["2010-09-02", "2012-01-05"], "source": UDI_URL}
    assert data["037000456"] == {"name": "TOURS NORD", "starts": [], "source": UDI_URL}
    assert udi_entry("37261", 2026, data) == EntrySpec("udi:37261", "UDI · 37261", {
        "entry_type": UDI_ENTRY_TYPE, "commune_code": "37261", "edition_year": 2026, "networks": data})
    resource = {"kind": "unknown", "status": "unknown"}
    assert udi_entry("37261", 2026, data, resource).data["resource"] == resource


# --- Entries and imports ---------------------------------------------------------------

def test_entry_specs_are_the_expert_flow_entries():
    assert groundwater_entry(NEAR) == EntrySpec(
        NEAR.bss_id, f"Piézomètre {NEAR.bss_id}",
        {"bss_id": NEAR.bss_id, "code_bss": NEAR.code_bss, "aquifer_codes": ["123AE05"]},
    )
    spec = river_entry(LOIRE)
    assert spec == EntrySpec(f"{HYDROMETRY_ENTRY_TYPE}:K490003010", LOIRE.name, {
        "entry_type": HYDROMETRY_ENTRY_TYPE, "code_station": "K490003010", "code_site": "K4900030",
        "name": LOIRE.name, "river": "la Loire"})
    for entry in (groundwater_entry(NEAR), spec, udi_entry("37261", 2026, NETWORK)):
        assert not {"latitude", "longitude"} & set(entry.data)
        assert canonical_import(entry, UDI_ENTRY_TYPE) == entry


async def _import(hass, spec):
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_IMPORT}, data={HOME_BUNDLE: spec},
    )


@pytest.mark.parametrize("spec", [
    groundwater_entry(NEAR), river_entry(LOIRE), udi_entry("37261", 2026, NETWORK),
], ids=["groundwater", "river", "udi"])
async def test_import_creates_the_same_entry_once(hass, spec):
    with patch(SETUP, return_value=True):
        result = await _import(hass, spec)
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert (result["title"], dict(result["data"])) == (spec.title, dict(spec.data))
        (entry,) = hass.config_entries.async_entries(DOMAIN)
        assert entry.unique_id == spec.unique_id and entry.source == config_entries.SOURCE_IMPORT
        again = await _import(hass, spec)
    assert again["type"] is FlowResultType.ABORT and again["reason"] == "already_configured"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


@pytest.mark.parametrize("spec", [
    groundwater_entry(NEAR), river_entry(LOIRE), udi_entry("37261", 2026, NETWORK),
], ids=["groundwater", "river", "udi"])
async def test_import_skips_an_entry_made_by_hand(hass, spec):
    MockConfigEntry(domain=DOMAIN, unique_id=spec.unique_id, data=dict(spec.data)).add_to_hass(hass)
    result = await _import(hass, spec)
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "already_configured"
    assert len(hass.config_entries.async_entries(DOMAIN)) == 1


def _with(spec, **changes):
    return EntrySpec(changes.pop("unique_id", spec.unique_id), changes.pop("title", spec.title),
                     {**spec.data, **changes})


GROUNDWATER = groundwater_entry(NEAR)
RIVER = river_entry(LOIRE)
UDI = udi_entry("37261", 2026, NETWORK)


@pytest.mark.parametrize("data", [
    {},
    {"bss_id": NEAR.bss_id},
    {HOME_BUNDLE: {"unique_id": NEAR.bss_id, "title": GROUNDWATER.title, "data": dict(GROUNDWATER.data)}},
    {HOME_BUNDLE: EntrySpec("location:37261", "Tours (37)", {"entry_type": "location", "insee": "37261"})},
    {HOME_BUNDLE: _with(GROUNDWATER, unique_id="other")},
    {HOME_BUNDLE: _with(GROUNDWATER, title="Mon puits")},
    {HOME_BUNDLE: _with(GROUNDWATER, bss_id="not-a-bss")},
    {HOME_BUNDLE: _with(GROUNDWATER, extra="x")},
    {HOME_BUNDLE: _with(RIVER, unique_id="hydrometry:K490009999")},
    {HOME_BUNDLE: _with(RIVER, code_station="")},
    {HOME_BUNDLE: EntrySpec(RIVER.unique_id, RIVER.title, {k: v for k, v in RIVER.data.items() if k != "code_site"})},
    {HOME_BUNDLE: _with(UDI, unique_id="udi:75056")},
    {HOME_BUNDLE: _with(UDI, commune_code="00000", unique_id="udi:00000", title="UDI · 00000")},
    {HOME_BUNDLE: _with(UDI, networks={})},
    {HOME_BUNDLE: _with(UDI, resource={"kind": "unknown"})},
])
async def test_import_refuses_anything_else(hass, data):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_IMPORT}, data=data,
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "not_supported"
    assert hass.config_entries.async_entries(DOMAIN) == []
