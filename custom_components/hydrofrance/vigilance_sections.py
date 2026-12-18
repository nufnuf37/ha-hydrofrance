"""Flood-vigilance sections of a place: candidates, manual codes, stored data (#58).

Pure module. Candidates are the official section traces (Sandre WFS) within
a radius of the public commune centre, ranked by distance to the trace,
never to a hydrometric station. Nearness is only a hint: nothing is selected
automatically and the user may add any section of the Vigicrues reference
list by its code. A section is stored only once the Vigicrues reference list
has confirmed it. Stored data: code, name and origin of each section; never
a distance, a coordinate or a commune code.
"""
from __future__ import annotations

import math
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from .api.sandre_vic import MAX_BOX_DEGREES, Line, SectionTrace
from .api.vigicrues import normalize_section_code

SEARCH_RADIUS_KM = 10.0
MAX_SECTIONS = 10
ORIGIN_PROPOSED = "proposed"
ORIGIN_MANUAL = "manual"
ORIGINS = (ORIGIN_PROPOSED, ORIGIN_MANUAL)
EARTH_RADIUS_KM = 6371.0088
_KM_PER_DEGREE = math.pi * EARTH_RADIUS_KM / 180
_SEPARATORS = re.compile(r"[\s,;]+")


@dataclass(frozen=True, slots=True)
class Candidate:
    code: str
    name: str
    distance_km: float


@dataclass(frozen=True, slots=True)
class Ranking:
    candidates: tuple[Candidate, ...]
    # Traces farther than the radius (the box is wider than the circle).
    outside: int
    # Traces missing from the Vigicrues reference list: never offered.
    unreferenced: int


@dataclass(frozen=True, slots=True)
class SectionChoice:
    code: str
    name: str
    origin: str


def search_box(latitude: float, longitude: float, radius_km: float = SEARCH_RADIUS_KM
               ) -> tuple[float, float, float, float]:
    """South, west, north, east of a box containing the search circle.

    Raises ValueError for a box the Sandre search does not accept: wider
    than ``MAX_BOX_DEGREES`` or crossing the antimeridian (no French
    section is there; manual entry stays available).
    """
    if not (-80 <= latitude <= 80 and -180 <= longitude <= 180 and 0 < radius_km <= 50):
        raise ValueError("Invalid search point or radius")
    dlat = radius_km / _KM_PER_DEGREE
    dlon = radius_km / (_KM_PER_DEGREE * math.cos(math.radians(latitude)))
    if 2 * dlon > MAX_BOX_DEGREES or 2 * dlat > MAX_BOX_DEGREES:
        raise ValueError("Search box too large")
    if longitude - dlon < -180 or longitude + dlon > 180:
        raise ValueError("Search box crosses the antimeridian")
    return (latitude - dlat, longitude - dlon, latitude + dlat, longitude + dlon)


def _segment_distance(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    dx, dy = bx - ax, by - ay
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / length2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def distance_to_trace_km(latitude: float, longitude: float, lines: Sequence[Line]) -> float | None:
    """Shortest distance from a point to a trace, in km; None without a vertex.

    Local equirectangular projection around the point: accurate to well
    under 1 % within the search radius, which is all a ranking needs.
    """
    scale = math.cos(math.radians(latitude))

    def project(position: tuple[float, float]) -> tuple[float, float]:
        lon, lat = position
        return ((lon - longitude) * scale * _KM_PER_DEGREE, (lat - latitude) * _KM_PER_DEGREE)

    best: float | None = None
    for line in lines:
        points = [project(position) for position in line]
        if len(points) == 1:
            points.append(points[0])
        for (ax, ay), (bx, by) in zip(points, points[1:], strict=False):
            distance = _segment_distance(0.0, 0.0, ax, ay, bx, by)
            if best is None or distance < best:
                best = distance
    return best


def rank_candidates(traces: Iterable[SectionTrace], latitude: float, longitude: float,
                    referential: Mapping[str, str], radius_km: float = SEARCH_RADIUS_KM) -> Ranking:
    """Sections of the reference list whose trace lies within the radius.

    The name comes from the Vigicrues reference list, the source of the
    bulletin read by #59. Sorted by distance, then code.
    """
    candidates: list[Candidate] = []
    outside = unreferenced = 0
    for trace in traces:
        distance = distance_to_trace_km(latitude, longitude, trace.lines)
        if distance is None or distance > radius_km:
            outside += 1
        elif trace.code not in referential:
            unreferenced += 1
        else:
            candidates.append(Candidate(trace.code, referential[trace.code], distance))
    candidates.sort(key=lambda c: (c.distance_km, c.code))
    return Ranking(tuple(candidates), outside, unreferenced)


def candidate_label(candidate: Candidate) -> str:
    return f"{candidate.code} · {candidate.name} · {candidate.distance_km:.1f} km"


def parse_manual_codes(text: str | None) -> list[str]:
    """Codes typed by the user, normalized and deduplicated in order.

    Raises ValueError for a malformed code.
    """
    codes: list[str] = []
    for token in _SEPARATORS.split(text or ""):
        if token:
            code = normalize_section_code(token)
            if code not in codes:
                codes.append(code)
    return codes


def vigilance_data(choices: Sequence[SectionChoice]) -> dict[str, Any]:
    """Data of a ``vigilance`` subentry; raises ValueError when invalid."""
    if not 1 <= len(choices) <= MAX_SECTIONS:
        raise ValueError("Invalid number of sections")
    sections: list[dict[str, str]] = []
    seen: set[str] = set()
    for choice in choices:
        code = normalize_section_code(choice.code)
        name = choice.name.strip() if isinstance(choice.name, str) else ""
        if code in seen or not name or choice.origin not in ORIGINS:
            raise ValueError("Invalid section choice")
        seen.add(code)
        sections.append({"code": code, "name": name, "origin": choice.origin})
    return {"sections": sections}


def stored_sections(data: Mapping[str, Any]) -> list[SectionChoice]:
    """Readable sections of stored data; malformed rows are skipped."""
    rows = data.get("sections")
    result: list[SectionChoice] = []
    seen: set[str] = set()
    for row in rows if isinstance(rows, list) else []:
        if not isinstance(row, Mapping):
            continue
        raw, name, origin = row.get("code"), row.get("name"), row.get("origin")
        if not isinstance(raw, str):
            continue
        try:
            code = normalize_section_code(raw)
        except ValueError:
            continue
        if code in seen or not isinstance(name, str) or not name.strip() or origin not in ORIGINS:
            continue
        seen.add(code)
        result.append(SectionChoice(code, name.strip(), str(origin)))
    return result
