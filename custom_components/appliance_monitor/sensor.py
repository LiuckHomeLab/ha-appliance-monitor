"""Sensori per Appliance Monitor."""

from __future__ import annotations

from datetime import datetime, timezone

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    CONF_CLIMATE_ENTITY,
    CONF_FINISH_ENTITY,
    CONF_LOAD_PRIORITY,
    CONF_POWER_ENTITY,
    CONF_TYPICAL_POWER_W,
    DOMAIN,
    STATE_FINISHED,
    STATE_OFF,
    STATE_PAUSED,
    STATE_RUNNING,
    STATE_SCHEDULED,
)
from .coordinator import ApplianceCoordinator
from .entity import ApplianceEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if getattr(coordinator, "is_home", False):
        async_add_entities(
            [HomePowerSensor(coordinator), HomeLoadStateSensor(coordinator)]
        )
        return
    if getattr(coordinator, "is_climate", False):
        climate_entities: list[SensorEntity] = [ClimateStateSensor(coordinator)]
        if coordinator.power_entity:
            climate_entities.append(ClimatePowerSensor(coordinator))
        async_add_entities(climate_entities)
        return
    entities: list[SensorEntity] = [
        ApplianceStateSensor(coordinator),
        ApplianceTotalCyclesSensor(coordinator),
        ApplianceLastDurationSensor(coordinator),
    ]
    if coordinator.energy_configured:
        entities.append(ApplianceCycleEnergySensor(coordinator))
        entities.append(ApplianceLastEnergySensor(coordinator))
        # Costo ultimo ciclo: valore ignoto (None) finche' mancano
        # energia misurata o tariffa (locale o globale Casa).
        entities.append(ApplianceLastCostSensor(coordinator))
    for task in coordinator.maintenance_tasks:
        entities.append(ApplianceMaintenanceTaskSensor(coordinator, task))
    if coordinator.finish_configured:
        entities.append(ApplianceFinishSensor(coordinator))
    async_add_entities(entities)


class ApplianceStateSensor(ApplianceEntity, SensorEntity):
    """Stato: off / scheduled / running / paused / finished."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [STATE_OFF, STATE_SCHEDULED, STATE_RUNNING, STATE_PAUSED, STATE_FINISHED]

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "state", "stato")

    @property
    def native_value(self) -> str:
        return self.coordinator.tracker.state

    @property
    def extra_state_attributes(self) -> dict:
        tracker = self.coordinator.tracker
        slug = self.coordinator.slug
        attrs: dict = {
            "appliance_type": self.coordinator.appliance_type,
            "appliance_name": self.coordinator.name,
            "total_cycles": tracker.total_cycles,
            "machine_state": self.coordinator.machine_state,
            "progress_state": self.coordinator.progress_state,
            "scheduled": self.coordinator.scheduled,
            "last_cycle_duration_s": tracker.last_cycle_duration_s,
            "last_cycle_energy_kwh": tracker.last_cycle_energy_kwh,
            "current_cycle_energy_kwh": tracker.current_cycle_energy_kwh,
            # Id attesi delle entita' sorelle, per la card inclusa.
            "running_entity": f"binary_sensor.{slug}_in_funzione",
            "cycle_energy_entity": f"sensor.{slug}_energia_ciclo",
            "finish_entity": f"sensor.{slug}_fine_stimata",
            "emptied_button_entity": f"button.{slug}_segna_svuotato",
            # Comandi/programmazione configurati (start_entity,
            # pause_entity, stop_entity, control_entities,
            # remote_control_entity): la card li legge da qui.
            **self.coordinator.command_config,
            # Avanzamento/immagine per anello percentuale della card.
            **self.coordinator.display_config,
        }
        if tracker.cycle_started_at:
            attrs["cycle_started_at"] = datetime.fromtimestamp(
                tracker.cycle_started_at, tz=timezone.utc
            ).isoformat()
        if tracker.last_finished_at:
            attrs["last_finished_at"] = datetime.fromtimestamp(
                tracker.last_finished_at, tz=timezone.utc
            ).isoformat()
        return attrs


class ApplianceTotalCyclesSensor(ApplianceEntity, SensorEntity):
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_icon = "mdi:counter"

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "total_cycles", "cicli_totali")

    @property
    def native_value(self) -> int:
        return self.coordinator.tracker.total_cycles


class ApplianceLastDurationSensor(ApplianceEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "last_duration", "durata_ultimo_ciclo")

    @property
    def native_value(self) -> float | None:
        duration = self.coordinator.tracker.last_cycle_duration_s
        return round(duration / 60, 1) if duration is not None else None


class ApplianceCycleEnergySensor(ApplianceEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_icon = "mdi:lightning-bolt"

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "cycle_energy", "energia_ciclo")

    @property
    def native_value(self) -> float | None:
        if self.coordinator.tracker.state not in (STATE_RUNNING, STATE_PAUSED):
            return 0.0
        return self.coordinator.tracker.current_cycle_energy_kwh


class ApplianceLastEnergySensor(ApplianceEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENERGY
    _attr_native_unit_of_measurement = UnitOfEnergy.KILO_WATT_HOUR
    _attr_icon = "mdi:lightning-bolt-outline"

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "last_energy", "energia_ultimo_ciclo")

    @property
    def native_value(self) -> float | None:
        return self.coordinator.tracker.last_cycle_energy_kwh


class ApplianceFinishSensor(ApplianceEntity, SensorEntity):
    """Passthrough del sensore fine stimata / tempo rimanente configurato."""

    _attr_icon = "mdi:clock-end"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "estimated_finish", "fine_stimata")

    @property
    def native_value(self) -> str | None:
        entity_id = self.coordinator.cfg.get(CONF_FINISH_ENTITY)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None or state.state in ("unavailable", "unknown"):
            return None
        return state.state



class ApplianceLastCostSensor(ApplianceEntity, SensorEntity):
    """Costo stimato ultimo ciclo (EUR), se energia e tariffa note."""

    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "EUR"
    _attr_icon = "mdi:cash"

    def __init__(self, coordinator: ApplianceCoordinator) -> None:
        super().__init__(coordinator, "last_cycle_cost", "costo_ultimo_ciclo")

    @property
    def native_value(self) -> float | None:
        return self.coordinator.last_cycle_cost_eur

    @property
    def extra_state_attributes(self) -> dict:
        return {
            "energy_kwh": self.coordinator.tracker.last_cycle_energy_kwh,
            "energy_price_eur_kwh": self.coordinator.energy_price_eur_kwh,
            "current_cycle_cost_eur": (
                self.coordinator.current_cycle_cost_eur
            ),
        }


class ApplianceMaintenanceTaskSensor(ApplianceEntity, SensorEntity):
    """Giorni alla prossima manutenzione (negativo se scaduta)."""

    _attr_native_unit_of_measurement = UnitOfTime.DAYS
    _attr_icon = "mdi:wrench-clock"

    def __init__(self, coordinator: ApplianceCoordinator, task) -> None:
        self._task = task
        super().__init__(
            coordinator,
            f"maintenance_task_{task.slot}",
            f"manutenzione_{task.slot}",
        )
        # Nome dal compito configurato dall'utente, via placeholder.
        self._attr_translation_key = "maintenance_task"
        self._attr_translation_placeholders = {"task": task.name}

    def _status(self) -> dict | None:
        for status in self.coordinator.maintenance_tasks_status():
            if status["slot"] == self._task.slot:
                return status
        return None

    @property
    def native_value(self) -> float | None:
        status = self._status()
        return status["days_left"] if status else None

    @property
    def extra_state_attributes(self) -> dict:
        status = self._status()
        if not status:
            return {}
        attrs = {
            "task": status["name"],
            "slot": status["slot"],
            "interval_days": status["interval_days"],
            "due": status["due"],
        }
        if status["last_done"]:
            attrs["last_done"] = datetime.fromtimestamp(
                status["last_done"], tz=timezone.utc
            ).isoformat()
        attrs["next_due"] = datetime.fromtimestamp(
            status["due_at"], tz=timezone.utc
        ).isoformat()
        return attrs


class ClimateStateSensor(ApplianceEntity, SensorEntity):
    """Stato clima: off / running / paused (gestione carichi)."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [STATE_OFF, STATE_RUNNING, STATE_PAUSED]
    _attr_icon = "mdi:snowflake"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "state", "stato")

    @property
    def native_value(self) -> str:
        return self.coordinator.state_value

    @property
    def extra_state_attributes(self) -> dict:
        cfg = self.coordinator.cfg
        return {
            "appliance_type": "climate",
            "appliance_name": self.coordinator.name,
            "climate_entity": cfg.get(CONF_CLIMATE_ENTITY),
            "hvac_mode": self.coordinator.hvac_mode,
            "paused_by_load_manager": self.coordinator.paused_by_load_manager,
            "priority": cfg.get(CONF_LOAD_PRIORITY),
            "typical_power_w": cfg.get(CONF_TYPICAL_POWER_W),
            "power_entity": cfg.get(CONF_POWER_ENTITY),
            "current_draw_w": self.coordinator.current_draw_w,
        }


class ClimatePowerSensor(ApplianceEntity, SensorEntity):
    """Consumo istantaneo clima (passthrough, normalizzato in W)."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:snowflake"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "power", "potenza")

    @property
    def native_value(self) -> float | None:
        return self.coordinator.current_draw_w


class HomePowerSensor(ApplianceEntity, SensorEntity):
    """Potenza totale casa (passthrough, normalizzata in W)."""

    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:home-lightning-bolt"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "home_power", "potenza_casa")

    @property
    def native_value(self) -> float | None:
        return self.coordinator.power_w

    @property
    def extra_state_attributes(self) -> dict:
        manager = self.coordinator.manager
        return {
            "max_power_w": manager.max_power_w,
            "threshold_w": manager.threshold_w,
            "threshold_pct": manager.threshold_pct,
            "over_threshold": manager.over_threshold,
            "paused_entry_ids": sorted(manager.paused),
            "loads": self.coordinator.loads_status,
            "home_power_entity": self.coordinator.power_entity,
        }


class HomeLoadStateSensor(ApplianceEntity, SensorEntity):
    """Stato gestione carichi: ok / over_threshold / paused."""

    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = ["ok", "over_threshold", "paused"]
    _attr_icon = "mdi:gauge"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "load_state", "gestione_carichi")

    @property
    def native_value(self) -> str:
        manager = self.coordinator.manager
        if manager.paused:
            return "paused"
        if manager.over_threshold:
            return "over_threshold"
        return "ok"

    @property
    def extra_state_attributes(self) -> dict:
        manager = self.coordinator.manager
        return {
            "power_w": self.coordinator.power_w,
            "max_power_w": manager.max_power_w,
            "threshold_w": manager.threshold_w,
            "threshold_pct": manager.threshold_pct,
            "paused_entry_ids": sorted(manager.paused),
            "loads": self.coordinator.loads_status,
            # Storico decisioni (pausa/ripresa/arresto ultima
            # risorsa/override/fallimenti) con motivo, persistente.
            "decision_log": self.coordinator.decision_log.to_list(),
            "last_decision": self.coordinator.decision_log.last,
        }
