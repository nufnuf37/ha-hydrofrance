"""VigiEau collection and restrictions entities of a place (#55).

One coordinator per ``restrictions`` subentry (profile) of a ``location``
entry. The coordinator ticks every 5 minutes to re-evaluate freshness; the
request itself goes through a provider-wide ``SharedPolling`` at most every
6 hours (Retry-After shared by every profile). A failing profile never blocks
the place or the other profiles.

Privacy: the INSEE code, the public commune centre and the home position are
only sent to VigiEau; they are never logged, stored in attributes or put in
diagnostics. The home position is read at each collection and never stored;
if it moved since the entry was loaded, no request is sent and a repair asks
to reconfigure the profile (the subentry flow checks the commune again).
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry, ConfigSubentry
from homeassistant.const import EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)
from homeassistant.util import dt as dt_util

from . import location_flow
from .api.http import ApiError
from .api.vigieau import SEVERITIES, RestrictionLookup, RestrictionStatus
from .const import (
    DEFAULT_VIGIEAU_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    RESTRICTIONS_SUBENTRY_TYPE,
)
from .polling import PollResult, SharedPolling
from .restrictions import UsePermission
from .restrictions_profile import (
    LookupOutcome,
    PointSource,
    home_fingerprint,
    lookup_outcome,
    theme_key,
)
from .restrictions_state import (
    ZONE_LEVEL_NONE,
    Collection,
    OrderValidity,
    ThemeState,
    is_stale,
    order_validity,
    theme_attributes,
    theme_state,
    zone_level,
)

_LOGGER = logging.getLogger(__name__)
RUNTIME_KEY = f"{DOMAIN}_vigieau"
PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]
ATTRIBUTION = "VigiEau — Ministère de la Transition écologique, Licence Ouverte 2.0"
VIGIEAU_URL = "https://vigieau.gouv.fr"
CHECK_INTERVAL = timedelta(minutes=5)
POLL_INTERVAL_SECONDS = DEFAULT_VIGIEAU_SCAN_INTERVAL_MINUTES * 60
ISSUE_AMBIGUOUS = "ambiguous"
ISSUE_HOME_CHANGED = "home_changed"
PERMISSION_OPTIONS = [UsePermission.ALLOWED.value, UsePermission.PROHIBITED.value,
                      UsePermission.CONDITIONAL.value]
ZONE_LEVEL_OPTIONS = [ZONE_LEVEL_NONE, *SEVERITIES]


@dataclass(frozen=True, slots=True)
class ProfileLookup:
    """A lookup tagged with its polling key, for the shared poller's identity check."""

    key: str
    lookup: RestrictionLookup


@dataclass
class VigiEauRuntime:
    polling: SharedPolling[ProfileLookup]
    coordinators: dict[str, RestrictionsCoordinator] = field(default_factory=dict)
    entries: set[str] = field(default_factory=set)
    # Profiles of each place and the digest of their request, so a reload
    # keeps the cached answer of an unchanged profile (6 h stays 6 h).
    profiles: dict[str, set[str]] = field(default_factory=dict)
    digests: dict[str, str] = field(default_factory=dict)
    unsub_stop: Callable[[], None] | None = None


# Answers where the source itself could not tell: they never erase a known
# restriction before it is stale.
_SOURCE_UNAVAILABLE = frozenset({"unavailable", "availability_missing", "unknown_status"})


def _source_degraded(lookup: RestrictionLookup, water_types: list[str]) -> bool:
    for kind in water_types:
        try:
            found = lookup.for_type(kind)
        except KeyError:
            return True
        if found.status is RestrictionStatus.UNKNOWN and found.reason in _SOURCE_UNAVAILABLE:
            return True
    return False


def _request_digest(entry: ConfigEntry, subentry: ConfigSubentry) -> str:
    raw = json.dumps([entry.data.get("insee"), dict(subentry.data)], sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()


def issue_id(kind: str, entry_id: str, subentry_id: str) -> str:
    return f"restrictions_{kind}_{entry_id}_{subentry_id}"


def delete_profile_issues(hass: HomeAssistant, entry_id: str, subentry_id: str) -> None:
    for kind in (ISSUE_AMBIGUOUS, ISSUE_HOME_CHANGED):
        ir.async_delete_issue(hass, DOMAIN, issue_id(kind, entry_id, subentry_id))


def _prune_issues(hass: HomeAssistant, entry_id: str, keep: set[str]) -> None:
    """Drop the repairs of profiles that no longer exist (or of a removed place)."""
    prefixes = tuple(f"restrictions_{kind}_{entry_id}_" for kind in (ISSUE_AMBIGUOUS, ISSUE_HOME_CHANGED))
    for domain, identifier in list(ir.async_get(hass).issues):
        if domain != DOMAIN:
            continue
        for prefix in prefixes:
            if identifier.startswith(prefix) and identifier[len(prefix):] not in keep:
                ir.async_delete_issue(hass, DOMAIN, identifier)


def _restriction_subentries(entry: ConfigEntry) -> list[ConfigSubentry]:
    return [s for s in entry.subentries.values() if s.subentry_type == RESTRICTIONS_SUBENTRY_TYPE]


def theme_unique_id(subentry_id: str, water_type: str, theme: str) -> str:
    return f"{subentry_id}:{water_type}:{theme_key(theme)}"


def expected_unique_ids(subentry: ConfigSubentry) -> set[str]:
    sid, data = subentry.subentry_id, subentry.data
    ids = {f"{sid}:collection:{key}" for key in ("source_unavailable", "stale_data", "last_success")}
    for kind in _strings(data.get("water_types")):
        ids.add(f"{sid}:zone_level:{kind}")
        ids.update(theme_unique_id(sid, kind, theme) for theme in _strings(data.get("themes")))
    return ids


def _remove_orphan_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove entities of a theme or water type no longer followed.

    The entity registry entry goes; Recorder history is left to the normal
    purge, never deleted here.
    """
    registry = er.async_get(hass)
    expected: dict[str, set[str]] = {
        s.subentry_id: expected_unique_ids(s) for s in _restriction_subentries(entry)}
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        # Only entities of a restrictions profile; a removed subentry is
        # cleared by Home Assistant itself.
        sid = entity.config_subentry_id
        if sid in expected and entity.unique_id not in expected[sid]:
            registry.async_remove(entity.entity_id)


class RestrictionsCoordinator(DataUpdateCoordinator[Collection]):
    """Collection state of one VigiEau profile of a place."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, subentry: ConfigSubentry,
                 polling: SharedPolling[ProfileLookup]):
        super().__init__(
            hass, _LOGGER, config_entry=entry,
            name="HydroFrance VigiEau", update_interval=CHECK_INTERVAL,
        )
        # Read leniently: a damaged profile turns into ``invalid_configuration``
        # at collection time instead of failing the other profiles of the place.
        data = subentry.data
        self.subentry_id = subentry.subentry_id
        self.profile: str = str(data.get("profile") or "")
        self.water_types: list[str] = _strings(data.get("water_types"))
        self.themes: list[str] = _strings(data.get("themes"))
        self.point_source: str = str(data.get("point_source") or "")
        self._centre = data.get("centre")
        self._home_fingerprint = data.get("home_fingerprint")
        self._commune = entry.data.get("insee")
        self._polling = polling
        self.collection_result: PollResult[ProfileLookup] | None = None
        self.collection_status: str | None = None

    def _read_home(self) -> tuple[float, float]:
        return (self.hass.config.latitude, self.hass.config.longitude)

    def _issue(self, kind: str) -> str:
        if self.config_entry is None:
            raise RuntimeError("coordinator without config entry")
        return issue_id(kind, self.config_entry.entry_id, self.subentry_id)

    def _create_issue(self, kind: str) -> None:
        entry = self.config_entry
        if entry is None:
            raise RuntimeError("coordinator without config entry")
        ir.async_create_issue(
            self.hass, DOMAIN, self._issue(kind),
            is_fixable=False,
            is_persistent=kind == ISSUE_HOME_CHANGED,
            severity=ir.IssueSeverity.WARNING,
            translation_key=f"restrictions_{kind}",
            translation_placeholders={"place": entry.title, "profile": self.profile},
        )

    def location(self) -> dict[str, Any]:
        """Parameters sent to VigiEau; read at each collection, never logged."""
        if self.point_source == PointSource.COMMUNE.value:
            if not isinstance(self._commune, str):
                raise ValueError("Missing commune")
            return {"commune": self._commune}
        if self.point_source == PointSource.COMMUNE_CENTRE.value:
            centre = self._centre
            if not (isinstance(centre, (list, tuple)) and len(centre) == 2):
                raise ValueError("Missing commune centre")
            latitude, longitude = centre
            return {"latitude": latitude, "longitude": longitude}
        if self.point_source == PointSource.HOME.value:
            latitude, longitude = self._read_home()
            return {"latitude": latitude, "longitude": longitude}
        raise ValueError("Unsupported point source")

    def _blocked(self) -> str | None:
        if self.point_source != PointSource.HOME.value:
            return None
        # Compared with the digest stored by the flow, so a move made while
        # Home Assistant was stopped is caught too; no digest means unchecked.
        stored = self._home_fingerprint
        if not isinstance(stored, str) or stored != home_fingerprint(*self._read_home()):
            self._create_issue(ISSUE_HOME_CHANGED)
            return ISSUE_HOME_CHANGED
        ir.async_delete_issue(self.hass, DOMAIN, self._issue(ISSUE_HOME_CHANGED))
        return None

    async def _async_update_data(self) -> Collection:
        previous = self.data
        lookup = previous.lookup if previous else None
        last_success = previous.last_success_at if previous else None
        if (blocked := self._blocked()) is not None:
            self.collection_status = blocked
            return Collection(lookup, False, last_success, blocked)
        try:
            result = await self._polling.get(self.subentry_id, interval=POLL_INTERVAL_SECONDS)
        except ApiError as exc:
            # Exception type only: a message could hold request parameters.
            _LOGGER.debug("VigiEau collection failed: %s", type(exc).__name__)
            self.collection_status = "unavailable"
            return Collection(lookup, False, last_success)
        except (ValueError, KeyError, TypeError) as exc:
            # Stored data the adapter refuses (profile, type, centre...).
            _LOGGER.debug("VigiEau collection refused: %s", type(exc).__name__)
            self.collection_status = "invalid_configuration"
            return Collection(lookup, False, last_success, "invalid_configuration")
        except Exception as exc:
            # Anything else is a failed collection too: the coordinator must
            # never keep serving an old success (an authorisation) after it.
            _LOGGER.debug("VigiEau collection error: %s", type(exc).__name__)
            self.collection_status = "error"
            return Collection(lookup, False, last_success)
        self.collection_result = result
        self.collection_status = result.status
        _LOGGER.debug("VigiEau collection: %s", result.status)
        observed = result.observation.lookup if result.observation is not None else None
        if result.status != "ok" or observed is None:
            # Failed, rate limited or empty: keep what this coordinator knew.
            return Collection(lookup if lookup is not None else observed, False, last_success)
        if (lookup is not None and _source_degraded(observed, self.water_types)
                and not _source_degraded(lookup, self.water_types)):
            # The source could not tell this time: a failed collection, so the
            # known restriction stays until stale and an authorisation drops.
            self.collection_status = "degraded"
            return Collection(lookup, False, last_success)
        if lookup_outcome(observed, self.water_types) is LookupOutcome.AMBIGUOUS:
            self._create_issue(ISSUE_AMBIGUOUS)
        else:
            ir.async_delete_issue(self.hass, DOMAIN, self._issue(ISSUE_AMBIGUOUS))
        return Collection(observed, True, result.last_success_at or last_success)

    def permission_state(self, water_type: str, theme: str) -> ThemeState:
        now = dt_util.utcnow()
        return theme_state(self.data or Collection(None, False, None), water_type, theme,
                           now=now, today=dt_util.now().date())

    def level(self, water_type: str) -> tuple[str | None, str]:
        return zone_level(self.data or Collection(None, False, None), water_type,
                          now=dt_util.utcnow(), today=dt_util.now().date())

    def stale(self) -> bool:
        return is_stale(self.data or Collection(None, False, None), dt_util.utcnow())

    def diagnostics(self) -> dict[str, Any]:
        """Collection state; no location, zone name or response body."""
        collection = self.data or Collection(None, False, None)
        result = self.collection_result
        types: dict[str, Any] = {}
        today = dt_util.now().date()
        for kind in self.water_types:
            level, reason = self.level(kind)
            entry: dict[str, Any] = {"zone_level": level, "reason": reason}
            if collection.lookup is not None:
                try:
                    found = collection.lookup.for_type(kind)
                except KeyError:
                    found = None
                if found is not None:
                    entry["status"] = {
                        RestrictionStatus.NO_RESTRICTION_CONFIRMED: "none",
                        RestrictionStatus.RESTRICTED: "restricted",
                    }.get(found.status, "unknown")
                    entry["lookup_reason"] = found.reason
                    entry["order_validity"] = (
                        order_validity(found.zone.order, today).value if found.zone is not None
                        else OrderValidity.NO_ORDER.value)
            types[kind] = entry
        return {
            "collection_status": self.collection_status,
            "collection_succeeded": collection.succeeded,
            "blocked": collection.blocked,
            "stale": self.stale(),
            "last_collection_attempt_at": _iso(result.last_attempt_at) if result else None,
            "last_collection_success_at": _iso(collection.last_success_at),
            "collection_interval_minutes": DEFAULT_VIGIEAU_SCAN_INTERVAL_MINUTES,
            "types": types,
            "theme_entity_count": len(self.water_types) * len(self.themes),
        }


def _strings(value: Any) -> list[str]:
    if isinstance(value, (list, tuple)):
        return [item for item in value if isinstance(item, str)]
    return []


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _runtime(hass: HomeAssistant) -> VigiEauRuntime:
    existing: VigiEauRuntime | None = hass.data.get(RUNTIME_KEY)
    if existing is not None:
        return existing
    client = location_flow.create_vigieau_client(hass)
    coordinators: dict[str, RestrictionsCoordinator] = {}

    async def fetch(key: str) -> ProfileLookup:
        # The location is read here, at request time (home included).
        coordinator = coordinators[key]
        lookup = await client.restrictions(
            profile=coordinator.profile, water_types=tuple(coordinator.water_types),
            **coordinator.location(),
        )
        return ProfileLookup(key, lookup)

    runtime = VigiEauRuntime(
        SharedPolling(fetch, identity=lambda found: found.key,
                      interval=POLL_INTERVAL_SECONDS, error_interval=300),
        coordinators,
    )
    hass.data[RUNTIME_KEY] = runtime

    async def _on_stop(_event: Event) -> None:
        runtime.unsub_stop = None
        await _close_runtime(hass, runtime)

    runtime.unsub_stop = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _on_stop)
    return runtime


async def _close_runtime(hass: HomeAssistant, runtime: VigiEauRuntime) -> None:
    if hass.data.get(RUNTIME_KEY) is runtime:
        hass.data.pop(RUNTIME_KEY)
    if runtime.unsub_stop is not None:
        runtime.unsub_stop()
        runtime.unsub_stop = None
    await runtime.polling.close()


async def _release(hass: HomeAssistant, entry: ConfigEntry, runtime: VigiEauRuntime,
                   coordinators: dict[str, Any]) -> None:
    # Restrictions and vigilance coordinators of the place (#59).
    from .vigilance_ha import release_vigilance

    release_vigilance(hass, entry)
    for sid, coordinator in coordinators.items():
        await coordinator.async_shutdown()
        if runtime.coordinators.get(sid) is coordinator:
            runtime.coordinators.pop(sid)
    # The runtime and its cached answers outlive an unload, so a reload of an
    # unchanged profile does not ask VigiEau again before 6 h. It closes when
    # Home Assistant stops or when the last place is removed.
    runtime.entries.discard(entry.entry_id)


async def _async_reload_on_change(hass: HomeAssistant, entry: ConfigEntry) -> None:
    # Subentry added, reconfigured or removed: rebuild coordinators and entities.
    await hass.config_entries.async_reload(entry.entry_id)


async def setup_location_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    runtime = _runtime(hass)
    runtime.entries.add(entry.entry_id)
    subentries = _restriction_subentries(entry)
    digests = {s.subentry_id: _request_digest(entry, s) for s in subentries}
    # A removed or reconfigured profile never reads its old cached answer.
    for sid in runtime.profiles.get(entry.entry_id, set()) - digests.keys():
        runtime.digests.pop(sid, None)
        await runtime.polling.discard(sid)
    for sid, digest in digests.items():
        if runtime.digests.get(sid, digest) != digest:
            await runtime.polling.discard(sid)
        runtime.digests[sid] = digest
    runtime.profiles[entry.entry_id] = set(digests)
    _prune_issues(hass, entry.entry_id, {s.subentry_id for s in subentries})
    _remove_orphan_entities(hass, entry)
    from .vigilance_ha import setup_vigilance

    coordinators: dict[str, Any] = {}
    try:
        restrictions: list[RestrictionsCoordinator] = []
        for subentry in subentries:
            coordinator = RestrictionsCoordinator(hass, entry, subentry, runtime.polling)
            coordinators[subentry.subentry_id] = coordinator
            runtime.coordinators[subentry.subentry_id] = coordinator
            restrictions.append(coordinator)
        entry.runtime_data = coordinators
        # Concurrent first collections; each one handles its own failures.
        await asyncio.gather(*(c.async_refresh() for c in restrictions))
        # Flood vigilance of the same place (#59), one shared national bulletin.
        # Its failure never takes the place's restrictions down.
        try:
            coordinators.update(await setup_vigilance(hass, entry))
        except Exception as exc:
            _LOGGER.warning("Vigicrues setup failed: %s", type(exc).__name__)
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        entry.async_on_unload(entry.add_update_listener(_async_reload_on_change))
    except BaseException:
        await _release(hass, entry, runtime, coordinators)
        raise
    return True


async def unload_location_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False
    runtime: VigiEauRuntime | None = hass.data.get(RUNTIME_KEY)
    coordinators = getattr(entry, "runtime_data", None) or {}
    if runtime is not None:
        await _release(hass, entry, runtime, coordinators)
    return True


def remove_location_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    from .vigilance_ha import remove_vigilance

    remove_vigilance(hass, entry)
    _prune_issues(hass, entry.entry_id, set())
    runtime: VigiEauRuntime | None = hass.data.get(RUNTIME_KEY)
    if runtime is None:
        return
    sids = runtime.profiles.pop(entry.entry_id, set())
    for sid in sids:
        runtime.digests.pop(sid, None)
    if not runtime.entries and not runtime.profiles:
        hass.async_create_task(_close_runtime(hass, runtime), eager_start=True)
        return
    for sid in sids:
        hass.async_create_task(runtime.polling.discard(sid), eager_start=True)


class RestrictionsEntity(CoordinatorEntity[RestrictionsCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: RestrictionsCoordinator, unique_suffix: str, translation_key: str):
        super().__init__(coordinator)
        entry = coordinator.config_entry
        if entry is None:
            raise RuntimeError("entity without config entry")
        self._attr_unique_id = f"{coordinator.subentry_id}:{unique_suffix}"
        self._attr_translation_key = translation_key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"restrictions:{coordinator.subentry_id}")},
            name=f"{entry.title} · {coordinator.profile}",
            manufacturer="VigiEau",
            model="Water restrictions",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=VIGIEAU_URL,
        )

    @property
    def available(self) -> bool:
        # Unknown states carry their reason; the entity itself stays available.
        return True


class RestrictionPermissionSensor(RestrictionsEntity, SensorEntity):
    """Permission of one theme for one water type; unknown is never allowed."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = PERMISSION_OPTIONS
    # Use texts are kept as is but not written to Recorder at every change.
    _unrecorded_attributes = frozenset({"items", "items_omitted"})

    def __init__(self, coordinator: RestrictionsCoordinator, water_type: str, theme: str):
        # One translation key per water type: a placeholder is never translated, and the
        # name must read « eau du robinet », not the VigiEau code (#246). The unique_id,
        # hence the entity_id already created, does not change.
        super().__init__(
            coordinator, f"{water_type}:{theme_key(theme)}", f"restriction_permission_{water_type.lower()}"
        )
        self._water_type, self._theme = water_type, theme
        self._attr_translation_placeholders = {"theme": theme}

    @property
    def native_value(self) -> str | None:
        state = self.coordinator.permission_state(self._water_type, self._theme)
        return None if state.permission == UsePermission.UNKNOWN else state.permission.value

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.permission_state(self._water_type, self._theme)
        return theme_attributes(state, self._theme, self._water_type)


class RestrictionZoneLevelSensor(RestrictionsEntity, SensorEntity):
    """Severity of the zone; it never qualifies a use."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ZONE_LEVEL_OPTIONS

    def __init__(self, coordinator: RestrictionsCoordinator, water_type: str):
        super().__init__(coordinator, f"zone_level:{water_type}", f"restriction_zone_level_{water_type.lower()}")
        self._water_type = water_type

    @property
    def native_value(self) -> str | None:
        return self.coordinator.level(self._water_type)[0]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"reason": self.coordinator.level(self._water_type)[1], "water_type": self._water_type}


class RestrictionLastSuccessSensor(RestrictionsEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: RestrictionsCoordinator):
        super().__init__(coordinator, "collection:last_success", "restriction_last_collection")

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.data.last_success_at if self.coordinator.data else None


class RestrictionSourceProblem(RestrictionsEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: RestrictionsCoordinator):
        super().__init__(coordinator, "collection:source_unavailable", "source_unavailable")

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        return None if data is None else not data.succeeded


class RestrictionStaleProblem(RestrictionsEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: RestrictionsCoordinator):
        super().__init__(coordinator, "collection:stale_data", "stale_data")

    @property
    def is_on(self) -> bool:
        return self.coordinator.stale()


def restriction_sensors(coordinator: RestrictionsCoordinator) -> list[SensorEntity]:
    sensors: list[SensorEntity] = []
    for kind in coordinator.water_types:
        sensors.append(RestrictionZoneLevelSensor(coordinator, kind))
        sensors.extend(RestrictionPermissionSensor(coordinator, kind, theme) for theme in coordinator.themes)
    sensors.append(RestrictionLastSuccessSensor(coordinator))
    return sensors


def restriction_binary_sensors(coordinator: RestrictionsCoordinator) -> list[BinarySensorEntity]:
    return [RestrictionSourceProblem(coordinator), RestrictionStaleProblem(coordinator)]
