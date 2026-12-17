"""Graphical station discovery with bounded telemetry qualification."""
from __future__ import annotations

import asyncio
import logging
import re
from datetime import datetime, timedelta, timezone

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.selector import DateSelector

from .api.bdlisa import fetch_bdlisa_log
from .api.geo import CommuneCentre, search_communes
from .api.http import ApiError, RateLimited
from .api.piezometry import Station, StationReference
from .const import (
    CONF_ADES_TRENDS,
    CONF_SCAN_INTERVAL_MINUTES,
    CONF_STALE_HOURS,
    DEFAULT_GROUNDWATER_STALE_HOURS,
    DEFAULT_SCAN_INTERVAL_MINUTES,
    DOMAIN,
    MAX_SCAN_INTERVAL_MINUTES,
    MAX_STALE_HOURS,
    MIN_SCAN_INTERVAL_MINUTES,
    MIN_STALE_HOURS,
)
from .historical_import import ImportRange
from .history_ha import HistoryJobs
from .runtime import create_bdlisa_client, create_client, create_geo_client

from .const import HYDROMETRY_ENTRY_TYPE, LOCATION_ENTRY_TYPE, RESTRICTIONS_SUBENTRY_TYPE, VIGILANCE_SUBENTRY_TYPE
from .hydrometry_flow import HydrometryOptionsFlow, RiverStationFlow
from .location_flow import LocationFlow, RestrictionsSubentryFlow
from .udi_flow import DistributionNetworkFlow, DistributionNetworkOptionsFlow, UDI_ENTRY_TYPE
from .vigilance_flow import VigilanceSubentryFlow

MAX_PROBES = 24
DISCOVERY_TIMEOUT = 90
_LOGGER = logging.getLogger(__name__)


class HydroFranceConfigFlow(
    RiverStationFlow, DistributionNetworkFlow, LocationFlow, config_entries.ConfigFlow, domain=DOMAIN
):
    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        if config_entry.data.get("entry_type") == UDI_ENTRY_TYPE:
            return DistributionNetworkOptionsFlow()
        if config_entry.data.get("entry_type") == HYDROMETRY_ENTRY_TYPE:
            return HydrometryOptionsFlow()
        return HydroFranceOptionsFlow()

    @classmethod
    @callback
    def async_supports_options_flow(cls, config_entry) -> bool:
        # A place has no option yet; its profiles are subentries (#54).
        return config_entry.data.get("entry_type") != LOCATION_ENTRY_TYPE

    @classmethod
    @callback
    def async_get_supported_subentry_types(cls, config_entry):
        if config_entry.data.get("entry_type") == LOCATION_ENTRY_TYPE:
            return {RESTRICTIONS_SUBENTRY_TYPE: RestrictionsSubentryFlow,
                    VIGILANCE_SUBENTRY_TYPE: VigilanceSubentryFlow}
        return {}

    def __init__(self):
        self._stations: dict[str, Station | StationReference] = {}
        self._labels: dict[str, str] = {}
        self._communes: dict[str, CommuneCentre] = {}
        self._local_aquifer_codes: frozenset[str] = frozenset()

    async def async_step_user(self, user_input=None):
        return self.async_show_menu(
            step_id="user",
            menu_options=["home", "coordinates", "commune", "bss", "udi", "hydrometry", "location"],
        )

    async def async_step_reconfigure(self, user_input=None):
        entry_type = self._get_reconfigure_entry().data.get("entry_type")
        if entry_type == UDI_ENTRY_TYPE:
            return await self.async_step_udi()
        if entry_type == LOCATION_ENTRY_TYPE:
            # The commune is the identity of the place: add a new place instead.
            return self.async_abort(reason="location_identity_fixed")
        return self.async_abort(reason="reconfigure_station_options")

    async def async_step_home(self, user_input=None):
        return await self._async_step_location("home", user_input)

    async def async_step_coordinates(self, user_input=None):
        return await self._async_step_location("coordinates", user_input)

    async def async_step_commune(self, user_input=None):
        errors = {}
        if user_input is not None:
            self._communes.clear()
            try:
                communes = await search_communes(create_geo_client(self.hass), user_input["query"])
            except ApiError:
                errors["base"] = "geo_unavailable"
            except ValueError:
                errors["query"] = "invalid_commune_query"
            else:
                if communes:
                    self._communes = {commune.code: commune for commune in communes}
                    return await self.async_step_commune_selection()
                errors["base"] = "no_communes"

        schema = self.add_suggested_values_to_schema(
            vol.Schema({vol.Required("query"): str}), user_input or {}
        )
        return self.async_show_form(step_id="commune", data_schema=schema, errors=errors)

    async def async_step_commune_selection(self, user_input=None):
        return await self._async_step_location("commune_selection", user_input)

    async def async_step_bss(self, user_input=None):
        errors = {}
        if user_input is not None:
            bss_id = user_input["bss_id"].strip().upper()
            if not re.fullmatch(r"BSS[0-9A-Z]{7}", bss_id):
                errors["bss_id"] = "invalid_bss_id"
            else:
                try:
                    async with asyncio.timeout(DISCOVERY_TIMEOUT):
                        station = await create_client(self.hass).station_by_id(bss_id)
                except (ApiError, TimeoutError):
                    errors["base"] = "cannot_connect"
                else:
                    if station is not None:
                        self._stations = {station.bss_id: station}
                        label = f"{station.commune} · {station.bss_id}" if station.commune else station.bss_id
                        self._labels = {station.bss_id: label}
                        return await self.async_step_bss_confirmation()
                    errors["base"] = "bss_not_found"

        schema = self.add_suggested_values_to_schema(
            vol.Schema({vol.Required("bss_id"): str}), user_input or {}
        )
        return self.async_show_form(step_id="bss", data_schema=schema, errors=errors)

    async def async_step_bss_confirmation(self, user_input=None):
        return await self._async_step_confirm_station("bss_confirmation", user_input)

    async def _async_step_location(self, step_id, user_input):
        errors = {}
        if user_input is not None:
            self._stations.clear()
            self._labels.clear()
            self._local_aquifer_codes = frozenset()
            try:
                async with asyncio.timeout(DISCOVERY_TIMEOUT):
                    client = create_client(self.hass)
                    if step_id == "home":
                        latitude = self.hass.config.latitude
                        longitude = self.hass.config.longitude
                    elif step_id == "commune_selection":
                        commune = self._communes[user_input["commune_code"]]
                        latitude, longitude = commune.latitude, commune.longitude
                        if user_input.get("match_bdlisa"):
                            try:
                                log = await fetch_bdlisa_log(
                                    create_bdlisa_client(self.hass), commune.latitude, commune.longitude
                                )
                            except ApiError as exc:
                                _LOGGER.debug("BDLISA lookup failed: %s", type(exc).__name__)
                            else:
                                self._local_aquifer_codes = log.local_codes
                    else:
                        latitude = user_input[CONF_LATITUDE]
                        longitude = user_input[CONF_LONGITUDE]
                    stations = await client.discover(latitude, longitude, user_input["radius_km"])
                    # Recent reference dates help prioritize, but cannot prove telemetry.
                    ranked = sorted(
                        stations,
                        key=lambda station: (
                            not self._local_aquifer_codes.isdisjoint(station.aquifer_codes),
                            station.last_reference_date or "",
                        ),
                        reverse=True,
                    )
                    failed = False
                    checked = 0
                    empty = 0
                    stale = 0
                    for station in ranked[:MAX_PROBES]:
                        try:
                            checked += 1
                            observation = await client.latest(station.bss_id, station.code_bss)
                        except RateLimited:
                            _LOGGER.debug("Station discovery interrupted by provider rate limit")
                            failed = True
                            break
                        except ApiError as exc:
                            _LOGGER.debug("Station discovery probe failed: %s", type(exc).__name__)
                            failed = True
                            continue
                        if observation is None or (
                            observation.depth_m is None and observation.elevation_ngf_m is None
                        ):
                            empty += 1
                            continue
                        if observation.freshness(datetime.now(timezone.utc), timedelta(hours=DEFAULT_GROUNDWATER_STALE_HOURS)) != "fresh":
                            stale += 1
                            continue
                        self._stations[station.bss_id] = station
                        hours = (datetime.now(timezone.utc)-observation.measured_at).total_seconds()/3600
                        self._labels[station.bss_id] = (
                            f"{station.commune or '—'} · {station.distance_km:.1f} km · "
                            f"{station.bss_id} · {hours:.0f} h · "
                            f"{', '.join(station.aquifer_codes) or '—'}"
                        )
                        shared_codes = self._local_aquifer_codes.intersection(station.aquifer_codes)
                        if shared_codes:
                            self._labels[station.bss_id] += f" · BDLISA: {', '.join(sorted(shared_codes))}"
            except TimeoutError:
                _LOGGER.debug("Discovery time budget expired; usable stations: %d", len(self._stations))
                if self._stations:
                    return await self.async_step_station()
                errors["base"] = "cannot_connect"
            except (ApiError, ValueError) as exc:
                _LOGGER.debug("Discovery failed: %s", type(exc).__name__)
                errors["base"] = "cannot_connect"
            else:
                _LOGGER.debug("Discovery: %d candidates, %d checked, %d empty, %d stale, %d usable", len(stations), checked, empty, stale, len(self._stations))
                if self._stations:
                    return await self.async_step_station()
                errors["base"] = "cannot_connect" if failed else (
                    "no_stations" if not stations else "no_recent_stations"
                )
        values = user_input or {}
        fields = {}
        if step_id == "coordinates":
            fields.update({
                vol.Required(CONF_LATITUDE): vol.All(vol.Coerce(float), vol.Range(min=-89, max=89)),
                vol.Required(CONF_LONGITUDE): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
            })
        elif step_id == "commune_selection":
            choices = {
                code: f"{commune.name} ({commune.department}) · {code}"
                for code, commune in self._communes.items()
            }
            fields[vol.Required("commune_code")] = vol.In(choices)
            fields[vol.Optional("match_bdlisa", default=False)] = bool
        fields[vol.Required("radius_km", default=values.get("radius_km", 20))] = (
            vol.All(vol.Coerce(int), vol.Range(min=1, max=100))
        )
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), values)
        return self.async_show_form(step_id=step_id, data_schema=schema, errors=errors)

    async def async_step_station(self, user_input=None):
        return await self._async_step_confirm_station("station", user_input)

    async def _async_step_confirm_station(self, step_id, user_input):
        errors = {}
        if user_input is not None:
            station = self._stations.get(user_input["bss_id"])
            if station is None:
                errors["base"] = "invalid_station"
            else:
                try:
                    observation = await create_client(self.hass).latest(station.bss_id, station.code_bss)
                except ApiError as exc:
                    _LOGGER.debug("Selected station validation failed: %s", type(exc).__name__)
                    errors["base"] = "cannot_connect"
                else:
                    _LOGGER.debug("Selected station validation: observation=%s, depth=%s, elevation=%s", observation is not None, observation is not None and observation.depth_m is not None, observation is not None and observation.elevation_ngf_m is not None)
                    if observation is None or (
                        observation.depth_m is None and observation.elevation_ngf_m is None
                    ):
                        errors["base"] = "no_measurements"
                    elif observation.freshness(datetime.now(timezone.utc), timedelta(hours=DEFAULT_GROUNDWATER_STALE_HOURS)) != "fresh":
                        errors["base"] = "stale_station"
                    else:
                        await self.async_set_unique_id(station.bss_id)
                        self._abort_if_unique_id_configured()
                        return self.async_create_entry(
                            title=f"Piézomètre {station.bss_id}",
                            data={
                                "bss_id": station.bss_id,
                                "code_bss": station.code_bss,
                                "aquifer_codes": list(station.aquifer_codes),
                            },
                        )
        choices = self._labels
        if step_id == "station":
            nearby = sorted(
                (station for station in self._stations.values() if isinstance(station, Station)),
                key=lambda station: (
                    self._local_aquifer_codes.isdisjoint(station.aquifer_codes),
                    station.distance_km,
                ),
            )
            choices = {station.bss_id: self._labels[station.bss_id] for station in nearby}
        return self.async_show_form(
            step_id=step_id, data_schema=vol.Schema({vol.Required("bss_id"): vol.In(choices)}),
            errors=errors,
        )


class HydroFranceOptionsFlow(config_entries.OptionsFlow):
    _history_cancel_task: asyncio.Task[None] | None = None

    def _history_jobs(self) -> HistoryJobs | None:
        runtime = self.hass.data.get(DOMAIN)
        if (
            runtime is not None
            and self.config_entry.state is config_entries.ConfigEntryState.LOADED
            and self.config_entry.entry_id in runtime.entries
            and "recorder" in self.hass.config.components
        ):
            return runtime.history
        return None

    async def async_step_init(self, user_input=None):
        menu = ["collection"]
        if (jobs := self._history_jobs()) is not None:
            station = self.config_entry.data["bss_id"]
            menu.append("history_cancel" if jobs.status(station)["active"] else "history_start")
            if jobs.last_result(station) is not None:
                menu.append("history_result")
        if "recorder" in self.hass.config.components or self.config_entry.options.get(CONF_ADES_TRENDS):
            menu.append("trend_settings")
        return self.async_show_menu(step_id="init", menu_options=menu)

    async def async_step_trend_settings(self, user_input=None):
        options = dict(self.config_entry.options)
        enabled = options.get(CONF_ADES_TRENDS, False)
        errors = {}
        if user_input is not None:
            requested = user_input[CONF_ADES_TRENDS]
            jobs = self._history_jobs()
            if requested and "recorder" not in self.hass.config.components:
                errors["base"] = "trends_recorder_required"
            elif (
                requested != enabled and jobs is not None
                and jobs.active_task(self.config_entry.data["bss_id"]) is not None
            ):
                errors["base"] = "history_busy"
            else:
                if requested:
                    options[CONF_ADES_TRENDS] = True
                else:
                    options.pop(CONF_ADES_TRENDS, None)
                return self.async_create_entry(data=options)

        return self.async_show_form(
            step_id="trend_settings",
            data_schema=vol.Schema({vol.Required(CONF_ADES_TRENDS, default=enabled): bool}),
            errors=errors,
        )

    async def async_step_history_start(self, user_input=None):
        jobs = self._history_jobs()
        if jobs is None:
            return self.async_abort(reason="history_unavailable")
        station = self.config_entry.data["bss_id"]
        errors = {}
        if user_input is not None:
            try:
                request = ImportRange(station, cv.date(user_input["start"]), cv.date(user_input["end"]))
                jobs.start(request)
            except ValueError:
                errors["base"] = "history_invalid_range"
            except ServiceValidationError:
                errors["base"] = "history_busy"
            else:
                return self.async_abort(reason="history_started")

        return self.async_show_form(
            step_id="history_start",
            data_schema=self.add_suggested_values_to_schema(vol.Schema({
                vol.Required("start"): DateSelector(),
                vol.Required("end"): DateSelector(),
            }), user_input or {}),
            errors=errors,
        )

    async def async_step_history_result(self, user_input=None):
        jobs = self._history_jobs()
        if jobs is None:
            return self.async_abort(reason="history_unavailable")
        result = jobs.last_result(self.config_entry.data["bss_id"])
        if result is None:
            return self.async_abort(reason="history_no_result")
        start, end = result.request.start, result.request.end
        cursor = result.next_date
        return self.async_abort(
            reason=f"history_result_{result.outcome}",
            description_placeholders={
                "start": start.isoformat(),
                "end": end.isoformat(),
                "completed": str((cursor - start).days) if cursor is not None else "—",
                "total": str((end - start).days),
            },
        )

    async def async_step_history_cancel(self, user_input=None):
        jobs = self._history_jobs()
        if jobs is None:
            return self.async_abort(reason="history_unavailable")
        station = self.config_entry.data["bss_id"]
        status = jobs.status(station)
        if not status["active"]:
            return self.async_abort(reason="history_idle")
        if user_input is not None:
            task = self._history_cancel_task
            if task is None or not await jobs.cancel(station, expected=task):
                return self.async_abort(reason="history_idle")
            return self.async_abort(reason="history_cancelled")

        self._history_cancel_task = jobs.active_task(station)
        completed = status["completed_days"]
        return self.async_show_form(
            step_id="history_cancel", data_schema=vol.Schema({}),
            description_placeholders={
                "start": status["start"],
                "end": status["end"],
                "completed": str(completed) if completed is not None else "—",
                "total": str(status["total_days"]),
            },
        )

    async def async_step_collection(self, user_input=None):
        defaults = {
            CONF_SCAN_INTERVAL_MINUTES: DEFAULT_SCAN_INTERVAL_MINUTES,
            CONF_STALE_HOURS: DEFAULT_GROUNDWATER_STALE_HOURS,
        }
        options = dict(self.config_entry.options)
        if user_input is not None:
            for key, default in defaults.items():
                if user_input[key] == default:
                    options.pop(key, None)
                else:
                    options[key] = user_input[key]
            return self.async_create_entry(data=options)

        schema = self.add_suggested_values_to_schema(vol.Schema({
            vol.Required(CONF_SCAN_INTERVAL_MINUTES, default=DEFAULT_SCAN_INTERVAL_MINUTES): vol.All(
                int, vol.Range(min=MIN_SCAN_INTERVAL_MINUTES, max=MAX_SCAN_INTERVAL_MINUTES)
            ),
            vol.Required(CONF_STALE_HOURS, default=DEFAULT_GROUNDWATER_STALE_HOURS): vol.All(
                int, vol.Range(min=MIN_STALE_HOURS, max=MAX_STALE_HOURS)
            ),
        }), options)
        return self.async_show_form(step_id="collection", data_schema=schema)

