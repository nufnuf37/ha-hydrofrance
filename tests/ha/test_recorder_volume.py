"""Measure a multi-year synthetic ADES import with an isolated HA Recorder."""
import asyncio
from datetime import date, datetime, time, timedelta, timezone
from time import perf_counter
import tracemalloc

import pytest
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_import_statistics,
    statistics_during_period,
)
from homeassistant.util.unit_conversion import DistanceConverter
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_recorder_block_till_done,
)

from custom_components.hydrofrance.api.piezometry import HistoricalObservation
from custom_components.hydrofrance.historical_import import ImportRange
from custom_components.hydrofrance.history_ha import HistoryCheckpoints, HistoryJobs
from custom_components.hydrofrance.models import GroundwaterObservation

STATION = "BSS000TEST"
BEGIN = date(2023, 1, 1)
BOUNDARY = date(2024, 1, 1)
END = date(2025, 1, 1)
NATIVE_ID = "sensor.test_groundwater_depth"
DEPTH_ID = "hydrofrance:bss000test_groundwater_depth"
ELEVATION_ID = "hydrofrance:bss000test_groundwater_elevation"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations():
    """Let the Recorder fixture initialize before hass as in the contract tests."""


class SyntheticChronicle:
    def __init__(self):
        self.batch_count = 0

    async def historical_window(self, station, start, end):
        assert station == STATION
        assert 1 <= (end - start).days <= 7
        self.batch_count += 1
        await asyncio.sleep(0)
        first = datetime.combine(start, time.min, timezone.utc)
        result = []
        for index in range((end - start).days * 48):
            instant = first + timedelta(minutes=index * 30)
            depth = 3.0 + 2.0 * (index % 2)
            result.append(HistoricalObservation(
                GroundwaterObservation(station, "TEST", instant, instant, depth, 30.0 - depth),
                instant.date(),
                "Correcte",
                "Donnée contrôlée niveau 2",
            ))
        return result


@pytest.mark.asyncio
async def test_two_years_with_real_recorder(recorder_mock, hass, capsys):
    """Measure writes and confirmed checkpoints, then verify every recorded hour."""
    start = datetime.combine(BEGIN, time.min, timezone.utc)
    end = datetime.combine(END, time.min, timezone.utc)
    async_import_statistics(hass, {
        "statistic_id": NATIVE_ID,
        "source": "recorder",
        "name": None,
        "unit_class": DistanceConverter.UNIT_CLASS,
        "unit_of_measurement": "m",
        "mean_type": StatisticMeanType.ARITHMETIC,
        "has_sum": False,
    }, [{"start": start, "mean": 12.5, "min": 12.5, "max": 12.5}])
    await async_recorder_block_till_done(hass)

    event_loop = asyncio.get_running_loop()
    tick_seconds = 0.01
    ticks = 0
    worst_delay = 0.0

    async def heartbeat():
        nonlocal ticks, worst_delay
        while True:
            deadline = event_loop.time() + tick_seconds
            await asyncio.sleep(tick_seconds)
            worst_delay = max(worst_delay, event_loop.time() - deadline)
            ticks += 1

    source = SyntheticChronicle()
    first = ImportRange(STATION, BEGIN, BOUNDARY)
    second = ImportRange(STATION, BOUNDARY, END)
    monitor = asyncio.create_task(heartbeat())
    tracing_started = not tracemalloc.is_tracing()
    if tracing_started:
        tracemalloc.start(1)
    baseline, prior_peak = tracemalloc.get_traced_memory()
    before = tracemalloc.take_snapshot()
    began = perf_counter()
    try:
        # A new job manager reads the same versioned HA storage on the second request.
        await HistoryJobs(hass, source).run(first)
        await HistoryJobs(hass, source).run(second)
        elapsed = perf_counter() - began
        live_bytes, traced_peak = tracemalloc.get_traced_memory()
        retained = tracemalloc.take_snapshot().compare_to(before, "filename")
        peak_bytes = traced_peak - baseline if traced_peak > prior_peak else 0
    finally:
        if tracing_started:
            tracemalloc.stop()
        monitor.cancel()
        await asyncio.gather(monitor, return_exceptions=True)

    # The monitor must run during import, independently of timing on the runner.
    assert ticks > 0
    assert source.batch_count == 106
    assert await HistoryCheckpoints(hass).load(first) == BOUNDARY
    assert await HistoryCheckpoints(hass).load(second) == END
    result = await recorder_mock.async_add_executor_job(
        statistics_during_period, hass, start, end, {DEPTH_ID, ELEVATION_ID, NATIVE_ID},
        "hour", None, {"min", "mean", "max"},
    )
    hours = (END - BEGIN).days * 24
    for series, values in ((DEPTH_ID, (3, 4, 5)), (ELEVATION_ID, (25, 26, 27))):
        assert len(result[series]) == hours
        for index, row in enumerate(result[series]):
            assert row["start"] == (start + timedelta(hours=index)).timestamp()
            assert (row["min"], row["mean"], row["max"]) == values
    assert len(result[NATIVE_ID]) == 1
    assert result[NATIVE_ID][0]["mean"] == 12.5

    with capsys.disabled():
        print(
            f"ADES_RECORDER_VOLUME elapsed_s={elapsed:.3f} "
            f"hourly_rows={hours * 2} rows_per_s={hours * 2 / elapsed:.1f} "
            f"python_peak_delta_mib={peak_bytes / 2**20:.3f} "
            f"python_live_delta_mib={(live_bytes - baseline) / 2**20:.3f} "
            f"event_loop_max_extra_delay_ms={worst_delay * 1000:.1f} ticks={ticks}"
        )
        for entry in retained[:8]:
            if entry.size_diff > 0:
                print(f"ADES_RECORDER_RETAINED {entry.traceback[0].filename} {entry.size_diff / 2**20:.3f} MiB")
