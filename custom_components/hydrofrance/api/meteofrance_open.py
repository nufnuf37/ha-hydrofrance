"""Météo-France daily rainfall without a key, through data.gouv.fr (#63).

Météo-France publishes one file per department, refreshed daily, and the
tabular API of data.gouv.fr reads single rows of it. Same values as the keyed
API, see docs/api/METEOFRANCE_EVIDENCE.md, usually two or three days late.
"""
from __future__ import annotations

import math
import re
from datetime import UTC, date, datetime, timedelta
from typing import Any

from .http import ApiResponseError, JsonClient
from .meteofrance import MAX_PERIOD, STATION_ID, RainStation, department_id
from .piezometry import distance_km

CATALOGUE_HOST = "www.data.gouv.fr"
TABLE_HOST = "tabular-api.data.gouv.fr"
HOSTS = frozenset({CATALOGUE_HOST, TABLE_HOST})
RESOURCES_URL = f"https://{CATALOGUE_HOST}/api/2/datasets/6569b51ae64326786e4e8e1a/resources/"
PAGE_SIZE = 200
# Days asked for the station list: old enough to be published, then older.
LIST_AGES = (5, 8)
_RESOURCE_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}")


def station_department(station_id: str) -> str:
    """Department prefix of an 8-digit station identifier."""
    return station_id[:3] if station_id.startswith(("97", "98")) else station_id[:2]


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _station(row: dict[str, Any]) -> str:
    # Text for departments 01 to 09, which keep their leading zero; a number elsewhere.
    value = row.get("NUM_POSTE")
    identity = str(value) if type(value) in (int, str) else ""
    if not STATION_ID.fullmatch(identity):
        raise ApiResponseError("Invalid station identifier")
    return identity


class OpenRainClient:
    """Same two operations as ``MeteoFranceClient``, with no key."""

    def __init__(self, http: JsonClient):
        self._http = http

    async def _table(self, department: str, year: int) -> str:
        """Rows of the current file of a department.

        Its name holds the two years it covers, so it changes every January:
        it is looked up each time instead of being stored. An older period is
        never used in its place; last year's file is, until the new one appears.
        """
        number = department_id(department)
        payload = await self._http.get(RESOURCES_URL, {
            "q": f"QUOT_departement_{number:02d}_periode", "page": 1, "page_size": 20,
        })
        data = payload.get("data") if isinstance(payload, dict) else None
        if not isinstance(data, list):
            raise ApiResponseError("Expected resource list")
        title = re.compile(rf"QUOT_departement_{number:02d}_periode_[0-9]{{4}}-([0-9]{{4}})_RR-T-Vent")
        found = []
        for row in data:
            if (isinstance(row, dict) and (match := title.fullmatch(str(row.get("title"))))
                    and int(match[1]) >= year - 1):
                found.append((int(match[1]), str(row.get("id"))))
        if not found or not _RESOURCE_ID.fullmatch(identity := max(found)[1]):
            raise ApiResponseError("No current rainfall file for this department")
        return f"https://{TABLE_HOST}/api/resources/{identity}/data/"

    async def _rows(self, url: str, params: dict[str, str | int | float]) -> list[dict[str, Any]]:
        payload = await self._http.get(url, {**params, "page_size": PAGE_SIZE})
        data = payload.get("data") if isinstance(payload, dict) else None
        meta = payload.get("meta") if isinstance(payload, dict) else None
        if not isinstance(data, list) or not all(isinstance(row, dict) for row in data):
            raise ApiResponseError("Expected rainfall rows")
        if not isinstance(meta, dict) or meta.get("total") != len(data):
            raise ApiResponseError("Incomplete rainfall rows")
        return data

    async def rain_stations(
        self, department: str, latitude: float, longitude: float,
    ) -> list[RainStation]:
        """Stations that measured rainfall a few days ago, nearest first."""
        today = datetime.now(UTC).date()
        url = await self._table(department, today.year)
        for age in LIST_AGES:
            stations = {}
            for row in await self._rows(url, {
                "AAAAMMJJ__exact": (today - timedelta(days=age)).isoformat(),
                "columns": "NUM_POSTE,NOM_USUEL,LAT,LON,RR",
            }):
                lat, lon, name = _number(row.get("LAT")), _number(row.get("LON")), row.get("NOM_USUEL")
                if _number(row.get("RR")) is None or lat is None or lon is None:
                    continue
                if abs(lat) > 90 or abs(lon) > 180:
                    continue
                identity = _station(row)
                stations[identity] = RainStation(
                    identity, name.strip() if isinstance(name, str) and name.strip() else identity,
                    lat, lon, distance_km(latitude, longitude, lat, lon),
                )
            if stations:
                return sorted(stations.values(), key=lambda s: (s.distance_km, s.station_id))
        return []

    async def daily_rain(self, station_id: str, start: date, end: date) -> dict[date, float]:
        """Daily rainfall in mm, both days included; a day without a value is absent."""
        if not STATION_ID.fullmatch(station_id):
            raise ValueError("Invalid station identifier")
        if not timedelta(0) <= end - start < min(MAX_PERIOD, timedelta(days=PAGE_SIZE - 1)):
            raise ValueError("Invalid period")
        days: dict[date, float] = {}
        for row in await self._rows(await self._table(station_department(station_id), end.year), {
            "NUM_POSTE__exact": station_id,
            "AAAAMMJJ__greater": start.isoformat(), "AAAAMMJJ__less": end.isoformat(),
            "columns": "NUM_POSTE,AAAAMMJJ,RR",
        }):
            if _station(row) != station_id:
                raise ApiResponseError("Upstream returned another station")
            if row.get("RR") is None:
                continue
            value = _number(row["RR"])
            try:
                day = date.fromisoformat(row["AAAAMMJJ"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ApiResponseError("Invalid rainfall date") from exc
            if value is None or value < 0 or not start <= day <= end or days.setdefault(day, value) != value:
                raise ApiResponseError("Invalid daily rainfall")
        return days
