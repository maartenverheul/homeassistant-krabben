"""Setup and options screens."""

from __future__ import annotations

from unittest.mock import patch

import pytest

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.krabben.api import ApiError, InvalidAuth
from custom_components.krabben.const import DOMAIN

from .conftest import MILD, OPTIONS

FLOW_FETCH = "custom_components.krabben.config_flow.fetch_forecast"
LOCATION = ("latitude", "longitude")
GENERAL = {k: v for k, v in OPTIONS.items() if k not in LOCATION}
CAR = "device_tracker.car"


@pytest.fixture(autouse=True)
def flow_fetch():
    with patch(FLOW_FETCH, return_value=MILD) as mock:
        yield mock


async def _start(hass: HomeAssistant, **general) -> dict:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["description_placeholders"]["api_key_url"] == "https://platform.infoplaza.com/account/api-keys"
    return await hass.config_entries.flow.async_configure(
        result["flow_id"], {"name": "Krabben Golf", **GENERAL, **general}
    )


async def test_setup_with_custom_coordinates(hass: HomeAssistant, mock_fetch) -> None:
    result = await _start(hass)
    assert result["step_id"] == "location_custom"
    lat, lon = hass.config.latitude, hass.config.longitude
    assert result["description_placeholders"]["osm_url"].startswith(
        f"https://www.openstreetmap.org/?mlat={lat:.5f}&mlon={lon:.5f}"
    )

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"latitude": 52.09, "longitude": 5.12})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Krabben Golf"
    assert result["data"] == {}
    assert result["options"] == OPTIONS


async def test_setup_with_entity(hass: HomeAssistant, mock_fetch) -> None:
    hass.states.async_set(CAR, "home", {"latitude": 51.5, "longitude": 4.4})
    result = await _start(hass, location_source="entity")
    assert result["step_id"] == "location_entity"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"location_entity": CAR})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["options"] == {**GENERAL, "location_source": "entity", "location_entity": CAR}
    # The coordinator asked the forecast for the entity's position.
    assert mock_fetch.call_args.args[1:3] == (51.5, 4.4)


async def test_entity_without_coordinates(hass: HomeAssistant) -> None:
    hass.states.async_set(CAR, "not_home")
    result = await _start(hass, location_source="entity")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"location_entity": CAR})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"location_entity": "no_coordinates"}


async def test_rejected_key(hass: HomeAssistant, flow_fetch) -> None:
    flow_fetch.side_effect = InvalidAuth
    result = await _start(hass)
    assert result["step_id"] == "user"
    assert result["errors"] == {"api_key": "invalid_auth"}


async def test_unreachable(hass: HomeAssistant, flow_fetch) -> None:
    flow_fetch.side_effect = ApiError("down")
    result = await _start(hass)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_options_switch_to_entity(hass: HomeAssistant, mock_fetch) -> None:
    hass.states.async_set(CAR, "home", {"latitude": 51.5, "longitude": 4.4})
    entry = MockConfigEntry(domain=DOMAIN, title="Krabben", data={}, options=OPTIONS)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {**GENERAL, "location_source": "entity", "site": "carport"}
    )
    assert result["step_id"] == "location_entity"
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"location_entity": CAR})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["site"] == "carport"
    assert entry.options["location_entity"] == CAR
    assert "latitude" not in entry.options  # old custom coordinates are dropped
    assert entry.runtime_data.site == "carport"  # reloaded with the new settings


async def test_options_custom_prefilled(hass: HomeAssistant, mock_fetch) -> None:
    entry = MockConfigEntry(domain=DOMAIN, title="Krabben", data={}, options=OPTIONS)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(result["flow_id"], GENERAL)
    assert result["step_id"] == "location_custom"
    assert "mlat=52.09000&mlon=5.12000" in result["description_placeholders"]["osm_url"]


async def test_reauth_updates_key(hass: HomeAssistant, mock_fetch) -> None:
    mock_fetch.side_effect = InvalidAuth
    entry = MockConfigEntry(domain=DOMAIN, title="Krabben", data={}, options=OPTIONS)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    flows = hass.config_entries.flow.async_progress()
    assert [f["context"]["source"] for f in flows] == ["reauth"]

    mock_fetch.side_effect = None
    result = await hass.config_entries.flow.async_configure(flows[0]["flow_id"], {"api_key": "new-key"})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.options["api_key"] == "new-key"
    assert entry.state is config_entries.ConfigEntryState.LOADED
