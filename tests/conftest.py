"""Shared fixtures for the Krabben tests."""

from __future__ import annotations

from datetime import datetime, timedelta
from unittest.mock import patch

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

pytest_plugins = "pytest_homeassistant_custom_component"

NOW = "2026-12-10T15:00:00+00:00"  # 16:00 in Amsterdam

OPTIONS = {
    "api_key": "test-key",
    "location_source": "custom",
    "latitude": 52.09,
    "longitude": 5.12,
    "site": "open",
    "park_from": "18:00:00",
    "depart": "08:00:00",
    "notify_service": "notify.phone",
    "notify_earliest": "15:00:00",
    "notify_latest": "22:00:00",
    "threshold": 30,
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    yield


@pytest.fixture(autouse=True)
async def amsterdam(hass: HomeAssistant, freezer):
    freezer.move_to(NOW)
    await hass.config.async_update(time_zone="Europe/Amsterdam")


def forecast(t2m: float, td: float, wind: float, cloud: float, precip: float = 0.0) -> dict:
    """A 48-hour forecast with the same weather every hour, from the current hour on."""
    start = dt_util.utcnow().replace(minute=0, second=0, microsecond=0)
    return {
        "timezone": "Europe/Amsterdam",
        "hourly": [
            {
                "time": int((start + timedelta(hours=i)).timestamp()),
                "temperature": t2m,
                "dewPoint": td,
                "humidity": 0.93,
                "windSpeed": wind,
                "windBearing": 90,
                "cloudCover": cloud,
                "precipIntensity": precip,
                "precipType": "rain",
                "visibility": 20000,
                "globalRadiation": 0,
            }
            for i in range(48)
        ],
    }


FROSTY = forecast(2, 1, 1, 0)  # clear, calm: radiative frost on an open spot
MILD = forecast(8, 6, 6, 1)  # cloudy, windy: nothing


@pytest.fixture
def mock_fetch():
    """Patch the API call used by the coordinator."""
    with patch("custom_components.krabben.coordinator.fetch_forecast") as mock:
        mock.return_value = FROSTY
        yield mock


def local(iso: str) -> datetime:
    return dt_util.parse_datetime(iso)
