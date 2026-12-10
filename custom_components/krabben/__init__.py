"""Krabben: windscreen frost forecast for the coming night."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change

from .coordinator import KrabbenConfigEntry, KrabbenCoordinator

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: KrabbenConfigEntry) -> bool:
    coordinator = KrabbenCoordinator(hass, entry)
    await coordinator.async_load_state()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    # Fresh forecast as soon as the notification window opens, not only on the hourly tick.
    @callback
    def _window_opens(_now) -> None:
        hass.async_create_task(coordinator.async_request_refresh())

    start = coordinator.notify_earliest
    entry.async_on_unload(
        async_track_time_change(hass, _window_opens, hour=start.hour, minute=start.minute, second=0)
    )
    entry.async_on_unload(entry.add_update_listener(_async_reload))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KrabbenConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def _async_reload(hass: HomeAssistant, entry: KrabbenConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)
