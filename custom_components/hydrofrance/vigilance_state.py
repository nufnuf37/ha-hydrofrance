"""State of the flood-vigilance entities from the last Vigicrues collection (#59).

Pure module, without Home Assistant. It adds to the per-section levels of
``api/vigicrues.py`` what only a collector knows: the outcome and age of the
last collection and the age of the bulletin itself. See docs/VIGILANCE.md.

Rule of #9, applied asymmetrically as for restrictions (#55): green is never
shown from a stale bulletin, a stale collection or a failed attempt; a known
yellow, orange or red level stays visible until the data is stale. No level
is ever invented: a section absent from the bulletin stays unknown.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from .api.vigicrues import VigilanceBulletin, VigilanceLevel

# Bulletins are produced at least at 10:00 and 16:00 local time: the longest
# normal gap is the night (about 18 h). Past 24 h the bulletin is stale.
BULLETIN_STALE_AFTER = timedelta(hours=24)
# Default polling is 15 min (#59); past 3 h without a successful collection
# the last bulletin read is no longer trusted, whatever its own date.
COLLECTION_STALE_AFTER = timedelta(hours=3)

LEVEL_OPTIONS = ["green", "yellow", "orange", "red"]
VIGICRUES_URL = "https://www.vigicrues.gouv.fr/"
ATTRIBUTION = "Vigicrues — Service central Vigicrues, Licence Ouverte 2.0"


def level_name(level: VigilanceLevel | None) -> str | None:
    return None if level is None else level.name.lower()


def _age(now: datetime, then: datetime) -> timedelta:
    # A naive datetime would silently be read as local time: refuse it.
    if now.tzinfo is None or then.tzinfo is None:
        raise ValueError("datetimes must be timezone-aware")
    # Same-zone aware datetimes subtract as wall-clock time: compare in UTC.
    return now.astimezone(UTC) - then.astimezone(UTC)


@dataclass(frozen=True, slots=True)
class Collection:
    """What the vigilance collector knows, without any location."""

    # Last successfully parsed bulletin, kept across failures.
    bulletin: VigilanceBulletin | None
    # Whether the last attempt succeeded.
    succeeded: bool
    last_success_at: datetime | None


def collection_stale(collection: Collection, now: datetime,
                     stale_after: timedelta = COLLECTION_STALE_AFTER) -> bool:
    last = collection.last_success_at
    if last is None:
        return True
    return not timedelta(0) <= _age(now, last) < stale_after


def bulletin_stale(bulletin: VigilanceBulletin, now: datetime,
                   stale_after: timedelta = BULLETIN_STALE_AFTER) -> bool:
    """Stale when undated or older than ``stale_after``.

    A bulletin dated more than the clock tolerance (10 min) in the future is
    not stale here: the adapter already reports it as unknown
    (``bulletin_in_future``); within the tolerance it is read as fresh.
    """
    if bulletin.published_at is None:
        return True
    return _age(now, bulletin.published_at) >= stale_after


@dataclass(frozen=True, slots=True)
class SectionState:
    """State of one tracked section entity."""

    level: VigilanceLevel | None
    reason: str
    bulletin: str | None
    published_at: datetime | None
    retrieved_at: datetime | None

    def __bool__(self) -> bool:
        raise TypeError("A vigilance state has no truth value; read .level")


def section_state(collection: Collection, code: str, *, now: datetime) -> SectionState:
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    bulletin = collection.bulletin
    if bulletin is None:
        reason = "no_collection" if collection.succeeded else "collection_failed"
        return SectionState(None, reason, None, None, None)
    found = bulletin.for_section(code)

    def result(level: VigilanceLevel | None, reason: str) -> SectionState:
        return SectionState(level, reason, found.bulletin, found.published_at, bulletin.retrieved_at)

    if collection_stale(collection, now):
        return result(None, "stale")
    if found.level is None:
        return result(None, found.reason)
    if bulletin_stale(bulletin, now):
        return result(None, "bulletin_stale")
    if not collection.succeeded and found.level is VigilanceLevel.GREEN:
        return result(None, "collection_failed")
    return result(found.level, found.reason)


def highest_level(states: Iterable[SectionState]) -> tuple[VigilanceLevel | None, str]:
    """Highest level over the tracked sections.

    A known yellow or worse is shown even when another section is unknown;
    green is only shown when every section is officially green.
    """
    states = list(states)
    if not states:
        return None, "no_section"
    known = [state.level for state in states if state.level is not None]
    if known and max(known) > VigilanceLevel.GREEN:
        return max(known), "official"
    if len(known) == len(states):
        return VigilanceLevel.GREEN, "official"
    return None, "section_unknown"


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def section_attributes(state: SectionState, name: str | None, code: str) -> dict[str, Any]:
    """Bounded attributes, without the section code (it stays in the unique id).

    A name that contains the code (a label repeating it) is left out.
    """
    if name is not None and code.strip().upper() in name.upper():
        name = None
    attributes: dict[str, Any] = {
        "reason": state.reason,
        "section_name": name,
        "bulletin": state.bulletin,
        "published_at": _iso(state.published_at),
        "retrieved_at": _iso(state.retrieved_at),
        "official_url": VIGICRUES_URL,
    }
    return {key: value for key, value in attributes.items() if value is not None}
