"""Binary sensor per Appliance Monitor."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, STATE_PAUSED, STATE_RUNNING
from .coordinator import ApplianceCoordinator
from .entity import ApplianceEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if getattr(coordinator, "is_home", False):
        async_add_entities([HomeOverThresholdBinarySensor(coordinator)])
        return
    if getattr(coordinator, "is_climate", False):
        async_add_entities([ClimateRunningBinarySensor(coordinator)])
        return
    async_add_entities([ApplianceRunningBinarySensor(coordinator)])


class ApplianceRunningBinarySensor(ApplianceEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.RUNNING

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "running", "in_funzione")

    @property
    def is_on(self) -> bool:
        return self.coordinator.tracker.state in (STATE_RUNNING, STATE_PAUSED)



class ClimateRunningBinarySensor(ApplianceEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:snowflake"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "running", "in_funzione")

    @property
    def is_on(self) -> bool:
        return self.coordinator.state_value in (STATE_RUNNING, STATE_PAUSED)


class HomeOverThresholdBinarySensor(ApplianceEntity, BinarySensorEntity):
    """Potenza casa sopra la soglia di intervento."""

    _attr_device_class = BinarySensorDeviceClass.POWER
    _attr_icon = "mdi:alert-circle-outline"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "over_threshold", "sopra_soglia")

    @property
    def is_on(self) -> bool:
        power = self.coordinator.power_w
        return power is not None and power > self.coordinator.manager.threshold_w
