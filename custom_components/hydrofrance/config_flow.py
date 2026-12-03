"""Graphical station discovery with bounded telemetry qualification."""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE

from .api.geo import CommuneCentre, search_communes
from .api.http import ApiError, RateLimited
from .api.piezometry import Station
from .const import DOMAIN
from .runtime import create_client, create_geo_client

MAX_PROBES = 24
DISCOVERY_TIMEOUT = 90
_LOGGER = logging.getLogger(__name__)


class HydroFranceConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self):
        self._stations: dict[str, Station] = {}
        self._labels: dict[str, str] = {}
        self._communes: dict[str, CommuneCentre] = {}

    async def async_step_user(self, user_input=None):
        return self.async_show_menu(
            step_id="user", menu_options=["home", "coordinates", "commune"]
        )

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

    async def _async_step_location(self, step_id, user_input):
        errors = {}
        if user_input is not None:
            self._stations.clear()
            self._labels.clear()
            try:
                async with asyncio.timeout(DISCOVERY_TIMEOUT):
                    client = create_client(self.hass)
                    if step_id == "home":
                        latitude = self.hass.config.latitude
                        longitude = self.hass.config.longitude
                    elif step_id == "commune_selection":
                        commune = self._communes[user_input["commune_code"]]
                        latitude, longitude = commune.latitude, commune.longitude
                    else:
                        latitude = user_input[CONF_LATITUDE]
                        longitude = user_input[CONF_LONGITUDE]
                    stations = await client.discover(latitude, longitude, user_input["radius_km"])
                    # Recent reference dates help prioritize, but cannot prove telemetry.
                    ranked = sorted(stations, key=lambda s: s.last_reference_date or "", reverse=True)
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
                        if observation.freshness(datetime.now(timezone.utc), timedelta(hours=48)) != "fresh":
                            stale += 1
                            continue
                        self._stations[station.bss_id] = station
                        hours = (datetime.now(timezone.utc)-observation.measured_at).total_seconds()/3600
                        self._labels[station.bss_id] = (
                            f"{station.commune or '—'} · {station.distance_km:.1f} km · "
                            f"{station.bss_id} · {hours:.0f} h · "
                            f"{', '.join(station.aquifer_codes) or '—'}"
                        )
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
        fields[vol.Required("radius_km", default=values.get("radius_km", 20))] = (
            vol.All(vol.Coerce(int), vol.Range(min=1, max=100))
        )
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), values)
        return self.async_show_form(step_id=step_id, data_schema=schema, errors=errors)

    async def async_step_station(self, user_input=None):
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
                    elif observation.freshness(datetime.now(timezone.utc), timedelta(hours=48)) != "fresh":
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
        choices = {s.bss_id: self._labels[s.bss_id]
                   for s in sorted(self._stations.values(), key=lambda s: s.distance_km)}
        return self.async_show_form(
            step_id="station", data_schema=vol.Schema({vol.Required("bss_id"): vol.In(choices)}),
            errors=errors,
        )
