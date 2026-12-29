"""Setup of rainfall totals: a local sensor or a Météo-France station (#62, #63)."""
from __future__ import annotations

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import voluptuous as vol
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import (
    ATTR_UNIT_OF_MEASUREMENT,
    CONF_API_KEY,
    STATE_UNAVAILABLE,
)
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api.geo import CommuneCentre, search_communes
from .api.http import ApiError
from .api.meteofrance import ApiKeyRefused, RainStation
from .api.meteofrance_open import station_department
from .const import (
    DOMAIN,
    RAIN_SOURCE_METEOFRANCE,
    RAIN_SOURCE_SENSOR,
    RAINFALL_ENTRY_TYPE,
)
from .rainfall_ha import create_rain_client, rain_sensor_kind
from .runtime import create_geo_client

_LOGGER = logging.getLogger(__name__)
MAX_CHOICES = 15
CHECK_DAYS = 10
CHECK_TIMEOUT = 90
_KEY_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigFlow as _Flow
else:
    _Flow = object


def is_meteofrance(entry) -> bool:
    return (entry.data.get("entry_type") == RAINFALL_ENTRY_TYPE
            and entry.data.get("source") == RAIN_SOURCE_METEOFRANCE)


class RainfallFlow(_Flow):
    # None: open data, no key.
    _rain_key: str | None = None
    _rain_communes: dict[str, CommuneCentre]
    _rain_stations: dict[str, RainStation]

    async def async_step_rainfall(self, user_input=None):
        return self.async_show_menu(
            step_id="rainfall", menu_options=["rainfall_sensor", "rainfall_open", "rainfall_station"],
        )

    # --- Local sensor ---------------------------------------------------------

    async def async_step_rainfall_sensor(self, user_input=None):
        errors = {}
        if user_input is not None:
            entity_id = user_input["entity_id"]
            state = self.hass.states.get(entity_id)
            if state is None or state.state == STATE_UNAVAILABLE:
                errors["entity_id"] = "rain_sensor_unavailable"
            elif rain_sensor_kind(
                state.attributes.get("state_class"), state.attributes.get(ATTR_UNIT_OF_MEASUREMENT),
            ) is None:
                errors["entity_id"] = "rain_sensor_unsupported"
            else:
                source = er.async_get(self.hass).async_get(entity_id)
                registry_id = source.id if source else None
                await self.async_set_unique_id(
                    f"{RAINFALL_ENTRY_TYPE}:{RAIN_SOURCE_SENSOR}:{registry_id or entity_id}"
                )
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=f"Pluie · {state.name}", data={
                    "entry_type": RAINFALL_ENTRY_TYPE, "source": RAIN_SOURCE_SENSOR,
                    "entity_id": entity_id, "registry_id": registry_id,
                })
        return self.async_show_form(
            step_id="rainfall_sensor",
            data_schema=self.add_suggested_values_to_schema(vol.Schema({
                vol.Required("entity_id"): EntitySelector(EntitySelectorConfig(
                    domain="sensor", device_class=[
                        SensorDeviceClass.PRECIPITATION, SensorDeviceClass.PRECIPITATION_INTENSITY,
                    ],
                )),
            }), user_input or {}),
            errors=errors,
        )

    # --- Météo-France station ---------------------------------------------------

    def _known_rain_key(self) -> str | None:
        """Key already given for another station, so it is typed only once."""
        return next((
            entry.data[CONF_API_KEY] for entry in self.hass.config_entries.async_entries(DOMAIN)
            if is_meteofrance(entry) and entry.data.get(CONF_API_KEY)
        ), None)

    async def _async_search_rain_town(self, query: str) -> dict[str, str]:
        """Errors to show; none when towns were found."""
        try:
            communes = await search_communes(create_geo_client(self.hass), query)
        except ApiError:
            return {"base": "geo_unavailable"}
        except ValueError:
            return {"query": "invalid_commune_query"}
        self._rain_communes = {commune.code: commune for commune in communes}
        return {} if communes else {"base": "no_communes"}

    async def async_step_rainfall_open(self, user_input=None):
        """Météo-France station through open data: nothing to sign up for."""
        errors = {}
        if user_input is not None:
            self._rain_key = None
            errors = await self._async_search_rain_town(user_input["query"])
            if not errors:
                return await self.async_step_rainfall_commune()
        return self.async_show_form(
            step_id="rainfall_open", errors=errors,
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required("query"): str}), user_input or {},
            ),
        )

    async def async_step_rainfall_station(self, user_input=None):
        errors = {}
        known = self._known_rain_key()
        if user_input is not None:
            self._rain_key = (user_input.get(CONF_API_KEY) or known or "").strip()
            if not self._valid_rain_key(self._rain_key):
                errors[CONF_API_KEY] = "meteofrance_key_invalid"
            else:
                errors = await self._async_search_rain_town(user_input["query"])
                if not errors:
                    return await self.async_step_rainfall_commune()
        return self._show_rain_station_form(user_input, errors, known)

    def _valid_rain_key(self, key: str) -> bool:
        try:
            return bool(key) and create_rain_client(self.hass, key) is not None
        except ValueError:
            return False

    def _show_rain_station_form(self, user_input, errors, known):
        fields: dict[Any, Any] = {vol.Required("query"): str}
        if known is None or CONF_API_KEY in errors:
            fields = {vol.Required(CONF_API_KEY): _KEY_SELECTOR, **fields}
        # The key is never sent back to the browser.
        suggested = {"query": user_input["query"]} if user_input and "query" in user_input else {}
        return self.async_show_form(
            step_id="rainfall_station", errors=errors,
            data_schema=self.add_suggested_values_to_schema(vol.Schema(fields), suggested),
        )

    async def async_step_rainfall_commune(self, user_input=None):
        errors = {}
        if user_input is not None:
            commune = self._rain_communes[user_input["commune_code"]]
            try:
                stations = await create_rain_client(self.hass, self._rain_key).rain_stations(
                    commune.department, commune.latitude, commune.longitude,
                )
            except ApiKeyRefused:
                return self._show_rain_station_form(
                    {"query": commune.name}, {CONF_API_KEY: "meteofrance_key_refused"}, None,
                )
            except (ApiError, ValueError) as exc:
                _LOGGER.debug("Rain station list failed: %s", type(exc).__name__)
                errors["base"] = "cannot_connect"
            else:
                if stations:
                    self._rain_stations = {s.station_id: s for s in stations[:MAX_CHOICES]}
                    return await self.async_step_rainfall_choice()
                errors["base"] = "no_stations"
        return self.async_show_form(
            step_id="rainfall_commune", errors=errors,
            data_schema=vol.Schema({vol.Required("commune_code"): vol.In({
                code: f"{commune.name} ({commune.department}) · {code}"
                for code, commune in self._rain_communes.items()
            })}),
        )

    async def async_step_rainfall_choice(self, user_input=None):
        errors = {}
        if user_input is not None:
            station = self._rain_stations[user_input["station_id"]]
            await self.async_set_unique_id(
                f"{RAINFALL_ENTRY_TYPE}:{RAIN_SOURCE_METEOFRANCE}:{station.station_id}"
            )
            self._abort_if_unique_id_configured()
            end = datetime.now(UTC).date() - timedelta(days=1)
            try:
                async with asyncio.timeout(CHECK_TIMEOUT):
                    days = await create_rain_client(self.hass, self._rain_key).daily_rain(
                        station.station_id, end - timedelta(days=CHECK_DAYS), end,
                    )
            except (ApiError, TimeoutError, ValueError) as exc:
                _LOGGER.debug("Rain station check failed: %s", type(exc).__name__)
                errors["base"] = "cannot_connect"
            else:
                if days:
                    return self.async_create_entry(title=f"Pluie · {station.name}", data={
                        "entry_type": RAINFALL_ENTRY_TYPE, "source": RAIN_SOURCE_METEOFRANCE,
                        "station_id": station.station_id, "name": station.name,
                        **({CONF_API_KEY: self._rain_key} if self._rain_key else {}),
                    })
                errors["base"] = "no_recent_rain_data"
        return self.async_show_form(
            step_id="rainfall_choice", errors=errors,
            data_schema=vol.Schema({vol.Required("station_id"): vol.In({
                key: f"{station.name} · {station.distance_km:.1f} km · {key}"
                for key, station in self._rain_stations.items()
            })}),
        )

    # --- Key refused later, or changed by the user --------------------------------

    async def async_step_reauth(self, entry_data):
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None):
        return await self._async_change_rain_key("reauth_confirm", self._get_reauth_entry(), user_input)

    async def async_step_rainfall_key(self, user_input=None):
        return await self._async_change_rain_key(
            "rainfall_key", self._get_reconfigure_entry(), user_input,
        )

    async def _async_change_rain_key(self, step_id, entry, user_input):
        """Add, replace or remove the key; the entry, its entities and history stay."""
        errors = {}
        if user_input is not None:
            key = (user_input.get(CONF_API_KEY) or "").strip()
            try:
                if key:
                    # The station list of its department: the smallest request that needs the key.
                    await create_rain_client(self.hass, key).rain_stations(
                        station_department(entry.data["station_id"]), 0, 0,
                    )
            except ApiKeyRefused:
                errors[CONF_API_KEY] = "meteofrance_key_refused"
            except ValueError:
                errors[CONF_API_KEY] = "meteofrance_key_invalid"
            except ApiError:
                errors["base"] = "cannot_connect"
            else:
                old = entry.data.get(CONF_API_KEY)
                for other in self.hass.config_entries.async_entries(DOMAIN):
                    # One key usually serves every station: change it everywhere.
                    if (old and other.entry_id != entry.entry_id and is_meteofrance(other)
                            and other.data.get(CONF_API_KEY) == old):
                        self.hass.config_entries.async_update_entry(other, data=_with_key(other.data, key))
                        self.hass.config_entries.async_schedule_reload(other.entry_id)
                return self.async_update_reload_and_abort(
                    entry, data=_with_key(entry.data, key), reason="reauth_successful",
                )
        return self.async_show_form(
            step_id=step_id, errors=errors,
            data_schema=vol.Schema({vol.Optional(CONF_API_KEY): _KEY_SELECTOR}),
            description_placeholders={"name": entry.title},
        )


def _with_key(data, key: str) -> dict[str, Any]:
    result = {name: value for name, value in data.items() if name != CONF_API_KEY}
    return {**result, CONF_API_KEY: key} if key else result
