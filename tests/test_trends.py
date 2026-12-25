"""Offline checks for groundwater trends on irregular observations."""
import math
import unittest
from datetime import UTC, datetime, timedelta

from custom_components.hydrofrance.models import GroundwaterObservation
from custom_components.hydrofrance.trends import groundwater_trends, rounded_change

LATEST = datetime(2026, 12, 3, 10, tzinfo=UTC)
STATION = "BSS-TEST"
DAY = timedelta(days=1)


def observation(age, depth, elevation=None, station=STATION):
    return GroundwaterObservation(station, "TEST", LATEST - age, LATEST, depth, elevation)


class GroundwaterTrendTests(unittest.TestCase):
    def test_irregular_measurements_show_rise_for_both_quantities(self):
        samples = [
            observation(timedelta(0), 5, 25),
            observation(timedelta(days=30, hours=12), 9, 21),
            observation(timedelta(hours=26), 6, 24),
            observation(timedelta(days=7, hours=9), 8, 22),
        ]
        for field in ("depth_m", "elevation_ngf_m"):
            with self.subTest(field=field):
                result = groundwater_trends(samples, station=STATION, field=field)
                self.assertEqual(list(result), [DAY, 7 * DAY, 30 * DAY])
                self.assertEqual([trend.rise_m for trend in result.values()], [1, 3, 4])
                day = result[DAY]
                self.assertEqual(day.previous_at, LATEST - timedelta(hours=26))
                self.assertEqual(day.latest_at, LATEST)
                self.assertEqual(day.sample_count, 2)
                self.assertEqual(result[30 * DAY].sample_count, 4)

    def test_gaps_and_missing_latest_do_not_create_trends(self):
        earlier = observation(timedelta(hours=28), 5)
        for samples in (
            [],
            [earlier, observation(timedelta(0), 5)],
            [observation(DAY, 5), observation(timedelta(0), None)],
            [observation(DAY, None), observation(timedelta(0), 5)],
        ):
            with self.subTest(samples=samples):
                self.assertEqual(groundwater_trends(samples, station=STATION, field="depth_m"), {})

    def test_ties_choose_earlier_observation_without_double_counting(self):
        old = observation(timedelta(hours=25), 6)
        newer = observation(timedelta(hours=23), 5)
        latest = observation(timedelta(0), 7)
        result = groundwater_trends([newer, latest, old, old], station=STATION, field="depth_m")
        self.assertEqual(result[DAY].previous_at, old.measured_at)
        self.assertEqual(result[DAY].sample_count, 3)
        self.assertEqual(result[DAY].rise_m, -1)

    def test_reject_station_mix_and_conflicting_duplicates(self):
        for samples in (
            [observation(DAY, 5, station="OTHER"), observation(timedelta(0), 6)],
            [observation(DAY, 5), observation(DAY, 6)],
        ):
            with self.subTest(samples=samples), self.assertRaises(ValueError):
                groundwater_trends(samples, station=STATION, field="depth_m")


class RoundingTests(unittest.TestCase):
    """#255: changes at the 1 mm resolution, never a float residue or -0.0."""

    def assertPositiveZero(self, value):
        self.assertEqual(value, 0.0)
        self.assertEqual(math.copysign(1, value), 1.0)

    def test_rounded_change(self):
        self.assertEqual(rounded_change(0.529999999999999), 0.53)
        self.assertEqual(rounded_change(0.0100000000000016), 0.01)
        self.assertEqual(rounded_change(-0.1234), -0.123)
        for value in (-0.0, 0.0, -0.0004, 0.0004):
            with self.subTest(value=value):
                self.assertPositiveZero(rounded_change(value))

    def test_depth_trend_has_no_float_residue(self):
        # A depth falling from 10.01 m to 10.0 m is a 1 cm rise of the water table.
        result = groundwater_trends(
            [observation(DAY, 10.01), observation(timedelta(0), 10.0)], station=STATION, field="depth_m")
        self.assertNotEqual(10.01 - 10.0, 0.01)  # The residue this rounding removes.
        self.assertEqual(result[DAY].rise_m, 0.01)

    def test_unchanged_depth_is_a_positive_zero(self):
        # Negating an unchanged depth gave -0.0 before #255.
        result = groundwater_trends(
            [observation(DAY, 5.0), observation(timedelta(0), 5.0)], station=STATION, field="depth_m")
        self.assertPositiveZero(result[DAY].rise_m)

    def test_sign_follows_the_water_table_for_both_quantities(self):
        # Deeper water is a fall; a higher NGF level is a rise.
        depth = groundwater_trends(
            [observation(DAY, 5.0), observation(timedelta(0), 5.25)], station=STATION, field="depth_m")
        self.assertEqual(depth[DAY].rise_m, -0.25)
        level = groundwater_trends(
            [observation(DAY, None, 60.0), observation(timedelta(0), None, 60.25)],
            station=STATION, field="elevation_ngf_m")
        self.assertEqual(level[DAY].rise_m, 0.25)
