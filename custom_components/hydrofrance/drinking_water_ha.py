"""Opt-in Home Assistant sensors for published DIS results."""

import asyncio
import logging
from datetime import timedelta

import aiohttp
from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import (
    CoordinatorEntity,
    DataUpdateCoordinator,
    UpdateFailed,
)
from homeassistant.util import dt as dt_util

from .api.dis_archive import CATALOG_URL, archive_urls, read_department
from .api.http import ApiError, JsonClient, RateLimited
from .const import DOMAIN
from .data_sources import DIS_ATTRIBUTION, DIS_PAGE_URL
from .drinking_water import describe_parameter, parse_dis_results
from .drinking_water_catalog import PARAMETER_GROUPS

# One DIS network collected at a time in the whole instance (#203): measured on
# 18/12/2026, a network of the heaviest department adds about 40 MB of RSS and
# three networks in parallel about 94 MB. The two editions stay in parallel.
DIS_COLLECTION_LOCK = f"{DOMAIN}_dis_collection_lock"


def _collection_lock(hass) -> asyncio.Lock:
    return hass.data.setdefault(DIS_COLLECTION_LOCK, asyncio.Lock())

CONF_QUALITY_PARAMETERS = "quality_parameters"
CONF_QUALITY_INTERVAL = "quality_interval_hours"
CONF_QUALITY_AGE = "quality_age_days"
CONF_QUALITY_GROUPS = "quality_groups"
CONF_QUALITY_AGE_OVERRIDES = "quality_age_overrides"
_LOGGER = logging.getLogger(__name__)


class DrinkingWaterCoordinator(DataUpdateCoordinator):
    """Keep one collection result per configured network."""

    def __init__(self, hass, entry, network):
        self.entry = entry
        self.network = network
        self.session = async_get_clientsession(hass)
        self.catalog = JsonClient(
            self.session, allowed_hosts=frozenset({"www.data.gouv.fr"}),
            transport_errors=(aiohttp.ClientError,),
        )
        super().__init__(
            hass, _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} DIS {network}",
            update_interval=timedelta(hours=entry.options.get(CONF_QUALITY_INTERVAL, 24)),
        )

    async def _async_update_data(self):
        today = dt_util.now().date()
        since = today - timedelta(days=365)
        commune = self.entry.data["commune_code"]
        department = commune[:3] if commune.startswith(("97", "98")) else f"0{commune[:2]}"
        try:
            async with _collection_lock(self.hass):
                urls = await archive_urls(self.catalog, {since.year, today.year})
                # Both editions finish before the lock is released, even when one fails.
                outcomes = await asyncio.gather(*(
                    read_department(self.session, url, year, department, self.network, since)
                    for year, url in urls.items()
                ), return_exceptions=True)
            for outcome in outcomes:
                if isinstance(outcome, BaseException):
                    raise outcome
            tables = outcomes
            return await self.hass.async_add_executor_job(
                parse_dis_results,
                [row for samples, _ in tables for row in samples],
                [row for _, results in tables for row in results],
                self.network,
            )
        except RateLimited as exc:
            raise UpdateFailed("DIS rate limit", retry_after=exc.retry_after) from exc
        except (ApiError, aiohttp.ClientError, ValueError, KeyError) as exc:
            raise UpdateFailed("DIS collection failed") from exc


class DrinkingWaterSensor(CoordinatorEntity, SensorEntity):
    _attr_attribution = DIS_ATTRIBUTION
    _attr_has_entity_name = True

    def __init__(self, coordinator, data, network, parameter, official_field=None):
        super().__init__(coordinator)
        self.parameter = parameter
        self.official_field = official_field
        identifier = f"udi:{data['commune_code']}:{network}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, identifier)},
            name=data["networks"][network]["name"], entry_type=DeviceEntryType.SERVICE,
            configuration_url=DIS_PAGE_URL,
        )
        if official_field is None:
            self._attr_unique_id = f"{identifier}:quality:{parameter}"
            self._attr_name = parameter
        else:
            self._attr_unique_id = f"{identifier}:quality:official:{official_field}"
            self._attr_translation_key = f"quality_{official_field}"

    @property
    def _latest(self):
        return max(
            (row for row in self.coordinator.data or ()
             if self.parameter is None or row.parameter_code == self.parameter),
            key=lambda row: (
                row.sample.sampled_on, row.sample.reference, row.analysis_reference or "",
            ),
            default=None,
        )

    @property
    def native_value(self):
        if (row := self._latest) is None:
            return None
        if self.official_field is not None:
            value = getattr(row.sample, self.official_field)
            return value[:255] if value else None
        return float(row.value) if row.value is not None else (row.raw or "")[:255] or None

    @property
    def native_unit_of_measurement(self):
        row = self._latest
        return row.unit if self.parameter and row and row.value is not None else None

    @property
    def extra_state_attributes(self):
        if (row := self._latest) is None:
            return {"source": CATALOG_URL}
        sample = row.sample
        age = self.coordinator.entry.options.get(CONF_QUALITY_AGE, 90)
        age = self.coordinator.entry.options.get(CONF_QUALITY_AGE_OVERRIDES, {}).get(
            self.parameter, age,
        )
        attrs = {
            "source": CATALOG_URL,
            "sample_date": sample.sampled_on.isoformat(),
            "sample_reference": sample.reference,
            "stale": (dt_util.now().date() - sample.sampled_on).days > age,
        }
        if self.parameter is None:
            attrs.update(
                conclusion=sample.conclusion,
                microbiological_compliance=sample.microbiological_compliance,
                chemical_compliance=sample.chemical_compliance,
            )
        else:
            series = [
                item for item in self.coordinator.data
                if item.parameter_code == self.parameter
            ]
            stats = describe_parameter(series)
            days = [item.sample.sampled_on for item in series]
            today = dt_util.now().date()
            start = today - timedelta(days=365)
            attrs.update(
                raw_result=row.raw, unit=row.unit, operator=row.operator,
                reported_bound=str(row.bound) if row.bound is not None else None,
                quality_limit=row.quality_limit, quality_reference=row.quality_reference,
                quantified_sample_count=stats.count,
                descriptive_mean=float(stats.mean) if stats.mean is not None else None,
                descriptive_mean_unit=stats.unit,
                statistics_window_start=start.isoformat(),
                statistics_window_end=today.isoformat(),
                first_sample_date=min(days).isoformat(),
                last_sample_date=max(days).isoformat(),
            )
        return attrs


async def quality_sensors(hass, entry):
    parameters = tuple(dict.fromkeys((
        *entry.options.get(CONF_QUALITY_PARAMETERS, ()),
        *(code for group in entry.options.get(CONF_QUALITY_GROUPS, ())
          for code in PARAMETER_GROUPS.get(group, ())),
    )))
    if not parameters:
        entry.runtime_data = {}
        return []
    sensors = []
    coordinators = [
        DrinkingWaterCoordinator(hass, entry, network) for network in entry.data["networks"]
    ]
    await asyncio.gather(*(coordinator.async_refresh() for coordinator in coordinators))
    entry.runtime_data = {coordinator.network: coordinator for coordinator in coordinators}
    for coordinator in coordinators:
        network = coordinator.network
        sensors.extend(
            DrinkingWaterSensor(coordinator, entry.data, network, parameter)
            for parameter in parameters
        )
        sensors.extend(
            DrinkingWaterSensor(coordinator, entry.data, network, None, field)
            for field in ("conclusion", "microbiological_compliance", "chemical_compliance")
        )
    return sensors
