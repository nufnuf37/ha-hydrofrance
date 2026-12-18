"""Review candidates from explicit Sandre point-of-water identifiers."""

import re
from collections.abc import Iterable
from dataclasses import dataclass

from .api.piezometry import StationReference

_BSS = re.compile(r"(?:BSS[0-9A-Z]{7}|[0-9]{5}X[0-9]{4}/[0-9A-Z()_-]+)")
_BDLISA = re.compile(r"[0-9]{3}[A-Z]{2}[0-9]{2}")
_MODERN_BSS = re.compile(r"BSS[0-9A-Z]{7}")


def is_modern_bss(code: str) -> bool:
    """Return whether a declared identifier has the modern national BSS format."""

    return bool(_MODERN_BSS.fullmatch(code.strip().upper()))


@dataclass(frozen=True, slots=True, order=True)
class AquiferCandidate:
    """A BDLISA code reported for a measurement station with the same BSS code."""

    station_bss_id: str
    bdlisa_code: str


@dataclass(frozen=True, slots=True)
class AbstractionAquiferReview:
    """Point-level comparison. Every proposed association requires confirmation."""

    matching_station_ids: tuple[str, ...]
    candidates: tuple[AquiferCandidate, ...]

    @property
    def requires_confirmation(self) -> bool:
        return bool(self.candidates)

    @property
    def ambiguous(self) -> bool:
        return len(self.matching_station_ids) > 1 or len(self.candidates) > 1


def find_aquifer_candidates(
    point_type: str,
    national_water_point_code: str | None,
    stations: Iterable[StationReference],
) -> AbstractionAquiferReview:
    """Compare exact BSS identifiers for a Sandre groundwater abstraction point."""

    code = (national_water_point_code or "").strip().upper()
    if point_type != "SOUT" or not _BSS.fullmatch(code):
        return AbstractionAquiferReview((), ())

    matching_stations: set[str] = set()
    candidates: set[AquiferCandidate] = set()
    for station in stations:
        if code not in (station.bss_id.upper(), station.code_bss.upper()):
            continue
        matching_stations.add(station.bss_id)
        candidates.update(
            AquiferCandidate(station.bss_id, aquifer)
            for aquifer in station.aquifer_codes
            if _BDLISA.fullmatch(aquifer)
        )
    return AbstractionAquiferReview(tuple(sorted(matching_stations)), tuple(sorted(candidates)))


def merge_reviews(reviews: Iterable[AbstractionAquiferReview]) -> AbstractionAquiferReview:
    """Combine the reviews of several declared identifiers without choosing any candidate."""

    stations: set[str] = set()
    candidates: set[AquiferCandidate] = set()
    for review in reviews:
        stations.update(review.matching_station_ids)
        candidates.update(review.candidates)
    return AbstractionAquiferReview(tuple(sorted(stations)), tuple(sorted(candidates)))
