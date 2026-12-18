"""Offline tests of section candidates and stored choices (#58).

The ranking uses the real 17 December 2026 Sandre responses around the
public centres of Tours and Aurillac (tests/fixtures/sandre_vic). Reference
lists and short traces built here are marked "synthetic".
"""
import json
import math
import unittest
from pathlib import Path

from custom_components.hydrofrance.api.sandre_vic import SectionTrace, parse_traces
from custom_components.hydrofrance.vigilance_sections import (
    MAX_SECTIONS,
    ORIGIN_MANUAL,
    ORIGIN_PROPOSED,
    Candidate,
    SectionChoice,
    candidate_label,
    distance_to_trace_km,
    parse_manual_codes,
    rank_candidates,
    search_box,
    stored_sections,
    vigilance_data,
)

FIXTURES = Path(__file__).parent / "fixtures" / "sandre_vic"
# Public commune centres returned by API Géo on 17 December 2026.
TOURS = (47.3943, 0.6949)
AURILLAC = (44.9281, 2.4416)
# synthetic: names copied from the Sandre WFS of 17 December 2026 (Vigicrues was down).
REFERENTIAL = {
    "LC185": "Loire blaisoise", "LC195": "Loire tourangelle",
    "LC285": "Cher dans le Val de Cher", "LC295": "Cher tourangeau",
}


def traces(name):
    payload = json.loads((FIXTURES / name).read_text(encoding="utf-8"))["response"]
    return parse_traces(payload).sections


class Distances(unittest.TestCase):
    KM_PER_DEGREE = math.pi * 6371.0088 / 180

    def test_point_on_trace(self):
        self.assertAlmostEqual(distance_to_trace_km(47.0, 1.0, [((0.9, 47.0), (1.1, 47.0))]), 0.0)

    def test_perpendicular_distance(self):
        # synthetic: a north-south segment 0.01° of longitude east of the point.
        distance = distance_to_trace_km(47.0, 1.0, [((1.01, 46.9), (1.01, 47.1))])
        self.assertAlmostEqual(distance, 0.01 * self.KM_PER_DEGREE * math.cos(math.radians(47)), places=6)

    def test_nearest_end_of_segment(self):
        distance = distance_to_trace_km(47.0, 1.0, [((1.0, 47.1), (1.0, 47.2))])
        self.assertAlmostEqual(distance, 0.1 * self.KM_PER_DEGREE, places=6)

    def test_multilinestring_takes_nearest_part_and_single_points(self):
        far, near = ((2.0, 47.0), (2.0, 48.0)), ((1.0, 47.05),)
        self.assertAlmostEqual(distance_to_trace_km(47.0, 1.0, [far, near]), 0.05 * self.KM_PER_DEGREE, places=6)

    def test_degenerate_segment_and_empty_trace(self):
        self.assertAlmostEqual(distance_to_trace_km(47.0, 1.0, [((1.0, 47.0), (1.0, 47.0))]), 0.0)
        self.assertIsNone(distance_to_trace_km(47.0, 1.0, []))


class Box(unittest.TestCase):
    def test_box_contains_the_circle(self):
        south, west, north, east = search_box(*TOURS)
        self.assertAlmostEqual((north - south) / 2 * Distances.KM_PER_DEGREE, 10, places=6)
        half_width = (east - west) / 2 * Distances.KM_PER_DEGREE * math.cos(math.radians(TOURS[0]))
        self.assertAlmostEqual(half_width, 10, places=6)

    def test_invalid_search(self):
        # Out of range, too wide for the Sandre search, or across the antimeridian.
        for args in ((91, 0), (0, 181), (85, 0), (47, 1, 0), (47, 1, 51), (80, 1, 50), (75, 1, 30),
                     (-17.5, 179.99), (-17.5, -179.99)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                search_box(*args)


class Ranking(unittest.TestCase):
    def test_several_sections_around_tours(self):
        ranking = rank_candidates(traces("troncons_tours_bbox.json"), *TOURS, REFERENTIAL)
        self.assertEqual([c.code for c in ranking.candidates], ["LC195", "LC295", "LC285", "LC185"])
        self.assertEqual([round(c.distance_km, 1) for c in ranking.candidates], [0.5, 2.4, 7.5, 8.3])
        self.assertEqual((ranking.outside, ranking.unreferenced), (0, 0))
        self.assertEqual(ranking.candidates[0].name, "Loire tourangelle")

    def test_radius_and_reference_list_filter(self):
        ranking = rank_candidates(traces("troncons_tours_bbox.json"), *TOURS,
                                  {"LC295": "Cher tourangeau"}, radius_km=1)
        self.assertEqual(ranking.candidates, ())
        self.assertEqual((ranking.outside, ranking.unreferenced), (3, 1))
        ranking = rank_candidates(traces("troncons_tours_bbox.json"), *TOURS, {"LC295": "Cher tourangeau"})
        self.assertEqual([c.code for c in ranking.candidates], ["LC295"])
        self.assertEqual(ranking.unreferenced, 3)

    def test_out_of_coverage(self):
        ranking = rank_candidates(traces("troncons_aurillac_bbox.json"), *AURILLAC, REFERENTIAL)
        self.assertEqual((ranking.candidates, ranking.outside, ranking.unreferenced), ((), 0, 0))

    def test_ties_sorted_by_code_and_empty_trace_outside(self):
        line = (((0.9, 47.0), (1.1, 47.0)),)
        ranking = rank_candidates([SectionTrace("B1", "b", line), SectionTrace("A1", "a", line),
                                   SectionTrace("C1", "c", ())], 47.0, 1.0, {"A1": "A", "B1": "B", "C1": "C"})
        self.assertEqual([c.code for c in ranking.candidates], ["A1", "B1"])
        self.assertEqual(ranking.outside, 1)

    def test_label(self):
        self.assertEqual(candidate_label(Candidate("LC195", "Loire tourangelle", 0.498)),
                         "LC195 · Loire tourangelle · 0.5 km")


class ManualCodes(unittest.TestCase):
    def test_parses_and_deduplicates(self):
        self.assertEqual(parse_manual_codes(" lc195, LC295;lc195\nAD1 "), ["LC195", "LC295", "AD1"])
        self.assertEqual(parse_manual_codes(""), [])
        self.assertEqual(parse_manual_codes(None), [])

    def test_rejects_malformed_codes(self):
        for text in ("LC-195", "L", "LC195,ABCDEFGHIJK", "é1"):
            with self.assertRaises(ValueError):
                parse_manual_codes(text)


class StoredData(unittest.TestCase):
    def test_round_trip(self):
        data = vigilance_data([SectionChoice("lc195", " Loire tourangelle ", ORIGIN_PROPOSED),
                               SectionChoice("AD1", "Adour amont - Echez", ORIGIN_MANUAL)])
        self.assertEqual(data, {"sections": [
            {"code": "LC195", "name": "Loire tourangelle", "origin": "proposed"},
            {"code": "AD1", "name": "Adour amont - Echez", "origin": "manual"},
        ]})
        self.assertEqual(stored_sections(data), [SectionChoice("LC195", "Loire tourangelle", "proposed"),
                                                 SectionChoice("AD1", "Adour amont - Echez", "manual")])

    def test_stores_no_distance_or_location(self):
        data = vigilance_data([SectionChoice("LC195", "Loire tourangelle", ORIGIN_PROPOSED)])
        self.assertEqual(set(data), {"sections"})
        self.assertEqual(set(data["sections"][0]), {"code", "name", "origin"})

    def test_invalid_choices(self):
        ok = SectionChoice("LC195", "Loire", ORIGIN_PROPOSED)
        for choices in (
            [], [ok] * 2, [SectionChoice(f"S{i}", "x", ORIGIN_MANUAL) for i in range(MAX_SECTIONS + 1)],
            [SectionChoice("LC195", " ", ORIGIN_MANUAL)], [SectionChoice("LC195", "Loire", "nearby")],
            [SectionChoice("bad code", "Loire", ORIGIN_MANUAL)],
        ):
            with self.assertRaises(ValueError):
                vigilance_data(choices)
        self.assertEqual(len(vigilance_data([SectionChoice(f"S{i}", "x", ORIGIN_MANUAL)
                                             for i in range(MAX_SECTIONS)])["sections"]), MAX_SECTIONS)

    def test_lenient_reading_of_damaged_data(self):
        data = {"sections": [
            {"code": "LC195", "name": "Loire", "origin": "proposed"},
            {"code": "LC195", "name": "Loire", "origin": "proposed"},
            {"code": "bad!", "name": "x", "origin": "manual"},
            {"code": "LC295", "name": "", "origin": "manual"},
            {"code": "LC296", "name": "x", "origin": "guess"},
            {"code": 12, "name": "x", "origin": "manual"},
            "LC297",
        ]}
        self.assertEqual([s.code for s in stored_sections(data)], ["LC195"])
        self.assertEqual(stored_sections({}), [])
        self.assertEqual(stored_sections({"sections": "LC195"}), [])


if __name__ == "__main__":
    unittest.main()
