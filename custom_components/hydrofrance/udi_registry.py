"""Offline edition of supplemental public UDI references."""

import json
import re
from dataclasses import dataclass
from datetime import date

_COMMUNE = re.compile(r"(?:[0-9]{5}|2[AB][0-9]{3})")
_NETWORK = re.compile(r"[0-9]{9}")
_LICENCES = {"etalab-2.0", "CC-BY-4.0", "CC0-1.0"}
_MAX_DOCUMENT_CHARS = 256_000


@dataclass(frozen=True, slots=True)
class RegistryEdition:
    """One validated, immutable public reference document."""

    commune: str
    published_on: date
    licence: str
    network_ids: tuple[str, ...]


def load_registry_edition(document: str) -> RegistryEdition:
    """Decode a version-one document without network or filesystem I/O."""

    if len(document) > _MAX_DOCUMENT_CHARS:
        raise ValueError("Registry document exceeds size limit")
    try:
        value = json.loads(document)
    except (ValueError, RecursionError) as error:
        raise ValueError("Invalid registry JSON") from error

    fields = {"schema_version", "commune", "published_on", "licence", "network_ids"}
    if not isinstance(value, dict) or set(value) != fields:
        raise ValueError("Invalid registry fields")
    if type(value["schema_version"]) is not int or value["schema_version"] != 1:
        raise ValueError("Unsupported registry schema version")
    commune = value["commune"]
    if not isinstance(commune, str) or not _COMMUNE.fullmatch(commune):
        raise ValueError("Invalid commune code")
    licence = value["licence"]
    if not isinstance(licence, str) or licence not in _LICENCES:
        raise ValueError("Unsupported registry licence")
    codes = value["network_ids"]
    if not isinstance(codes, list) or not all(
        isinstance(code, str) and _NETWORK.fullmatch(code) for code in codes
    ):
        raise ValueError("Invalid network identifiers")
    if len(set(codes)) != len(codes):
        raise ValueError("Duplicate network identifier")
    raw_date = value["published_on"]
    if not isinstance(raw_date, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw_date):
        raise ValueError("Invalid registry publication date")
    return RegistryEdition(commune, date.fromisoformat(raw_date), licence, tuple(codes))
