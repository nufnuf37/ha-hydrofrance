"""Native Home Assistant coverage for distribution-network configuration."""

from datetime import date
from unittest.mock import AsyncMock, patch

import pytest
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType, InvalidData
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.hydrofrance.api.http import ApiResponseError, ApiUnavailable
from custom_components.hydrofrance.api.piezometry import station_reference
from custom_components.hydrofrance.api.udi import UDI_URL, NetworkLink
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.data_sources import (
    AQUIFER_ATTRIBUTION,
    DIS_ATTRIBUTION,
    DOCUMENTED_RESOURCE_ATTRIBUTION,
)
from custom_components.hydrofrance.diagnostics import async_get_config_entry_diagnostics
from custom_components.hydrofrance.sise_upstream import PLV_URL, UpstreamObservation
from custom_components.hydrofrance.udi_flow import _create_piezometry_client

PIEZOMETRY = "custom_components.hydrofrance.udi_flow._create_piezometry_client"
# Public Hub'Eau /niveaux_nappes/stations?bss_id=…&size=2 responses read on 17 December 2026
# (count 1, no next page); only the identity and BDLISA fields are kept.
REAL_STATIONS = {
    row["bss_id"]: station_reference(row) for row in (
        {"bss_id": "BSS001HMAP", "code_bss": "04862X0003/FAEP", "codes_bdlisa": ["123AE05"]},
        {"bss_id": "BSS000HYEN", "code_bss": "01194X0149/FEA7", "codes_bdlisa": ["139AC02"]},
        {"bss_id": "BSS999TEST", "code_bss": "BSS999TEST/X",
         "codes_bdlisa": ["121AB01", "121AB06", "121AB08", "121AB30"]},
    )
}


async def _start(hass, manual=False):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER},
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"next_step_id": "udi"},
    )
    assert result["step_id"] == "udi"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"commune_code": "75056", "edition_year": 2025, "manual": manual},
    )


async def test_explicit_multiple_networks_and_reconfiguration(hass):
    links = (
        NetworkLink("75056", "PARIS", "075000221", "CENTRE", date(2010, 9, 2), 2025),
        NetworkLink("75056", "PARIS", "075000222", "NORD OUEST", None, 2025),
    )
    with patch("custom_components.hydrofrance.udi_flow.discover_networks", return_value=links):
        result = await _start(hass)
        assert result["step_id"] == "udi_selection"
        rejected = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"networks": []},
        )
        assert rejected["type"] is FlowResultType.FORM
        assert hass.config_entries.async_entries(DOMAIN) == []
        created = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"networks": ["075000221", "075000222"]},
        )
        assert created["type"] is FlowResultType.CREATE_ENTRY
        await hass.async_block_till_done()
        entry = created["result"]
        registry = er.async_get(hass)
        first = registry.async_get_entity_id("sensor", DOMAIN, "udi:75056:075000221")
        second = registry.async_get_entity_id("sensor", DOMAIN, "udi:75056:075000222")
        assert first and second
        assert hass.states.get(first).attributes["source"] == UDI_URL
        assert hass.states.get(first).attributes["attribution"] == DIS_ATTRIBUTION

        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"edition_year": 2025, "manual": False},
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"networks": ["075000221"]},
        )
        assert result["type"] is FlowResultType.ABORT
        assert result["reason"] == "reconfigure_successful"
        await hass.async_block_till_done()
        assert registry.async_get_entity_id("sensor", DOMAIN, "udi:75056:075000221") == first
        assert registry.async_get_entity_id("sensor", DOMAIN, "udi:75056:075000222") == second
        assert hass.states.get(first).state == "075000221"


async def test_manual_network_is_a_user_declaration(hass):
    result = await _start(hass, manual=True)
    assert result["step_id"] == "udi_manual"
    rejected = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"network_codes": "123"},
    )
    assert rejected["errors"] == {"network_codes": "udi_invalid_network_codes"}
    created = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"network_codes": "075000221, 075000221, 075000222"},
    )
    assert created["type"] is FlowResultType.CREATE_ENTRY
    assert list(created["data"]["networks"]) == ["075000221", "075000222"]
    assert created["data"]["networks"]["075000221"]["source"] is None


async def test_upstream_options_show_dated_source_without_saving(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={
        "entry_type": "distribution_networks", "commune_code": "02421",
        "edition_year": 2026,
        "networks": {"002001261": {"name": "VESLE", "starts": [], "source": UDI_URL}},
    })
    entry.add_to_hass(hass)
    day = date(2026, 3, 13)
    observation = UpstreamObservation("002001261", "002001260", "sample", day, 100)
    with patch(
        "custom_components.hydrofrance.udi_flow.read_upstream_observations",
        side_effect=[ApiUnavailable("Temporary outage"), (observation,), ()],
    ) as read:
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "upstream_lookup"},
        )
        assert result["step_id"] == "upstream_lookup"
        flow_id = result["flow_id"]
        request = {"network": "002001261", "sample_date": "2026-03-13"}
        failed = await hass.config_entries.options.async_configure(flow_id, request)
        assert failed["errors"] == {"base": "upstream_unavailable"}
        found = await hass.config_entries.options.async_configure(flow_id, request)
        assert found["step_id"] == "upstream_result"
        assert found["description_placeholders"] == {
            "network": "002001261", "sample_date": "2026-03-13",
            "source": PLV_URL, "observations": "- `002001260` · 100",
        }
        closed = await hass.config_entries.options.async_configure(flow_id, {})
        assert closed["type"] is FlowResultType.ABORT
        assert entry.options == {}
        result = await hass.config_entries.options.async_init(entry.entry_id)
        result = await hass.config_entries.options.async_configure(
            result["flow_id"], {"next_step_id": "upstream_lookup"},
        )
        empty = await hass.config_entries.options.async_configure(result["flow_id"], request)
        assert empty["step_id"] == "upstream_empty"
        assert read.await_count == 3


async def _start_resources(hass, code, commune):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER},
    )
    flow_id = result["flow_id"]
    await hass.config_entries.flow.async_configure(flow_id, {"next_step_id": "udi"})
    await hass.config_entries.flow.async_configure(flow_id, {
        "commune_code": commune, "edition_year": 2025, "manual": True,
        "configure_resources": True,
    })
    result = await hass.config_entries.flow.async_configure(flow_id, {"network_codes": code})
    assert result["step_id"] == "resource_kind"
    return flow_id


async def test_manual_resource_contexts(hass):
    for index, kind in enumerate(("local_aquifer", "personal_well", "watercourse", "unknown")):
        flow_id = await _start_resources(hass, "075000221", f"7505{index}")
        result = await hass.config_entries.flow.async_configure(flow_id, {"kind": kind})
        if kind == "unknown":
            assert result["data"]["resource"] == {"kind": "unknown", "status": "unknown"}
            continue
        assert result["step_id"] == "resource_manual"
        invalid = await hass.config_entries.flow.async_configure(
            flow_id, {"resource_codes": "48.1, 2.4"},
        )
        assert invalid["errors"] == {"resource_codes": "invalid_resource_codes"}
        with patch(PIEZOMETRY) as create:
            result = await hass.config_entries.flow.async_configure(
                flow_id, {"resource_codes": "ref_a, REF_B, REF_A"},
            )
        create.assert_not_called()
        assert result["data"]["resource"] == {
            "kind": kind, "status": "user_declaration", "ids": ["REF_A", "REF_B"],
        }
    await hass.async_block_till_done()


async def test_paris_documented_branch_requires_an_explicit_choice(hass):
    flow_id = await _start_resources(hass, "075000221", "75056")
    result = await hass.config_entries.flow.async_configure(flow_id, {"kind": "distributed"})
    assert result["step_id"] == "resource_lookup"
    day = date(2026, 1, 27)
    observation = UpstreamObservation("075000221", "075000211", "sample", day, 100)
    with patch(
        "custom_components.hydrofrance.udi_flow.read_upstream_observations",
        side_effect=[ApiUnavailable("Temporary outage"), (observation,)],
    ):
        query = {"network": "075000221", "sample_date": day.isoformat()}
        unavailable = await hass.config_entries.flow.async_configure(flow_id, query)
        assert unavailable["errors"] == {"base": "upstream_unavailable"}
        found = await hass.config_entries.flow.async_configure(flow_id, query)
        assert found["step_id"] == "resource_result"
        assert not hass.config_entries.async_entries(DOMAIN)
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"resources": ["voulzie_champigny"]},
        )
        assert result["data"]["resource"] == {
            "kind": "distributed", "status": "documented", "ids": ["voulzie_champigny"],
            "network": "075000221", "sample_date": "2026-01-27",
        }
    await hass.async_block_till_done()


async def test_lesges_treatment_observation_leaves_resource_unknown(hass):
    flow_id = await _start_resources(hass, "002001261", "02421")
    await hass.config_entries.flow.async_configure(flow_id, {"kind": "distributed"})
    observation = UpstreamObservation("002001261", "002001260", "sample", date(2026, 3, 13), 100)
    with patch(
        "custom_components.hydrofrance.udi_flow.read_upstream_observations",
        return_value=(observation,),
    ), patch(PIEZOMETRY) as create:
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"network": "002001261", "sample_date": "2026-03-13"},
        )
        assert result["step_id"] == "resource_lesges"
        result = await hass.config_entries.flow.async_configure(flow_id, {})
        assert result["data"]["resource"]["status"] == "unknown"
        assert result["data"]["resource"]["ids"] == []
        assert "aquifers" not in result["data"]["resource"]
    # The BDLISA lookup belongs to declared groundwater points, never to the Lesges network path.
    create.assert_not_called()
    await hass.async_block_till_done()


async def test_resource_entity_provenance_and_stable_reconfigure(hass):
    entry = MockConfigEntry(domain=DOMAIN, unique_id="udi:75056", data={
        "entry_type": "distribution_networks", "commune_code": "75056",
        "edition_year": 2026,
        "networks": {"075000221": {"name": "CENTRE", "starts": [], "source": UDI_URL}},
        "resource": {
            "kind": "distributed", "status": "documented", "ids": ["voulzie_champigny"],
            "network": "075000221", "sample_date": "2026-01-27",
        },
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    udi = registry.async_get_entity_id("sensor", DOMAIN, "udi:75056:075000221")
    resource = registry.async_get_entity_id(
        "sensor", DOMAIN, "resource:75056:075000221:voulzie_champigny",
    )
    assert registry.async_get(udi).device_id == registry.async_get(resource).device_id
    assert hass.states.get(udi).state == "075000221"
    state = hass.states.get(resource)
    assert state.state == "Voulzie · Calcaires de Champigny"
    assert state.attributes["dis_sample_date"] == "2026-01-27"
    assert state.attributes["dis_source"] == PLV_URL
    assert state.attributes["attribution"] == DOCUMENTED_RESOURCE_ATTRIBUTION
    assert state.attributes["provenance"] == "dated_document"
    assert state.attributes["confidence"] == "documented"
    assert state.attributes["active_abstractions"] == "unknown"
    assert state.attributes["aquifer_proportions"] == "unknown"

    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"edition_year": 2026, "manual": True},
    )
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"network_codes": "075000221"},
    )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert hass.states.get(udi).state == "075000221"
    assert hass.states.get(resource).state == state.state
    diagnostic = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostic["resource_status"] == "documented"
    assert diagnostic["resource_count"] == 1
    assert diagnostic["dis_sample_date"] == "2026-01-27"


async def test_declared_and_unknown_resource_states_and_diagnostics(hass):
    entry = MockConfigEntry(domain=DOMAIN, data={
        "entry_type": "distribution_networks", "commune_code": "02421",
        "edition_year": 2026,
        "networks": {"002001261": {"name": "VESLE", "starts": [], "source": UDI_URL}},
        "resource": {
            "kind": "distributed", "status": "unknown", "ids": [],
            "network": "002001261", "sample_date": "2026-03-13",
        },
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    resource = registry.async_get_entity_id(
        "sensor", DOMAIN, "resource:02421:002001261:unknown",
    )
    state = hass.states.get(resource)
    assert state.state == "unknown"
    assert state.attributes["provenance"] == "unknown"
    assert "source" not in state.attributes
    assert state.attributes["attribution"] == DIS_ATTRIBUTION

    hass.config_entries.async_update_entry(entry, data={
        **entry.data,
        "resource": {"kind": "personal_well", "status": "user_declaration", "ids": ["FIXTURE"]},
    })
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    resource = registry.async_get_entity_id(
        "sensor", DOMAIN, "resource:02421:personal_well:FIXTURE",
    )
    state = hass.states.get(resource)
    assert state.state == "FIXTURE"
    assert "attribution" not in state.attributes
    assert state.attributes["provenance"] == "user_declaration"
    assert state.attributes["confidence"] == "unknown"
    diagnostic = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostic["resource_status"] == "user_declaration"
    assert "FIXTURE" not in str(diagnostic)


def _piezometry(side_effect):
    client = AsyncMock()
    client.station_by_id.side_effect = side_effect
    return client


def _real_station(code):
    return REAL_STATIONS.get(code)


async def _declare(hass, commune, kind, codes, client):
    flow_id = await _start_resources(hass, "075000221", commune)
    await hass.config_entries.flow.async_configure(flow_id, {"kind": kind})
    with patch(PIEZOMETRY, return_value=client):
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"resource_codes": codes},
        )
    return flow_id, result


def _resource_state(hass, commune, kind, code):
    entity_id = er.async_get(hass).async_get_entity_id(
        "sensor", DOMAIN, f"resource:{commune}:{kind}:{code}",
    )
    return hass.states.get(entity_id)


async def test_piezometry_client_is_limited_to_hubeau(hass):
    assert _create_piezometry_client(hass)._http._hosts == frozenset({"hubeau.eaufrance.fr"})


async def test_bss_declaration_confirmation_accepted(hass):
    client = _piezometry(_real_station)
    flow_id, result = await _declare(hass, "37031", "personal_well", "bss001hmap", client)
    client.station_by_id.assert_awaited_once_with("BSS001HMAP")
    assert result["step_id"] == "resource_aquifers"
    assert result["description_placeholders"] == {"stations": "BSS001HMAP", "candidate_count": "1"}
    key = next(key for key in result["data_schema"].schema if key == "aquifers")
    assert isinstance(key, vol.Optional) and key.default is vol.UNDEFINED
    assert not hass.config_entries.async_entries(DOMAIN)

    result = await hass.config_entries.flow.async_configure(
        flow_id, {"aquifers": ["BSS001HMAP:123AE05"]},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["resource"] == {
        "kind": "personal_well", "status": "user_declaration", "ids": ["BSS001HMAP"],
        "aquifers": [{
            "bdlisa_code": "123AE05", "station_bss_id": "BSS001HMAP",
            "status": "user_confirmed", "checked_on": date.today().isoformat(),
        }],
    }
    await hass.async_block_till_done()
    state = _resource_state(hass, "37031", "personal_well", "BSS001HMAP")
    assert state.state == "BSS001HMAP"
    assert state.attributes["provenance"] == "user_declaration"
    assert state.attributes["aquifer_status"] == "user_confirmed"
    assert list(state.attributes["aquifer_codes"]) == ["123AE05"]
    assert state.attributes["aquifer_source_station"] == "BSS001HMAP"
    assert state.attributes["attribution"] == AQUIFER_ATTRIBUTION
    assert not {"latitude", "longitude", "x", "y"} & set(state.attributes)
    entry = hass.config_entries.async_entries(DOMAIN)[0]
    diagnostic = await async_get_config_entry_diagnostics(hass, entry)
    assert diagnostic["confirmed_aquifer_codes"] == ["123AE05"]
    assert "BSS001HMAP" not in str(diagnostic)


async def test_bss_declaration_confirmation_refused(hass):
    flow_id, result = await _declare(
        hass, "37031", "local_aquifer", "BSS001HMAP", _piezometry(_real_station),
    )
    assert result["step_id"] == "resource_aquifers"
    result = await hass.config_entries.flow.async_configure(flow_id, {})
    assert result["data"]["resource"] == {
        "kind": "local_aquifer", "status": "user_declaration", "ids": ["BSS001HMAP"],
    }
    await hass.async_block_till_done()
    state = _resource_state(hass, "37031", "local_aquifer", "BSS001HMAP")
    assert state.attributes["aquifer_status"] == "unknown"
    assert "aquifer_codes" not in state.attributes
    diagnostic = await async_get_config_entry_diagnostics(
        hass, hass.config_entries.async_entries(DOMAIN)[0],
    )
    assert diagnostic["confirmed_aquifer_codes"] == []


async def test_several_candidates_on_one_station_are_ambiguous(hass):
    flow_id, result = await _declare(
        hass, "99018", "local_aquifer", "BSS999TEST", _piezometry(_real_station),
    )
    assert result["step_id"] == "resource_aquifers_ambiguous"
    assert result["description_placeholders"]["candidate_count"] == "4"
    with pytest.raises(InvalidData):
        await hass.config_entries.flow.async_configure(
            flow_id, {"aquifers": ["BSS999TEST:121AB01", "BSS999TEST:999ZZ99"]},
        )
    assert not hass.config_entries.async_entries(DOMAIN)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {"aquifers": ["BSS999TEST:121AB08", "BSS999TEST:121AB01"]},
    )
    assert [a["bdlisa_code"] for a in result["data"]["resource"]["aquifers"]] == [
        "121AB01", "121AB08",
    ]
    await hass.async_block_till_done()


async def test_several_declared_stations_are_ambiguous(hass):
    flow_id, result = await _declare(
        hass, "37031", "local_aquifer", "BSS001HMAP, BSS000HYEN", _piezometry(_real_station),
    )
    assert result["step_id"] == "resource_aquifers_ambiguous"
    assert result["description_placeholders"] == {
        "stations": "BSS000HYEN, BSS001HMAP", "candidate_count": "2",
    }
    result = await hass.config_entries.flow.async_configure(
        flow_id, {"aquifers": ["BSS001HMAP:123AE05"]},
    )
    assert result["data"]["resource"]["ids"] == ["BSS001HMAP", "BSS000HYEN"]
    assert [a["station_bss_id"] for a in result["data"]["resource"]["aquifers"]] == ["BSS001HMAP"]
    await hass.async_block_till_done()
    confirmed = _resource_state(hass, "37031", "local_aquifer", "BSS001HMAP")
    unconfirmed = _resource_state(hass, "37031", "local_aquifer", "BSS000HYEN")
    assert confirmed.attributes["aquifer_status"] == "user_confirmed"
    assert unconfirmed.attributes["aquifer_status"] == "unknown"


async def test_no_candidate_keeps_the_aquifer_unknown(hass):
    client = _piezometry(_real_station)
    _, result = await _declare(hass, "37031", "personal_well", "BSS000ZZZZ", client)
    client.station_by_id.assert_awaited_once_with("BSS000ZZZZ")
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["resource"] == {
        "kind": "personal_well", "status": "user_declaration", "ids": ["BSS000ZZZZ"],
    }
    await hass.async_block_till_done()

    flow_id = await _start_resources(hass, "075000221", "37032")
    await hass.config_entries.flow.async_configure(flow_id, {"kind": "watercourse"})
    with patch(PIEZOMETRY) as create:
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"resource_codes": "BSS001HMAP"},
        )
    create.assert_not_called()
    assert "aquifers" not in result["data"]["resource"]
    await hass.async_block_till_done()


async def test_unavailable_or_invalid_lookup_does_not_block_or_guess(hass):
    for index, error in enumerate((ApiUnavailable("Temporary outage"), ApiResponseError("Ambiguous"))):
        _, result = await _declare(
            hass, f"3703{index}", "personal_well", "BSS001HMAP", _piezometry(error),
        )
        assert result["type"] is FlowResultType.CREATE_ENTRY
        assert result["data"]["resource"] == {
            "kind": "personal_well", "status": "user_declaration", "ids": ["BSS001HMAP"],
        }
    await hass.async_block_till_done()


async def test_confirmed_aquifer_survives_reconfigure(hass):
    confirmed = {
        "bdlisa_code": "123AE05", "station_bss_id": "BSS001HMAP",
        "status": "user_confirmed", "checked_on": "2026-12-17",
    }
    entry = MockConfigEntry(domain=DOMAIN, unique_id="udi:37031", data={
        "entry_type": "distribution_networks", "commune_code": "37031",
        "edition_year": 2026,
        "networks": {"075000221": {"name": "075000221", "starts": [], "source": None}},
        "resource": {
            "kind": "personal_well", "status": "user_declaration",
            "ids": ["BSS001HMAP"], "aquifers": [confirmed],
        },
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    entity_id = registry.async_get_entity_id(
        "sensor", DOMAIN, "resource:37031:personal_well:BSS001HMAP",
    )
    assert hass.states.get(entity_id).attributes["aquifer_status"] == "user_confirmed"

    async def reconfigure(configure_resources):
        flow = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
        )
        await hass.config_entries.flow.async_configure(flow["flow_id"], {
            "edition_year": 2026, "manual": True, "configure_resources": configure_resources,
        })
        return flow["flow_id"], await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"network_codes": "075000221"},
        )

    _, result = await reconfigure(False)
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data["resource"]["aquifers"] == [confirmed]

    flow_id, result = await reconfigure(True)
    assert result["step_id"] == "resource_kind"
    await hass.config_entries.flow.async_configure(flow_id, {"kind": "personal_well"})
    with patch(PIEZOMETRY, return_value=_piezometry(ApiUnavailable("Temporary outage"))):
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"resource_codes": "BSS001HMAP"},
        )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data["resource"]["aquifers"] == [confirmed]
    assert registry.async_get_entity_id(
        "sensor", DOMAIN, "resource:37031:personal_well:BSS001HMAP",
    ) == entity_id
    assert hass.states.get(entity_id).attributes["aquifer_codes"] == ["123AE05"]


async def test_partial_lookup_failure_keeps_other_candidates(hass):
    def lookup(code):
        if code == "BSS000HYEN":
            raise ApiUnavailable("Temporary outage")
        return _real_station(code)

    client = _piezometry(lookup)
    flow_id, result = await _declare(hass, "37031", "local_aquifer", "BSS000HYEN, BSS001HMAP", client)
    assert client.station_by_id.await_count == 2
    assert result["step_id"] == "resource_aquifers"
    assert result["description_placeholders"] == {"stations": "BSS001HMAP", "candidate_count": "1"}
    result = await hass.config_entries.flow.async_configure(
        flow_id, {"aquifers": ["BSS001HMAP:123AE05"]},
    )
    assert [a["bdlisa_code"] for a in result["data"]["resource"]["aquifers"]] == ["123AE05"]
    await hass.async_block_till_done()


async def test_reconfigure_failure_does_not_move_confirmation_to_another_context(hass):
    confirmed = {
        "bdlisa_code": "123AE05", "station_bss_id": "BSS001HMAP",
        "status": "user_confirmed", "checked_on": "2026-12-17",
    }
    entry = MockConfigEntry(domain=DOMAIN, unique_id="udi:37031", data={
        "entry_type": "distribution_networks", "commune_code": "37031",
        "edition_year": 2026,
        "networks": {"075000221": {"name": "075000221", "starts": [], "source": None}},
        "resource": {
            "kind": "personal_well", "status": "user_declaration",
            "ids": ["BSS001HMAP", "123AE05"], "aquifers": [confirmed],
        },
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    diagnostic = await async_get_config_entry_diagnostics(hass, entry)
    # The declared alias "123AE05" equals the confirmed BDLISA code and stays out of diagnostics.
    assert diagnostic["confirmed_aquifer_count"] == 1
    assert diagnostic["confirmed_aquifer_codes"] == []

    flow = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_RECONFIGURE, "entry_id": entry.entry_id},
    )
    await hass.config_entries.flow.async_configure(flow["flow_id"], {
        "edition_year": 2026, "manual": True, "configure_resources": True,
    })
    await hass.config_entries.flow.async_configure(flow["flow_id"], {"network_codes": "075000221"})
    await hass.config_entries.flow.async_configure(flow["flow_id"], {"kind": "local_aquifer"})
    with patch(PIEZOMETRY, return_value=_piezometry(ApiUnavailable("Temporary outage"))):
        result = await hass.config_entries.flow.async_configure(
            flow["flow_id"], {"resource_codes": "BSS001HMAP"},
        )
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert entry.data["resource"] == {
        "kind": "local_aquifer", "status": "user_declaration", "ids": ["BSS001HMAP"],
    }
