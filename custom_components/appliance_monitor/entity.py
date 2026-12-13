"""Entita' base per Appliance Monitor."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, TYPE_ICONS
from .coordinator import ApplianceCoordinator


class ApplianceEntity(Entity):
    """Base comune: device unico per elettrodomestico, id puliti."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: ApplianceCoordinator, key: str, suffix: str
    ) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
        self._attr_translation_key = key
        self._attr_suggested_object_id = f"{coordinator.slug}_{suffix}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            name=coordinator.name,
            manufacturer="Appliance Monitor",
            model=coordinator.appliance_type,
        )

    @property
    def icon(self) -> str:
        return TYPE_ICONS.get(self.coordinator.appliance_type, "mdi:power-plug")

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.coordinator.async_add_listener(self.async_write_ha_state)
        )
