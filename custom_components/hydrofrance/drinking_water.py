"""Read official DIS sample and analysis records without inferring compliance."""

import re
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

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


@dataclass(frozen=True)
class ParameterStatistics:
    count: int
    mean: Decimal | None
    unit: str | None


def describe_parameter(results: Iterable[DrinkingWaterResult]) -> ParameterStatistics:
    """Average one unambiguous, quantified observation per distinct sample."""
    by_sample = defaultdict(set)
    for row in results:
        by_sample[row.sample.reference].add((row.value, row.unit))
    values = [
        (value, unit)
        for choices in by_sample.values() if len(choices) == 1
        for value, unit in choices if value is not None
    ]
    units = {unit for _, unit in values}
    if len(units) == 1:
        return ParameterStatistics(
            len(values), sum((value for value, _ in values), Decimal(0)) / len(values), units.pop(),
        )
    if units == {"mg/L", "µg/L"}:
        total = sum((value * 1000 if unit == "mg/L" else value for value, unit in values), Decimal(0))
        return ParameterStatistics(len(values), total / len(values), "µg/L")
    return ParameterStatistics(len(values), None, None)


def parse_dis_results(
    samples: Iterable[dict[str, str]],
    results: Iterable[dict[str, str]],
    network_code: str,
) -> tuple[DrinkingWaterResult, ...]:
    """Join a network's samples to results and collapse exact duplicates."""
    by_reference: dict[str, DrinkingWaterSample] = {}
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

    observations: dict[DrinkingWaterResult, None] = {}
    for row in results:
        matched = by_reference.get(row["referenceprel"])
        if matched is None:
            continue
        parameter = row["cdparametresiseeaux"]
        if not parameter:
            raise ValueError("Missing DIS parameter code")
        raw = row["rqana"] or None
        match = _NUMBER.fullmatch((raw or "").strip()) if row["qualitparam"] == "N" else None
        operator = match["operator"] if match else None
        number = Decimal(match["number"].replace(",", ".")) if match else None
        result = DrinkingWaterResult(
            matched,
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
