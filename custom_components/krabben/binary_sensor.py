"""Binary sensor: put the screen on the car tonight."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import KrabbenConfigEntry
from .entity import KrabbenEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: KrabbenConfigEntry, async_add_entities: AddConfigEntryEntitiesCallback
) -> None:
    async_add_entities([ProtectBinarySensor(entry.runtime_data)])


class ProtectBinarySensor(KrabbenEntity, BinarySensorEntity):
    _attr_icon = "mdi:car-windshield"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "protect")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data["protect"]

    @property
    def extra_state_attributes(self) -> dict:
        return {"summary": self.coordinator.data.get("summary")}
