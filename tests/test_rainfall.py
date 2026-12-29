"""Rolling rainfall totals: windows, gaps and refusals (#64)."""
import unittest
from datetime import UTC, date, datetime, timedelta, timezone

from custom_components.hydrofrance.rainfall import daily_totals, hourly_totals

NOW = datetime(2026, 12, 29, 11, 40, tzinfo=UTC)
END = datetime(2026, 12, 29, 11, tzinfo=UTC)
TODAY = date(2026, 12, 29)


def hours(count, value=0.1, end=END):
    return {end - timedelta(hours=n): value for n in range(1, count + 1)}


def days(count, value=1.0, last=TODAY - timedelta(days=1)):
    return {last - timedelta(days=n): value for n in range(count)}


class HourlyTests(unittest.TestCase):
    def test_windows_end_at_the_last_full_hour(self):
        data = hours(2160) | {END: 50.0, END - timedelta(hours=2161): 50.0}
        totals = hourly_totals(data, NOW)
        self.assertEqual({key: total.total_mm for key, total in totals.items()}, {
            "rainfall_24h": 2.4, "rainfall_7d": 16.8, "rainfall_30d": 72.0, "rainfall_90d": 216.0,
        })
        day = totals["rainfall_24h"]
        self.assertEqual((day.start, day.end, day.coverage), (END - timedelta(hours=24), END, 1.0))

    def test_dry_period_is_zero_only_when_documented(self):
        self.assertEqual(hourly_totals(hours(24, 0.0), NOW)["rainfall_24h"].total_mm, 0.0)
        empty = hourly_totals({}, NOW)["rainfall_24h"]
        self.assertEqual((empty.total_mm, empty.partial_mm, empty.reason), (None, None, "no_data"))

    def test_coverage_threshold(self):
        # 22 of 24 hours is above 90 %, 21 is below.
        self.assertEqual(hourly_totals(hours(22), NOW)["rainfall_24h"].total_mm, 2.2)
        short = hourly_totals(hours(21), NOW)["rainfall_24h"]
        self.assertEqual((short.total_mm, short.partial_mm, short.reason), (None, 2.1, "insufficient_coverage"))
        self.assertEqual(short.coverage, 0.875)

    def test_clock_changes_do_not_move_windows(self):
        # 24 hours are 24 hours, whatever the local time zone says.
        summer = timezone(timedelta(hours=2))
        end = datetime(2026, 10, 25, 3, tzinfo=UTC)
        totals = hourly_totals(hours(24, 1.0, end), datetime(2026, 10, 25, 5, 30, tzinfo=summer))
        self.assertEqual(totals["rainfall_24h"].total_mm, 24.0)


class DailyTests(unittest.TestCase):
    def test_windows_end_at_the_last_published_day(self):
        totals = daily_totals(days(95), TODAY)
        self.assertEqual({key: total.total_mm for key, total in totals.items()}, {
            "rainfall_day": 1.0, "rainfall_7d": 7.0, "rainfall_30d": 30.0, "rainfall_90d": 90.0,
        })
        self.assertEqual(totals["rainfall_7d"].start, date(2026, 12, 22))

    def test_missing_day_is_not_a_dry_day(self):
        data = days(95)
        del data[date(2026, 12, 25)]
        totals = daily_totals(data, TODAY)
        self.assertEqual((totals["rainfall_7d"].total_mm, totals["rainfall_7d"].partial_mm), (None, 6.0))
        self.assertEqual(totals["rainfall_30d"].total_mm, 29.0)

    def test_old_series_and_no_series(self):
        old = daily_totals(days(95, last=TODAY - timedelta(days=8)), TODAY)
        self.assertEqual({(t.total_mm, t.reason) for t in old.values()}, {(None, "outdated")})
        self.assertEqual({t.reason for t in daily_totals({}, TODAY).values()}, {"no_data"})


if __name__ == "__main__":
    unittest.main()
