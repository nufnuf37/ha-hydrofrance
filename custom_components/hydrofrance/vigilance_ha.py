"""Vigicrues collection and flood-vigilance entities of a place (#59).

One coordinator per ``vigilance`` subentry (the tracked sections of a place,
#58). The bulletin is national: a provider-wide ``SharedPolling`` reads it at
most every 15 minutes for every place, and each coordinator ticks every
5 minutes to re-evaluate freshness. A failing collection never blocks the
place or its restrictions profiles.

Privacy: section codes locate the place along a river. They only appear in
entity unique ids (decided in #58); never in logs, attributes or diagnostics.
"""
from __future__ import annotations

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
from homeassistant.const import EVENT_HOMEASSISTANT_STOP
from homeassistant.core import Event, HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
)
from homeassistant.util import dt as dt_util

from . import vigilance_flow
from .api.http import ApiError
from .api.vigicrues import VigilanceBulletin
from .const import DOMAIN, VIGILANCE_SUBENTRY_TYPE
from .polling import PollResult, SharedPolling
from .vigilance_sections import SectionChoice, stored_sections
from .vigilance_state import (
    ATTRIBUTION,
    LEVEL_OPTIONS,
    VIGICRUES_URL,
    Collection,
    SectionState,
    bulletin_stale,
    collection_stale,
    highest_level,
    level_name,
    section_attributes,
    section_state,
)

_LOGGER = logging.getLogger(__name__)
RUNTIME_KEY = f"{DOMAIN}_vigicrues"
CHECK_INTERVAL = timedelta(minutes=5)
POLL_INTERVAL_SECONDS = 15 * 60
ERROR_INTERVAL_SECONDS = 5 * 60
# One national bulletin: a single polling key for every place.
BULLETIN_KEY = "bulletin"


@dataclass
class VigicruesRuntime:
    polling: SharedPolling[VigilanceBulletin]
    entries: set[str] = field(default_factory=set)
    unsub_stop: Callable[[], None] | None = None


def vigilance_subentries(entry: ConfigEntry) -> list[ConfigSubentry]:
    return [s for s in entry.subentries.values() if s.subentry_type == VIGILANCE_SUBENTRY_TYPE]


def safe_section_name(section: SectionChoice) -> str:
    """Name shown in the entity name; never one that repeats the code."""
    if section.code.upper() in section.name.upper():
        return "?"
    return section.name


def section_unique_id(subentry_id: str, code: str) -> str:
    return f"{subentry_id}:section:{code}"


def expected_unique_ids(subentry: ConfigSubentry) -> set[str]:
    sid = subentry.subentry_id
    ids = {f"{sid}:{key}" for key in (
        "highest_level", "collection:last_success", "collection:source_unavailable", "collection:stale_data")}
    ids.update(section_unique_id(sid, section.code) for section in stored_sections(subentry.data))
    return ids


def remove_orphan_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove entities of a section no longer tracked; Recorder history is kept."""
    registry = er.async_get(hass)
    expected = {s.subentry_id: expected_unique_ids(s) for s in vigilance_subentries(entry)}
    for entity in er.async_entries_for_config_entry(registry, entry.entry_id):
        sid = entity.config_subentry_id
        if sid in expected and entity.unique_id not in expected[sid]:
            registry.async_remove(entity.entity_id)


def _runtime(hass: HomeAssistant) -> VigicruesRuntime:
    existing: VigicruesRuntime | None = hass.data.get(RUNTIME_KEY)
    if existing is not None:
        return existing
    client = vigilance_flow.create_vigicrues_client(hass)

    async def fetch(_key: str) -> VigilanceBulletin:
        return await client.vigilance(dt_util.utcnow())

    runtime = VigicruesRuntime(SharedPolling(
        fetch, identity=lambda _bulletin: BULLETIN_KEY,
        interval=POLL_INTERVAL_SECONDS, error_interval=ERROR_INTERVAL_SECONDS,
    ))
    hass.data[RUNTIME_KEY] = runtime

    async def _on_stop(_event: Event) -> None:
        runtime.unsub_stop = None
        await close_runtime(hass, runtime)

    runtime.unsub_stop = hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, _on_stop)
    return runtime


async def close_runtime(hass: HomeAssistant, runtime: VigicruesRuntime) -> None:
    if hass.data.get(RUNTIME_KEY) is runtime:
        hass.data.pop(RUNTIME_KEY)
    if runtime.unsub_stop is not None:
        runtime.unsub_stop()
        runtime.unsub_stop = None
    await runtime.polling.close()


class VigilanceCoordinator(DataUpdateCoordinator[Collection]):
    """Collection state of the tracked sections of one place."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, subentry: ConfigSubentry,
                 polling: SharedPolling[VigilanceBulletin]):
        super().__init__(
            hass, _LOGGER, config_entry=entry,
            name="HydroFrance Vigicrues", update_interval=CHECK_INTERVAL,
        )
        self.subentry_id = subentry.subentry_id
        self.sections: list[SectionChoice] = stored_sections(subentry.data)
        self._polling = polling
        self.collection_result: PollResult[VigilanceBulletin] | None = None
        self.collection_status: str | None = None

    async def _async_update_data(self) -> Collection:
        previous = self.data
        bulletin = previous.bulletin if previous else None
        last_success = previous.last_success_at if previous else None
        try:
            result = await self._polling.get(BULLETIN_KEY, interval=POLL_INTERVAL_SECONDS)
        except ApiError as exc:
            _LOGGER.debug("Vigicrues collection failed: %s", type(exc).__name__)
            self.collection_status = "unavailable"
            return Collection(bulletin, False, last_success)
        except Exception as exc:
            # Never keep serving an old success after an unexpected error.
            _LOGGER.debug("Vigicrues collection error: %s", type(exc).__name__)
            self.collection_status = "error"
            return Collection(bulletin, False, last_success)
        self.collection_result = result
        self.collection_status = result.status
        _LOGGER.debug("Vigicrues collection: %s", result.status)
        if result.status != "ok" or result.observation is None:
            # After a reload during an outage the shared cache still knows
            # when the bulletin was last read successfully.
            return Collection(bulletin if bulletin is not None else result.observation, False,
                              last_success or result.last_success_at)
        return Collection(result.observation, True, result.last_success_at or last_success)

    def _collection(self) -> Collection:
        return self.data or Collection(None, False, None)

    def section(self, code: str) -> SectionState:
        return section_state(self._collection(), code, now=dt_util.utcnow())

    def highest(self) -> tuple[str | None, str]:
        level, reason = highest_level(self.section(s.code) for s in self.sections)
        return level_name(level), reason

    def stale(self) -> bool:
        collection, now = self._collection(), dt_util.utcnow()
        if collection_stale(collection, now) or collection.bulletin is None:
            return True
        return bulletin_stale(collection.bulletin, now)

    def diagnostics(self) -> dict[str, Any]:
        """Collection state and counts only: no section code or name."""
        collection = self._collection()
        result = self.collection_result
        reasons: dict[str, int] = {}
        for section in self.sections:
            reason = self.section(section.code).reason
            reasons[reason] = reasons.get(reason, 0) + 1
        bulletin = collection.bulletin
        return {
            "collection_status": self.collection_status,
            "collection_succeeded": collection.succeeded,
            "stale": self.stale(),
            "last_collection_attempt_at": _iso(result.last_attempt_at) if result else None,
            "last_collection_success_at": _iso(collection.last_success_at),
            "collection_interval_minutes": POLL_INTERVAL_SECONDS // 60,
            "bulletin": bulletin.reference if bulletin else None,
            "bulletin_published_at": _iso(bulletin.published_at) if bulletin else None,
            "section_count": len(self.sections),
            "section_reasons": reasons,
            "highest_level": self.highest()[0],
        }


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


async def setup_vigilance(hass: HomeAssistant, entry: ConfigEntry) -> dict[str, VigilanceCoordinator]:
    """Coordinators of the vigilance subentries of a place, refreshed once."""
    subentries = vigilance_subentries(entry)
    remove_orphan_entities(hass, entry)
    if not subentries:
        # Last vigilance subentry removed: close the runtime if no place uses it.
        remove_vigilance(hass, entry)
        return {}
    runtime = _runtime(hass)
    runtime.entries.add(entry.entry_id)
    coordinators = {s.subentry_id: VigilanceCoordinator(hass, entry, s, runtime.polling) for s in subentries}
    for coordinator in coordinators.values():
        await coordinator.async_refresh()
    return coordinators


def release_vigilance(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Forget the place; its coordinators are shut down with the others.

    The runtime keeps its cached bulletin, so a reload does not ask again.
    """
    runtime: VigicruesRuntime | None = hass.data.get(RUNTIME_KEY)
    if runtime is not None:
        runtime.entries.discard(entry.entry_id)


def remove_vigilance(hass: HomeAssistant, entry: ConfigEntry) -> None:
    runtime: VigicruesRuntime | None = hass.data.get(RUNTIME_KEY)
    if runtime is None:
        return
    runtime.entries.discard(entry.entry_id)
    if not runtime.entries:
        hass.async_create_task(close_runtime(hass, runtime), eager_start=True)


class VigilanceEntity(CoordinatorEntity[VigilanceCoordinator]):
    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION

    def __init__(self, coordinator: VigilanceCoordinator, unique_suffix: str, translation_key: str):
        super().__init__(coordinator)
        entry = coordinator.config_entry
        if entry is None:
            raise RuntimeError("entity without config entry")
        self._attr_unique_id = f"{coordinator.subentry_id}:{unique_suffix}"
        self._attr_translation_key = translation_key
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"vigilance:{coordinator.subentry_id}")},
            name=f"{entry.title} · Vigicrues",
            manufacturer="Vigicrues",
            model="Flood vigilance",
            entry_type=DeviceEntryType.SERVICE,
            configuration_url=VIGICRUES_URL,
        )

    @property
    def available(self) -> bool:
        # Unknown states carry their reason; the entity itself stays available.
        return True


class VigilanceSectionSensor(VigilanceEntity, SensorEntity):
    """Official level of one tracked section; unknown is never green."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = LEVEL_OPTIONS

    def __init__(self, coordinator: VigilanceCoordinator, section: SectionChoice):
        super().__init__(coordinator, f"section:{section.code}", "vigilance_section")
        self._section = section
        self._attr_translation_placeholders = {"section": safe_section_name(section)}

    @property
    def native_value(self) -> str | None:
        return level_name(self.coordinator.section(self._section.code).level)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        state = self.coordinator.section(self._section.code)
        return section_attributes(state, self._section.name, self._section.code)


class VigilanceHighestSensor(VigilanceEntity, SensorEntity):
    """Highest level over the tracked sections."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = LEVEL_OPTIONS

    def __init__(self, coordinator: VigilanceCoordinator):
        super().__init__(coordinator, "highest_level", "vigilance_highest_level")

    @property
    def native_value(self) -> str | None:
        return self.coordinator.highest()[0]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        bulletin = self.coordinator._collection().bulletin
        attributes = {
            "reason": self.coordinator.highest()[1],
            "section_count": len(self.coordinator.sections),
            "bulletin": bulletin.reference if bulletin else None,
            "published_at": _iso(bulletin.published_at) if bulletin else None,
            "official_url": VIGICRUES_URL,
        }
        return {key: value for key, value in attributes.items() if value is not None}


class VigilanceLastSuccessSensor(VigilanceEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: VigilanceCoordinator):
        super().__init__(coordinator, "collection:last_success", "vigilance_last_collection")

    @property
    def native_value(self) -> datetime | None:
        return self.coordinator.data.last_success_at if self.coordinator.data else None


class VigilanceSourceProblem(VigilanceEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: VigilanceCoordinator):
        super().__init__(coordinator, "collection:source_unavailable", "source_unavailable")

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        return None if data is None else not data.succeeded


class VigilanceStaleProblem(VigilanceEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: VigilanceCoordinator):
        super().__init__(coordinator, "collection:stale_data", "stale_data")

    @property
    def is_on(self) -> bool:
        return self.coordinator.stale()


def vigilance_sensors(coordinator: VigilanceCoordinator) -> list[SensorEntity]:
    sensors: list[SensorEntity] = [VigilanceSectionSensor(coordinator, s) for s in coordinator.sections]
    sensors.extend([VigilanceHighestSensor(coordinator), VigilanceLastSuccessSensor(coordinator)])
    return sensors


def vigilance_binary_sensors(coordinator: VigilanceCoordinator) -> list[BinarySensorEntity]:
    return [VigilanceSourceProblem(coordinator), VigilanceStaleProblem(coordinator)]
