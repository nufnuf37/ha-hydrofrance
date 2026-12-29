"""Minimal allowlisted diagnostics; never include coordinates or response bodies."""
from datetime import UTC, datetime

from .const import (
    HYDROMETRY_ENTRY_TYPE,
    LOCATION_ENTRY_TYPE,
    RAIN_SOURCE_METEOFRANCE,
    RAINFALL_ENTRY_TYPE,
    RESTRICTIONS_SUBENTRY_TYPE,
    VIGILANCE_SUBENTRY_TYPE,
)
from .data_sources import data_sources
from .udi_flow import UDI_ENTRY_TYPE


async def async_get_config_entry_diagnostics(hass, entry):
    return {"data_sources": data_sources(_source_keys(entry)), **_entry_diagnostics(entry)}


def _source_keys(entry):
    """Name the public sources behind an entry, not the values it follows."""
    entry_type = entry.data.get("entry_type")
    if entry_type == HYDROMETRY_ENTRY_TYPE:
        return ["hydrometry"]
    if entry_type == RAINFALL_ENTRY_TYPE:
        # A local rain gauge is not a public source.
        return ["rainfall"] if entry.data.get("source") == RAIN_SOURCE_METEOFRANCE else []
    if entry_type == LOCATION_ENTRY_TYPE:
        kinds = {subentry.subentry_type for subentry in entry.subentries.values()}
        return [
            "communes",
            *(["restrictions"] if RESTRICTIONS_SUBENTRY_TYPE in kinds else []),
            *(["vigilance"] if VIGILANCE_SUBENTRY_TYPE in kinds else []),
        ]
    if entry_type == UDI_ENTRY_TYPE:
        confirmed = any(
            aquifer.get("status") == "user_confirmed"
            for aquifer in entry.data.get("resource", {}).get("aquifers", ())
        )
        return ["dis", *(["piezometry", "bdlisa"] if confirmed else [])]
    return ["piezometry"]


def _entry_diagnostics(entry):
    if entry.data.get("entry_type") == HYDROMETRY_ENTRY_TYPE:
        return _hydrometry_diagnostics(entry)
    if entry.data.get("entry_type") == RAINFALL_ENTRY_TYPE:
        return _rainfall_diagnostics(entry)
    if entry.data.get("entry_type") == LOCATION_ENTRY_TYPE:
        return _location_diagnostics(entry)
    if entry.data.get("entry_type") == UDI_ENTRY_TYPE:
        resource = entry.data.get("resource", {})
        return {
            "resource_kind": resource.get("kind", "unknown"),
            "resource_status": resource.get("status", "unknown"),
            "resource_count": len(resource.get("ids", ())),
            # BDLISA codes only: station identifiers repeat declared codes, and a declared
            # alias equal to a BDLISA code is withheld too.
            "confirmed_aquifer_count": len(confirmed := {
                aquifer["bdlisa_code"] for aquifer in resource.get("aquifers", ())
                if aquifer.get("status") == "user_confirmed"
            }),
            "confirmed_aquifer_codes": sorted(confirmed - set(resource.get("ids", ()))),
            "dis_sample_date": resource.get("sample_date"),
            "edition_year": entry.data["edition_year"],
            "network_count": len(entry.data["networks"]),
            "quality_source_status": [
                {
                    "available": coordinator.last_update_success,
                    "observations": len(coordinator.data or ()),
                }
                for coordinator in (getattr(entry, "runtime_data", None) or {}).values()
            ],
            "manual_count": sum(
                network["source"] is None for network in entry.data["networks"].values()
            ),
        }
    coordinator = entry.runtime_data
    result = coordinator.data
    observation = result.observation if result else None
    collection = coordinator.collection_result
    now = datetime.now(UTC)
    freshness = (
        observation.freshness(now, coordinator.freshness_limit) if observation else "unknown"
    )
    age_seconds = (
        (now - observation.measured_at.astimezone(UTC)).total_seconds()
        if observation and freshness != "unknown"
        else None
    )
    return {
        "source_available": coordinator.last_update_success,
        "has_observation": observation is not None,
        "measured_at": observation.measured_at.isoformat() if observation else None,
        "status": result.status if result and coordinator.last_update_success else "unavailable",
        "retrieved_at": observation.retrieved_at.isoformat() if observation else None,
        "freshness": freshness,
        "measurement_age_seconds": age_seconds,
        "freshness_limit_hours": coordinator.freshness_limit.total_seconds() / 3600,
        "collection_interval_minutes": coordinator.polling_interval / 60,
        "collection_status": collection.status if collection else None,
        "last_collection_attempt_at": (
            collection.last_attempt_at.isoformat()
            if collection and collection.last_attempt_at
            else None
        ),
        "last_collection_success_at": (
            collection.last_success_at.isoformat()
            if collection and collection.last_success_at
            else None
        ),
    }


def _iso(value):
    return value.isoformat() if value else None


def _hydrometry_diagnostics(entry):
    """Public station identifiers and collection state; no coordinates."""
    coordinator = getattr(entry, "runtime_data", None)
    result = {
        "code_station": entry.data["code_station"],
        "code_site": entry.data["code_site"],
        "river": entry.data.get("river"),
        "options": dict(entry.options),
    }
    if coordinator is None:
        return result
    observation = coordinator.observation
    collection = coordinator.collection_result
    now = datetime.now(UTC)
    quantities = {}
    for name in ("height", "flow"):
        reading = getattr(observation, name) if observation else None
        reference = getattr(observation, f"{name}_24h") if observation else None
        quantities[name] = {
            "available": reading is not None,
            "measured_at": _iso(reading.measured_at) if reading else None,
            "fresh": coordinator.is_fresh(reading),
            "status": reading.status if reading else None,
            "reference_24h_at": _iso(reference.measured_at) if reference else None,
        }
    result.update({
        "source_available": coordinator.last_update_success,
        "retrieved_at": _iso(observation.retrieved_at) if observation else None,
        "freshness": observation.freshness(now, coordinator.freshness_limit) if observation else "unknown",
        "freshness_limit_hours": coordinator.freshness_limit.total_seconds() / 3600,
        "collection_interval_minutes": coordinator.polling_interval / 60,
        "collection_status": collection.status if collection else None,
        "last_collection_attempt_at": _iso(collection.last_attempt_at) if collection else None,
        "last_collection_success_at": _iso(collection.last_success_at) if collection else None,
        "quantities": quantities,
        "flow_level": _flow_level_diagnostics(coordinator.flow_level),
    })
    return result


def _flow_level_diagnostics(coordinator):
    level = coordinator.data if coordinator else None
    if level is None:
        return {"read": False}
    return {
        "read": True,
        "source_available": coordinator.last_update_success,
        "level": level.level,
        "reason": level.reason,
        "day": _iso(level.day),
        "reference_years": level.reference_years,
    }


def _rainfall_diagnostics(entry):
    """No key, no station nor sensor name: only the source and the state of the totals."""
    coordinator = getattr(entry, "runtime_data", None)
    totals = coordinator.data if coordinator else None
    return {
        "source": entry.data.get("source"),
        "has_api_key": bool(entry.data.get("api_key")),
        "source_available": coordinator.last_update_success if coordinator else None,
        "windows": {
            key: {"known": total.total_mm is not None, "reason": total.reason, "coverage": total.coverage}
            for key, total in (totals or {}).items()
        },
    }


def _location_diagnostics(entry):
    """Known values only: no INSEE code, commune name, centre or home position.

    A theme outside the dated catalogue came from a provider label: only
    their number is given, as such text is not reviewed.
    """
    from .api.vigieau import PROFILES, WATER_TYPES
    from .restrictions_profile import THEME_CATALOGUE, PointSource

    sources = {source.value for source in PointSource}
    coordinators = getattr(entry, "runtime_data", None) or {}
    profiles = []
    for subentry in entry.subentries.values():
        if subentry.subentry_type != RESTRICTIONS_SUBENTRY_TYPE:
            continue
        data = subentry.data
        themes = [theme for theme in data.get("themes") or () if isinstance(theme, str)]
        coordinator = coordinators.get(subentry.subentry_id) if isinstance(coordinators, dict) else None
        profile: dict = {
            "profile": data.get("profile") if data.get("profile") in PROFILES else "invalid",
            "water_types": [kind for kind in data.get("water_types") or () if kind in WATER_TYPES],
            "themes": [theme for theme in themes if theme in THEME_CATALOGUE],
            "other_theme_count": sum(theme not in THEME_CATALOGUE for theme in themes),
            "point_source": data.get("point_source") if data.get("point_source") in sources else "invalid",
        }
        if coordinator is not None:
            # Collection state only: no zone name, location or response body.
            profile["collection"] = coordinator.diagnostics()
        profiles.append(profile)
    result: dict = {"profiles": profiles}
    vigilance = [s for s in entry.subentries.values() if s.subentry_type == VIGILANCE_SUBENTRY_TYPE]
    if vigilance:
        from .vigilance_sections import stored_sections

        # Counts only: section codes locate the place along a river.
        result["vigilance"] = {"section_count": len(stored_sections(vigilance[0].data))}
        coordinator = coordinators.get(vigilance[0].subentry_id) if isinstance(coordinators, dict) else None
        if coordinator is not None:
            result["vigilance"]["collection"] = coordinator.diagnostics()
    return result
