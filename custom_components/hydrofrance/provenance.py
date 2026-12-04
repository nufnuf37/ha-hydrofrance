"""Source and validity of assertions about water resources."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class EvidenceKind(StrEnum):
    """How the assertion was established."""

    OFFICIAL = "official"
    DATED_DOCUMENT = "dated_document"
    PROBABLE_MATCH = "probable_match"
    GEOGRAPHIC_INDICATION = "geographic_indication"
    USER_DECLARATION = "user_declaration"
    UNKNOWN = "unknown"


class EvidenceStatus(StrEnum):
    """Availability of an assertion at the requested date."""

    UNKNOWN = "unknown"
    SUPPORTED = "supported"
    CONFLICT = "conflict"


@dataclass(frozen=True, slots=True)
class Evidence:
    """One assertion about a relationship with a half-open validity period."""

    source: str
    kind: EvidenceKind
    retrieved_on: date
    asserts_link: bool | None
    valid_from: date | None = None
    valid_until: date | None = None
    source_version: str | None = None

    def __post_init__(self) -> None:
        if not self.source.strip():
            raise ValueError("Missing evidence source")
        if (
            self.valid_from is not None
            and self.valid_until is not None
            and self.valid_from >= self.valid_until
        ):
            raise ValueError("Invalid evidence validity period")
        if self.kind is EvidenceKind.UNKNOWN and self.asserts_link is not None:
            raise ValueError("Unknown evidence cannot assert a link")

    def applies_on(self, day: date) -> bool:
        """Check stated bounds without inferring an end date."""

        return (self.valid_from is None or self.valid_from <= day) and (
            self.valid_until is None or day < self.valid_until
        )


def assess_link(
    evidence: Iterable[Evidence], day: date
) -> tuple[EvidenceStatus, tuple[Evidence, ...]]:
    """Assess assertions about a single link, retaining their original provenance."""

    active = tuple(
        item for item in evidence if item.asserts_link is not None and item.applies_on(day)
    )
    if not active:
        return EvidenceStatus.UNKNOWN, active
    if len({item.asserts_link for item in active}) > 1:
        return EvidenceStatus.CONFLICT, active
    return EvidenceStatus.SUPPORTED, active
