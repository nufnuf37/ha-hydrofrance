"""Native Home Assistant coverage of the "my home" flow (#246 lot D).

The searches themselves are covered by test_home_discovery.py: here they are
replaced by their results. Codes and towns are public references; VigiEau
answers are the real captures of tests/fixtures/vigieau, served through the
real adapter. The home locations are synthetic.
"""
import json
import logging
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.geo import CommuneCentre
from custom_components.hydrofrance.api.http import ApiResponseError, ApiUnavailable
from custom_components.hydrofrance.api.hydrometry import HydrometricStation
from custom_components.hydrofrance.api.piezometry import Station
from custom_components.hydrofrance.api.udi import NetworkLink
from custom_components.hydrofrance.api.vigieau import VigiEauClient
from custom_components.hydrofrance.const import DOMAIN, LOCATION_ENTRY_TYPE
from custom_components.hydrofrance.home_discovery import (
    Found,
    SectionSearch,
    groundwater_entry,
    river_entry,
)
from custom_components.hydrofrance.my_home_flow import MODULES
from custom_components.hydrofrance.restrictions_profile import DEFAULT_THEMES
from custom_components.hydrofrance.udi_flow import udi_entry, udi_networks_data
from custom_components.hydrofrance.vigilance_sections import Candidate

FLOW = "custom_components.hydrofrance.my_home_flow"
VIGIEAU = Path(__file__).parents[1] / "fixtures" / "vigieau"
HOME = (47.3817, 0.6712)  # synthetic: a home in Tours
TOURS = CommuneCentre("37261", "Tours", "37", 47.3943, 0.6949)
AUCH = CommuneCentre("32013", "Auch", "32", 43.6602, 0.5673)
NEAR = Station("BSS001FHPZ", "04578X0102/FAEP", 0.684, 47.394, ("123AE05",), 0.35, "TOURS", "2026-12-01")
FAR = Station("BSS000SYKG", "04565X0010/P1", 0.5, 47.5, ("999ZZ99",), 12.0, "LANGEAIS", "2026-12-20")
LOIRE = HydrometricStation("K490003010", "K4900030", "La Loire à Tours", "la Loire", "TOURS", "37261",
                           0.7, 47.4, True, None, "STD", 1.1)
CHER = HydrometricStation("K674001001", "K6740010", "Le Cher à Tours", "le Cher", "TOURS", "37261",
                          0.69, 47.37, True, None, "STD", 2.4)
CENTRE_NET = NetworkLink("37261", "TOURS", "037000123", "TOURS CENTRE", date(2010, 9, 2), 2026)
NORTH_NET = NetworkLink("37261", "TOURS", "037000456", "TOURS NORD", None, 2026)
SECTION = Candidate("LC195", "Loire tourangelle", 1.2)


def capture(name):
    data = json.loads((VIGIEAU / name).read_text(encoding="utf-8"))
    return data["status"], data["response"]


class FakeVigiEau:
    """Serve captures by request; record every parameter sent to VigiEau."""

    def __init__(self, by_commune, by_point=None):
        self.by_commune, self.by_point, self.requests = by_commune, by_point, []

    async def get(self, url, params):
        self.requests.append(dict(params))
        answer = self.by_commune.get(params.get("commune")) if "commune" in params else self.by_point
        if isinstance(answer, Exception):
            raise answer
        status, payload = capture(answer)
        if status != 200:
            raise ApiResponseError("conflict", status=status)
        return payload


def found(items, labels=None):
    return Found(items=dict(items), labels=labels or {code: f"label {code}" for code in items})


class Searches:
    """The search results the flow sees, as mocks that can be changed per test."""

    def __init__(self, vigieau=None, town=TOURS):
        self.vigieau = vigieau or FakeVigiEau({"37261": "zones_v2_tours_confirmed_none.json"})
        self.groundwater = AsyncMock(return_value=found({NEAR.bss_id: NEAR, FAR.bss_id: FAR}))
        self.rivers = AsyncMock(return_value=found({CHER.code_station: CHER, LOIRE.code_station: LOIRE}))
        self.town = AsyncMock(return_value=[town])
        self.networks = AsyncMock(return_value={CENTRE_NET.network_code: [CENTRE_NET]})
        self.referential = AsyncMock(return_value={SECTION.code: SECTION.name})
        self.sections = AsyncMock(return_value=SectionSearch(candidates={SECTION.code: SECTION}))

    def __enter__(self):
        self._patches = [
            patch(f"{FLOW}.find_groundwater_stations", self.groundwater),
            patch(f"{FLOW}.find_river_stations", self.rivers),
            patch(f"{FLOW}.commune_centres_at", self.town),
            patch(f"{FLOW}.find_udi_networks", self.networks),
            patch(f"{FLOW}.load_vigicrues_referential", self.referential),
            patch(f"{FLOW}.find_vigilance_sections", self.sections),
            patch("custom_components.hydrofrance.location_flow.create_vigieau_client",
                  return_value=VigiEauClient(self.vigieau)),
            patch("custom_components.hydrofrance.location_flow.commune_centres_at", self.town),
            patch("custom_components.hydrofrance.async_setup_entry", AsyncMock(return_value=True)),
        ]
        for item in self._patches:
            item.start()
        return self

    def __exit__(self, *exc):
        for item in reversed(self._patches):
            item.stop()


@pytest.fixture(autouse=True)
def home(hass):
    hass.config.latitude, hass.config.longitude = HOME


async def _summary(hass, modules=MODULES):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["menu_options"][0] == "my_home"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "my_home"})
    assert result["step_id"] == "my_home"
    assert all(_default(result, module) is True for module in MODULES)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {module: module in modules for module in MODULES})
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert result["progress_action"] == "my_home_search"
    await hass.async_block_till_done()
    result = await hass.config_entries.flow.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "my_home_summary"
    return result


def _default(result, name):
    (key,) = [k for k in result["data_schema"].schema if k == name]
    return key.default()


def _options(result, name):
    (key,) = [k for k in result["data_schema"].schema if k == name]
    return [option["value"] for option in result["data_schema"].schema[key].config["options"]]


def _entries(hass):
    return {entry.unique_id: entry for entry in hass.config_entries.async_entries(DOMAIN)}


async def test_whole_home_in_one_path(hass, caplog):
    caplog.set_level(logging.DEBUG)
    with Searches() as searches:
        result = await _summary(hass)
        assert result["errors"] == {}
        assert result["description_placeholders"]["town"] == "Tours (37)"
        # The nearest station is preselected; no flood section ever is.
        assert _default(result, "groundwater") == NEAR.bss_id
        assert _options(result, "groundwater") == [NEAR.bss_id, FAR.bss_id, "skip"]
        assert _default(result, "river") == LOIRE.code_station
        assert _default(result, "udi") == [CENTRE_NET.network_code]
        assert _default(result, "restrictions") == "add"
        assert _default(result, "vigilance") == []
        assert _options(result, "vigilance") == [SECTION.code]
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "groundwater": NEAR.bss_id, "river": LOIRE.code_station, "udi": [CENTRE_NET.network_code],
            "restrictions": "add", "vigilance": [SECTION.code],
        })
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    place = result["result"]
    assert place.unique_id == f"{LOCATION_ENTRY_TYPE}:37261" and place.title == "Tours (37)"
    assert dict(place.data) == {"entry_type": LOCATION_ENTRY_TYPE, "insee": "37261", "name": "Tours", "department": "37"}
    by_type = {sub.subentry_type: sub for sub in place.subentries.values()}
    assert dict(by_type["restrictions"].data) == {
        "profile": "particulier", "water_types": ["AEP"], "themes": sorted(DEFAULT_THEMES), "point_source": "commune",
    }
    assert by_type["restrictions"].title == "Restrictions · particulier"
    assert by_type["vigilance"].unique_id == "vigilance"
    assert by_type["vigilance"].data["sections"][0]["code"] == SECTION.code
    # The other entries are exactly those of the expert flows.
    entries = _entries(hass)
    expected = [
        groundwater_entry(NEAR), river_entry(LOIRE),
        udi_entry("37261", date.today().year, udi_networks_data(
            {CENTRE_NET.network_code: [CENTRE_NET]}, [CENTRE_NET.network_code])),
    ]
    assert len(entries) == 4
    for spec in expected:
        entry = entries[spec.unique_id]
        assert (entry.title, dict(entry.data)) == (spec.title, dict(spec.data))
    # The home location went to the searches only: never stored, never logged, never to VigiEau.
    assert searches.groundwater.await_args.args[1:4] == (*HOME, 20)
    assert searches.town.await_args.args[1:] == HOME
    assert searches.vigieau.requests == [{"commune": "37261", "profil": "particulier"}]
    stored = str([(dict(e.data), [dict(s.data) for s in e.subentries.values()]) for e in entries.values()])
    for secret in ("47.3817", "0.6712"):
        assert secret not in stored and secret not in caplog.text


async def test_unticked_modules_are_not_searched(hass):
    with Searches() as searches:
        result = await _summary(hass, modules=("groundwater",))
        assert [str(key) for key in result["data_schema"].schema] == ["groundwater"]
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"groundwater": FAR.bss_id})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == FAR.bss_id
    assert list(_entries(hass)) == [FAR.bss_id]
    for mock in (searches.rivers, searches.town, searches.networks, searches.referential):
        mock.assert_not_awaited()
    assert searches.vigieau.requests == []


async def test_no_module_ticked(hass):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "my_home"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], dict.fromkeys(MODULES, False))
    assert result["errors"] == {"base": "my_home_no_module"}


async def test_several_networks_are_offered_unticked(hass):
    with Searches() as searches:
        searches.networks.return_value = {
            CENTRE_NET.network_code: [CENTRE_NET], NORTH_NET.network_code: [NORTH_NET]}
        result = await _summary(hass, modules=("udi",))
        assert _default(result, "udi") == []
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"udi": [NORTH_NET.network_code]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert list(result["result"].data["networks"]) == [NORTH_NET.network_code]


async def test_last_edition_is_used_when_this_one_is_empty(hass):
    with Searches() as searches:
        searches.networks.side_effect = [{}, {CENTRE_NET.network_code: [CENTRE_NET]}]
        result = await _summary(hass, modules=("udi",))
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"udi": [CENTRE_NET.network_code]})
    assert result["result"].data["edition_year"] == date.today().year - 1
    assert [call.args[2] for call in searches.networks.await_args_list] == [date.today().year, date.today().year - 1]


def _add(hass, *specs):
    for spec in specs:
        MockConfigEntry(domain=DOMAIN, unique_id=spec.unique_id, title=spec.title,
                        data=dict(spec.data)).add_to_hass(hass)


def _place(hass, *subentries):
    MockConfigEntry(domain=DOMAIN, unique_id=f"{LOCATION_ENTRY_TYPE}:37261", title="Tours (37)", data={
        "entry_type": LOCATION_ENTRY_TYPE, "insee": "37261", "name": "Tours", "department": "37",
    }, subentries_data=list(subentries)).add_to_hass(hass)


PROFILE = ConfigSubentryData(
    subentry_type="restrictions", title="Restrictions · particulier", unique_id="particulier",
    data={"profile": "particulier", "water_types": ["AEP"], "themes": ["Arroser"], "point_source": "commune"},
)


async def test_a_configured_station_is_left_out(hass):
    _add(hass, groundwater_entry(NEAR))
    with Searches():
        result = await _summary(hass, modules=("groundwater", "river"))
        assert result["errors"] == {}
        assert _options(result, "groundwater") == [FAR.bss_id, "skip"]
        # A station of the module is followed already: nothing added by default.
        assert _default(result, "groundwater") == "skip"
        assert _default(result, "river") == LOIRE.code_station
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"groundwater": FAR.bss_id})
    assert result["result"].unique_id == FAR.bss_id


async def test_every_station_configured(hass):
    _add(hass, groundwater_entry(NEAR), groundwater_entry(FAR))
    with Searches():
        result = await _summary(hass, modules=("groundwater", "river"))
        assert result["errors"] == {"groundwater": "my_home_already_configured"}
        assert _options(result, "groundwater") == ["skip"]


async def test_existing_place_is_never_created_again(hass):
    _place(hass, PROFILE)
    with Searches():
        result = await _summary(hass)
        assert result["errors"] == {
            "restrictions": "my_home_already_configured", "vigilance": "my_home_place_exists",
        }
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "groundwater": "skip", "river": LOIRE.code_station, "udi": [CENTRE_NET.network_code],
            "restrictions": "skip", "vigilance": "skip",
        })
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == river_entry(LOIRE).unique_id
    assert sorted(_entries(hass)) == sorted([f"{LOCATION_ENTRY_TYPE}:37261", river_entry(LOIRE).unique_id, "udi:37261"])
    (place,) = [e for e in hass.config_entries.async_entries(DOMAIN) if e.unique_id.startswith(LOCATION_ENTRY_TYPE)]
    assert len(place.subentries) == 1


async def test_skipping_everything_creates_nothing(hass):
    with Searches():
        result = await _summary(hass, modules=("groundwater", "river"))
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"groundwater": "skip", "river": "skip"})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "my_home_nothing_new"
    assert _entries(hass) == {}


async def test_everything_already_there_creates_nothing(hass):
    _add(hass, groundwater_entry(NEAR), groundwater_entry(FAR), river_entry(LOIRE), river_entry(CHER))
    with Searches():
        result = await _summary(hass, modules=("groundwater", "river"))
        assert result["errors"] == dict.fromkeys(("groundwater", "river"), "my_home_already_configured")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"groundwater": "skip", "river": "skip"})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "my_home_nothing_new"
    assert len(_entries(hass)) == 4


async def test_station_added_meanwhile_is_refused(hass):
    with Searches():
        result = await _summary(hass, modules=("river",))
        _add(hass, river_entry(LOIRE))  # Another flow created it while the summary was open.
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"river": LOIRE.code_station})
    assert result["type"] is FlowResultType.FORM and result["errors"] == {"river": "invalid_station"}
    assert _options(result, "river") == [CHER.code_station, "skip"]


async def test_a_refused_import_leaves_the_rest(hass, caplog):
    with Searches(), patch("custom_components.hydrofrance.config_flow.canonical_import", return_value=None):
        result = await _summary(hass, modules=("groundwater", "river"))
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"groundwater": NEAR.bss_id, "river": LOIRE.code_station})
    assert result["type"] is FlowResultType.CREATE_ENTRY and result["result"].unique_id == NEAR.bss_id
    assert list(_entries(hass)) == [NEAR.bss_id]
    assert result["description"] == "my_home_partial"
    assert result["description_placeholders"] == {"failed": "1"}
    assert "1 of 1 entries could not be created" in caplog.text


async def test_ambiguous_town_asks_for_the_point(hass):
    api = FakeVigiEau({"32013": "zones_v2_auch_commune_409.json"}, "zones_v2_auch_centre_point_full.json")
    with Searches(vigieau=api, town=AUCH):
        result = await _summary(hass, modules=("groundwater", "restrictions", "vigilance"))
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "groundwater": NEAR.bss_id, "restrictions": "add", "vigilance": [SECTION.code]})
        assert result["step_id"] == "restrictions_point"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"point_source": "commune_centre"})
        assert result["step_id"] == "restrictions_themes"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"themes": ["Arroser"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == f"{LOCATION_ENTRY_TYPE}:32013"
    by_type = {sub.subentry_type: sub for sub in result["result"].subentries.values()}
    assert by_type["restrictions"].data["point_source"] == "commune_centre"
    assert by_type["restrictions"].data["centre"] == [43.6602, 0.5673]
    assert by_type["vigilance"].data["sections"][0]["code"] == SECTION.code
    # The detour through the point question kept the rest of the summary.
    assert sorted(_entries(hass)) == sorted([NEAR.bss_id, f"{LOCATION_ENTRY_TYPE}:32013"])
    assert api.requests == [
        {"commune": "32013", "profil": "particulier"}, {"lat": 43.6602, "lon": 0.5673, "profil": "particulier"},
    ]


async def test_ambiguous_town_with_the_home_point_stores_no_coordinate(hass, caplog):
    caplog.set_level(logging.DEBUG)
    api = FakeVigiEau({"32013": "zones_v2_auch_commune_409.json"}, "zones_v2_auch_centre_point_full.json")
    with Searches(vigieau=api, town=AUCH):
        result = await _summary(hass, modules=("restrictions",))
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"restrictions": "add"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"point_source": "home"})
        assert result["step_id"] == "restrictions_themes"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"themes": ["Arroser"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (subentry,) = result["result"].subentries.values()
    assert subentry.data["point_source"] == "home" and "home_fingerprint" in subentry.data
    # Sent to VigiEau because the user chose it; never stored, never logged.
    assert api.requests[-1] == {"lat": HOME[0], "lon": HOME[1], "profil": "particulier"}
    stored = str(dict(result["result"].data)) + str(dict(subentry.data))
    for secret in ("47.3817", "0.6712"):
        assert secret not in stored and secret not in caplog.text


async def test_home_on_several_towns_is_not_guessed(hass):
    with Searches() as searches:
        searches.town.return_value = [TOURS, AUCH]
        result = await _summary(hass)
        assert result["errors"] == dict.fromkeys(("udi", "restrictions", "vigilance"), "my_home_several_towns")
        searches.networks.assert_not_awaited()
        searches.referential.assert_not_awaited()
        assert searches.vigieau.requests == []


async def test_unreadable_edition_falls_back_to_the_last_one(hass):
    with Searches() as searches:
        searches.networks.side_effect = [ApiUnavailable(), {CENTRE_NET.network_code: [CENTRE_NET]}]
        result = await _summary(hass, modules=("udi",))
        assert result["errors"] == {}
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"udi": [CENTRE_NET.network_code]})
    assert result["result"].data["edition_year"] == date.today().year - 1


async def test_a_failing_module_leaves_the_others(hass):
    with Searches() as searches:
        searches.groundwater.side_effect = ApiUnavailable()
        searches.rivers.return_value = Found(error="no_recent_stations")
        searches.referential.return_value = None
        result = await _summary(hass)
        assert result["errors"] == {
            "groundwater": "my_home_search_failed", "river": "my_home_nothing_found",
            "vigilance": "my_home_search_failed",
        }
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {
            "groundwater": "skip", "river": "skip", "udi": [CENTRE_NET.network_code],
            "restrictions": "add", "vigilance": "skip",
        })
        await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert sorted(_entries(hass)) == [f"{LOCATION_ENTRY_TYPE}:37261", "udi:37261"]


async def test_an_unexpected_failure_stays_in_its_module(hass):
    with Searches() as searches:
        searches.rivers.side_effect = RuntimeError("bug")
        searches.networks.side_effect = RuntimeError("bug")
        result = await _summary(hass)
        assert result["errors"] == dict.fromkeys(("river", "udi"), "my_home_search_failed")
        assert _default(result, "groundwater") == NEAR.bss_id
        assert _options(result, "vigilance") == [SECTION.code]
        assert _default(result, "restrictions") == "add"


async def test_town_failure_marks_the_town_modules(hass):
    with Searches() as searches:
        searches.town.side_effect = ApiUnavailable()
        result = await _summary(hass)
        assert result["errors"] == dict.fromkeys(("udi", "restrictions", "vigilance"), "geo_unavailable")
        assert result["description_placeholders"]["town"] == "—"
        searches.networks.assert_not_awaited()
        assert searches.vigieau.requests == []


async def test_too_many_sections_are_refused(hass):
    sections = {f"LC{n:03d}": Candidate(f"LC{n:03d}", f"Section {n}", n) for n in range(1, 30)}
    with Searches() as searches:
        searches.referential.return_value = {code: c.name for code, c in sections.items()}
        searches.sections.return_value = SectionSearch(candidates=sections)
        result = await _summary(hass, modules=("vigilance",))
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"vigilance": list(sections)})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"vigilance": "too_many_sections"}
