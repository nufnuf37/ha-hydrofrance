"""Rainfall totals read from a real, isolated Recorder (#62, #64)."""
from datetime import UTC, datetime, timedelta

import pytest
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_recorder_block_till_done,
)

from custom_components.hydrofrance.rainfall import hourly_totals
from custom_components.hydrofrance.rainfall_ha import _read_hours

SENSOR = "sensor.rain_gauge"


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations():
    """Leave the integration loader disabled so Recorder can initialize before hass."""


async def imported(hass, recorder, unit, unit_class, rows, *, has_sum):
    async_import_statistics(hass, {
        "statistic_id": SENSOR, "source": "recorder", "name": None, "unit_of_measurement": unit,
        "unit_class": unit_class, "has_sum": has_sum,
        "mean_type": StatisticMeanType.NONE if has_sum else StatisticMeanType.ARITHMETIC,
    }, rows)
    await async_recorder_block_till_done(hass)
    now = datetime.now(UTC)
    hours = await recorder.async_add_executor_job(_read_hours, hass, SENSOR, now)
    return hourly_totals(hours, now)


def starts(count):
    end = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    return [end - timedelta(hours=count - n) for n in range(count)]


async def test_counter_with_a_reset(recorder_mock, hass):
    # The gauge restarts from zero half-way: the Recorder sum keeps growing.
    rows = [{"start": start, "state": float(n % 13), "sum": 0.5 * n} for n, start in enumerate(starts(26))]
    totals = await imported(hass, recorder_mock, "mm", "distance", rows, has_sum=True)
    assert totals["rainfall_24h"].total_mm == 12.0
    assert totals["rainfall_24h"].coverage == 1.0
    assert totals["rainfall_7d"].total_mm is None
    assert totals["rainfall_7d"].reason == "insufficient_coverage"


async def test_counter_in_inches(recorder_mock, hass):
    rows = [{"start": start, "state": 0.0, "sum": 0.1 * n} for n, start in enumerate(starts(26))]
    totals = await imported(hass, recorder_mock, "in", "distance", rows, has_sum=True)
    assert totals["rainfall_24h"].total_mm == 61.0


async def test_negative_change_is_a_gap_not_rain(recorder_mock, hass):
    values = [float(n) for n in range(26)]
    values[20:] = [value - 10 for value in values[20:]]
    rows = [{"start": start, "state": 0.0, "sum": value} for start, value in zip(starts(26), values, strict=True)]
    totals = await imported(hass, recorder_mock, "mm", "distance", rows, has_sum=True)
    assert totals["rainfall_24h"].total_mm == 23.0
    assert totals["rainfall_24h"].coverage < 1


async def test_intensity(recorder_mock, hass):
    rows = [{"start": start, "mean": 0.25, "min": 0.0, "max": 3.0} for start in starts(24)]
    totals = await imported(hass, recorder_mock, "mm/h", "speed", rows, has_sum=False)
    assert totals["rainfall_24h"].total_mm == 6.0


async def test_other_units_are_ignored(recorder_mock, hass):
    rows = [{"start": start, "mean": 5.0, "min": 5.0, "max": 5.0} for start in starts(24)]
    totals = await imported(hass, recorder_mock, "mm", "distance", rows, has_sum=False)
    assert totals["rainfall_24h"].reason == "no_data"


async def test_sensor_without_statistics(recorder_mock, hass):
    assert await recorder_mock.async_add_executor_job(_read_hours, hass, SENSOR, datetime.now(UTC)) == {}
