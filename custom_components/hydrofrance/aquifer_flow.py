"""Piezometers of the aquifer the user confirmed for a water catchment (#240)."""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import voluptuous as vol

from .api.geo import commune_by_code
from .api.http import ApiError
from .const import DOMAIN
from .home_discovery import (
    AQUIFER_RADIUS_KM,
    DISCOVERY_TIMEOUT,
    deadline_in,
    find_aquifer_stations,
)
from .runtime import create_client, create_geo_client
from .udi_flow import UDI_ENTRY_TYPE

_LOGGER = logging.getLogger(__name__)

if TYPE_CHECKING:
    from homeassistant.config_entries import ConfigFlow as _Flow
else:
    _Flow = object


def confirmed_aquifers(entries) -> dict[str, tuple[str, str]]:
    """Choices ``commune:code`` for each aquifer confirmed in a drinking water entry."""
    choices = {}
    for entry in entries:
        if entry.data.get("entry_type") != UDI_ENTRY_TYPE:
            continue
        commune = entry.data["commune_code"]
        for aquifer in (entry.data.get("resource") or {}).get("aquifers", ()):
            if aquifer.get("status") == "user_confirmed":
                code = aquifer["bdlisa_code"]
                choices[f"{commune}:{code}"] = (commune, code)
    return dict(sorted(choices.items()))


class AquiferStationFlow(_Flow):
    """Search by aquifer; falling back to distance is always the user's choice."""

    _stations: dict[str, Any]
    _labels: dict[str, str]
    _aquifer_code: str = ""

    async def async_step_aquifer(self, user_input=None):
        choices = confirmed_aquifers(self.hass.config_entries.async_entries(DOMAIN))
        if not choices:
            return self.async_abort(reason="no_confirmed_aquifer")
        errors = {}
        if user_input is not None:
            commune_code, self._aquifer_code = choices[user_input["aquifer"]]
            self._stations.clear()
            self._labels.clear()
            try:
                centre = await commune_by_code(create_geo_client(self.hass), commune_code)
            except (ApiError, ValueError) as exc:
                _LOGGER.debug("Commune centre lookup failed: %s", type(exc).__name__)
                centre = None
            if centre is None:
                errors["base"] = "geo_unavailable"
            else:
                # The public town centre, never the home location.
                found = await find_aquifer_stations(
                    create_client(self.hass), centre.latitude, centre.longitude, self._aquifer_code,
                    deadline=deadline_in(DISCOVERY_TIMEOUT),
                )
                if found.error is None:
                    self._stations.update(found.items)
                    self._labels.update(found.labels)
                    return await self.async_step_aquifer_station()
                if found.error in ("no_stations", "no_recent_stations"):
                    return await self.async_step_aquifer_none()
                errors["base"] = found.error
        return self.async_show_form(
            step_id="aquifer",
            data_schema=vol.Schema({vol.Required("aquifer"): vol.In({
                key: f"{code} · {commune}" for key, (commune, code) in choices.items()
            })}),
            description_placeholders={"radius": str(AQUIFER_RADIUS_KM)},
            errors=errors,
        )

    async def async_step_aquifer_none(self, user_input=None):
        """Say that no station follows this aquifer, then let the user decide."""
        return self.async_show_menu(
            step_id="aquifer_none", menu_options=["aquifer", "commune"],
            description_placeholders={"code": self._aquifer_code, "radius": str(AQUIFER_RADIUS_KM)},
        )

    async def async_step_aquifer_station(self, user_input=None):
        return await self._async_step_confirm_station("aquifer_station", user_input)  # type: ignore[attr-defined]
