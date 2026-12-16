"""Contract tests of the Hub'Eau ``resultats_dis`` JSON operation (#178).

Fixtures in tests/fixtures/hubeau are unmodified public responses captured on
17 December 2026 (``_captured_at``, ``_status`` and ``_sha256`` of the raw
body). No adapter uses this operation yet: the tests check the documented
contract and its equivalence with the DIS archive already used by HydroFrance.
"""
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import unittest
from urllib.parse import parse_qs, urlsplit

from custom_components.hydrofrance.drinking_water import parse_dis_results

FIXTURES = Path(__file__).parent / "fixtures"
HUBEAU = FIXTURES / "hubeau"

ROW_FIELDS = {
    "code_departement", "nom_departement", "code_prelevement", "code_parametre",
    "code_parametre_se", "code_parametre_cas", "libelle_parametre",
    "libelle_parametre_maj", "libelle_parametre_web", "code_type_parametre",
    "code_lieu_analyse", "resultat_alphanumerique", "resultat_numerique",
    "libelle_unite", "code_unite", "limite_qualite_parametre",
    "reference_qualite_parametre", "code_commune", "nom_commune", "nom_uge",
    "nom_distributeur", "nom_moa", "date_prelevement",
    "conclusion_conformite_prelevement", "conformite_limites_bact_prelevement",
    "conformite_limites_pc_prelevement", "conformite_references_bact_prelevement",
    "conformite_references_pc_prelevement", "reference_analyse",
    "code_installation_amont", "nom_installation_amont", "reseaux",
}
NUMBER_FIELDS = {"resultat_numerique"}
LIST_FIELDS = {"reseaux"}
COMPLIANCE = {"C", "N", "S", "D", None}
UTC_INSTANT = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")


def load(name):
    return json.loads((HUBEAU / name).read_text(encoding="utf-8"))


def query(document):
    path = document["_source"].split(" ")[1]
    return {key: values[0] for key, values in parse_qs(urlsplit(path).query).items()}


def fixtures():
    return {path.name: load(path.name) for path in sorted(HUBEAU.glob("resultats_dis_*.json"))}


def as_dis(rows):
    """Map Hub'Eau rows to the DIS PLV and RESULT columns (documented mapping)."""
    samples = [{
        "cdreseau": row["reseaux"][0]["code"],
        "referenceprel": row["code_prelevement"],
        "dateprel": row["date_prelevement"][:10],
        "conclusionprel": row["conclusion_conformite_prelevement"] or "",
        "plvconformitebacterio": row["conformite_limites_bact_prelevement"] or "",
        "plvconformitechimique": row["conformite_limites_pc_prelevement"] or "",
    } for row in rows]
    results = [{
        "referenceprel": row["code_prelevement"],
        "cdparametresiseeaux": row["code_parametre_se"],
        "qualitparam": row["code_type_parametre"],
        "rqana": row["resultat_alphanumerique"] or "",
        "cdunitereferencesiseeaux": row["libelle_unite"] or "",
        "limitequal": row["limite_qualite_parametre"] or "",
        "refqual": row["reference_qualite_parametre"] or "",
        "referenceanl": row["reference_analyse"] or "",
    } for row in rows]
    return samples, results


def read_csv(name):
    with (FIXTURES / "sise_eaux" / name).open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


class ResultatsDisContractTest(unittest.TestCase):
    def test_capture_metadata_and_envelope(self):
        for name, document in fixtures().items():
            with self.subTest(name):
                self.assertRegex(document["_captured_at"], r"2026-12-1[67]T.*Z")
                self.assertIn(document["_status"], (200, 206))
                self.assertTrue(document["_content_type"].startswith("application/json"))
                self.assertRegex(document["_sha256"], r"[0-9a-f]{64}")
                response = document["response"]
                self.assertEqual(response["api_version"], "1.1.0")
                self.assertIsInstance(response["count"], int)
                self.assertLessEqual(len(response["data"]), int(query(document)["size"]))

    def test_rows_follow_documented_schema(self):
        for name, document in fixtures().items():
            for row in document["response"]["data"]:
                with self.subTest(name, parameter=row["code_parametre"]):
                    self.assertEqual(set(row), ROW_FIELDS)
                    for field, value in row.items():
                        if field in NUMBER_FIELDS:
                            self.assertIsInstance(value, (float, type(None)))
                        elif field not in LIST_FIELDS:
                            self.assertIsInstance(value, (str, type(None)), field)
                    self.assertRegex(row["date_prelevement"], UTC_INSTANT)
                    self.assertRegex(row["code_prelevement"], r"[0-9]{11}")
                    for field in (
                        "conformite_limites_bact_prelevement", "conformite_limites_pc_prelevement",
                        "conformite_references_bact_prelevement",
                        "conformite_references_pc_prelevement",
                    ):
                        self.assertIn(row[field], COMPLIANCE)
                    self.assertEqual(len(row["reseaux"]), 1)
                    network = row["reseaux"][0]
                    self.assertRegex(network["code"], r"[0-9]{9}")
                    # The flow share appears only for samples taken upstream.
                    upstream = row["code_installation_amont"]
                    self.assertEqual("debit" in network, upstream is not None)
                    if upstream is not None:
                        self.assertRegex(upstream, r"[0-9]{9}")

    def test_rows_match_request_filters(self):
        for name, document in fixtures().items():
            params = query(document)
            for row in document["response"]["data"]:
                with self.subTest(name, sample=row["code_prelevement"]):
                    if "code_reseau" in params:
                        self.assertIn(params["code_reseau"], {n["code"] for n in row["reseaux"]})
                    if "code_prelevement" in params:
                        self.assertEqual(row["code_prelevement"], params["code_prelevement"])
                    if "code_parametre" in params:
                        self.assertIn(row["code_parametre"], params["code_parametre"].split(","))
                    if "code_parametre_se" in params:
                        self.assertIn(row["code_parametre_se"], params["code_parametre_se"].split(","))
                    instant = row["date_prelevement"].replace("Z", "")
                    if "date_min_prelevement" in params:
                        self.assertGreaterEqual(instant, params["date_min_prelevement"])
                    if "date_max_prelevement" in params:
                        self.assertLessEqual(instant, params["date_max_prelevement"])

    def test_forced_pagination_is_complete_and_ends_on_null_next(self):
        first = load("resultats_dis_lesges_turbidity_page1.json")
        second = load("resultats_dis_lesges_turbidity_page2.json")
        # Both pages answer 206: the HTTP status does not signal the last page.
        self.assertEqual((first["_status"], second["_status"]), (206, 206))
        self.assertEqual(first["response"]["count"], second["response"]["count"])
        self.assertIn("page=2", first["response"]["next"])
        self.assertIsNone(second["response"]["next"])
        samples = [row["code_prelevement"] for doc in (first, second) for row in doc["response"]["data"]]
        self.assertEqual(len(samples), first["response"]["count"])
        self.assertEqual(len(set(samples)), len(samples))
        dates = [row["date_prelevement"] for doc in (first, second) for row in doc["response"]["data"]]
        self.assertEqual(dates, sorted(dates))

    def test_partial_and_empty_pages(self):
        rural = load("resultats_dis_rural_udi_latest_ph.json")["response"]
        self.assertGreater(rural["count"], len(rural["data"]))
        self.assertIn("page=2", rural["next"])
        self.assertIn(f"page={rural['count']}", rural["last"])
        empty = load("resultats_dis_empty.json")
        self.assertEqual(empty["_status"], 200)
        self.assertEqual((empty["response"]["count"], empty["response"]["data"]), (0, []))
        self.assertIsNone(empty["response"]["next"])

    def test_censored_and_qualitative_numbers_are_not_values(self):
        rows = [
            row for name in ("resultats_dis_lesges_upstream_20260313.json",
                             "resultats_dis_paris_centre_20260127.json")
            for row in load(name)["response"]["data"]
        ]
        censored = [row for row in rows if row["resultat_alphanumerique"].startswith("<")]
        qualitative = [row for row in rows if row["code_type_parametre"] == "O"]
        self.assertTrue(censored and qualitative)
        # Hub'Eau publishes 0.0 for both: the numeric field must not be read as a result.
        self.assertTrue(all(row["resultat_numerique"] == 0.0 for row in censored + qualitative))
        for result in parse_dis_results(*as_dis(rows), "002001261") + parse_dis_results(
            *as_dis(rows), "075000221",
        ):
            if result.raw.startswith("<"):
                self.assertEqual(result.operator, "<")
                self.assertIsNone(result.value)
                self.assertGreater(result.bound, 0)
            elif result.raw in ("Aspect normal",):
                self.assertIsNone(result.value)

    def test_not_measured_result_has_no_number(self):
        (row,) = load("resultats_dis_paris_centre_not_measured.json")["response"]["data"]
        self.assertEqual((row["resultat_alphanumerique"], row["resultat_numerique"]), ("N.M.", None))
        (result,) = parse_dis_results(*as_dis([row]), "075000221")
        self.assertIsNone(result.value)
        self.assertIsNone(result.bound)
        self.assertEqual(result.quality_limit, "<=6 µg/L")

    def test_upstream_and_direct_samples_on_the_same_network(self):
        rows = [
            row for name in ("resultats_dis_lesges_turbidity_page1.json",
                             "resultats_dis_lesges_turbidity_page2.json")
            for row in load(name)["response"]["data"]
        ]
        upstream = {row["code_prelevement"]: row["code_installation_amont"] for row in rows}
        self.assertEqual(upstream["00200208607"], "002001260")
        self.assertEqual(sum(code is None for code in upstream.values()), 3)
        (shared,) = [row for row in rows if row["code_installation_amont"]]
        self.assertEqual(shared["reseaux"], [
            {"code": "002001261", "nom": "UDI  DE LA VALLEE DE LA VESLE", "debit": "100 %"},
        ])

    def test_sample_conclusions_on_several_networks(self):
        conclusions = {}
        for name in (
            "resultats_dis_paris_centre_20260127.json", "resultats_dis_paris_centre_20260625.json",
            "resultats_dis_lesges_upstream_20260313.json", "resultats_dis_rural_udi_latest_ph.json",
        ):
            for row in load(name)["response"]["data"]:
                conclusions.setdefault(
                    (row["reseaux"][0]["code"], row["code_prelevement"]),
                    set(),
                ).add((
                    row["conclusion_conformite_prelevement"],
                    row["conformite_limites_pc_prelevement"],
                    row["conformite_references_pc_prelevement"],
                ))
        # One official conclusion per sample, repeated identically on each row.
        self.assertTrue(all(len(values) == 1 for values in conclusions.values()))
        self.assertEqual({network for network, _ in conclusions}, {"075000221", "002001261", "001000556"})
        flags = {key: next(iter(values))[1:] for key, values in conclusions.items()}
        self.assertEqual(flags[("075000221", "07500217109")], ("C", "N"))
        self.assertEqual(flags[("002001261", "00200208607")], ("N", "C"))

    def test_results_match_the_dis_archive_for_the_same_samples(self):
        hubeau_rows = [
            row for name in ("resultats_dis_paris_centre_20260127.json",
                             "resultats_dis_paris_centre_20260625.json")
            for row in load(name)["response"]["data"]
        ]
        for row in hubeau_rows:
            # The DIS sample date is a calendar date; these instants are far from midnight.
            hour = datetime.fromisoformat(row["date_prelevement"].replace("Z", "+00:00")).hour
            self.assertTrue(6 <= hour <= 20)
        from_hubeau = parse_dis_results(*as_dis(hubeau_rows), "075000221")
        from_archive = parse_dis_results(
            read_csv("quality_plv.csv"), read_csv("quality_result.csv"), "075000221",
        )
        self.assertEqual(len(from_archive), 10)
        self.assertEqual(set(from_hubeau), set(from_archive))


if __name__ == "__main__":
    unittest.main()
