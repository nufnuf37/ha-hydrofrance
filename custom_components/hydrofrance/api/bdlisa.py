"""Parse the qualified BDLISA WPS result for a public reference point."""
from dataclasses import dataclass
from xml.etree import ElementTree

from .http import ApiResponseError

MAX_LOG_BYTES = 128 * 1024


@dataclass(frozen=True, slots=True)
class BdlisaLog:
    """Reference version and local hydrological entities at the queried point."""

    version: str
    local_codes: frozenset[str]


def parse_bdlisa_log(payload: bytes) -> BdlisaLog:
    """Extract level 3 codes from a bounded UTF-8 ResultatLog response."""
    if len(payload) > MAX_LOG_BYTES:
        raise ApiResponseError("BDLISA response exceeds size limit")
    try:
        text = payload.decode("utf-8-sig")
        declarations = text.upper()
        if "<!DOCTYPE" in declarations or "<!ENTITY" in declarations:
            raise ApiResponseError("Unsupported BDLISA XML declaration")
        root = ElementTree.fromstring(text)
    except (UnicodeError, ElementTree.ParseError) as err:
        raise ApiResponseError("Invalid BDLISA XML response") from err

    version = (root.findtext("Donnee/Version") or "").strip()
    entities = root.find("ListeEntites")
    if root.tag != "ResultatLog" or not version or entities is None:
        raise ApiResponseError("Unexpected BDLISA log structure")

    codes = set()
    for entity in entities.findall("Entite"):
        level = entity.find("Niveau")
        code = (entity.findtext("Code") or "").strip()
        if level is None or level.get("id") not in {"1", "2", "3"} or not code:
            raise ApiResponseError("Invalid BDLISA entity")
        if level.get("id") == "3":
            codes.add(code)
    return BdlisaLog(version, frozenset(codes))
