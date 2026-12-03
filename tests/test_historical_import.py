"""Test import ordering, replay and cancellation with isolated adapters."""
import asyncio
from datetime import date, datetime, timezone
import unittest
from unittest.mock import AsyncMock

from custom_components.hydrofrance.api.piezometry import HistoricalObservation
from custom_components.hydrofrance.historical_import import HistoricalImporter, ImportRange
from custom_components.hydrofrance.models import GroundwaterObservation

REQUEST = ImportRange("TEST", date(2025, 1, 1), date(2025, 1, 10))
BOUNDARY = date(2025, 1, 8)


class MemoryCheckpoints:
    def __init__(self):
        self.data = {}

    async def load(self, request):
        return self.data.get(request)

    async def save(self, request, next_date):
        self.data[request] = next_date


def reading(day):
    instant = datetime(day.year, day.month, day.day, tzinfo=timezone.utc)
    values = GroundwaterObservation("TEST", "TEST/P", instant, instant, 3.2, 29.1)
    return HistoricalObservation(values, day, "Correcte", "Donnée contrôlée niveau 2")


class HistoricalImporterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.checkpoints = MemoryCheckpoints()
        self.client = AsyncMock()
        async def fetch(station, start, end):
            return [reading(start)]
        self.client.historical_window.side_effect = fetch
        self.rows = {}

    async def write(self, station, statistics):
        for quantity, rows in (("depth", statistics.depth), ("elevation", statistics.elevation)):
            for row in rows:
                self.rows[station, quantity, row.start] = row

    async def test_complete_replay_is_a_noop(self):
        importer = HistoricalImporter(self.client, self.checkpoints, self.write)
        await importer.run(REQUEST)
        await HistoricalImporter(self.client, self.checkpoints, self.write).run(REQUEST)
        self.assertEqual(self.checkpoints.data[REQUEST], REQUEST.end)
        self.assertEqual(
            [call.args for call in self.client.historical_window.await_args_list],
            [("TEST", REQUEST.start, BOUNDARY), ("TEST", BOUNDARY, REQUEST.end)],
        )
        self.assertEqual(len(self.rows), 4)

    async def test_checkpoint_error_after_confirmed_write_replays_without_duplicates(self):
        save = self.checkpoints.save
        self.checkpoints.save = AsyncMock(side_effect=OSError("storage unavailable"))
        with self.assertRaises(OSError):
            await HistoricalImporter(self.client, self.checkpoints, self.write).run(REQUEST)
        self.assertEqual(len(self.rows), 2)
        self.assertNotIn(REQUEST, self.checkpoints.data)
        self.checkpoints.save = save
        await HistoricalImporter(self.client, self.checkpoints, self.write).run(REQUEST)
        self.assertEqual(self.checkpoints.data[REQUEST], REQUEST.end)
        self.assertEqual(len(self.rows), 4)

    async def test_cancel_during_write_releases_station_and_keeps_confirmed_checkpoint(self):
        started = asyncio.Event()
        async def write(station, statistics):
            if statistics.depth[0].start.date() == BOUNDARY:
                started.set()
                await asyncio.Event().wait()
            await self.write(station, statistics)

        importer = HistoricalImporter(self.client, self.checkpoints, write)
        task = asyncio.create_task(importer.run(REQUEST))
        await asyncio.wait_for(started.wait(), timeout=2)
        with self.assertRaisesRegex(RuntimeError, "already running"):
            await importer.run(REQUEST)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertEqual(self.checkpoints.data[REQUEST], BOUNDARY)
        await HistoricalImporter(self.client, self.checkpoints, self.write).run(REQUEST)
        self.assertEqual(self.checkpoints.data[REQUEST], REQUEST.end)
        self.assertEqual(len(self.rows), 4)

    async def test_empty_batch_advances_and_transport_error_does_not(self):
        self.client.historical_window.side_effect = [[], TimeoutError()]
        write = AsyncMock()
        importer = HistoricalImporter(self.client, self.checkpoints, write)
        with self.assertRaises(TimeoutError):
            await importer.run(REQUEST)
        write.assert_not_awaited()
        self.assertEqual(self.checkpoints.data[REQUEST], BOUNDARY)
