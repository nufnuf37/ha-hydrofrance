"""API Géo commune lookup."""
from dataclasses import dataclass
import re

from .http import ApiResponseError, JsonClient


COMMUNES_URL = "https://geo.api.gouv.fr/communes"
MAX_COMMUNES = 20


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
        "fields": "nom,code,centre,codeDepartement",
        "format": "json",
        "limit": MAX_COMMUNES,
    })
    if not isinstance(result, list):
        raise ApiResponseError("Expected commune list")

    communes = {}
    for row in result[:MAX_COMMUNES]:
        if not isinstance(row, dict):
            raise ApiResponseError("Invalid commune")
        code, name, department = (row.get(key) for key in ("code", "nom", "codeDepartement"))
        if not all(isinstance(value, str) and value for value in (code, name, department)):
            raise ApiResponseError("Invalid commune identity")
        centre = row.get("centre")
        if not isinstance(centre, dict) or centre.get("type") != "Point":
            continue
        coordinates = centre.get("coordinates")
        if not isinstance(coordinates, list) or len(coordinates) != 2:
            continue
        longitude, latitude = coordinates
        if not (
            type(latitude) in (int, float) and type(longitude) in (int, float)
            and -89 <= latitude <= 89 and -180 <= longitude <= 180
        ):
            continue
        communes[code] = CommuneCentre(code, name, department, latitude, longitude)
    return list(communes.values())
