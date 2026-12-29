"""Seasonal discharge level: classes, reference and refusals (#242)."""
import unittest
from datetime import date, timedelta

from custom_components.hydrofrance.flow_level import (
    LEVELS,
    flow_level,
    reference_start,
    season_values,
)
from tests.test_hydrometry import Response, client, envelope

TODAY = date(2026, 12, 29)
CODE = "K683002001"


def series(years, value, today=TODAY):
    """Every day of the given past years, ``value(year)`` m³/s."""
    daily = {}
    for year in years:
        day = date(year, 1, 1)
        while day.year == year and day < today - timedelta(days=30):
            daily[day] = float(value(year))
            day += timedelta(days=1)
    return daily


class FlowLevelTests(unittest.TestCase):
    def level(self, flow, daily=None, day=TODAY - timedelta(days=1), today=TODAY):
        daily = series(range(1994, 2027), lambda year: year - 1995) if daily is None else dict(daily)
        daily[day] = float(flow)
        return flow_level(daily, today)

    def test_seven_classes_follow_the_reference(self):
        # Reference years 1996-2025 hold 1 to 30 m³/s: 30 equal shares.
        seen = [self.level(flow).level for flow in (0.5, 4.5, 9.5, 15.5, 20.5, 25.5, 40)]
        self.assertEqual(seen, list(LEVELS))

    def test_result_names_its_reference(self):
        level = self.level(15.5)
        self.assertEqual((level.reference_years, level.first_year, level.last_year), (30, 1996, 2025))
        # The season spans two calendar years, hence not exactly 50.
        self.assertAlmostEqual(level.percentile, 50, delta=2)
        self.assertEqual((level.day, level.flow_m3s), (date(2026, 12, 28), 15.5))

    def test_usually_dry_river_reads_normal_at_zero(self):
        level = self.level(0, series(range(1994, 2027), lambda year: 0))
        self.assertEqual(level.level, "normal")

    def test_no_value_is_not_a_low_flow(self):
        level = flow_level({}, TODAY)
        self.assertEqual((level.level, level.reason), (None, "no_daily_discharge"))

    def test_old_or_future_value_gives_no_class(self):
        for day in (TODAY - timedelta(days=5), TODAY + timedelta(days=1)):
            with self.subTest(day=day):
                level = self.level(5, day=day)
                self.assertEqual((level.level, level.reason), (None, "outdated"))
        self.assertIsNotNone(self.level(5, day=TODAY - timedelta(days=4)).level)

    def test_short_history_gives_no_class(self):
        level = self.level(5, series(range(2012, 2027), lambda year: 5))
        self.assertEqual((level.level, level.reason, level.reference_years), (None, "short_history", 14))
        self.assertIsNotNone(self.level(5, series(range(2011, 2027), lambda year: 5)).level)

    def test_incomplete_seasons_are_not_reference_years(self):
        daily = series(range(1994, 2027), lambda year: 5)
        for offset in range(12):  # 19 of 31 days left in December 2020
            del daily[date(2020, 12, 13) + timedelta(days=offset)]
        seasons = season_values(daily, date(2026, 12, 28))
        self.assertNotIn(2020, seasons)
        self.assertEqual(len(seasons), 29)

    def test_seasons_cross_the_new_year_and_leap_days(self):
        daily = series(range(1994, 2029), lambda year: 5, today=date(2028, 3, 31))
        self.assertEqual(set(map(len, season_values(daily, date(2027, 1, 3)).values())), {31})
        self.assertEqual(len(season_values(daily, date(2028, 2, 29))), 30)

    def test_requested_period_covers_every_season(self):
        for today in (date(2027, 1, 1), date(2028, 2, 29), TODAY):
            oldest = date(today.year - 30, 1, 1) - timedelta(days=15)
            self.assertLessEqual(reference_start(today), oldest)


class DailyFlowsTests(unittest.IsolatedAsyncioTestCase):
    START, END = date(2026, 12, 20), date(2026, 12, 29)

    @staticmethod
    def row(day, value, code=CODE):
        return {"code_station": code, "date_obs_elab": day, "resultat_obs_elab": value}

    async def read(self, data):
        hydro, session = client(data if isinstance(data, Response) else envelope(data))
        return await hydro.daily_flows(CODE, self.START, self.END), session

    async def test_units_missing_values_and_request(self):
        # Real values of 20 and 28 December 2026 (Loire at Langeais).
        daily, session = await self.read([
            self.row("2026-12-20", 221669.0), self.row("2026-12-21", None), self.row("2026-12-28", 503035.0),
        ])
        self.assertEqual(daily, {date(2026, 12, 20): 221.669, date(2026, 12, 28): 503.035})
        url, params = session.calls[0]
        self.assertTrue(url.endswith("/obs_elab"))
        self.assertEqual(params["grandeur_hydro_elab"], "QmnJ")
        self.assertEqual((params["date_debut_obs_elab"], params["date_fin_obs_elab"]), ("2026-12-20", "2026-12-29"))

    async def test_conflicting_day_is_dropped(self):
        daily, _ = await self.read([
            self.row("2026-12-20", 1000), self.row("2026-12-20", 2000),
            self.row("2026-12-21", 3000), self.row("2026-12-21", 3000),
        ])
        self.assertEqual(daily, {date(2026, 12, 21): 3.0})

    async def test_invalid_answers_are_refused(self):
        from custom_components.hydrofrance.api.http import ApiResponseError

        for row in (self.row("2026-12-20", 1, "K000000000"), self.row("2026-12-01", 1),
                    self.row("bad", 1), self.row(None, 1), self.row("2026-12-20", "1")):
            with self.subTest(row=row), self.assertRaises(ApiResponseError):
                await self.read([row])
        with self.assertRaises(ApiResponseError):
            await self.read(Response(206, {"count": 2, "next": "https://example.org", "data": []}))
        hydro, _ = client()
        with self.assertRaises(ValueError):
            await hydro.daily_flows(CODE, self.END, self.START)


if __name__ == "__main__":
    unittest.main()
