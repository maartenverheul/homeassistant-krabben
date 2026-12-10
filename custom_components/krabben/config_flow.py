"""Setup screen and options for Krabben."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    LocationSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
    TimeSelector,
)

from .api import ApiError, InvalidAuth, fetch_forecast
from .const import (
    CONF_API_KEY,
    CONF_DEPART,
    CONF_LOCATION,
    CONF_NOTIFY_EARLIEST,
    CONF_NOTIFY_LATEST,
    CONF_NOTIFY_SERVICE,
    CONF_PARK_FROM,
    CONF_SITE,
    CONF_THRESHOLD,
    DEFAULT_DEPART,
    DEFAULT_NAME,
    DEFAULT_NOTIFY_EARLIEST,
    DEFAULT_NOTIFY_LATEST,
    DEFAULT_PARK_FROM,
    DEFAULT_SITE,
    DEFAULT_THRESHOLD,
    DOMAIN,
)
from .model import SITES

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


def _notify_services(hass: HomeAssistant) -> list[str]:
    return sorted(f"notify.{name}" for name in hass.services.async_services().get("notify", {}))


def _settings_schema(hass: HomeAssistant, values: Mapping[str, Any]) -> dict:
    """Fields shared by the setup screen and the options screen, prefilled with `values`."""
    home = {"latitude": hass.config.latitude, "longitude": hass.config.longitude}
    notify = values.get(CONF_NOTIFY_SERVICE)
    return {
        vol.Required(CONF_API_KEY, default=values.get(CONF_API_KEY, vol.UNDEFINED)): PASSWORD,
        vol.Required(CONF_LOCATION, default=values.get(CONF_LOCATION, home)): LocationSelector(),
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


async def _validate(hass: HomeAssistant, user_input: Mapping[str, Any]) -> dict[str, str]:
    """Try one forecast call with the given key and location."""
    loc = user_input[CONF_LOCATION]
    try:
        await fetch_forecast(
            async_get_clientsession(hass), loc["latitude"], loc["longitude"], user_input[CONF_API_KEY]
        )
    except InvalidAuth:
        return {CONF_API_KEY: "invalid_auth"}
    except ApiError:
        return {"base": "cannot_connect"}
    return {}


class KrabbenConfigFlow(ConfigFlow, domain=DOMAIN):
    """Setup screen. All settings live in the entry options so they can be changed later."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await _validate(self.hass, user_input)
            if not errors:
                name = user_input.pop(CONF_NAME)
                return self.async_create_entry(title=name, data={}, options=user_input)

        values = user_input or {}
        schema = {vol.Required(CONF_NAME, default=values.get(CONF_NAME, DEFAULT_NAME)): str}
        schema.update(_settings_schema(self.hass, values))
        return self.async_show_form(step_id="user", data_schema=vol.Schema(schema), errors=errors)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            options = {**entry.options, CONF_API_KEY: user_input[CONF_API_KEY]}
            errors = await _validate(self.hass, options)
            if not errors:
                return self.async_update_reload_and_abort(entry, options=options)
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=vol.Schema({vol.Required(CONF_API_KEY): PASSWORD}), errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return KrabbenOptionsFlow()


class KrabbenOptionsFlow(OptionsFlow):
    """The same settings as the setup screen, prefilled with the current values."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await _validate(self.hass, user_input)
            if not errors:
                return self.async_create_entry(data=user_input)
        values = user_input or self.config_entry.options
        return self.async_show_form(
            step_id="init", data_schema=vol.Schema(_settings_schema(self.hass, values)), errors=errors
        )
