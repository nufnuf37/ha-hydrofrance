"""Place entry and VigiEau water-use profiles as subentries (#54).

A ``location`` entry identifies a commune (INSEE code, public name and
department; never coordinates). Each ``restrictions`` subentry stores one
profile: water types declared by the user, VigiEau themes, and the location
sent to VigiEau. Collection and entities live in ``restrictions_ha.py`` (#55). The first
subentry of a new place is either a profile or its flood-vigilance sections
(``vigilance_flow.py``, #58).
"""
from __future__ import annotations

import asyncio
import logging
from typing import TYPE_CHECKING, Any

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api.geo import CommuneCentre, commune_by_code, commune_centres_at, search_communes
from .api.http import ApiError, JsonClient
from .api.vigieau import HOST, PROFILES, WATER_TYPES, RestrictionLookup, VigiEauClient
from .const import (
    LOCATION_ENTRY_TYPE,
    RESTRICTIONS_SUBENTRY_TYPE,
    VIGILANCE_SUBENTRY_TYPE,
)
from .restrictions_profile import (
    DEFAULT_THEMES,
    LookupOutcome,
    PointSource,
    in_force_themes,
    lookup_outcome,
    offered_themes,
    restrictions_data,
    selected_offered,
    type_statuses,
)
from .vigilance_flow import VIGILANCE_TITLE, VIGILANCE_UNIQUE_ID, VigilanceSteps

_LOGGER = logging.getLogger(__name__)
LOOKUP_TIMEOUT = 30
_POINT_CHOICES = (PointSource.COMMUNE_CENTRE.value, PointSource.HOME.value)


def create_vigieau_client(hass) -> VigiEauClient:
    return VigiEauClient(JsonClient(
        async_get_clientsession(hass), allowed_hosts=frozenset({HOST}),
        transport_errors=(aiohttp.ClientError,),
    ))


def create_location_geo_client(hass) -> JsonClient:
    return JsonClient(
        async_get_clientsession(hass), allowed_hosts=frozenset({"geo.api.gouv.fr"}),
        timeout=10, attempts=1, transport_errors=(aiohttp.ClientError,),
    )


def _select(options: list[str], *, translation_key: str, multiple: bool = False) -> SelectSelector:
    return SelectSelector(SelectSelectorConfig(
        options=options, multiple=multiple, translation_key=translation_key,
        mode=SelectSelectorMode.LIST,
    ))


def subentry_title(profile: str) -> str:
    return f"Restrictions · {profile}"


def restrictions_subentry(data: dict[str, Any]) -> dict[str, Any]:
    """A profile as a subentry of a new place."""
    return {
        "subentry_type": RESTRICTIONS_SUBENTRY_TYPE,
        "title": subentry_title(data["profile"]),
        "data": data,
        "unique_id": data["profile"],
    }


def vigilance_subentry(data: dict[str, Any]) -> dict[str, Any]:
    """Flood-vigilance sections as a subentry of a new place."""
    return {
        "subentry_type": VIGILANCE_SUBENTRY_TYPE,
        "title": VIGILANCE_TITLE,
        "data": data,
        "unique_id": VIGILANCE_UNIQUE_ID,
    }


class RestrictionSteps:
    """Profile, water types, point and themes; shared by the entry and subentry flows.

    Subclasses provide ``_place_code`` and ``_finish_restrictions``. Logs carry
    exception types and counts only, never a code or a position.
    """

    if TYPE_CHECKING:  # Provided by the Home Assistant flow class mixed in.
        hass: HomeAssistant

        def async_show_form(self, **kwargs: Any) -> Any: ...

    _place: CommuneCentre | None = None
    _fixed_profile: str | None = None
    _defaults: dict[str, Any]
    _profile: str
    _water_types: list[str]
    _point_source: str
    _point_centre: list[float] | None
    _home: tuple[float, float] | None = None
    _lookup: RestrictionLookup | None

    def _place_code(self) -> str:
        raise NotImplementedError

    async def _finish_restrictions(self, data: dict[str, Any]):
        raise NotImplementedError

    def _profile_taken(self, profile: str) -> bool:
        return False

    async def _probe(self, **location) -> RestrictionLookup:
        async with asyncio.timeout(LOOKUP_TIMEOUT):
            return await create_vigieau_client(self.hass).restrictions(
                profile=self._profile, water_types=tuple(self._water_types), **location,
            )

    async def async_step_restrictions_profile(self, user_input=None):
        defaults = getattr(self, "_defaults", {})
        errors: dict[str, str] = {}
        if user_input is not None:
            profile = self._fixed_profile or user_input["profile"]
            selected = {str(kind).upper() for kind in user_input.get("water_types", ())}
            water_types = [kind for kind in WATER_TYPES if kind in selected]
            if profile not in PROFILES:
                errors["profile"] = "invalid_profile"
            elif not water_types:
                errors["water_types"] = "no_water_type"
            elif self._profile_taken(profile):
                return self.async_abort(reason="profile_already_configured")
            else:
                self._profile, self._water_types = profile, water_types
                try:
                    lookup = await self._probe(commune=self._place_code())
                except (ApiError, TimeoutError, ValueError) as exc:
                    _LOGGER.debug("VigiEau commune lookup failed: %s", type(exc).__name__)
                    errors["base"] = "vigieau_unavailable"
                else:
                    outcome = lookup_outcome(lookup, water_types)
                    _LOGGER.debug("VigiEau commune lookup: %s", outcome.value)
                    if outcome is LookupOutcome.AMBIGUOUS:
                        return await self.async_step_restrictions_point()
                    if outcome is LookupOutcome.UNSUPPORTED:
                        errors["base"] = "restrictions_unsupported_area"
                    else:
                        self._point_source, self._point_centre, self._lookup = (
                            PointSource.COMMUNE.value, None, lookup)
                        self._home = None
                        return await self.async_step_restrictions_themes()
        fields: dict[Any, Any] = {}
        if self._fixed_profile is None:
            fields[vol.Required("profile", default=defaults.get("profile", "particulier"))] = (
                _select(list(PROFILES), translation_key="vigieau_profile"))
        # Selector options must be lower case (hassfest); stored codes stay VigiEau upper case.
        default_types = [str(kind).lower() for kind in defaults.get("water_types", ["AEP"])]
        fields[vol.Required("water_types", default=default_types)] = (
            _select([kind.lower() for kind in WATER_TYPES], translation_key="vigieau_water_type", multiple=True))
        return self.async_show_form(
            step_id="restrictions_profile", data_schema=vol.Schema(fields), errors=errors,
        )

    async def _home_in_commune(self, latitude: float, longitude: float) -> bool:
        """The home position, sent once to API Géo, must lie in the commune."""
        communes = await commune_centres_at(create_location_geo_client(self.hass), latitude, longitude)
        return any(commune.code == self._place_code() for commune in communes)

    async def async_step_restrictions_point(self, user_input=None):
        defaults = getattr(self, "_defaults", {})
        errors: dict[str, str] = {}
        if user_input is not None:
            source = user_input["point_source"]
            point: tuple[float, float] | None = None
            centre: list[float] | None = None
            try:
                if source == PointSource.HOME.value:
                    # Read once: the position checked is the position sent.
                    home = (self.hass.config.latitude, self.hass.config.longitude)
                    if await self._home_in_commune(*home):
                        point = home
                    else:
                        errors["base"] = "home_not_in_commune"
                else:
                    if self._place is None:
                        self._place = await commune_by_code(
                            create_location_geo_client(self.hass), self._place_code())
                    if self._place is None:
                        errors["base"] = "restrictions_unsupported_area"
                    else:
                        point = (self._place.latitude, self._place.longitude)
                        centre = list(point)
            except (ApiError, ValueError) as exc:
                _LOGGER.debug("API Géo lookup failed: %s", type(exc).__name__)
                errors["base"] = "geo_unavailable"
            lookup = None
            if point is not None:
                try:
                    lookup = await self._probe(latitude=point[0], longitude=point[1])
                except (ApiError, TimeoutError, ValueError) as exc:
                    _LOGGER.debug("VigiEau point lookup failed: %s", type(exc).__name__)
                    errors["base"] = "vigieau_unavailable"
            if lookup is not None:
                outcome = lookup_outcome(lookup, self._water_types)
                _LOGGER.debug("VigiEau point lookup: %s", outcome.value)
                if outcome is LookupOutcome.USABLE:
                    self._point_source, self._point_centre, self._lookup = source, centre, lookup
                    self._home = point if source == PointSource.HOME.value else None
                    return await self.async_step_restrictions_themes()
                errors["base"] = (
                    "restrictions_still_ambiguous" if outcome is LookupOutcome.AMBIGUOUS
                    else "restrictions_unsupported_area")
        default = defaults.get("point_source")
        if default not in _POINT_CHOICES:
            default = PointSource.COMMUNE_CENTRE.value
        return self.async_show_form(
            step_id="restrictions_point",
            data_schema=vol.Schema({
                vol.Required("point_source", default=default): _select(
                    list(_POINT_CHOICES), translation_key="vigieau_point_source"),
            }),
            errors=errors,
        )

    async def async_step_restrictions_themes(self, user_input=None):
        defaults = getattr(self, "_defaults", {})
        # A new profile starts from the usual household themes; a stored one
        # keeps exactly its own choice.
        selected = tuple(defaults["themes"]) if "themes" in defaults else DEFAULT_THEMES
        errors: dict[str, str] = {}
        if user_input is not None:
            themes = user_input.get("themes") or []
            if not themes:
                errors["themes"] = "no_theme"
            else:
                try:
                    data = restrictions_data(
                        self._profile, self._water_types, themes, self._point_source, self._point_centre,
                        home=self._home,
                    )
                except ValueError:
                    errors["themes"] = "invalid_theme"
                else:
                    return await self._finish_restrictions(data)
        offered = offered_themes(self._lookup, self._water_types, selected)
        options = [SelectOptionDict(value=item.theme, label=item.theme) for item in offered]
        placeholders = {"in_force": "—", "none": "—", "restricted": "—", "unknown": ", ".join(self._water_types)}
        if self._lookup is not None:
            current = in_force_themes(self._lookup, self._water_types)
            placeholders["in_force"] = ", ".join(sorted(current)) or "—"
            for group, kinds in type_statuses(self._lookup, self._water_types).items():
                placeholders[group] = ", ".join(kinds) or "—"
        return self.async_show_form(
            step_id="restrictions_themes",
            data_schema=vol.Schema({
                vol.Required("themes", default=selected_offered(offered, selected)): SelectSelector(
                    SelectSelectorConfig(options=options, multiple=True, mode=SelectSelectorMode.LIST)),
            }),
            description_placeholders=placeholders,
            errors=errors,
        )


class LocationFlow(RestrictionSteps, VigilanceSteps):
    """Config flow steps: choose the commune, then its first subentry."""

    if TYPE_CHECKING:  # Provided by the Home Assistant config flow mixed in.
        def async_create_entry(self, **kwargs: Any) -> Any: ...

    _location_communes: dict[str, CommuneCentre]

    def _place_code(self) -> str:
        if self._place is None:
            raise RuntimeError("place step reached without a place")
        return self._place.code

    async def async_step_location(self, user_input=None):
        return self.async_show_menu(step_id="location", menu_options=["location_commune", "location_home"])

    async def async_step_location_commune(self, user_input=None):
        errors: dict[str, str] = {}
        if user_input is not None:
            self._location_communes = {}
            try:
                communes = await search_communes(create_location_geo_client(self.hass), user_input["query"])
            except ApiError:
                errors["base"] = "geo_unavailable"
            except ValueError:
                errors["query"] = "invalid_commune_query"
            else:
                if communes:
                    self._location_communes = {commune.code: commune for commune in communes}
                    return await self.async_step_location_selection()
                errors["base"] = "no_communes"
        schema = self.add_suggested_values_to_schema(
            vol.Schema({vol.Required("query"): str}), user_input or {})
        return self.async_show_form(step_id="location_commune", data_schema=schema, errors=errors)

    async def async_step_location_home(self, user_input=None):
        errors: dict[str, str] = {}
        if user_input is not None:
            self._location_communes = {}
            try:
                communes = await commune_centres_at(
                    create_location_geo_client(self.hass),
                    self.hass.config.latitude, self.hass.config.longitude,
                )
            except (ApiError, ValueError) as exc:
                _LOGGER.debug("Home commune lookup failed: %s", type(exc).__name__)
                errors["base"] = "geo_unavailable"
            else:
                if communes:
                    self._location_communes = {commune.code: commune for commune in communes}
                    return await self.async_step_location_selection()
                errors["base"] = "home_outside_france"
        return self.async_show_form(step_id="location_home", data_schema=vol.Schema({}), errors=errors)

    async def async_step_location_selection(self, user_input=None):
        if user_input is not None:
            commune = self._location_communes.get(user_input["commune_code"])
            if commune is not None:
                await self.async_set_unique_id(f"{LOCATION_ENTRY_TYPE}:{commune.code}")
                self._abort_if_unique_id_configured(error="location_already_configured")
                self._place = commune
                return await self.async_step_location_module()
        return self.async_show_form(
            step_id="location_selection",
            data_schema=vol.Schema({vol.Required("commune_code"): vol.In({
                code: f"{commune.name} ({commune.department}) · {code}"
                for code, commune in self._location_communes.items()
            })}),
        )

    async def async_step_location_module(self, user_input=None):
        # First subentry of a new place (#58): HA resolves a menu step by its method.
        return self.async_show_menu(
            step_id="location_module", menu_options=["restrictions_profile", "vigilance_sections"])

    async def _finish_restrictions(self, data: dict[str, Any]):
        return self._create_place(restrictions_subentry(data))

    async def _finish_vigilance(self, data: dict[str, Any]):
        return self._create_place(vigilance_subentry(data))

    def _create_place(self, *subentries: dict[str, Any], **result: Any):
        place = self._place
        if place is None:
            raise RuntimeError("place step reached without a place")
        return self.async_create_entry(
            title=f"{place.name} ({place.department})",
            data={
                "entry_type": LOCATION_ENTRY_TYPE,
                "insee": place.code,
                "name": place.name,
                "department": place.department,
            },
            subentries=list(subentries),
            **result,
        )


class RestrictionsSubentryFlow(RestrictionSteps, config_entries.ConfigSubentryFlow):
    """Add or reconfigure one VigiEau profile of a place."""

    def _place_code(self) -> str:
        return self._get_entry().data["insee"]

    def _profile_taken(self, profile: str) -> bool:
        if self.source == config_entries.SOURCE_RECONFIGURE:
            return False
        return any(
            subentry.subentry_type == RESTRICTIONS_SUBENTRY_TYPE and subentry.unique_id == profile
            for subentry in self._get_entry().subentries.values()
        )

    async def async_step_user(self, user_input=None):
        self._defaults = {}
        return await self.async_step_restrictions_profile()

    async def async_step_reconfigure(self, user_input=None):
        subentry = self._get_reconfigure_subentry()
        self._defaults = dict(subentry.data)
        # The profile is the identity of the subentry: it cannot change.
        self._fixed_profile = subentry.data["profile"]
        return await self.async_step_restrictions_profile()

    async def _finish_restrictions(self, data: dict[str, Any]):
        if self.source == config_entries.SOURCE_RECONFIGURE:
            from .restrictions_ha import delete_profile_issues

            entry, subentry = self._get_entry(), self._get_reconfigure_subentry()
            # The flow has just checked the commune (and the home) again.
            delete_profile_issues(self.hass, entry.entry_id, subentry.subentry_id)
            if dict(subentry.data) == data:
                # Unchanged data fires no update listener; the profile must
                # still restart with the home position just checked.
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
            return self.async_update_and_abort(entry, subentry, data=data)
        if self._profile_taken(data["profile"]):
            # Another flow added this profile meanwhile.
            return self.async_abort(reason="profile_already_configured")
        return self.async_create_entry(
            title=subentry_title(data["profile"]), data=data, unique_id=data["profile"],
        )
