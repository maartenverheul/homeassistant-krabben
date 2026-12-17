"""Shared fixtures for the Krabben tests."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace
import logging

import pytest

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry, MockModule, mock_integration

pytest_plugins = "pytest_homeassistant_custom_component"

NOW = "2026-12-10T15:00:00+00:00"  # 16:00 in Amsterdam
WEERONLINE_ENTRY_ID = "weeronline_home"

OPTIONS = {
    "weeronline_entry": WEERONLINE_ENTRY_ID,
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
        "latitude": 52.09,
        "longitude": 5.12,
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


class FakeWeeronline:
    """A stand-in for the Weeronline integration: one entry with a forecast coordinator."""

    def __init__(self, hass: HomeAssistant) -> None:
        self.hass = hass
        self.forecast_data: dict = FROSTY
        self.entry = MockConfigEntry(domain="weeronline", title="Home", entry_id=WEERONLINE_ENTRY_ID, data={})
        self.forecast: DataUpdateCoordinator | None = None

        async def async_setup_entry(hass: HomeAssistant, entry) -> bool:
            self.forecast = DataUpdateCoordinator(
                hass,
                logging.getLogger(__name__),
                config_entry=entry,
                name="weeronline forecast",
                update_method=self._fetch,
            )
            await self.forecast.async_refresh()
            entry.runtime_data = SimpleNamespace(forecast=self.forecast)
            return True

        mock_integration(
            hass,
            MockModule(
                "weeronline",
                async_setup_entry=async_setup_entry,
                async_unload_entry=lambda hass, entry: _true(),
            ),
        )

    async def _fetch(self) -> dict:
        return self.forecast_data

    async def async_setup(self) -> None:
        self.entry.add_to_hass(self.hass)
        assert await self.hass.config_entries.async_setup(self.entry.entry_id)
        await self.hass.async_block_till_done()

    async def async_publish(self, data: dict) -> None:
        """Weeronline fetched a new forecast."""
        self.forecast_data = data
        await self.forecast.async_refresh()
        await self.hass.async_block_till_done()


async def _true() -> bool:
    return True


@pytest.fixture
async def weeronline(hass: HomeAssistant) -> FakeWeeronline:
    fake = FakeWeeronline(hass)
    await fake.async_setup()
    return fake


def local(iso: str) -> datetime:
    return dt_util.parse_datetime(iso)
