"""Home Assistant configuration of public river stations (Hub'Eau Hydrometry)."""
from __future__ import annotations

import asyncio
import logging
import unicodedata
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api.geo import CommuneCentre, search_communes
from .api.http import ApiError, JsonClient, RateLimited
from .api.hydrometry import (
    LATEST_WINDOW,
    HydrometricStation,
    HydrometryClient,
    normalize_station_code,
)
from .const import (
    CONF_SCAN_INTERVAL_MINUTES,
    CONF_STALE_HOURS,
    DEFAULT_HYDROMETRY_SCAN_INTERVAL_MINUTES,
    DEFAULT_HYDROMETRY_STALE_HOURS,
    HYDROMETRY_ENTRY_TYPE,
    MAX_HYDROMETRY_SCAN_INTERVAL_MINUTES,
    MAX_HYDROMETRY_STALE_HOURS,
    MIN_HYDROMETRY_SCAN_INTERVAL_MINUTES,
    MIN_HYDROMETRY_STALE_HOURS,
)

_LOGGER = logging.getLogger(__name__)
MAX_HYDROMETRY_PROBES = 24
HYDROMETRY_DISCOVERY_TIMEOUT = 90
# The latest rows of a 26-hour window: enough to tell stale from empty.
PROBE_ROWS = 4
_DEFAULT_FRESHNESS = timedelta(hours=DEFAULT_HYDROMETRY_STALE_HOURS)


def create_hydrometry_client(hass) -> HydrometryClient:
    return HydrometryClient(JsonClient(
        async_get_clientsession(hass),
        allowed_hosts=frozenset({"hubeau.eaufrance.fr"}),
        transport_errors=(aiohttp.ClientError,),
    ))


def _create_geo_client(hass) -> JsonClient:
    return JsonClient(
        async_get_clientsession(hass), allowed_hosts=frozenset({"geo.api.gouv.fr"}),
        timeout=10, attempts=1, transport_errors=(aiohttp.ClientError,),
    )


def _fold(text: str) -> str:
    """Compare river names without case or accents."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return "".join(char for char in decomposed if not unicodedata.combining(char)).strip()


def matches_river(station: HydrometricStation, query: str | None) -> bool:
    if not query or not _fold(query):
        return True
    # The station name only counts when the river is unknown: "Le Cher à
    # Montlouis-sur-Loire" is not a Loire station.
    return _fold(query) in _fold(station.river or station.name)


def _probe_label(station: HydrometricStation, height, flow, age_hours: float) -> str:
    values = []
    if height is not None:
        values.append(f"H {height.value:.2f} m")
    if flow is not None:
        values.append(f"Q {flow.value:.1f} m³/s")
    distance = f" · {station.distance_km:.1f} km" if station.distance_km is not None else ""
    return (f"{station.name}{distance} · {station.code_station} · "
            f"{' / '.join(values)} · {age_hours:.1f} h")


class RiverStationFlow:
    """Explicit selection of a river station; proximity is not a flood risk."""

    if TYPE_CHECKING:  # Provided by the Home Assistant flow class mixed in.
        hass: HomeAssistant

    _hydro_stations: dict[str, HydrometricStation]
    _hydro_labels: dict[str, str]
    _hydro_communes: dict[str, CommuneCentre]

    def _hydro_reset(self) -> None:
        self._hydro_stations, self._hydro_labels = {}, {}

    async def async_step_hydrometry(self, user_input=None):
        return self.async_show_menu(step_id="hydrometry", menu_options=[
            "hydrometry_home", "hydrometry_coordinates", "hydrometry_commune", "hydrometry_code",
        ])

    async def async_step_hydrometry_home(self, user_input=None):
        return await self._async_hydro_location("hydrometry_home", user_input)

    async def async_step_hydrometry_coordinates(self, user_input=None):
        return await self._async_hydro_location("hydrometry_coordinates", user_input)

    async def async_step_hydrometry_commune(self, user_input=None):
        errors = {}
        if user_input is not None:
            self._hydro_communes = {}
            try:
                communes = await search_communes(_create_geo_client(self.hass), user_input["query"])
            except ApiError:
                errors["base"] = "geo_unavailable"
            except ValueError:
                errors["query"] = "invalid_commune_query"
            else:
                if communes:
                    self._hydro_communes = {commune.code: commune for commune in communes}
                    return await self.async_step_hydrometry_commune_selection()
                errors["base"] = "no_communes"
        schema = self.add_suggested_values_to_schema(
            vol.Schema({vol.Required("query"): str}), user_input or {}
        )
        return self.async_show_form(step_id="hydrometry_commune", data_schema=schema, errors=errors)

    async def async_step_hydrometry_commune_selection(self, user_input=None):
        return await self._async_hydro_location("hydrometry_commune_selection", user_input)

    async def _async_hydro_location(self, step_id, user_input):
        errors = {}
        if user_input is not None:
            self._hydro_reset()
            if step_id == "hydrometry_home":
                latitude, longitude = self.hass.config.latitude, self.hass.config.longitude
            elif step_id == "hydrometry_commune_selection":
                commune = self._hydro_communes[user_input["commune_code"]]
                latitude, longitude = commune.latitude, commune.longitude
            else:
                latitude, longitude = user_input[CONF_LATITUDE], user_input[CONF_LONGITUDE]
            errors["base"] = await self._async_hydro_discover(
                latitude, longitude, user_input["radius_km"], user_input.get("river"),
            )
            if self._hydro_stations:
                return await self.async_step_hydrometry_station()
        values = user_input or {}
        fields = {}
        if step_id == "hydrometry_coordinates":
            fields.update({
                vol.Required(CONF_LATITUDE): vol.All(vol.Coerce(float), vol.Range(min=-89, max=89)),
                vol.Required(CONF_LONGITUDE): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
            })
        elif step_id == "hydrometry_commune_selection":
            fields[vol.Required("commune_code")] = vol.In({
                code: f"{commune.name} ({commune.department}) · {code}"
                for code, commune in self._hydro_communes.items()
            })
        fields[vol.Required("radius_km", default=values.get("radius_km", 20))] = (
            vol.All(vol.Coerce(int), vol.Range(min=1, max=100))
        )
        fields[vol.Optional("river")] = str
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), values)
        return self.async_show_form(step_id=step_id, data_schema=schema, errors=errors)

    async def _async_hydro_discover(self, latitude, longitude, radius_km, river) -> str:
        """Keep in-service stations with a recent height or discharge.

        Returns the error key to show when no station is usable.
        """
        client = create_hydrometry_client(self.hass)
        stations: list[HydrometricStation] = []
        failed = False
        try:
            async with asyncio.timeout(HYDROMETRY_DISCOVERY_TIMEOUT):
                stations = [
                    station for station in await client.discover(latitude, longitude, radius_km)
                    if matches_river(station, river)
                ]
                for station in stations[:MAX_HYDROMETRY_PROBES]:
                    try:
                        observation = await client.latest(
                            station.code_station, window=LATEST_WINDOW, max_rows=PROBE_ROWS,
                        )
                    except RateLimited:
                        failed = True
                        break
                    except ApiError as exc:
                        _LOGGER.debug("River station probe failed: %s", type(exc).__name__)
                        failed = True
                        continue
                    now = datetime.now(UTC)
                    if observation is None or observation.freshness(now, _DEFAULT_FRESHNESS) != "fresh":
                        continue
                    age = (now - observation.measured_at).total_seconds() / 3600
                    self._hydro_stations[station.code_station] = station
                    self._hydro_labels[station.code_station] = _probe_label(
                        station, observation.height, observation.flow, age,
                    )
        except TimeoutError:
            _LOGGER.debug("River discovery time budget expired; usable: %d", len(self._hydro_stations))
            return "cannot_connect"
        except (ApiError, ValueError) as exc:
            _LOGGER.debug("River discovery failed: %s", type(exc).__name__)
            return "cannot_connect"
        if failed and not self._hydro_stations:
            return "cannot_connect"
        return "no_stations" if not stations else "no_recent_stations"

    async def async_step_hydrometry_code(self, user_input=None):
        errors = {}
        if user_input is not None:
            self._hydro_reset()
            try:
                code = normalize_station_code(user_input["code_station"])
            except ValueError:
                errors["code_station"] = "invalid_hydrometry_code"
            else:
                try:
                    async with asyncio.timeout(HYDROMETRY_DISCOVERY_TIMEOUT):
                        station = await create_hydrometry_client(self.hass).station_by_code(code)
                except (ApiError, TimeoutError):
                    errors["base"] = "cannot_connect"
                else:
                    if station is None:
                        errors["base"] = "hydrometry_not_found"
                    elif station.in_service is False:
                        errors["base"] = "hydrometry_closed"
                    else:
                        self._hydro_stations = {code: station}
                        self._hydro_labels = {code: f"{station.name} · {code}"}
                        return await self.async_step_hydrometry_station()
        schema = self.add_suggested_values_to_schema(
            vol.Schema({vol.Required("code_station"): str}), user_input or {}
        )
        return self.async_show_form(step_id="hydrometry_code", data_schema=schema, errors=errors)

    async def async_step_hydrometry_station(self, user_input=None):
        errors = {}
        if user_input is not None:
            station = self._hydro_stations.get(user_input["code_station"])
            if station is None:
                errors["base"] = "invalid_station"
            else:
                try:
                    observation = await create_hydrometry_client(self.hass).latest(
                        station.code_station, window=LATEST_WINDOW, max_rows=PROBE_ROWS,
                    )
                except ApiError as exc:
                    _LOGGER.debug("River station validation failed: %s", type(exc).__name__)
                    errors["base"] = "cannot_connect"
                else:
                    if observation is None:
                        errors["base"] = "no_measurements"
                    elif observation.freshness(datetime.now(UTC), _DEFAULT_FRESHNESS) != "fresh":
                        errors["base"] = "hydrometry_stale_station"
                    else:
                        await self.async_set_unique_id(f"{HYDROMETRY_ENTRY_TYPE}:{station.code_station}")
                        self._abort_if_unique_id_configured()
                        return self.async_create_entry(title=station.name, data={
                            "entry_type": HYDROMETRY_ENTRY_TYPE,
                            "code_station": station.code_station,
                            "code_site": station.code_site,
                            "name": station.name,
                            "river": station.river,
                        })
        nearby = sorted(
            self._hydro_stations.values(),
            key=lambda station: (station.distance_km or 0, station.code_station),
        )
        choices = {station.code_station: self._hydro_labels[station.code_station] for station in nearby}
        return self.async_show_form(
            step_id="hydrometry_station",
            data_schema=vol.Schema({vol.Required("code_station"): vol.In(choices)}),
            errors=errors,
        )


class HydrometryOptionsFlow(config_entries.OptionsFlow):
    async def async_step_init(self, user_input=None):
        return await self.async_step_hydrometry_collection()

    async def async_step_hydrometry_collection(self, user_input=None):
        defaults = {
            CONF_SCAN_INTERVAL_MINUTES: DEFAULT_HYDROMETRY_SCAN_INTERVAL_MINUTES,
            CONF_STALE_HOURS: DEFAULT_HYDROMETRY_STALE_HOURS,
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
            vol.Required(
                CONF_SCAN_INTERVAL_MINUTES, default=DEFAULT_HYDROMETRY_SCAN_INTERVAL_MINUTES,
            ): vol.All(int, vol.Range(
                min=MIN_HYDROMETRY_SCAN_INTERVAL_MINUTES, max=MAX_HYDROMETRY_SCAN_INTERVAL_MINUTES,
            )),
            vol.Required(CONF_STALE_HOURS, default=DEFAULT_HYDROMETRY_STALE_HOURS): vol.All(
                int, vol.Range(min=MIN_HYDROMETRY_STALE_HOURS, max=MAX_HYDROMETRY_STALE_HOURS),
            ),
        }), options)
        return self.async_show_form(step_id="hydrometry_collection", data_schema=schema)
