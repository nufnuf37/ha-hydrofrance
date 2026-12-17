"""Per-use drought permissions derived from VigiEau results (#56).

See docs/RESTRICTIONS.md. VigiEau gives conditions, hours and exceptions only
as free text, so a use is classified from the start of that text with a short
list of explicit patterns, never from the zone severity. Rule of #9: missing,
unknown, incomplete or unrecognised data is never read as an authorisation.
A conditional state keeps the order text and is never reduced to a boolean.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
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
from .restrictions_profile import theme_key_or_none


class UsePermission(StrEnum):
    ALLOWED = "allowed"
    PROHIBITED = "prohibited"
    CONDITIONAL = "conditional"
    UNKNOWN = "unknown"

    def __bool__(self) -> bool:
        # Every member is a non-empty string: refuse "if permission:".
        raise TypeError("A use permission has no truth value; compare it explicitly")


# Whole normalised texts, with at most one final full stop. Only these exact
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
# Zero-width space separates words; joiners and BOM are dropped.
_INVISIBLE: dict[int, str | None] = {
    0x200B: " ", 0x200C: None, 0x200D: None, 0x2060: None, 0xFEFF: None}
# French accents only (grave, acute, circumflex, diaeresis, cedilla) on a
# vowel or c: any other combining mark (strike-through, overlay, accent on
# punctuation...) makes the text unknown.
_ACCENTS = frozenset("\u0300\u0301\u0302\u0308\u0327")
_ACCENTED = frozenset("aeiouyc")


def _normalise(text: str) -> str | None:
    """Comparison form only: the original text is always kept as is."""
    folded = unicodedata.normalize("NFC", text).translate(_INVISIBLE)
    # lower(), not casefold(): no compatibility folding (long s, ligatures).
    folded = " ".join(folded.replace("\u2019", "'").split()).lower()
    kept: list[str] = []
    for char in unicodedata.normalize("NFD", folded):
        if unicodedata.combining(char):
            if char not in _ACCENTS or not kept or kept[-1] not in _ACCENTED:
                return None
            continue
        kept.append(char)
    normal = "".join(kept)
    # One final full stop only: an ellipsis or a colon may announce more text.
    return normal[:-1].rstrip() if normal.endswith(".") and not normal.endswith("..") else normal


def classify_text(text: str | None) -> tuple[UsePermission, str]:
    """Classify an order text for one use; anything unrecognised is unknown."""
    if not isinstance(text, str):
        return UsePermission.UNKNOWN, "text_missing"
    normal = _normalise(text)
    if normal is None:
        return UsePermission.UNKNOWN, "unexpected_mark"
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
    """Allowed only if every item is; any unknown item makes the result unknown.

    Other mixes are conditional ("mixed"): read ``items`` for each use.
    """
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
    *, needs_theme: bool = False,
) -> PermissionAssessment:
    """Permission of the uses chosen by ``select`` for one water type.

    With ``needs_theme``, a use without theme (or whose theme has no key)
    makes the selection unknown: it could belong to the selected theme.
    """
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
        # The adapter already guarantees both; checked again as rule #9 depends on it.
        if result.as_of is None or result.zone is not None:
            return report(UsePermission.UNKNOWN, "invalid_confirmation")
        return report(UsePermission.ALLOWED, "no_restriction_confirmed")
    zone = result.zone
    if result.status is not RestrictionStatus.RESTRICTED or zone is None:
        return report(UsePermission.UNKNOWN, f"lookup_{result.reason}")
    if not zone.uses_complete:
        # An unreadable entry could be one of the selected uses.
        return report(UsePermission.UNKNOWN, "uses_incomplete")
    # A theme label without any usable character has no key: it cannot be
    # matched, so it counts as missing.
    if needs_theme and any(theme_key_or_none(use.theme) is None for use in zone.uses):
        return report(UsePermission.UNKNOWN, "theme_missing")
    items = tuple(assess_use(use) for use in zone.uses if select(use))
    if not items:
        return report(UsePermission.UNKNOWN, "use_not_listed")
    return report(*_combine(items), items)


def assess_theme(lookup: RestrictionLookup, water_type: str, theme: str) -> PermissionAssessment:
    """Permission of every use of one VigiEau theme (e.g. "Arroser").

    Themes are matched by ``theme_key``, the key of the entity identifier:
    two spellings of one theme (curly or straight apostrophe) are one theme.
    A label without key matches nothing, so the selection stays unknown.
    """
    key = theme_key_or_none(theme)
    if key is None:
        # Not even a confirmed absence may answer for a theme that cannot be matched.
        found = assess(lookup, water_type, lambda use: False)
        return replace(found, permission=UsePermission.UNKNOWN, reason="invalid_theme", items=())
    return assess(
        lookup, water_type,
        lambda use: key is not None and theme_key_or_none(use.theme) == key,
        needs_theme=True,
    )
