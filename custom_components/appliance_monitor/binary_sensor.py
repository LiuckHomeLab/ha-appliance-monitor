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
    entities = [ApplianceRunningBinarySensor(coordinator)]
    if coordinator.offline_alarm_enabled:
        entities.append(ApplianceSensorOfflineBinarySensor(coordinator))
    if coordinator.maintenance_tasks:
        entities.append(ApplianceMaintenanceDueBinarySensor(coordinator))
    if coordinator.learning_enabled:
        entities.append(ApplianceCycleAnomalyBinarySensor(coordinator))
    async_add_entities(entities)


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


class ApplianceSensorOfflineBinarySensor(ApplianceEntity, BinarySensorEntity):
    """Problema: un sensore sorvegliato e' offline oltre il ritardo."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:lan-disconnect"

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "sensor_offline", "sensore_offline")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.offline.alarm_entity_ids)

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "offline_alarm_entities": (
                self.coordinator.offline.alarm_entity_ids
            ),
            "offline_entities": self.coordinator.offline.offline_entity_ids,
            "watched_entities": self.coordinator.offline_entities,
        }


class ApplianceMaintenanceDueBinarySensor(
    ApplianceEntity, BinarySensorEntity
):
    """Problema: almeno una manutenzione a intervallo e' scaduta."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:wrench-clock"

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "maintenance_due", "manutenzione_scaduta")

    @property
    def is_on(self) -> bool:
        return any(
            status["due"]
            for status in self.coordinator.maintenance_tasks_status()
        )

    @property
    def extra_state_attributes(self) -> dict:
        return {"tasks": self.coordinator.maintenance_tasks_status()}


class ApplianceCycleAnomalyBinarySensor(ApplianceEntity, BinarySensorEntity):
    """Problema: ultimo ciclo fuori dalla banda appresa.

    Resta acceso finche' un ciclo successivo rientra nella banda
    (o finche' non ci sono anomalie registrate). Mai acceso con
    campioni insufficienti per la metrica.
    """

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_icon = "mdi:chart-bell-curve-cumulative"

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "cycle_anomaly", "ciclo_anomalo")

    @property
    def is_on(self) -> bool:
        result = self.coordinator.cycle_stats.last_result or {}
        return bool(result.get("anomaly"))

    @property
    def extra_state_attributes(self) -> dict:
        result = self.coordinator.cycle_stats.last_result or {}
        return {
            "program": result.get("program"),
            "duration_s": result.get("duration_s"),
            "energy_kwh": result.get("energy_kwh"),
            "anomalies": result.get("anomalies") or [],
            "anomaly_min_samples": (
                self.coordinator.learning_status()["anomaly_min_samples"]
            ),
        }
