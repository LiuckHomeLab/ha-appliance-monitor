"""Coordinator: ascolta le entita' sorgente e alimenta la CycleTracker."""

from __future__ import annotations

import logging
import re
import unicodedata
from collections.abc import Callable
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ANOMALY_DURATION_TOLERANCE_PCT,
    CONF_ANOMALY_ENERGY_TOLERANCE_PCT,
    CONF_ANOMALY_MIN_SAMPLES,
    CONF_ANOMALY_NOTIFY,
    CONF_CONTROL_ENTITIES,
    CONF_ENERGY_PRICE_EUR_KWH,
    CONF_ENTRY_KIND,
    CONF_MAINTENANCE_REMINDER_NOTIFY,
    CONF_OFFLINE_ALARM_ENABLED,
    CONF_OFFLINE_DEFAULT_DELAY_MINUTES,
    CONF_OFFLINE_DELAY_MINUTES,
    CONF_OFFLINE_ENTITIES,
    DEFAULT_OFFLINE_DELAY_MINUTES,
    ENTRY_KIND_HOME,
    EVENT_MAINTENANCE_TASK_DUE,
    EVENT_SENSOR_OFFLINE,
    EVENT_SENSOR_RECOVERED,
    MAX_MAINTENANCE_TASKS,
    CONF_DOOR_ALARM_DELAY,
    CONF_DOOR_ENTITY,
    CONF_NOTIFY_COLD_ALARM,
    CONF_SALT_LEVEL_ENTITY,
    CONF_SALT_ALARM_PCT,
    CONF_PUMP_LONG_RUN_MINUTES,
    CONF_PUMP_MAX_STARTS_HOUR,
    CONF_NOTIFY_UTILITY_ALARM,
    CONF_TEMP_ALARM_C,
    CONF_TEMP_ALARM_DELAY,
    CONF_TEMPERATURE_ENTITY,
    CONF_ENERGY_ENTITY,
    CONF_FINISH_DELAY,
    CONF_FINISH_ENTITY,
    CONF_INFO_ENTITIES,
    CONF_LEARNING_ENABLED,
    CONF_PROGRAM_ENTITY,
    DEFAULT_ANOMALY_DURATION_TOLERANCE_PCT,
    DEFAULT_ANOMALY_ENERGY_TOLERANCE_PCT,
    DEFAULT_ANOMALY_MIN_SAMPLES,
    EVENT_CYCLE_ANOMALY,
    CONF_MAINTENANCE_ALARM_VALUES,
    CONF_MAINTENANCE_ENTITIES,
    CONF_MAINTENANCE_THRESHOLD,
    CONF_MIN_CYCLE,
    CONF_NAME,
    CONF_NOTIFY_ENABLED,
    CONF_NOTIFY_FINISH,
    CONF_NOTIFY_SERVICE,
    CONF_NOTIFY_START,
    CONF_PRODUCT_ALARM_VALUES,
    CONF_PRODUCT_ENTITIES,
    CONF_PRODUCT_REMINDER,
    CONF_POWER_END,
    CONF_POWER_ENTITY,
    CONF_IMAGE_URL,
    CONF_PAUSE_ENTITY,
    CONF_POWER_START,
    CONF_PROGRESS_ENTITY,
    CONF_REMOTE_CONTROL_ENTITY,
    CONF_RUNNING_ENTITY,
    CONF_RUNNING_VALUES,
    CONF_START_ENTITY,
    CONF_STATE_ENTITY,
    CONF_STOP_ENTITY,
    CONF_TYPE,
    DEFAULT_DOOR_ALARM_DELAY_MINUTES,
    DEFAULT_SALT_ALARM_PCT,
    DEFAULT_PUMP_LONG_RUN_MINUTES,
    DEFAULT_PUMP_MAX_STARTS_HOUR,
    DEFAULT_FINISH_DELAY_MINUTES,
    DEFAULT_MAINTENANCE_ALARM_VALUES,
    DEFAULT_MAINTENANCE_THRESHOLD,
    DEFAULT_MIN_CYCLE_MINUTES,
    DEFAULT_POWER_END_W,
    DEFAULT_POWER_START_W,
    DEFAULT_PRODUCT_ALARM_VALUES,
    DEFAULT_RUNNING_VALUES,
    DEFAULT_TEMP_ALARM_C,
    DEFAULT_TEMP_ALARM_DELAY_MINUTES,
    DOMAIN,
    EVENT_COLD_ALARM,
    EVENT_COLD_ALARM_RECOVERED,
    EVENT_CYCLE_FINISHED,
    EVENT_CYCLE_STARTED,
    EVENT_MAINTENANCE_DUE,
    EVENT_PRODUCT_LOW,
    EVENT_UTILITY_ALARM,
    EVENT_UTILITY_ALARM_RECOVERED,
)
from .learning import CycleStatsTracker, MonthlyEnergyTracker
from .monitoring import (
    OFFLINE_EVENT_RECOVERED,
    MaintenanceTaskTracker,
    OfflineTracker,
    cycle_cost_eur,
    effective_offline_delay_s,
    effective_price_eur_kwh,
    format_estimated_finish,
    is_offline_state,
    parse_maintenance_tasks,
)
from .cycle import (
    COLD_ALARM_DOOR,
    COLD_ALARM_TEMPERATURE,
    COLD_EVENT_RECOVERED,
    EVENT_FINISHED,
    EVENT_STARTED,
    ColdAlarmTracker,
    CycleTracker,
    ProductAlarmTracker,
    build_display_config,
    combine_signals,
    is_paused_state,
    is_scheduled_state,
    maintenance_alarm_state,
    parse_float,
    scheduled_candidate_entity_ids,
    product_alarm_state,
    salt_alarm_state,
    prune_starts,
    signal_from_binary,
    signal_from_power,
    signal_from_text,
    temperature_alarm_state,
    temperature_to_celsius,
)

_LOGGER = logging.getLogger(__name__)
STORAGE_VERSION = 1


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "elettrodomestico"


class ApplianceCoordinator:
    """Stato di un singolo elettrodomestico."""

    is_home = False

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        cfg = {**entry.data, **entry.options}
        self.cfg = cfg
        self.name: str = cfg.get(CONF_NAME) or entry.title
        self.appliance_type: str = cfg.get(CONF_TYPE, "generic")
        self.slug = slugify(self.name)
        self.tracker = CycleTracker(
            finish_delay_s=float(
                cfg.get(CONF_FINISH_DELAY, DEFAULT_FINISH_DELAY_MINUTES)
            )
            * 60,
            min_cycle_s=float(cfg.get(CONF_MIN_CYCLE, DEFAULT_MIN_CYCLE_MINUTES))
            * 60,
        )
        self._store: Store = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self.products = ProductAlarmTracker()
        self.maintenance = ProductAlarmTracker()
        self.cold_alarms = ColdAlarmTracker()
        self.utility_alarms = ColdAlarmTracker()
        self.pump_starts: list[float] = []
        self.offline = OfflineTracker()
        self.maintenance_tasks_tracker = MaintenanceTaskTracker()
        self.cycle_stats = CycleStatsTracker()
        self.monthly_energy = MonthlyEnergyTracker()
        self._pump_signal: bool | None = None
        self._listeners: list[Callable[[], None]] = []
        self._unsub: list[Callable[[], None]] = []

    # -- configurazione --------------------------------------------------
    def _entity(self, key: str) -> str | None:
        value = self.cfg.get(key)
        return value or None

    @property
    def energy_configured(self) -> bool:
        return bool(self._entity(CONF_ENERGY_ENTITY))

    @property
    def finish_configured(self) -> bool:
        return bool(self._entity(CONF_FINISH_ENTITY))

    @property
    def command_config(self) -> dict:
        """Entita' di comando/programmazione configurate, per la card."""
        cfg: dict = {}
        for key in (
            CONF_STATE_ENTITY,
            CONF_START_ENTITY,
            CONF_PAUSE_ENTITY,
            CONF_STOP_ENTITY,
            CONF_REMOTE_CONTROL_ENTITY,
        ):
            if self._entity(key):
                cfg[key] = self._entity(key)
        controls = self.cfg.get(CONF_CONTROL_ENTITIES) or []
        if isinstance(controls, str):
            controls = [controls]
        cfg[CONF_CONTROL_ENTITIES] = [c for c in controls if c]
        return cfg

    @property
    def info_entities(self) -> list[str]:
        raw = self.cfg.get(CONF_INFO_ENTITIES) or []
        if isinstance(raw, str):
            raw = [raw]
        return [e for e in raw if e]

    @property
    def display_config(self) -> dict:
        """Dati di visualizzazione per la card.

        Avanzamento/immagine, entita' informative (metriche e chip
        sempre visibili, anche a riposo e con controllo remoto
        disattivo) e chip prodotti/manutenzione con stato allarme
        calcolato qui, cosi' la card resta semplice e le chip
        funzionano anche con le notifiche spente.
        """
        cfg = build_display_config(self.cfg)
        cfg["product_alarm_states"] = {
            entity_id: product_alarm_state(
                self._raw_state(entity_id),
                entity_id.split(".")[0],
                self._product_alarm_values(),
            )
            for entity_id in self.product_entities
        }
        now = dt_util.utcnow().timestamp()
        self.pump_starts = prune_starts(self.pump_starts, now)
        cfg["pump_starts_last_hour"] = len(self.pump_starts)
        cfg["utility_alarm_kinds"] = [
            kind for kind, st in self.utility_alarms.states.items()
            if st.get("notified")
        ]
        cfg["offline_alarm_entities"] = self.offline.alarm_entity_ids
        cfg["offline_entities"] = self.offline.offline_entity_ids
        cfg["maintenance_tasks"] = self.maintenance_tasks_status()
        cfg["energy_price_eur_kwh"] = self.energy_price_eur_kwh
        cfg["last_cycle_cost_eur"] = self.last_cycle_cost_eur
        cfg["current_cycle_cost_eur"] = self.current_cycle_cost_eur
        # v0.6.0: apprendimento/anomalie/previsione/mensile per card
        # e automazioni (la card esistente ignora gli extra).
        cfg["learning"] = self.learning_status()
        cfg["predicted_finish"] = self.predicted_finish_status()
        cfg["monthly_energy"] = self.monthly_status()
        cfg["last_cycle_anomaly"] = bool(
            (self.cycle_stats.last_result or {}).get("anomaly")
        )
        cfg["maintenance_alarm_states"] = {
            entity_id: maintenance_alarm_state(
                self._raw_state(entity_id),
                entity_id.split(".")[0],
                float(
                    self.cfg.get(
                        CONF_MAINTENANCE_THRESHOLD,
                        DEFAULT_MAINTENANCE_THRESHOLD,
                    )
                ),
                self._maintenance_alarm_values(),
            )
            for entity_id in self.maintenance_entities
        }
        return cfg

    def _raw_state(self, entity_id: str) -> str | None:
        state = self.hass.states.get(entity_id)
        return state.state if state else None

    @property
    def product_entities(self) -> list[str]:
        raw = self.cfg.get(CONF_PRODUCT_ENTITIES) or []
        if isinstance(raw, str):
            raw = [raw]
        return [e for e in raw if e]

    @property
    def maintenance_entities(self) -> list[str]:
        raw = self.cfg.get(CONF_MAINTENANCE_ENTITIES) or []
        if isinstance(raw, str):
            raw = [raw]
        return [e for e in raw if e]

    # -- v0.5.0: offline / manutenzioni a intervallo / costo ----------
    @property
    def offline_alarm_enabled(self) -> bool:
        return bool(self.cfg.get(CONF_OFFLINE_ALARM_ENABLED, False))

    @property
    def offline_entities(self) -> list[str]:
        """Entita' sorvegliate per l'allarme offline.

        Lista libera configurata, altrimenti le sorgenti principali
        configurate (in esecuzione/stato/potenza/energia/temperatura/
        porta/sale): sono quelle la cui sparizione significa davvero
        elettrodomestico o presa offline.
        """
        raw = self.cfg.get(CONF_OFFLINE_ENTITIES) or []
        if isinstance(raw, str):
            raw = [raw]
        configured = [e for e in raw if e]
        if configured:
            return configured
        sources = [
            self._entity(key)
            for key in (
                CONF_RUNNING_ENTITY,
                CONF_STATE_ENTITY,
                CONF_POWER_ENTITY,
                CONF_ENERGY_ENTITY,
                CONF_TEMPERATURE_ENTITY,
                CONF_DOOR_ENTITY,
                CONF_SALT_LEVEL_ENTITY,
            )
        ]
        return [e for e in sources if e]

    @property
    def maintenance_tasks(self) -> list:
        return parse_maintenance_tasks(self.cfg, MAX_MAINTENANCE_TASKS)

    def _home_cfg(self) -> dict:
        """Configurazione voce Casa (ritardo offline/tariffa globali).

        Letta dalle config entry, non dal coordinator Casa: funziona
        anche se la voce Casa non e' ancora caricata.
        """
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            cfg = {**entry.data, **entry.options}
            if cfg.get(CONF_ENTRY_KIND) == ENTRY_KIND_HOME:
                return cfg
        return {}

    @property
    def energy_price_eur_kwh(self) -> float | None:
        return effective_price_eur_kwh(
            self.cfg.get(CONF_ENERGY_PRICE_EUR_KWH),
            self._home_cfg().get(CONF_ENERGY_PRICE_EUR_KWH),
        )

    @property
    def last_cycle_cost_eur(self) -> float | None:
        return cycle_cost_eur(
            self.tracker.last_cycle_energy_kwh, self.energy_price_eur_kwh
        )

    @property
    def current_cycle_cost_eur(self) -> float | None:
        return cycle_cost_eur(
            self.tracker.current_cycle_energy_kwh,
            self.energy_price_eur_kwh,
        )

    def maintenance_tasks_status(self) -> list[dict]:
        now = dt_util.utcnow().timestamp()
        tracker = self.maintenance_tasks_tracker
        total = self.tracker.total_cycles
        return [
            {
                "slot": task.slot,
                "name": task.name,
                "interval_days": task.interval_days,
                "interval_cycles": task.interval_cycles,
                "last_done": tracker.last_done(task.slot),
                "due_at": tracker.due_at(task, now),
                "days_left": tracker.days_left(task, now),
                "cycles_since": tracker.cycles_since(task, now, total),
                "cycles_left": tracker.cycles_left(task, now, total),
                "total_cycles": total,
                "due": tracker.is_due(task, now, total),
                "due_reason": tracker.due_reason(task, now, total),
            }
            for task in self.maintenance_tasks
        ]

    def mark_maintenance_done(self, slot: int) -> None:
        # Azzera sia il conto in giorni sia quello in cicli.
        self.maintenance_tasks_tracker.mark_done(
            slot,
            dt_util.utcnow().timestamp(),
            self.tracker.total_cycles,
        )
        self._persist()
        self._notify_listeners()

    # -- v0.6.0: apprendimento / anomalie / previsione / mensile ------
    @property
    def learning_enabled(self) -> bool:
        return bool(self.cfg.get(CONF_LEARNING_ENABLED, True))

    @property
    def program_entity(self) -> str | None:
        return self._entity(CONF_PROGRAM_ENTITY)

    @property
    def program_label(self) -> str | None:
        if not self.program_entity:
            return None
        value = self._state_of(CONF_PROGRAM_ENTITY)
        if not value or value.strip().lower() in (
            "unavailable",
            "unknown",
            "none",
            "",
        ):
            return None
        return value.strip()

    def _anomaly_min_samples(self) -> int:
        value = self.cfg.get(CONF_ANOMALY_MIN_SAMPLES)
        try:
            return max(int(float(value)), 1) if value is not None else (
                DEFAULT_ANOMALY_MIN_SAMPLES
            )
        except (TypeError, ValueError):
            return DEFAULT_ANOMALY_MIN_SAMPLES

    def _anomaly_tolerance(self, key: str, default: float) -> float:
        value = self.cfg.get(key)
        try:
            return max(float(value), 0.0) if value is not None else default
        except (TypeError, ValueError):
            return default

    def learning_status(self) -> dict:
        return {
            "enabled": self.learning_enabled,
            "program_entity": self.program_entity,
            "current_program": self.cycle_stats.current_program_label,
            "current_profile": self.cycle_stats.profile_status(),
            "programs": self.cycle_stats.all_profiles_status(),
            "last_result": self.cycle_stats.last_result,
            "anomaly_min_samples": self._anomaly_min_samples(),
        }

    def _native_finish(self) -> tuple[float | None, str | None]:
        """ETA nativa: (epoch se interpretabile, valore grezzo).

        Interpretabile = timestamp ISO o epoch numerico. Un valore
        valido ma non interpretabile (es. "64 min") resta grezzo:
        la previsione appresa fa da ripiego dichiarato.
        """
        raw = self._state_of(CONF_FINISH_ENTITY)
        if not raw or raw.strip().lower() in (
            "unavailable",
            "unknown",
            "none",
            "",
        ):
            return None, None
        parsed = dt_util.parse_datetime(raw.strip())
        if parsed is not None:
            return parsed.timestamp(), raw
        numeric = parse_float(raw)
        if numeric is not None and numeric > 1_000_000_000:
            return numeric, raw
        return None, raw

    def predicted_finish_status(self) -> dict | None:
        """Fine prevista: ETA nativa se c'e', altrimenti appresa."""
        if self.tracker.state not in ("running", "paused"):
            return None
        now = dt_util.utcnow().timestamp()
        native_epoch, native_raw = self._native_finish()
        if native_epoch is not None:
            return {
                "finish_at": native_epoch,
                "source": "native",
                "native_raw": native_raw,
                "remaining_min": max(
                    round((native_epoch - now) / 60), 0
                ),
                "overdue": native_epoch < now,
                "program": self.cycle_stats.current_program_label,
            }
        learned = None
        if self.learning_enabled:
            learned = self.cycle_stats.predicted_finish(
                self.tracker.cycle_started_at
                if self.tracker.start_known
                else None
            )
        if learned is None:
            return None
        source = learned["source"]
        if native_raw:
            source = "learned_native_unparsed"
        return {
            **learned,
            "source": source,
            "native_raw": native_raw,
            "remaining_min": max(
                round((learned["finish_at"] - now) / 60), 0
            ),
            "overdue": learned["finish_at"] < now,
        }

    def monthly_status(self) -> dict:
        month_key = dt_util.now().strftime("%Y-%m")
        status = self.monthly_energy.status(month_key)
        price = self.energy_price_eur_kwh
        for period in ("current", "previous"):
            status[period]["cost_eur"] = cycle_cost_eur(
                status[period]["energy_kwh"], price
            )
        status["energy_price_eur_kwh"] = price
        status["energy_entity"] = self._entity(CONF_ENERGY_ENTITY)
        return status

    @property
    def monthly_cost_eur(self) -> float | None:
        return self.monthly_status()["current"]["cost_eur"]

    def _update_monthly_energy(self) -> None:
        if not self.energy_configured:
            return
        if self.monthly_energy.update(
            self._energy_kwh(),
            dt_util.utcnow().timestamp(),
            dt_util.now().strftime("%Y-%m"),
        ):
            self._persist()

    def _maintenance_alarm_values(self) -> list[str]:
        raw = self.cfg.get(CONF_MAINTENANCE_ALARM_VALUES)
        if isinstance(raw, str) and raw.strip():
            return [v.strip() for v in raw.split(",") if v.strip()]
        if isinstance(raw, list) and raw:
            return raw
        return DEFAULT_MAINTENANCE_ALARM_VALUES

    def _product_alarm_values(self) -> list[str]:
        raw = self.cfg.get(CONF_PRODUCT_ALARM_VALUES)
        if isinstance(raw, str) and raw.strip():
            return [v.strip() for v in raw.split(",") if v.strip()]
        if isinstance(raw, list) and raw:
            return raw
        return DEFAULT_PRODUCT_ALARM_VALUES

    def _running_values(self) -> list[str]:
        raw = self.cfg.get(CONF_RUNNING_VALUES)
        if isinstance(raw, str) and raw.strip():
            return [v.strip() for v in raw.split(",") if v.strip()]
        if isinstance(raw, list) and raw:
            return raw
        return DEFAULT_RUNNING_VALUES

    # -- ciclo di vita ---------------------------------------------------
    async def async_start(self) -> None:
        stored = await self._store.async_load() or {}
        # Formato attuale {"tracker": ..., "products": ...}; il vecchio
        # formato piatto (solo tracker) resta leggibile.
        tracker_data = stored.get("tracker", stored)
        self.tracker = CycleTracker.from_dict(
            tracker_data,
            finish_delay_s=self.tracker.finish_delay_s,
            min_cycle_s=self.tracker.min_cycle_s,
        )
        self.products = ProductAlarmTracker.from_dict(stored.get("products"))
        self.maintenance = ProductAlarmTracker.from_dict(
            stored.get("maintenance")
        )
        self.cold_alarms = ColdAlarmTracker.from_dict(
            stored.get("cold_alarms")
        )
        self.utility_alarms = ColdAlarmTracker.from_dict(
            stored.get("utility_alarms")
        )
        self.pump_starts = [
            float(t) for t in (stored.get("pump_starts") or [])
        ]
        self.offline = OfflineTracker.from_dict(stored.get("offline"))
        self.maintenance_tasks_tracker = MaintenanceTaskTracker.from_dict(
            stored.get("maintenance_tasks")
        )
        self.cycle_stats = CycleStatsTracker.from_dict(
            stored.get("cycle_stats")
        )
        self.monthly_energy = MonthlyEnergyTracker.from_dict(
            stored.get("monthly_energy")
        )
        watched = [
            self._entity(key)
            for key in (
                CONF_RUNNING_ENTITY,
                CONF_STATE_ENTITY,
                CONF_POWER_ENTITY,
                CONF_ENERGY_ENTITY,
                CONF_DOOR_ENTITY,
                CONF_TEMPERATURE_ENTITY,
                CONF_SALT_LEVEL_ENTITY,
                CONF_FINISH_ENTITY,
                CONF_PROGRESS_ENTITY,
                CONF_REMOTE_CONTROL_ENTITY,
                CONF_PROGRAM_ENTITY,
            )
        ]
        watched = [e for e in watched if e]
        # Sorelle testuali per partenza ritardata (delaywash ecc.):
        # la progress configurata e' la percentuale, non la fase.
        watched += [
            e for e in self.scheduled_entity_ids if e not in watched
        ]
        watched += [e for e in self.product_entities if e not in watched]
        watched += [e for e in self.maintenance_entities if e not in watched]
        # Le info alimentano metriche/chip della card: ascoltale per
        # far aggiornare gli attributi del sensore stato.
        watched += [e for e in self.info_entities if e not in watched]
        watched += [e for e in self.offline_entities if e not in watched]
        if watched:
            self._unsub.append(
                async_track_state_change_event(
                    self.hass, watched, self._handle_state_change
                )
            )
        self._unsub.append(
            async_track_time_interval(
                self.hass, self._handle_tick, timedelta(seconds=30)
            )
        )
        # Seed prodotti: un allarme gia' presente non notifica.
        for entity_id in self.product_entities:
            self._evaluate_product(entity_id, seed=True)
        for entity_id in self.maintenance_entities:
            self._evaluate_maintenance(entity_id, seed=True)
        # Allarmi frigo/congelatore: niente seed, il ritardo fa da
        # filtro; un episodio persistito oltre il ritardo (es. HA
        # spento a lungo) notifica subito, uno gia' notificato no.
        self._evaluate_cold_alarms()
        self._evaluate_utility_alarms(seed=True)
        # Offline: il ritardo parte dalla prima valutazione, niente
        # allarme immediato allo startup; un episodio gia' notificato
        # prima del riavvio non si ripete, il rientro si segnala.
        self._evaluate_offline()
        self._evaluate_maintenance_tasks()
        # Valutazione iniziale (es. ciclo gia' in corso all'avvio di HA).
        self._evaluate()

    async def async_stop(self) -> None:
        for unsub in self._unsub:
            unsub()
        self._unsub.clear()

    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def _remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _remove

    @callback
    def _notify_listeners(self) -> None:
        for listener in list(self._listeners):
            listener()

    # -- lettura sorgenti ------------------------------------------------
    def _state_of(self, key: str) -> str | None:
        entity_id = self._entity(key)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        return state.state if state else None

    @property
    def power_entity(self) -> str | None:
        return self._entity(CONF_POWER_ENTITY)

    def _power_w(self) -> float | None:
        """Potenza istantanea in W (sensore W o kW), per il ciclo."""
        entity_id = self.power_entity
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        value = parse_float(state.state)
        if value is None:
            return None
        unit = str(state.attributes.get("unit_of_measurement") or "W")
        if unit.strip().lower() in ("kw", "kilowatt", "kilowatts"):
            value *= 1000.0
        return value

    def _energy_kwh(self) -> float | None:
        return parse_float(self._state_of(CONF_ENERGY_ENTITY))

    @property
    def state_entity(self) -> str | None:
        return self._entity(CONF_STATE_ENTITY)

    @property
    def machine_state(self) -> str | None:
        return self._state_of(CONF_STATE_ENTITY)

    @property
    def paused(self) -> bool:
        """Pausa da stato macchina (pause/paused), ciclo attivo."""
        return is_paused_state(self.machine_state)

    @property
    def progress_state(self) -> str | None:
        return self._state_of(CONF_PROGRESS_ENTITY)

    @property
    def scheduled_entity_ids(self) -> list[str]:
        return scheduled_candidate_entity_ids(
            self._entity(CONF_STATE_ENTITY),
            self._entity(CONF_PROGRESS_ENTITY),
        )

    @property
    def scheduled(self) -> bool:
        """Partenza ritardata da avanzamento/fase/stato macchina.

        Samsung lavatrice/asciugatrice: avanzamento testuale
        "delaywash"/"delaydry" (entita' sorella della percentuale)
        con stato macchina active e binary in esecuzione on.
        Home Connect lavastoviglie: stato funzionamento
        "delayedstart".
        """
        return any(
            is_scheduled_state(self._raw_state(entity_id))
            for entity_id in self.scheduled_entity_ids
        )

    def _signal(self) -> bool | None:
        # Priorita': binary in esecuzione > stato testuale > potenza.
        # La potenza istantanea e' opzionale: se c'e', serve anche
        # alla gestione carichi (misura vera alla pausa).
        return combine_signals(
            signal_from_binary(self._state_of(CONF_RUNNING_ENTITY)),
            signal_from_text(
                self._state_of(CONF_STATE_ENTITY), self._running_values()
            ),
            signal_from_power(
                self._power_w(),
                float(self.cfg.get(CONF_POWER_START, DEFAULT_POWER_START_W)),
                float(self.cfg.get(CONF_POWER_END, DEFAULT_POWER_END_W)),
            ),
        )

    # -- eventi ----------------------------------------------------------
    @callback
    def _handle_state_change(self, event: Event) -> None:
        entity_id = event.data.get("entity_id")
        new_state = event.data.get("new_state")
        if (
            entity_id == self._entity(CONF_DOOR_ENTITY)
            and new_state is not None
            and new_state.state == "on"
            and self.tracker.mark_emptied()
        ):
            self._persist()
            self._notify_listeners()
        if entity_id in self.product_entities:
            self._evaluate_product(entity_id)
        if entity_id in self.maintenance_entities:
            self._evaluate_maintenance(entity_id)
        self._evaluate_cold_alarms()
        self._evaluate_utility_alarms()
        self._evaluate_offline()
        self._evaluate()

    @callback
    def _handle_tick(self, _now) -> None:
        now = dt_util.utcnow().timestamp()
        self._update_monthly_energy()
        events = self.tracker.tick(now, self._energy_kwh())
        self._after_events(events)
        # Il ritardo allarme scade anche senza cambi di stato.
        self._evaluate_cold_alarms()
        self._evaluate_utility_alarms()
        self._evaluate_offline()
        self._evaluate_maintenance_tasks()
        if self.cfg.get(CONF_PRODUCT_REMINDER):
            due_products = self.products.reminders_due(now)
            due_maintenance = self.maintenance.reminders_due(now)
            if due_products or due_maintenance:
                self._persist()
                for entity_id in due_products:
                    self.hass.async_create_task(
                        self._async_notify_product(entity_id, reminder=True)
                    )
                for entity_id in due_maintenance:
                    self.hass.async_create_task(
                        self._async_notify_maintenance(entity_id, reminder=True)
                    )

    def _evaluate(self) -> None:
        self._update_monthly_energy()
        previous = self.tracker.state
        previous_baseline = (
            self.tracker.scheduled_energy,
            self.tracker.energy_at_start,
            self.tracker.cycle_started_at,
        )
        events = self.tracker.update(
            self._signal(),
            dt_util.utcnow().timestamp(),
            self._energy_kwh(),
            paused=self.paused and not self.scheduled,
            scheduled=self.scheduled,
        )
        if self.learning_enabled and self.tracker.state in (
            "scheduled",
            "running",
            "paused",
        ):
            # Programma del ciclo (anche in partenza ritardata: e'
            # gia' quello scelto). Persistito per i riavvii.
            if self.cycle_stats.note_current_program(self.program_label):
                self._persist()
        if (
            self.tracker.state != previous
            or previous_baseline
            != (
                self.tracker.scheduled_energy,
                self.tracker.energy_at_start,
                self.tracker.cycle_started_at,
            )
        ) and not events:
            # Transizioni senza evento (scheduled, annullo partenza
            # ritardata): persisti comunque lo stato.
            self._persist()
        self._after_events(events)

    def _after_events(self, events: list[str]) -> None:
        if events:
            self._persist()
            if EVENT_STARTED in events:
                self.hass.bus.async_fire(
                    EVENT_CYCLE_STARTED, self._event_data()
                )
                if self.cfg.get(CONF_NOTIFY_START):
                    self.hass.async_create_task(self._async_notify_started())
            if EVENT_FINISHED in events:
                result = None
                if self.learning_enabled:
                    # Anomalie contro il profilo appreso PRIMA di
                    # aggiungere questo campione; poi apprende.
                    result = self.cycle_stats.record_cycle(
                        self.tracker.last_cycle_duration_s,
                        self.tracker.last_cycle_energy_kwh,
                        dt_util.utcnow().timestamp(),
                        min_samples=self._anomaly_min_samples(),
                        duration_tolerance_pct=self._anomaly_tolerance(
                            CONF_ANOMALY_DURATION_TOLERANCE_PCT,
                            DEFAULT_ANOMALY_DURATION_TOLERANCE_PCT,
                        ),
                        energy_tolerance_pct=self._anomaly_tolerance(
                            CONF_ANOMALY_ENERGY_TOLERANCE_PCT,
                            DEFAULT_ANOMALY_ENERGY_TOLERANCE_PCT,
                        ),
                    )
                    self._persist()
                self.hass.bus.async_fire(
                    EVENT_CYCLE_FINISHED,
                    self._event_data(
                        duration_s=self.tracker.last_cycle_duration_s,
                        energy_kwh=self.tracker.last_cycle_energy_kwh,
                        total_cycles=self.tracker.total_cycles,
                        cost_eur=self.last_cycle_cost_eur,
                        energy_price_eur_kwh=self.energy_price_eur_kwh,
                        program=(result or {}).get("program"),
                        anomalies=(result or {}).get("anomalies") or [],
                    ),
                )
                if result and result.get("anomaly"):
                    self.hass.bus.async_fire(
                        EVENT_CYCLE_ANOMALY,
                        self._event_data(
                            program=result.get("program"),
                            duration_s=result.get("duration_s"),
                            energy_kwh=result.get("energy_kwh"),
                            anomalies=result.get("anomalies"),
                        ),
                    )
                    if self.cfg.get(CONF_ANOMALY_NOTIFY, True):
                        self.hass.async_create_task(
                            self._async_notify_anomaly(result)
                        )
                if self._notify_finish_enabled():
                    self.hass.async_create_task(self._async_notify_finished())
                # Scadenza manutenzione per cicli: subito a fine
                # ciclo, senza aspettare il tick periodico.
                self._evaluate_maintenance_tasks()
        self._notify_listeners()

    def _event_data(self, **extra) -> dict:
        return {
            "name": self.name,
            "appliance_type": self.appliance_type,
            "entry_id": self.entry.entry_id,
            **extra,
        }

    def _notify_finish_enabled(self) -> bool:
        if CONF_NOTIFY_FINISH in self.cfg:
            return bool(self.cfg.get(CONF_NOTIFY_FINISH))
        return bool(self.cfg.get(CONF_NOTIFY_ENABLED))  # legacy

    def mark_emptied(self) -> None:
        if self.tracker.mark_emptied():
            self._persist()
            self._notify_listeners()

    def _persist(self) -> None:
        self.hass.async_create_task(
            self._store.async_save(
                {
                    "tracker": self.tracker.to_dict(),
                    "products": self.products.to_dict(),
                    "maintenance": self.maintenance.to_dict(),
                    "cold_alarms": self.cold_alarms.to_dict(),
                    "utility_alarms": self.utility_alarms.to_dict(),
                    "pump_starts": self.pump_starts,
                    "offline": self.offline.to_dict(),
                    "maintenance_tasks": (
                        self.maintenance_tasks_tracker.to_dict()
                    ),
                    "cycle_stats": self.cycle_stats.to_dict(),
                    "monthly_energy": self.monthly_energy.to_dict(),
                }
            )
        )

    async def _async_notify(self, icon: str, message: str) -> None:
        service = (self.cfg.get(CONF_NOTIFY_SERVICE) or "").strip()
        if "." not in service:
            return
        domain, _, name = service.partition(".")
        try:
            await self.hass.services.async_call(
                domain,
                name,
                {"title": f"{icon} {self.name}", "message": message},
                blocking=False,
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Notifica fallita per %s", self.name)

    async def _async_notify_started(self) -> None:
        message = f"{self.name}: ciclo avviato."
        finish = format_estimated_finish(
            self._state_of(CONF_FINISH_ENTITY), dt_util.now()
        )
        if finish:
            message += f" Fine stimata: {finish}."
        await self._async_notify("▶️", message)

    async def _async_notify_finished(self) -> None:
        message = f"{self.name} ha finito il ciclo."
        duration = self.tracker.last_cycle_duration_s
        if duration:
            minutes = round(duration / 60)
            if minutes >= 60:
                message += f" Durata: {minutes // 60}h {minutes % 60:02d}m."
            else:
                message += f" Durata: {minutes} min."
        energy = self.tracker.last_cycle_energy_kwh
        if energy is not None:
            message += f" Energia usata: {energy:.2f} kWh."
        cost = self.last_cycle_cost_eur
        if cost is not None:
            message += (
                " Costo stimato: "
                + f"{cost:.2f}".replace(".", ",")
                + " €."
            )
        await self._async_notify("✅", message)

    async def _async_notify_anomaly(self, result: dict) -> None:
        parts = []
        for anomaly in result.get("anomalies") or []:
            if anomaly["kind"] == "duration":
                parts.append(
                    "durata "
                    f"{round(anomaly['value'] / 60)} min contro "
                    f"{round(anomaly['typical'] / 60)} min abituali"
                )
            else:
                parts.append(
                    "energia "
                    f"{anomaly['value']:.2f} kWh contro "
                    f"{anomaly['typical']:.2f} kWh abituali"
                )
        program = result.get("program")
        message = f"{self.name}: ciclo anomalo"
        if program:
            message += f" ({program})"
        message += " — " + "; ".join(parts) + "."
        await self._async_notify("⚠️", message)

    # -- mancanza prodotti -----------------------------------------------
    def _evaluate_product(self, entity_id: str, seed: bool = False) -> None:
        state = self.hass.states.get(entity_id)
        alarm = product_alarm_state(
            state.state if state else None,
            entity_id.split(".")[0],
            self._product_alarm_values(),
        )
        now = dt_util.utcnow().timestamp()
        if self.products.update(entity_id, alarm, now, seed=seed):
            self._persist()
            self.hass.bus.async_fire(
                EVENT_PRODUCT_LOW,
                self._event_data(
                    entity_id=entity_id,
                    friendly_name=self._friendly_name(entity_id),
                ),
            )
            self.hass.async_create_task(self._async_notify_product(entity_id))
        elif seed:
            self._persist()

    def _friendly_name(self, entity_id: str) -> str:
        state = self.hass.states.get(entity_id)
        if state and state.attributes.get("friendly_name"):
            return str(state.attributes["friendly_name"])
        return entity_id

    async def _async_notify_product(
        self, entity_id: str, reminder: bool = False
    ) -> None:
        friendly = self._friendly_name(entity_id)
        if friendly.lower().startswith(self.name.lower()):
            message = friendly
        else:
            message = f"{self.name}: {friendly}"
        if reminder:
            message += " (promemoria: prodotto ancora da rabboccare)"
        await self._async_notify("⚠️", message)

    # -- manutenzione / machine care --------------------------------------
    def _evaluate_maintenance(
        self, entity_id: str, seed: bool = False
    ) -> None:
        state = self.hass.states.get(entity_id)
        alarm = maintenance_alarm_state(
            state.state if state else None,
            entity_id.split(".")[0],
            float(
                self.cfg.get(
                    CONF_MAINTENANCE_THRESHOLD, DEFAULT_MAINTENANCE_THRESHOLD
                )
            ),
            self._maintenance_alarm_values(),
        )
        now = dt_util.utcnow().timestamp()
        if self.maintenance.update(entity_id, alarm, now, seed=seed):
            self._persist()
            self.hass.bus.async_fire(
                EVENT_MAINTENANCE_DUE,
                self._event_data(
                    entity_id=entity_id,
                    friendly_name=self._friendly_name(entity_id),
                ),
            )
            self.hass.async_create_task(
                self._async_notify_maintenance(entity_id)
            )
        elif seed:
            self._persist()

    async def _async_notify_maintenance(
        self, entity_id: str, reminder: bool = False
    ) -> None:
        friendly = self._friendly_name(entity_id)
        if friendly.lower().startswith(self.name.lower()):
            message = friendly
        else:
            message = f"{self.name}: {friendly}"
        message += " — manutenzione necessaria"
        if reminder:
            message += " (promemoria)"
        await self._async_notify("🔧", message)

    # -- allarmi frigo/congelatore ---------------------------------------
    @property
    def _is_cold(self) -> bool:
        return self.appliance_type in ("fridge", "freezer")

    def _temperature_c(self) -> float | None:
        entity_id = self._entity(CONF_TEMPERATURE_ENTITY)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        return temperature_to_celsius(
            parse_float(state.state),
            state.attributes.get("unit_of_measurement"),
        )

    def _temp_threshold_c(self) -> float:
        value = self.cfg.get(CONF_TEMP_ALARM_C)
        return float(DEFAULT_TEMP_ALARM_C if value is None else value)

    def _cold_delay_s(self, key: str, default_minutes: float) -> float:
        value = self.cfg.get(key)
        minutes = default_minutes if value is None else float(value)
        return max(minutes, 0.0) * 60

    def _evaluate_cold_alarms(self) -> None:
        """Allarme temperatura/porta con ritardo, una volta per episodio.

        Come prodotti/manutenzione: indipendente dai toggle ciclo,
        usa il servizio notify configurato (vuoto = solo eventi).
        """
        if not self._is_cold:
            return
        before = self.cold_alarms.to_dict()
        if not self.cfg.get(CONF_NOTIFY_COLD_ALARM, True):
            # Spento: dimentica gli episodi, riaccendendolo il
            # ritardo riparte da zero (niente rientri orfani).
            self.cold_alarms.reset(COLD_ALARM_TEMPERATURE)
            self.cold_alarms.reset(COLD_ALARM_DOOR)
        else:
            now = dt_util.utcnow().timestamp()
            if self._entity(CONF_TEMPERATURE_ENTITY):
                event = self.cold_alarms.update(
                    COLD_ALARM_TEMPERATURE,
                    temperature_alarm_state(
                        self._temperature_c(), self._temp_threshold_c()
                    ),
                    now,
                    self._cold_delay_s(
                        CONF_TEMP_ALARM_DELAY,
                        DEFAULT_TEMP_ALARM_DELAY_MINUTES,
                    ),
                )
                if event:
                    self._cold_alarm_event(COLD_ALARM_TEMPERATURE, event)
            else:
                self.cold_alarms.reset(COLD_ALARM_TEMPERATURE)
            if self._entity(CONF_DOOR_ENTITY):
                event = self.cold_alarms.update(
                    COLD_ALARM_DOOR,
                    signal_from_binary(self._state_of(CONF_DOOR_ENTITY)),
                    now,
                    self._cold_delay_s(
                        CONF_DOOR_ALARM_DELAY,
                        DEFAULT_DOOR_ALARM_DELAY_MINUTES,
                    ),
                )
                if event:
                    self._cold_alarm_event(COLD_ALARM_DOOR, event)
            else:
                self.cold_alarms.reset(COLD_ALARM_DOOR)
        if self.cold_alarms.to_dict() != before:
            self._persist()

    def _cold_alarm_event(self, kind: str, event: str) -> None:
        recovered = event == COLD_EVENT_RECOVERED
        self.hass.bus.async_fire(
            EVENT_COLD_ALARM_RECOVERED if recovered else EVENT_COLD_ALARM,
            self._event_data(kind=kind),
        )
        self.hass.async_create_task(
            self._async_notify_cold_alarm(kind, recovered)
        )

    @staticmethod
    def _fmt_c(value: float) -> str:
        return f"{value:.1f}".replace(".", ",") + " °C"

    async def _async_notify_cold_alarm(
        self, kind: str, recovered: bool
    ) -> None:
        if kind == COLD_ALARM_TEMPERATURE:
            temperature = self._temperature_c()
            threshold = self._temp_threshold_c()
            if recovered:
                message = f"{self.name}: temperatura rientrata"
                if temperature is not None:
                    message += (
                        f" ({self._fmt_c(temperature)},"
                        f" soglia {self._fmt_c(threshold)})"
                    )
                message += "."
            else:
                message = f"{self.name}: allarme temperatura"
                if temperature is not None:
                    message += f" {self._fmt_c(temperature)}"
                message += f" sopra la soglia di {self._fmt_c(threshold)}"
                since = self.cold_alarms.since(COLD_ALARM_TEMPERATURE)
                if since is not None:
                    minutes = round(
                        (dt_util.utcnow().timestamp() - since) / 60
                    )
                    if minutes >= 1:
                        message += f" da {minutes} min"
                message += "."
        elif recovered:
            message = f"{self.name}: porta richiusa."
        else:
            message = f"{self.name}: porta aperta"
            since = self.cold_alarms.since(COLD_ALARM_DOOR)
            if since is not None:
                minutes = round((dt_util.utcnow().timestamp() - since) / 60)
                if minutes >= 1:
                    message += f" da {minutes} min"
            message += "."
        await self._async_notify("✅" if recovered else "⚠️", message)


    # -- allarmi addolcitore / pompa risalita ---------------------------
    @property
    def _is_utility(self) -> bool:
        return self.appliance_type in ("water_softener", "sewage_pump")

    def _salt_level_pct(self) -> float | None:
        return parse_float(self._state_of(CONF_SALT_LEVEL_ENTITY))

    def _utility_value(self, key: str, default: float) -> float:
        value = self.cfg.get(key)
        return default if value is None else float(value)

    def _evaluate_utility_alarms(self, seed: bool = False) -> None:
        if not self._is_utility:
            return
        before = (self.utility_alarms.to_dict(), list(self.pump_starts))
        now = dt_util.utcnow().timestamp()
        if not self.cfg.get(CONF_NOTIFY_UTILITY_ALARM, True):
            for kind in ("salt_low", "pump_long_run", "pump_frequent_starts"):
                self.utility_alarms.reset(kind)
        elif self.appliance_type == "water_softener":
            if self._entity(CONF_SALT_LEVEL_ENTITY):
                event = self.utility_alarms.update(
                    "salt_low",
                    salt_alarm_state(
                        self._salt_level_pct(),
                        self._utility_value(
                            CONF_SALT_ALARM_PCT, DEFAULT_SALT_ALARM_PCT
                        ),
                    ),
                    now,
                    0,
                )
                if event and not seed:
                    self._utility_alarm_event("salt_low", event)
                elif event and seed:
                    # Gia' basso all'avvio: segna notificato senza spam.
                    pass
            else:
                self.utility_alarms.reset("salt_low")
        else:
            signal = self._signal()
            if signal is True and self._pump_signal is False and not seed:
                self.pump_starts.append(now)
            if signal is not None:
                self._pump_signal = signal
            self.pump_starts = prune_starts(self.pump_starts, now)
            long_minutes = self._utility_value(
                CONF_PUMP_LONG_RUN_MINUTES, DEFAULT_PUMP_LONG_RUN_MINUTES
            )
            event = self.utility_alarms.update(
                "pump_long_run", signal, now, max(long_minutes, 0) * 60
            )
            if event:
                self._utility_alarm_event("pump_long_run", event)
            max_starts = self._utility_value(
                CONF_PUMP_MAX_STARTS_HOUR, DEFAULT_PUMP_MAX_STARTS_HOUR
            )
            frequent = (
                len(self.pump_starts) > max_starts if max_starts > 0 else False
            )
            event = self.utility_alarms.update(
                "pump_frequent_starts", frequent, now, 0
            )
            if event:
                self._utility_alarm_event("pump_frequent_starts", event)
        if (self.utility_alarms.to_dict(), list(self.pump_starts)) != before:
            self._persist()
            self._notify_listeners()

    def _utility_alarm_event(self, kind: str, event: str) -> None:
        recovered = event == COLD_EVENT_RECOVERED
        self.hass.bus.async_fire(
            EVENT_UTILITY_ALARM_RECOVERED if recovered else EVENT_UTILITY_ALARM,
            self._event_data(kind=kind),
        )
        self.hass.async_create_task(
            self._async_notify_utility_alarm(kind, recovered)
        )

    async def _async_notify_utility_alarm(
        self, kind: str, recovered: bool
    ) -> None:
        if kind == "salt_low":
            level = self._salt_level_pct()
            threshold = self._utility_value(
                CONF_SALT_ALARM_PCT, DEFAULT_SALT_ALARM_PCT
            )
            message = (
                f"{self.name}: livello sale rientrato"
                if recovered
                else f"{self.name}: sale da rabboccare"
            )
            if level is not None:
                message += f" ({level:.0f}%, soglia {threshold:.0f}%)"
            message += "."
        elif kind == "pump_long_run":
            message = (
                f"{self.name}: marcia terminata."
                if recovered
                else f"{self.name}: in marcia da troppo tempo."
            )
        else:
            message = (
                f"{self.name}: avviamenti rientrati nella norma."
                if recovered
                else f"{self.name}: avviamenti troppo frequenti "
                f"({len(self.pump_starts)} nell'ultima ora)."
            )
        await self._async_notify("✅" if recovered else "⚠️", message)

    # -- allarme sensore offline (v0.5.0) --------------------------------
    def _evaluate_offline(self) -> None:
        """Sensore offline/unavailable oltre il ritardo: allarme+rientro.

        Opt-in per elettrodomestico (critico pompa risalita/
        salvamotore, frigo, freezer). Ritardo: per-elettrodomestico,
        altrimenti globale voce Casa, altrimenti default 15 min.
        Allo startup il ritardo parte dalla prima valutazione:
        niente falsi allarmi finche' le sorgenti ripopolano gli
        stati, ma un sensore che non torna allarma dopo il ritardo.
        Usa il servizio notify configurato (vuoto = solo eventi e
        binary_sensor problema).
        """
        before = self.offline.to_dict()
        if not self.offline_alarm_enabled:
            self.offline.states = {}
        else:
            entities = self.offline_entities
            self.offline.prune(entities)
            delay_s = effective_offline_delay_s(
                self.cfg.get(CONF_OFFLINE_DELAY_MINUTES),
                self._home_cfg().get(CONF_OFFLINE_DEFAULT_DELAY_MINUTES),
                DEFAULT_OFFLINE_DELAY_MINUTES,
            )
            now = dt_util.utcnow().timestamp()
            for entity_id in entities:
                state = self.hass.states.get(entity_id)
                event = self.offline.update(
                    entity_id,
                    is_offline_state(state.state if state else None),
                    now,
                    delay_s,
                )
                if event:
                    self._offline_event(entity_id, event)
        if self.offline.to_dict() != before:
            self._persist()
            self._notify_listeners()

    def _offline_event(self, entity_id: str, event: str) -> None:
        recovered = event == OFFLINE_EVENT_RECOVERED
        self.hass.bus.async_fire(
            EVENT_SENSOR_RECOVERED if recovered else EVENT_SENSOR_OFFLINE,
            self._event_data(
                entity_id=entity_id,
                friendly_name=self._friendly_name(entity_id),
            ),
        )
        self.hass.async_create_task(
            self._async_notify_offline(entity_id, recovered)
        )

    async def _async_notify_offline(
        self, entity_id: str, recovered: bool
    ) -> None:
        friendly = self._friendly_name(entity_id)
        if recovered:
            message = f"{self.name}: sensore rientrato ({friendly})."
        else:
            message = f"{self.name}: sensore offline ({friendly})"
            since = self.offline.since(entity_id)
            if since is not None:
                minutes = round(
                    (dt_util.utcnow().timestamp() - since) / 60
                )
                if minutes >= 1:
                    message += f" da {minutes} min"
            message += "."
        await self._async_notify("✅" if recovered else "⚠️", message)

    # -- manutenzioni a intervallo (v0.5.0) ------------------------------
    def _evaluate_maintenance_tasks(self) -> None:
        """Scadenze manutenzione: notifica + promemoria 24h.

        Indipendente dai sensori manutenzione della macchina:
        intervallo in giorni dall'ultima esecuzione segnata col
        pulsante dedicato (persistente). Servizio notify quello
        configurato, vuoto di default = solo eventi/sensori.
        """
        tasks = self.maintenance_tasks
        before = self.maintenance_tasks_tracker.to_dict()
        self.maintenance_tasks_tracker.prune([task.slot for task in tasks])
        now = dt_util.utcnow().timestamp()
        total = self.tracker.total_cycles
        for task in tasks:
            if self.maintenance_tasks_tracker.evaluate(task, now, total):
                self.hass.bus.async_fire(
                    EVENT_MAINTENANCE_TASK_DUE,
                    self._event_data(
                        task=task.name,
                        slot=task.slot,
                        interval_days=task.interval_days,
                        interval_cycles=task.interval_cycles,
                        due_reason=(
                            self.maintenance_tasks_tracker.due_reason(
                                task, now, total
                            )
                        ),
                        cycles_since=(
                            self.maintenance_tasks_tracker.cycles_since(
                                task, now, total
                            )
                        ),
                        total_cycles=total,
                    ),
                )
                if self.cfg.get(CONF_MAINTENANCE_REMINDER_NOTIFY, True):
                    self.hass.async_create_task(
                        self._async_notify_maintenance_task(task)
                    )
        if self.maintenance_tasks_tracker.to_dict() != before:
            self._persist()
            self._notify_listeners()

    async def _async_notify_maintenance_task(self, task) -> None:
        intervals = []
        if task.interval_days > 0:
            intervals.append(f"ogni {task.interval_days:g} giorni")
        if task.interval_cycles > 0:
            intervals.append(f"ogni {task.interval_cycles} cicli")
        message = (
            f"{self.name}: manutenzione scaduta — {task.name} "
            f"({' o '.join(intervals)}). "
            "Segnala fatta dal pulsante dedicato."
        )
        await self._async_notify("🔧", message)
