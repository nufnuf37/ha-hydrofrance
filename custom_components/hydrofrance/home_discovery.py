"""Searches and entry data shared by the expert flows and the "my home" flow (#246).

Each search takes its client as an argument and keeps no flow state, so the
same code ranks and probes candidates whichever flow asks. Budgets are
absolute deadlines (``loop.time()`` values): a flow that runs several requests
under one budget, as before, passes the same deadline to each. A search keeps
what it has found when the deadline passes; ``error`` is ``None`` exactly when
the result may be offered, otherwise it is the error key the flows show.

Entry builders return the exact title, unique_id and data the expert flows
store, so an entry created by the "my home" flow is indistinguishable from
one created by hand: no new entry type, no migration.

Logs carry exception types and counts only, never a code or a position.
"""
from __future__ import annotations

import asyncio
import logging
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol

from .api.geo import CommuneCentre
from .api.http import ApiError, RateLimited
from .api.hydrometry import LATEST_WINDOW, HydrometricStation
from .api.piezometry import Station, StationReference
from .api.sandre_vic import SandreVicClient
from .api.vigicrues import VigicruesClient
from .const import (
    DEFAULT_GROUNDWATER_STALE_HOURS,
    DEFAULT_HYDROMETRY_STALE_HOURS,
    HYDROMETRY_ENTRY_TYPE,
)
from .models import GroundwaterObservation, HydrometricObservation, HydrometricReading
from .vigilance_sections import Candidate, rank_candidates, search_box

_LOGGER = logging.getLogger(__name__)

MAX_PROBES = 24
# Stations of a confirmed aquifer are looked for farther than nearby ones (#240).
AQUIFER_RADIUS_KM = 50
DISCOVERY_TIMEOUT = 90
MAX_HYDROMETRY_PROBES = 24
HYDROMETRY_DISCOVERY_TIMEOUT = 90
# The latest rows of a 26-hour window: enough to tell stale from empty.
PROBE_ROWS = 4
VIGILANCE_LOOKUP_TIMEOUT = 30
_GROUNDWATER_FRESHNESS = timedelta(hours=DEFAULT_GROUNDWATER_STALE_HOURS)
_RIVER_FRESHNESS = timedelta(hours=DEFAULT_HYDROMETRY_STALE_HOURS)
_BSS_ID = re.compile(r"BSS[0-9A-Z]{7}")


def deadline_in(seconds: float) -> float:
    """An absolute deadline, ``seconds`` from now, for ``asyncio.timeout_at``."""
    return asyncio.get_running_loop().time() + seconds


class PiezometrySearchClient(Protocol):
    async def discover(
        self, latitude: float, longitude: float, radius_km: int, *, bdlisa_code: str | None = None,
    ) -> list[Station]: ...

    async def latest(self, bss_id: str, code_bss: str) -> GroundwaterObservation | None: ...


class HydrometrySearchClient(Protocol):
    async def discover(self, latitude: float, longitude: float, radius_km: int) -> list[HydrometricStation]: ...

    async def latest(
        self, code_station: str, *, window: timedelta, max_rows: int,
    ) -> HydrometricObservation | None: ...


@dataclass
class Found[T]:
    """Usable candidates by key, in discovery order, with their labels."""

    items: dict[str, T] = field(default_factory=dict)
    labels: dict[str, str] = field(default_factory=dict)
    age_hours: dict[str, float] = field(default_factory=dict)
    error: str | None = None


@dataclass(frozen=True, slots=True)
class EntrySpec:
    """What a config flow passes to ``async_create_entry``, and its unique_id."""

    unique_id: str
    title: str
    data: Mapping[str, Any]


# --- Groundwater (piezometers) ----------------------------------------------

async def find_groundwater_stations(
    client: PiezometrySearchClient, latitude: float, longitude: float, radius_km: int,
    local_codes: frozenset[str] = frozenset(), *, deadline: float | None = None,
    bdlisa_code: str | None = None,
) -> Found[Station | StationReference]:
    """Nearby piezometers with a fresh depth or level, aquifer matches first.

    Recent reference dates help prioritize, but cannot prove telemetry: each
    candidate is probed, within ``MAX_PROBES`` and the deadline. When the
    deadline passes, the stations already found are offered; a provider error
    other than a probe failure offers nothing, as the expert flow always did.
    """
    found: Found[Station | StationReference] = Found()
    stations: list[Station] = []
    failed = False
    checked = empty = stale = 0
    try:
        async with asyncio.timeout_at(deadline if deadline is not None else deadline_in(DISCOVERY_TIMEOUT)):
            stations = await (
                client.discover(latitude, longitude, radius_km) if bdlisa_code is None
                else client.discover(latitude, longitude, radius_km, bdlisa_code=bdlisa_code)
            )
            ranked = sorted(
                stations,
                key=lambda station: (
                    not local_codes.isdisjoint(station.aquifer_codes),
                    station.last_reference_date or "",
                ),
                reverse=True,
            )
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
                if observation.freshness(datetime.now(UTC), _GROUNDWATER_FRESHNESS) != "fresh":
                    stale += 1
                    continue
                found.items[station.bss_id] = station
                found.age_hours[station.bss_id] = (
                    datetime.now(UTC) - observation.measured_at
                ).total_seconds() / 3600
                found.labels[station.bss_id] = groundwater_label(station, observation, local_codes)
    except TimeoutError:
        _LOGGER.debug("Discovery time budget expired; usable stations: %d", len(found.items))
        if not found.items:
            found.error = "cannot_connect"
        return found
    except (ApiError, ValueError) as exc:
        _LOGGER.debug("Discovery failed: %s", type(exc).__name__)
        found.error = "cannot_connect"
        return found
    _LOGGER.debug("Discovery: %d candidates, %d checked, %d empty, %d stale, %d usable",
                  len(stations), checked, empty, stale, len(found.items))
    if not found.items:
        found.error = "cannot_connect" if failed else (
            "no_stations" if not stations else "no_recent_stations"
        )
    return found


async def find_aquifer_stations(
    client: PiezometrySearchClient, latitude: float, longitude: float, bdlisa_code: str,
    *, radius_km: int = AQUIFER_RADIUS_KM, deadline: float | None = None,
) -> Found[Station | StationReference]:
    """Fresh piezometers of one confirmed aquifer, measured today first, then by distance (#240)."""
    found = await find_groundwater_stations(
        client, latitude, longitude, radius_km, deadline=deadline, bdlisa_code=bdlisa_code,
    )

    def rank(bss_id: str) -> tuple[int, float, str]:
        station = found.items[bss_id]
        distance = station.distance_km if isinstance(station, Station) else 0.0
        return int(found.age_hours[bss_id] // 24), distance, bss_id

    order = sorted(found.items, key=rank)
    found.items = {key: found.items[key] for key in order}
    found.labels = {key: found.labels[key] for key in order}
    return found


def groundwater_label(
    station: Station, observation: GroundwaterObservation, local_codes: frozenset[str] = frozenset(),
) -> str:
    hours = (datetime.now(UTC) - observation.measured_at).total_seconds() / 3600
    label = (
        f"{station.commune or '—'} · {station.distance_km:.1f} km · "
        f"{station.bss_id} · {hours:.0f} h · "
        f"{', '.join(station.aquifer_codes) or '—'}"
    )
    shared_codes = local_codes.intersection(station.aquifer_codes)
    if shared_codes:
        label += f" · BDLISA: {', '.join(sorted(shared_codes))}"
    return label


def nearest_groundwater(
    stations: Iterable[Station | StationReference], local_codes: frozenset[str] = frozenset(),
) -> list[Station]:
    """Discovered stations, aquifer matches first, then by distance."""
    return sorted(
        (station for station in stations if isinstance(station, Station)),
        key=lambda station: (local_codes.isdisjoint(station.aquifer_codes), station.distance_km),
    )


def groundwater_entry(station: Station | StationReference) -> EntrySpec:
    return EntrySpec(
        unique_id=station.bss_id,
        title=f"Piézomètre {station.bss_id}",
        data={
            "bss_id": station.bss_id,
            "code_bss": station.code_bss,
            "aquifer_codes": list(station.aquifer_codes),
        },
    )


# --- Rivers (Hub'Eau hydrometry) ---------------------------------------------

def river_label(
    station: HydrometricStation, height: HydrometricReading | None, flow: HydrometricReading | None,
    age_hours: float,
) -> str:
    values = []
    if height is not None:
        values.append(f"H {height.value:.2f} m")
    if flow is not None:
        values.append(f"Q {flow.value:.1f} m³/s")
    distance = f" · {station.distance_km:.1f} km" if station.distance_km is not None else ""
    return (f"{station.name}{distance} · {station.code_station} · "
            f"{' / '.join(values)} · {age_hours:.1f} h")


async def find_river_stations(
    client: HydrometrySearchClient, latitude: float, longitude: float, radius_km: int,
    keep: Callable[[HydrometricStation], bool] = lambda station: True, *, deadline: float | None = None,
) -> Found[HydrometricStation]:
    """In-service stations with a recent height or discharge.

    Whatever stopped the search (deadline, provider error), the stations
    already found are offered, as the expert flow always did.
    """
    found: Found[HydrometricStation] = Found()
    stations: list[HydrometricStation] = []
    failed = False
    error: str | None = None
    try:
        async with asyncio.timeout_at(
            deadline if deadline is not None else deadline_in(HYDROMETRY_DISCOVERY_TIMEOUT)
        ):
            stations = [
                station for station in await client.discover(latitude, longitude, radius_km)
                if keep(station)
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
                if observation is None or observation.freshness(now, _RIVER_FRESHNESS) != "fresh":
                    continue
                age = (now - observation.measured_at).total_seconds() / 3600
                found.items[station.code_station] = station
                found.labels[station.code_station] = river_label(
                    station, observation.height, observation.flow, age,
                )
    except TimeoutError:
        _LOGGER.debug("River discovery time budget expired; usable: %d", len(found.items))
        error = "cannot_connect"
    except (ApiError, ValueError) as exc:
        _LOGGER.debug("River discovery failed: %s", type(exc).__name__)
        error = "cannot_connect"
    else:
        if failed:
            error = "cannot_connect"
        else:
            error = "no_stations" if not stations else "no_recent_stations"
    found.error = None if found.items else error
    return found


def nearest_rivers(stations: Iterable[HydrometricStation]) -> list[HydrometricStation]:
    return sorted(stations, key=lambda station: (station.distance_km or 0, station.code_station))


def river_entry(station: HydrometricStation) -> EntrySpec:
    return EntrySpec(
        unique_id=f"{HYDROMETRY_ENTRY_TYPE}:{station.code_station}",
        title=station.name,
        data={
            "entry_type": HYDROMETRY_ENTRY_TYPE,
            "code_station": station.code_station,
            "code_site": station.code_site,
            "name": station.name,
            "river": station.river,
        },
    )


# --- Flood-vigilance sections --------------------------------------------------

@dataclass
class SectionSearch:
    """Ranked nearby sections of a commune; ``error`` when none can be offered."""

    candidates: dict[str, Candidate] = field(default_factory=dict)
    error: str | None = None


async def load_vigicrues_referential(
    vigicrues: VigicruesClient, *, deadline: float | None = None,
) -> dict[str, str] | None:
    """The Vigicrues reference list, or ``None`` when it cannot be read."""
    try:
        async with asyncio.timeout_at(
            deadline if deadline is not None else deadline_in(VIGILANCE_LOOKUP_TIMEOUT)
        ):
            return await vigicrues.sections()
    except (ApiError, TimeoutError, ValueError) as exc:
        _LOGGER.debug("Vigicrues reference list failed: %s", type(exc).__name__)
        return None


async def find_vigilance_sections(
    referential: Mapping[str, str], sandre: SandreVicClient, centre: CommuneCentre,
    *, deadline: float | None = None,
) -> SectionSearch:
    """Sections around the public commune centre, ranked; any failure leaves the manual field.

    The caller loads the reference list and resolves the centre first, and
    stops before this search when either is missing.
    """
    search = SectionSearch()
    try:
        async with asyncio.timeout_at(
            deadline if deadline is not None else deadline_in(VIGILANCE_LOOKUP_TIMEOUT)
        ):
            box = search_box(centre.latitude, centre.longitude)
            traces = await sandre.sections_in_box(*box)
    except (ApiError, TimeoutError, ValueError) as exc:
        _LOGGER.debug("Section search failed: %s", type(exc).__name__)
        search.error = "section_search_unavailable"
        return search
    ranking = rank_candidates(traces.sections, centre.latitude, centre.longitude, dict(referential))
    _LOGGER.debug("Section search: %d candidates, %d outside, %d unreferenced, %d dropped",
                  len(ranking.candidates), ranking.outside, ranking.unreferenced, traces.dropped)
    search.candidates = {candidate.code: candidate for candidate in ranking.candidates}
    if not search.candidates:
        search.error = "no_section_nearby"
    return search


# --- Entries handed to ``async_step_import`` ------------------------------------

_GROUNDWATER_KEYS = frozenset({"bss_id", "code_bss", "aquifer_codes"})
_RIVER_KEYS = frozenset({"entry_type", "code_station", "code_site", "name", "river"})
_UDI_KEYS = frozenset({"entry_type", "commune_code", "edition_year", "networks"})
_UDI_COMMUNE = re.compile(r"(?:[0-9]{5}|2[AB][0-9]{3})")


def _text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def canonical_import(spec: Any, udi_entry_type: str) -> EntrySpec | None:
    """The entry an import may create, rebuilt from its fields, or ``None``.

    Only a piezometer, a river station or distribution networks; never a place.
    The unique_id and title are recomputed, so a spec cannot store a station
    twice under two identifiers, and unknown fields are refused.
    """
    if not isinstance(spec, EntrySpec) or not isinstance(spec.data, Mapping):
        return None
    data = dict(spec.data)
    keys = frozenset(data)
    if keys == _GROUNDWATER_KEYS:
        bss_id, aquifers = data["bss_id"], data["aquifer_codes"]
        if not (isinstance(bss_id, str) and _BSS_ID.fullmatch(bss_id) and _text(data["code_bss"])
                and isinstance(aquifers, list) and all(_text(code) for code in aquifers)):
            return None
        expected = EntrySpec(bss_id, f"Piézomètre {bss_id}", data)
    elif keys == _RIVER_KEYS and data["entry_type"] == HYDROMETRY_ENTRY_TYPE:
        if not (_text(data["code_station"]) and _text(data["name"])):
            return None
        expected = EntrySpec(f"{HYDROMETRY_ENTRY_TYPE}:{data['code_station']}", data["name"], data)
    elif keys == _UDI_KEYS and data["entry_type"] == udi_entry_type:
        commune, networks = data["commune_code"], data["networks"]
        if not (isinstance(commune, str) and _UDI_COMMUNE.fullmatch(commune) and commune != "00000"
                and isinstance(data["edition_year"], int)
                and isinstance(networks, dict) and networks):
            return None
        expected = EntrySpec(f"udi:{commune}", f"UDI · {commune}", data)
    else:
        return None
    if (spec.unique_id, spec.title) != (expected.unique_id, expected.title):
        return None
    return expected
