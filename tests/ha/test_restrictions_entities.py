"""Native Home Assistant coverage of VigiEau collection and entities (#55).

VigiEau answers are the real captures of tests/fixtures/vigieau (17 December
2026, public communes and the public API Géo centre of Auch), served through
the real adapter. The clock is frozen on 17 December 2026, 09:40 UTC, so the
real orders are in force. Every change made here to a capture, a failure, a
home position or a date is marked "synthetic". No address or personal
position is used.
"""
import copy
import json
import logging
from datetime import timedelta
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import (
    ConfigEntryState,
    ConfigSubentry,
    ConfigSubentryData,
)
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.geo import CommuneCentre
from custom_components.hydrofrance.api.http import ApiResponseError, ApiUnavailable
from custom_components.hydrofrance.api.vigieau import VigiEauClient
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.diagnostics import async_get_config_entry_diagnostics
from custom_components.hydrofrance.polling import SharedPolling
from custom_components.hydrofrance.restrictions_ha import ATTRIBUTION, RUNTIME_KEY
from custom_components.hydrofrance.restrictions_profile import home_fingerprint

FIXTURES = Path(__file__).parents[1] / "fixtures" / "vigieau"
FLOW = "custom_components.hydrofrance.location_flow"
POLLING = "custom_components.hydrofrance.restrictions_ha.SharedPolling"
FROZEN = "2026-12-17T09:40:00+00:00"
RENNES, AUCH, TOURS = "35238", "32013", "37261"
AUCH_CENTRE = [43.6602, 0.5673]
AUCH_PLACE = CommuneCentre(AUCH, "Auch", "32", *AUCH_CENTRE)
# synthetic: a home position inside Auch, distinct from the public centre.
HOME = (43.6481, 0.5852)
MOVED_HOME = (43.6512, 0.5901)
SIX_HOURS = timedelta(hours=6, minutes=1)


def capture(name):
    data = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return data["status"], data["response"]


class FakeVigiEau:
    """Answer by commune code or for any point; record every request.

    An answer is a capture name, a payload, an exception or a callable
    receiving the request parameters.
    """

    def __init__(self, by_commune=None, point=None):
        self.by_commune, self.point, self.requests = dict(by_commune or {}), point, []

    async def get(self, url, params):
        self.requests.append(dict(params))
        answer = self.by_commune.get(params.get("commune")) if "commune" in params else self.point
        if callable(answer) and not isinstance(answer, type):
            answer = answer(params)
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, dict):
            return answer
        status, payload = capture(answer)
        if status != 200:
            raise ApiResponseError("conflict", status=status)
        return payload


@pytest.fixture
def frozen(freezer):
    freezer.move_to(FROZEN)
    return freezer


def wall_clock_polling(fetch, **kwargs):
    # Follow the frozen wall clock instead of time.monotonic.
    return SharedPolling(fetch, **kwargs, clock=lambda: dt_util.utcnow().timestamp())


def place(code, name, *profiles):
    return MockConfigEntry(
        domain=DOMAIN, unique_id=f"location:{code}", title=f"{name} ({code[:2]})",
        data={"entry_type": "location", "insee": code, "name": name, "department": code[:2]},
        subentries_data=list(profiles),
    )


def profile(name="particulier", water_types=("AEP",), themes=("Arroser",), point_source="commune", **extra):
    return ConfigSubentryData(
        subentry_type="restrictions", title=f"Restrictions · {name}", unique_id=name,
        data={"profile": name, "water_types": list(water_types), "themes": list(themes),
              "point_source": point_source, **extra},
    )


async def setup(hass, entry, api):
    entry.add_to_hass(hass)
    with patch(f"{FLOW}.create_vigieau_client", return_value=VigiEauClient(api)), \
            patch(POLLING, side_effect=wall_clock_polling):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()


def sid(entry, name="particulier"):
    return next(s.subentry_id for s in entry.subentries.values() if s.unique_id == name)


def entity(hass, platform, unique_id):
    found = er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id)
    assert found, unique_id
    return found


def state(hass, platform, unique_id):
    return hass.states.get(entity(hass, platform, unique_id))


async def refresh(hass, entry):
    for coordinator in entry.runtime_data.values():
        await coordinator.async_refresh()
    await hass.async_block_till_done()


def issue(hass, kind, entry, subentry_id):
    return ir.async_get(hass).async_get_issue(DOMAIN, f"restrictions_{kind}_{entry.entry_id}_{subentry_id}")


async def test_rennes_entities_attributes_device_and_diagnostics(hass, frozen, caplog):
    caplog.set_level(logging.DEBUG)
    api = FakeVigiEau({RENNES: "zones_v2_rennes_particulier_full.json"})
    rennes = place(RENNES, "Rennes", profile(water_types=("AEP", "SUP"), themes=("Arroser", "Abreuver")))
    await setup(hass, rennes, api)
    s = sid(rennes)

    arroser = state(hass, "sensor", f"{s}:AEP:arroser")
    assert arroser.state == "conditional"
    assert arroser.attributes["reason"] == "prohibition_with_conditions"
    assert arroser.attributes["attribution"] == ATTRIBUTION
    assert arroser.attributes["options"] == ["allowed", "prohibited", "conditional"]
    assert arroser.attributes["order_validity"] == "in_force"
    assert (arroser.attributes["valid_from"], arroser.attributes["valid_until"]) == ("2026-12-01", "2027-01-16")
    assert arroser.attributes["zone_level"] == "alerte_renforcee"
    assert arroser.attributes["source_revision"] == "169568"
    assert arroser.attributes["document_url"].startswith("https://")
    # The order texts are kept exactly as the adapter read them.
    _, payload = capture("zones_v2_rennes_particulier_full.json")
    aep = next(z for z in payload["zones"] if z["type"] == "AEP")
    texts = {u["description"].strip() for u in aep["usages"] if u["thematique"] == "Arroser"}
    assert {item["text"] for item in arroser.attributes["items"]} == texts
    # A theme absent from the order is unknown, never allowed.
    abreuver = state(hass, "sensor", f"{s}:AEP:abreuver")
    assert abreuver.state == "unknown" and abreuver.attributes["reason"] == "use_not_listed"
    level = state(hass, "sensor", f"{s}:zone_level:SUP")
    assert level.state == "alerte_renforcee" and level.attributes["reason"] == "restricted"
    assert state(hass, "binary_sensor", f"{s}:collection:source_unavailable").state == "off"
    assert state(hass, "binary_sensor", f"{s}:collection:stale_data").state == "off"
    assert state(hass, "sensor", f"{s}:collection:last_success").state == "2026-12-17T09:40:00+00:00"

    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, f"restrictions:{s}"), rennes.entry_id)
    assert device.name == "Rennes (35) · particulier"
    assert device.configuration_url == "https://vigieau.gouv.fr"
    assert (device.config_entry_id, device.config_subentry_id) == (rennes.entry_id, s)
    registry = er.async_get(hass)
    ids = {e.unique_id: e.entity_id for e in er.async_entries_for_config_entry(registry, rennes.entry_id)}
    assert len(ids) == 2 * 2 + 2 + 3  # themes × types, levels, diagnostics
    assert all(e.config_subentry_id == s for e in er.async_entries_for_config_entry(registry, rennes.entry_id))
    # One request for the profile, with the INSEE code only.
    assert api.requests == [{"commune": RENNES, "profil": "particulier"}]

    diagnostics = await async_get_config_entry_diagnostics(hass, rennes)
    collection = diagnostics["profiles"][0]["collection"]
    assert collection["collection_status"] == "ok" and collection["stale"] is False
    assert collection["collection_interval_minutes"] == 360
    assert collection["types"]["AEP"] == {
        "zone_level": "alerte_renforcee", "reason": "restricted", "status": "restricted",
        "lookup_reason": "alerte_renforcee", "order_validity": "in_force"}
    assert RENNES not in str(diagnostics) and aep["nom"] not in str(diagnostics)
    assert RENNES not in caplog.text

    # Reload: same identifiers; the unchanged profile reads its cached answer.
    sent = len(api.requests)
    assert await hass.config_entries.async_reload(rennes.entry_id)
    await hass.async_block_till_done()
    assert len(api.requests) == sent
    assert state(hass, "sensor", f"{s}:AEP:arroser").state == "conditional"
    assert {e.unique_id: e.entity_id for e in er.async_entries_for_config_entry(registry, rennes.entry_id)} == ids


async def test_names_use_plain_words_and_existing_entity_ids_stay(hass, frozen):
    """#246: the name reads « tap water »; an entity_id created before 0.6.0 is kept."""
    api = FakeVigiEau({RENNES: "zones_v2_rennes_particulier_full.json"})
    rennes = place(RENNES, "Rennes", profile(water_types=("AEP", "SUP"), themes=("Arroser",)))
    s = sid(rennes)
    registry = er.async_get(hass)
    before = registry.async_get_or_create(
        "sensor", DOMAIN, f"{s}:AEP:arroser", suggested_object_id="rennes_35_particulier_arroser_aep")
    before_level = registry.async_get_or_create(
        "sensor", DOMAIN, f"{s}:zone_level:AEP", suggested_object_id="rennes_35_particulier_niveau_de_restriction_aep")
    await setup(hass, rennes, api)

    kept = state(hass, "sensor", f"{s}:AEP:arroser")
    assert kept.entity_id == before.entity_id == "sensor.rennes_35_particulier_arroser_aep"
    assert kept.name == "Rennes (35) · particulier Arroser · tap water"
    assert kept.attributes["water_type"] == "AEP"
    created = state(hass, "sensor", f"{s}:SUP:arroser")
    assert created.entity_id == "sensor.rennes_35_particulier_arroser_surface_water"
    assert created.attributes["water_type"] == "SUP"
    kept_level = state(hass, "sensor", f"{s}:zone_level:AEP")
    assert kept_level.entity_id == before_level.entity_id == "sensor.rennes_35_particulier_niveau_de_restriction_aep"
    assert kept_level.name == "Rennes (35) · particulier Restriction level · tap water"
    level = state(hass, "sensor", f"{s}:zone_level:SUP")
    assert level.entity_id == "sensor.rennes_35_particulier_restriction_level_surface_water"
    assert level.name == "Rennes (35) · particulier Restriction level · surface water"
    assert level.attributes["water_type"] == "SUP"


async def test_confirmed_absence_is_allowed_with_level_none(hass, frozen):
    api = FakeVigiEau({TOURS: "zones_v2_tours_confirmed_none.json"})
    tours = place(TOURS, "Tours", profile(themes=("Arroser", "Remplir ou vidanger")))
    await setup(hass, tours, api)
    s = sid(tours)
    arroser = state(hass, "sensor", f"{s}:AEP:arroser")
    assert arroser.state == "allowed" and arroser.attributes["reason"] == "no_restriction_confirmed"
    assert arroser.attributes["order_validity"] == "no_order"
    assert state(hass, "sensor", f"{s}:zone_level:AEP").state == "none"


async def test_failure_drops_authorisations_then_recovers_and_turns_stale(hass, frozen, caplog):
    caplog.set_level(logging.DEBUG)
    api = FakeVigiEau({AUCH: "zones_v2_auch_commune_409.json"}, "zones_v2_auch_centre_point_full.json")
    auch = place(AUCH, "Auch", profile(
        water_types=("AEP",), themes=("Abreuver", "Arroser"), point_source="commune_centre", centre=AUCH_CENTRE))
    await setup(hass, auch, api)
    s = sid(auch)
    assert api.requests == [{"lat": 43.6602, "lon": 0.5673, "profil": "particulier"}]
    assert state(hass, "sensor", f"{s}:AEP:abreuver").state == "allowed"
    assert state(hass, "sensor", f"{s}:AEP:arroser").state == "conditional"

    # Within 6 hours nothing is requested again.
    frozen.tick(timedelta(hours=1))
    await refresh(hass, auch)
    assert len(api.requests) == 1

    # synthetic: VigiEau fails at the next collection.
    api.point = ApiUnavailable("Simulated outage lat=43.6602 lon=0.5673")
    frozen.tick(SIX_HOURS)
    await refresh(hass, auch)
    abreuver = state(hass, "sensor", f"{s}:AEP:abreuver")
    assert abreuver.state == "unknown" and abreuver.attributes["reason"] == "collection_failed"
    assert {item["permission"] for item in abreuver.attributes["items"]} == {"unknown"}
    # A known restriction stays visible while the data is fresh.
    assert state(hass, "sensor", f"{s}:AEP:arroser").state == "conditional"
    assert state(hass, "binary_sensor", f"{s}:collection:source_unavailable").state == "on"
    assert state(hass, "binary_sensor", f"{s}:collection:stale_data").state == "off"

    # 24 hours without success: everything is unknown.
    frozen.tick(timedelta(hours=18))
    await refresh(hass, auch)
    arroser = state(hass, "sensor", f"{s}:AEP:arroser")
    assert arroser.state == "unknown" and arroser.attributes["reason"] == "stale"
    assert state(hass, "sensor", f"{s}:zone_level:AEP").state == "unknown"
    assert state(hass, "binary_sensor", f"{s}:collection:stale_data").state == "on"
    diagnostics = await async_get_config_entry_diagnostics(hass, auch)
    assert diagnostics["profiles"][0]["collection"]["collection_status"] == "unavailable"

    # Recovery after the 5-minute error delay.
    api.point = "zones_v2_auch_centre_point_full.json"
    frozen.tick(timedelta(minutes=6))
    await refresh(hass, auch)
    assert state(hass, "sensor", f"{s}:AEP:abreuver").state == "allowed"
    assert state(hass, "binary_sensor", f"{s}:collection:source_unavailable").state == "off"
    for private in ("43.66", "0.567", AUCH):
        assert private not in caplog.text
        assert private not in str(diagnostics)


async def test_ambiguity_after_creation_raises_and_clears_a_repair(hass, frozen):
    # synthetic: a profile stored with the commune, which VigiEau now answers with a 409.
    api = FakeVigiEau({AUCH: "zones_v2_auch_commune_409.json"})
    auch = place(AUCH, "Auch", profile(water_types=("AEP", "SUP")))
    await setup(hass, auch, api)
    s = sid(auch)
    arroser = state(hass, "sensor", f"{s}:SUP:arroser")
    assert arroser.state == "unknown" and arroser.attributes["reason"] == "lookup_ambiguous_location"
    assert state(hass, "sensor", f"{s}:zone_level:SUP").state == "unknown"
    found = issue(hass, "ambiguous", auch, s)
    assert found is not None and not found.is_fixable
    assert found.translation_placeholders == {"place": "Auch (32)", "profile": "particulier"}
    # synthetic: the commune is no longer ambiguous.
    api.by_commune[AUCH] = "zones_v2_tours_confirmed_none.json"
    # A 409 is a complete answer: it is kept for the 6-hour interval.
    frozen.tick(timedelta(minutes=6))
    await refresh(hass, auch)
    assert issue(hass, "ambiguous", auch, s) is not None
    frozen.tick(SIX_HOURS)
    await refresh(hass, auch)
    assert issue(hass, "ambiguous", auch, s) is None
    assert state(hass, "sensor", f"{s}:SUP:arroser").state == "allowed"


def _with_broken_use(params):
    """synthetic: one unreadable use in the real Rennes AEP zone."""
    _, payload = capture("zones_v2_rennes_particulier_full.json")
    payload = copy.deepcopy(payload)
    next(z for z in payload["zones"] if z["type"] == "AEP")["usages"].append({"nom": None})
    return payload


async def test_degraded_answers_are_unknown(hass, frozen):
    api = FakeVigiEau({"99999": "zones_v2_unknown_commune.json", RENNES: _with_broken_use})
    unknown = place("99999", "Inconnue", profile())
    await setup(hass, unknown, api)
    s = sid(unknown)
    arroser = state(hass, "sensor", f"{s}:AEP:arroser")
    assert arroser.state == "unknown" and arroser.attributes["reason"] == "lookup_unavailable"
    assert state(hass, "sensor", f"{s}:zone_level:AEP").attributes["reason"] == "lookup_unavailable"
    # A complete answer is a success: the source itself is not in trouble.
    assert state(hass, "binary_sensor", f"{s}:collection:source_unavailable").state == "off"

    rennes = place(RENNES, "Rennes", profile())
    await setup(hass, rennes, api)
    arroser = state(hass, "sensor", f"{sid(rennes)}:AEP:arroser")
    assert arroser.state == "unknown" and arroser.attributes["reason"] == "uses_incomplete"


async def test_expired_order_is_unknown(hass, freezer):
    # synthetic: the real Rennes order (until 16 January 2027) read the day after.
    freezer.move_to("2027-01-17T09:40:00+00:00")
    _, payload = capture("zones_v2_rennes_particulier_full.json")
    payload = copy.deepcopy(payload)
    for meta in payload["availability"].values():
        meta["asOf"] = "2027-01-17T01:35:13.953Z"
    api = FakeVigiEau({RENNES: payload})
    rennes = place(RENNES, "Rennes", profile())
    await setup(hass, rennes, api)
    s = sid(rennes)
    arroser = state(hass, "sensor", f"{s}:AEP:arroser")
    assert arroser.state == "unknown" and arroser.attributes["reason"] == "order_expired"
    assert arroser.attributes["order_validity"] == "expired"
    assert arroser.attributes["items"], "the texts stay readable"
    assert state(hass, "sensor", f"{s}:zone_level:AEP").attributes["reason"] == "order_expired"


async def test_home_moved_blocks_collection_until_reconfigured(hass, frozen, caplog):
    caplog.set_level(logging.DEBUG)
    hass.config.latitude, hass.config.longitude = HOME
    api = FakeVigiEau({AUCH: "zones_v2_auch_commune_409.json"}, "zones_v2_auch_centre_point_full.json")
    auch = place(AUCH, "Auch", profile(themes=("Abreuver",), point_source="home",
                                       home_fingerprint=home_fingerprint(*HOME)))
    await setup(hass, auch, api)
    s = sid(auch)
    # The home position is read at collection time and sent; only a digest is stored.
    assert api.requests == [{"lat": HOME[0], "lon": HOME[1], "profil": "particulier"}]
    assert state(hass, "sensor", f"{s}:AEP:abreuver").state == "allowed"
    assert "43.648" not in str(dict(auch.subentries[s].data))

    # synthetic: the home moves; nothing more is sent to VigiEau.
    hass.config.latitude, hass.config.longitude = MOVED_HOME
    frozen.tick(SIX_HOURS)
    await refresh(hass, auch)
    assert len(api.requests) == 1
    abreuver = state(hass, "sensor", f"{s}:AEP:abreuver")
    assert abreuver.state == "unknown" and abreuver.attributes["reason"] == "home_changed"
    found = issue(hass, "home_changed", auch, s)
    assert found is not None and found.is_persistent and not found.is_fixable

    # Still blocked after a reload: the stored digest no longer matches.
    with patch(f"{FLOW}.create_vigieau_client", return_value=VigiEauClient(api)), \
            patch(POLLING, side_effect=wall_clock_polling):
        assert await hass.config_entries.async_reload(auch.entry_id)
        await hass.async_block_till_done()
        assert len(api.requests) == 1
        assert state(hass, "sensor", f"{s}:AEP:abreuver").attributes["reason"] == "home_changed"

        # Reconfiguring the profile checks the commune again and clears the repair.
        with patch(f"{FLOW}.commune_centres_at", AsyncMock(return_value=[AUCH_PLACE])):
            result = await hass.config_entries.subentries.async_init(
                (auch.entry_id, "restrictions"),
                context={"source": config_entries.SOURCE_RECONFIGURE, "subentry_id": s})
            result = await hass.config_entries.subentries.async_configure(
                result["flow_id"], {"water_types": ["aep"]})
            assert result["step_id"] == "restrictions_point"
            result = await hass.config_entries.subentries.async_configure(
                result["flow_id"], {"point_source": "home"})
            result = await hass.config_entries.subentries.async_configure(
                result["flow_id"], {"themes": ["Abreuver"]})
        assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
        await hass.async_block_till_done()
    assert issue(hass, "home_changed", auch, s) is None
    assert api.requests[-1] == {"lat": MOVED_HOME[0], "lon": MOVED_HOME[1], "profil": "particulier"}
    abreuver = state(hass, "sensor", f"{s}:AEP:abreuver")
    assert abreuver.state == "allowed", (abreuver.attributes.get("reason"), len(api.requests))
    diagnostics = await async_get_config_entry_diagnostics(hass, auch)
    for private in ("43.648", "0.585", "43.651", "0.590", AUCH):
        assert private not in caplog.text
        assert private not in str(diagnostics)


async def test_two_profiles_fail_independently(hass, frozen):
    def by_profile(params):
        # synthetic: the capture is reused; the "exploitation" request fails.
        if params["profil"] == "exploitation":
            return ApiUnavailable("down")
        return "zones_v2_rennes_particulier_full.json"

    api = FakeVigiEau({RENNES: by_profile})
    rennes = place(RENNES, "Rennes", profile(), profile("exploitation", themes=("Irriguer",)))
    await setup(hass, rennes, api)
    assert state(hass, "sensor", f"{sid(rennes)}:AEP:arroser").state == "conditional"
    other = sid(rennes, "exploitation")
    irriguer = state(hass, "sensor", f"{other}:AEP:irriguer")
    assert irriguer.state == "unknown" and irriguer.attributes["reason"] == "collection_failed"
    assert state(hass, "binary_sensor", f"{other}:collection:source_unavailable").state == "on"
    assert state(hass, "binary_sensor", f"{sid(rennes)}:collection:source_unavailable").state == "off"
    assert sorted(r["profil"] for r in api.requests) == ["exploitation", "particulier"]


async def test_subentry_changes_reload_and_remove_entities(hass, frozen):
    api = FakeVigiEau({RENNES: "zones_v2_rennes_particulier_full.json"})
    rennes = place(RENNES, "Rennes", profile(themes=("Arroser", "Nettoyer")))
    registry = er.async_get(hass)
    with patch(f"{FLOW}.create_vigieau_client", return_value=VigiEauClient(api)), \
            patch(POLLING, side_effect=wall_clock_polling):
        rennes.add_to_hass(hass)
        assert await hass.config_entries.async_setup(rennes.entry_id)
        await hass.async_block_till_done()
        s = sid(rennes)
        nettoyer = entity(hass, "sensor", f"{s}:AEP:nettoyer")

        # A theme removed by reconfiguration: its entity leaves the registry.
        subentry = rennes.subentries[s]
        hass.config_entries.async_update_subentry(
            rennes, subentry, data={**subentry.data, "themes": ["Arroser"]})
        await hass.async_block_till_done()
        assert registry.async_get(nettoyer) is None
        assert state(hass, "sensor", f"{s}:AEP:arroser").state == "conditional"

        # A profile added: reload, its own device and entities.
        added = ConfigSubentry(
            data={"profile": "entreprise", "water_types": ["SOU"], "themes": ["Nettoyer"],
                  "point_source": "commune"},
            subentry_type="restrictions", title="Restrictions · entreprise", unique_id="entreprise")
        hass.config_entries.async_add_subentry(rennes, added)
        await hass.async_block_till_done()
        assert state(hass, "sensor", f"{added.subentry_id}:SOU:nettoyer").state == "conditional"

        # A profile removed: its entities and device go, the other profile stays.
        hass.config_entries.async_remove_subentry(rennes, added.subentry_id)
        await hass.async_block_till_done()
    assert registry.async_get_entity_id("sensor", DOMAIN, f"{added.subentry_id}:SOU:nettoyer") is None
    assert dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, f"restrictions:{added.subentry_id}"), rennes.entry_id) is None
    assert state(hass, "sensor", f"{s}:AEP:arroser").state == "conditional"
    profiles = sorted(r["profil"] for r in api.requests)
    assert profiles.count("entreprise") == 1
    # The unchanged profile kept its cached answer through the reloads; only
    # its own reconfiguration asked VigiEau again.
    assert profiles.count("particulier") == 2


async def test_home_moved_while_stopped_or_never_checked_is_blocked(hass, frozen):
    # synthetic: checked at HOME, Home Assistant starts again at MOVED_HOME;
    # the second profile has no stored digest at all.
    hass.config.latitude, hass.config.longitude = MOVED_HOME
    api = FakeVigiEau({}, "zones_v2_auch_centre_point_full.json")
    auch = place(AUCH, "Auch",
                 profile(themes=("Abreuver",), point_source="home", home_fingerprint=home_fingerprint(*HOME)),
                 profile("exploitation", themes=("Abreuver",), point_source="home"))
    await setup(hass, auch, api)
    assert api.requests == []
    for name in ("particulier", "exploitation"):
        s = sid(auch, name)
        abreuver = state(hass, "sensor", f"{s}:AEP:abreuver")
        assert abreuver.state == "unknown" and abreuver.attributes["reason"] == "home_changed"
        assert issue(hass, "home_changed", auch, s) is not None

    # synthetic: back at the checked position, the first profile collects again.
    hass.config.latitude, hass.config.longitude = HOME
    await refresh(hass, auch)
    assert [r["profil"] for r in api.requests] == ["particulier"]
    assert issue(hass, "home_changed", auch, sid(auch)) is None
    assert issue(hass, "home_changed", auch, sid(auch, "exploitation")) is not None


async def test_unexpected_error_never_keeps_an_authorisation(hass, frozen, caplog):
    caplog.set_level(logging.DEBUG)
    api = FakeVigiEau({TOURS: "zones_v2_tours_confirmed_none.json"})
    tours = place(TOURS, "Tours", profile())
    await setup(hass, tours, api)
    s = sid(tours)
    assert state(hass, "sensor", f"{s}:AEP:arroser").state == "allowed"

    # synthetic: an error outside the API error family, its text holding the code.
    api.by_commune[TOURS] = RuntimeError(f"boom {TOURS}")
    frozen.tick(SIX_HOURS)
    await refresh(hass, tours)
    arroser = state(hass, "sensor", f"{s}:AEP:arroser")
    assert arroser.state == "unknown" and arroser.attributes["reason"] == "collection_failed"
    assert state(hass, "binary_sensor", f"{s}:collection:source_unavailable").state == "on"
    assert "boom" not in caplog.text and TOURS not in caplog.text


async def test_source_unavailable_answer_keeps_the_known_restriction_until_stale(hass, frozen):
    api = FakeVigiEau({RENNES: "zones_v2_rennes_particulier_full.json"})
    rennes = place(RENNES, "Rennes", profile())
    await setup(hass, rennes, api)
    s = sid(rennes)
    assert state(hass, "sensor", f"{s}:AEP:arroser").state == "conditional"

    # synthetic: a 200 whose availability says "unavailable" (capture reused).
    api.by_commune[RENNES] = "zones_v2_unknown_commune.json"
    frozen.tick(SIX_HOURS)
    await refresh(hass, rennes)
    assert state(hass, "sensor", f"{s}:AEP:arroser").state == "conditional"
    assert state(hass, "sensor", f"{s}:zone_level:AEP").state == "alerte_renforcee"
    assert state(hass, "binary_sensor", f"{s}:collection:source_unavailable").state == "on"
    assert state(hass, "sensor", f"{s}:collection:last_success").state == FROZEN

    frozen.tick(timedelta(hours=18))
    await refresh(hass, rennes)
    arroser = state(hass, "sensor", f"{s}:AEP:arroser")
    assert arroser.state == "unknown" and arroser.attributes["reason"] == "stale"
    assert state(hass, "binary_sensor", f"{s}:collection:stale_data").state == "on"


async def test_damaged_profile_does_not_block_the_others(hass, frozen):
    api = FakeVigiEau({RENNES: "zones_v2_rennes_particulier_full.json"})
    # synthetic: stored data the flow would never write.
    damaged = ConfigSubentryData(
        subentry_type="restrictions", title="Restrictions · exploitation", unique_id="exploitation",
        data={"profile": "exploitation", "themes": None, "point_source": "commune"})
    rennes = place(RENNES, "Rennes", profile(), damaged)
    await setup(hass, rennes, api)
    assert rennes.state is ConfigEntryState.LOADED
    assert state(hass, "sensor", f"{sid(rennes)}:AEP:arroser").state == "conditional"
    assert [r["profil"] for r in api.requests] == ["particulier"]
    diagnostics = await async_get_config_entry_diagnostics(hass, rennes)
    (broken,) = [p for p in diagnostics["profiles"] if p["profile"] == "exploitation"]
    assert broken["collection"]["collection_status"] == "invalid_configuration"
    assert broken["collection"]["theme_entity_count"] == 0


async def test_unload_keeps_answers_and_last_removal_releases_the_collector(hass, frozen):
    api = FakeVigiEau({RENNES: "zones_v2_rennes_particulier_full.json",
                       TOURS: "zones_v2_tours_confirmed_none.json"})
    rennes, tours = place(RENNES, "Rennes", profile()), place(TOURS, "Tours", profile())
    await setup(hass, rennes, api)
    await setup(hass, tours, api)
    runtime = hass.data[RUNTIME_KEY]
    assert await hass.config_entries.async_unload(rennes.entry_id)
    assert await hass.config_entries.async_unload(tours.entry_id)
    # Nothing loaded, the answers stay cached: loading again asks nothing.
    assert hass.data[RUNTIME_KEY] is runtime
    sent = len(api.requests)
    assert await hass.config_entries.async_setup(rennes.entry_id)
    await hass.async_block_till_done()
    assert len(api.requests) == sent
    assert state(hass, "sensor", f"{sid(rennes)}:AEP:arroser").state == "conditional"
    # Removing a place drops its repairs; the history is left to the Recorder purge.
    issue_id = f"restrictions_ambiguous_{rennes.entry_id}_{sid(rennes)}"
    ir.async_create_issue(hass, DOMAIN, issue_id, is_fixable=False, severity=ir.IssueSeverity.WARNING,
                          translation_key="restrictions_ambiguous",
                          translation_placeholders={"place": "Rennes (35)", "profile": "particulier"})
    await hass.config_entries.async_remove(rennes.entry_id)
    await hass.async_block_till_done()
    assert ir.async_get(hass).async_get_issue(DOMAIN, issue_id) is None
    assert hass.data[RUNTIME_KEY] is runtime  # Tours is still configured
    await hass.config_entries.async_remove(tours.entry_id)
    await hass.async_block_till_done()
    assert RUNTIME_KEY not in hass.data


@pytest.mark.registry_defaults
async def test_collection_diagnostics_are_disabled_for_new_entities_only(hass, frozen):
    """#246 lot B: new diagnostics start disabled; an existing one stays enabled."""
    api = FakeVigiEau({RENNES: "zones_v2_rennes_particulier_full.json"})
    rennes = place(RENNES, "Rennes", profile(themes=("Arroser",)))
    rennes.add_to_hass(hass)
    s = sid(rennes)
    registry = er.async_get(hass)
    # Registered before 0.6.1 (the maintainer's production entry): the default never applies again.
    kept = registry.async_get_or_create(
        "binary_sensor", DOMAIN, f"{s}:collection:source_unavailable",
        config_entry=rennes, config_subentry_id=s)
    with patch(f"{FLOW}.create_vigieau_client", return_value=VigiEauClient(api)), \
            patch(POLLING, side_effect=wall_clock_polling):
        assert await hass.config_entries.async_setup(rennes.entry_id)
        await hass.async_block_till_done()

    after = registry.async_get(kept.entity_id)
    assert after.id == kept.id and after.disabled_by is None
    assert hass.states.get(kept.entity_id).state == "off"
    for platform, key in (("binary_sensor", "stale_data"), ("sensor", "last_success")):
        new = registry.async_get(entity(hass, platform, f"{s}:collection:{key}"))
        assert new.disabled_by is er.RegistryEntryDisabler.INTEGRATION, key
        assert hass.states.get(new.entity_id) is None
    # The restriction entities themselves stay enabled.
    for unique_id in (f"{s}:AEP:arroser", f"{s}:zone_level:AEP"):
        assert registry.async_get(entity(hass, "sensor", unique_id)).disabled_by is None
        assert state(hass, "sensor", unique_id) is not None


@pytest.mark.registry_defaults
async def test_unchecking_types_and_themes_removes_the_listed_entities(hass, frozen):
    """The maintainer's production list (#246 lot B): 3 types x 14 themes down to tap water and 3 themes."""
    from custom_components.hydrofrance.restrictions_profile import (
        DEFAULT_THEMES,
        THEME_CATALOGUE,
    )

    api = FakeVigiEau({RENNES: "zones_v2_rennes_particulier_full.json"})
    rennes = place(RENNES, "Rennes", profile(water_types=("AEP", "SUP", "SOU"), themes=THEME_CATALOGUE))
    registry = er.async_get(hass)
    with patch(f"{FLOW}.create_vigieau_client", return_value=VigiEauClient(api)), \
            patch(POLLING, side_effect=wall_clock_polling):
        rennes.add_to_hass(hass)
        assert await hass.config_entries.async_setup(rennes.entry_id)
        await hass.async_block_till_done()
        s = sid(rennes)
        entries = {e.unique_id: e for e in er.async_entries_for_config_entry(registry, rennes.entry_id)}
        before = set(entries)
        assert len(before) == 14 * 3 + 3 + 3  # themes x types, levels, diagnostics: 48 as in the maintainer's production entry

        subentry = rennes.subentries[s]
        hass.config_entries.async_update_subentry(
            rennes, subentry, data={**subentry.data, "water_types": ["AEP"], "themes": list(DEFAULT_THEMES)})
        await hass.async_block_till_done()
    after = {e.unique_id for e in er.async_entries_for_config_entry(registry, rennes.entry_id)}
    assert after == {
        f"{s}:AEP:arroser", f"{s}:AEP:nettoyer", f"{s}:AEP:remplir_ou_vidanger", f"{s}:zone_level:AEP",
        f"{s}:collection:source_unavailable", f"{s}:collection:stale_data", f"{s}:collection:last_success",
    }
    assert len(before - after) == 41
    # Same registry entries and enabled state: nothing was removed then recreated.
    for kept in er.async_entries_for_config_entry(registry, rennes.entry_id):
        assert (kept.id, kept.disabled_by) == (entries[kept.unique_id].id, entries[kept.unique_id].disabled_by)
