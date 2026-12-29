"""Collection of the daily discharges behind the seasonal level (#242)."""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime, timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api.http import ApiError, RateLimited
from .api.hydrometry import HydrometryClient
from .flow_level import FlowLevel, flow_level, reference_start

_LOGGER = logging.getLogger(__name__)
UPDATE_INTERVAL = timedelta(hours=6)
RETRY_SECONDS = 1800
# The long series (about 1 MB) is read again monthly, for revisions.
REFERENCE_REFRESH = timedelta(days=30)
RECENT_DAYS = timedelta(days=10)


class FlowLevelCoordinator(DataUpdateCoordinator[FlowLevel]):
    """Separate from the real-time collection: its failures never affect it."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: HydrometryClient):
        super().__init__(
            hass, _LOGGER, config_entry=entry,
            name="HydroFrance river level", update_interval=UPDATE_INTERVAL,
        )
        self.station: str = entry.data["code_station"]
        self._client = client
        self._daily: dict[date, float] = {}
        self._reference_read_on: date | None = None

    async def _async_update_data(self) -> FlowLevel:
        today = datetime.now(UTC).date()
        full = self._reference_read_on is None or today - self._reference_read_on >= REFERENCE_REFRESH
        start = reference_start(today) if full else today - RECENT_DAYS
        try:
            daily = await self._client.daily_flows(self.station, start, today)
        except (ApiError, ValueError) as err:
            delay = float(RETRY_SECONDS)
            if isinstance(err, RateLimited):
                delay = max(delay, err.retry_after or 0)
            raise UpdateFailed("Daily discharges temporarily unavailable", retry_after=delay) from err
        if full:
            self._daily = dict(daily)
            self._reference_read_on = today
        else:
            # A withdrawn recent value must not survive in the cache.
            self._daily = {day: value for day, value in self._daily.items() if day < start} | daily
        return flow_level(self._daily, today)
