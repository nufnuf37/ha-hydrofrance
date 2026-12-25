"""Home Assistant configuration for published distribution networks."""

import re
from datetime import date

import aiohttp
import voluptuous as vol
from homeassistant import config_entries
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    DateSelector,
    SelectSelector,
    SelectSelectorConfig,
)

from .abstraction_aquifers import find_aquifer_candidates, is_modern_bss, merge_reviews
from .api.http import ApiError, JsonClient
from .api.piezometry import PiezometryClient
from .api.udi import UDI_HOST, UDI_URL, NetworkLink, discover_networks
from .home_discovery import EntrySpec
from .resource_evidence import (
    BRGM_URL,
    EAU_DE_PARIS_URL,
    documented_resources,
    manual_resource_codes,
)
from .sise_upstream import PLV_URL, read_upstream_observations

UDI_ENTRY_TYPE = "distribution_networks"
AQUIFER_KINDS = frozenset({"local_aquifer", "personal_well"})
PIEZOMETRY_HOST = "hubeau.eaufrance.fr"


def _create_dis_client(hass):
    return JsonClient(
        async_get_clientsession(hass), allowed_hosts=frozenset({UDI_HOST}),
        timeout=8, attempts=1, transport_errors=(aiohttp.ClientError,),
    )


def _create_piezometry_client(hass) -> PiezometryClient:
    return PiezometryClient(JsonClient(
        async_get_clientsession(hass), allowed_hosts=frozenset({PIEZOMETRY_HOST}),
        timeout=8, attempts=1, transport_errors=(aiohttp.ClientError,),
    ))


async def find_udi_networks(hass, commune: str, year: int) -> dict[str, list[NetworkLink]]:
    """Networks published for a commune, by network code (several links per code)."""
    grouped: dict[str, list[NetworkLink]] = {}
    for link in await discover_networks(_create_dis_client(hass), commune, year):
        grouped.setdefault(link.network_code, []).append(link)
    return grouped


def udi_network_label(code: str, links: list[NetworkLink]) -> str:
    return " / ".join(sorted({
        f"{link.network_name} · {link.commune_name} · {code} · "
        f"{link.supply_started_on or '—'}" for link in links
    }))


def udi_networks_data(links_by_code: dict[str, list[NetworkLink]], selected) -> dict:
    """What an entry stores for each chosen network, in the order chosen."""
    return {
        code: {
            "name": " / ".join(sorted({link.network_name for link in links_by_code[code]})),
            "starts": sorted({
                link.supply_started_on.isoformat() for link in links_by_code[code]
                if link.supply_started_on is not None
            }),
            "source": UDI_URL,
        }
        for code in selected
    }


def udi_entry(commune: str, year: int, networks: dict, resource: dict | None = None) -> EntrySpec:
    data = {
        "entry_type": UDI_ENTRY_TYPE,
        "commune_code": commune,
        "edition_year": year,
        "networks": networks,
    }
    if resource is not None:
        data["resource"] = resource
    return EntrySpec(unique_id=f"udi:{commune}", title=f"UDI · {commune}", data=data)


def _sample_date(value: str) -> date:
    try:
        sampled_on = date.fromisoformat(value)
    except TypeError as error:
        raise ValueError("Invalid date") from error
    if not date(2016, 1, 1) <= sampled_on <= date.today():
        raise ValueError("Date outside available DIS editions")
    return sampled_on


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
                self._udi_configure_resources = user_input.get("configure_resources", False)
                if user_input["manual"]:
                    return await self.async_step_udi_manual()
                try:
                    self._udi_links = await find_udi_networks(self.hass, commune, year)
                except ApiError:
                    errors["base"] = "udi_unavailable"
                else:
                    if self._udi_links:
                        return await self.async_step_udi_selection()
                    errors["base"] = "udi_no_networks"

        fields = {
            vol.Required("edition_year", default=default_year): vol.Coerce(int),
            vol.Required("manual", default=False): bool,
            vol.Optional("configure_resources", default=False): bool,
        }
        if entry is None:
            fields = {vol.Required("commune_code"): str, **fields}
        schema = self.add_suggested_values_to_schema(vol.Schema(fields), user_input or {})
        return self.async_show_form(step_id="udi", data_schema=schema, errors=errors)

    async def async_step_udi_selection(self, user_input=None):
        options = {code: udi_network_label(code, links) for code, links in self._udi_links.items()}
        errors = {}
        if user_input is not None:
            selected = list(dict.fromkeys(user_input["networks"]))
            if selected and all(code in options for code in selected):
                return await self._async_confirm_udi(udi_networks_data(self._udi_links, selected))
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
                return await self._async_confirm_udi({
                    code: {"name": code, "starts": [], "source": None} for code in selected
                })
            errors["network_codes"] = "udi_invalid_network_codes"
        schema = self.add_suggested_values_to_schema(
            vol.Schema({vol.Required("network_codes"): str}), user_input or {},
        )
        return self.async_show_form(step_id="udi_manual", data_schema=schema, errors=errors)

    async def _async_confirm_udi(self, networks):
        self._udi_selected = networks
        if self._udi_configure_resources:
            return await self.async_step_resource_kind()
        return await self._async_save_udi()

    async def async_step_resource_kind(self, user_input=None):
        if user_input is not None:
            self._resource_kind = user_input["kind"]
            if self._resource_kind == "distributed":
                return await self.async_step_resource_lookup()
            if self._resource_kind == "unknown":
                return await self._async_save_udi(
                    {"kind": "unknown", "status": "unknown"},
                )
            return await self.async_step_resource_manual()
        return self.async_show_form(
            step_id="resource_kind",
            data_schema=vol.Schema({
                vol.Required("kind"): SelectSelector(SelectSelectorConfig(
                    options=["distributed", "local_aquifer", "personal_well", "watercourse", "unknown"],
                    translation_key="resource_kind",
                )),
            }),
        )

    async def async_step_resource_manual(self, user_input=None):
        errors = {}
        if user_input is not None:
            try:
                codes = manual_resource_codes(user_input["resource_codes"])
            except ValueError:
                errors["resource_codes"] = "invalid_resource_codes"
            else:
                resource = {"kind": self._resource_kind, "status": "user_declaration", "ids": codes}
                bss_codes = [code for code in codes if is_modern_bss(code)]
                if self._resource_kind not in AQUIFER_KINDS or not bss_codes:
                    return await self._async_save_udi(resource)
                client = _create_piezometry_client(self.hass)
                reviews, failed = [], set()
                for code in bss_codes:
                    try:
                        station = await client.station_by_id(code)
                    except ApiError:
                        # Never block the declaration or guess a candidate when Hub'Eau fails.
                        failed.add(code)
                        continue
                    if station is not None:
                        reviews.append(find_aquifer_candidates("SOUT", code, [station]))
                self._aquifer_kept = self._previous_aquifers(resource, failed)
                review = merge_reviews(reviews)
                if not review.candidates:
                    if self._aquifer_kept:
                        resource["aquifers"] = self._aquifer_kept
                    return await self._async_save_udi(resource)
                self._aquifer_resource = resource
                self._aquifer_review = review
                return await self.async_step_resource_aquifers()
        return self.async_show_form(
            step_id="resource_manual",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema({vol.Required("resource_codes"): str}), user_input or {},
            ),
            errors=errors,
        )

    async def async_step_resource_aquifers(self, user_input=None):
        review = self._aquifer_review
        options = {
            f"{candidate.station_bss_id}:{candidate.bdlisa_code}":
                f"{candidate.bdlisa_code} · {candidate.station_bss_id}"
            for candidate in review.candidates
        }
        errors = {}
        if user_input is not None:
            selected = list(dict.fromkeys(user_input.get("aquifers", [])))
            if all(key in options for key in selected):
                resource = dict(self._aquifer_resource)
                checked_on = date.today().isoformat()
                confirmed = [
                    {
                        "bdlisa_code": candidate.bdlisa_code,
                        "station_bss_id": candidate.station_bss_id,
                        "status": "user_confirmed",
                        "checked_on": checked_on,
                    }
                    for candidate in review.candidates
                    if f"{candidate.station_bss_id}:{candidate.bdlisa_code}" in selected
                ]
                confirmed += self._aquifer_kept
                if confirmed:
                    resource["aquifers"] = confirmed
                return await self._async_save_udi(resource)
            errors["aquifers"] = "aquifer_invalid_choice"
        return self.async_show_form(
            step_id="resource_aquifers_ambiguous" if review.ambiguous else "resource_aquifers",
            data_schema=vol.Schema({vol.Optional("aquifers"): cv.multi_select(options)}),
            description_placeholders={
                "stations": ", ".join(review.matching_station_ids),
                "candidate_count": str(len(review.candidates)),
            },
            errors=errors,
        )

    async def async_step_resource_aquifers_ambiguous(self, user_input=None):
        return await self.async_step_resource_aquifers(user_input)

    def _previous_aquifers(self, resource, failed_codes):
        """Keep earlier confirmations of identifiers whose reconfigure lookup failed."""
        if not failed_codes or self.context.get("source") != "reconfigure":
            return []
        old = self._get_reconfigure_entry().data.get("resource") or {}
        if old.get("status") != "user_declaration" or old.get("kind") != resource["kind"]:
            return []
        return [
            aquifer for aquifer in old.get("aquifers", ())
            if aquifer.get("status") == "user_confirmed"
            and aquifer.get("station_bss_id") in failed_codes
        ]

    async def async_step_resource_lookup(self, user_input=None):
        errors = {}
        if user_input is not None:
            code = user_input["network"]
            try:
                day = _sample_date(user_input["sample_date"])
            except ValueError:
                errors["sample_date"] = "upstream_invalid_date"
            else:
                self._resource_lookup = {
                    "kind": "distributed", "network": code, "sample_date": day.isoformat(),
                }
                try:
                    observations = await read_upstream_observations(
                        _create_dis_client(self.hass), code, day,
                    )
                except ApiError:
                    errors["base"] = "upstream_unavailable"
                else:
                    self._resource_candidates = documented_resources(code, day, observations)
                    return await self.async_step_resource_result()
        return self.async_show_form(
            step_id="resource_lookup",
            data_schema=self.add_suggested_values_to_schema(vol.Schema({
                vol.Required("network"): vol.In({
                    code: f'{network["name"]} · {code}'
                    for code, network in self._udi_selected.items()
                }),
                vol.Required("sample_date"): DateSelector(),
            }), user_input or {}),
            errors=errors,
        )

    async def async_step_resource_result(self, user_input=None):
        candidates = self._resource_candidates
        if user_input is not None:
            selected = list(dict.fromkeys(user_input.get("resources", [])))
            if all(code in candidates for code in selected):
                return await self._async_save_udi({
                    **self._resource_lookup,
                    "status": "documented" if selected else "unknown",
                    "ids": selected,
                })
        schema = {}
        if candidates:
            schema[vol.Optional("resources")] = cv.multi_select(candidates)
        return self.async_show_form(
            step_id=(
                "resource_result" if candidates else
                "resource_lesges" if self._resource_lookup["network"] == "002001261" else
                "resource_empty"
            ),
            data_schema=vol.Schema(schema),
            description_placeholders={
                **self._resource_lookup,
                "dis_source": PLV_URL,
                "operator_source": EAU_DE_PARIS_URL,
                "brgm_source": BRGM_URL,
            },
        )

    async def async_step_resource_empty(self, user_input=None):
        return await self.async_step_resource_result(user_input)

    async def async_step_resource_lesges(self, user_input=None):
        return await self.async_step_resource_result(user_input)

    async def _async_save_udi(self, resource=None):
        networks = self._udi_selected
        data = {
            "entry_type": UDI_ENTRY_TYPE,
            "commune_code": self._udi_commune,
            "edition_year": self._udi_year,
            "networks": networks,
        }
        await self.async_set_unique_id(f"udi:{self._udi_commune}")
        if self.context.get("source") == "reconfigure":
            self._abort_if_unique_id_mismatch()
            entry = self._get_reconfigure_entry()
            old_resource = entry.data.get("resource")
            if (
                resource is None and old_resource
                and old_resource.get("network") in (None, *networks)
            ):
                resource = old_resource
            if resource is not None:
                data["resource"] = resource
            return self.async_update_reload_and_abort(entry, data=data)
        spec = udi_entry(self._udi_commune, self._udi_year, networks, resource)
        self._abort_if_unique_id_configured()
        return self.async_create_entry(title=spec.title, data=spec.data)


class DistributionNetworkOptionsFlow(config_entries.OptionsFlow):
    """Show dated upstream observations without saving them in the config entry."""

    async def async_step_init(self, user_input=None):
        return self.async_show_menu(
            step_id="udi_menu", menu_options=["upstream_lookup", "drinking_water"],
        )

    async def async_step_udi_menu(self, user_input=None):
        return await self.async_step_init()

    async def async_step_drinking_water(self, user_input=None):
        from homeassistant.helpers.selector import (
            SelectSelector,
            SelectSelectorConfig,
            SelectSelectorMode,
        )

        from .drinking_water_catalog import PARAMETER_GROUPS
        from .drinking_water_ha import (
            CONF_QUALITY_AGE,
            CONF_QUALITY_AGE_OVERRIDES,
            CONF_QUALITY_GROUPS,
            CONF_QUALITY_INTERVAL,
            CONF_QUALITY_PARAMETERS,
        )

        options = self.config_entry.options
        errors = {}
        if user_input is not None:
            parameters = list(dict.fromkeys(
                item.strip().upper() for item in user_input.get(CONF_QUALITY_PARAMETERS, "").split(",")
                if item.strip()
            ))
            overrides = {}
            for item in user_input.get(CONF_QUALITY_AGE_OVERRIDES, "").split(","):
                if not item.strip():
                    continue
                match = re.fullmatch(r"([A-Z0-9_-]{1,30})\s*=\s*([0-9]{1,3})", item.strip().upper())
                if not match or not 1 <= int(match[2]) <= 365:
                    errors[CONF_QUALITY_AGE_OVERRIDES] = "invalid_quality_age_overrides"
                    break
                overrides[match[1]] = int(match[2])
            if len(parameters) > 30 or any(not re.fullmatch(r"[A-Z0-9_-]{1,30}", p) for p in parameters):
                errors[CONF_QUALITY_PARAMETERS] = "invalid_quality_parameters"
            if not errors:
                return self.async_create_entry(
                    title="",
                    data={
                        **options, **user_input, CONF_QUALITY_PARAMETERS: parameters,
                        CONF_QUALITY_AGE_OVERRIDES: overrides,
                    },
                )
        suggested_overrides = ", ".join(
            f"{code}={days}" for code, days in options.get(CONF_QUALITY_AGE_OVERRIDES, {}).items()
        )
        return self.async_show_form(
            step_id="drinking_water",
            data_schema=self.add_suggested_values_to_schema(vol.Schema({
                vol.Optional(
                    CONF_QUALITY_PARAMETERS, default=", ".join(options.get(CONF_QUALITY_PARAMETERS, ())),
                ): str,
                vol.Optional(CONF_QUALITY_GROUPS, default=options.get(CONF_QUALITY_GROUPS, [])):
                    SelectSelector(SelectSelectorConfig(
                        options=list(PARAMETER_GROUPS), multiple=True,
                        mode=SelectSelectorMode.LIST, translation_key="quality_groups",
                    )),
                vol.Required(
                    CONF_QUALITY_INTERVAL, default=options.get(CONF_QUALITY_INTERVAL, 24),
                ): vol.All(vol.Coerce(int), vol.Range(min=6, max=168)),
                vol.Required(
                    CONF_QUALITY_AGE, default=options.get(CONF_QUALITY_AGE, 90),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=365)),
                vol.Optional(CONF_QUALITY_AGE_OVERRIDES, default=suggested_overrides): str,
            }), user_input or {}),
            errors=errors,
        )

    async def async_step_upstream_lookup(self, user_input=None):
        networks = self.config_entry.data["networks"]
        labels = {code: f'{network["name"]} · {code}' if network["name"] != code else code
                  for code, network in networks.items()}
        errors = {}
        if user_input is not None:
            code = user_input["network"]
            try:
                sampled_on = _sample_date(user_input["sample_date"])
            except ValueError:
                errors["sample_date"] = "upstream_invalid_date"
            else:
                try:
                    observations = await read_upstream_observations(
                        _create_dis_client(self.hass), code, sampled_on,
                    )
                except ApiError:
                    errors["base"] = "upstream_unavailable"
                else:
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
