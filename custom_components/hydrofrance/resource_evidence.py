"""Documented branches scoped to explicit public DIS observations."""

import re
from collections.abc import Iterable
from datetime import date

from .sise_upstream import UpstreamObservation

PARIS_NETWORK = "075000221"
PARIS_SAMPLE_DATE = date(2026, 1, 27)
MONTSOURIS = "075000211"
VOULZIE_CHAMPIGNY = "voulzie_champigny"
DOCUMENTED_LABELS = {VOULZIE_CHAMPIGNY: "Voulzie · Calcaires de Champigny"}
EAU_DE_PARIS_URL = "https://www.eaudeparis.fr/distribuer-leau"
BRGM_URL = "https://infoterre.brgm.fr/rapports/88-SGN-369-EEE.pdf#page=47"


def documented_resources(
    network: str, day: date, observations: Iterable[UpstreamObservation],
) -> dict[str, str]:
    """Offer the documented branch when its dated reservoir link was observed."""
    if network == PARIS_NETWORK and day == PARIS_SAMPLE_DATE and any(
        item.distribution_id == network and item.upstream_id == MONTSOURIS
        and item.sampled_on == day for item in observations
    ):
        return dict(DOCUMENTED_LABELS)
    return {}


def manual_resource_codes(value: str) -> list[str]:
    """Accept bounded identifiers and deduplicate them in input order."""
    codes = list(dict.fromkeys(part.strip().upper() for part in value.split(",")))
    if not 1 <= len(codes) <= 10 or any(
        not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{0,31}", code) for code in codes
    ):
        raise ValueError("Invalid resource identifiers")
    return codes
