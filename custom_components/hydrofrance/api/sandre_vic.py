"""Sandre WFS of the Vigicrues reference data: vigilance section traces (#58).

See docs/api/VIGICRUES_EVIDENCE.md. The layer ``sa:TronEntVigiCru`` serves
the official trace of each flood-vigilance section (LineString or
MultiLineString, WGS84 longitude/latitude) and is filtered by a bounding box
on the server side. Traces only rank candidate sections around a public
commune centre: they are never stored, and nearness never proves that a
section concerns a place.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Any

from .http import ApiResponseError, JsonClient
from .vigicrues import TRONCON_TYPE, normalize_section_code

HOST = "services.sandre.eaufrance.fr"
WFS_URL = f"https://{HOST}/geo/vic"
LAYER = "sa:TronEntVigiCru"
CRS = "urn:ogc:def:crs:EPSG::4326"
# Live 17 Dec 2026: application/json is refused (HTTP 400, XML report).
OUTPUT_FORMAT = "application/json; subtype=geojson"
# A box wider than this is not a "nearby" search.
MAX_BOX_DEGREES = 2.0

Line = tuple[tuple[float, float], ...]


@dataclass(frozen=True, slots=True)
class SectionTrace:
    """One section of the WFS layer; ``lines`` are (longitude, latitude)."""

    code: str
    name: str
    lines: tuple[Line, ...]


@dataclass(frozen=True, slots=True)
class TraceResult:
    sections: tuple[SectionTrace, ...]
    # Features of the layer that could not be read (code, name or trace).
    dropped: int


def _position(value: Any) -> tuple[float, float] | None:
    if not isinstance(value, list) or len(value) < 2:
        return None
    lon, lat = value[0], value[1]
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (lon, lat)):
        return None
    lon, lat = float(lon), float(lat)
    if not (math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
        return None
    return (lon, lat)


def _line(value: Any) -> Line | None:
    if not isinstance(value, list) or not value:
        return None
    points = [_position(item) for item in value]
    if any(point is None for point in points):
        return None
    return tuple(p for p in points if p is not None)


def parse_geometry(geometry: Any) -> tuple[Line, ...] | None:
    """Lines of a LineString or MultiLineString; None when unreadable."""
    if not isinstance(geometry, dict):
        return None
    kind, coordinates = geometry.get("type"), geometry.get("coordinates")
    if kind == "LineString":
        raw = [coordinates]
    elif kind == "MultiLineString" and isinstance(coordinates, list) and coordinates:
        raw = coordinates
    else:
        return None
    lines = [_line(item) for item in raw]
    if any(line is None for line in lines):
        return None
    return tuple(line for line in lines if line is not None)


def parse_traces(payload: Any) -> TraceResult:
    if not isinstance(payload, dict) or payload.get("type") != "FeatureCollection":
        raise ApiResponseError("Invalid Sandre WFS response")
    features = payload.get("features")
    if not isinstance(features, list):
        raise ApiResponseError("Invalid Sandre WFS response")
    matched = payload.get("numberMatched")
    if isinstance(matched, int) and not isinstance(matched, bool) and matched != len(features):
        # A truncated page would hide sections: refuse it rather than rank a part.
        raise ApiResponseError("Incomplete Sandre WFS response")
    found: dict[str, SectionTrace | None] = {}
    dropped = 0
    for feature in features:
        trace = _trace(feature)
        if trace is None:
            dropped += 1
        elif trace.code in found:
            # The same code twice is ambiguous: none of its features is used.
            found[trace.code] = None
            dropped += 1
        else:
            found[trace.code] = trace
    sections = tuple(trace for trace in found.values() if trace is not None)
    dropped += sum(1 for trace in found.values() if trace is None)
    return TraceResult(sections, dropped)


def _trace(feature: Any) -> SectionTrace | None:
    props = feature.get("properties") if isinstance(feature, dict) else None
    if not isinstance(props, dict) or props.get("TypEntVigiCru") != TRONCON_TYPE:
        return None
    name = props.get("LbEntVigiCru")
    code = props.get("CdEntVigiCru")
    if not (isinstance(name, str) and name.strip() and isinstance(code, str)):
        return None
    try:
        code = normalize_section_code(code)
    except ValueError:
        return None
    lines = parse_geometry(feature.get("geometry"))
    return None if lines is None else SectionTrace(code, name.strip(), lines)


def _box(south: float, west: float, north: float, east: float) -> str:
    values = (south, west, north, east)
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values):
        raise ValueError("Invalid box")
    if not (-90 <= south < north <= 90 and -180 <= west < east <= 180):
        raise ValueError("Invalid box")
    if north - south > MAX_BOX_DEGREES or east - west > MAX_BOX_DEGREES:
        raise ValueError("Box too large")
    # WFS 2.0 with an EPSG URN: axis order latitude, longitude.
    return ",".join(f"{v:.5f}" for v in values) + f",{CRS}"


class SandreVicClient:
    def __init__(self, http: JsonClient):
        self._http = http

    async def sections_in_box(self, south: float, west: float, north: float, east: float) -> TraceResult:
        params: dict[str, str | int | float] = {
            "SERVICE": "WFS", "VERSION": "2.0.0", "REQUEST": "GetFeature",
            "TYPENAMES": LAYER, "OUTPUTFORMAT": OUTPUT_FORMAT, "SRSNAME": CRS,
            "BBOX": _box(south, west, north, east),
        }
        return parse_traces(await self._http.get(WFS_URL, params))
