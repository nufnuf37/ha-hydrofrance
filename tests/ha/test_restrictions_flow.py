"""Native Home Assistant coverage of the water-use profile (#54).

VigiEau answers are the real captures of tests/fixtures/vigieau (17 December
2026, public communes and the public API Géo centre of Auch), served through
the real adapter. API Géo answers reuse the public values of
docs/api/GEO_EVIDENCE.md and of the live probe of Auch (17 December 2026).
Combinations built here (a capture reused for another profile, a failure,
a home placed at a public centre) are marked "synthetic".
"""
import json
import logging
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState, ConfigSubentryData
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.geo import CommuneCentre
from custom_components.hydrofrance.api.http import ApiResponseError, ApiUnavailable
from custom_components.hydrofrance.api.vigieau import VigiEauClient
from custom_components.hydrofrance.config_flow import HydroFranceConfigFlow
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.diagnostics import async_get_config_entry_diagnostics
from custom_components.hydrofrance.restrictions_profile import (
    DEFAULT_THEMES,
    THEME_CATALOGUE,
    home_fingerprint,
)

FIXTURES = Path(__file__).parents[1] / "fixtures" / "vigieau"
FLOW = "custom_components.hydrofrance.location_flow"
TOURS = CommuneCentre("37261", "Tours", "37", 47.3943, 0.6949)
AUCH = CommuneCentre("32013", "Auch", "32", 43.6602, 0.5673)
AUCH_POINT = {"lat": 43.6602, "lon": 0.5673}


@pytest.fixture(autouse=True)
def no_collection():
    """The flows only: collection and entities are covered by test_restrictions_entities.py."""
    with patch("custom_components.hydrofrance.restrictions_ha.setup_location_entry",
               AsyncMock(return_value=True)), \
         patch("custom_components.hydrofrance.restrictions_ha.unload_location_entry",
               AsyncMock(return_value=True)):
        yield


def capture(name):
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data["status"], data["response"]


class FakeVigiEau:
    """Serve captures by request; record every parameter sent to VigiEau."""

    def __init__(self, by_commune=None, by_point=None):
        self.by_commune, self.by_point, self.requests = by_commune or {}, by_point, []

    async def get(self, url, params):
        self.requests.append(dict(params))
        answer = self.by_commune.get(params.get("commune")) if "commune" in params else self.by_point
        if isinstance(answer, Exception):
            raise answer
        status, payload = capture(answer)
        if status != 200:
            raise ApiResponseError("conflict", status=status)
        return payload


def patched(api, *, search=(TOURS,), at=(TOURS,), by_code=AUCH):
    return (
        patch(f"{FLOW}.create_vigieau_client", return_value=VigiEauClient(api)),
        patch(f"{FLOW}.search_communes", AsyncMock(return_value=list(search))),
        patch(f"{FLOW}.commune_centres_at", AsyncMock(return_value=list(at))),
        patch(f"{FLOW}.commune_by_code", AsyncMock(return_value=by_code)),
    )


async def _start(hass, step="location_commune"):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert "location" in result["menu_options"]
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "location"})
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": step})


async def _to_profile(hass, code):
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"query": "x"})
    assert result["step_id"] == "location_selection"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"commune_code": code})
    return await _choose_restrictions(hass, result)


async def _choose_restrictions(hass, result):
    # The first subentry of a new place: restrictions or flood vigilance (#58).
    assert result["type"] is FlowResultType.MENU and result["step_id"] == "location_module"
    assert result["menu_options"] == ["restrictions_profile", "vigilance_sections"]
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "restrictions_profile"})
    assert result["step_id"] == "restrictions_profile"
    return result


def _themes(result):
    return [option["value"] for option in result["data_schema"].schema["themes"].config["options"]]


def _default(result, name):
    (key,) = [k for k in result["data_schema"].schema if k == name]
    return key.default()


def test_default_themes_are_household_uses_of_the_catalogue():
    # #246 lot B: the three most common household uses, all in the catalogue.
    assert DEFAULT_THEMES == ("Arroser", "Nettoyer", "Remplir ou vidanger")
    assert set(DEFAULT_THEMES) <= set(THEME_CATALOGUE)


def location_entry(code="37261", name="Tours", subentries=()):
    return MockConfigEntry(
        domain=DOMAIN, unique_id=f"location:{code}", title=f"{name}",
        data={"entry_type": "location", "insee": code, "name": name, "department": code[:2]},
        subentries_data=list(subentries),
    )


def profile_subentry(profile="particulier", **data):
    return ConfigSubentryData(
        subentry_type="restrictions", title=f"Restrictions · {profile}", unique_id=profile,
        data={"profile": profile, "water_types": ["AEP"], "themes": ["Arroser"],
              "point_source": "commune", **data},
    )


async def test_commune_without_restriction_creates_place_and_profile(hass):
    api = FakeVigiEau({"37261": "zones_v2_tours_confirmed_none.json"})
    patches = patched(api)
    with patches[0], patches[1], patches[2], patches[3]:
        result = await _to_profile(hass, "37261")
        # #246 lot B: tap water and a household profile are pre-selected.
        assert _default(result, "water_types") == ["aep"]
        assert _default(result, "profile") == "particulier"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"profile": "particulier", "water_types": ["aep"]})
        assert result["step_id"] == "restrictions_themes"
        assert _default(result, "themes") == list(DEFAULT_THEMES)
        assert result["description_placeholders"]["in_force"] == "—"
        assert result["description_placeholders"]["none"] == "AEP"
        assert result["description_placeholders"]["unknown"] == "—"
        assert set(_themes(result)) == set(THEME_CATALOGUE)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"themes": ["Remplir ou vidanger", "Arroser"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.unique_id == "location:37261"
    assert entry.title == "Tours (37)"
    assert dict(entry.data) == {"entry_type": "location", "insee": "37261", "name": "Tours", "department": "37"}
    (subentry,) = entry.subentries.values()
    assert subentry.subentry_type == "restrictions" and subentry.unique_id == "particulier"
    assert dict(subentry.data) == {
        "profile": "particulier", "water_types": ["AEP"],
        "themes": ["Arroser", "Remplir ou vidanger"], "point_source": "commune",
    }
    # Only the INSEE code and the profile reach VigiEau.
    assert api.requests == [{"commune": "37261", "profil": "particulier"}]


async def test_other_profile_and_sources_show_themes_in_force(hass):
    # synthetic: the Rennes capture (profile particulier) is reused for another profile.
    api = FakeVigiEau({"35238": "zones_v2_rennes_particulier_full.json"})
    rennes = CommuneCentre("35238", "Rennes", "35", 48.11, -1.68)  # synthetic rounded centre, never sent
    patches = patched(api, search=(rennes,))
    with patches[0], patches[1], patches[2], patches[3]:
        result = await _to_profile(hass, "35238")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"profile": "exploitation", "water_types": ["sup", "sou"]})
        assert result["step_id"] == "restrictions_themes"
        assert result["description_placeholders"]["in_force"] == (
            "Arroser, Nettoyer, Ouvrages hydrauliques, Remplir ou vidanger")
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"themes": ["Irriguer"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (subentry,) = result["result"].subentries.values()
    assert subentry.data["water_types"] == ["SUP", "SOU"]
    assert subentry.data["profile"] == "exploitation" and subentry.unique_id == "exploitation"
    assert api.requests == [{"commune": "35238", "profil": "exploitation"}]


async def test_ambiguous_commune_uses_the_public_centre(hass, caplog):
    caplog.set_level(logging.DEBUG)
    api = FakeVigiEau({"32013": "zones_v2_auch_commune_409.json"}, "zones_v2_auch_centre_point_full.json")
    patches = patched(api, search=(AUCH,))
    with patches[0], patches[1], patches[2], patches[3]:
        result = await _to_profile(hass, "32013")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"profile": "particulier", "water_types": ["aep", "sup"]})
        assert result["step_id"] == "restrictions_point"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"point_source": "commune_centre"})
        assert result["step_id"] == "restrictions_themes"
        assert "Travaux et activités en cours d'eau" in result["description_placeholders"]["in_force"]
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"themes": ["Arroser"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    (subentry,) = entry.subentries.values()
    assert subentry.data["point_source"] == "commune_centre"
    assert subentry.data["centre"] == [43.6602, 0.5673]
    assert "centre" not in str(dict(entry.data)) and "43.66" not in str(dict(entry.data))
    assert api.requests == [
        {"commune": "32013", "profil": "particulier"}, {**AUCH_POINT, "profil": "particulier"},
    ]
    for secret in ("43.66", "0.567", "32013"):
        assert secret not in caplog.text
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics == {"profiles": [{
        "profile": "particulier", "water_types": ["AEP", "SUP"], "themes": ["Arroser"],
        "other_theme_count": 0, "point_source": "commune_centre",
    }]}


async def test_ambiguous_commune_with_home_stores_no_coordinate(hass, caplog):
    caplog.set_level(logging.DEBUG)
    # synthetic: a home position inside Auch, distinct from the public centre.
    hass.config.latitude, hass.config.longitude = 43.6481, 0.5852
    api = FakeVigiEau({"32013": "zones_v2_auch_commune_409.json"}, "zones_v2_auch_centre_point_full.json")
    patches = patched(api, search=(AUCH,), at=(TOURS,))
    with patches[0], patches[1], patches[2] as at, patches[3]:
        result = await _to_profile(hass, "32013")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"profile": "particulier", "water_types": ["aep"]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"point_source": "home"})
        assert result["errors"] == {"base": "home_not_in_commune"}
        assert len(api.requests) == 1  # nothing sent to VigiEau for a home outside the town
        at.return_value = [AUCH]
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"point_source": "home"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"themes": ["Nettoyer"]})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (subentry,) = result["result"].subentries.values()
    assert dict(subentry.data) == {
        "profile": "particulier", "water_types": ["AEP"], "themes": ["Nettoyer"], "point_source": "home",
        "home_fingerprint": home_fingerprint(43.6481, 0.5852),
    }
    # The checked home position is the one sent; nothing of it is stored.
    assert at.await_args_list[-1].args[1:] == (43.6481, 0.5852)
    assert api.requests[-1] == {"lat": 43.6481, "lon": 0.5852, "profil": "particulier"}
    assert "43.64" not in str(dict(subentry.data)) + str(dict(result["result"].data))
    diagnostics = await async_get_config_entry_diagnostics(hass, result["result"])
    assert "43.64" not in str(diagnostics) and "32013" not in str(diagnostics)
    for secret in ("43.64", "0.585", "32013"):
        assert secret not in caplog.text


async def test_home_menu_finds_the_town(hass):
    api = FakeVigiEau({"37261": "zones_v2_tours_confirmed_none.json"})
    patches = patched(api, at=())
    with patches[0], patches[1], patches[2] as at, patches[3]:
        result = await _start(hass, "location_home")
        assert result["step_id"] == "location_home"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["errors"] == {"base": "home_outside_france"}
        at.side_effect = ApiUnavailable("down")  # synthetic
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["errors"] == {"base": "geo_unavailable"}
        at.side_effect, at.return_value = None, [TOURS]
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["step_id"] == "location_selection"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"commune_code": "37261"})
        await _choose_restrictions(hass, result)


async def test_degraded_answers_never_create_a_profile(hass):
    # synthetic: VigiEau first fails, then knows nothing of the town, then answers.
    api = FakeVigiEau({"37261": ApiUnavailable("down")})
    patches = patched(api)
    with patches[0], patches[1], patches[2], patches[3]:
        result = await _to_profile(hass, "37261")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"profile": "particulier", "water_types": []})
        assert result["errors"] == {"water_types": "no_water_type"}
        assert api.requests == []
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"profile": "particulier", "water_types": ["aep"]})
        assert result["errors"] == {"base": "vigieau_unavailable"}
        api.by_commune["37261"] = "zones_v2_unknown_commune.json"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"profile": "particulier", "water_types": ["aep"]})
        assert result["errors"] == {"base": "restrictions_unsupported_area"}
        with pytest.raises(InvalidData):
            await hass.config_entries.flow.async_configure(
                result["flow_id"], {"profile": "foo", "water_types": ["aep"]})
        with pytest.raises(InvalidData):
            await hass.config_entries.flow.async_configure(
                result["flow_id"], {"profile": "particulier", "water_types": ["XXX"]})
        api.by_commune["37261"] = "zones_v2_tours_confirmed_none.json"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"profile": "particulier", "water_types": ["aep"]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"themes": []})
        assert result["errors"] == {"themes": "no_theme"}
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_search_failures(hass):
    api = FakeVigiEau()
    patches = patched(api, search=())
    with patches[0], patches[1] as search, patches[2], patches[3]:
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"query": "x"})
        assert result["errors"] == {"base": "no_communes"}
        search.side_effect = ApiUnavailable("down")  # synthetic
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"query": "x"})
        assert result["errors"] == {"base": "geo_unavailable"}
        search.side_effect = ValueError  # synthetic
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"query": "1"})
        assert result["errors"] == {"query": "invalid_commune_query"}
    assert api.requests == []


async def test_point_failures(hass):
    # synthetic: VigiEau fails or stays ambiguous at the point, then API Géo fails.
    api = FakeVigiEau({"32013": "zones_v2_auch_commune_409.json"}, ApiUnavailable("down"))
    patches = patched(api, search=(AUCH,))
    with patches[0], patches[1], patches[2] as at, patches[3]:
        result = await _to_profile(hass, "32013")
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"profile": "particulier", "water_types": ["aep"]})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"point_source": "commune_centre"})
        assert result["errors"] == {"base": "vigieau_unavailable"}
        api.by_point = "zones_v2_auch_commune_409.json"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"point_source": "commune_centre"})
        assert result["errors"] == {"base": "restrictions_still_ambiguous"}
        at.side_effect = ApiUnavailable("down")
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"point_source": "home"})
        assert result["errors"] == {"base": "geo_unavailable"}
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_duplicate_place_aborts(hass):
    location_entry(subentries=[profile_subentry()]).add_to_hass(hass)
    patches = patched(FakeVigiEau())
    with patches[0], patches[1], patches[2], patches[3]:
        result = await _start(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"query": "Tours"})
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"commune_code": "37261"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "location_already_configured"


async def test_place_has_no_options_or_reconfigure(hass):
    entry = location_entry(subentries=[profile_subentry()])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert not HydroFranceConfigFlow.async_supports_options_flow(entry)
    assert set(HydroFranceConfigFlow.async_get_supported_subentry_types(entry)) == {"restrictions", "vigilance"}
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id})
    # HA offers reconfiguration for every entry of the handler; a place refuses it.
    assert entry.supports_reconfigure and not entry.supports_options
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "location_identity_fixed"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_other_entries_offer_no_subentry(hass):
    river = MockConfigEntry(domain=DOMAIN, data={"entry_type": "hydrometry", "code_station": "K490003010"})
    piezometer = MockConfigEntry(domain=DOMAIN, data={"bss_id": "BSS003FVEA"})
    for entry in (river, piezometer):
        assert HydroFranceConfigFlow.async_get_supported_subentry_types(entry) == {}
        assert HydroFranceConfigFlow.async_supports_options_flow(entry)


async def test_add_second_profile_and_refuse_duplicate(hass):
    entry = location_entry(subentries=[profile_subentry()])
    entry.add_to_hass(hass)
    api = FakeVigiEau({"37261": "zones_v2_tours_confirmed_none.json"})
    patches = patched(api)
    with patches[0], patches[1], patches[2], patches[3]:
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "restrictions"), context={"source": config_entries.SOURCE_USER})
        assert result["step_id"] == "restrictions_profile"
        assert _default(result, "water_types") == ["aep"]
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"profile": "entreprise", "water_types": ["sou"]})
        # A new subentry starts from the defaults, not from the existing profile.
        assert _default(result, "themes") == list(DEFAULT_THEMES)
        result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"themes": ["ICPE"]})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "restrictions"), context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"profile": "particulier", "water_types": ["aep"]})
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "profile_already_configured"
    profiles = {sub.unique_id: dict(sub.data) for sub in entry.subentries.values()}
    assert profiles["entreprise"] == {
        "profile": "entreprise", "water_types": ["SOU"], "themes": ["ICPE"], "point_source": "commune",
    }
    assert len(profiles) == 2
    assert api.requests == [{"commune": "37261", "profil": "entreprise"}]


async def test_reconfigure_profile_keeps_identity(hass):
    entry = location_entry("32013", "Auch", subentries=[profile_subentry(
        water_types=["SUP", "AEP"], themes=["Arroser", "Ancienne thématique"], point_source="home")])
    entry.add_to_hass(hass)
    (subentry_id,) = entry.subentries
    api = FakeVigiEau({"32013": "zones_v2_auch_commune_409.json"}, "zones_v2_auch_centre_point_full.json")
    patches = patched(api, by_code=AUCH)
    with patches[0], patches[1], patches[2], patches[3] as by_code:
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "restrictions"),
            context={"source": config_entries.SOURCE_RECONFIGURE, "subentry_id": subentry_id})
        assert result["step_id"] == "restrictions_profile"
        assert "profile" not in result["data_schema"].schema
        # Stored VigiEau codes are shown through lower-case selector options (hassfest).
        (key,) = [k for k in result["data_schema"].schema if k == "water_types"]
        assert key.default() == ["sup", "aep"]
        assert result["data_schema"].schema[key].config["options"] == ["aep", "sup", "sou"]
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"water_types": ["aep", "sup"]})
        assert result["step_id"] == "restrictions_point"
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"point_source": "commune_centre"})
        by_code.assert_awaited_once()
        # A theme that left every order stays offered, so it is never dropped silently.
        assert "Ancienne thématique" in _themes(result)
        # The stored choice is pre-checked, never replaced by the defaults (#246 lot B).
        assert sorted(_default(result, "themes")) == ["Ancienne thématique", "Arroser"]
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"themes": ["Arroser"]})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    subentry = entry.subentries[subentry_id]
    assert subentry.unique_id == "particulier"
    assert dict(subentry.data) == {
        "profile": "particulier", "water_types": ["AEP", "SUP"], "themes": ["Arroser"],
        "point_source": "commune_centre", "centre": [43.6602, 0.5673],
    }


async def test_added_profile_without_public_centre(hass):
    # synthetic: API Géo no longer knows the code, so no centre can be sent.
    entry = location_entry("32013", "Auch")
    entry.add_to_hass(hass)
    api = FakeVigiEau({"32013": "zones_v2_auch_commune_409.json"}, "zones_v2_auch_centre_point_full.json")
    patches = patched(api, by_code=None)
    with patches[0], patches[1], patches[2], patches[3]:
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "restrictions"), context={"source": config_entries.SOURCE_USER})
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"profile": "particulier", "water_types": ["aep"]})
        assert result["step_id"] == "restrictions_point"
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"point_source": "commune_centre"})
    assert result["errors"] == {"base": "restrictions_unsupported_area"}
    assert len(api.requests) == 1
    assert entry.subentries == {}


async def test_diagnostics_keep_known_values_only(hass):
    # synthetic: a stored provider label could hold anything; it is only counted.
    entry = location_entry(subentries=[profile_subentry(
        themes=["Arroser", "12 rue X 37000 Tours"], point_source="elsewhere", water_types=["AEP", "??"])])
    entry.add_to_hass(hass)
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics == {"profiles": [{
        "profile": "particulier", "water_types": ["AEP"], "themes": ["Arroser"],
        "other_theme_count": 1, "point_source": "invalid",
    }]}
