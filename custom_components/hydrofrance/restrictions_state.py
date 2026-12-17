"""State of one restrictions entity from the last VigiEau collection (#55).

Pure module, without Home Assistant. It adds to the per-use permissions of
``restrictions.py`` what only a collector knows: the validity of the order on
the local date, the outcome and age of the last collection, and a reason that
blocks collection (home moved, invalid configuration). See
docs/RESTRICTIONS.md.

Rule of #9, applied asymmetrically: whatever is expired, not yet valid,
undated, stale or failed never stays an authorisation; a known restriction
stays visible until the data is stale, with its validity shown.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from enum import StrEnum
import json
from typing import Any

from .api.vigieau import RestrictionLookup, RestrictionOrder, RestrictionStatus
from .const import VIGIEAU_STALE_HOURS
from .restrictions import PermissionAssessment, UseAssessment, UsePermission, assess_theme

STALE_AFTER = timedelta(hours=VIGIEAU_STALE_HOURS)
# Attribute bounds: a text is kept whole or left out, never cut.
MAX_ITEMS = 30
MAX_ITEMS_BYTES = 8192
MAX_TEXT_LENGTH = 1000


class OrderValidity(StrEnum):
    IN_FORCE = "in_force"
    EXPIRED = "expired"
    NOT_YET_VALID = "not_yet_valid"
    DATES_UNKNOWN = "dates_unknown"
    # Confirmed absence of restriction, or no zone read: no order to judge.
    NO_ORDER = "no_order"


def order_validity(order: RestrictionOrder | None, today: date) -> OrderValidity:
    """Validity on ``today`` (local calendar date); the end date is inclusive."""
    if order is None or order.valid_from is None:
        return OrderValidity.DATES_UNKNOWN
    if order.valid_from > today:
        return OrderValidity.NOT_YET_VALID
    if order.valid_until is not None:
        return OrderValidity.EXPIRED if today > order.valid_until else OrderValidity.IN_FORCE
    # No readable end: in force only when the source says it has no end.
    return OrderValidity.IN_FORCE if order.open_ended else OrderValidity.DATES_UNKNOWN


@dataclass(frozen=True, slots=True)
class Collection:
    """What a profile's collector knows, without any location."""

    # Last successful lookup, kept across failures.
    lookup: RestrictionLookup | None
    # Whether the last attempt succeeded.
    succeeded: bool
    last_success_at: datetime | None
    # Reason that prevents any request (``home_changed``...), or None.
    blocked: str | None = None


def is_stale(collection: Collection, now: datetime, stale_after: timedelta = STALE_AFTER) -> bool:
    """Stale from ``stale_after`` after the last success; ages are taken in UTC."""
    last = collection.last_success_at
    if last is None:
        return True
    # Same-zone aware datetimes subtract as wall-clock time: compare in UTC.
    age = now.astimezone(timezone.utc) - last.astimezone(timezone.utc)
    return not timedelta(0) <= age < stale_after


@dataclass(frozen=True, slots=True)
class ThemeState:
    """State of one (water type, theme) entity."""

    permission: UsePermission
    reason: str
    validity: OrderValidity
    assessment: PermissionAssessment | None
    # Per-use states that the attributes must show as unknown.
    item_cap: frozenset[UsePermission] = frozenset()

    def __bool__(self) -> bool:
        raise TypeError("A use permission has no truth value; read .permission")


def theme_state(
    collection: Collection, water_type: str, theme: str, *,
    now: datetime, today: date, stale_after: timedelta = STALE_AFTER,
) -> ThemeState:
    unknown = UsePermission.UNKNOWN
    if collection.blocked is not None:
        return ThemeState(unknown, collection.blocked, OrderValidity.NO_ORDER, None)
    if collection.lookup is None:
        reason = "no_collection" if collection.succeeded else "collection_failed"
        return ThemeState(unknown, reason, OrderValidity.NO_ORDER, None)
    assessment = assess_theme(collection.lookup, water_type, theme)
    validity = (
        order_validity(assessment.zone.order, today) if assessment.zone is not None
        else OrderValidity.NO_ORDER
    )
    permission, reason = assessment.permission, assessment.reason
    if is_stale(collection, now, stale_after):
        permission, reason = unknown, "stale"
    elif validity is OrderValidity.EXPIRED:
        permission, reason = unknown, "order_expired"
    elif validity is OrderValidity.NOT_YET_VALID:
        permission, reason = unknown, "order_not_yet_valid"
    elif validity is OrderValidity.DATES_UNKNOWN and permission == UsePermission.ALLOWED:
        permission, reason = unknown, "order_dates_unknown"
    elif not collection.succeeded and permission == UsePermission.ALLOWED:
        permission, reason = unknown, "collection_failed"
    # Per-use states shown in the attributes follow the same rule.
    if reason in ("stale", "order_expired", "order_not_yet_valid"):
        cap = _ALL_DEFINITE
    elif validity is OrderValidity.DATES_UNKNOWN or not collection.succeeded:
        cap = frozenset({UsePermission.ALLOWED})
    else:
        cap = frozenset()
    return ThemeState(permission, reason, validity, assessment, cap)


_ALL_DEFINITE = frozenset({UsePermission.ALLOWED, UsePermission.PROHIBITED, UsePermission.CONDITIONAL})


ZONE_LEVEL_NONE = "none"


def zone_level(
    collection: Collection, water_type: str, *,
    now: datetime, today: date, stale_after: timedelta = STALE_AFTER,
) -> tuple[str | None, str]:
    """Severity of the zone for one water type, ``none`` for a confirmed absence.

    The level never qualifies a use. Same asymmetry as the permissions: a
    confirmed absence needs a successful, fresh collection.
    """
    if collection.blocked is not None:
        return None, collection.blocked
    if collection.lookup is None:
        return None, "no_collection" if collection.succeeded else "collection_failed"
    if is_stale(collection, now, stale_after):
        return None, "stale"
    try:
        result = collection.lookup.for_type(water_type)
    except KeyError:
        return None, "water_type_not_requested"
    if result.status is RestrictionStatus.NO_RESTRICTION_CONFIRMED:
        # Same checks as the permission model (restrictions.assess).
        if result.as_of is None or result.zone is not None:
            return None, "invalid_confirmation"
        if not collection.succeeded:
            return None, "collection_failed"
        return ZONE_LEVEL_NONE, "no_restriction_confirmed"
    if result.status is not RestrictionStatus.RESTRICTED or result.zone is None:
        return None, f"lookup_{result.reason}"
    validity = order_validity(result.zone.order, today)
    if validity is OrderValidity.EXPIRED:
        return None, "order_expired"
    if validity is OrderValidity.NOT_YET_VALID:
        return None, "order_not_yet_valid"
    return result.zone.severity, "restricted"


def _size(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False).encode("utf-8"))


def bounded_items(
    items: tuple[UseAssessment, ...], *, max_items: int = MAX_ITEMS,
    max_bytes: int = MAX_ITEMS_BYTES, max_text: int = MAX_TEXT_LENGTH,
    cap: frozenset[UsePermission] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """Uses as small attributes, with the number left out.

    A text longer than ``max_text`` is left out whole (``text_omitted``);
    the original order text is never shortened or rewritten. Per-use states
    in ``cap`` are shown as unknown, so an attribute never says more than the
    entity state.
    """
    kept: list[dict[str, Any]] = []
    used = 2  # "[]"
    for item in items:
        if len(kept) >= max_items:
            break
        permission = item.permission
        if cap is not None and permission in cap:
            permission = UsePermission.UNKNOWN
        row: dict[str, Any] = {"name": item.name, "permission": permission.value}
        if item.text is not None and len(item.text) > max_text:
            row["text_omitted"] = True
        else:
            row["text"] = item.text
        # json.dumps separates list items with ", ".
        size = _size(row) + (2 if kept else 0)
        if used + size > max_bytes:
            break
        kept.append(row)
        used += size
    return kept, len(items) - len(kept)


def _iso(value: date | datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def theme_attributes(state: ThemeState, theme: str, water_type: str) -> dict[str, Any]:
    """Bounded attributes: order texts kept as is, dates, source revision."""
    attributes: dict[str, Any] = {
        "reason": state.reason,
        "theme": theme,
        "water_type": water_type,
        "order_validity": state.validity.value,
    }
    assessment = state.assessment
    if assessment is None:
        return attributes
    attributes.update({
        "profile": assessment.profile,
        "as_of": _iso(assessment.as_of),
        "source_revision": assessment.source_revision,
        "retrieved_at": _iso(assessment.retrieved_at),
    })
    zone = assessment.zone
    if zone is not None:
        attributes.update({
            "zone_name": zone.name,
            "zone_code": zone.code,
            "zone_level": zone.severity,
        })
        order = zone.order
        if order is not None:
            attributes.update({
                "valid_from": _iso(order.valid_from),
                "valid_until": _iso(order.valid_until),
                "open_ended": order.open_ended,
                "document_url": order.document_url,
                "framework_url": order.framework_url,
            })
    items, omitted = bounded_items(assessment.items, cap=state.item_cap)
    attributes["items"] = items
    if omitted:
        attributes["items_omitted"] = omitted
    return {key: value for key, value in attributes.items() if value is not None}
