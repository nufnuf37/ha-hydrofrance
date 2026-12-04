"""Real and synthetic SISE-Eaux upstream observations."""

import csv
import unittest
from datetime import date
from pathlib import Path

from custom_components.hydrofrance.sise_upstream import (
    UpstreamObservation,
    build_upstream_graph,
)


class SiseUpstreamTests(unittest.TestCase):
    def setUp(self):
        self.day = date(2026, 3, 13)

    def test_real_sample_join_and_direct_sampling(self):
        fixtures = Path(__file__).parent / "fixtures" / "sise_eaux"
        with (fixtures / "com_udi.csv").open(encoding="utf-8", newline="") as stream:
            networks = {row["cdreseau"] for row in csv.DictReader(stream)
                        if row["annee"] == "2026" and row["inseecommune"] == "02421"}
        with (fixtures / "plv.csv").open(encoding="utf-8", newline="") as stream:
            samples = list(csv.DictReader(stream))

        self.assertEqual(len(samples), 2)
        self.assertTrue(all(sample["cdreseau"] in networks for sample in samples))
        direct, upstream = samples
        self.assertEqual(direct["cdreseauamont"], "")
        observation = UpstreamObservation(
            upstream["cdreseau"], upstream["cdreseauamont"], upstream["referenceprel"],
            date.fromisoformat(upstream["dateprel"]), int(upstream["pourcentdebit"].removesuffix(" %")),
        )
        self.assertEqual(build_upstream_graph([observation], self.day),
                         {"002001261": {"002001260": (observation,)}})

    def test_interconnection_deduplicates_but_keeps_distinct_samples(self):
        first = UpstreamObservation("A", "B", "01", self.day, None)
        second = UpstreamObservation("A", "B", "02", self.day, 0)
        third = UpstreamObservation("B", "C", "03", self.day, 50)
        earlier = UpstreamObservation("C", "A", "04", date(2025, 3, 13), 100)
        graph = build_upstream_graph([first, first, second, third, earlier], self.day)
        self.assertEqual(graph, {"A": {"B": (first, second)}, "B": {"C": (third,)}})

    def test_cycle_is_reported(self):
        first = UpstreamObservation("A", "B", "01", self.day, None)
        second = UpstreamObservation("B", "A", "02", self.day, None)
        with self.assertRaisesRegex(ValueError, "Cycle"):
            build_upstream_graph([first, second], self.day)
