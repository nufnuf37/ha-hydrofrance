"""Flood-vigilance sections of a place, as a ``vigilance`` subentry (#58).

Candidates come from the official section traces (Sandre WFS) within 10 km
of the public commune centre and from the Vigicrues reference list; nearness
is only a hint, so nothing is selected automatically and any section of the
reference list can be typed. Nothing is stored before the reference list has
confirmed every section: a Vigicrues failure stops the flow. Entities and
collection come with #59.

Privacy: the public commune centre is sent to the Sandre only to search; it
is never stored. Logs carry exception types and counts only.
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

from .api.geo import CommuneCentre, commune_by_code
from .api.http import ApiError, JsonClient
from .api.sandre_vic import HOST as SANDRE_HOST
from .api.sandre_vic import SandreVicClient
from .api.vigicrues import HOST as VIGICRUES_HOST
from .api.vigicrues import VigicruesClient
from .const import VIGILANCE_SUBENTRY_TYPE
from .vigilance_sections import (
    MAX_SECTIONS,
    ORIGIN_MANUAL,
    ORIGIN_PROPOSED,
    SEARCH_RADIUS_KM,
    Candidate,
    SectionChoice,
    candidate_label,
    parse_manual_codes,
    rank_candidates,
    search_box,
    stored_sections,
    vigilance_data,
)

_LOGGER = logging.getLogger(__name__)
LOOKUP_TIMEOUT = 30
VIGILANCE_TITLE = "Vigilance crues"
VIGILANCE_UNIQUE_ID = "vigilance"


def create_vigicrues_client(hass) -> VigicruesClient:
    return VigicruesClient(JsonClient(
        async_get_clientsession(hass), allowed_hosts=frozenset({VIGICRUES_HOST}),
        transport_errors=(aiohttp.ClientError,),
    ))


def create_sandre_client(hass) -> SandreVicClient:
    return SandreVicClient(JsonClient(
        async_get_clientsession(hass), allowed_hosts=frozenset({SANDRE_HOST}),
        attempts=2, transport_errors=(aiohttp.ClientError,),
    ))


class VigilanceSteps:
    """The ``vigilance_sections`` step, shared by the entry and subentry flows.

    Subclasses provide ``_place_code`` and ``_finish_vigilance``; the entry
    flow also sets ``_place`` (the commune just chosen).
    """

    if TYPE_CHECKING:  # Provided by the Home Assistant flow class mixed in.
        hass: HomeAssistant

        def async_show_form(self, **kwargs: Any) -> Any: ...

    _place: CommuneCentre | None = None
    _kept: list[SectionChoice] | None = None
    _candidates: dict[str, Candidate] | None = None
    _referential: dict[str, str] | None = None
    _search_error: str | None = None

    def _place_code(self) -> str:
        raise NotImplementedError

    async def _finish_vigilance(self, data: dict[str, Any]):
        raise NotImplementedError

    async def _load_referential(self) -> None:
        try:
            async with asyncio.timeout(LOOKUP_TIMEOUT):
                self._referential = await create_vigicrues_client(self.hass).sections()
        except (ApiError, TimeoutError, ValueError) as exc:
            _LOGGER.debug("Vigicrues reference list failed: %s", type(exc).__name__)
            self._referential = None

    async def _centre(self) -> CommuneCentre | None:
        if self._place is not None and self._place.code == self._place_code():
            return self._place
        from .location_flow import create_location_geo_client

        return await commune_by_code(create_location_geo_client(self.hass), self._place_code())

    async def _search(self) -> None:
        """Candidates within the radius; any failure leaves the manual field."""
        self._candidates, self._search_error = {}, None
        await self._load_referential()
        if self._referential is None:
            self._search_error = "vigicrues_unavailable"
            return
        try:
            async with asyncio.timeout(LOOKUP_TIMEOUT):
                centre = await self._centre()
                if centre is None:
                    self._search_error = "section_search_unavailable"
                    return
                box = search_box(centre.latitude, centre.longitude)
                traces = await create_sandre_client(self.hass).sections_in_box(*box)
        except (ApiError, TimeoutError, ValueError) as exc:
            _LOGGER.debug("Section search failed: %s", type(exc).__name__)
            self._search_error = "section_search_unavailable"
            return
        ranking = rank_candidates(traces.sections, centre.latitude, centre.longitude, self._referential)
        _LOGGER.debug("Section search: %d candidates, %d outside, %d unreferenced, %d dropped",
                      len(ranking.candidates), ranking.outside, ranking.unreferenced, traces.dropped)
        self._candidates = {c.code: c for c in ranking.candidates}
        if not self._candidates:
            self._search_error = "no_section_nearby"

    def _choices(self, user_input: dict[str, Any], errors: dict[str, str]) -> list[SectionChoice]:
        referential = self._referential or {}
        candidates = self._candidates or {}
        kept = {choice.code: choice for choice in self._kept or ()}
        try:
            manual = parse_manual_codes(user_input.get("manual_codes"))
        except ValueError:
            errors["manual_codes"] = "invalid_section_code"
            return []
        choices: list[SectionChoice] = []
        for code in dict.fromkeys(user_input.get("sections") or ()):
            if code in referential and (code in candidates or code in kept):
                # A followed section keeps its origin, even if it is nearby now.
                origin = kept[code].origin if code in kept else ORIGIN_PROPOSED
                choices.append(SectionChoice(code, referential[code], origin))
            elif code in kept:
                # A followed section that left the reference list is not kept silently.
                errors["sections"] = "unknown_section"
        chosen = {choice.code for choice in choices}
        for code in manual:
            if code not in referential:
                errors["manual_codes"] = "unknown_section"
            elif code not in chosen:
                choices.append(SectionChoice(code, referential[code], ORIGIN_MANUAL))
                chosen.add(code)
        return choices

    async def async_step_vigilance_sections(self, user_input=None):
        errors: dict[str, str] = {}
        if self._candidates is None or (user_input is not None and self._referential is None):
            # First display, or Vigicrues was down when the form was shown:
            # search (again) and show the candidates before accepting anything.
            await self._search()
            if self._search_error is not None:
                errors["base"] = self._search_error
            return self._show_sections(user_input, errors)
        if user_input is None:
            if self._search_error is not None:
                errors["base"] = self._search_error
            return self._show_sections(user_input, errors)
        choices = self._choices(user_input, errors)
        if not errors:
            if not choices:
                errors["base"] = "no_section"
            elif len(choices) > MAX_SECTIONS:
                errors["base"] = "too_many_sections"
            else:
                return await self._finish_vigilance(vigilance_data(choices))
        return self._show_sections(user_input, errors)

    def _show_sections(self, user_input, errors: dict[str, str]):
        options = [SelectOptionDict(value=c.code, label=candidate_label(c))
                   for c in (self._candidates or {}).values()]
        offered = {option["value"] for option in options}
        for choice in self._kept or ():
            if choice.code not in offered:
                options.append(SelectOptionDict(value=choice.code, label=f"{choice.code} · {choice.name}"))
        fields: dict[Any, Any] = {}
        if options:
            selected = (user_input or {}).get("sections")
            if selected is None:
                selected = [choice.code for choice in self._kept or ()]
            fields[vol.Optional("sections", default=list(selected))] = SelectSelector(SelectSelectorConfig(
                options=options, multiple=True, mode=SelectSelectorMode.LIST))
        fields[vol.Optional("manual_codes", default=(user_input or {}).get("manual_codes", ""))] = str
        return self.async_show_form(
            step_id="vigilance_sections",
            data_schema=vol.Schema(fields),
            description_placeholders={
                "radius": f"{SEARCH_RADIUS_KM:g}", "count": str(len(self._candidates or {})),
                "max": str(MAX_SECTIONS),
            },
            errors=errors,
        )


def _vigilance_subentries(entry) -> list[config_entries.ConfigSubentry]:
    return [s for s in entry.subentries.values() if s.subentry_type == VIGILANCE_SUBENTRY_TYPE]


class VigilanceSubentryFlow(VigilanceSteps, config_entries.ConfigSubentryFlow):
    """Add or reconfigure the flood-vigilance sections of a place."""

    def _place_code(self) -> str:
        return self._get_entry().data["insee"]

    async def async_step_user(self, user_input=None):
        if _vigilance_subentries(self._get_entry()):
            return self.async_abort(reason="vigilance_already_configured")
        self._kept = []
        return await self.async_step_vigilance_sections()

    async def async_step_reconfigure(self, user_input=None):
        self._kept = stored_sections(self._get_reconfigure_subentry().data)
        return await self.async_step_vigilance_sections()

    async def _finish_vigilance(self, data: dict[str, Any]):
        entry = self._get_entry()
        if self.source == config_entries.SOURCE_RECONFIGURE:
            subentry = self._get_reconfigure_subentry()
            if dict(subentry.data) == data:
                # Unchanged data fires no update listener.
                self.hass.config_entries.async_schedule_reload(entry.entry_id)
            return self.async_update_and_abort(entry, subentry, data=data)
        if _vigilance_subentries(entry):
            # Another flow added it meanwhile.
            return self.async_abort(reason="vigilance_already_configured")
        return self.async_create_entry(title=VIGILANCE_TITLE, data=data, unique_id=VIGILANCE_UNIQUE_ID)
