"""Fetches the forecast, runs the frost model and sends the daily notification."""

from __future__ import annotations

from datetime import datetime, time
import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ApiError, InvalidAuth, fetch_forecast
from .const import (
    CONF_API_KEY,
    CONF_DEPART,
    CONF_NOTIFY_EARLIEST,
    CONF_NOTIFY_LATEST,
    CONF_NOTIFY_SERVICE,
    CONF_PARK_FROM,
    CONF_SITE,
    CONF_THRESHOLD,
    DOMAIN,
    NOTIFY_TITLE,
    UPDATE_INTERVAL,
)
from .location import resolve_location
from .model import analyse

_LOGGER = logging.getLogger(__name__)

type KrabbenConfigEntry = ConfigEntry[KrabbenCoordinator]


def in_window(now: time, earliest: time, latest: time) -> bool:
    """Whether `now` lies in [earliest, latest), also when the window crosses midnight."""
    if earliest <= latest:
        return earliest <= now < latest
    return now >= earliest or now < latest


class KrabbenCoordinator(DataUpdateCoordinator[dict]):
    """Hourly refresh inside the notification window, one notification per day."""

    config_entry: KrabbenConfigEntry

    def __init__(self, hass: HomeAssistant, entry: KrabbenConfigEntry) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=UPDATE_INTERVAL)
        opts = entry.options
        self.api_key: str = opts[CONF_API_KEY]
        self.site: str = opts[CONF_SITE]
        self.park_from = dt_util.parse_time(opts[CONF_PARK_FROM])
        self.depart = dt_util.parse_time(opts[CONF_DEPART])
        self.notify_earliest = dt_util.parse_time(opts[CONF_NOTIFY_EARLIEST])
        self.notify_latest = dt_util.parse_time(opts[CONF_NOTIFY_LATEST])
        self.notify_service: str | None = opts.get(CONF_NOTIFY_SERVICE) or None
        self.threshold: float = opts[CONF_THRESHOLD] / 100
        self._store: Store[dict] = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
        self.last_notified: str | None = None

    async def async_load_state(self) -> None:
        stored = await self._store.async_load() or {}
        self.last_notified = stored.get("last_notified")

    async def _async_update_data(self) -> dict:
        now = dt_util.now()
        # Outside the window, keep the last result to save API credits (first run always fetches).
        if self.data is not None and not in_window(now.time(), self.notify_earliest, self.notify_latest):
            return self.data

        location = resolve_location(self.hass, self.config_entry.options)
        if location is None:
            raise UpdateFailed("The location entity has no coordinates right now")
        latitude, longitude = location

        session = async_get_clientsession(self.hass)
        try:
            forecast = await fetch_forecast(session, latitude, longitude, self.api_key)
        except InvalidAuth as err:
            raise ConfigEntryAuthFailed("Infoplaza Platform API key rejected") from err
        except ApiError as err:
            raise UpdateFailed(f"Forecast unavailable: {err}") from err

        result = analyse(forecast, now, self.site, self.park_from, self.depart, self.threshold)
        result["updated"] = now.isoformat()
        result["latitude"], result["longitude"] = latitude, longitude
        await self._maybe_notify(now, result)
        result["last_notified"] = self.last_notified
        return result

    async def _maybe_notify(self, now: datetime, result: dict) -> None:
        today = now.date().isoformat()
        if (
            not result["protect"]
            or not self.notify_service
            or not in_window(now.time(), self.notify_earliest, self.notify_latest)
            or (self.last_notified or "")[:10] == today
        ):
            return
        domain, _, service = self.notify_service.partition(".")
        try:
            await self.hass.services.async_call(
                domain, service, {"title": NOTIFY_TITLE, "message": result["summary"]}, blocking=True
            )
        except Exception:  # a broken notify target must not break the forecast
            _LOGGER.exception("Sending the Krabben notification via %s failed", self.notify_service)
            return
        self.last_notified = now.isoformat()
        await self._store.async_save({"last_notified": self.last_notified})
