"""Periodic freshness re-evaluation shared by station coordinators (#199)."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

FRESHNESS_CHECK = timedelta(minutes=5)


def track_freshness(hass: HomeAssistant, entry: ConfigEntry,
                    coordinator: DataUpdateCoordinator[Any]) -> None:
    """Re-render entity states periodically, cancelled when the entry unloads.

    Home Assistant stops notifying entities after repeated update failures:
    re-evaluating freshness lets a long outage still turn cached data stale.
    """

    @callback
    def recheck(_now: datetime) -> None:
        # Runs in the event loop; only re-renders states from cached data.
        coordinator.async_update_listeners()

    entry.async_on_unload(async_track_time_interval(hass, recheck, FRESHNESS_CHECK))
