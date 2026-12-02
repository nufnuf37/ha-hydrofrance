"""API Géo commune lookup."""
from dataclasses import dataclass
from .http import ApiResponseError, JsonClient


@dataclass(frozen=True, slots=True)
class Commune:
    code: str
    name: str


async def communes_at(http: JsonClient, lat: float, lon: float) -> list[Commune]:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError("Invalid coordinates")
    result = await http.get("https://geo.api.gouv.fr/communes", {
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
