"""Read official DIS sample and analysis records without inferring compliance."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
import re

_NUMBER = re.compile(r"(?P<operator><=|>=|<|>)?\s*(?P<number>[+-]?\d+(?:[,.]\d+)?)")


@dataclass(frozen=True)
class DrinkingWaterSample:
    network_code: str
    reference: str
    sampled_on: date
    conclusion: str | None
    microbiological_compliance: str | None
    chemical_compliance: str | None


@dataclass(frozen=True)
class DrinkingWaterResult:
    sample: DrinkingWaterSample
    parameter_code: str
    analysis_reference: str | None
    raw: str | None
    value: Decimal | None
    operator: str | None
    bound: Decimal | None
    unit: str | None
    quality_limit: str | None
    quality_reference: str | None


def parse_dis_results(
    samples: Iterable[dict[str, str]],
    results: Iterable[dict[str, str]],
    network_code: str,
) -> tuple[DrinkingWaterResult, ...]:
    """Join a network's samples to results and collapse exact duplicates."""
    by_reference = {}
    for row in samples:
        if row["cdreseau"] != network_code:
            continue
        reference = row["referenceprel"]
        if not reference:
            raise ValueError("Missing DIS sample reference")
        sample = DrinkingWaterSample(
            network_code,
            reference,
            date.fromisoformat(row["dateprel"]),
            row["conclusionprel"] or None,
            row["plvconformitebacterio"] or None,
            row["plvconformitechimique"] or None,
        )
        if by_reference.setdefault(reference, sample) != sample:
            raise ValueError("Conflicting DIS sample records for the same network")

    observations = {}
    for row in results:
        sample = by_reference.get(row["referenceprel"])
        if sample is None:
            continue
        parameter = row["cdparametresiseeaux"]
        if not parameter:
            raise ValueError("Missing DIS parameter code")
        raw = row["rqana"] or None
        match = _NUMBER.fullmatch((raw or "").strip()) if row["qualitparam"] == "N" else None
        operator = match["operator"] if match else None
        number = Decimal(match["number"].replace(",", ".")) if match else None
        result = DrinkingWaterResult(
            sample,
            parameter,
            row["referenceanl"] or None,
            raw,
            number if operator is None else None,
            operator,
            number if operator else None,
            row["cdunitereferencesiseeaux"] or None,
            row["limitequal"] or None,
            row["refqual"] or None,
        )
        observations.setdefault(result, None)
    return tuple(observations)
