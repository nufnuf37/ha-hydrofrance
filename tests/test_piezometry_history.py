"""Offline checks for the bounded ADES history adapter."""
from datetime import date, datetime, timezone
import unittest
from unittest.mock import AsyncMock

from custom_components.hydrofrance.api.http import ApiResponseError, RateLimited
from custom_components.hydrofrance.api.piezometry import BASE, PiezometryClient

START = date(2025, 11, 25)
END = date(2025, 12, 2)
STATION = "BSS001HMAP"
OBSERVATION = {
    "bss_id": STATION,
    "code_bss": "04862X0003/FAEP",
    "date_mesure": "2025-11-29",
    "timestamp_mesure": 1764450000000,
    "profondeur_nappe": 3.16,
    "niveau_nappe_eau": 29.17,
    "qualification": "Correcte",
    "statut": "Donnée contrôlée niveau 2",
}
SECOND_OBSERVATION = {
    **OBSERVATION, "date_mesure": "2025-11-30", "timestamp_mesure": 1764540000000,
    "profondeur_nappe": 3.14, "niveau_nappe_eau": 29.19,
}


class HistoricalWindowTests(unittest.IsolatedAsyncioTestCase):
    async def test_real_values_and_safe_pagination(self):
        http = AsyncMock()
        http.get.side_effect = [
            {"count": 3, "next": "https://example.invalid/", "data": [OBSERVATION, SECOND_OBSERVATION]},
            {"count": 3, "next": None, "data": [SECOND_OBSERVATION]},
        ]
        result = await PiezometryClient(http).historical_window(STATION, START, END, page_size=2)
        self.assertEqual(len(result), 2)
        first = result[0]
        self.assertEqual(first.observation.measured_at, datetime(2025, 11, 29, 21, tzinfo=timezone.utc))
        self.assertEqual(first.source_date, date(2025, 11, 29))
        self.assertEqual(first.observation.depth_m, 3.16)
        self.assertEqual(first.observation.elevation_ngf_m, 29.17)
        self.assertEqual(first.qualification, "Correcte")
        self.assertTrue(all(call.args[0] == BASE + "/chroniques" for call in http.get.await_args_list))
        self.assertEqual([call.args[1]["page"] for call in http.get.await_args_list], [1, 2])
        self.assertEqual(http.get.await_args.args[1]["date_fin_mesure"], END.isoformat())

    async def test_final_midnight_belongs_only_to_the_following_window(self):
        midnight = datetime.combine(END, datetime.min.time(), timezone.utc)
        endpoint = {
            **OBSERVATION, "date_mesure": END.isoformat(),
            "timestamp_mesure": int(midnight.timestamp() * 1000),
        }
        http = AsyncMock()
        http.get.return_value = {"count": 1, "data": [endpoint], "next": None}
        client = PiezometryClient(http)
        self.assertEqual(await client.historical_window(STATION, START, END), [])
        result, = await client.historical_window(STATION, END, date(2025, 12, 3))
        self.assertEqual(result.observation.measured_at, midnight)

    async def test_empty_and_missing_values(self):
        http = AsyncMock()
        client = PiezometryClient(http)
        http.get.return_value = {"count": 0, "data": [], "next": None}
        self.assertEqual(await client.historical_window(STATION, START, END), [])
        missing = {**OBSERVATION, "profondeur_nappe": None, "niveau_nappe_eau": None}
        http.get.return_value = {"count": 1, "data": [missing], "next": None}
        first, = await client.historical_window(STATION, START, END)
        self.assertIsNone(first.observation.depth_m)
        self.assertIsNone(first.observation.elevation_ngf_m)

    async def test_reject_conflicts_and_unrelated_data(self):
        http = AsyncMock()
        client = PiezometryClient(http)
        for selection in (
            [{**OBSERVATION, "date_mesure": END.isoformat(), "timestamp_mesure": 1764662400001}],            [{**OBSERVATION, "bss_id": "BSS001FHPZ"}],
            [{**OBSERVATION, "timestamp_mesure": 1764450000}],
            [{**OBSERVATION, "date_mesure": "2024-11-29", "timestamp_mesure": 1732914000000}],
            [OBSERVATION, {**OBSERVATION, "profondeur_nappe": 8.0}],
        ):
            with self.subTest(data=selection), self.assertRaises(ApiResponseError):
                http.get.return_value = {"count": len(selection), "data": selection, "next": None}
                await client.historical_window(STATION, START, END)

    async def test_reject_incomplete_or_unbounded_windows(self):
        http = AsyncMock()
        client = PiezometryClient(http)
        with self.assertRaises(ValueError):
            await client.historical_window(STATION, START, date(2026, 1, 1))
        with self.assertRaises(ValueError):
            await client.historical_window(STATION, START, START)
        http.get.assert_not_awaited()

        for next_page in (None, "another page"):
            with self.subTest(next_page=next_page), self.assertRaises(ApiResponseError):
                http.get.return_value = {"count": 2, "data": [OBSERVATION], "next": next_page}
                await client.historical_window(STATION, START, END, max_pages=1)

    async def test_rate_limit_propagates_for_a_later_retry(self):
        http = AsyncMock()
        http.get.side_effect = RateLimited(120)
        with self.assertRaises(RateLimited) as raised:
            await PiezometryClient(http).historical_window(STATION, START, END)
        self.assertEqual(raised.exception.retry_after, 120)
        http.get.assert_awaited_once()
