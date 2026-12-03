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
