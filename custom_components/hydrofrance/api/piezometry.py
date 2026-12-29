"""Hub'Eau adapters for the qualified subset of the piezometry API."""
from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time
from typing import Any

from ..models import GroundwaterObservation
from .http import ApiResponseError, JsonClient

BASE = "https://hubeau.eaufrance.fr/api/v1/niveaux_nappes"


@dataclass(frozen=True, slots=True)
class Station:
    bss_id: str
    code_bss: str
    longitude: float
    latitude: float
    aquifer_codes: tuple[str, ...]
    distance_km: float
    commune: str = ""
    last_reference_date: str | None = None


@dataclass(frozen=True, slots=True)
class StationReference:
    bss_id: str
    code_bss: str
    aquifer_codes: tuple[str, ...]
    commune: str
    name: str | None = None
    commune_insee: str | None = None
    investigation_depth_m: float | None = None


@dataclass(frozen=True, slots=True)
class HistoricalObservation:
    """An ADES observation and its source date and quality labels."""

    observation: GroundwaterObservation
    source_date: date
    qualification: str | None
    status: str | None


def station_reference(row: dict[str, Any]) -> StationReference:
    bss_id, code = row.get("bss_id"), row.get("code_bss")
    if not (isinstance(bss_id, str) and bss_id and isinstance(code, str) and code):
        raise ApiResponseError("Invalid station identity")
    codes = row.get("codes_bdlisa") or []
    if not isinstance(codes, list) or not all(isinstance(item, str) for item in codes):
        raise ApiResponseError("Invalid aquifer codes")
    commune = row.get("nom_commune")
    name = row.get("libelle_pe")
    commune_insee = row.get("code_commune_insee")
    depth = row.get("profondeur_investigation")
    return StationReference(
        bss_id=bss_id,
        code_bss=code,
        aquifer_codes=tuple(codes),
        commune=commune if isinstance(commune, str) else "",
        name=(name.strip() or None) if isinstance(name, str) else None,
        commune_insee=(commune_insee or None) if isinstance(commune_insee, str) else None,
        investigation_depth_m=(
            float(depth)
            if isinstance(depth, (float, int)) and not isinstance(depth, bool)
            and math.isfinite(depth) and depth >= 0
            else None
        ),
    )


def distance_km(lat: float, lon: float, lat2: float, lon2: float) -> float:
    a = (math.sin(math.radians(lat2 - lat) / 2) ** 2
         + math.cos(math.radians(lat)) * math.cos(math.radians(lat2))
         * math.sin(math.radians(lon2 - lon) / 2) ** 2)
    return 6371.0 * 2 * math.asin(math.sqrt(max(0.0, min(1.0, a))))


def rows(payload: Any) -> list[dict[str, Any]]:
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ApiResponseError("Expected Hub'Eau data envelope")
    if any(not isinstance(row, dict) for row in payload["data"]):
        raise ApiResponseError("Invalid Hub'Eau row")
    return payload["data"]


def number(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ApiResponseError("Invalid measurement")
    return float(value)


def parse_observation(row: dict[str, Any], retrieved_at: datetime) -> GroundwaterObservation:
    try:
        bss_id, code = row["bss_id"], row["code_bss"]
        if not isinstance(bss_id, str) or not isinstance(code, str):
            raise ValueError("Invalid station identity")
        measured_at = datetime.fromisoformat(row["date_mesure"])
        if measured_at.utcoffset() is None:
            raise ValueError("Missing timezone")
        return GroundwaterObservation(
            bss_id, code, measured_at.astimezone(UTC), retrieved_at,
            number(row.get("profondeur_nappe")), number(row.get("niveau_eau_ngf")),
        )
    except (KeyError, TypeError, ValueError, OverflowError) as exc:
        raise ApiResponseError("Invalid groundwater observation") from exc


def parse_historical_observation(
    row: dict[str, Any], retrieved_at: datetime
) -> HistoricalObservation:
    try:
        bss_id, code = row["bss_id"], row["code_bss"]
        if not isinstance(bss_id, str) or not isinstance(code, str):
            raise ValueError("Invalid station identity")
        timestamp = row["timestamp_mesure"]
        if type(timestamp) is not int:
            raise ValueError("Expected integer epoch milliseconds")
        source_date = date.fromisoformat(row["date_mesure"])
        measured_at = datetime.fromtimestamp(timestamp / 1000, tz=UTC)
        if abs((source_date - measured_at.date()).days) > 1:
            raise ValueError("Timestamp inconsistent with source date")
        qualification, status = row.get("qualification"), row.get("statut")
        if any(value is not None and not isinstance(value, str) for value in (qualification, status)):
            raise ValueError("Invalid quality labels")
        observation = GroundwaterObservation(
            bss_id, code, measured_at, retrieved_at,
            number(row.get("profondeur_nappe")), number(row.get("niveau_nappe_eau")),
        )
        return HistoricalObservation(observation, source_date, qualification, status)
    except (KeyError, TypeError, ValueError, OverflowError, OSError) as exc:
        raise ApiResponseError("Invalid historical groundwater observation") from exc


class PiezometryClient:
    def __init__(self, http: JsonClient):
        self._http = http

    async def station_by_id(self, bss_id: str) -> StationReference | None:
        payload = await self._http.get(BASE + "/stations", {
            "bss_id": bss_id, "size": 2, "format": "json",
        })
        stations = rows(payload)
        if not stations:
            return None
        if len(stations) != 1 or payload.get("next") or stations[0].get("bss_id") != bss_id:
            raise ApiResponseError("Expected one station matching the identifier")
        return station_reference(stations[0])

    async def latest(self, bss_id: str, code_bss: str | None = None) -> GroundwaterObservation | None:
        if not isinstance(bss_id, str) or not bss_id.strip():
            raise ValueError("Station identifier required")
        payload = await self._http.get(BASE + "/chroniques_tr", {
            "bss_id": bss_id, "size": 3, "sort": "desc", "format": "json",
        })
        if not rows(payload) and code_bss:
            payload = await self._http.get(BASE + "/chroniques_tr", {
                "code_bss": code_bss, "size": 3, "sort": "desc", "format": "json",
            })
        retrieved_at = datetime.now(UTC)
        observations = [parse_observation(row, retrieved_at) for row in rows(payload)]
        if any(obs.bss_id != bss_id for obs in observations):
            raise ApiResponseError("Upstream returned another station")
        return max(observations, key=lambda obs: obs.measured_at, default=None)

    async def historical_window(
        self, bss_id: str, start: date, end: date, *, page_size: int = 100, max_pages: int = 10
    ) -> list[HistoricalObservation]:
        """Read an ADES window with an inclusive start and exclusive end date."""
        if not isinstance(bss_id, str) or not bss_id.strip():
            raise ValueError("Station identifier required")
        if not (type(start) is date and type(end) is date and 1 <= (end - start).days <= 31):
            raise ValueError("History window must cover between 1 and 31 calendar days")
        if not (1 <= page_size <= 100 and 1 <= max_pages <= 10):
            raise ValueError("Invalid history pagination bounds")
        start_at = datetime.combine(start, time.min, UTC)
        end_at = datetime.combine(end, time.min, UTC)
        found: dict[datetime, HistoricalObservation] = {}
        expected_count = None
        received = 0
        for page in range(1, max_pages + 1):
            payload = await self._http.get(BASE + "/chroniques", {
                "bss_id": bss_id, "date_debut_mesure": start.isoformat(),
                "date_fin_mesure": end.isoformat(), "sort": "asc", "format": "json",
                "size": page_size, "page": page,
            })
            records = rows(payload)
            count = payload.get("count")
            if type(count) is not int or count < 0 or len(records) > page_size:
                raise ApiResponseError("Invalid history page size or count")
            if count > page_size * max_pages:
                raise ApiResponseError("History pagination limit reached")
            if expected_count is not None and count != expected_count:
                raise ApiResponseError("History count changed during pagination")
            expected_count = count
            received += len(records)
            retrieved_at = datetime.now(UTC)
            for raw in records:
                item = parse_historical_observation(raw, retrieved_at)
                observation = item.observation
                if observation.bss_id != bss_id or not start_at <= observation.measured_at <= end_at:
                    raise ApiResponseError("History row outside the requested station or dates")
                if observation.measured_at == end_at:
                    # Hub'Eau can include the final midnight in adjacent date queries.
                    continue
                previous = found.get(observation.measured_at)
                if previous is not None:
                    comparable = replace(item, observation=replace(
                        observation, retrieved_at=previous.observation.retrieved_at
                    ))
                    if comparable != previous:
                        raise ApiResponseError("Conflicting history observations at the same instant")
                    continue
                found[observation.measured_at] = item
            if not payload.get("next"):
                if received != expected_count:
                    raise ApiResponseError("Incomplete history response")
                return [found[instant] for instant in sorted(found)]
            if not records or received >= expected_count:
                raise ApiResponseError("Unexpected history continuation")
        raise ApiResponseError("History pagination limit reached")

    async def discover(self, lat: float, lon: float, radius_km: float = 20,
                       max_pages: int = 10, *, bdlisa_code: str | None = None) -> list[Station]:
        """Stations within a radius; with a BDLISA code, only those listing exactly that code.

        Hub'Eau ignores unknown parameters without an error, so the aquifer
        filter (``code_bdlisa``) is always checked again on each row (#240).
        """
        if not (-89 <= lat <= 89 and -180 <= lon <= 180 and 1 <= radius_km <= 100
                and 1 <= max_pages <= 20):
            raise ValueError("Invalid search bounds")
        dy = radius_km / 110.5
        dx = radius_km / (110.5 * math.cos(math.radians(lat)))
        if lat-dy < -90 or lat+dy > 90 or lon-dx < -180 or lon+dx > 180:
            raise ValueError("Search crosses unsupported geographic boundary")
        bbox = ",".join(str(round(v, 6)) for v in (lon-dx, lat-dy, lon+dx, lat+dy))
        aquifer = {} if bdlisa_code is None else {"code_bdlisa": bdlisa_code}
        found: dict[str, Station] = {}
        for page in range(1, max_pages + 1):
            payload = await self._http.get(BASE + "/stations", {
                "bbox": bbox, "size": 100, "page": page, "format": "json", **aquifer,
            })
            for row in rows(payload):
                try:
                    geometry = row["geometry"]
                    if geometry["type"] != "Point":
                        continue
                    x, y = geometry["coordinates"][:2]
                    if not (isinstance(x, (int, float)) and isinstance(y, (int, float))
                            and -180 <= x <= 180 and -90 <= y <= 90):
                        continue
                    distance = distance_km(lat, lon, y, x)
                    if distance <= radius_km:
                        reference = station_reference(row)
                        if bdlisa_code is not None and bdlisa_code not in reference.aquifer_codes:
                            continue
                        reference_date = row.get("date_fin_mesure")
                        found[reference.bss_id] = Station(
                            reference.bss_id, reference.code_bss, x, y, reference.aquifer_codes,
                            distance, reference.commune,
                            reference_date if isinstance(reference_date, str) else None,
                        )
                except (ApiResponseError, KeyError, ValueError, TypeError, IndexError):
                    continue
            if not payload.get("next"):
                return sorted(found.values(), key=lambda s: (s.distance_km, s.bss_id))
        raise ApiResponseError("Station pagination limit reached")
