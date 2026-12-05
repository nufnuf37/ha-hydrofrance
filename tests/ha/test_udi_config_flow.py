"""Native Home Assistant coverage for distribution-network configuration."""

from datetime import date
from unittest.mock import patch

from pytest_homeassistant_custom_component.common import MockConfigEntry

from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

from custom_components.hydrofrance.api.http import ApiUnavailable
from custom_components.hydrofrance.api.udi import UDI_URL, NetworkLink
from custom_components.hydrofrance.const import DOMAIN
from custom_components.hydrofrance.sise_upstream import PLV_URL, UpstreamObservation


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
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"resource_codes": "ref_a, REF_B, REF_A"},
        )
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
    ):
        result = await hass.config_entries.flow.async_configure(
            flow_id, {"network": "002001261", "sample_date": "2026-03-13"},
        )
        assert result["step_id"] == "resource_lesges"
        result = await hass.config_entries.flow.async_configure(flow_id, {})
        assert result["data"]["resource"]["status"] == "unknown"
        assert result["data"]["resource"]["ids"] == []
    await hass.async_block_till_done()
