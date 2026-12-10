"""Entities, refresh window and the once-a-day notification."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.krabben.const import DOMAIN, NOTIFY_TITLE

from .conftest import MILD, OPTIONS


async def _setup(hass: HomeAssistant, **options) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="Krabben", data={}, options={**OPTIONS, **options})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _entity(hass: HomeAssistant, entry: MockConfigEntry, key: str) -> str:
    from homeassistant.helpers import entity_registry as er

    platform = "binary_sensor" if key == "protect" else "sensor"
    entity_id = er.async_get(hass).async_get_entity_id(platform, DOMAIN, f"{entry.entry_id}_{key}")
    assert entity_id
    return entity_id


async def test_frosty_night_entities_and_notification(hass: HomeAssistant, mock_fetch) -> None:
    calls = async_mock_service(hass, "notify", "phone")
    entry = await _setup(hass)

    assert hass.states.get(_entity(hass, entry, "protect")).state == "on"
    frost = hass.states.get(_entity(hass, entry, "frost"))
    assert frost.state in ("lichte_rijp", "stevige_rijp", "dik_ijs")
    assert "Put the screen on the car" in frost.attributes["summary"]
    assert float(hass.states.get(_entity(hass, entry, "glass_min")).state) < 0
    assert int(hass.states.get(_entity(hass, entry, "probability")).state) >= 30

    assert len(calls) == 1
    assert calls[0].data["title"] == NOTIFY_TITLE
    assert calls[0].data["message"] == frost.attributes["summary"]


async def test_only_one_notification_per_day(hass: HomeAssistant, mock_fetch, freezer) -> None:
    calls = async_mock_service(hass, "notify", "phone")
    entry = await _setup(hass)
    assert len(calls) == 1

    # Hourly refreshes later the same evening: no new message.
    for _ in range(3):
        freezer.tick(timedelta(hours=1))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert mock_fetch.call_count == 4
    assert len(calls) == 1

    # Next afternoon, inside the window again: a new message.
    freezer.tick(timedelta(hours=21))  # 19:00 + 21h = 16:00 next day
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == 2
    assert hass.states.get(_entity(hass, entry, "frost")).attributes["last_notified"].startswith("2026-12-11")


async def test_notified_state_survives_reload(hass: HomeAssistant, mock_fetch) -> None:
    calls = async_mock_service(hass, "notify", "phone")
    entry = await _setup(hass)
    assert len(calls) == 1

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(calls) == 1


async def test_mild_night_no_notification(hass: HomeAssistant, mock_fetch) -> None:
    mock_fetch.return_value = MILD
    calls = async_mock_service(hass, "notify", "phone")
    entry = await _setup(hass)

    assert hass.states.get(_entity(hass, entry, "protect")).state == "off"
    assert hass.states.get(_entity(hass, entry, "frost")).state == "geen"
    assert calls == []


async def test_outside_window_keeps_result(hass: HomeAssistant, mock_fetch, freezer) -> None:
    calls = async_mock_service(hass, "notify", "phone")
    # Window 17:00-22:00; it is 16:00, so the first fetch happens but no notification.
    await _setup(hass, notify_earliest="17:00:00")
    assert mock_fetch.call_count == 1
    assert calls == []

    # 16:30: hourly tick outside the window, no API call.
    freezer.tick(timedelta(minutes=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_fetch.call_count == 1

    # 17:00: the window opens, refresh and notify.
    freezer.tick(timedelta(minutes=30))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_fetch.call_count == 2
    assert len(calls) == 1


async def test_garage_never_notifies(hass: HomeAssistant, mock_fetch) -> None:
    calls = async_mock_service(hass, "notify", "phone")
    entry = await _setup(hass, site="garage")
    assert hass.states.get(_entity(hass, entry, "protect")).state == "off"
    assert calls == []


async def test_without_notify_target(hass: HomeAssistant, mock_fetch) -> None:
    options = {k: v for k, v in OPTIONS.items() if k != "notify_service"}
    entry = MockConfigEntry(domain=DOMAIN, title="Krabben", data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(_entity(hass, entry, "protect")).state == "on"


async def test_follows_tracker_position(hass: HomeAssistant, mock_fetch, freezer) -> None:
    hass.states.async_set("device_tracker.car", "home", {"latitude": 51.5, "longitude": 4.4})
    entry = await _setup(hass, location_source="entity", location_entity="device_tracker.car")
    assert mock_fetch.call_args.args[1:3] == (51.5, 4.4)

    hass.states.async_set("device_tracker.car", "work", {"latitude": 52.0, "longitude": 5.0})
    freezer.tick(timedelta(hours=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert mock_fetch.call_args.args[1:3] == (52.0, 5.0)
    assert hass.states.get(_entity(hass, entry, "frost")).attributes["latitude"] == 52.0


async def test_tracker_without_position_retries_setup(hass: HomeAssistant, mock_fetch) -> None:
    from homeassistant.config_entries import ConfigEntryState

    hass.states.async_set("device_tracker.car", "unknown")
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Krabben",
        data={},
        options={**OPTIONS, "location_source": "entity", "location_entity": "device_tracker.car"},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY
    mock_fetch.assert_not_called()
