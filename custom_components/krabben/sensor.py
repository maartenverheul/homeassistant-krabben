"""Sensors: frost category, probability and lowest windscreen temperature."""

from __future__ import annotations

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KrabbenConfigEntry
from .entity import KrabbenEntity
from .model import CATEGORIES

DETAIL_ATTRIBUTES = (
    "summary",
    "deposit",
    "removal",
    "scrape_minutes",
    "index",
    "index_p10",
    "index_p90",
    "ice_gm2",
    "air_min",
    "reasons",
    "flags",
    "site",
    "latitude",
    "longitude",
    "window_start",
    "window_end",
    "hours",
    "updated",
    "last_notified",
)


async def async_setup_entry(
    hass: HomeAssistant, entry: KrabbenConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    c = entry.runtime_data
    async_add_entities([FrostSensor(c), ProbabilitySensor(c), GlassTemperatureSensor(c)])


class FrostSensor(KrabbenEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = CATEGORIES

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "frost")

    @property
    def native_value(self) -> str | None:
        return self.coordinator.data["category"]

    @property
    def extra_state_attributes(self) -> dict:
        data = self.coordinator.data
        return {k: data.get(k) for k in DETAIL_ATTRIBUTES}


class ProbabilitySensor(KrabbenEntity, SensorEntity):
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:snowflake-alert"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "probability")

    @property
    def native_value(self) -> int | None:
        p = self.coordinator.data["probability"]
        return round(p * 100) if p is not None else None


class GlassTemperatureSensor(KrabbenEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "glass_min")

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data["glass_min"]
