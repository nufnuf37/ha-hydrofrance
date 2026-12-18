"""Explicit upstream relationships observed in published DIS samples."""

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from graphlib import CycleError, TopologicalSorter

from .api.http import ApiResponseError, JsonClient
from .api.udi import UDI_HOST

PLV_URL = (
    f"https://{UDI_HOST}/api/resources/75a43900-a916-4105-adcf-fe88f88194a8/data/"
)
_SAMPLE_LIMIT = 50
_SISE_CODE = re.compile(r"[0-9]{9}")


@dataclass(frozen=True, slots=True)
class UpstreamObservation:
    """A dated source assertion, not a claim about current water supply."""

    distribution_id: str
    upstream_id: str
    sample_id: str
    sampled_on: date
    contribution_percent: int | None

    def __post_init__(self) -> None:
        if not all(value.strip() for value in (self.distribution_id, self.upstream_id,
                                               self.sample_id)):
            raise ValueError("Missing SISE-Eaux identifier")
        percent = self.contribution_percent
        if percent is not None and (type(percent) is not int or not 0 <= percent <= 100):
            raise ValueError("Invalid upstream contribution percentage")


def build_upstream_graph(
    observations: Iterable[UpstreamObservation], sampled_on: date,
) -> dict[str, dict[str, tuple[UpstreamObservation, ...]]]:
    """Group explicit observations from one date, rejecting cycles."""

    links: dict[str, dict[str, list[UpstreamObservation]]] = {}
    seen: set[UpstreamObservation] = set()
    for item in observations:
        if item.sampled_on != sampled_on or item in seen:
            continue
        seen.add(item)
        links.setdefault(item.distribution_id, {}).setdefault(item.upstream_id, []).append(item)

    graph = TopologicalSorter(links)
    try:
        graph.prepare()
    except CycleError as error:
        raise ValueError("Cycle in explicit SISE-Eaux relationships", error.args[1]) from error

    return {
        network: {upstream: tuple(evidence) for upstream, evidence in neighbors.items()}
        for network, neighbors in links.items()
    }


async def read_upstream_observations(
    http: JsonClient, distribution_id: str, sampled_on: date,
) -> tuple[UpstreamObservation, ...]:
    """Read explicit upstream sampling observations for one network and day."""

    if not _SISE_CODE.fullmatch(distribution_id):
        raise ValueError("Invalid distribution network code")
    payload = await http.get(PLV_URL, {
        "cdreseau__exact": distribution_id,
        "annee__exact": sampled_on.year,
        "dateprel__exact": sampled_on.isoformat(),
        "page_size": _SAMPLE_LIMIT,
        "page": 1,
    })
    if not isinstance(payload, dict):
        raise ApiResponseError("Invalid DIS sample response")
    rows, meta, links = (payload.get(key) for key in ("data", "meta", "links"))
    if (
        not isinstance(rows, list) or not isinstance(meta, dict)
        or not isinstance(links, dict) or "next" not in links
        or links["next"] is not None or len(rows) > _SAMPLE_LIMIT
        or type(meta.get("total")) is not int or meta["total"] != len(rows)
        or meta.get("page") != 1 or meta.get("page_size") != _SAMPLE_LIMIT
    ):
        raise ApiResponseError("Incomplete DIS sample response")

    observations = []
    for row in rows:
        if (
            not isinstance(row, dict)
            or row.get("cdreseau") != distribution_id
            or row.get("dateprel") != sampled_on.isoformat()
            or row.get("annee") != sampled_on.year
            or "cdreseauamont" not in row
        ):
            raise ApiResponseError("Invalid DIS sample")
        upstream = row["cdreseauamont"]
        if upstream in (None, ""):
            continue
        sample = row.get("referenceprel")
        if not (
            isinstance(upstream, str) and _SISE_CODE.fullmatch(upstream)
            and isinstance(sample, str) and sample.strip()
        ):
            raise ApiResponseError("Invalid DIS upstream identity")

        contribution = row.get("pourcentdebit")
        percent = None
        if contribution not in (None, ""):
            if not isinstance(contribution, str):
                raise ApiResponseError("Invalid DIS contribution percentage")
            match = re.fullmatch(r"([0-9]{1,3})\s*%", contribution)
            if match is None or int(match[1]) > 100:
                raise ApiResponseError("Invalid DIS contribution percentage")
            percent = int(match[1])
        observations.append(
            UpstreamObservation(distribution_id, upstream, sample, sampled_on, percent)
        )
    return tuple(observations)
