"""The "my home" flow (#246): the usual modules of a home in one path.

The user ticks the modules to follow. The searches start from the Home
Assistant home location and run in parallel behind a progress step, then one
summary offers the results of each module. The nearest groundwater and river
stations are preselected; a distribution network only when it is the only
one of the town; a flood-vigilance section never, since the nearest section
is not necessarily the one that floods the home. The flow then creates the
same entries and subentries as the expert flows: it creates one entry itself
and hands the others to ``async_step_import``. Anything already set up is
skipped.

Where the home location goes: Hub'Eau (groundwater and river stations around
it) and API Géo (its town). VigiEau, the distribution-network file and Sandre
only receive the town or its public centre, unless the user picks the home
position when the town spans several restriction zones (``restrictions_point``,
as in the expert flow). Nothing of the home location is stored, and logs carry
exception types and counts only.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import date
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api.geo import CommuneCentre, commune_centres_at
from .api.http import ApiError
from .api.hydrometry import HydrometricStation
from .api.piezometry import Station, StationReference
from .api.udi import NetworkLink
from .api.vigieau import RestrictionLookup
from .const import (
    DOMAIN,
    LOCATION_ENTRY_TYPE,
    RESTRICTIONS_SUBENTRY_TYPE,
    VIGILANCE_SUBENTRY_TYPE,
)
from .home_discovery import (
    DISCOVERY_TIMEOUT,
    HYDROMETRY_DISCOVERY_TIMEOUT,
    VIGILANCE_LOOKUP_TIMEOUT,
    EntrySpec,
    Found,
    deadline_in,
    find_groundwater_stations,
    find_river_stations,
    find_vigilance_sections,
    groundwater_entry,
    load_vigicrues_referential,
    nearest_groundwater,
    river_entry,
)
from .hydrometry_flow import create_hydrometry_client
from .location_flow import (
    LocationFlow,
    create_location_geo_client,
    restrictions_subentry,
    vigilance_subentry,
)
from .restrictions_profile import (
    DEFAULT_THEMES,
    LookupOutcome,
    PointSource,
    lookup_outcome,
    offered_themes,
    restrictions_data,
    selected_offered,
)
from .runtime import create_client
from .udi_flow import find_udi_networks, udi_entry, udi_network_label, udi_networks_data
from .vigilance_flow import create_sandre_client, create_vigicrues_client
from .vigilance_sections import (
    MAX_SECTIONS,
    ORIGIN_PROPOSED,
    Candidate,
    SectionChoice,
    candidate_label,
    vigilance_data,
)

_LOGGER = logging.getLogger(__name__)
# Marks the entries the "my home" flow hands to ``async_step_import``.
HOME_BUNDLE = "home_bundle"
MODULES = ("groundwater", "river", "udi", "restrictions", "vigilance")
PLACE_MODULES = frozenset({"udi", "restrictions", "vigilance"})
HOME_RADIUS_KM = 20  # The default radius of the expert searches.
HOME_CHOICES = 5  # Stations offered per module in the summary.
GEO_TIMEOUT = 30
UDI_TIMEOUT = 60  # Both editions tried share it.
ADD, SKIP = "add", "skip"
# The usual household profile of the expert flow (#246 lot B).
HOME_PROFILE, HOME_WATER_TYPES = "particulier", ["AEP"]


@dataclass
class HomeSearch:
    """What the searches found; ``errors`` holds the error key of a module."""

    place: CommuneCentre | None = None
    errors: dict[str, str] = field(default_factory=dict)
    groundwater: Found[Station | StationReference] = field(default_factory=Found)
    rivers: Found[HydrometricStation] = field(default_factory=Found)
    networks: dict[str, list[NetworkLink]] = field(default_factory=dict)
    edition_year: int = 0
    lookup: RestrictionLookup | None = None
    outcome: LookupOutcome | None = None
    referential: dict[str, str] = field(default_factory=dict)
    sections: dict[str, Candidate] = field(default_factory=dict)


@dataclass
class HomePlan:
    """What the user kept in the summary."""

    entries: list[EntrySpec] = field(default_factory=list)
    restrictions: dict[str, Any] | None = None
    vigilance: dict[str, Any] | None = None
    ask_point: bool = False


def _home_error(error: str) -> str:
    """The summary has no radius, manual code or retry field: generic messages."""
    if error in ("no_stations", "no_recent_stations", "no_section_nearby"):
        return "my_home_nothing_found"
    return "my_home_search_failed"


def _codes(value: Any) -> list[str]:
    """Codes of a multiple choice; "skip" (an unavailable module) is none."""
    if isinstance(value, (list, tuple)):
        return list(dict.fromkeys(str(code) for code in value))
    if isinstance(value, str) and value not in ("", SKIP):
        return [value]
    return []


def _kept(values: dict[str, Any], module: str, offered: list[str], followed: bool = False) -> str:
    """The value sent before an error if still offered, else the default.

    The default is the first offer, or "skip" when a nearby station of the
    module is already followed: running the flow again adds nothing by itself.
    """
    value = values.get(module)
    if value == SKIP or value in offered:
        return value
    return SKIP if followed else offered[0]


def _single(options: list[SelectOptionDict]) -> SelectSelector:
    # "skip" (and "add") are translated; station labels are shown as they are.
    return SelectSelector(SelectSelectorConfig(
        options=[*options, SelectOptionDict(value=SKIP, label=SKIP)],
        translation_key="my_home_choice", mode=SelectSelectorMode.LIST,
    ))


def _multiple(options: list[SelectOptionDict]) -> SelectSelector:
    return SelectSelector(SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST))


class MyHomeFlow(LocationFlow):
    """Config flow steps ``my_home``, ``my_home_search`` and ``my_home_summary``."""

    if TYPE_CHECKING:  # Provided by the Home Assistant config flow mixed in.
        async def async_set_unique_id(self, unique_id: str | None = None, **kwargs: Any) -> Any: ...
        def async_abort(self, **kwargs: Any) -> Any: ...
        def async_show_progress(self, **kwargs: Any) -> Any: ...
        def async_show_progress_done(self, **kwargs: Any) -> Any: ...

    _home_modules: frozenset[str] = frozenset()
    _home_task: asyncio.Task[None] | None = None
    _home_search: HomeSearch | None = None
    _home_plan: HomePlan | None = None

    async def _async_create_spec(self, spec, **result):
        await self.async_set_unique_id(spec.unique_id)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=spec.title, data=dict(spec.data), **result)

    def _configured(self, unique_id: str) -> bool:
        return self.hass.config_entries.async_entry_for_domain_unique_id(DOMAIN, unique_id) is not None

    # --- Steps -------------------------------------------------------------------

    async def async_step_my_home(self, user_input=None):
        errors: dict[str, str] = {}
        if user_input is not None:
            modules = frozenset(module for module in MODULES if user_input.get(module))
            if modules:
                self._home_modules, self._home_task = modules, None
                self._home_search = self._home_plan = None
                return await self.async_step_my_home_search()
            errors["base"] = "my_home_no_module"
        values = user_input or {}
        return self.async_show_form(
            step_id="my_home",
            data_schema=vol.Schema({
                vol.Optional(module, default=values.get(module, True)): bool for module in MODULES
            }),
            errors=errors,
        )

    async def async_step_my_home_search(self, user_input=None):
        if self._home_task is None:
            # Not eager: the first answer is always the progress step.
            self._home_task = self.hass.async_create_task(self._home_run(), eager_start=False)
        if not self._home_task.done():
            return self.async_show_progress(
                step_id="my_home_search", progress_action="my_home_search", progress_task=self._home_task,
            )
        if self._home_task.cancelled() or self._home_task.exception() is not None:
            # Unexpected: each search is guarded. Retrieved here, never logged.
            return self.async_abort(reason="my_home_search_failed")
        return self.async_show_progress_done(next_step_id="my_home_summary")

    async def async_step_my_home_summary(self, user_input=None):
        errors: dict[str, str] = {}
        if user_input is not None:
            plan = self._home_selection(user_input, errors)
            if not errors:
                self._home_plan = plan
                if plan.ask_point:
                    # Same question as the expert flow, then its themes step.
                    self._place = self._home_found().place
                    self._defaults = {}
                    self._profile, self._water_types = HOME_PROFILE, list(HOME_WATER_TYPES)
                    return await self.async_step_restrictions_point()
                return await self._home_create()
        return self._home_summary_form(user_input, errors)

    async def _finish_restrictions(self, data: dict[str, Any]):
        if self._home_plan is None:
            return await super()._finish_restrictions(data)
        self._home_plan.restrictions = data
        return await self._home_create()

    # --- Searches ----------------------------------------------------------------

    def _home_found(self) -> HomeSearch:
        if self._home_search is None:
            raise RuntimeError("summary reached without a search")
        return self._home_search

    async def _home_run(self) -> None:
        search = self._home_search = HomeSearch()
        latitude, longitude = self.hass.config.latitude, self.hass.config.longitude
        jobs = []
        if "groundwater" in self._home_modules:
            jobs.append(self._guarded(search, {"groundwater"}, self._home_groundwater(search, latitude, longitude)))
        if "river" in self._home_modules:
            jobs.append(self._guarded(search, {"river"}, self._home_rivers(search, latitude, longitude)))
        if self._home_modules & PLACE_MODULES:
            jobs.append(self._guarded(
                search, self._home_modules & PLACE_MODULES, self._home_place(search, latitude, longitude)))
        await asyncio.gather(*jobs)

    @staticmethod
    async def _guarded(search: HomeSearch, modules: set[str] | frozenset[str], job) -> None:
        """An unexpected failure marks its modules; it never stops the other searches."""
        try:
            await job
        except Exception as exc:  # Any failure of one module.
            _LOGGER.debug("Home search failed: %s", type(exc).__name__)
            for module in modules:
                search.errors.setdefault(module, "my_home_search_failed")

    async def _home_groundwater(self, search: HomeSearch, latitude: float, longitude: float) -> None:
        try:
            found = await find_groundwater_stations(
                create_client(self.hass), latitude, longitude, HOME_RADIUS_KM,
                deadline=deadline_in(DISCOVERY_TIMEOUT),
            )
        except (ApiError, TimeoutError, ValueError) as exc:
            _LOGGER.debug("Home groundwater search failed: %s", type(exc).__name__)
            search.errors["groundwater"] = "my_home_search_failed"
            return
        search.groundwater = found
        if found.error is not None:
            search.errors["groundwater"] = _home_error(found.error)

    async def _home_rivers(self, search: HomeSearch, latitude: float, longitude: float) -> None:
        try:
            found = await find_river_stations(
                create_hydrometry_client(self.hass), latitude, longitude, HOME_RADIUS_KM,
                deadline=deadline_in(HYDROMETRY_DISCOVERY_TIMEOUT),
            )
        except (ApiError, TimeoutError, ValueError) as exc:
            _LOGGER.debug("Home river search failed: %s", type(exc).__name__)
            search.errors["river"] = "my_home_search_failed"
            return
        search.rivers = found
        if found.error is not None:
            search.errors["river"] = _home_error(found.error)

    async def _home_place(self, search: HomeSearch, latitude: float, longitude: float) -> None:
        modules = self._home_modules & PLACE_MODULES
        try:
            async with asyncio.timeout(GEO_TIMEOUT):
                communes = await commune_centres_at(create_location_geo_client(self.hass), latitude, longitude)
        except (ApiError, TimeoutError, ValueError) as exc:
            _LOGGER.debug("Home town lookup failed: %s", type(exc).__name__)
            search.errors.update(dict.fromkeys(modules, "geo_unavailable"))
            return
        if not communes:
            search.errors.update(dict.fromkeys(modules, "home_outside_france"))
            return
        if len(communes) > 1:
            # On a town boundary: the expert place flow asks; never guess here.
            _LOGGER.debug("Home location on %d towns", len(communes))
            search.errors.update(dict.fromkeys(modules, "my_home_several_towns"))
            return
        search.place = place = communes[0]
        jobs = []
        if "udi" in modules:
            jobs.append(self._guarded(search, {"udi"}, self._home_networks(search, place)))
        if "restrictions" in modules:
            jobs.append(self._guarded(search, {"restrictions"}, self._home_restrictions(search, place)))
        if "vigilance" in modules:
            jobs.append(self._guarded(search, {"vigilance"}, self._home_sections(search, place)))
        await asyncio.gather(*jobs)

    async def _home_networks(self, search: HomeSearch, place: CommuneCentre) -> None:
        # The edition of the year may not be published yet in January.
        deadline = deadline_in(UDI_TIMEOUT)
        year = date.today().year
        failed = False
        for edition in (year, year - 1):
            try:
                async with asyncio.timeout_at(deadline):
                    links = await find_udi_networks(self.hass, place.code, edition)
            except TimeoutError:
                _LOGGER.debug("Home network search failed: TimeoutError")
                search.errors["udi"] = "my_home_search_failed"
                return
            except (ApiError, ValueError) as exc:
                _LOGGER.debug("Home network search failed: %s", type(exc).__name__)
                failed = True
                continue
            if links:
                search.networks, search.edition_year = links, edition
                return
        search.errors["udi"] = "my_home_search_failed" if failed else "my_home_nothing_found"

    async def _home_restrictions(self, search: HomeSearch, place: CommuneCentre) -> None:
        # The town code only; a point is asked for later if VigiEau needs one.
        self._profile, self._water_types = HOME_PROFILE, list(HOME_WATER_TYPES)
        try:
            lookup = await self._probe(commune=place.code)
        except (ApiError, TimeoutError, ValueError) as exc:
            _LOGGER.debug("Home VigiEau lookup failed: %s", type(exc).__name__)
            search.errors["restrictions"] = "my_home_search_failed"
            return
        outcome = lookup_outcome(lookup, list(HOME_WATER_TYPES))
        _LOGGER.debug("Home VigiEau lookup: %s", outcome.value)
        if outcome is LookupOutcome.UNSUPPORTED:
            search.errors["restrictions"] = "restrictions_unsupported_area"
            return
        search.lookup, search.outcome = lookup, outcome

    async def _home_sections(self, search: HomeSearch, place: CommuneCentre) -> None:
        referential = await load_vigicrues_referential(
            create_vigicrues_client(self.hass), deadline=deadline_in(VIGILANCE_LOOKUP_TIMEOUT),
        )
        if referential is None:
            search.errors["vigilance"] = "my_home_search_failed"
            return
        found = await find_vigilance_sections(
            referential, create_sandre_client(self.hass), place,
            deadline=deadline_in(VIGILANCE_LOOKUP_TIMEOUT),
        )
        search.referential, search.sections = referential, found.candidates
        if found.error is not None:
            search.errors["vigilance"] = _home_error(found.error)

    # --- Summary -----------------------------------------------------------------

    def _place_entry(self) -> config_entries.ConfigEntry | None:
        place = self._home_found().place
        if place is None:
            return None
        return self.hass.config_entries.async_entry_for_domain_unique_id(
            DOMAIN, f"{LOCATION_ENTRY_TYPE}:{place.code}")

    def _home_status(self, module: str) -> str | None:
        """Why a module offers nothing: already set up, or its search error."""
        search = self._home_found()
        place = search.place
        if module in ("groundwater", "river"):
            found: dict[str, Any] = dict(search.groundwater.items if module == "groundwater" else search.rivers.items)
            offer = self._groundwater_offer() if module == "groundwater" else self._river_offer()
            if found and not offer:  # Every usable station is already set up.
                return "my_home_already_configured"
            if module in search.errors:
                return search.errors[module]
            return None if offer else "my_home_nothing_found"
        if module == "udi" and place is not None and self._configured(f"udi:{place.code}"):
            return "my_home_already_configured"
        if module in ("restrictions", "vigilance") and (entry := self._place_entry()) is not None:
            # One place per town: a missing module is added from its entry.
            types = {subentry.subentry_type for subentry in entry.subentries.values()}
            wanted = RESTRICTIONS_SUBENTRY_TYPE if module == "restrictions" else VIGILANCE_SUBENTRY_TYPE
            return "my_home_already_configured" if wanted in types else "my_home_place_exists"
        if module in search.errors:
            return search.errors[module]
        if (
            (module == "udi" and not search.networks)
            or (module == "restrictions" and search.lookup is None)
            or (module == "vigilance" and not search.sections)
        ):
            return "my_home_search_failed"
        return None

    def _followed(self, module: str) -> bool:
        """Whether a station found for this module is already set up."""
        search = self._home_found()
        if module == "groundwater":
            return any(self._configured(groundwater_entry(s).unique_id) for s in search.groundwater.items.values())
        return any(self._configured(river_entry(s).unique_id) for s in search.rivers.items.values())

    def _groundwater_offer(self) -> list[Station]:
        """The nearest stations not set up yet."""
        stations = nearest_groundwater(self._home_found().groundwater.items.values())
        return [s for s in stations if not self._configured(groundwater_entry(s).unique_id)][:HOME_CHOICES]

    def _river_offer(self) -> list[HydrometricStation]:
        """The nearest stations not set up yet; an unknown distance comes last."""
        stations = sorted(
            self._home_found().rivers.items.values(),
            key=lambda s: (s.distance_km is None, s.distance_km or 0, s.code_station),
        )
        return [s for s in stations if not self._configured(river_entry(s).unique_id)][:HOME_CHOICES]

    def _home_summary_form(self, user_input, errors: dict[str, str]):
        search = self._home_found()
        values = user_input or {}
        shown = dict(errors)
        fields: dict[Any, Any] = {}
        for module in MODULES:
            if module not in self._home_modules:
                continue
            status = self._home_status(module)
            if status is not None:
                fields[vol.Required(module, default=SKIP)] = _single([])
                shown.setdefault(module, status)
            elif module == "groundwater":
                stations = self._groundwater_offer()
                fields[vol.Required(module, default=_kept(
                    values, module, [s.bss_id for s in stations], self._followed(module)))] = _single([
                    SelectOptionDict(value=s.bss_id, label=search.groundwater.labels[s.bss_id]) for s in stations
                ])
            elif module == "river":
                rivers = self._river_offer()
                fields[vol.Required(module, default=_kept(
                    values, module, [s.code_station for s in rivers], self._followed(module)))] = _single([
                    SelectOptionDict(value=s.code_station, label=search.rivers.labels[s.code_station])
                    for s in rivers
                ])
            elif module == "udi":
                # The home does not tell which network serves it, unless there is one.
                default = list(search.networks) if len(search.networks) == 1 else []
                fields[vol.Optional(module, default=_codes(values.get(module, default)))] = _multiple([
                    SelectOptionDict(value=code, label=udi_network_label(code, links))
                    for code, links in search.networks.items()
                ])
            elif module == "restrictions":
                fields[vol.Required(module, default=_kept(values, module, [ADD]))] = _single([
                    SelectOptionDict(value=ADD, label=ADD)
                ])
            else:
                # Never preselected: nearness is only a hint (vigilance_flow.py).
                fields[vol.Optional(module, default=_codes(values.get(module)))] = _multiple([
                    SelectOptionDict(value=code, label=candidate_label(candidate))
                    for code, candidate in search.sections.items()
                ])
        place = search.place
        return self.async_show_form(
            step_id="my_home_summary",
            data_schema=vol.Schema(fields),
            description_placeholders={
                "town": f"{place.name} ({place.department})" if place is not None else "—",
                "radius": str(HOME_RADIUS_KM), "max": str(MAX_SECTIONS),
            },
            errors=shown,
        )

    def _home_selection(self, user_input: dict[str, Any], errors: dict[str, str]) -> HomePlan:
        search = self._home_found()
        plan = HomePlan()
        offered = {
            module for module in MODULES
            if module in self._home_modules and self._home_status(module) is None
        }
        if "groundwater" in offered and user_input.get("groundwater", SKIP) != SKIP:
            stations = {s.bss_id: s for s in self._groundwater_offer()}
            if (station := stations.get(user_input["groundwater"])) is None:
                errors["groundwater"] = "invalid_station"
            else:
                plan.entries.append(groundwater_entry(station))
        if "river" in offered and user_input.get("river", SKIP) != SKIP:
            rivers = {s.code_station: s for s in self._river_offer()}
            if (river := rivers.get(user_input["river"])) is None:
                errors["river"] = "invalid_station"
            else:
                plan.entries.append(river_entry(river))
        if "udi" in offered and search.place is not None:
            selected = _codes(user_input.get("udi"))
            if any(code not in search.networks for code in selected):
                errors["udi"] = "udi_choose_networks"
            elif selected:
                plan.entries.append(udi_entry(
                    search.place.code, search.edition_year, udi_networks_data(search.networks, selected),
                ))
        if "restrictions" in offered and user_input.get("restrictions") == ADD:
            if search.outcome is LookupOutcome.AMBIGUOUS:
                plan.ask_point = True
            else:
                # The town code alone, with the themes the expert flow proposes first.
                themes = selected_offered(
                    offered_themes(search.lookup, list(HOME_WATER_TYPES), DEFAULT_THEMES), DEFAULT_THEMES)
                try:
                    plan.restrictions = restrictions_data(
                        HOME_PROFILE, list(HOME_WATER_TYPES), themes, PointSource.COMMUNE.value)
                except ValueError:
                    errors["restrictions"] = "invalid_theme"
        if "vigilance" in offered:
            codes = _codes(user_input.get("vigilance"))
            if any(code not in search.sections or code not in search.referential for code in codes):
                errors["vigilance"] = "unknown_section"
            elif len(codes) > MAX_SECTIONS:
                errors["vigilance"] = "too_many_sections"
            elif codes:
                try:
                    plan.vigilance = vigilance_data([
                        SectionChoice(code, search.referential[code], ORIGIN_PROPOSED) for code in codes
                    ])
                except ValueError:
                    errors["vigilance"] = "unknown_section"
        return plan

    # --- Creation ----------------------------------------------------------------

    async def _home_create(self):
        """Create what is new: the place itself when it has a subentry, the rest by import."""
        plan, place = self._home_plan, self._home_found().place
        if plan is None:
            raise RuntimeError("creation reached without a plan")
        entries = [spec for spec in plan.entries if not self._configured(spec.unique_id)]
        subentries = []
        if place is not None and not self._configured(f"{LOCATION_ENTRY_TYPE}:{place.code}"):
            if plan.restrictions is not None:
                subentries.append(restrictions_subentry(plan.restrictions))
            if plan.vigilance is not None:
                subentries.append(vigilance_subentry(plan.vigilance))
        if not entries and not subentries:
            return self.async_abort(reason="my_home_nothing_new")
        own = None if subentries else entries.pop(0)
        # Reserve the entry this flow creates before the imports run.
        if own is not None:
            await self.async_set_unique_id(own.unique_id)
            self._abort_if_unique_id_configured()
        elif place is not None:
            await self.async_set_unique_id(f"{LOCATION_ENTRY_TYPE}:{place.code}")
            self._abort_if_unique_id_configured(error="location_already_configured")
        failed = 0
        for spec in entries:
            try:
                result = await self.hass.config_entries.flow.async_init(
                    DOMAIN, context={"source": config_entries.SOURCE_IMPORT}, data={HOME_BUNDLE: spec},
                )
            except Exception as exc:  # One import never stops the others.
                _LOGGER.debug("Home import failed: %s", type(exc).__name__)
                failed += 1
                continue
            if result["type"] is not FlowResultType.CREATE_ENTRY and result.get("reason") != "already_configured":
                failed += 1
        result_text: dict[str, Any] = {}
        if failed:
            # Counts only; the entries created stay, the others can be added from the menu.
            _LOGGER.warning("My home: %d of %d entries could not be created", failed, len(entries))
            result_text = {"description": "my_home_partial", "description_placeholders": {"failed": str(failed)}}
        if own is not None:
            return await self._async_create_spec(own, **result_text)
        if place is None:  # Unreachable: subentries need a place.
            raise RuntimeError("place creation reached without a place")
        self._abort_if_unique_id_configured(error="location_already_configured")
        self._place = place
        return self._create_place(*subentries, **result_text)
