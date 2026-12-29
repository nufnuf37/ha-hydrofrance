"""Météo-France daily climatology (DPClim v1): stations and daily rainfall (#61, #63).

Official contract: the OpenAPI document of the portal, read on 2026-12-29, see
docs/api/METEOFRANCE_EVIDENCE.md. Data are ordered, then fetched as a CSV file.
Each user has their own key; it is only sent in a header, to one host, and is
never part of a URL, a log line or an exception.
"""
from __future__ import annotations

import asyncio
import csv
import io
import json
import math
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Any

from .http import ApiError, ApiResponseError, ApiUnavailable, JsonClient
from .piezometry import distance_km

HOST = "public-api.meteofrance.fr"
BASE = f"https://{HOST}/public/DPClim/v1"
STATION_ID = re.compile(r"[0-9]{8}")
MAX_PERIOD = timedelta(days=366)
FILE_POLLS = 12
FILE_POLL_SECONDS = 5.0
_JSON = ("application/json",)
_CSV = ("text/csv", "text/plain")


class ApiKeyRefused(ApiError):
    """The key is missing, wrong, expired or not subscribed to this API."""


@dataclass(frozen=True, slots=True)
class RainStation:
    station_id: str
    name: str
    latitude: float
    longitude: float
    distance_km: float


def department_id(code: str) -> int:
    """Department number expected by Météo-France, from an INSEE department code."""
    if code in ("2A", "2B"):
        return 20
    if code == "976":  # Mayotte
        return 985
    if not re.fullmatch(r"[0-9]{2,3}", code):
        raise ValueError("Invalid department code")
    return int(code)


def _coordinate(value: Any, limit: int) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) and abs(value) <= limit else None


def parse_daily_rain(body: bytes, station_id: str) -> dict[date, float]:
    """Daily rainfall (RR) in mm; a day without a value is absent, never zero."""
    try:
        reader = csv.DictReader(io.StringIO(body.decode("utf-8-sig")), delimiter=";")
        if not {"POSTE", "DATE", "RR"} <= set(reader.fieldnames or ()):
            raise ApiResponseError("Unexpected daily rainfall columns")
        days: dict[date, float] = {}
        for row in reader:
            if (row["POSTE"] or "").strip().zfill(8) != station_id:
                raise ApiResponseError("Upstream returned another station")
            text = (row["RR"] or "").strip()
            if not text:
                continue
            value = float(text.replace(",", "."))
            raw = (row["DATE"] or "").strip()
            if not re.fullmatch(r"[0-9]{8}", raw) or not math.isfinite(value) or value < 0:
                raise ApiResponseError("Invalid daily rainfall")
            days[date(int(raw[:4]), int(raw[4:6]), int(raw[6:]))] = value
        return days
    except (UnicodeError, ValueError, csv.Error) as exc:
        raise ApiResponseError("Invalid daily rainfall file") from exc


class MeteoFranceClient:
    def __init__(self, http: JsonClient, api_key: str, *,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        api_key = api_key.strip()
        # Header value: printable ASCII only, so it cannot inject another header.
        if not re.fullmatch(r"[!-~]{16,8192}", api_key):
            raise ValueError("Invalid API key format")
        self._http = http
        self._headers = {"apikey": api_key, "Accept": "*/*"}
        self._sleep = sleep

    async def _request(self, path: str, params: dict[str, str | int | float],
                       accepted: tuple[str, ...], statuses: tuple[int, ...]) -> tuple[int, bytes]:
        try:
            return await self._http.fetch(
                BASE + path, params, accepted=accepted, statuses=statuses, headers=self._headers,
            )
        except ApiResponseError as exc:
            if exc.status in (401, 403):
                raise ApiKeyRefused("API key refused") from None
            raise

    @staticmethod
    def _json(body: bytes) -> Any:
        try:
            return json.loads(body)
        except (ValueError, UnicodeError) as exc:
            raise ApiResponseError("Invalid JSON response") from exc

    async def rain_stations(
        self, department: str, latitude: float, longitude: float,
    ) -> list[RainStation]:
        """Open stations measuring rainfall in a department, nearest first."""
        _, body = await self._request("/liste-stations/quotidienne", {
            "id-departement": department_id(department), "parametre": "precipitation",
        }, _JSON, (200,))
        payload = self._json(body)
        if not isinstance(payload, list):
            raise ApiResponseError("Expected station list")
        stations = []
        for row in payload:
            if not isinstance(row, dict) or row.get("posteOuvert") is not True:
                continue
            identity, name = str(row.get("id", "")).zfill(8), row.get("nom")
            lat, lon = _coordinate(row.get("lat"), 90), _coordinate(row.get("lon"), 180)
            if not STATION_ID.fullmatch(identity) or lat is None or lon is None:
                continue
            stations.append(RainStation(
                identity, name.strip() if isinstance(name, str) and name.strip() else identity,
                lat, lon, distance_km(latitude, longitude, lat, lon),
            ))
        return sorted(stations, key=lambda s: (s.distance_km, s.station_id))

    async def daily_rain(self, station_id: str, start: date, end: date) -> dict[date, float]:
        """Order, wait for and read the daily rainfall of a period, both days included."""
        if not STATION_ID.fullmatch(station_id):
            raise ValueError("Invalid station identifier")
        if not timedelta(0) <= end - start < MAX_PERIOD:
            raise ValueError("Invalid period")
        _, body = await self._request("/commande-station/quotidienne", {
            "id-station": station_id,
            "date-deb-periode": f"{start.isoformat()}T00:00:00Z",
            "date-fin-periode": f"{end.isoformat()}T23:59:59Z",
        }, _JSON, (202,))
        payload = self._json(body)
        answer = payload.get("elaboreProduitAvecDemandeResponse") if isinstance(payload, dict) else None
        order = str(answer.get("return", "")) if isinstance(answer, dict) else ""
        if not re.fullmatch(r"[0-9]{1,30}", order):
            raise ApiResponseError("Invalid order identifier")
        for _ in range(FILE_POLLS):
            await self._sleep(FILE_POLL_SECONDS)
            status, body = await self._request(
                "/commande/fichier", {"id-cmde": order}, _CSV, (200, 201, 204),
            )
            if status != 204:
                days = parse_daily_rain(body, station_id)
                if any(not start <= day <= end for day in days):
                    raise ApiResponseError("Daily rainfall outside the requested period")
                return days
        raise ApiUnavailable("Ordered file not ready")
