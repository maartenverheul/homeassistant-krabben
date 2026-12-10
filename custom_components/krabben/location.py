"""Resolve the parking location from the settings."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from homeassistant.const import ATTR_LATITUDE, ATTR_LONGITUDE
from homeassistant.core import HomeAssistant

from .const import CONF_LATITUDE, CONF_LOCATION_ENTITY, CONF_LOCATION_SOURCE, CONF_LONGITUDE, SOURCE_ENTITY


def entity_coordinates(hass: HomeAssistant, entity_id: str) -> tuple[float, float] | None:
    """Coordinates of a zone, device tracker or person, if it currently has them."""
    state = hass.states.get(entity_id)
    if state is None:
        return None
    lat, lon = state.attributes.get(ATTR_LATITUDE), state.attributes.get(ATTR_LONGITUDE)
    if lat is None or lon is None:
        return None
    return float(lat), float(lon)


def resolve_location(hass: HomeAssistant, options: Mapping[str, Any]) -> tuple[float, float] | None:
    if options[CONF_LOCATION_SOURCE] == SOURCE_ENTITY:
        return entity_coordinates(hass, options[CONF_LOCATION_ENTITY])
    return options[CONF_LATITUDE], options[CONF_LONGITUDE]
