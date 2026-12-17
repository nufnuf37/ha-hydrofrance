"""API Géo commune lookup."""
from dataclasses import dataclass
import re

from .http import ApiResponseError, JsonClient


COMMUNES_URL = "https://geo.api.gouv.fr/communes"
MAX_COMMUNES = 20
CENTRE_FIELDS = "nom,code,centre,codeDepartement"


@dataclass(frozen=True, slots=True)
class Commune:
    code: str
    name: str


async def communes_at(http: JsonClient, lat: float, lon: float) -> list[Commune]:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid coordinates")
    result = await http.get(COMMUNES_URL, {
        "lat": lat, "lon": lon, "fields": "nom,code", "format": "json",
    })
    if not isinstance(result, list):
        raise ApiResponseError("Expected commune list")
    communes = []
    for row in result:
        if not isinstance(row, dict) or not all(isinstance(row.get(k), str) and row[k] for k in ("code", "nom")):
            raise ApiResponseError("Invalid commune")
        communes.append(Commune(row["code"], row["nom"]))
    return communes


@dataclass(frozen=True, slots=True)
class CommuneCentre(Commune):
    department: str
    latitude: float
    longitude: float


async def search_communes(http: JsonClient, query: str) -> list[CommuneCentre]:
    query = query.strip()
    is_postcode = re.fullmatch(r"[0-9]{5}", query) is not None
    if not 2 <= len(query) <= 100 or (query.isdecimal() and not is_postcode):
        raise ValueError("Invalid commune query")

    search_field = "codePostal" if is_postcode else "nom"
    result = await http.get(COMMUNES_URL, {
        search_field: query,
        "fields": CENTRE_FIELDS,
        "format": "json",
        "limit": MAX_COMMUNES,
    })
    if not isinstance(result, list):
        raise ApiResponseError("Expected commune list")

    return _centres(result[:MAX_COMMUNES])


def _centre_row(row: object) -> CommuneCentre | None:
    """Parse one commune; None when its centre is missing or unusable."""
    if not isinstance(row, dict):
        raise ApiResponseError("Invalid commune")
    code, name, department = (row.get(key) for key in ("code", "nom", "codeDepartement"))
    if not (isinstance(code, str) and code and isinstance(name, str) and name
            and isinstance(department, str) and department):
        raise ApiResponseError("Invalid commune identity")
    centre = row.get("centre")
    if not isinstance(centre, dict) or centre.get("type") != "Point":
        return None
    coordinates = centre.get("coordinates")
    if not isinstance(coordinates, list) or len(coordinates) != 2:
        return None
    longitude, latitude = coordinates
    if not (
        type(latitude) in (int, float) and type(longitude) in (int, float)
        and -89 <= latitude <= 89 and -180 <= longitude <= 180
    ):
        return None
    return CommuneCentre(code, name, department, latitude, longitude)


def _centres(rows: list) -> list[CommuneCentre]:
    communes: dict[str, CommuneCentre] = {}
    for row in rows:
        commune = _centre_row(row)
        if commune is not None:
            communes[commune.code] = commune
    return list(communes.values())


async def commune_centres_at(http: JsonClient, lat: float, lon: float) -> list[CommuneCentre]:
    """Communes containing a point, with their public centre."""
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid coordinates")
    result = await http.get(COMMUNES_URL, {
        "lat": lat, "lon": lon, "fields": CENTRE_FIELDS, "format": "json",
    })
    if not isinstance(result, list):
        raise ApiResponseError("Expected commune list")
    return _centres(result[:MAX_COMMUNES])


async def commune_by_code(http: JsonClient, code: str) -> CommuneCentre | None:
    """One commune and its public centre; None when the code is unknown."""
    if not re.fullmatch(r"(?:[0-9]{5}|2[AB][0-9]{3})", code):
        raise ValueError("Invalid INSEE code")
    try:
        result = await http.get(f"{COMMUNES_URL}/{code}", {"fields": CENTRE_FIELDS, "format": "json"})
    except ApiResponseError as exc:
        if exc.status == 404:
            return None
        raise
    commune = _centre_row(result)
    if commune is not None and commune.code != code:
        raise ApiResponseError("Unexpected commune")
    return commune
