"""Setup screen and options for Krabben.

Both flows ask the general settings first, then the location: a Home Assistant
entity (zone, device tracker, person) or custom coordinates.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_NAME
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    EntitySelector,
    EntitySelectorConfig,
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
    API_KEY_URL,
    CONF_API_KEY,
    CONF_DEPART,
    CONF_LATITUDE,
    CONF_LOCATION_ENTITY,
    CONF_LOCATION_SOURCE,
    CONF_LONGITUDE,
    CONF_NOTIFY_EARLIEST,
    CONF_NOTIFY_LATEST,
    CONF_NOTIFY_SERVICE,
    CONF_PARK_FROM,
    CONF_SITE,
    CONF_THRESHOLD,
    DEFAULT_DEPART,
    DEFAULT_LOCATION_ENTITY,
    DEFAULT_NAME,
    DEFAULT_NOTIFY_EARLIEST,
    DEFAULT_NOTIFY_LATEST,
    DEFAULT_PARK_FROM,
    DEFAULT_SITE,
    DEFAULT_THRESHOLD,
    DOMAIN,
    LOCATION_DOMAINS,
    SOURCE_CUSTOM,
    SOURCE_ENTITY,
    osm_url,
)
from .location import entity_coordinates
from .model import SITES

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))
COORDINATE = NumberSelector(NumberSelectorConfig(min=-180, max=180, step="any", mode=NumberSelectorMode.BOX))
KEY_LINK = {"api_key_url": API_KEY_URL}


def _notify_services(hass: HomeAssistant) -> list[str]:
    return sorted(f"notify.{name}" for name in hass.services.async_services().get("notify", {}))


def _settings_schema(hass: HomeAssistant, values: Mapping[str, Any]) -> dict:
    """General settings, shared by the setup and options screens, prefilled with `values`."""
    notify = values.get(CONF_NOTIFY_SERVICE)
    return {
        vol.Required(CONF_API_KEY, default=values.get(CONF_API_KEY, vol.UNDEFINED)): PASSWORD,
        vol.Required(
            CONF_LOCATION_SOURCE, default=values.get(CONF_LOCATION_SOURCE, SOURCE_ENTITY)
        ): SelectSelector(
            SelectSelectorConfig(
                options=[SOURCE_ENTITY, SOURCE_CUSTOM],
                translation_key=CONF_LOCATION_SOURCE,
                mode=SelectSelectorMode.LIST,
            )
        ),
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


async def _validate_key(hass: HomeAssistant, api_key: str) -> dict[str, str]:
    """Try one forecast call; the key does not depend on the location, so use home."""
    try:
        await fetch_forecast(async_get_clientsession(hass), hass.config.latitude, hass.config.longitude, api_key)
    except InvalidAuth:
        return {CONF_API_KEY: "invalid_auth"}
    except ApiError:
        return {"base": "cannot_connect"}
    return {}


class _LocationSteps:
    """Location steps shared by the setup and options flows.

    `_settings` holds the general settings from the first step, `_current` the values to prefill.
    """

    hass: HomeAssistant
    _settings: dict[str, Any]
    _current: Mapping[str, Any]

    async def _next_location_step(self) -> ConfigFlowResult:
        if self._settings[CONF_LOCATION_SOURCE] == SOURCE_ENTITY:
            return await self.async_step_location_entity()
        return await self.async_step_location_custom()

    def _finish(self, settings: dict[str, Any]) -> ConfigFlowResult:
        raise NotImplementedError

    async def async_step_location_entity(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            if entity_coordinates(self.hass, user_input[CONF_LOCATION_ENTITY]) is None:
                errors[CONF_LOCATION_ENTITY] = "no_coordinates"
            else:
                return self._finish({**self._settings, CONF_LOCATION_ENTITY: user_input[CONF_LOCATION_ENTITY]})
        current = (user_input or self._current).get(CONF_LOCATION_ENTITY, DEFAULT_LOCATION_ENTITY)
        schema = {
            vol.Required(CONF_LOCATION_ENTITY, default=current): EntitySelector(
                EntitySelectorConfig(domain=LOCATION_DOMAINS)
            )
        }
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="location_entity", data_schema=vol.Schema(schema), errors=errors
        )

    async def async_step_location_custom(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self._finish({**self._settings, **user_input})
        lat = self._current.get(CONF_LATITUDE, self.hass.config.latitude)
        lon = self._current.get(CONF_LONGITUDE, self.hass.config.longitude)
        schema = {
            vol.Required(CONF_LATITUDE, default=lat): COORDINATE,
            vol.Required(CONF_LONGITUDE, default=lon): COORDINATE,
        }
        return self.async_show_form(  # type: ignore[attr-defined]
            step_id="location_custom",
            data_schema=vol.Schema(schema),
            description_placeholders={"osm_url": osm_url(lat, lon)},
        )


class KrabbenConfigFlow(_LocationSteps, ConfigFlow, domain=DOMAIN):
    """Setup screen. All settings live in the entry options so they can be changed later."""

    VERSION = 1

    def __init__(self) -> None:
        self._settings = {}
        self._current = {}
        self._name = DEFAULT_NAME

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await _validate_key(self.hass, user_input[CONF_API_KEY])
            if not errors:
                self._name = user_input.pop(CONF_NAME)
                self._settings = user_input
                return await self._next_location_step()

        values = user_input or {}
        schema = {vol.Required(CONF_NAME, default=values.get(CONF_NAME, DEFAULT_NAME)): str}
        schema.update(_settings_schema(self.hass, values))
        return self.async_show_form(
            step_id="user", data_schema=vol.Schema(schema), errors=errors, description_placeholders=KEY_LINK
        )

    def _finish(self, settings: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(title=self._name, data={}, options=settings)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await _validate_key(self.hass, user_input[CONF_API_KEY])
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, options={**entry.options, CONF_API_KEY: user_input[CONF_API_KEY]}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Required(CONF_API_KEY): PASSWORD}),
            errors=errors,
            description_placeholders=KEY_LINK,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return KrabbenOptionsFlow()


class KrabbenOptionsFlow(_LocationSteps, OptionsFlow):
    """The same settings as the setup screen, prefilled with the current values."""

    def __init__(self) -> None:
        self._settings = {}

    @property
    def _current(self) -> Mapping[str, Any]:  # type: ignore[override]
        return self.config_entry.options

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await _validate_key(self.hass, user_input[CONF_API_KEY])
            if not errors:
                self._settings = user_input
                return await self._next_location_step()
        values = user_input or self.config_entry.options
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(_settings_schema(self.hass, values)),
            errors=errors,
            description_placeholders=KEY_LINK,
        )

    def _finish(self, settings: dict[str, Any]) -> ConfigFlowResult:
        return self.async_create_entry(data=settings)
