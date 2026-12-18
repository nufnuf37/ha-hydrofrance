"""Dated BNPE evidence for the Lesges resource (#33).

Fixtures are unmodified Hub'Eau Prélèvements responses of 17 December 2026,
requested without coordinates or names. They show why the resource of the
13 March 2026 Lesges sample stays unknown.
"""
import json
import unittest
from collections import defaultdict
from datetime import date
from pathlib import Path

from custom_components.hydrofrance.resource_evidence import documented_resources
from custom_components.hydrofrance.sise_upstream import UpstreamObservation

FIXTURES = Path(__file__).parent / "fixtures" / "hubeau"
SAMPLE_DAY = date(2026, 3, 13)
# Exact BSS matches documented in docs/SISE_UPSTREAM.md (Sandre 2026 export).
WELLS = {"OPR0000034600", "OPR0000628209", "OPR0000628210", "OPR0000628212"}


def load(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


class LesgesEvidenceTests(unittest.TestCase):
    def test_capture_metadata_and_no_location(self):
        for name in ("bnpe_ouvrages_lesges.json", "bnpe_chroniques_lesges.json"):
            with self.subTest(name):
                document = load(name)
                self.assertEqual(document["_status"], 200)
                self.assertRegex(document["_sha256"], r"[0-9a-f]{64}")
                self.assertIsNone(document["response"]["next"])
                text = json.dumps(document["response"])
                for field in ("latitude", "longitude", "nom_ouvrage", "nom_commune"):
                    self.assertNotIn(field, text)

    def test_structures_are_groundwater_without_end_date(self):
        rows = load("bnpe_ouvrages_lesges.json")["response"]["data"]
        self.assertEqual({row["code_ouvrage"] for row in rows}, WELLS)
        self.assertTrue(all(row["code_type_milieu"] == "SOUT" for row in rows))
        # A referential operating period does not say which well ran on a given day.
        self.assertTrue(all(row["date_exploitation_fin"] is None for row in rows))
        self.assertTrue(all(row["date_exploitation_debut"] < SAMPLE_DAY.isoformat() for row in rows))
        self.assertTrue(all(row["code_bdlisa"] is None for row in rows))

    def test_yearly_volumes_do_not_date_or_separate_the_wells(self):
        rows = load("bnpe_chroniques_lesges.json")["response"]["data"]
        self.assertEqual({row["code_ouvrage"] for row in rows}, WELLS)
        years = {row["annee"] for row in rows}
        self.assertNotIn(SAMPLE_DAY.year, years)
        self.assertEqual(max(years), 2024)
        by_year = defaultdict(dict)
        for row in rows:
            by_year[row["annee"]][row["code_ouvrage"]] = row["volume"]
        self.assertEqual({year for year, wells in by_year.items() if len(wells) == 4}, set(range(2019, 2025)))
        for year in range(2019, 2025):
            with self.subTest(year=year):
                self.assertEqual(set(by_year[year]), WELLS)
                # The same volume is published for every well of the field.
                self.assertEqual(len(set(by_year[year].values())), 1)

    def test_lesges_resource_stays_unknown(self):
        observation = UpstreamObservation("002001261", "002001260", "00200208607", SAMPLE_DAY, 100)
        self.assertEqual(documented_resources("002001261", SAMPLE_DAY, [observation]), {})


if __name__ == "__main__":
    unittest.main()
