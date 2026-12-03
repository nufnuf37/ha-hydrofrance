"""Native Home Assistant coordinator for a piezometric station."""
from __future__ import annotations

import asyncio
from datetime import timedelta
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api.http import ApiError
from .api.piezometry import PiezometryClient, StationReference
from .polling import PollResult, SharedPolling

_LOGGER = logging.getLogger(__name__)


class PiezometryCoordinator(DataUpdateCoordinator[PollResult]):
    """Refresh entity state from a shared, rate-limited collector."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, polling: SharedPolling):
        super().__init__(
            hass, _LOGGER, config_entry=entry,
            name="HydroFrance piezometry",
            update_interval=timedelta(minutes=5),
        )
        self.station = entry.data["bss_id"]
        self.station_code = entry.data["code_bss"]
        self.aquifer_codes = tuple(entry.data.get("aquifer_codes", []))
        self.polling = polling
        self.station_metadata: StationReference | None = None

    async def async_load_station_metadata(self, client: PiezometryClient) -> None:
        """Load optional reference data once, independently of measurement health."""
        try:
            async with asyncio.timeout(5):
                self.station_metadata = await client.station_by_id(self.station)
        except (ApiError, TimeoutError):
            _LOGGER.debug("Station reference metadata is temporarily unavailable")

    async def _async_update_data(self) -> PollResult:
        result = await self.polling.get(self.station)
        if result.status not in ("ok", "empty"):
            raise UpdateFailed("Groundwater data source temporarily unavailable")
        return result
