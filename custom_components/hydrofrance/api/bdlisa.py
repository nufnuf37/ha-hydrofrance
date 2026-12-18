"""Parse the qualified BDLISA WPS result for a public reference point."""
from dataclasses import dataclass
from xml.etree import ElementTree

from .http import ApiResponseError, JsonClient

WPS_URL = "https://reseau.eaufrance.fr/geotraitements/bdlisa/services/wps/"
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
        # A NUL means another encoding (UTF-16 without BOM) that would hide declarations.
        if "\x00" in text or "<!DOCTYPE" in declarations or "<!ENTITY" in declarations:
            raise ApiResponseError("Unsupported BDLISA XML declaration")
        # Bounded size, UTF-8 only, DOCTYPE and ENTITY refused above: no DTD, no entity expansion.
        root = ElementTree.fromstring(text)  # noqa: S314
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

async def fetch_bdlisa_log(client: JsonClient, latitude: float, longitude: float) -> BdlisaLog:
    """Request the BDLISA log in WGS 84, where X is longitude and Y is latitude."""
    if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
        raise ValueError("Invalid coordinates")

    payload = await client.get_xml(WPS_URL, {
        "Service": "WPS",
        "Version": "1.0.0",
        "Request": "Execute",
        "Identifier": "log_hydro",
        "DataInputs": f"X={longitude};Y={latitude};CRS=EPSG:4326",
        "RawDataOutput": "log@MimeType=application/xml",
    })
    return parse_bdlisa_log(payload)
