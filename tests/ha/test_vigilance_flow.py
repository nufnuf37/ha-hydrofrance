"""Native Home Assistant coverage of the flood-vigilance sections (#58).

Sandre answers are the real captures of tests/fixtures/sandre_vic (17
December 2026, 10 km boxes around the public centres of Tours and Aurillac),
served through the real adapter. The Vigicrues reference list starts from
the real excerpt tests/fixtures/vigicrues/troncons_list_excerpt.json (AD1,
GU1, LC195); the rows added here for LC185, LC285 and LC295 carry the names
read from the real reference list on 18 December 2026 (#59); every failure
and every damaged subentry is marked "synthetic".
"""
import json
import logging
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant import config_entries
from homeassistant.config_entries import ConfigEntryState, ConfigSubentryData
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.geo import CommuneCentre
from custom_components.hydrofrance.api.http import ApiResponseError, ApiUnavailable
from custom_components.hydrofrance.api.sandre_vic import WFS_URL, SandreVicClient
from custom_components.hydrofrance.api.vigicrues import TRONCONS_URL, VigicruesClient
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.diagnostics import async_get_config_entry_diagnostics

FIXTURES = Path(__file__).parents[1] / "fixtures"
FLOW = "custom_components.hydrofrance.vigilance_flow"
LOCATION = "custom_components.hydrofrance.location_flow"
# Public API Géo centres (17 December 2026).
TOURS = CommuneCentre("37261", "Tours", "37", 47.3943, 0.6949)
AURILLAC = CommuneCentre("15014", "Aurillac", "15", 44.9281, 2.4416)


def response(path):
    return json.loads((FIXTURES / path).read_text(encoding="utf-8"))["response"]


def referential(*extra):
    payload = response("vigicrues/troncons_list_excerpt.json")
    rows = list(payload["ListEntVigiCru"])
    # Loire and Cher sections near Tours: rows cut from the reference list, names
    # confirmed against the real TronEntVigiCru.json on 18 December 2026.
    for code, name in (("LC185", "Loire blaisoise"), ("LC285", "Cher dans le Val de Cher"),
                       ("LC295", "Cher tourangeau"), *extra):
        rows.append({"CdEntVigiCru": code, "TypEntVigiCru": "8", "LbEntVigiCru": name})
    return {**payload, "ListEntVigiCru": rows}


class FakeHttp:
    """Serve one answer per URL; record every request."""

    def __init__(self, answers):
        self.answers, self.requests = answers, []

    async def get(self, url, params=None):
        self.requests.append((url, dict(params or {})))
        answer = self.answers[url]
        if isinstance(answer, Exception):
            raise answer
        return answer


class Sources:
    def __init__(self, *, vigicrues=None, sandre="sandre_vic/troncons_tours_bbox.json", centre=TOURS):
        self.vigicrues = FakeHttp({TRONCONS_URL: referential() if vigicrues is None else vigicrues})
        self.sandre = FakeHttp({WFS_URL: response(sandre) if isinstance(sandre, str) else sandre})
        self.centre = centre

    def __enter__(self):
        self._patches = [
            patch(f"{FLOW}.create_vigicrues_client", return_value=VigicruesClient(self.vigicrues)),
            patch(f"{FLOW}.create_sandre_client", return_value=SandreVicClient(self.sandre)),
            patch(f"{FLOW}.commune_by_code", AsyncMock(return_value=self.centre)),
            patch(f"{LOCATION}.search_communes", AsyncMock(return_value=[self.centre])),
        ]
        for item in self._patches:
            item.start()
        return self

    def __exit__(self, *args):
        for item in self._patches:
            item.stop()


@pytest.fixture
def no_collection():
    with patch("custom_components.hydrofrance.restrictions_ha.setup_location_entry",
               AsyncMock(return_value=True)), \
         patch("custom_components.hydrofrance.restrictions_ha.unload_location_entry",
               AsyncMock(return_value=True)):
        yield


async def _to_sections(hass, code="37261"):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "location"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "location_commune"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"query": "x"})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"commune_code": code})
    assert result["type"] is FlowResultType.MENU and result["step_id"] == "location_module"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "vigilance_sections"})
    assert result["step_id"] == "vigilance_sections"
    return result


def _options(result):
    field = result["data_schema"].schema.get("sections")
    return None if field is None else [(o["value"], o["label"]) for o in field.config["options"]]


def _default(result, key):
    for marker in result["data_schema"].schema:
        if marker.schema == key:
            return marker.default()
    raise KeyError(key)


def location_entry(subentries=(), code="37261", name="Tours"):
    return MockConfigEntry(
        domain=DOMAIN, unique_id=f"location:{code}", title=f"{name} ({code[:2]})",
        data={"entry_type": "location", "insee": code, "name": name, "department": code[:2]},
        subentries_data=list(subentries),
    )


def vigilance_subentry(*sections):
    return ConfigSubentryData(
        subentry_type="vigilance", title="Vigilance crues", unique_id="vigilance",
        data={"sections": [dict(zip(("code", "name", "origin"), row, strict=True)) for row in sections]},
    )


def restrictions_subentry():
    return ConfigSubentryData(
        subentry_type="restrictions", title="Restrictions · particulier", unique_id="particulier",
        data={"profile": "particulier", "water_types": ["AEP"], "themes": ["Arroser"], "point_source": "commune"},
    )


async def test_place_with_vigilance_only_offers_several_sections(hass, no_collection, caplog):
    caplog.set_level(logging.DEBUG, logger="custom_components.hydrofrance")
    with Sources() as sources:
        result = await _to_sections(hass)
        assert result["errors"] == {}
        # Nearest first, distance to the official trace; nothing selected.
        assert _options(result) == [
            ("LC195", "LC195 · Loire tourangelle · 0.5 km"), ("LC295", "LC295 · Cher tourangeau · 2.4 km"),
            ("LC285", "LC285 · Cher dans le Val de Cher · 7.5 km"), ("LC185", "LC185 · Loire blaisoise · 8.3 km"),
        ]
        assert _default(result, "sections") == []
        assert result["description_placeholders"] == {"radius": "10", "count": "4", "max": "10"}
        # A doubled selection is counted once.
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"sections": ["LC295", "LC195", "LC295"], "manual_codes": " ad1, lc195 "})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    entry = result["result"]
    assert entry.unique_id == "location:37261" and entry.title == "Tours (37)"
    assert dict(entry.data) == {"entry_type": "location", "insee": "37261", "name": "Tours", "department": "37"}
    (subentry,) = entry.subentries.values()
    assert (subentry.subentry_type, subentry.unique_id, subentry.title) == ("vigilance", "vigilance", "Vigilance crues")
    # Code, name and origin only: no distance, centre or commune code.
    assert dict(subentry.data) == {"sections": [
        {"code": "LC295", "name": "Cher tourangeau", "origin": "proposed"},
        {"code": "LC195", "name": "Loire tourangelle", "origin": "proposed"},
        {"code": "AD1", "name": "Adour amont - Echez", "origin": "manual"},
    ]}
    # Only the public centre box reaches the Sandre; Vigicrues gets no location.
    ((url, params),) = sources.sandre.requests
    assert url == WFS_URL and params["BBOX"].startswith("47.30436,0.56205,47.48424,0.82775")
    assert sources.vigicrues.requests == [(TRONCONS_URL, {})]
    logs = "\n".join(r.getMessage() for r in caplog.records if r.name.startswith("custom_components.hydrofrance"))
    assert "Section search: 4 candidates" in logs
    for secret in ("LC195", "LC295", "AD1", "37261", "47.39", "0.69", "47.30436", "0.56205", "47.48424", "0.82775"):
        assert secret not in logs


async def test_manual_codes_are_checked(hass, no_collection):
    with Sources():
        result = await _to_sections(hass)
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["errors"] == {"base": "no_section"}
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"manual_codes": "LC-195"})
        assert result["errors"] == {"manual_codes": "invalid_section_code"}
        assert _default(result, "manual_codes") == "LC-195"  # kept for correction
        # Known shape but not in the reference list (the live "ZZ9" probe of #57).
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"manual_codes": "ZZ9"})
        assert result["errors"] == {"manual_codes": "unknown_section"}
        assert _default(result, "manual_codes") == "ZZ9"
        # GU1 is in the reference list but missing from the bulletin: #59 shows it unknown.
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"manual_codes": "gu1"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (subentry,) = result["result"].subentries.values()
    assert subentry.data["sections"] == [{"code": "GU1", "name": "Lawa amont", "origin": "manual"}]


async def test_out_of_coverage_leaves_manual_entry(hass, no_collection):
    with Sources(sandre="sandre_vic/troncons_aurillac_bbox.json", centre=AURILLAC):
        result = await _to_sections(hass, "15014")
        assert result["errors"] == {"base": "no_section_nearby"}
        assert _options(result) is None
        assert result["description_placeholders"]["count"] == "0"
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"manual_codes": "LC195"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    (subentry,) = result["result"].subentries.values()
    assert subentry.data["sections"] == [{"code": "LC195", "name": "Loire tourangelle", "origin": "manual"}]


async def test_vigicrues_down_saves_nothing_then_recovers(hass, no_collection):
    # Live 17 Dec 2026 18:59 UTC: every service route answered 302 (maintenance).
    down = ApiResponseError("Unexpected HTTP status 302", status=302)
    with Sources(vigicrues=down) as sources:
        result = await _to_sections(hass)
        assert result["errors"] == {"base": "vigicrues_unavailable"}
        assert _options(result) is None
        assert sources.sandre.requests == []
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"manual_codes": "LC195"})
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": "vigicrues_unavailable"}
        assert hass.config_entries.async_entries(DOMAIN) == []
        sources.vigicrues.answers[TRONCONS_URL] = referential()
        # Back: the candidates are shown before anything is accepted.
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"manual_codes": "LC195"})
        assert result["type"] is FlowResultType.FORM and result["errors"] == {}
        assert len(_options(result)) == 4
        assert _default(result, "manual_codes") == "LC195"
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"sections": ["LC195"], "manual_codes": ""})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_empty_reference_list_counts_as_down(hass, no_collection):
    # synthetic: an empty list would make every section look unknown.
    with Sources(vigicrues={"ListEntVigiCru": []}) as sources:
        result = await _to_sections(hass)
        assert result["errors"] == {"base": "vigicrues_unavailable"}
        assert sources.sandre.requests == []
        sources.vigicrues.answers[TRONCONS_URL] = referential()
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
        assert result["errors"] == {} and len(_options(result)) == 4
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_sandre_down_leaves_manual_entry(hass, no_collection):
    with Sources(sandre=ApiUnavailable("down")):  # synthetic
        result = await _to_sections(hass)
        assert result["errors"] == {"base": "section_search_unavailable"}
        assert _options(result) is None
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"manual_codes": "LC195"})
    assert result["type"] is FlowResultType.CREATE_ENTRY


async def test_unknown_public_centre_leaves_manual_entry(hass, no_collection):
    # synthetic: API Géo no longer knows the code of an existing place.
    entry = location_entry([restrictions_subentry()])
    entry.add_to_hass(hass)
    with Sources(centre=None) as sources:
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "vigilance"), context={"source": config_entries.SOURCE_USER})
        assert result["errors"] == {"base": "section_search_unavailable"}
        assert sources.sandre.requests == []
        result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"manual_codes": "LC195"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {"sections": [{"code": "LC195", "name": "Loire tourangelle", "origin": "manual"}]}


async def test_too_many_sections(hass, no_collection):
    extra = [(f"ZX{i}", f"Synthetic {i}") for i in range(10)]  # synthetic
    with Sources(vigicrues=referential(*extra)):
        result = await _to_sections(hass)
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"manual_codes": ",".join(code for code, _ in extra), "sections": ["LC195"]})
        assert result["errors"] == {"base": "too_many_sections"}
    assert hass.config_entries.async_entries(DOMAIN) == []


async def test_add_to_place_with_restrictions_and_refuse_duplicate(hass, no_collection):
    entry = location_entry([restrictions_subentry()])
    entry.add_to_hass(hass)
    with Sources():
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "vigilance"), context={"source": config_entries.SOURCE_USER})
        assert result["step_id"] == "vigilance_sections" and len(_options(result)) == 4
        result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"sections": ["LC195"]})
        assert result["type"] is FlowResultType.CREATE_ENTRY
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "vigilance"), context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "vigilance_already_configured"
    kinds = sorted(sub.subentry_type for sub in entry.subentries.values())
    assert kinds == ["restrictions", "vigilance"]


async def test_reconfigure_keeps_identity(hass, no_collection):
    entry = location_entry([vigilance_subentry(("LC195", "Loire tourangelle", "proposed"),
                                               ("AD1", "Adour amont - Echez", "manual"))])
    entry.add_to_hass(hass)
    (subentry_id,) = entry.subentries
    context = {"source": config_entries.SOURCE_RECONFIGURE, "subentry_id": subentry_id}
    with Sources(), patch.object(hass.config_entries, "async_schedule_reload") as reload:
        result = await hass.config_entries.subentries.async_init((entry.entry_id, "vigilance"), context=context)
        # The current choice stays selected, even a section that is not nearby.
        assert _default(result, "sections") == ["LC195", "AD1"]
        assert ("AD1", "AD1 · Adour amont - Echez") in _options(result)
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"sections": ["LC195", "AD1"]})
        assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
        # Unchanged data fires no update listener: the place is reloaded explicitly.
        reload.assert_called_once_with(entry.entry_id)
        result = await hass.config_entries.subentries.async_init((entry.entry_id, "vigilance"), context=context)
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"sections": ["LC295"]})
    assert result["reason"] == "reconfigure_successful"
    subentry = entry.subentries[subentry_id]
    assert subentry.unique_id == "vigilance"
    assert dict(subentry.data) == {"sections": [{"code": "LC295", "name": "Cher tourangeau", "origin": "proposed"}]}


async def test_reconfigure_keeps_manual_origin_of_a_nearby_section(hass, no_collection):
    # Typed by hand while the Sandre was down; nearby once it is back.
    entry = location_entry([vigilance_subentry(("LC195", "Loire tourangelle", "manual"))])
    entry.add_to_hass(hass)
    (subentry_id,) = entry.subentries
    with Sources(), patch.object(hass.config_entries, "async_schedule_reload") as reload:
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "vigilance"),
            context={"source": config_entries.SOURCE_RECONFIGURE, "subentry_id": subentry_id})
        result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"sections": ["LC195"]})
    assert result["reason"] == "reconfigure_successful"
    assert entry.subentries[subentry_id].data["sections"][0]["origin"] == "manual"
    reload.assert_called_once_with(entry.entry_id)


async def test_reconfigure_refuses_a_section_gone_from_the_reference_list(hass, no_collection):
    # synthetic: OLD1 was followed and no longer exists.
    entry = location_entry([vigilance_subentry(("OLD1", "Ancien tronçon", "manual"))])
    entry.add_to_hass(hass)
    (subentry_id,) = entry.subentries
    with Sources():
        result = await hass.config_entries.subentries.async_init(
            (entry.entry_id, "vigilance"),
            context={"source": config_entries.SOURCE_RECONFIGURE, "subentry_id": subentry_id})
        result = await hass.config_entries.subentries.async_configure(result["flow_id"], {"sections": ["OLD1"]})
        assert result["errors"] == {"sections": "unknown_section"}
        result = await hass.config_entries.subentries.async_configure(
            result["flow_id"], {"sections": [], "manual_codes": "LC195"})
    assert result["reason"] == "reconfigure_successful"
    assert [s["code"] for s in entry.subentries[subentry_id].data["sections"]] == ["LC195"]


async def test_place_with_vigilance_only_loads_its_vigilance_entities(hass):
    entry = location_entry([vigilance_subentry(("LC195", "Loire tourangelle", "proposed"))])
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    # Since #59: one section entity, the highest level and three diagnostics.
    entities = er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
    sid = next(iter(entry.subentries))
    assert {e.unique_id for e in entities} == {
        f"{sid}:section:LC195", f"{sid}:highest_level", f"{sid}:collection:last_success",
        f"{sid}:collection:source_unavailable", f"{sid}:collection:stale_data"}
    # No collection in this test: never green.
    section = next(e for e in entities if e.unique_id == f"{sid}:section:LC195")
    assert hass.states.get(section.entity_id).state != "green"
    diagnostics = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostics["profiles"] == []
    assert diagnostics["vigilance"]["section_count"] == 1
    assert "LC195" not in str(diagnostics)
    assert await hass.config_entries.async_unload(entry.entry_id)
