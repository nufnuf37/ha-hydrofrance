"""Explicit upstream relationships observed in published DIS samples."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from graphlib import CycleError, TopologicalSorter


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
