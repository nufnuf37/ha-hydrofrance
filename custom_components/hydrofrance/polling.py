"""Shared station polling primitives independent of Home Assistant."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, replace
from datetime import datetime, timezone
import time
from typing import Generic, TypeVar

from .api.http import ApiError, ApiUnavailable, RateLimited
from .models import GroundwaterObservation
from .const import DEFAULT_GROUNDWATER_INTERVAL_SECONDS
ObservationT = TypeVar("ObservationT")


def groundwater_identity(observation: GroundwaterObservation) -> str:
    """Station identity of a groundwater observation."""
    return observation.bss_id


@dataclass(frozen=True, slots=True)
class PollResult(Generic[ObservationT]):
    observation: ObservationT | None
    status: str
    retry_in: float = 0
    last_attempt_at: datetime | None = None
    last_success_at: datetime | None = None


@dataclass(slots=True)
class _Entry(Generic[ObservationT]):
    result: PollResult[ObservationT] | None = None
    next_at: float = 0
    completed_at: float = 0
    task: asyncio.Task[PollResult[ObservationT]] | None = None


class SharedPolling(Generic[ObservationT]):
    """Coalesce concurrent station requests and bound cached results.

    One instance per integration runtime. Consumers receive the same result
    for a station during its refresh interval. Closing cancels owned tasks;
    cancelling an individual consumer does not cancel a shared fetch.
    """

    def __init__(
        self,
        fetch: Callable[[str], Awaitable[ObservationT | None]],
        *,
        identity: Callable[[ObservationT], str],
        interval: float = DEFAULT_GROUNDWATER_INTERVAL_SECONDS,
        error_interval: float = 300,
        max_stations: int = 128,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not (0 < interval <= 86400 and 0 < error_interval <= interval
                and 1 <= max_stations <= 1024):
            raise ValueError("Invalid polling bounds")
        self._fetch = fetch
        self._identity = identity
        self._interval = interval
        self._error_interval = error_interval
        self._max_stations = max_stations
        self._clock = clock
        self._entries: dict[str, _Entry[ObservationT]] = {}
        self._rate_limit_until = 0.0
        self._closed = False

    async def get(self, station: str, *, interval: float | None = None) -> PollResult[ObservationT]:
        if self._closed:
            raise RuntimeError("Polling service closed")
        if not isinstance(station, str) or not station.strip():
            raise ValueError("Station identifier required")
        interval = self._interval if interval is None else interval
        if not self._error_interval <= interval <= 86400:
            raise ValueError("Invalid station polling interval")
        entry = self._entries.get(station)
        now = self._clock()
        if entry is not None and entry.task is not None:
            return await asyncio.shield(entry.task)
        if entry is not None and entry.result is not None:
            if entry.result.status in ("ok", "empty"):
                entry.next_at = entry.completed_at + interval
            if now < entry.next_at:
                return self._remaining(entry, now)
        if now < self._rate_limit_until:
            previous: PollResult[ObservationT] = (
                entry.result if entry and entry.result else PollResult(None, "empty")
            )
            return replace(previous, status="rate_limited", retry_in=self._rate_limit_until - now)
        if entry is None:
            if len(self._entries) >= self._max_stations:
                # Evict only idle, expired entries; never discard an active task.
                expired = [
                    key for key, value in self._entries.items()
                    if value.task is None and value.next_at <= now
                ]
                if not expired:
                    raise ApiUnavailable("Polling cache capacity reached")
                del self._entries[expired[0]]
            entry = self._entries[station] = _Entry[ObservationT]()
        entry.task = asyncio.create_task(self._refresh(station, entry, interval))
        return await asyncio.shield(entry.task)

    def _remaining(self, entry: _Entry[ObservationT], now: float) -> PollResult[ObservationT]:
        assert entry.result is not None
        return replace(
            entry.result,
            retry_in=max(0.0, entry.next_at - now) if entry.result.status != "ok" else 0,
        )

    async def _refresh(
        self, station: str, entry: _Entry[ObservationT], interval: float
    ) -> PollResult[ObservationT]:
        previous = entry.result.observation if entry.result else None
        last_attempt_at = datetime.now(timezone.utc)
        last_success_at = entry.result.last_success_at if entry.result else None
        try:
            observation = await self._fetch(station)
            if observation is not None and self._identity(observation) != station:
                raise ApiError("Unexpected station identity")
            # An empty successful response is not a current observation.
            result: PollResult[ObservationT] = PollResult(
                observation, "ok" if observation is not None else "empty"
            )
            last_success_at = datetime.now(timezone.utc)
            delay = interval
        except RateLimited as exc:
            delay = max(self._error_interval, exc.retry_after or 0)
            self._rate_limit_until = max(self._rate_limit_until, self._clock() + delay)
            result = PollResult(previous, "rate_limited", delay)
        except ApiError:
            delay = self._error_interval
            result = PollResult(previous, "unavailable", delay)
        finally:
            entry.task = None
        entry.result = replace(
            result, last_attempt_at=last_attempt_at, last_success_at=last_success_at
        )
        entry.completed_at = self._clock()
        entry.next_at = entry.completed_at + delay
        return entry.result

    async def discard(self, station: str) -> None:
        """Forget one key: its next ``get`` fetches again.

        Used when a consumer's configuration changes, so a stale cached result
        is never served for the new configuration. An in-flight fetch for the
        key is cancelled; other keys and the provider-wide rate limit stay.
        """
        entry = self._entries.pop(station, None)
        if entry is not None and entry.task is not None:
            entry.task.cancel()
            await asyncio.gather(entry.task, return_exceptions=True)

    async def close(self) -> None:
        self._closed = True
        tasks = [entry.task for entry in self._entries.values() if entry.task is not None]
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._entries.clear()
