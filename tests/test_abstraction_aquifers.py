"""Check exact, absent and ambiguous Sandre–Hub’Eau comparisons."""

from dataclasses import replace
import json
from pathlib import Path
import unittest

from custom_components.hydrofrance.abstraction_aquifers import (
    AquiferCandidate,
    find_aquifer_candidates,
    is_modern_bss,
    merge_reviews,
)
from custom_components.hydrofrance.api.piezometry import station_reference


class AbstractionAquiferTests(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).parent / "fixtures" / "bnpe_bdlisa.json"
        sample = json.loads(path.read_text(encoding="utf-8"))
        self.point = sample["sandre"]
        self.station = station_reference(sample["hubeau"])

    def test_exact_public_bss_match_is_a_candidate(self):
        review = find_aquifer_candidates(
            self.point["TypePointPrelevement"], self.point["CdNationalPTE"], [self.station]
        )
        self.assertEqual(review.candidates, (AquiferCandidate("BSS000HYEN", "139AC02"),))
        self.assertTrue(review.requires_confirmation)
        self.assertFalse(review.ambiguous)

    def test_non_groundwater_missing_local_and_unmatched_codes(self):
        for kind, code in (("SUP", self.station.bss_id), ("SOUT", None),
                           ("SOUT", "32075"), ("SOUT", "BSS93744W")):
            with self.subTest(kind=kind, code=code):
                review = find_aquifer_candidates(kind, code, [self.station])
                self.assertEqual(review.candidates, ())
                self.assertFalse(review.requires_confirmation)

    def test_shared_identifier_preserves_all_candidates(self):
        station = replace(self.station, aquifer_codes=("139AC02", "139AC03", "HG308"))
        alternate = replace(station, bss_id="BSS000HYEO", aquifer_codes=("139AC03",))
        review = find_aquifer_candidates(
            "SOUT", station.code_bss.lower(), [station, alternate, station]
        )
        self.assertEqual(review.matching_station_ids, ("BSS000HYEN", "BSS000HYEO"))
        self.assertEqual(len(review.candidates), 3)
        self.assertTrue(review.ambiguous)
        self.assertTrue(review.requires_confirmation)

    def test_station_can_match_without_an_aquifer(self):
        station = replace(self.station, aquifer_codes=())
        review = find_aquifer_candidates("SOUT", station.bss_id, [station])
        self.assertEqual(review.matching_station_ids, (station.bss_id,))
        self.assertEqual(review.candidates, ())

    def test_modern_bss_and_merged_reviews(self):
        self.assertTrue(is_modern_bss(" bss000hyen "))
        for code in ("01194X0149/FEA7", "REF_A", "BSS000HYE"):
            with self.subTest(code=code):
                self.assertFalse(is_modern_bss(code))
        other = replace(self.station, bss_id="BSS001HMAP", code_bss="04862X0003/FAEP",
                        aquifer_codes=("123AE05",))
        first = find_aquifer_candidates("SOUT", self.station.bss_id, [self.station])
        second = find_aquifer_candidates("SOUT", other.bss_id, [other])
        merged = merge_reviews([first, second, first])
        self.assertEqual(merged.matching_station_ids, ("BSS000HYEN", "BSS001HMAP"))
        self.assertEqual(len(merged.candidates), 2)
        self.assertTrue(merged.ambiguous)
        self.assertFalse(merge_reviews([]).requires_confirmation)
