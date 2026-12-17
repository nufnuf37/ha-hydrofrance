"""VigiEau drought-restriction adapter for the qualified subset of the API.

See docs/api/VIGIEAU_EVIDENCE.md. Only ``GET /api/zones/v2`` is used: unlike
``/api/zones``, it reports per water type whether the absence of a zone is
confirmed (``confirmed_none``) or simply unknown (``unavailable``). Rule of
#9: missing, unknown or failed data is never interpreted as an authorisation,
so every doubtful case yields ``RestrictionStatus.UNKNOWN``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from enum import StrEnum
import math
import re
from typing import Any

from .http import ApiResponseError, JsonClient

HOST = "api.vigieau.gouv.fr"
BASE = f"https://{HOST}/api"
PROFILES = ("particulier", "entreprise", "collectivite", "exploitation")
WATER_TYPES = ("AEP", "SUP", "SOU")
SEVERITIES = ("vigilance", "alerte", "alerte_renforcee", "crise")
_PROFILE_FLAGS = {
    "particulier": "concerneParticulier",
    "entreprise": "concerneEntreprise",
    "collectivite": "concerneCollectivite",
    "exploitation": "concerneExploitation",
}
_INSEE = re.compile(r"^(?:\d{5}|2[AB]\d{3})$")


class RestrictionStatus(StrEnum):
    RESTRICTED = "restricted"
    NO_RESTRICTION_CONFIRMED = "no_restriction_confirmed"
    UNKNOWN = "unknown"


@dataclass(frozen=True, slots=True)
class WaterUse:
    use_id: int | None
    theme: str | None
    name: str
    description: str | None
    profiles: frozenset[str]


@dataclass(frozen=True, slots=True)
class RestrictionOrder:
    order_id: int | None
    valid_from: date | None
    valid_until: date | None
    document_url: str | None
    framework_url: str | None


@dataclass(frozen=True, slots=True)
class AlertZone:
    zone_id: int
    code: str | None
    name: str
    water_type: str
    severity: str
    department: str | None
    influenced_resource: bool | None
    order: RestrictionOrder | None
    uses: tuple[WaterUse, ...]


@dataclass(frozen=True, slots=True)
class WaterTypeRestriction:
    water_type: str
    status: RestrictionStatus
    reason: str
    zone: AlertZone | None = None
    as_of: datetime | None = None
    source_revision: str | None = None


@dataclass(frozen=True, slots=True)
class RestrictionLookup:
    profile: str | None
    retrieved_at: datetime
    results: tuple[WaterTypeRestriction, ...]

    def for_type(self, water_type: str) -> WaterTypeRestriction:
        for result in self.results:
            if result.water_type == water_type:
                return result
        raise KeyError(water_type)


def normalize_commune(value: str) -> str:
    code = value.strip().upper() if isinstance(value, str) else ""
    if not _INSEE.fullmatch(code):
        raise ValueError("Invalid INSEE commune code")
    return code


def _validate(profile: str | None, water_types: tuple[str, ...]) -> None:
    # The live API answers an unknown profile with zones whose use list is
    # empty, and an unknown zone type with no zone at all: both look like an
    # authorisation, so they are refused before any request.
    if profile is not None and profile not in PROFILES:
        raise ValueError("Unsupported VigiEau profile")
    if not water_types or any(kind not in WATER_TYPES for kind in water_types):
        raise ValueError("Unsupported VigiEau water type")


def _text(value: Any) -> str | None:
    return (value.strip() or None) if isinstance(value, str) else None


def _day(value: Any) -> date | None:
    text = _text(value)
    if text is None:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _instant(value: Any) -> datetime | None:
    text = _text(value)
    if text is None:
        return None
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else None


def _order(value: Any) -> RestrictionOrder | None:
    if not isinstance(value, dict):
        return None
    order_id = value.get("id")
    return RestrictionOrder(
        order_id=order_id if isinstance(order_id, int) else None,
        valid_from=_day(value.get("dateDebutValidite")),
        valid_until=_day(value.get("dateFinValidite")),
        document_url=_text(value.get("cheminFichier")),
        framework_url=_text(value.get("cheminFichierArreteCadre")),
    )


def _use(value: Any) -> WaterUse | None:
    if not isinstance(value, dict):
        return None
    name = _text(value.get("nom"))
    if name is None:
        return None
    use_id = value.get("id")
    return WaterUse(
        use_id=use_id if isinstance(use_id, int) else None,
        theme=_text(value.get("thematique")),
        name=name,
        description=_text(value.get("description")),
        profiles=frozenset(p for p, flag in _PROFILE_FLAGS.items() if value.get(flag) is True),
    )


def parse_zone(row: Any) -> AlertZone | None:
    """Return a zone, or None when its identity, type or severity is unusable."""
    if not isinstance(row, dict):
        return None
    zone_id, kind, severity = row.get("id"), row.get("type"), row.get("niveauGravite")
    name = _text(row.get("nom"))
    if not (isinstance(zone_id, int) and kind in WATER_TYPES and severity in SEVERITIES and name):
        return None
    raw_uses = row.get("usages")
    uses = tuple(u for u in (_use(x) for x in raw_uses) if u) if isinstance(raw_uses, list) else ()
    influenced = row.get("ressourceInfluencee")
    return AlertZone(
        zone_id=zone_id, code=_text(row.get("code")), name=name, water_type=kind,
        severity=severity, department=_text(row.get("departement")),
        influenced_resource=influenced if isinstance(influenced, bool) else None,
        order=_order(row.get("arrete")), uses=uses,
    )


def _unknown(kind: str, reason: str, availability: Any = None) -> WaterTypeRestriction:
    meta = availability if isinstance(availability, dict) else {}
    return WaterTypeRestriction(
        kind, RestrictionStatus.UNKNOWN, reason,
        as_of=_instant(meta.get("asOf")), source_revision=_text(meta.get("sourceRevision")),
    )


def evaluate(payload: Any, water_type: str) -> WaterTypeRestriction:
    """Classify one water type of a ``/zones/v2`` response."""
    if not isinstance(payload, dict) or not isinstance(payload.get("zones"), list):
        raise ApiResponseError("Invalid VigiEau zones response")
    availability = payload.get("availability")
    meta = availability.get(water_type) if isinstance(availability, dict) else None
    if not isinstance(meta, dict):
        return _unknown(water_type, "availability_missing")
    rows = [z for z in payload["zones"] if isinstance(z, dict) and z.get("type") == water_type]
    status = meta.get("status")
    as_of, revision = _instant(meta.get("asOf")), _text(meta.get("sourceRevision"))
    if status == "confirmed_none":
        if rows:
            return _unknown(water_type, "inconsistent_availability", meta)
        if as_of is None:
            return _unknown(water_type, "confirmation_undated", meta)
        return WaterTypeRestriction(
            water_type, RestrictionStatus.NO_RESTRICTION_CONFIRMED, "confirmed_none",
            as_of=as_of, source_revision=revision,
        )
    if status != "available":
        return _unknown(water_type, "unavailable" if status == "unavailable" else "unknown_status", meta)
    if not rows:
        return _unknown(water_type, "available_without_zone", meta)
    if len(rows) > 1:
        return _unknown(water_type, "multiple_zones", meta)
    zone = parse_zone(rows[0])
    if zone is None:
        return _unknown(water_type, "invalid_zone", meta)
    return WaterTypeRestriction(
        water_type, RestrictionStatus.RESTRICTED, zone.severity,
        zone=zone, as_of=as_of, source_revision=revision,
    )


class VigiEauClient:
    """Read the restrictions applicable to a commune or a point."""

    def __init__(self, http: JsonClient):
        self._http = http

    async def restrictions(
        self, *, commune: str | None = None, latitude: float | None = None,
        longitude: float | None = None, profile: str | None = None,
        water_types: tuple[str, ...] = WATER_TYPES, now: datetime | None = None,
    ) -> RestrictionLookup:
        _validate(profile, water_types)
        params: dict[str, str | int | float] = {}
        if commune is not None:
            if latitude is not None or longitude is not None:
                raise ValueError("Use either a commune or coordinates")
            params["commune"] = normalize_commune(commune)
        elif latitude is not None and longitude is not None:
            if not (math.isfinite(latitude) and math.isfinite(longitude)
                    and -90 <= latitude <= 90 and -180 <= longitude <= 180):
                raise ValueError("Invalid coordinates")
            params["lat"], params["lon"] = latitude, longitude
        else:
            raise ValueError("A commune or coordinates are required")
        if profile is not None:
            params["profil"] = profile
        retrieved_at = now or datetime.now(timezone.utc)
        try:
            payload = await self._http.get(f"{BASE}/zones/v2", params)
        except ApiResponseError as exc:
            # 409 signals an ambiguous location (several zones of one type) or
            # conflicting restrictions; the commune alone cannot decide.
            if exc.status != 409:
                raise
            return RestrictionLookup(profile, retrieved_at, tuple(
                _unknown(kind, "ambiguous_location") for kind in water_types))
        return RestrictionLookup(
            profile, retrieved_at, tuple(evaluate(payload, kind) for kind in water_types))
