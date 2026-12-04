"""Exercise the external statistics contract on an isolated HA Recorder."""
from datetime import datetime, timedelta, timezone

import pytest
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    async_import_statistics,
    statistics_during_period,
)
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util.unit_conversion import DistanceConverter
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_recorder_block_till_done,
)

EXTERNAL_ID = "hydrofrance:bss001hmap_groundwater_depth"
NATIVE_ID = "sensor.test_groundwater_depth"
START = datetime(2025, 11, 25, 2, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations():
    """Leave the integration loader disabled so Recorder can initialize before hass."""


def metadata(statistic_id, source):
    return {
        "statistic_id": statistic_id,
        "source": source,
        "name": None,
        "unit_class": DistanceConverter.UNIT_CLASS,
        "unit_of_measurement": "m",
        "mean_type": StatisticMeanType.ARITHMETIC,
        "has_sum": False,
    }


def sample(start, value):
    return {"start": start, "mean": value, "min": value, "max": value}


@pytest.mark.asyncio
async def test_external_statistics_replay_and_isolation(recorder_mock, hass):
    """External imports replace the same hour and leave native rows intact."""
    native = metadata(NATIVE_ID, "recorder")
    external = metadata(EXTERNAL_ID, "hydrofrance")
    async_import_statistics(hass, native, [sample(START, 12.5)])
    async_add_external_statistics(hass, external, [sample(START, 3.2)])
    await async_recorder_block_till_done(hass)
    async_add_external_statistics(hass, external, [sample(START, 3.2)])
    await async_recorder_block_till_done(hass)
    async_add_external_statistics(
        hass, external, [sample(START, 3.21), sample(START + timedelta(hours=2), 3.19)]
    )
    await async_recorder_block_till_done(hass)

    result = await recorder_mock.async_add_executor_job(
        statistics_during_period,
        hass,
        START,
        START + timedelta(hours=3),
        {EXTERNAL_ID, NATIVE_ID},
        "hour",
        None,
        {"mean"},
    )

    assert [row["start"] for row in result[EXTERNAL_ID]] == [
        START.timestamp(),
        (START + timedelta(hours=2)).timestamp(),
    ]
    assert [row["mean"] for row in result[EXTERNAL_ID]] == [3.21, 3.19]
    assert [row["mean"] for row in result[NATIVE_ID]] == [12.5]


@pytest.mark.asyncio
async def test_external_statistics_reject_off_hour_timestamp(recorder_mock, hass):
    """The importer must assign samples to whole UTC-hour buckets."""
    with pytest.raises(HomeAssistantError, match="top of the hour"):
        async_add_external_statistics(
            hass,
            metadata(EXTERNAL_ID, "hydrofrance"),
            [sample(START + timedelta(minutes=5), 3.2)],
        )


@pytest.mark.asyncio
async def test_history_job_resumes_with_real_recorder_and_store(recorder_mock, hass):
    """Cancel after one persisted batch, recreate the job, and resume without duplicates."""
    import asyncio
    from unittest.mock import AsyncMock

    from custom_components.hydrofrance.api.piezometry import HistoricalObservation
    from custom_components.hydrofrance.historical_import import ImportRange
    from custom_components.hydrofrance.history_ha import HistoryCheckpoints, HistoryJobs
    from custom_components.hydrofrance.models import GroundwaterObservation

    station = "BSS001HMAP"
    request = ImportRange(station, START.date(), START.date() + timedelta(days=8))
    second_start = request.start + timedelta(days=7)
    waiting = asyncio.Event()
    release = asyncio.Event()

    async def observations(station_id, start, end):
        assert station_id == station
        if start == second_start:
            waiting.set()
            await release.wait()
        measured_at = START + (start - request.start)
        return [HistoricalObservation(
            GroundwaterObservation(station, "TEST", measured_at, measured_at, 3.2, 29.0),
            start, "Correcte", "Donnée contrôlée niveau 1",
        )]

    client = AsyncMock()
    client.historical_window.side_effect = observations
    async_import_statistics(hass, metadata(NATIVE_ID, "recorder"), [sample(START, 12.5)])
    await async_recorder_block_till_done(hass)
    jobs = HistoryJobs(hass, client)
    task = hass.async_create_task(jobs.run(request))
    async with asyncio.timeout(10):
        await waiting.wait()
    assert jobs.status(station) == {
        "active": True,
        "start": request.start.isoformat(),
        "end": request.end.isoformat(),
        "next_date": second_start.isoformat(),
        "completed_days": 7,
        "total_days": 8,
    }
    await jobs.cancel(station)
    with pytest.raises(HomeAssistantError) as error:
        await task
    assert error.value.translation_key == "history_cancelled"
    assert jobs.status(station) == {"active": False}
    assert await HistoryCheckpoints(hass).load(request) == second_start

    client.historical_window.reset_mock()
    release.set()
    restarted = HistoryJobs(hass, client)
    await restarted.run(request)
    await restarted.run(request)
    client.historical_window.assert_awaited_once_with(station, second_start, request.end)
    assert await HistoryCheckpoints(hass).load(request) == request.end

    elevation_id = "hydrofrance:bss001hmap_groundwater_elevation"
    result = await recorder_mock.async_add_executor_job(
        statistics_during_period, hass, START, START + timedelta(days=8),
        {EXTERNAL_ID, elevation_id, NATIVE_ID}, "hour", None, {"mean", "min", "max"},
    )
    for series, value in ((EXTERNAL_ID, 3.2), (elevation_id, 29.0)):
        assert [row["start"] for row in result[series]] == [
            START.timestamp(), (START + timedelta(days=7)).timestamp(),
        ]
        for row in result[series]:
            assert [row[key] for key in ("mean", "min", "max")] == [value] * 3
    assert [row["mean"] for row in result[NATIVE_ID]] == [12.5]


@pytest.mark.asyncio
async def test_read_ades_depth_trends_after_import(recorder_mock, hass):
    """Read hourly import aggregates from Recorder, ignoring the newer native sample."""
    from unittest.mock import AsyncMock, patch

    from custom_components.hydrofrance.api.piezometry import HistoricalObservation
    from custom_components.hydrofrance.historical_import import ImportRange
    from custom_components.hydrofrance.history_ha import HistoryCheckpoints, HistoryJobs
    from custom_components.hydrofrance.models import GroundwaterObservation
    from custom_components.hydrofrance.trend_ha import read_depth_trends

    station = "BSS001HMAP"
    oldest = START - timedelta(days=30)
    week = START - timedelta(days=7, hours=3)
    day = START - timedelta(hours=26)
    readings = [
        (oldest, 9.0),
        (week, 8.0),
        (day, 6.0),
        (START, 4.0),
        (START + timedelta(minutes=30), 6.0),
    ]

    async def observations(station_id, start, end):
        assert station_id == station
        return [
            HistoricalObservation(
                GroundwaterObservation(station, "TEST", instant, instant, depth, None),
                instant.date(),
                "Correcte",
                "Donnée contrôlée niveau 2",
            )
            for instant, depth in readings
            if start <= instant.date() < end
        ]

    client = AsyncMock()
    client.historical_window.side_effect = observations
    native = metadata(NATIVE_ID, "recorder")
    async_import_statistics(hass, native, [sample(START + timedelta(days=1), 99.0)])
    await async_recorder_block_till_done(hass)
    request = ImportRange(station, oldest.date(), START.date() + timedelta(days=1))
    def simulate_pending_commit(*args):
        if readback.call_count == 1:
            return {}
        return statistics_during_period(*args)

    with patch(
        "homeassistant.components.recorder.statistics.statistics_during_period",
        side_effect=simulate_pending_commit,
    ) as readback:
        await HistoryJobs(hass, client).run(request)
    assert readback.call_args_list[0] == readback.call_args_list[1]
    assert await HistoryCheckpoints(hass).load(request) == request.end

    trends = await read_depth_trends(hass, station)
    for window, previous, rise, count in (
        (timedelta(days=1), day, 1.0, 2),
        (timedelta(days=7), week, 3.0, 3),
        (timedelta(days=30), oldest, 4.0, 4),
    ):
        result = trends[window]
        assert (result.previous_at, result.latest_at) == (previous, START)
        assert (result.rise_m, result.sample_count) == (rise, count)
    assert await read_depth_trends(hass, "BSS003FVEA") == {}
