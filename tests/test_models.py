"""Offline tests for initial observation semantics."""
import unittest
from datetime import datetime, timedelta, timezone
from custom_components.hydrofrance.models import GroundwaterObservation


class GroundwaterObservationTests(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 3, tzinfo=timezone.utc)

    def observation(self, age=24, depth=60.595, elevation=None):
        return GroundwaterObservation(
            "BSS001FHPZ", "04578X0102/FAEP",
            self.now - timedelta(hours=age), self.now, depth, elevation,
        )

    def test_freshness(self):
        self.assertEqual(self.observation().freshness(self.now, timedelta(hours=48)), "fresh")
        self.assertEqual(self.observation(48).freshness(self.now, timedelta(hours=48)), "fresh")
        self.assertEqual(self.observation(49).freshness(self.now, timedelta(hours=48)), "stale")
        self.assertEqual(self.observation(-1).freshness(self.now, timedelta(hours=48)), "unknown")

    def test_missing_and_negative(self):
        self.assertIsNone(self.observation(depth=None).depth_m)
        self.assertEqual(self.observation(depth=-1).depth_m, -1)

    def test_invalid_number(self):
        for value in (float("nan"), float("inf"), True):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.observation(depth=value)

    def test_naive_timestamp(self):
        with self.assertRaises(ValueError):
            GroundwaterObservation("id", "code", self.now.replace(tzinfo=None), self.now, None, None)
