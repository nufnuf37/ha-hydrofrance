"""Commune-to-network links from the Hub'Eau drinking water API.

Qualified on real responses (docs/api/UDI_SISE_EAUX_EVIDENCE.md, #30). The
configuration flow does not use this adapter: the DIS Tabular API client in
``udi.py`` remains its source.
"""

import re
from dataclasses import dataclass
from datetime import date

from .http import ApiResponseError, JsonClient
from .udi import NetworkLink

HUBEAU_UDI_HOST = "hubeau.eaufrance.fr"
HUBEAU_UDI_URL = f"https://{HUBEAU_UDI_HOST}/api/v1/qualite_eau_potable/communes_udi"
_PAGE_SIZE = 20
_MAX_PAGES = 10
_NO_DISTRICT = "-"


@dataclass(frozen=True, slots=True)
class HubeauNetworkLink:
    """A commune-to-network record and its published district label.

    ``district`` keeps ``nom_quartier`` as published. Its meaning varies by
    department (arrondissements in Paris, bare numbers elsewhere) and is not
    interpreted.
    """

    link: NetworkLink
    district: str | None


def _text(row: dict, key: str) -> str:
    value = row.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ApiResponseError(f"Invalid Hub'Eau UDI field {key}")
    return value


def _parse_row(row: dict, commune: str, year: int | None) -> HubeauNetworkLink:
    edition = row.get("annee")
    network = row.get("code_reseau")
    if (
        row.get("code_commune") != commune
        or not isinstance(edition, str)
        or not re.fullmatch(r"[0-9]{4}", edition)
        or (year is not None and int(edition) != year)
        or not isinstance(network, str)
        or not re.fullmatch(r"[0-9]{9}", network)
    ):
        raise ApiResponseError("Invalid Hub'Eau UDI record")

    start = row.get("debut_alim")
    if start in (None, ""):
        started_on = None
    elif isinstance(start, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", start):
        try:
            started_on = date.fromisoformat(start)
        except ValueError as error:
            raise ApiResponseError("Invalid Hub'Eau UDI supply start date") from error
    else:
        raise ApiResponseError("Invalid Hub'Eau UDI supply start date")

    district = row.get("nom_quartier")
    if district is not None and not isinstance(district, str):
        raise ApiResponseError("Invalid Hub'Eau UDI district")
    district = district.strip() if district else None
    return HubeauNetworkLink(
        NetworkLink(
            commune, _text(row, "nom_commune"), network, _text(row, "nom_reseau"),
            started_on, int(edition),
        ),
        None if district in (None, "", _NO_DISTRICT) else district,
    )


async def discover_hubeau_networks(
    http: JsonClient,
    commune: str,
    year: int | None = None,
    *,
    page_size: int = _PAGE_SIZE,
) -> tuple[HubeauNetworkLink, ...]:
    """Return every link of a commune, for one edition or all, or fail if incomplete.

    Pages are requested by number rather than by following ``next``, which the
    service publishes with an ``http`` scheme. The last page of a paginated
    collection also answers 206, so only the count and ``next`` end the loop.
    """

    if not re.fullmatch(r"(?:[0-9]{5}|2[AB][0-9]{3})", commune):
        raise ValueError("Invalid INSEE commune code")
    if year is not None and (type(year) is not int or not 2016 <= year <= 9999):
        raise ValueError("Invalid DIS edition year")
    if type(page_size) is not int or not 1 <= page_size <= _PAGE_SIZE:
        raise ValueError("Invalid Hub'Eau page size")

    params: dict[str, str | int] = {"code_commune": commune, "size": page_size}
    if year is not None:
        params["annee"] = year
    found: dict[HubeauNetworkLink, None] = {}
    received = 0
    total = None
    for page in range(1, _MAX_PAGES + 1):
        payload = await http.get(HUBEAU_UDI_URL, {**params, "page": page})
        if not isinstance(payload, dict):
            raise ApiResponseError("Invalid Hub'Eau UDI response")
        rows, count, next_link = payload.get("data"), payload.get("count"), payload.get("next")
        if (
            not isinstance(rows, list)
            or type(count) is not int
            or not 0 <= count <= page_size * _MAX_PAGES
            or (total is not None and count != total)
        ):
            raise ApiResponseError("Inconsistent Hub'Eau UDI pagination")

        total = count
        remaining = total - received
        has_next = remaining > page_size
        if (
            len(rows) != min(remaining, page_size)
            or (has_next and not (isinstance(next_link, str) and f"page={page + 1}" in next_link))
            or (not has_next and next_link is not None)
        ):
            raise ApiResponseError("Incomplete Hub'Eau UDI page")

        for row in rows:
            if not isinstance(row, dict):
                raise ApiResponseError("Invalid Hub'Eau UDI record")
            link = _parse_row(row, commune, year)
            if link in found:
                raise ApiResponseError("Repeated Hub'Eau UDI record")
            found[link] = None
        received += len(rows)

        if not has_next:
            return tuple(found)

    raise ApiResponseError("Hub'Eau UDI page limit exceeded")
