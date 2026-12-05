"""Home Assistant configuration for published distribution networks."""

from datetime import date
import re

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import DateSelector

from .api.http import ApiError, JsonClient
from .api.udi import UDI_HOST, UDI_URL, NetworkLink, discover_networks

from .sise_upstream import PLV_URL, read_upstream_observations

UDI_ENTRY_TYPE = "distribution_networks"


def _create_dis_client(hass):
    return JsonClient(
        async_get_clientsession(hass), allowed_hosts=frozenset({UDI_HOST}),
        timeout=8, attempts=1, transport_errors=(aiohttp.ClientError,),
    )


class DistributionNetworkFlow:
    """Discover or declare networks without using home coordinates."""

    _udi_commune: str
    _udi_year: int
    _udi_links: dict[str, list[NetworkLink]]

    async def async_step_udi(self, user_input=None):
        errors = {}
        entry = self._get_reconfigure_entry() if self.context.get("source") == "reconfigure" else None
        current_year = date.today().year
        default_year = entry.data["edition_year"] if entry else current_year
        if user_input is not None:
            commune = entry.data["commune_code"] if entry else user_input["commune_code"].strip().upper()
            year = user_input["edition_year"]
            if not re.fullmatch(r"(?:[0-9]{5}|2[AB][0-9]{3})", commune) or commune == "00000":
                errors["commune_code"] = "udi_invalid_commune"
            elif not 2016 <= year <= current_year:
                errors["edition_year"] = "udi_invalid_edition"
            else:
                self._udi_commune, self._udi_year = commune, year
                self._udi_links = {}
                if user_input["manual"]:
                    return await self.async_step_udi_manual()
                client = _create_dis_client(self.hass)
                try:
                    links = await discover_networks(client, commune, year)
                except ApiError:
                    errors["base"] = "udi_unavailable"
                else:
                    for link in links:
                        self._udi_links.setdefault(link.network_code, []).append(link)
                    if self._udi_links:
                        return await self.async_step_udi_selection()
                    errors["base"] = "udi_no_networks"

        fields = {
            vol.Required("edition_year", default=default_year): vol.Coerce(int),
            vol.Required("manual", default=False): bool,
        }
        if entry is None:
            fields = {vol.Required("commune_code"): str, **fields}
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), user_input or {})
        return self.async_show_form(step_id="udi", data_schema=schema, errors=errors)

    async def async_step_udi_selection(self, user_input=None):
        options = {
            code: " / ".join(sorted({
                f"{link.network_name} · {link.commune_name} · {code} · "
                f"{link.supply_started_on or '—'}" for link in links
            })) for code, links in self._udi_links.items()
        }
        errors = {}
        if user_input is not None:
            selected = list(dict.fromkeys(user_input["networks"]))
            if selected and all(code in options for code in selected):
                return await self._async_save_udi({
                    code: {
                        "name": " / ".join(sorted({link.network_name for link in self._udi_links[code]})),
                        "starts": sorted({
                            link.supply_started_on.isoformat() for link in self._udi_links[code]
                            if link.supply_started_on is not None
                        }),
                        "source": UDI_URL,
                    }
                    for code in selected
                })
            errors["networks"] = "udi_choose_networks"
        return self.async_show_form(
            step_id="udi_selection",
            data_schema=vol.Schema({vol.Required("networks"): cv.multi_select(options)}),
            errors=errors,
        )

    async def async_step_udi_manual(self, user_input=None):
        errors = {}
        if user_input is not None:
            selected = list(dict.fromkeys(code.strip() for code in user_input["network_codes"].split(",")))
            if 1 <= len(selected) <= 50 and all(re.fullmatch(r"[0-9]{9}", code) for code in selected):
                return await self._async_save_udi({
                    code: {"name": code, "starts": [], "source": None} for code in selected
                })
            errors["network_codes"] = "udi_invalid_network_codes"
        schema = self.add_suggested_values_to_schema(
            vol.Schema({vol.Required("network_codes"): str}), user_input or {},
        )
        return self.async_show_form(step_id="udi_manual", data_schema=schema, errors=errors)

    async def _async_save_udi(self, networks):
        data = {
            "entry_type": UDI_ENTRY_TYPE,
            "commune_code": self._udi_commune,
            "edition_year": self._udi_year,
            "networks": networks,
        }
        await self.async_set_unique_id(f"udi:{self._udi_commune}")
        if self.context.get("source") == "reconfigure":
            self._abort_if_unique_id_mismatch()
            return self.async_update_reload_and_abort(self._get_reconfigure_entry(), data=data)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=f"UDI · {self._udi_commune}", data=data)


class DistributionNetworkOptionsFlow(config_entries.OptionsFlow):
    """Show dated upstream observations without saving them in the config entry."""

    async def async_step_init(self, user_input=None):
        return await self.async_step_upstream_lookup()

    async def async_step_upstream_lookup(self, user_input=None):
        networks = self.config_entry.data["networks"]
        labels = {code: f'{network["name"]} · {code}' if network["name"] != code else code
                  for code, network in networks.items()}
        errors = {}
        if user_input is not None:
            code = user_input["network"]
            try:
                sampled_on = date.fromisoformat(user_input["sample_date"])
                if not date(2016, 1, 1) <= sampled_on <= date.today():
                    raise ValueError("Date outside available DIS editions")
            except (TypeError, ValueError):
                errors["sample_date"] = "upstream_invalid_date"
            else:
                try:
                    observations = await read_upstream_observations(
                        _create_dis_client(self.hass), code, sampled_on,
                    )
                except ApiError:
                    errors["base"] = "upstream_unavailable"
                else:
                    # Summarize duplicate observations without combining their contributions.
                    rows = sorted({
                        f"- `{row.upstream_id}` · "
                        f"{row.contribution_percent if row.contribution_percent is not None else '—'}"
                        for row in observations
                    })
                    self._upstream_result = {
                        "network": code,
                        "sample_date": sampled_on.isoformat(),
                        "source": PLV_URL,
                        "observations": "\n".join(rows),
                    }
                    return await self.async_step_upstream_result()

        schema = self.add_suggested_values_to_schema(vol.Schema({
            vol.Required("network"): vol.In(labels),
            vol.Required("sample_date"): DateSelector(),
        }), user_input or {})
        return self.async_show_form(step_id="upstream_lookup", data_schema=schema, errors=errors)

    async def async_step_upstream_result(self, user_input=None):
        if user_input is not None:
            return self.async_abort(reason="upstream_done")
        if not self._upstream_result["observations"]:
            return await self.async_step_upstream_empty()
        return self.async_show_form(
            step_id="upstream_result", data_schema=vol.Schema({}),
            description_placeholders=self._upstream_result,
        )

    async def async_step_upstream_empty(self, user_input=None):
        if user_input is not None:
            return self.async_abort(reason="upstream_done")
        return self.async_show_form(
            step_id="upstream_empty", data_schema=vol.Schema({}),
            description_placeholders=self._upstream_result,
        )
