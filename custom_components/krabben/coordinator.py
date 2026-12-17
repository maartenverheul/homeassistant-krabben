"""Runs the frost model on the Weeronline forecast and sends the daily notification."""

from __future__ import annotations

from datetime import datetime, time
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import (
    CONF_DEPART,
    CONF_NOTIFY_EARLIEST,
    CONF_NOTIFY_LATEST,
    CONF_NOTIFY_SERVICE,
    CONF_PARK_FROM,
    CONF_SITE,
    CONF_THRESHOLD,
    CONF_WEERONLINE_ENTRY,
    DOMAIN,
    NOTIFY_TITLE,
    WEERONLINE_DOMAIN,
)
from .model import analyse

_LOGGER = logging.getLogger(__name__)

type KrabbenConfigEntry = ConfigEntry[KrabbenCoordinator]


def in_window(now: time, earliest: time, latest: time) -> bool:
    """Whether `now` lies in [earliest, latest), also when the window crosses midnight."""
    if earliest <= latest:
        return earliest <= now < latest
    return now >= earliest or now < latest


def weeronline_entry(hass: HomeAssistant, entry: KrabbenConfigEntry) -> ConfigEntry:
    """The loaded Weeronline entry whose forecast this entry uses."""
    source = hass.config_entries.async_get_entry(entry.options[CONF_WEERONLINE_ENTRY])
    if source is None or source.domain != WEERONLINE_DOMAIN:
        raise ConfigEntryError("The Weeronline location this entry uses was removed")
    if source.state is not ConfigEntryState.LOADED:
        raise ConfigEntryNotReady(f"Weeronline location {source.title} is not loaded yet")
    return source


class KrabbenCoordinator(DataUpdateCoordinator[dict]):
    """Re-runs the model when Weeronline has a new forecast; one notification per day."""

    config_entry: KrabbenConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: KrabbenConfigEntry, forecast: DataUpdateCoordinator[dict[str, Any]]
    ) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN)
        opts = entry.options
        self.forecast = forecast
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
        forecast = self.forecast.data
        if forecast is None:
            raise UpdateFailed("Weeronline has no forecast yet")

        now = dt_util.now()
        result = analyse(forecast, now, self.site, self.park_from, self.depart, self.threshold)
        result["updated"] = now.isoformat()
        result["latitude"], result["longitude"] = forecast.get("latitude"), forecast.get("longitude")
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
