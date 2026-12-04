"""Unit tests for detached ADES aggregation."""
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import unittest

from custom_components.hydrofrance.api.piezometry import HistoricalObservation
from custom_components.hydrofrance.historical_statistics import (
    HourlyStatistic,
    HistoricalStatistics,
    external_statistic_id,
    prepare_historical_statistics,
)
from custom_components.hydrofrance.models import GroundwaterObservation

STATION = "TEST"
START = datetime(2025, 11, 29, 21, tzinfo=timezone.utc)


def observation(instant, depth, elevation, qualification="Correcte", status="Donnée contrôlée niveau 2"):
    sample = GroundwaterObservation(STATION, "TEST/P", instant, START, depth, elevation)
    return HistoricalObservation(sample, instant.date(), qualification, status)


class HistoricalStatisticsTests(unittest.TestCase):
    def test_external_identity_distinguishes_station_and_quantity(self):
        ids = {
            external_statistic_id(station, quantity)
            for station in ("BSS001HMAP", "BSS003FVEA")
            for quantity in ("groundwater_depth", "groundwater_elevation")
        }
        self.assertEqual(len(ids), 4)
        self.assertTrue(all(stat_id.startswith("hydrofrance:") for stat_id in ids))
        self.assertEqual(
            external_statistic_id("BSS001HMAP", "groundwater_depth"),
            external_statistic_id("bss001hmap", "groundwater_depth"),
        )

    def test_hours_use_utc_and_keep_series_separate(self):
        later = START + timedelta(hours=2)
        samples = [
            observation(later, None, 30),
            observation(START + timedelta(minutes=45), 4, None),
            observation(START.astimezone(timezone(timedelta(hours=1))), 2, 28),
        ]
        result = prepare_historical_statistics(STATION, samples)
        self.assertEqual(result.depth, (HourlyStatistic(START, 3, 2, 4, 2),))
        self.assertEqual(result.elevation, (
            HourlyStatistic(START, 28, 28, 28, 1),
            HourlyStatistic(later, 30, 30, 30, 1),
        ))

    def test_replay_deduplicates_and_is_order_independent(self):
        sample = observation(START, 2, 28)
        repeated = replace(sample, observation=replace(sample.observation, retrieved_at=START + timedelta(hours=1)))
        expected = prepare_historical_statistics(STATION, [sample])
        self.assertEqual(prepare_historical_statistics(STATION, [repeated, sample]), expected)
        self.assertEqual(expected.depth[0].sample_count, 1)

    def test_missing_and_unqualified_observations_do_not_fill_gaps(self):
        items = [
            observation(START, None, None),
            observation(START + timedelta(hours=1), 0, 0, qualification=None),
            observation(START + timedelta(hours=2), 2, 28, status=None),
        ]
        self.assertEqual(prepare_historical_statistics(STATION, items), HistoricalStatistics((), (), 2))
        self.assertEqual(prepare_historical_statistics(STATION, []), HistoricalStatistics((), (), 0))

    def test_rejects_mixed_stations_and_conflicting_duplicates(self):
        item = observation(START, 2, 28)
        other = replace(item, observation=replace(item.observation, bss_id="OTHER"))
        with self.assertRaisesRegex(ValueError, "single station"):
            prepare_historical_statistics(STATION, [item, other])
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            prepare_historical_statistics(STATION, [item, observation(START, 3, 28)])
