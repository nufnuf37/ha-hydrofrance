"""HistoryJobs bookkeeping when an import ends before the event loop turns (#215)."""
import asyncio
from datetime import date, timedelta
from unittest.mock import AsyncMock

import pytest
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.hydrofrance.historical_import import ImportRange
from custom_components.hydrofrance.history_ha import HistoryJobs

STATION = "BSS001HMAP"
REQUEST = ImportRange(STATION, date(2025, 11, 25), date(2025, 11, 25) + timedelta(days=8))


def jobs_with(hass, importer):
    jobs = HistoryJobs(hass, AsyncMock())
    jobs._importer.run = importer
    return jobs


@pytest.mark.asyncio
async def test_import_finished_without_suspension_frees_the_station(hass):
    """An eager task done inside start() must not leave the station reserved."""
    calls = []

    async def finished_at_once(request, *, on_checkpoint):
        calls.append(request)
        on_checkpoint(request.end)

    jobs = jobs_with(hass, finished_at_once)
    await jobs.run(REQUEST)
    assert jobs.status(STATION) == {"active": False}
    assert jobs.active_task(STATION) is None
    await jobs.run(REQUEST)
    assert len(calls) == 2
    result = jobs.last_result(STATION)
    assert (result.outcome, result.next_date) == ("completed", REQUEST.end)


@pytest.mark.asyncio
async def test_import_failed_without_suspension_frees_the_station(hass):
    """An eager failure is recorded as failed and does not block the next import."""
    async def failed_at_once(request, *, on_checkpoint):
        raise ValueError("synthetic")

    jobs = jobs_with(hass, failed_at_once)
    for _ in range(2):
        with pytest.raises(HomeAssistantError) as error:
            await jobs.run(REQUEST)
        assert error.value.translation_key == "history_failed"
        assert jobs.status(STATION) == {"active": False}
    assert jobs.last_result(STATION).outcome == "failed"


@pytest.mark.asyncio
async def test_import_in_progress_still_reports_busy(hass):
    """A suspended import keeps the station reserved until it really ends."""
    release = asyncio.Event()

    async def waiting(request, *, on_checkpoint):
        await release.wait()

    jobs = jobs_with(hass, waiting)
    task = jobs.start(REQUEST)
    assert jobs.status(STATION)["active"] is True
    with pytest.raises(ServiceValidationError) as error:
        jobs.start(REQUEST)
    assert error.value.translation_key == "history_busy"
    release.set()
    await task
    await hass.async_block_till_done()
    assert jobs.status(STATION) == {"active": False}
    assert jobs.last_result(STATION).outcome == "completed"
