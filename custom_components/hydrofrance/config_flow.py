"""Initial graphical configuration, one entry per selected station."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.const import CONF_LATITUDE, CONF_LONGITUDE

from .api.http import ApiError
from .api.piezometry import Station
from .const import DOMAIN
from .runtime import create_client


class HydroFranceConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self):
        self._stations: dict[str, Station] = {}

    async def async_step_user(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                stations = await create_client(self.hass).discover(
                    user_input[CONF_LATITUDE], user_input[CONF_LONGITUDE],
                    user_input["radius_km"],
                )
            except (ApiError, ValueError):
                errors["base"] = "cannot_connect"
            else:
                self._stations = {s.bss_id: s for s in stations}
                if self._stations:
                    return await self.async_step_station()
                errors["base"] = "no_stations"
        values = user_input or {}
        schema = vol.Schema({
            vol.Required(CONF_LATITUDE, default=values.get(CONF_LATITUDE, self.hass.config.latitude)): vol.All(vol.Coerce(float), vol.Range(min=-89, max=89)),
            vol.Required(CONF_LONGITUDE, default=values.get(CONF_LONGITUDE, self.hass.config.longitude)): vol.All(vol.Coerce(float), vol.Range(min=-180, max=180)),
            vol.Required("radius_km", default=values.get("radius_km", 20)): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
        })
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_station(self, user_input=None):
        errors = {}
        if user_input is not None:
            station = self._stations.get(user_input["bss_id"])
            if station is None:
                errors["base"] = "invalid_station"
            else:
                await self.async_set_unique_id(station.bss_id)
                self._abort_if_unique_id_configured()
                try:
                    observation = await create_client(self.hass).latest(station.bss_id)
                except ApiError:
                    errors["base"] = "cannot_connect"
                else:
                    if observation is None or (
                        observation.depth_m is None and observation.elevation_ngf_m is None
                    ):
                        errors["base"] = "no_measurements"
                    elif observation.freshness(datetime.now(timezone.utc), timedelta(hours=48)) != "fresh":
                        errors["base"] = "stale_station"
                    else:
                        return self.async_create_entry(
                            title=f"Piézomètre {station.bss_id}",
                            data={
                                "bss_id": station.bss_id,
                                "code_bss": station.code_bss,
                                "aquifer_codes": list(station.aquifer_codes),
                            },
                        )
        choices = {
            s.bss_id: f"{s.bss_id} · {s.distance_km:.1f} km · {', '.join(s.aquifer_codes) or '—'}"
            for s in self._stations.values()
        }
        return self.async_show_form(
            step_id="station", data_schema=vol.Schema({vol.Required("bss_id"): vol.In(choices)}),
            errors=errors,
        )
