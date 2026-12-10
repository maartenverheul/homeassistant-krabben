"""Setup and options screens."""

from __future__ import annotations

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.krabben.api import ApiError, InvalidAuth
from custom_components.krabben.const import DOMAIN

from .conftest import MILD, OPTIONS

FLOW_FETCH = "custom_components.krabben.config_flow.fetch_forecast"


async def test_setup_screen_creates_entry(hass: HomeAssistant, mock_fetch) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    with patch(FLOW_FETCH, return_value=MILD):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"name": "Krabben Golf", **OPTIONS}
        )
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Krabben Golf"
    assert result["data"] == {}
    assert result["options"] == OPTIONS


async def test_setup_screen_rejected_key(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    with patch(FLOW_FETCH, side_effect=InvalidAuth):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Krabben", **OPTIONS})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"api_key": "invalid_auth"}


async def test_setup_screen_unreachable(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    with patch(FLOW_FETCH, side_effect=ApiError("down")):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Krabben", **OPTIONS})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_options_screen_updates_settings(hass: HomeAssistant, mock_fetch) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Krabben", data={}, options=OPTIONS)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    new = {**OPTIONS, "site": "carport", "threshold": 50}
    with patch(FLOW_FETCH, return_value=MILD):
        result = await hass.config_entries.options.async_configure(result["flow_id"], new)
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["site"] == "carport"
    assert entry.runtime_data.site == "carport"  # reloaded with the new settings


async def test_reauth_updates_key(hass: HomeAssistant, mock_fetch) -> None:
    mock_fetch.side_effect = InvalidAuth
    entry = MockConfigEntry(domain=DOMAIN, title="Krabben", data={}, options=OPTIONS)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == ["reauth"]

    mock_fetch.side_effect = None
    with patch(FLOW_FETCH, return_value=MILD):
        result = await hass.config_entries.flow.async_configure(flows[0]["flow_id"], {"api_key": "new-key"})
        await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.options["api_key"] == "new-key"
    assert entry.state is config_entries.ConfigEntryState.LOADED
