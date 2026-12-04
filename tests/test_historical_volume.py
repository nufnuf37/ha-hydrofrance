"""Exercise multi-year ADES imports using the real reader and synthetic pages."""
import asyncio
from collections import Counter
from datetime import date, datetime, time, timedelta, timezone
import unittest

from custom_components.hydrofrance.api.http import ApiUnavailable
from custom_components.hydrofrance.api.piezometry import PiezometryClient
from custom_components.hydrofrance.historical_import import HistoricalImporter, ImportRange

STATION = "BSS000TEST"
FIRST = ImportRange(STATION, date(2023, 1, 1), date(2024, 1, 1))
SECOND = ImportRange(STATION, FIRST.end, date(2025, 1, 1))
INTERRUPTED = SECOND.start + timedelta(days=14)


class SyntheticPages:
    """Generate two controlled observations per hour, one page at a time."""

    def __init__(self):
        self.pages = Counter()
        self.fail_once = True
        self.correction = 0

    async def get(self, url, params):
        await asyncio.sleep(0)
        if not url.endswith("/chroniques") or params["bss_id"] != STATION:
            raise AssertionError("Unexpected history request")
        start = date.fromisoformat(params["date_debut_mesure"])
        end = date.fromisoformat(params["date_fin_mesure"])
        days = (end - start).days
        if not 1 <= days <= 7 or params["size"] != 100:
            raise AssertionError("History requests must use bounded windows and pages")
        page = params["page"]
        self.pages[start, page] += 1
        if start == INTERRUPTED and page == 2 and self.fail_once:
            self.fail_once = False
            raise ApiUnavailable("Synthetic pagination failure")

        start_at = datetime.combine(start, time.min, timezone.utc)
        # Match the observed API behavior of returning the exclusive final midnight.
        count = days * 48 + 1
        offset = (page - 1) * 100
        records = []
        for index in range(offset, min(offset + 100, count)):
            instant = start_at + timedelta(minutes=30 * index)
            depth = 3 + 2 * (index % 2) + self.correction
            records.append({
                "bss_id": STATION,
                "code_bss": "TEST",
                "date_mesure": instant.date().isoformat(),
                "timestamp_mesure": int(instant.timestamp() * 1000),
                "profondeur_nappe": depth,
                "niveau_nappe_eau": 30 - depth,
                "qualification": "Correcte",
                "statut": "Donnée contrôlée niveau 2",
            })
        return {"count": count, "data": records, "next": offset + 100 < count}


class Checkpoints:
    def __init__(self):
        self.cursors = {}

    async def load(self, request):
        return self.cursors.get(request)

    async def save(self, request, next_date):
        self.cursors[request] = next_date


class HistoricalVolumeTests(unittest.IsolatedAsyncioTestCase):
    async def test_multi_year_pagination_recovery_and_overlapping_correction(self):
        source = SyntheticPages()
        checkpoints = Checkpoints()
        writes = []
        rows = {}

        async def write(station, statistics):
            self.assertEqual(station, STATION)
            self.assertLessEqual(len(statistics.depth), 7 * 24)
            self.assertEqual(len(statistics.depth), len(statistics.elevation))
            writes.append(statistics.depth[0].start.date())
            for depth, elevation in zip(statistics.depth, statistics.elevation, strict=True):
                self.assertEqual(depth.start, elevation.start)
                self.assertEqual(depth.sample_count, 2)
                self.assertEqual(elevation.sample_count, 2)
                self.assertEqual(
                    (depth.minimum, depth.mean, depth.maximum),
                    (3 + source.correction, 4 + source.correction, 5 + source.correction),
                )
                self.assertEqual(
                    (elevation.minimum, elevation.mean, elevation.maximum),
                    (25 - source.correction, 26 - source.correction, 27 - source.correction),
                )
                # Model Recorder upsert by station, quantity and UTC hour.
                rows["depth", depth.start] = depth.mean
                rows["elevation", elevation.start] = elevation.mean

        def importer():
            return HistoricalImporter(PiezometryClient(source), checkpoints, write)

        await importer().run(FIRST)
        with self.assertRaises(ApiUnavailable):
            await importer().run(SECOND)
        self.assertEqual(checkpoints.cursors[SECOND], INTERRUPTED)
        self.assertNotIn(INTERRUPTED, writes)
        self.assertEqual(source.pages[INTERRUPTED, 2], 1)

        await importer().run(SECOND)
        self.assertEqual(checkpoints.cursors, {FIRST: FIRST.end, SECOND: SECOND.end})
        self.assertEqual(source.pages[SECOND.start, 1], 1)
        self.assertEqual(source.pages[INTERRUPTED, 1], 2)
        self.assertEqual(source.pages[INTERRUPTED, 2], 2)
        self.assertEqual(len(writes), 106)
        self.assertEqual(len(rows), 2 * 24 * 731)
        self.assertEqual(
            max(hour for _, hour in rows),
            datetime.combine(SECOND.end, time.min, timezone.utc) - timedelta(hours=1),
        )

        page_counts = source.pages.copy()
        await importer().run(SECOND)
        self.assertEqual(source.pages, page_counts)
        self.assertEqual(len(writes), 106)

        # A distinct overlapping request can replace hours with updated upstream values.
        source.correction = 1
        correction = ImportRange(STATION, SECOND.start, SECOND.start + timedelta(days=1))
        await importer().run(correction)
        corrected = datetime.combine(SECOND.start, time.min, timezone.utc)
        self.assertEqual(rows["depth", corrected], 5)
        self.assertEqual(rows["elevation", corrected], 25)
        self.assertEqual(rows["depth", corrected + timedelta(days=1)], 4)
        self.assertEqual(len(rows), 2 * 24 * 731)
