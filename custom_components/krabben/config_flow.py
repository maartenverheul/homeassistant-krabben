"""Setup screen and options for Krabben.

The forecast and its location come from a Weeronline entry, so Krabben makes no
API calls of its own.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    ConfigEntrySelector,
    ConfigEntrySelectorConfig,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TimeSelector,
)

from .const import (
    CONF_DEPART,
    CONF_NOTIFY_EARLIEST,
    CONF_NOTIFY_LATEST,
    CONF_NOTIFY_SERVICE,
    CONF_PARK_FROM,
    CONF_SITE,
    CONF_THRESHOLD,
    CONF_WEERONLINE_ENTRY,
    DEFAULT_DEPART,
    DEFAULT_NAME,
    DEFAULT_NOTIFY_EARLIEST,
    DEFAULT_NOTIFY_LATEST,
    DEFAULT_PARK_FROM,
    DEFAULT_SITE,
    DEFAULT_THRESHOLD,
    DOMAIN,
    WEERONLINE_DOMAIN,
)
from .model import SITES


def _notify_services(hass: HomeAssistant) -> list[str]:
    return sorted(f"notify.{name}" for name in hass.services.async_services().get("notify", {}))


def _weeronline_entries(hass: HomeAssistant) -> list[ConfigEntry]:
    return hass.config_entries.async_entries(WEERONLINE_DOMAIN)


def _settings_schema(hass: HomeAssistant, values: Mapping[str, Any]) -> dict:
    """Settings shared by the setup and options screens, prefilled with `values`."""
    notify = values.get(CONF_NOTIFY_SERVICE)
    sources = _weeronline_entries(hass)
    return {
        vol.Required(
            CONF_WEERONLINE_ENTRY, default=values.get(CONF_WEERONLINE_ENTRY, sources[0].entry_id)
        ): ConfigEntrySelector(ConfigEntrySelectorConfig(integration=WEERONLINE_DOMAIN)),
        vol.Required(CONF_SITE, default=values.get(CONF_SITE, DEFAULT_SITE)): SelectSelector(
            SelectSelectorConfig(options=list(SITES), translation_key=CONF_SITE, mode=SelectSelectorMode.DROPDOWN)
        ),
        vol.Required(CONF_PARK_FROM, default=values.get(CONF_PARK_FROM, DEFAULT_PARK_FROM)): TimeSelector(),
        vol.Required(CONF_DEPART, default=values.get(CONF_DEPART, DEFAULT_DEPART)): TimeSelector(),
        vol.Optional(
            CONF_NOTIFY_SERVICE, description={"suggested_value": notify} if notify else None
        ): SelectSelector(
            SelectSelectorConfig(
                options=_notify_services(hass), custom_value=True, mode=SelectSelectorMode.DROPDOWN
            )
        ),
        vol.Required(
            CONF_NOTIFY_EARLIEST, default=values.get(CONF_NOTIFY_EARLIEST, DEFAULT_NOTIFY_EARLIEST)
        ): TimeSelector(),
        vol.Required(
            CONF_NOTIFY_LATEST, default=values.get(CONF_NOTIFY_LATEST, DEFAULT_NOTIFY_LATEST)
        ): TimeSelector(),
        vol.Required(CONF_THRESHOLD, default=values.get(CONF_THRESHOLD, DEFAULT_THRESHOLD)): NumberSelector(
            NumberSelectorConfig(min=5, max=95, step=5, unit_of_measurement="%", mode=NumberSelectorMode.SLIDER)
        ),
    }


class KrabbenConfigFlow(ConfigFlow, domain=DOMAIN):
    """Setup screen. All settings live in the entry options so they can be changed later."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not _weeronline_entries(self.hass):
            return self.async_abort(reason="no_weeronline")
        if user_input is not None:
            name = user_input.pop(CONF_NAME)
            return self.async_create_entry(title=name, data={}, options=user_input)

        schema = {vol.Required(CONF_NAME, default=DEFAULT_NAME): str}
        schema.update(_settings_schema(self.hass, {}))
        return self.async_show_form(step_id="user", data_schema=vol.Schema(schema))

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return KrabbenOptionsFlow()


class KrabbenOptionsFlow(OptionsFlow):
    """The same settings as the setup screen, prefilled with the current values."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if not _weeronline_entries(self.hass):
            return self.async_abort(reason="no_weeronline")
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(_settings_schema(self.hass, self.config_entry.options)),
        )
