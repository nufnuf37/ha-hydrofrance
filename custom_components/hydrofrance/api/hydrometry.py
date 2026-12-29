"""Hub'Eau Hydrometry v2 adapter for the qualified subset of the API.

See docs/api/HYDROMETRY_EVIDENCE.md: heights are published in mm and
discharges in l/s, dates in UTC; real-time data cover about one month.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from typing import Any

from ..models import HydrometricObservation, HydrometricReading
from .http import ApiResponseError, JsonClient
from .piezometry import distance_km, number, rows

BASE = "https://hubeau.eaufrance.fr/api/v2/hydrometrie"
LATEST_WINDOW = timedelta(hours=26)
LATEST_MAX_ROWS = 1000
VARIATION_TOLERANCE = timedelta(minutes=30)
WEEK = timedelta(days=7)
# Readings around one past instant: a one-hour span, even at a 1-minute step.
REFERENCE_MAX_ROWS = 150
# Daily means over about 31 years: 11,400 rows, 1 MB with these fields only.
DAILY_MAX_ROWS = 12_000
DAILY_MAX_SPAN = timedelta(days=32 * 366)
DAILY_FIELDS = "code_station,date_obs_elab,resultat_obs_elab"
# Source units: H in millimetres, Q in litres per second.
_SI_FACTOR = {"H": 0.001, "Q": 0.001}
STATION_CODE = re.compile(r"^[A-Z0-9]{10}$")


@dataclass(frozen=True, slots=True)
class HydrometricStation:
    code_station: str
    code_site: str
    name: str
    river: str | None
    commune: str | None
    commune_insee: str | None
    longitude: float | None
    latitude: float | None
    in_service: bool | None
    closed_at: str | None
    station_type: str | None
    distance_km: float | None = None
    # Heights are measured from the gauge zero; its altitude, when published.
    zero_altitude_m: float | None = None
    # Raw Hub'Eau code of the altitude system; its Sandre labels are not qualified.
    altitude_system_code: int | None = None


def normalize_station_code(value: str) -> str:
    code = value.strip().upper() if isinstance(value, str) else ""
    if not STATION_CODE.fullmatch(code):
        raise ValueError("Invalid hydrometric station code")
    return code


def _text(value: Any) -> str | None:
    return (value.strip() or None) if isinstance(value, str) else None


def _altitude(value: Any) -> float | None:
    """Gauge-zero altitude in metres; an absent or invalid value stays unknown."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        return None
    return float(value)


def _system_code(value: Any) -> int | None:
    return value if type(value) is int and value >= 0 else None


def station_reference(row: dict[str, Any]) -> HydrometricStation:
    code, site = row.get("code_station"), row.get("code_site")
    if not (isinstance(code, str) and code and isinstance(site, str) and site):
        raise ApiResponseError("Invalid hydrometric station identity")
    lon, lat = None, None
    geometry = row.get("geometry")
    if isinstance(geometry, dict) and geometry.get("type") == "Point":
        coords = geometry.get("coordinates")
        if (isinstance(coords, list) and len(coords) >= 2
                and all(type(v) in (int, float) and math.isfinite(v) for v in coords[:2])
                and -180 <= coords[0] <= 180 and -90 <= coords[1] <= 90):
            lon, lat = float(coords[0]), float(coords[1])
    in_service = row.get("en_service")
    return HydrometricStation(
        code_station=code,
        code_site=site,
        name=_text(row.get("libelle_station")) or code,
        river=_text(row.get("libelle_cours_eau")),
        commune=_text(row.get("libelle_commune")),
        commune_insee=_text(row.get("code_commune_station")),
        longitude=lon,
        latitude=lat,
        in_service=in_service if isinstance(in_service, bool) else None,
        closed_at=_text(row.get("date_fermeture_station")),
        station_type=_text(row.get("type_station")),
        zero_altitude_m=(altitude := _altitude(row.get("altitude_ref_alti_station"))),
        altitude_system_code=_system_code(row.get("code_systeme_alti_site"))
        if altitude is not None else None,
    )


def parse_reading(row: dict[str, Any]) -> tuple[str, str, HydrometricReading] | None:
    """Return (station, quantity, reading); None for a row without a value."""
    try:
        station, quantity = row["code_station"], row["grandeur_hydro"]
        if not isinstance(station, str) or quantity not in _SI_FACTOR:
            raise ValueError("Invalid station or quantity")
        value = number(row.get("resultat_obs"))
        if value is None:
            # A missing value is never converted to zero.
            return None
        measured_at = datetime.fromisoformat(row["date_obs"])
        if measured_at.utcoffset() is None:
            raise ValueError("Missing timezone")
        labels = [row.get(key) for key in (
            "libelle_qualification_obs", "libelle_statut", "libelle_methode_obs",
        )]
        if any(label is not None and not isinstance(label, str) for label in labels):
            raise ValueError("Invalid quality labels")
        return station, quantity, HydrometricReading(
            value * _SI_FACTOR[quantity], measured_at.astimezone(UTC), *labels,
        )
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ApiResponseError("Invalid hydrometric observation") from exc


def reference_near(
    readings: list[HydrometricReading], target: datetime,
) -> HydrometricReading | None:
    """Pick the reading closest to target, within tolerance; never estimated."""
    if not readings:
        return None
    best = min(readings, key=lambda r: (abs(r.measured_at - target), r.measured_at))
    return best if abs(best.measured_at - target) <= VARIATION_TOLERANCE else None


def reference_24h(readings: list[HydrometricReading]) -> HydrometricReading | None:
    """Pick the reading closest to 24 h before the latest, within tolerance."""
    if not readings:
        return None
    return reference_near(readings, readings[0].measured_at - timedelta(hours=24))


def _label_rank(reading: HydrometricReading) -> tuple[bool, str, str, str]:
    """Prefer a reviewed status over raw data, then a stable text order."""
    return (reading.status not in (None, "Brute"), reading.status or "",
            reading.qualification or "", reading.method or "")


class HydrometryClient:
    def __init__(self, http: JsonClient):
        self._http = http

    async def station_by_code(self, code: str) -> HydrometricStation | None:
        code = normalize_station_code(code)
        payload = await self._http.get(BASE + "/referentiel/stations", {
            "code_station": code, "size": 2, "format": "json",
        })
        stations = rows(payload)
        if not stations:
            return None
        if len(stations) != 1 or payload.get("next") or stations[0].get("code_station") != code:
            raise ApiResponseError("Expected one station matching the identifier")
        return station_reference(stations[0])

    async def latest(
        self, code: str, *, now: datetime | None = None,
        window: timedelta = LATEST_WINDOW, max_rows: int = LATEST_MAX_ROWS,
    ) -> HydrometricObservation | None:
        """Read recent H and Q for one station in one request.

        The default 26-hour window also feeds the 24-hour change. Discovery
        probes use a short window and few rows; their references stay empty.
        """
        code = normalize_station_code(code)
        now = now or datetime.now(UTC)
        if now.utcoffset() is None:
            raise ValueError("Timestamp must be timezone aware")
        if not (timedelta(hours=1) <= window <= LATEST_WINDOW and 1 <= max_rows <= LATEST_MAX_ROWS):
            raise ValueError("Invalid observation window")
        since = now.astimezone(UTC) - window
        payload = await self._http.get(BASE + "/observations_tr", {
            "code_entite": code, "grandeur_hydro": "H,Q",
            "date_debut_obs": since.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sort": "desc", "size": max_rows, "format": "json",
        })
        retrieved_at = datetime.now(UTC)
        series: dict[str, dict[datetime, HydrometricReading]] = {"H": {}, "Q": {}}
        records = rows(payload)
        # A truncated window may miss the reading closest to 24 hours ago.
        count = payload.get("count")
        truncated = (
            bool(payload.get("next")) or (type(count) is int and count > len(records))
            or window < LATEST_WINDOW
        )
        for raw in records:
            if raw.get("code_station") != code:
                raise ApiResponseError("Upstream returned another station")
            parsed = parse_reading(raw)
            if parsed is None:
                continue
            _, quantity, reading = parsed
            previous = series[quantity].get(reading.measured_at)
            if previous is not None:
                if previous.value != reading.value:
                    raise ApiResponseError("Conflicting observations at the same instant")
                # Same value with other labels: keep a deterministic choice.
                reading = max(previous, reading, key=_label_rank)
            series[quantity][reading.measured_at] = reading
        # Sort locally: the source order is not relied upon.
        ordered = {
            quantity: [values[t] for t in sorted(values, reverse=True)]
            for quantity, values in series.items()
        }
        if not ordered["H"] and not ordered["Q"]:
            return None
        return HydrometricObservation(
            code_station=code,
            retrieved_at=retrieved_at,
            height=ordered["H"][0] if ordered["H"] else None,
            flow=ordered["Q"][0] if ordered["Q"] else None,
            height_24h=None if truncated else reference_24h(ordered["H"]),
            flow_24h=None if truncated else reference_24h(ordered["Q"]),
        )

    async def reference_at(
        self, code: str, quantity: str, target: datetime,
    ) -> HydrometricReading | None:
        """Read the value closest to one past instant (7-day change, #247).

        One small request: only the readings within the tolerance around target.
        """
        code = normalize_station_code(code)
        if quantity not in _SI_FACTOR:
            raise ValueError("Invalid quantity")
        if target.utcoffset() is None:
            raise ValueError("Timestamp must be timezone aware")
        target = target.astimezone(UTC)
        payload = await self._http.get(BASE + "/observations_tr", {
            "code_entite": code, "grandeur_hydro": quantity,
            "date_debut_obs": (target - VARIATION_TOLERANCE).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "date_fin_obs": (target + VARIATION_TOLERANCE).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "sort": "desc", "size": REFERENCE_MAX_ROWS, "format": "json",
        })
        records = rows(payload)
        count = payload.get("count")
        if payload.get("next") or (type(count) is int and count > len(records)):
            # A truncated span may miss the closest reading.
            return None
        readings: dict[datetime, HydrometricReading] = {}
        for raw in records:
            if raw.get("code_station") != code:
                raise ApiResponseError("Upstream returned another station")
            parsed = parse_reading(raw)
            if parsed is None or parsed[1] != quantity:
                continue
            reading = parsed[2]
            previous = readings.get(reading.measured_at)
            if previous is not None:
                # Same rule as the latest observation: a conflict is an error,
                # the same value with other labels keeps the reviewed status.
                if previous.value != reading.value:
                    raise ApiResponseError("Conflicting observations at the same instant")
                reading = max(previous, reading, key=_label_rank)
            readings[reading.measured_at] = reading
        return reference_near(list(readings.values()), target)

    async def daily_flows(self, code: str, start: date, end: date) -> dict[date, float]:
        """Published daily mean discharges (QmnJ) in m³/s, both dates included (#242).

        A day without a value is absent, and so is a day published twice with
        different values: neither is ever replaced.
        """
        code = normalize_station_code(code)
        if not (type(start) is date and type(end) is date
                and timedelta(0) <= end - start <= DAILY_MAX_SPAN):
            raise ValueError("Invalid daily discharge period")
        payload = await self._http.get(BASE + "/obs_elab", {
            "code_entite": code, "grandeur_hydro_elab": "QmnJ",
            "date_debut_obs_elab": start.isoformat(), "date_fin_obs_elab": end.isoformat(),
            "size": DAILY_MAX_ROWS, "fields": DAILY_FIELDS, "format": "json",
        })
        records = rows(payload)
        if payload.get("next"):
            raise ApiResponseError("Incomplete daily discharge series")
        daily: dict[date, float] = {}
        conflicts: set[date] = set()
        for raw in records:
            if raw.get("code_station") != code:
                raise ApiResponseError("Upstream returned another station")
            value = number(raw.get("resultat_obs_elab"))
            try:
                day = date.fromisoformat(raw["date_obs_elab"])
            except (KeyError, TypeError, ValueError) as exc:
                raise ApiResponseError("Invalid daily discharge date") from exc
            if not start <= day <= end:
                raise ApiResponseError("Daily discharge outside the requested period")
            if value is None:
                continue
            value *= _SI_FACTOR["Q"]
            if daily.setdefault(day, value) != value:
                conflicts.add(day)
        return {day: value for day, value in daily.items() if day not in conflicts}

    async def discover(
        self, lat: float, lon: float, radius_km: float = 20, *,
        in_service_only: bool = True, max_pages: int = 10,
    ) -> list[HydrometricStation]:
        if not (-89 <= lat <= 89 and -180 <= lon <= 180 and 1 <= radius_km <= 100
                and 1 <= max_pages <= 20):
            raise ValueError("Invalid search bounds")
        dy = radius_km / 110.5
        dx = radius_km / (110.5 * math.cos(math.radians(lat)))
        if lat - dy < -90 or lat + dy > 90 or lon - dx < -180 or lon + dx > 180:
            raise ValueError("Search crosses unsupported geographic boundary")
        bbox = ",".join(str(round(v, 6)) for v in (lon - dx, lat - dy, lon + dx, lat + dy))
        params: dict[str, str | int | float] = {"bbox": bbox, "size": 100, "format": "json"}
        if in_service_only:
            params["en_service"] = "true"
        found: dict[str, HydrometricStation] = {}
        for page in range(1, max_pages + 1):
            payload = await self._http.get(BASE + "/referentiel/stations", {**params, "page": page})
            for row in rows(payload):
                try:
                    station = station_reference(row)
                except ApiResponseError:
                    continue
                if station.latitude is None or station.longitude is None:
                    continue
                if in_service_only and station.in_service is False:
                    continue
                distance = distance_km(lat, lon, station.latitude, station.longitude)
                if distance <= radius_km:
                    found[station.code_station] = replace(station, distance_km=distance)
            if not payload.get("next"):
                return sorted(found.values(), key=lambda s: (s.distance_km or 0, s.code_station))
        raise ApiResponseError("Station pagination limit reached")

