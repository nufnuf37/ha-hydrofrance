"""Check genuine Recorder data across isolated HA processes and versions."""
from datetime import datetime, timedelta, timezone
import os

import pytest
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import (
    async_add_external_statistics,
    async_import_statistics,
    statistics_during_period,
)
from homeassistant.util.unit_conversion import DistanceConverter

START = datetime(2025, 11, 25, 2, tzinfo=timezone.utc)
NATIVE_ID = "sensor.test_groundwater_depth"
EXTERNAL_ID = "hydrofrance:bss001hmap_groundwater_depth"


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


def point(hour, value):
    return {"start": START + timedelta(hours=hour), "mean": value, "min": value, "max": value}


@pytest.mark.asyncio
async def test_recorder_upgrade_phase(recorder_mock, hass):
    stage = os.environ["HYDROFRANCE_RECORDER_STAGE"]
    assert stage in {"seed", "upgrade", "rollback"}

    async def read():
        await recorder_mock.async_block_till_done()
        return await recorder_mock.async_add_executor_job(
            statistics_during_period, hass, START, START + timedelta(hours=2),
            {NATIVE_ID, EXTERNAL_ID}, "hour", None, {"mean"},
        )

    if stage == "seed":
        async_import_statistics(hass, metadata(NATIVE_ID, "recorder"), [point(0, 12.5)])
        async_add_external_statistics(hass, metadata(EXTERNAL_ID, "hydrofrance"), [point(0, 3.2)])
        await hass.async_block_till_done()

    # Allow the Recorder worker to finish its commit before testing the readback.
    await hass.async_add_executor_job(recorder_mock.block_till_done)
    result = await read()
    assert [row["mean"] for row in result[NATIVE_ID]] == [12.5]
    assert [row["mean"] for row in result[EXTERNAL_ID]] == [3.2]

    if stage == "upgrade":
        async_add_external_statistics(hass, metadata(EXTERNAL_ID, "hydrofrance"), [point(1, 3.3)])
        await hass.async_add_executor_job(recorder_mock.block_till_done)
        result = await read()
        assert [row["mean"] for row in result[NATIVE_ID]] == [12.5]
        assert [row["mean"] for row in result[EXTERNAL_ID]] == [3.2, 3.3]
