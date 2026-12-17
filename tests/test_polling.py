"""Offline tests for shared polling and lifecycle."""
import asyncio
from datetime import datetime, timezone
import unittest
from unittest.mock import AsyncMock

from custom_components.hydrofrance.api.http import ApiUnavailable, RateLimited
from custom_components.hydrofrance.models import GroundwaterObservation
from custom_components.hydrofrance.polling import SharedPolling, groundwater_identity


def observation(station):
    now = datetime.now(timezone.utc)
    return GroundwaterObservation(station, station + "/P", now, now, 12.0, None)


class PollingTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = 0.0
        self.fetch = AsyncMock(side_effect=observation)
        self.polling = SharedPolling(self.fetch, identity=groundwater_identity, interval=100, error_interval=10,
                                     max_stations=2, clock=lambda: self.now)

    async def asyncTearDown(self):
        await self.polling.close()

    async def test_coalesce_and_cache(self):
        a, b = await asyncio.gather(self.polling.get("a"), self.polling.get("a"))
        self.assertEqual(a, b)
        self.assertEqual(self.fetch.await_count, 1)
        await self.polling.get("a")
        self.assertEqual(self.fetch.await_count, 1)
        self.now = 100
        await self.polling.get("a")
        self.assertEqual(self.fetch.await_count, 2)

    async def test_rate_limit_applies_to_other_stations(self):
        self.fetch.side_effect = RateLimited(120)
        result = await self.polling.get("a")
        self.assertEqual(result.status, "rate_limited")
        self.assertEqual(result.retry_in, 120)
        self.now = 30
        result = await self.polling.get("b")
        self.assertEqual(result.retry_in, 90)
        self.assertIsNone(result.last_attempt_at)
        self.assertIsNone(result.last_success_at)
        cached = await self.polling.get("a")
        self.assertIsNotNone(cached.last_attempt_at)
        self.assertIsNone(cached.last_success_at)
        self.assertEqual(self.fetch.await_count, 1)
        self.now = 120
        self.fetch.side_effect = observation
        self.assertEqual((await self.polling.get("b")).status, "ok")

    async def test_error_retains_previous_observation(self):
        first = await self.polling.get("a")
        self.now = 100
        self.fetch.side_effect = ApiUnavailable()
        failed = await self.polling.get("a")
        self.assertEqual(failed.status, "unavailable")
        self.assertEqual(failed.observation, first.observation)
        self.now = 110
        self.fetch.side_effect = observation
        self.assertEqual((await self.polling.get("a")).status, "ok")

    async def test_empty_is_not_successful_measurement(self):
        await self.polling.get("a")
        self.now = 100
        self.fetch.side_effect = None
        self.fetch.return_value = None
        result = await self.polling.get("a")
        self.assertEqual(result.status, "empty")
        self.assertIsNone(result.observation)
        self.assertIsNotNone(result.last_attempt_at)
        self.assertIsNotNone(result.last_success_at)

    async def test_bounded_cache(self):
        await self.polling.get("a")
        await self.polling.get("b")
        with self.assertRaises(ApiUnavailable):
            await self.polling.get("c")
        self.now = 100
        self.assertEqual((await self.polling.get("c")).status, "ok")

    async def test_cancel_consumer_does_not_cancel_shared_fetch(self):
        started = asyncio.Event()
        release = asyncio.Event()
        async def fetch(station):
            started.set()
            await release.wait()
            return observation(station)
        self.fetch.side_effect = fetch
        first = asyncio.create_task(self.polling.get("a"))
        await started.wait()
        second = asyncio.create_task(self.polling.get("a"))
        first.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await first
        release.set()
        self.assertEqual((await second).status, "ok")
        self.assertEqual(self.fetch.await_count, 1)

    async def test_close_cancels_owned_tasks(self):
        started = asyncio.Event()
        async def fetch(station):
            started.set()
            await asyncio.Event().wait()
        self.fetch.side_effect = fetch
        consumer = asyncio.create_task(self.polling.get("a"))
        await started.wait()
        await self.polling.close()
        with self.assertRaises(asyncio.CancelledError):
            await consumer
        with self.assertRaises(RuntimeError):
            await self.polling.get("a")


    async def test_option_uses_station_specific_cadences_and_recalculates_cache(self):
        await self.polling.get("a", interval=60)
        await self.polling.get("b", interval=180)
        self.now = 90
        await self.polling.get("a", interval=120)
        await self.polling.get("b", interval=180)
        self.assertEqual(self.fetch.await_count, 2)
        await self.polling.get("a", interval=60)
        self.assertEqual(self.fetch.await_count, 3)
        self.now = 180
        await self.polling.get("b", interval=180)
        self.assertEqual([call.args[0] for call in self.fetch.await_args_list], ["a", "b", "a", "b"])

    async def test_discard_forgets_one_key_only(self):
        await self.polling.get("a")
        await self.polling.get("b")
        await self.polling.discard("a")
        await self.polling.discard("missing")
        await self.polling.get("a")
        await self.polling.get("b")
        self.assertEqual([call.args[0] for call in self.fetch.await_args_list], ["a", "b", "a"])

    async def test_discard_cancels_in_flight_fetch_and_keeps_rate_limit(self):
        started = asyncio.Event()

        async def fetch(station):
            started.set()
            await asyncio.Event().wait()

        self.fetch.side_effect = fetch
        consumer = asyncio.create_task(self.polling.get("a"))
        await started.wait()
        await self.polling.discard("a")
        with self.assertRaises(asyncio.CancelledError):
            await consumer
        self.fetch.side_effect = RateLimited(50)
        await self.polling.get("b")
        calls = self.fetch.await_count
        await self.polling.discard("b")
        self.fetch.side_effect = observation
        self.assertEqual((await self.polling.get("a")).status, "rate_limited")
        self.assertEqual(self.fetch.await_count, calls)
        self.now = 50
        self.assertEqual((await self.polling.get("a")).status, "ok")
        self.assertEqual(self.fetch.await_count, calls + 1)

    async def test_option_change_keeps_provider_retry_after(self):
        self.fetch.side_effect = RateLimited(120)
        await self.polling.get("a", interval=180)
        self.now = 60
        self.assertEqual((await self.polling.get("a", interval=30)).retry_in, 60)
        self.assertEqual((await self.polling.get("b", interval=30)).retry_in, 60)
        self.assertEqual(self.fetch.await_count, 1)
