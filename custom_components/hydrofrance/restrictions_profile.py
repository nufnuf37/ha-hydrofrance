"""Water-use profile of a place for VigiEau restrictions (#54).

Pure module, without Home Assistant. It decides which VigiEau themes are
offered to the user and builds the minimal data stored for one profile.

VigiEau has no endpoint that lists its themes, and a commune without any
order returns no use at all. The catalogue below was read on live responses
(docs/api/VIGIEAU_EVIDENCE.md, fixture ``themes_catalogue_20261217.json``):
every use of every zone under order in France had one of these 14 themes, and
each theme concerned all four profiles. Themes of the order in force at the
place are added to it, so a new theme can still be chosen.
"""
from __future__ import annotations

import hashlib
import math
import re
import unicodedata
from dataclasses import dataclass
from datetime import date
from enum import StrEnum
from typing import Any

from .api.vigieau import PROFILES, WATER_TYPES, RestrictionLookup, RestrictionStatus

CATALOGUE_OBSERVED_ON = date(2026, 12, 17)
THEME_CATALOGUE: tuple[str, ...] = (
    "Abreuver",
    "Activités économiques",
    "Alimenter des fontaines et autres usages de loisirs",
    "Arroser",
    "ICPE",
    "Installations de production d'électricité",
    "Irriguer",
    "Nettoyer",
    "Ouvrages hydrauliques",
    "Prélever",
    "Rejeter",
    "Remplir ou vidanger",
    "Sécurité incendie",
    "Travaux et activités en cours d'eau",
)
# Pre-checked for a new profile (#246): the most common uses for a household
# in the national survey of 17/12/2026. A reconfiguration keeps stored themes.
DEFAULT_THEMES: tuple[str, ...] = ("Arroser", "Nettoyer", "Remplir ou vidanger")
MAX_THEME_LENGTH = 200


class PointSource(StrEnum):
    """Location sent to VigiEau for one profile.

    ``commune`` sends the INSEE code only. The two others are used only when
    the commune is ambiguous (HTTP 409): the public centre of the commune, or
    the Home Assistant home location, read at collection time and never stored.
    """

    COMMUNE = "commune"
    COMMUNE_CENTRE = "commune_centre"
    HOME = "home"


class LookupOutcome(StrEnum):
    USABLE = "usable"
    AMBIGUOUS = "ambiguous"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True, slots=True)
class OfferedTheme:
    theme: str
    in_force: bool


def validate_profile(profile: Any) -> str:
    if not isinstance(profile, str) or profile not in PROFILES:
        raise ValueError("Unsupported VigiEau profile")
    return profile


def validate_water_types(water_types: Any) -> list[str]:
    """Return the requested types in canonical order; at least one."""
    if isinstance(water_types, str) or not isinstance(water_types, (list, tuple, set, frozenset)):
        raise ValueError("Water types must be a collection")
    chosen = set(water_types)
    if not chosen or not chosen <= set(WATER_TYPES):
        raise ValueError("Unsupported VigiEau water type")
    return [kind for kind in WATER_TYPES if kind in chosen]


def _clean_theme(theme: Any) -> str:
    if not isinstance(theme, str) or not theme.strip() or len(theme) > MAX_THEME_LENGTH:
        raise ValueError("Invalid theme")
    return theme


def theme_key(theme: str) -> str:
    """Stable ASCII key of a theme label, for future entity identifiers (#55)."""
    decomposed = unicodedata.normalize("NFKD", _clean_theme(theme).casefold())
    # Any other character, including a curly apostrophe or a zero-width
    # joiner, separates words like a space.
    bare = "".join(char for char in decomposed if not unicodedata.combining(char))
    key = re.sub(r"[^a-z0-9]+", "_", bare).strip("_")
    if not key:
        raise ValueError("Invalid theme")
    return key


def theme_key_or_none(theme: Any) -> str | None:
    try:
        return theme_key(theme)
    except ValueError:
        return None


def lookup_outcome(lookup: RestrictionLookup, water_types: list[str]) -> LookupOutcome:
    """Whether a lookup can back a profile for the requested water types.

    A 409 makes every type ``ambiguous_location``: a point is needed. When
    every requested type is ``unavailable`` the place is not covered. Other
    unknown states are accepted: they stay unknown at collection time.
    """
    reasons = [lookup.for_type(kind).reason for kind in water_types]
    if any(reason == "ambiguous_location" for reason in reasons):
        return LookupOutcome.AMBIGUOUS
    if all(reason == "unavailable" for reason in reasons):
        return LookupOutcome.UNSUPPORTED
    return LookupOutcome.USABLE


def in_force_themes(lookup: RestrictionLookup, water_types: list[str]) -> frozenset[str]:
    """Themes of the uses listed by the orders in force for these types."""
    themes: set[str] = set()
    for kind in water_types:
        result = lookup.for_type(kind)
        if result.status is RestrictionStatus.RESTRICTED and result.zone is not None:
            # A provider label without any usable character cannot be keyed:
            # it is left out of the choices, never read as a permission.
            themes.update(
                use.theme for use in result.zone.uses
                if use.theme and theme_key_or_none(use.theme) is not None
            )
    return frozenset(themes)


def type_statuses(lookup: RestrictionLookup, water_types: list[str]) -> dict[str, list[str]]:
    """Water types by state, to tell a confirmed absence from unknown data."""
    groups: dict[str, list[str]] = {"none": [], "restricted": [], "unknown": []}
    for kind in water_types:
        status = lookup.for_type(kind).status
        if status is RestrictionStatus.NO_RESTRICTION_CONFIRMED:
            groups["none"].append(kind)
        elif status is RestrictionStatus.RESTRICTED:
            groups["restricted"].append(kind)
        else:
            groups["unknown"].append(kind)
    return groups


def offered_themes(
    lookup: RestrictionLookup | None, water_types: list[str], selected: tuple[str, ...] = (),
) -> tuple[OfferedTheme, ...]:
    """Catalogue, themes in force and already selected themes, one per key.

    Labels sharing a key (a curly or straight apostrophe, for instance) are
    offered once, preferring the exact label of the order in force, then the
    stored one. A selected theme stays offered even if it left the catalogue
    and the order in force, so a reconfiguration never drops it silently.
    """
    current = in_force_themes(lookup, water_types) if lookup is not None else frozenset()
    by_key: dict[str, OfferedTheme] = {}
    for theme in (*sorted(current), *selected, *THEME_CATALOGUE):
        key = theme_key_or_none(theme)
        if key is not None and key not in by_key:
            by_key[key] = OfferedTheme(theme, theme in current)
    return tuple(by_key[key] for key in sorted(by_key))


def selected_offered(offered: tuple[OfferedTheme, ...], selected: tuple[str, ...]) -> list[str]:
    """Offered labels matching stored themes by key, to prefill a form."""
    keys = {key for key in map(theme_key_or_none, selected) if key is not None}
    return [item.theme for item in offered if theme_key(item.theme) in keys]


def _centre(value: Any) -> list[float]:
    if not (isinstance(value, (list, tuple)) and len(value) == 2):
        raise ValueError("Invalid commune centre")
    latitude, longitude = value
    for number in (latitude, longitude):
        if isinstance(number, bool) or not isinstance(number, (int, float)) or not math.isfinite(number):
            raise ValueError("Invalid commune centre")
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Invalid commune centre")
    return [float(latitude), float(longitude)]


def home_fingerprint(latitude: float, longitude: float) -> str:
    """Digest of the home position the flow checked; never the position itself.

    Stored with a ``home`` profile so a home moved while Home Assistant was
    stopped is still detected at the next load (#55).
    """
    raw = f"hydrofrance:home:{float(latitude):.5f}:{float(longitude):.5f}"
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def restrictions_data(
    profile: Any, water_types: Any, themes: Any, point_source: Any, centre: Any = None,
    home: tuple[float, float] | None = None,
) -> dict[str, Any]:
    """Minimal subentry data. Coordinates only for a public commune centre."""
    if isinstance(themes, str) or not isinstance(themes, (list, tuple, set, frozenset)):
        raise ValueError("Themes must be a collection")
    chosen = sorted({_clean_theme(theme) for theme in themes}, key=lambda item: (theme_key(item), item))
    if not chosen:
        raise ValueError("At least one theme is required")
    if len({theme_key(theme) for theme in chosen}) != len(chosen):
        # Two labels with one key would give one entity identifier (#55).
        raise ValueError("Two themes share one key")
    source = PointSource(point_source)
    data: dict[str, Any] = {
        "profile": validate_profile(profile),
        "water_types": validate_water_types(water_types),
        "themes": chosen,
        "point_source": source.value,
    }
    if source is PointSource.COMMUNE_CENTRE:
        data["centre"] = _centre(centre)
    elif centre is not None:
        raise ValueError("A centre is only stored for the commune centre")
    if source is PointSource.HOME and home is not None:
        data["home_fingerprint"] = home_fingerprint(*home)
    elif home is not None:
        raise ValueError("A home position is only checked for the home point")
    return data
