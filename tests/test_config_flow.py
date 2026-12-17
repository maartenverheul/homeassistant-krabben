"""Setup and options screens."""

from __future__ import annotations

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.krabben.const import DOMAIN

from .conftest import OPTIONS, WEERONLINE_ENTRY_ID, FakeWeeronline


async def test_setup(hass: HomeAssistant, weeronline: FakeWeeronline) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"name": "Krabben Golf", **OPTIONS})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Krabben Golf"
    assert result["data"] == {}
    assert result["options"] == OPTIONS
    assert result["result"].runtime_data.forecast is weeronline.forecast


async def test_setup_without_weeronline(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_weeronline"


async def test_options(hass: HomeAssistant, weeronline: FakeWeeronline) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Krabben", data={}, options=OPTIONS)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**OPTIONS, "site": "carport", "weeronline_entry": WEERONLINE_ENTRY_ID}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["site"] == "carport"
    assert entry.runtime_data.site == "carport"  # reloaded with the new settings
