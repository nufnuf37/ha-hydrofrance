"""Distribution network lookup in the public DIS commune index."""

import re
from dataclasses import dataclass
from datetime import date

from .http import ApiResponseError, JsonClient

UDI_HOST = "tabular-api.data.gouv.fr"
UDI_URL = (
    f"https://{UDI_HOST}/api/resources/3b646d13-a9d9-418c-9060-33a9b9cdde50/data/"
)
_PAGE_SIZE = 50
_MAX_PAGES = 10


@dataclass(frozen=True, slots=True)
class NetworkLink:
    """A public commune-to-network record from one edition of DIS."""

    commune_code: str
    commune_name: str
    network_code: str
    network_name: str
    supply_started_on: date | None
    edition_year: int


def _parse_link(row: dict, commune: str, year: int) -> NetworkLink:
    network = row.get("cdreseau")
    names = (row.get("nomcommune"), row.get("nomreseau"))
    if (
        row.get("inseecommune") != commune
        or type(row.get("annee")) is not int
        or row["annee"] != year
        or not isinstance(network, str)
        or not re.fullmatch(r"[0-9]{9}", network)
        or not all(isinstance(name, str) and name.strip() for name in names)
    ):
        raise ApiResponseError("Invalid DIS network link")

    start = row.get("debutalim")
    if start in (None, ""):
        started_on = None
    elif isinstance(start, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start):
        try:
            started_on = date.fromisoformat(start)
        except ValueError as error:
            raise ApiResponseError("Invalid DIS supply start date") from error
    else:
        raise ApiResponseError("Invalid DIS supply start date")
    return NetworkLink(commune, row["nomcommune"], network, row["nomreseau"], started_on, year)


async def discover_networks(
    http: JsonClient, commune: str, year: int, *, page_size: int = _PAGE_SIZE,
) -> tuple[NetworkLink, ...]:
    """Return all distinct link records or fail if the result is incomplete."""

    if not re.fullmatch(r"(?:[0-9]{5}|2[AB][0-9]{3})", commune):
        raise ValueError("Invalid INSEE commune code")
    if type(year) is not int or not 2016 <= year <= 9999:
        raise ValueError("Invalid DIS edition year")
    if type(page_size) is not int or not 1 <= page_size <= _PAGE_SIZE:
        raise ValueError("Invalid DIS page size")

    found: dict[NetworkLink, None] = {}
    seen_ids: set[int] = set()
    total = None
    for page in range(1, _MAX_PAGES + 1):
        payload = await http.get(UDI_URL, {
            "inseecommune__exact": commune,
            "annee__exact": year,
            "page_size": page_size,
            "page": page,
        })
        if not isinstance(payload, dict):
            raise ApiResponseError("Invalid DIS response")
        rows, links, meta = (payload.get(key) for key in ("data", "links", "meta"))
        if not isinstance(rows, list) or not isinstance(links, dict) or not isinstance(meta, dict):
            raise ApiResponseError("Invalid DIS page")
        reported_total = meta.get("total")
        if (
            type(reported_total) is not int
            or not 0 <= reported_total <= page_size * _MAX_PAGES
            or (total is not None and total != reported_total)
            or meta.get("page") != page
            or meta.get("page_size") != page_size
        ):
            raise ApiResponseError("Inconsistent DIS pagination")

        total = reported_total
        remaining = total - len(seen_ids)
        has_next = remaining > page_size
        next_link = links.get("next")
        if (
            len(rows) != min(remaining, page_size)
            or (has_next and not (isinstance(next_link, str) and next_link))
            or (not has_next and next_link is not None)
        ):
            raise ApiResponseError("Incomplete DIS page")

        for row in rows:
            if not isinstance(row, dict):
                raise ApiResponseError("Invalid DIS record")
            row_id = row.get("__id")
            if type(row_id) is not int or row_id in seen_ids:
                raise ApiResponseError("Invalid or repeated DIS record identifier")
            seen_ids.add(row_id)
            found[_parse_link(row, commune, year)] = None

        if not has_next:
            return tuple(found)

    raise ApiResponseError("DIS page limit exceeded")
