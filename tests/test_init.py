"""Entities, following the Weeronline forecast and the once-a-day notification."""

from __future__ import annotations

from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.krabben.const import DOMAIN, NOTIFY_TITLE

from .conftest import FROSTY, MILD, OPTIONS, FakeWeeronline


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


async def test_frosty_night_entities_and_notification(hass: HomeAssistant, weeronline: FakeWeeronline) -> None:
    calls = async_mock_service(hass, "notify", "phone")
    entry = await _setup(hass)

    assert hass.states.get(_entity(hass, entry, "protect")).state == "on"
    frost = hass.states.get(_entity(hass, entry, "frost"))
    assert frost.state in ("lichte_rijp", "stevige_rijp", "dik_ijs")
    assert "Put the screen on the car" in frost.attributes["summary"]
    assert frost.attributes["latitude"] == 52.09
    assert float(hass.states.get(_entity(hass, entry, "glass_min")).state) < 0
    assert int(hass.states.get(_entity(hass, entry, "probability")).state) >= 30

    assert len(calls) == 1
    assert calls[0].data["title"] == NOTIFY_TITLE
    assert calls[0].data["message"] == frost.attributes["summary"]


async def test_follows_weeronline_forecast(hass: HomeAssistant, weeronline: FakeWeeronline) -> None:
    await weeronline.async_publish(MILD)
    entry = await _setup(hass, notify_service=None)
    assert hass.states.get(_entity(hass, entry, "protect")).state == "off"

    await weeronline.async_publish(FROSTY)
    assert hass.states.get(_entity(hass, entry, "protect")).state == "on"


async def test_only_one_notification_per_day(hass: HomeAssistant, weeronline: FakeWeeronline, freezer) -> None:
    calls = async_mock_service(hass, "notify", "phone")
    entry = await _setup(hass)
    assert len(calls) == 1

    # New forecasts later the same evening: no new message.
    for _ in range(3):
        freezer.tick(timedelta(hours=1))
        await weeronline.async_publish(FROSTY)
    assert len(calls) == 1

    # Next afternoon, inside the window again: a new message.
    freezer.tick(timedelta(hours=21))  # 19:00 + 21h = 16:00 next day
    await weeronline.async_publish(FROSTY)
    assert len(calls) == 2
    assert hass.states.get(_entity(hass, entry, "frost")).attributes["last_notified"].startswith("2026-12-11")


async def test_notified_state_survives_reload(hass: HomeAssistant, weeronline: FakeWeeronline) -> None:
    calls = async_mock_service(hass, "notify", "phone")
    entry = await _setup(hass)
    assert len(calls) == 1

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(calls) == 1


async def test_mild_night_no_notification(hass: HomeAssistant, weeronline: FakeWeeronline) -> None:
    await weeronline.async_publish(MILD)
    calls = async_mock_service(hass, "notify", "phone")
    entry = await _setup(hass)

    assert hass.states.get(_entity(hass, entry, "protect")).state == "off"
    assert hass.states.get(_entity(hass, entry, "frost")).state == "geen"
    assert calls == []


async def test_notifies_when_window_opens(hass: HomeAssistant, weeronline: FakeWeeronline, freezer) -> None:
    calls = async_mock_service(hass, "notify", "phone")
    # Window 17:00-22:00; it is 16:00, so no notification yet.
    await _setup(hass, notify_earliest="17:00:00")
    assert calls == []

    # 17:00: the window opens, the model runs again on the forecast it has.
    freezer.tick(timedelta(hours=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(calls) == 1


async def test_garage_never_notifies(hass: HomeAssistant, weeronline: FakeWeeronline) -> None:
    calls = async_mock_service(hass, "notify", "phone")
    entry = await _setup(hass, site="garage")
    assert hass.states.get(_entity(hass, entry, "protect")).state == "off"
    assert calls == []


async def test_without_notify_target(hass: HomeAssistant, weeronline: FakeWeeronline) -> None:
    options = {k: v for k, v in OPTIONS.items() if k != "notify_service"}
    entry = MockConfigEntry(domain=DOMAIN, title="Krabben", data={}, options=options)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(_entity(hass, entry, "protect")).state == "on"


async def test_follows_reloaded_weeronline(hass: HomeAssistant, weeronline: FakeWeeronline) -> None:
    entry = await _setup(hass, notify_service=None)

    assert await hass.config_entries.async_reload(weeronline.entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    assert entry.runtime_data.forecast is weeronline.forecast

    await weeronline.async_publish(MILD)
    assert hass.states.get(_entity(hass, entry, "protect")).state == "off"


async def test_removed_weeronline_entry(hass: HomeAssistant, weeronline: FakeWeeronline) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, title="Krabben", data={}, options={**OPTIONS, "weeronline_entry": "gone"}
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
