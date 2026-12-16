"""Pulsante per Appliance Monitor."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import ApplianceCoordinator
from .entity import ApplianceEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if getattr(coordinator, "is_home", False) or getattr(
        coordinator, "is_climate", False
    ):
        return
    async_add_entities([ApplianceMarkEmptiedButton(coordinator)])


class ApplianceMarkEmptiedButton(ApplianceEntity, ButtonEntity):
    """Segna come svuotato: finished -> off."""

    _attr_icon = "mdi:check-circle-outline"

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "mark_emptied", "segna_svuotato")

    async def async_press(self) -> None:
        self.coordinator.mark_emptied()
