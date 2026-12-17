"""Krabben: windscreen frost forecast for the coming night."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_change

from .coordinator import KrabbenConfigEntry, KrabbenCoordinator, weeronline_entry

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: KrabbenConfigEntry) -> bool:
    source = weeronline_entry(hass, entry)
    coordinator = KrabbenCoordinator(hass, entry, source.runtime_data.forecast)
    await coordinator.async_load_state()
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    # Re-run the model on every Weeronline forecast refresh: no API calls of our own.
    @callback
    def _forecast_updated() -> None:
        hass.async_create_task(coordinator.async_request_refresh())

    entry.async_on_unload(coordinator.forecast.async_add_listener(_forecast_updated))

    # A reloaded Weeronline entry has a new forecast coordinator: reload to follow it.
    @callback
    def _source_unloaded() -> None:
        if entry.state is ConfigEntryState.LOADED and entry.runtime_data is coordinator:
            hass.config_entries.async_schedule_reload(entry.entry_id)

    source.async_on_unload(_source_unloaded)

    # Check right when the notification window opens, not only on the next forecast.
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
