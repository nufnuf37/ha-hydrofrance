import csv
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from custom_components.hydrofrance.drinking_water import (
    describe_parameter,
    parse_dis_results,
)


class TestDisResults(unittest.TestCase):
    def setUp(self):
        root = Path(__file__).parent / "fixtures" / "sise_eaux"
        with (root / "quality_plv.csv").open(encoding="utf-8") as file:
            self.samples = list(csv.DictReader(file))
        with (root / "quality_result.csv").open(encoding="utf-8") as file:
            self.results = list(csv.DictReader(file))

    def test_numeric_text_and_censored_results(self):
        results = parse_dis_results(
            self.samples * 2, self.results * 2, "075000221"
        )
        self.assertEqual(len(results), 10)
        first = {r.parameter_code: r for r in results[:5]}
        censored = first["12DCLE"]
        self.assertIsNone(censored.value)
        self.assertEqual((censored.operator, censored.bound), ("<", Decimal("0.10")))
        self.assertEqual(censored.quality_limit, "<=3 µg/L")
        self.assertEqual(first["ASP"].raw, "Aspect normal")
        self.assertIsNone(first["ASP"].value)
        self.assertEqual(first["CA"].value, Decimal("114.0"))
        self.assertEqual(sum(r.parameter_code == "PH" for r in results[:5]), 2)

    def test_network_isolation(self):
        self.assertEqual(parse_dis_results(self.samples, self.results, "000000000"), ())

    def test_statistics_deduplicate_and_convert_compatible_mass_units(self):
        readings = parse_dis_results(self.samples, self.results, "075000221")
        first, second = [row for row in readings if row.parameter_code == "CA"]
        second = replace(second, value=Decimal("102000"), unit="µg/L")
        stats = describe_parameter((first, first, second))
        self.assertEqual((stats.count, stats.mean, stats.unit), (2, Decimal(108000), "µg/L"))
        self.assertIsNone(describe_parameter((first, replace(second, unit="unit pH"))).mean)
        censored = [row for row in readings if row.parameter_code == "12DCLE"]
        self.assertEqual(describe_parameter(censored).count, 0)

    def test_conflicting_sample_records_are_rejected(self):
        duplicate = {**self.samples[0], "dateprel": "2026-01-01"}
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            parse_dis_results([*self.samples, duplicate], self.results, "075000221")
