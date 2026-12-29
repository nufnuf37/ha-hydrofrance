"""Keyless Météo-France rainfall through data.gouv.fr (#63).

Row and catalogue shapes are those read on 29 December 2026 for Indre-et-Loire.
"""
import unittest
from datetime import UTC, date, datetime
from unittest.mock import AsyncMock

from custom_components.hydrofrance.api.http import ApiResponseError
from custom_components.hydrofrance.api.meteofrance_open import (
    HOSTS,
    OpenRainClient,
    station_department,
)

STATION = "37253001"
START, END = date(2026, 12, 20), date(2026, 12, 24)
CURRENT = "a5e11f98-cf2b-4169-9d8e-cbc91195dcd0"


def resource(period, identity, department="37", kind="RR-T-Vent"):
    return {"title": f"QUOT_departement_{department}_periode_{period}_{kind}", "id": identity}


CATALOGUE = {"data": [
    resource("avant-1949", "695ab2fc-29fb-43df-ab29-4633684abc4d"),
    resource("1950-2024", "62d5d1eb-1ef2-43a5-9bdf-e0b8a67cc6ad"),
    resource("2025-2026", CURRENT),
    resource("2025-2026", "507bebc5-e3f8-4e38-8013-0a8eb7e0c912", kind="autres-parametres"),
]}


def table(*rows, total=None):
    return {"data": list(rows), "meta": {"total": len(rows) if total is None else total}, "links": {}}


def rain(day, value, station=37253001):
    return {"NUM_POSTE": station, "AAAAMMJJ": day, "RR": value}


def client(*answers):
    http = AsyncMock()
    http.get.side_effect = list(answers)
    return OpenRainClient(http), http


class DailyRainTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_values_and_requests(self):
        api, http = client(CATALOGUE, table(
            rain("2026-12-20", 1.4), rain("2026-12-21", 9.4), rain("2026-12-22", 0), rain("2026-12-23", None),
        ))
        days = await api.daily_rain(STATION, START, END)
        # Zero is a dry day; a missing value is absent.
        self.assertEqual(days, {date(2026, 12, 20): 1.4, date(2026, 12, 21): 9.4, date(2026, 12, 22): 0.0})
        url, params = http.get.await_args.args
        self.assertEqual(url, f"https://tabular-api.data.gouv.fr/api/resources/{CURRENT}/data/")
        self.assertEqual((params["NUM_POSTE__exact"], params["AAAAMMJJ__greater"], params["AAAAMMJJ__less"]),
                         (STATION, "2026-12-20", "2026-12-24"))

    async def test_january_file_change_is_followed(self):
        new = "11111111-2222-3333-4444-555555555555"
        api, http = client({"data": [*CATALOGUE["data"], resource("2026-2027", new)]}, table())
        self.assertEqual(await api.daily_rain(STATION, START, END), {})
        self.assertIn(new, http.get.await_args.args[0])

    async def test_leading_zero_departments(self):
        """Real shape of Ain: the identifier is text there, a number elsewhere."""
        first = {"data": [resource("2025-2026", CURRENT, "01")]}
        api, http = client(first, table(rain("2026-12-20", 1, "01014002")))
        self.assertEqual(await api.daily_rain("01014002", START, END), {START: 1.0})
        self.assertEqual(http.get.await_args_list[0].args[1]["q"], "QUOT_departement_01_periode")
        self.assertEqual(http.get.await_args.args[1]["NUM_POSTE__exact"], "01014002")

    async def test_doubtful_answers_are_refused(self):
        for answer in (table(rain("2026-12-20", 1, 37000001)), table(rain("2026-12-20", 1, "3725300")), table(rain("2026-12-19", 1)), table(rain("bad", 1)),
                       table(rain("2026-12-20", -1)), table(rain("2026-12-20", "1")), table(rain("2026-12-20", True)),
                       table(rain("2026-12-20", 1), rain("2026-12-20", 2)), table(rain("2026-12-20", 1), total=300),
                       table({"RR": 1}), {"data": []}, [], {"data": ["row"], "meta": {"total": 1}}):
            with self.subTest(answer=answer):
                api, _ = client(CATALOGUE, answer)
                with self.assertRaises(ApiResponseError):
                    await api.daily_rain(STATION, START, END)

    async def test_missing_or_hostile_catalogue(self):
        for catalogue in ({}, [], {"data": []}, {"data": CATALOGUE["data"][:2]},
                          {"data": [resource("2025-2026", "../../other")]}, {"data": ["row"]}):
            with self.subTest(catalogue=catalogue):
                api, http = client(catalogue)
                with self.assertRaises(ApiResponseError):
                    await api.daily_rain(STATION, START, END)
                self.assertEqual(http.get.await_count, 1)

    async def test_arguments(self):
        api, http = client()
        for args in (("3725300", START, END), (STATION, END, START), (STATION, date(2026, 1, 1), END)):
            with self.subTest(args=args), self.assertRaises(ValueError):
                await api.daily_rain(*args)
        http.get.assert_not_awaited()


def catalogue_today():
    year = datetime.now(UTC).year
    return {"data": [resource(f"{year - 1}-{year}", CURRENT)]}


class StationTests(unittest.IsolatedAsyncioTestCase):
    @staticmethod
    def row(station, lat, rr=1.0, name="AMBOISE"):
        return {"NUM_POSTE": station, "NOM_USUEL": name, "LAT": lat, "LON": 0.976833, "RR": rr}

    async def test_measuring_stations_nearest_first(self):
        api, _ = client(catalogue_today(), table(
            self.row(37023002, 47.18), self.row(37003001, 47.39), self.row(37000005, 47.39, None),
            self.row(37000006, None), self.row(37000007, 147.0),
        ))
        stations = await api.rain_stations("37", 47.39, 0.97)
        self.assertEqual([s.station_id for s in stations], ["37003001", "37023002"])

    async def test_late_publication_looks_further_back(self):
        api, http = client(catalogue_today(), table(), table(self.row(37003001, 47.39)))
        self.assertEqual(len(await api.rain_stations("37", 47.39, 0.97)), 1)
        self.assertEqual(http.get.await_count, 3)
        api, _ = client(catalogue_today(), table(), table())
        self.assertEqual(await api.rain_stations("37", 47.39, 0.97), [])

    def test_departments_and_hosts(self):
        self.assertEqual([station_department(code) for code in ("01014002", "20004002", "97105004", "98508001")],
                         ["01", "20", "971", "985"])
        self.assertEqual(HOSTS, {"www.data.gouv.fr", "tabular-api.data.gouv.fr"})


if __name__ == "__main__":
    unittest.main()
