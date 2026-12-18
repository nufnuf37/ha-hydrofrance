"""Tests of the Hub'Eau communes_udi adapter (#30).

Fixtures in tests/fixtures/hubeau/communes_udi_*.json are unmodified public
responses captured on 17 December 2026. Degraded cases alter copies of them
(marked "synthetic").
"""
import copy
import csv
import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import AsyncMock

from custom_components.hydrofrance.api.http import ApiResponseError, ApiUnavailable
from custom_components.hydrofrance.api.hubeau_udi import (
    HUBEAU_UDI_URL,
    discover_hubeau_networks,
)

FIXTURES = Path(__file__).parent / "fixtures"


def response(name):
    document = json.loads((FIXTURES / "hubeau" / name).read_text(encoding="utf-8"))
    return document["response"]


def networks(links):
    return {link.link.network_code for link in links}


class HubeauUdiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.http = AsyncMock()

    def pages(self, *names):
        self.http.get.side_effect = [response(name) for name in names]

    async def test_multi_network_commune_over_forced_pages(self):
        self.pages(*(f"communes_udi_paris_2026_page{page}.json" for page in range(1, 5)))
        result = await discover_hubeau_networks(self.http, "75056", 2026, page_size=1)
        self.assertEqual(networks(result), {"075000221", "075000222", "075000225", "075000227"})
        calls = self.http.get.call_args_list
        self.assertTrue(all(call.args[0] == HUBEAU_UDI_URL for call in calls))
        self.assertEqual([call.args[1]["page"] for call in calls], [1, 2, 3, 4])
        self.assertTrue(all(call.args[1]["annee"] == 2026 for call in calls))
        centre = next(link for link in result if link.link.network_code == "075000221")
        self.assertEqual(centre.district, "du 1° au 13°, 15° et 16° arrondissement")
        self.assertEqual(centre.link.supply_started_on, date(2010, 9, 2))

    async def test_all_editions_over_three_pages(self):
        self.pages(*(f"communes_udi_paris_all_years_page{page}.json" for page in range(1, 4)))
        result = await discover_hubeau_networks(self.http, "75056")
        self.assertEqual(len(result), 44)
        self.assertEqual({link.link.edition_year for link in result}, set(range(2016, 2027)))
        self.assertEqual(len(networks(result)), 4)
        self.assertNotIn("annee", self.http.get.call_args_list[0].args[1])

    async def test_network_change_between_editions(self):
        self.pages("communes_udi_lesges_all_years.json")
        result = await discover_hubeau_networks(self.http, "02421")
        by_year = {link.link.edition_year: link.link for link in result}
        self.assertEqual(len(by_year), 11)
        self.assertEqual(by_year[2026].network_code, "002001261")
        self.assertEqual(by_year[2026].supply_started_on, date(2026, 1, 1))
        self.assertEqual({by_year[year].network_code for year in range(2016, 2026)}, {"002000226"})
        # No end of validity is published: the old network stays in older editions.
        self.assertTrue(all(link.district is None for link in result))

        self.pages("communes_udi_lesges_2025.json", "communes_udi_lesges_2026.json")
        old = await discover_hubeau_networks(self.http, "02421", 2025)
        new = await discover_hubeau_networks(self.http, "02421", 2026)
        self.assertEqual((networks(old), networks(new)), ({"002000226"}, {"002001261"}))

    async def test_urban_and_rural_communes(self):
        expected = {
            ("37261", "communes_udi_tours_2026.json"): {"037000630", "037000877"},
            ("37018", "communes_udi_ballan_mire_2026.json"): {"037000067", "037000810"},
            ("01001", "communes_udi_abergement_clemenciat_2026.json"): {"001000556"},
        }
        for (commune, name), codes in expected.items():
            with self.subTest(commune):
                self.pages(name)
                self.assertEqual(networks(await discover_hubeau_networks(self.http, commune, 2026)), codes)

    async def test_same_links_as_the_dis_export(self):
        with (FIXTURES / "sise_eaux" / "com_udi.csv").open(encoding="utf-8", newline="") as handle:
            export = list(csv.DictReader(handle))
        cases = {
            ("01001", 2026): ["communes_udi_abergement_clemenciat_2026.json"],
            ("02421", 2025): ["communes_udi_lesges_2025.json"],
            ("02421", 2026): ["communes_udi_lesges_2026.json"],
            ("37261", 2026): ["communes_udi_tours_2026.json"],
            ("75056", 2026): [f"communes_udi_paris_2026_page{page}.json" for page in range(1, 5)],
        }
        for (commune, year), names in cases.items():
            with self.subTest(commune, year=year):
                self.pages(*names)
                links = await discover_hubeau_networks(self.http, commune, year, page_size=1 if len(names) > 1 else 20)
                expected = {
                    (row["cdreseau"], row["nomreseau"], row["debutalim"])
                    for row in export
                    if row["inseecommune"] == commune and row["annee"] == str(year)
                }
                self.assertEqual({
                    (link.link.network_code, link.link.network_name,
                     link.link.supply_started_on.isoformat())
                    for link in links
                }, expected)

    async def test_empty_result(self):
        self.pages("communes_udi_empty.json")
        self.assertEqual(await discover_hubeau_networks(self.http, "00000", 2026), ())

    async def test_unavailable_service_is_not_an_empty_result(self):
        self.http.get.side_effect = ApiUnavailable("HTTP 503")
        with self.assertRaises(ApiUnavailable):
            await discover_hubeau_networks(self.http, "75056", 2026)
        # Synthetic: the service fails after the first page.
        self.http.get.side_effect = [response("communes_udi_paris_2026_page1.json"), ApiUnavailable("timeout")]
        with self.assertRaises(ApiUnavailable):
            await discover_hubeau_networks(self.http, "75056", 2026, page_size=1)

    async def test_count_change_during_pagination_fails(self):
        changed = copy.deepcopy(response("communes_udi_paris_2026_page2.json"))
        changed["count"] = 5  # synthetic
        self.http.get.side_effect = [response("communes_udi_paris_2026_page1.json"), changed]
        with self.assertRaisesRegex(ApiResponseError, "pagination"):
            await discover_hubeau_networks(self.http, "75056", 2026, page_size=1)

    async def test_missing_or_unexpected_continuation_fails(self):
        missing = copy.deepcopy(response("communes_udi_paris_2026_page1.json"))
        missing["next"] = None  # synthetic
        self.http.get.side_effect = [missing]
        with self.assertRaisesRegex(ApiResponseError, "Incomplete"):
            await discover_hubeau_networks(self.http, "75056", 2026, page_size=1)
        extra = copy.deepcopy(response("communes_udi_tours_2026.json"))
        extra["next"] = extra["first"]  # synthetic
        self.http.get.side_effect = [extra]
        with self.assertRaisesRegex(ApiResponseError, "Incomplete"):
            await discover_hubeau_networks(self.http, "37261", 2026)

    async def test_short_page_fails(self):
        short = copy.deepcopy(response("communes_udi_paris_all_years_page1.json"))
        short["data"] = short["data"][:19]  # synthetic
        self.http.get.side_effect = [short]
        with self.assertRaisesRegex(ApiResponseError, "Incomplete"):
            await discover_hubeau_networks(self.http, "75056")

    async def test_repeated_record_fails(self):
        repeated = copy.deepcopy(response("communes_udi_paris_2026_page2.json"))
        repeated["data"] = response("communes_udi_paris_2026_page1.json")["data"]  # synthetic
        self.http.get.side_effect = [response("communes_udi_paris_2026_page1.json"), repeated]
        with self.assertRaisesRegex(ApiResponseError, "Repeated"):
            await discover_hubeau_networks(self.http, "75056", 2026, page_size=1)

    async def test_invalid_records_fail(self):
        alterations = {
            "integer edition": ("annee", 2026),
            "other edition": ("annee", "2025"),
            "other commune": ("code_commune", "75057"),
            "short network code": ("code_reseau", "75000221"),
            "impossible date": ("debut_alim", "2026-02-30"),
            "blank name": ("nom_reseau", " "),
            "numeric date": ("debut_alim", 20260101),
            "numeric district": ("nom_quartier", 5),
        }
        for label, (field, value) in alterations.items():
            with self.subTest(label):
                altered = copy.deepcopy(response("communes_udi_lesges_2026.json"))
                altered["data"][0][field] = value  # synthetic
                self.http.get.side_effect = [altered]
                with self.assertRaises(ApiResponseError):
                    await discover_hubeau_networks(self.http, "02421", 2026)

    async def test_invalid_payloads_fail(self):
        record = copy.deepcopy(response("communes_udi_lesges_2026.json"))
        record["data"] = ["02421"]  # synthetic
        for payload in ([], {"count": 1, "next": None}, record):
            with self.subTest(payload=payload):
                self.http.get.side_effect = [payload]
                with self.assertRaises(ApiResponseError):
                    await discover_hubeau_networks(self.http, "02421", 2026)

    async def test_missing_start_date_is_kept_unknown(self):
        altered = copy.deepcopy(response("communes_udi_lesges_2026.json"))
        altered["data"][0]["debut_alim"] = None  # synthetic
        self.http.get.side_effect = [altered]
        (link,) = await discover_hubeau_networks(self.http, "02421", 2026)
        self.assertIsNone(link.link.supply_started_on)

    async def test_page_limit_and_invalid_arguments(self):
        huge = copy.deepcopy(response("communes_udi_paris_2026_page1.json"))
        huge["count"] = 10_000  # synthetic
        self.http.get.side_effect = [huge]
        with self.assertRaisesRegex(ApiResponseError, "pagination"):
            await discover_hubeau_networks(self.http, "75056", 2026, page_size=1)
        for args, kwargs in (
            (("7505",), {}), (("75056", 2015), {}), (("75056", "2026"), {}),
            (("75056",), {"page_size": 21}),
        ):
            with self.subTest(args=args, kwargs=kwargs), self.assertRaises(ValueError):
                await discover_hubeau_networks(self.http, *args, **kwargs)


if __name__ == "__main__":
    unittest.main()
