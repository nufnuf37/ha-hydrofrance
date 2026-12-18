"""Vigicrues flood-vigilance adapter for the qualified subset of the services.

See docs/api/VIGICRUES_EVIDENCE.md. Vigilance levels follow Sandre
nomenclature 837 (1 green to 4 red). A section missing from the bulletin, an
unreadable level or an undated bulletin is reported as unknown, never as
green (rule of #9). Forecasts are a separate type from observations; current
observations stay with Hub'Eau Hydrometry (phase 4).
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from enum import IntEnum
import math
import re
from typing import Any

from .http import ApiResponseError, JsonClient, bounded_text

HOST = "www.vigicrues.gouv.fr"
BASE = f"https://{HOST}/services"
# The unversioned paths answer directly; ``v1.1/`` and ``1/`` redirect there,
# except prevision.json which only exists under ``v1.1/``.
VIGILANCE_URL = f"{BASE}/InfoVigiCru.geojson"
TRONCONS_URL = f"{BASE}/TronEntVigiCru.json"
FORECAST_URL = f"{BASE}/v1.1/prevision.json"
TRONCON_TYPE = "8"
STATION_TYPE = "7"
CLOCK_SKEW = timedelta(minutes=10)
_TRONCON_CODE = re.compile(r"^[A-Z0-9]{2,10}$")
_STATION_CODE = re.compile(r"^[A-Z0-9]{10}$")
_INSTANT = re.compile(
    r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-]\d{2}:\d{2})$")


class VigilanceLevel(IntEnum):
    """Sandre nomenclature 837."""

    GREEN = 1
    YELLOW = 2
    ORANGE = 3
    RED = 4


@dataclass(frozen=True, slots=True)
class SectionVigilance:
    code: str
    level: VigilanceLevel | None
    reason: str
    bulletin: str | None
    published_at: datetime | None


@dataclass(frozen=True, slots=True)
class VigilanceBulletin:
    reference: str | None
    published_at: datetime | None
    retrieved_at: datetime
    # Read levels only through for_section(), which applies the date checks.
    _levels: Mapping[str, VigilanceLevel]
    names: Mapping[str, str]
    invalid: frozenset[str]

    @property
    def covered(self) -> frozenset[str]:
        """Section codes with a readable level in this bulletin."""
        return frozenset(self._levels)

    def for_section(self, code: str) -> SectionVigilance:
        code = normalize_section_code(code)

        def result(level: VigilanceLevel | None, reason: str) -> SectionVigilance:
            return SectionVigilance(code, level, reason, self.reference, self.published_at)

        if self.published_at is None:
            return result(None, "bulletin_undated")
        if self.published_at > self.retrieved_at + CLOCK_SKEW:
            return result(None, "bulletin_in_future")
        if code in self.invalid:
            return result(None, "invalid_level")
        level = self._levels.get(code)
        if level is None:
            return result(None, "not_covered")
        return result(level, "official")


@dataclass(frozen=True, slots=True)
class SectionStation:
    code: str
    name: str | None


@dataclass(frozen=True, slots=True)
class Section:
    code: str
    name: str
    territory: str | None
    stations: tuple[SectionStation, ...]


@dataclass(frozen=True, slots=True)
class ForecastPoint:
    at: datetime
    low: float | None
    central: float
    high: float | None


@dataclass(frozen=True, slots=True)
class Forecast:
    """Official forecast, in m (H) or m³/s (Q); never an observation."""

    station: str
    quantity: str
    produced_at: datetime | None
    comment: str | None
    points: tuple[ForecastPoint, ...]
    dropped: int


def normalize_section_code(value: str) -> str:
    code = value.strip().upper() if isinstance(value, str) else ""
    if not _TRONCON_CODE.fullmatch(code):
        raise ValueError("Invalid Vigicrues section code")
    return code


def _station_code(value: str) -> str:
    code = value.strip().upper() if isinstance(value, str) else ""
    if not _STATION_CODE.fullmatch(code):
        raise ValueError("Invalid hydrometric station code")
    return code


def _text(value: Any) -> str | None:
    return (value.strip() or None) if isinstance(value, str) else None


def _instant(value: Any) -> datetime | None:
    if not (isinstance(value, str) and _INSTANT.fullmatch(value)):
        return None
    try:
        return datetime.fromisoformat(value).astimezone(timezone.utc)
    except (ValueError, OverflowError):
        return None


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    return number if math.isfinite(number) else None


def _reject_error_body(payload: Any) -> None:
    # Unknown codes come back as HTTP 200 with an error list.
    if isinstance(payload, list) and payload and all(
            isinstance(x, dict) and "error_msg" in x for x in payload):
        detail = bounded_text(payload[0].get("error_msg")) or "no detail"
        raise ApiResponseError(f"Vigicrues error: {detail}")


def _level(value: Any) -> VigilanceLevel | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    try:
        return VigilanceLevel(value)
    except ValueError:
        return None


def parse_bulletin(payload: Any, retrieved_at: datetime) -> VigilanceBulletin:
    if retrieved_at.tzinfo is None:
        raise ValueError("retrieved_at must be timezone-aware")
    _reject_error_body(payload)
    if not isinstance(payload, dict) or not isinstance(payload.get("features"), list):
        raise ApiResponseError("Invalid Vigicrues vigilance response")
    levels: dict[str, VigilanceLevel] = {}
    names: dict[str, str] = {}
    invalid: set[str] = set()
    for feature in payload["features"]:
        props = feature.get("properties") if isinstance(feature, dict) else None
        if not isinstance(props, dict) or props.get("TypEntCru") != TRONCON_TYPE:
            continue
        code = _text(props.get("CdEntCru"))
        if code is None:
            continue
        code = code.upper()
        name = _text(props.get("LbEntCru"))
        if name:
            names[code] = name
        level = _level(props.get("NivInfViCr"))
        if level is None or levels.get(code, level) != level:
            invalid.add(code)
        else:
            levels[code] = level
    for code in invalid:
        levels.pop(code, None)
    return VigilanceBulletin(
        reference=_text(payload.get("RefInfoVigiCru")),
        published_at=_instant(payload.get("DtHrInfoVigiCru")),
        retrieved_at=retrieved_at, _levels=levels, names=names, invalid=frozenset(invalid),
    )


def _entities(payload: Any) -> list[dict[str, Any]]:
    _reject_error_body(payload)
    rows = payload.get("ListEntVigiCru") if isinstance(payload, dict) else None
    if not isinstance(rows, list):
        raise ApiResponseError("Invalid Vigicrues entity response")
    return [row for row in rows if isinstance(row, dict)]


def parse_section(payload: Any, code: str) -> Section:
    rows = [r for r in _entities(payload)
            if r.get("CdEntVigiCru") == code and r.get("TypEntVigiCru") == TRONCON_TYPE]
    name = _text(rows[0].get("LbEntVigiCru")) if len(rows) == 1 else None
    if name is None:
        raise ApiResponseError("Vigicrues section not found")
    row = rows[0]
    parent = row.get("aNPlusUn")
    territory = (_text(parent.get("CdEntVigiCruSuperieur"))
                 if isinstance(parent, dict) and parent.get("TypEntVigiCruSuperieur") == "5"
                 else None)
    children = row.get("aNMoinsUn")
    stations = tuple(
        SectionStation(child["CdEntVigiCruInferieur"], _text(child.get("LbEntVigiCruInferieur")))
        for child in (children if isinstance(children, list) else [])
        if isinstance(child, dict) and child.get("TypEntVigiCruInferieur") == STATION_TYPE
        and isinstance(child.get("CdEntVigiCruInferieur"), str)
        and _STATION_CODE.fullmatch(child["CdEntVigiCruInferieur"])
    )
    return Section(code, name, territory, stations)


def parse_forecast(payload: Any, station: str, quantity: str) -> Forecast | None:
    """Return None when no forecast is published for the station."""
    simul = payload.get("Simul") if isinstance(payload, dict) else None
    if not isinstance(simul, dict) or not isinstance(simul.get("Prevs"), list):
        raise ApiResponseError("Invalid Vigicrues forecast response")
    if not simul["Prevs"]:
        # Live API: code 204 "Code de station inconnu" both for a station
        # without forecast and for a non-existent code.
        if payload.get("code") != 204 or simul.get("CdEntVigiCru") not in (None, station):
            raise ApiResponseError("Unexpected empty Vigicrues forecast")
        return None
    if (simul.get("CdEntVigiCru") != station or simul.get("GrdSimul") != quantity
            or simul.get("TypEntVigiCru") != STATION_TYPE):
        raise ApiResponseError("Vigicrues forecast for another station or quantity")
    points: list[ForecastPoint] = []
    dropped = 0
    for row in simul["Prevs"]:
        at = _instant(row.get("DtPrev")) if isinstance(row, dict) else None
        keys = ("ResMinPrev", "ResMoyPrev", "ResMaxPrev")
        values = [_number(row.get(k)) for k in keys] if isinstance(row, dict) else [None] * 3
        # A bound that is present but unreadable invalidates the point.
        readable = isinstance(row, dict) and all(
            row.get(k) is None or v is not None for k, v in zip(keys, values))
        low, central, high = values
        ordered = (low is None or central is None or low <= central) and (
            high is None or central is None or central <= high)
        if at is None or central is None or not ordered or not readable:
            dropped += 1
            continue
        points.append(ForecastPoint(at, low, central, high))
    points.sort(key=lambda p: p.at)
    return Forecast(
        station=station, quantity=quantity, produced_at=_instant(simul.get("DtProdSimul")),
        comment=_text(simul.get("CommentSimul")), points=tuple(points), dropped=dropped,
    )


class VigicruesClient:
    def __init__(self, http: JsonClient):
        self._http = http

    async def vigilance(self, now: datetime | None = None) -> VigilanceBulletin:
        retrieved_at = now or datetime.now(timezone.utc)
        if retrieved_at.tzinfo is None:
            raise ValueError("now must be timezone-aware")
        return parse_bulletin(await self._http.get(VIGILANCE_URL), retrieved_at)

    async def sections(self) -> dict[str, str]:
        """All vigilance sections of the reference list, code to name.

        A code listed twice with different names is ambiguous and left out.
        An answer without any readable section raises: an empty reference
        list would make every section look unknown (#58).
        """
        result: dict[str, str] = {}
        ambiguous: set[str] = set()
        for row in _entities(await self._http.get(TRONCONS_URL)):
            code, name = _text(row.get("CdEntVigiCru")), _text(row.get("LbEntVigiCru"))
            if not (code and name and row.get("TypEntVigiCru") == TRONCON_TYPE):
                continue
            code = code.upper()
            if result.get(code, name) != name:
                ambiguous.add(code)
            result[code] = name
        for code in ambiguous:
            result.pop(code)
        if not result:
            raise ApiResponseError("Empty Vigicrues section list")
        return result

    async def section(self, code: str) -> Section:
        code = normalize_section_code(code)
        payload = await self._http.get(
            TRONCONS_URL, {"CdEntVigiCru": code, "TypEntVigiCru": TRONCON_TYPE})
        return parse_section(payload, code)

    async def forecast(self, station: str, quantity: str = "H") -> Forecast | None:
        station = _station_code(station)
        if quantity not in ("H", "Q"):
            raise ValueError("Unsupported forecast quantity")
        params: dict[str, str | int | float] = {
            "CdEntVigiCru": station, "TypEntVigiCru": STATION_TYPE, "FormatDate": "iso"}
        if quantity == "Q":
            params["GrdSimul"] = "Q"
        return parse_forecast(await self._http.get(FORECAST_URL, params), station, quantity)
