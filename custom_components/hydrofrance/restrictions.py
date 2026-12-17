"""Per-use drought permissions derived from VigiEau results (#56).

See docs/RESTRICTIONS.md. VigiEau gives conditions, hours and exceptions only
as free text, so a use is classified from the start of that text with a short
list of explicit patterns, never from the zone severity. Rule of #9: missing,
unknown, incomplete or unrecognised data is never read as an authorisation.
A conditional state keeps the order text and is never reduced to a boolean.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
import re
import unicodedata

from .api.vigieau import (
    AlertZone,
    RestrictionLookup,
    RestrictionStatus,
    WaterTypeRestriction,
    WaterUse,
)


class UsePermission(StrEnum):
    ALLOWED = "allowed"
    PROHIBITED = "prohibited"
    CONDITIONAL = "conditional"
    UNKNOWN = "unknown"


# Whole normalised texts, trailing punctuation ignored. Only these exact
# phrases (observed on 17 December 2026) lead to a definite state.
_PROHIBITED_TEXTS = frozenset({
    "interdit", "interdits", "interdite", "interdites",
    "interdiction", "interdiction totale",
})
_NO_LIMITATION_TEXTS = frozenset({
    "pas de limitation sauf arrete specifique",
    "pas de limitation sauf arrete municipal specifique",
})
# A prohibition followed by any other text: hours, exceptions, scope.
_PROHIBITION_START = re.compile(r"^interdi(?:t|ts|te|tes|ction)\b")
# Authorisations, reductions and restrictions always come with conditions.
_CONDITIONS_START = re.compile(
    r"^(?:autoris(?:e|es|ee|ees|ation)|reduction|restrictions?|limitation)\b")
_INVISIBLE = dict.fromkeys(map(ord, "​‌‍⁠﻿"))
_TRAILING = " .;:!,"


def _normalise(text: str) -> str:
    """Comparison form only: the original text is always kept as is."""
    folded = unicodedata.normalize("NFKC", text).translate(_INVISIBLE)
    folded = " ".join(folded.replace("’", "'").split()).casefold()
    stripped = "".join(
        c for c in unicodedata.normalize("NFD", folded) if not unicodedata.combining(c))
    return stripped.rstrip(_TRAILING)


def classify_text(text: str | None) -> tuple[UsePermission, str]:
    """Classify an order text for one use; anything unrecognised is unknown."""
    if not isinstance(text, str):
        return UsePermission.UNKNOWN, "text_missing"
    normal = _normalise(text)
    if not normal:
        return UsePermission.UNKNOWN, "text_missing"
    if normal in _PROHIBITED_TEXTS:
        return UsePermission.PROHIBITED, "explicit_prohibition"
    if normal in _NO_LIMITATION_TEXTS:
        return UsePermission.ALLOWED, "no_limitation_text"
    if _PROHIBITION_START.match(normal):
        return UsePermission.CONDITIONAL, "prohibition_with_conditions"
    if _CONDITIONS_START.match(normal):
        return UsePermission.CONDITIONAL, "conditions_in_text"
    return UsePermission.UNKNOWN, "unrecognised_text"


class _NoTruth:
    """A permission is not a yes/no answer: refuse implicit truth tests."""

    __slots__ = ()

    def __bool__(self) -> bool:
        raise TypeError("A use permission has no truth value; read .permission")


@dataclass(frozen=True, slots=True)
class UseAssessment(_NoTruth):
    """One use of a restricted zone, with its order text kept verbatim."""

    permission: UsePermission
    reason: str
    use_id: int | None
    theme: str | None
    name: str
    text: str | None
    profiles: frozenset[str]


@dataclass(frozen=True, slots=True)
class PermissionAssessment(_NoTruth):
    """Permission for a selection of uses (one theme, one use) and water type."""

    permission: UsePermission
    reason: str
    water_type: str
    profile: str | None
    lookup_status: RestrictionStatus
    # Zone, severity, order dates and order links, as read by the adapter.
    zone: AlertZone | None
    as_of: datetime | None
    source_revision: str | None
    retrieved_at: datetime | None
    items: tuple[UseAssessment, ...] = ()


def assess_use(use: WaterUse) -> UseAssessment:
    permission, reason = classify_text(use.description)
    return UseAssessment(
        permission, reason, use.use_id, use.theme, use.name, use.description, use.profiles)


def _combine(items: tuple[UseAssessment, ...]) -> tuple[UsePermission, str]:
    """Never more permissive than any item; mixed definite states are conditional."""
    states = {item.permission for item in items}
    if len(states) == 1:
        permission = states.pop()
        reasons = {item.reason for item in items}
        return permission, reasons.pop() if len(reasons) == 1 else f"all_{permission}"
    if UsePermission.UNKNOWN in states:
        return UsePermission.UNKNOWN, "contains_unknown"
    return UsePermission.CONDITIONAL, "mixed"


def assess(
    lookup: RestrictionLookup, water_type: str, select: Callable[[WaterUse], bool],
) -> PermissionAssessment:
    """Permission of the uses chosen by ``select`` for one water type."""
    try:
        result: WaterTypeRestriction | None = lookup.for_type(water_type)
    except KeyError:
        result = None

    def report(
        permission: UsePermission, reason: str, items: tuple[UseAssessment, ...] = (),
    ) -> PermissionAssessment:
        return PermissionAssessment(
            permission, reason, water_type, lookup.profile,
            result.status if result else RestrictionStatus.UNKNOWN,
            result.zone if result else None,
            result.as_of if result else None,
            result.source_revision if result else None,
            lookup.retrieved_at, items,
        )

    if result is None:
        return report(UsePermission.UNKNOWN, "water_type_not_requested")
    if result.status is RestrictionStatus.NO_RESTRICTION_CONFIRMED:
        return report(UsePermission.ALLOWED, "no_restriction_confirmed")
    zone = result.zone
    if result.status is not RestrictionStatus.RESTRICTED or zone is None:
        return report(UsePermission.UNKNOWN, f"lookup_{result.reason}")
    if not zone.uses_complete:
        # An unreadable entry could be one of the selected uses.
        return report(UsePermission.UNKNOWN, "uses_incomplete")
    items = tuple(assess_use(use) for use in zone.uses if select(use))
    if not items:
        return report(UsePermission.UNKNOWN, "use_not_listed")
    return report(*_combine(items), items)


def assess_theme(lookup: RestrictionLookup, water_type: str, theme: str) -> PermissionAssessment:
    """Permission of every use of one VigiEau theme (e.g. "Arroser")."""
    return assess(lookup, water_type, lambda use: use.theme == theme)
