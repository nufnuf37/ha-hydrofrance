"""Real and synthetic SISE-Eaux upstream observations."""

import csv
import unittest
from unittest.mock import AsyncMock
from datetime import date
from pathlib import Path

from custom_components.hydrofrance.api.http import ApiResponseError
from custom_components.hydrofrance.sise_upstream import (
    PLV_URL,
    UpstreamObservation,
    build_upstream_graph,
    read_upstream_observations,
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


class SiseSampleLookupTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_sample_projection_and_exact_query(self):
        day = date(2026, 3, 13)
        fixture = Path(__file__).parent / "fixtures" / "sise_eaux" / "plv.csv"
        with fixture.open(encoding="utf-8", newline="") as stream:
            rows = [
                dict(row, annee=2026, cdreseauamont=row["cdreseauamont"] or None,
                     pourcentdebit=row["pourcentdebit"] or None)
                for row in csv.DictReader(stream)
            ]
        payload = {"data": rows, "meta": {"page": 1, "page_size": 50, "total": len(rows)},
                   "links": {"next": None}}
        http = AsyncMock()
        http.get.return_value = payload
        actual = await read_upstream_observations(http, "002001261", day)
        self.assertEqual(
            actual, (UpstreamObservation("002001261", "002001260", "00200208607", day, 100),)
        )
        http.get.assert_awaited_once_with(PLV_URL, {
            "cdreseau__exact": "002001261", "annee__exact": 2026,
            "dateprel__exact": "2026-03-13", "page_size": 50, "page": 1,
        })

    async def test_incomplete_response_fails(self):
        http = AsyncMock()
        http.get.return_value = {
            "data": [], "meta": {"page": 1, "page_size": 50, "total": 51},
            "links": {"next": PLV_URL},
        }
        with self.assertRaisesRegex(ApiResponseError, "Incomplete"):
            await read_upstream_observations(http, "002001261", date(2026, 3, 13))
