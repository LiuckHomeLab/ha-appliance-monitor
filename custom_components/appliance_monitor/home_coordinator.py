"""Coordinator Casa: gestione carichi automatica con notifiche.

Osserva il sensore potenza totale casa e, sopra soglia per abbastanza
tempo, mette in pausa gli elettrodomestici pausabili in funzione
partendo dalla priorita' piu' bassa; sotto soglia li riprende in
ordine inverso. Riusa pause_entity/start_entity di ciascun
elettrodomestico e rispetta remote_control_entity.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta

from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_CLIMATE_ENTITY,
    CONF_ENTRY_KIND,
    CONF_HOME_POWER_ENTITY,
    CONF_LOAD_LOG_SIZE,
    DEFAULT_LOAD_LOG_SIZE,
    CONF_LOAD_PAUSABLE,
    CONF_LOAD_PRIORITY,
    CONF_MAX_POWER_W,
    CONF_NAME,
    CONF_NOTIFY_SERVICE,
    CONF_OVER_MINUTES,
    CONF_PAUSE_ENTITY,
    CONF_POWER_ENTITY,
    CONF_REMOTE_CONTROL_ENTITY,
    CONF_START_ENTITY,
    CONF_THRESHOLD_PCT,
    CONF_TYPICAL_POWER_W,
    CONF_UNDER_MINUTES,
    CLIMATE_MIN_OFF_MINUTES,
    CLIMATE_MIN_ON_MINUTES,
    MAX_CLIMATE_LOADS,
    DEFAULT_LOAD_PRIORITY,
    DEFAULT_MAX_POWER_W,
    DEFAULT_OVER_MINUTES,
    DEFAULT_THRESHOLD_PCT,
    DEFAULT_UNDER_MINUTES,
    DOMAIN,
    ENTRY_KIND_CLIMATE,
    ENTRY_KIND_HOME,
    EVENT_LOAD_PAUSED,
    EVENT_LOAD_RESUMED,
    STATE_RUNNING,
    STATE_SCHEDULED,
    TYPE_ICONS,
)
from .cycle import parse_float
from .load import (
    ACTION_PAUSE,
    DECISION_FAILED,
    DECISION_OVERRIDE,
    DECISION_PAUSE,
    DECISION_RESUME,
    DECISION_STOP,
    REASON_COMMAND_FAILED,
    REASON_MANUAL_RESTART,
    REASON_OVER_THRESHOLD,
    REASON_STOP_LAST_RESORT,
    REASON_UNDER_THRESHOLD,
    DecisionLog,
    LoadCandidate,
    LoadManager,
    build_climate_load_configs,
    climate_entry_config,
    climate_migration_plan,
    climate_restore_calls,
    climate_saved_state,
    is_climate_running,
    normalize_power_w,
)

_LOGGER = logging.getLogger(__name__)
STORAGE_VERSION = 1


class HomeCoordinator:
    """Stato della gestione carichi di casa."""

    is_home = True

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.cfg = {**entry.data, **entry.options}
        self.name: str = self.cfg.get(CONF_NAME) or entry.title or "Casa"
        self.slug = "casa"
        self.appliance_type = "home"
        self.manager = LoadManager(
            max_power_w=float(self.cfg.get(CONF_MAX_POWER_W, DEFAULT_MAX_POWER_W)),
            threshold_pct=float(
                self.cfg.get(CONF_THRESHOLD_PCT, DEFAULT_THRESHOLD_PCT)
            ),
            over_minutes=float(self.cfg.get(CONF_OVER_MINUTES, DEFAULT_OVER_MINUTES)),
            under_minutes=float(
                self.cfg.get(CONF_UNDER_MINUTES, DEFAULT_UNDER_MINUTES)
            ),
        )
        self._store: Store = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.home.{entry.entry_id}"
        )
        self.decision_log = DecisionLog(
            max_size=int(
                self.cfg.get(CONF_LOAD_LOG_SIZE, DEFAULT_LOAD_LOG_SIZE)
                or DEFAULT_LOAD_LOG_SIZE
            )
        )
        self._listeners: list[Callable[[], None]] = []
        self._unsub: list[Callable[[], None]] = []

    @property
    def power_entity(self) -> str | None:
        return self.cfg.get(CONF_HOME_POWER_ENTITY) or None

    @property
    def power_w(self) -> float | None:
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
        if unit.lower() == "kw":
            value *= 1000.0
        return value

    def _appliances(self) -> list:
        return [
            coord
            for coord in self.hass.data.get(DOMAIN, {}).values()
            if not getattr(coord, "is_home", False)
            and not getattr(coord, "is_climate", False)
        ]

    def _climates(self) -> list:
        return [
            coord
            for coord in self.hass.data.get(DOMAIN, {}).values()
            if getattr(coord, "is_climate", False)
        ]

    def _climate_entry_entity_ids(self) -> set[str]:
        """Entita' climate con entry propria (anche non ancora caricata)."""
        result = set()
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            cfg = {**entry.data, **entry.options}
            if cfg.get(CONF_ENTRY_KIND) == ENTRY_KIND_CLIMATE and cfg.get(
                CONF_CLIMATE_ENTITY
            ):
                result.add(cfg[CONF_CLIMATE_ENTITY])
        return result

    def candidates(self) -> list[LoadCandidate]:
        result = []
        for coord in self._appliances():
            cfg = coord.cfg
            remote = cfg.get(CONF_REMOTE_CONTROL_ENTITY)
            remote_ok = True
            if remote:
                state = self.hass.states.get(remote)
                remote_ok = state is not None and state.state == "on"
            result.append(
                LoadCandidate(
                    entry_id=coord.entry.entry_id,
                    name=coord.name,
                    priority=int(cfg.get(CONF_LOAD_PRIORITY, DEFAULT_LOAD_PRIORITY)),
                    running=coord.tracker.state == STATE_RUNNING,
                    scheduled=coord.tracker.state == STATE_SCHEDULED,
                    pausable=bool(cfg.get(CONF_LOAD_PAUSABLE)),
                    remote_ok=remote_ok,
                    has_pause_command=bool(cfg.get(CONF_PAUSE_ENTITY)),
                    has_resume_command=self._command_available(
                        cfg.get(CONF_START_ENTITY)
                    ),
                    typical_power_w=(
                        float(cfg[CONF_TYPICAL_POWER_W])
                        if cfg.get(CONF_TYPICAL_POWER_W)
                        else None
                    ),
                    power_entity=cfg.get(CONF_POWER_ENTITY) or None,
                    current_draw_w=self._appliance_draw_w(
                        cfg.get(CONF_POWER_ENTITY)
                    ),
                    appliance_type=coord.appliance_type,
                    icon=TYPE_ICONS.get(
                        coord.appliance_type, "mdi:power-plug"
                    ),
                )
            )
        result.extend(self._climate_candidates())
        return result

    def _climate_candidates(self) -> list[LoadCandidate]:
        """Climatizzatori: entry proprie + slot legacy non migrati.

        Uno slot la cui entita' ha gia' una entry clima viene ignorato
        (niente duplicati durante/dopo la migrazione v0.4.23).
        """
        result = []
        configs = []
        for coord in self._climates():
            cfg = climate_entry_config(
                coord.cfg, coord.entry.entry_id, coord.name
            )
            if cfg:
                configs.append(cfg)
        for slot in build_climate_load_configs(
            self.cfg, MAX_CLIMATE_LOADS,
            exclude_entity_ids=self._climate_entry_entity_ids(),
        ):
            slot = {**slot, "name": None, "pausable": True}
            configs.append(slot)
        for slot in configs:
            entity_id = slot["entity_id"]
            state = self.hass.states.get(entity_id)
            available = state is not None and state.state not in (
                "unavailable", "unknown",
            )
            name = slot.get("name") or (
                state.attributes.get("friendly_name")
                if state is not None
                else None
            ) or entity_id
            result.append(
                LoadCandidate(
                    entry_id=slot["entry_id"],
                    name=name,
                    priority=slot["priority"],
                    running=available and is_climate_running(state.state),
                    pausable=slot.get("pausable", True),
                    remote_ok=True,
                    has_pause_command=available,
                    has_resume_command=available,
                    typical_power_w=slot["typical_power_w"],
                    power_entity=slot["power_entity"],
                    current_draw_w=self._appliance_draw_w(
                        slot["power_entity"]
                    ),
                    kind="climate",
                    appliance_type="climate",
                    icon=TYPE_ICONS["climate"],
                    entity_id=entity_id,
                    min_off_minutes=CLIMATE_MIN_OFF_MINUTES,
                    min_on_minutes=CLIMATE_MIN_ON_MINUTES,
                    drop_if_running_while_paused=True,
                )
            )
        return result

    def _appliance_draw_w(self, entity_id: str | None) -> float | None:
        """Consumo istantaneo elettrodomestico in W, o None."""
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        return normalize_power_w(
            state.state, state.attributes.get("unit_of_measurement")
        )

    def _command_available(self, entity_id: str | None) -> bool:
        if not entity_id:
            return False
        state = self.hass.states.get(entity_id)
        return state is not None and state.state not in ("unavailable", "unknown")

    @property
    def loads_status(self) -> list[dict]:
        paused = self.manager.paused
        result = []
        for c in sorted(self.candidates(), key=lambda c: (c.priority, c.name)):
            info = self.manager.paused_info.get(c.entry_id)
            estimated = (
                info.estimated_draw_w if info else None
            ) or c.typical_power_w
            result.append(
                {
                    "entry_id": c.entry_id,
                    "name": c.name,
                    "priority": c.priority,
                    "running": c.running,
                    "scheduled": c.scheduled,
                    "pausable": c.pausable,
                    "paused_by_load_manager": c.entry_id in paused,
                    "remote_ok": c.remote_ok,
                    "can_pause": c.can_pause,
                    "has_resume_command": c.has_resume_command,
                    "typical_power_w": c.typical_power_w,
                    "power_entity": c.power_entity,
                    "current_draw_w": (
                        round(c.current_draw_w)
                        if c.current_draw_w is not None
                        else None
                    ),
                    "estimated_draw_w": estimated,
                    "estimate_source": (
                        info.estimate_source
                        if info and info.estimate_source
                        else (
                            "typical"
                            if c.entry_id in paused and c.typical_power_w
                            else None
                        )
                    ),
                    "paused_at": info.paused_at if info else None,
                    "kind": c.kind,
                    "appliance_type": c.appliance_type,
                    "icon": c.icon,
                    "entity_id": c.entity_id,
                    "resume_below_w": (
                        round(self.manager.threshold_w - estimated)
                        if estimated
                        else None
                    ),
                }
            )
        return result

    def _persist(self) -> None:
        self.hass.async_create_task(
            self._store.async_save(
                {
                    "manager": self.manager.to_dict(),
                    "decision_log": self.decision_log.to_dict(),
                }
            )
        )

    async def async_start(self) -> None:
        stored = await self._store.async_load() or {}
        # Formato v0.5.0 {"manager": ..., "decision_log": ...};
        # il vecchio formato piatto (solo manager) resta leggibile.
        manager_data = stored.get("manager", stored)
        self.decision_log = DecisionLog.from_dict(
            stored.get("decision_log"),
            max_size=self.decision_log.max_size,
        )
        self.manager = LoadManager.from_dict(
            manager_data,
            max_power_w=self.manager.max_power_w,
            threshold_pct=self.manager.threshold_pct,
            over_minutes=self.manager.over_minutes,
            under_minutes=self.manager.under_minutes,
        )
        if self.power_entity:
            self._unsub.append(
                async_track_state_change_event(
                    self.hass, [self.power_entity], self._handle_change
                )
            )
        self._unsub.append(
            async_track_time_interval(
                self.hass, self._handle_tick, timedelta(seconds=15)
            )
        )
        self._remap_legacy_paused()
        # Migrazione slot clima v0.4.21 -> entry proprie (una volta:
        # dopo l'import gli slot vengono azzerati dalle opzioni Casa).
        if climate_migration_plan(
            self.cfg, self._climate_entry_entity_ids(), MAX_CLIMATE_LOADS
        ):
            self.hass.async_create_task(self._async_migrate_climate_slots())

    def _remap_legacy_paused(self) -> None:
        """Chiave pausati slot "climate:<entity>" -> nuovo entry_id."""
        mapping = {}
        for entry in self.hass.config_entries.async_entries(DOMAIN):
            cfg = {**entry.data, **entry.options}
            if cfg.get(CONF_ENTRY_KIND) == ENTRY_KIND_CLIMATE and cfg.get(
                CONF_CLIMATE_ENTITY
            ):
                mapping[f"climate:{cfg[CONF_CLIMATE_ENTITY]}"] = entry.entry_id
        if mapping and self.manager.remap_paused(mapping):
            self._persist()

    async def _async_migrate_climate_slots(self) -> None:
        """Importa gli slot clima Casa come entry climatizzatore.

        Se l'import fallisce gli slot restano attivi come prima
        (fallback senza duplicati). A migrazione riuscita gli slot
        vengono azzerati nelle opzioni Casa.
        """
        plan = climate_migration_plan(
            self.cfg, self._climate_entry_entity_ids(), MAX_CLIMATE_LOADS
        )
        migrated = False
        for slot in plan:
            entity_id = slot["entity_id"]
            state = self.hass.states.get(entity_id)
            name = (
                state.attributes.get("friendly_name") if state else None
            ) or entity_id.split(".", 1)[-1].replace("_", " ").title()
            data = {
                CONF_NAME: name,
                CONF_CLIMATE_ENTITY: entity_id,
                CONF_LOAD_PAUSABLE: slot["pausable"],
                "load_priority": slot["priority"],
                CONF_TYPICAL_POWER_W: slot["typical_power_w"],
            }
            if slot["power_entity"]:
                data[CONF_POWER_ENTITY] = slot["power_entity"]
            try:
                result = await self.hass.config_entries.flow.async_init(
                    DOMAIN,
                    context={"source": SOURCE_IMPORT},
                    data=data,
                )
            except Exception:  # noqa: BLE001
                _LOGGER.exception(
                    "Migrazione slot clima %s fallita, slot mantenuto",
                    entity_id,
                )
                continue
            if result.get("type") == "create_entry":
                migrated = True
                _LOGGER.info(
                    "Climatizzatore %s migrato da slot Casa a entry propria",
                    entity_id,
                )
            else:
                _LOGGER.warning(
                    "Migrazione slot clima %s non completata: %s",
                    entity_id, result.get("reason") or result.get("type"),
                )
        self._remap_legacy_paused()
        if migrated:
            # Azzera gli slot legacy: le entry clima sono la fonte.
            options = dict(self.entry.options)
            for index in range(1, MAX_CLIMATE_LOADS + 1):
                options[f"climate_{index}_entity"] = None
                options[f"climate_{index}_power_entity"] = None
            self.cfg = {**self.entry.data, **options}
            self.hass.config_entries.async_update_entry(
                self.entry, options=options
            )
        self._notify_listeners()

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

    @callback
    def _handle_change(self, _event: Event) -> None:
        self._evaluate()

    @callback
    def _handle_tick(self, _now) -> None:
        self._evaluate()

    def _evaluate(self) -> None:
        self._remap_legacy_paused()
        candidates = self.candidates()
        now = dt_util.utcnow().timestamp()
        self.manager.forget_missing({c.entry_id for c in candidates})
        self.manager.forget_stopped(candidates)
        dropped = self.manager.forget_manual_overrides(candidates, now)
        for entry_id in dropped:
            candidate = next(
                (c for c in candidates if c.entry_id == entry_id), None
            )
            self.decision_log.record(
                DECISION_OVERRIDE,
                REASON_MANUAL_RESTART,
                now,
                entry_id=entry_id,
                name=candidate.name if candidate else entry_id,
                power_w=self.power_w,
                threshold_w=self.manager.threshold_w,
                priority=candidate.priority if candidate else None,
            )
        if dropped:
            _LOGGER.info(
                "Clima riacceso a mano, fuori dalla gestione carichi: %s",
                ", ".join(dropped),
            )
            self._persist()
        estimates_before = {
            entry_id: (info.estimated_draw_w, info.estimate_source)
            for entry_id, info in self.manager.paused_info.items()
        }
        saved_before = {
            entry_id: info.saved_state
            for entry_id, info in self.manager.paused_info.items()
        }
        action = self.manager.update(self.power_w, now, candidates)
        if action is not None:
            kind, target = action
            self.hass.async_create_task(
                self._async_act(
                    kind, target, estimates_before.get(target.entry_id),
                    saved_before.get(target.entry_id),
                )
            )
            self._persist()
        self._notify_listeners()

    def _record_decision(
        self, action: str, reason: str, target: LoadCandidate,
        estimated_draw_w=None, estimate_source=None,
    ) -> None:
        self.decision_log.record(
            action,
            reason,
            dt_util.utcnow().timestamp(),
            entry_id=target.entry_id,
            name=target.name,
            power_w=self.power_w,
            threshold_w=self.manager.threshold_w,
            estimated_draw_w=(
                estimated_draw_w
                if estimated_draw_w is not None
                else target.typical_power_w
            ),
            estimate_source=estimate_source,
            priority=target.priority,
        )
        self._persist()

    async def _async_act(
        self, kind: str, target: LoadCandidate, estimated_before=None,
        saved_state=None,
    ) -> None:
        if target.kind == "climate":
            ok = await self._async_act_climate(kind, target, saved_state)
            if not ok:
                self._record_decision(
                    DECISION_FAILED, REASON_COMMAND_FAILED, target
                )
                return
        else:
            coord = self.hass.data.get(DOMAIN, {}).get(target.entry_id)
            if coord is None:
                self._record_decision(
                    DECISION_FAILED, REASON_COMMAND_FAILED, target
                )
                return
            entity_id = coord.cfg.get(
                CONF_PAUSE_ENTITY if kind == ACTION_PAUSE else CONF_START_ENTITY
            )
            if not entity_id:
                self._record_decision(
                    DECISION_FAILED, REASON_COMMAND_FAILED, target
                )
                return
            domain = entity_id.split(".")[0]
            if domain == "button":
                service = ("button", "press")
            elif kind == ACTION_PAUSE:
                service = ("switch", "toggle")
            else:
                service = ("switch", "turn_on")
            try:
                await self.hass.services.async_call(
                    service[0], service[1], {"entity_id": entity_id},
                    blocking=False,
                )
            except Exception:  # noqa: BLE001
                _LOGGER.exception(
                    "Comando gestione carichi fallito per %s", target.name
                )
                self._record_decision(
                    DECISION_FAILED, REASON_COMMAND_FAILED, target
                )
                return
        power = self.power_w
        threshold = self.manager.threshold_w
        info = self.manager.paused_info.get(target.entry_id)
        before_w, before_source = estimated_before or (None, None)
        estimated = before_w or (info.estimated_draw_w if info else None) or target.typical_power_w
        source = before_source or (info.estimate_source if info else None)
        # In ripresa l'info e' gia' stata rimossa dal manager.
        if estimated and source == "sensore":
            est_txt = f" ({estimated:.0f} W misurati)"
        elif estimated:
            est_txt = f" (~{estimated:.0f} W stimati)"
        else:
            est_txt = "" 
        power_txt = f"{power / 1000:.2f} kW" if power is not None else "?"
        if kind == ACTION_PAUSE:
            icon = "⏸️"
            verb = "in pausa automatica" if target.has_resume_command else "arrestata automaticamente (ultima risorsa, ciclo da riavviare a mano)"
            message = (
                f"{target.name} {verb}{est_txt}: potenza casa {power_txt} "
                f"sopra la soglia di {threshold / 1000:.2f} kW "
                f"({self.manager.threshold_pct:.0f}% di "
                f"{self.manager.max_power_w / 1000:.1f} kW)."
            )
            event = EVENT_LOAD_PAUSED
        else:
            icon = "▶️"
            message = (
                f"{target.name} ripreso{est_txt}: potenza casa {power_txt} "
                f"sotto la soglia di {threshold / 1000:.2f} kW"
                + (
                    f", con margine per i suoi "
                    f"{'' if source == 'sensore' else '~'}{estimated:.0f} W."
                    if estimated
                    else "."
                )
            )
            event = EVENT_LOAD_RESUMED
        # Storico decisioni: pausa vs arresto ultima risorsa (nessun
        # comando di ripresa) distinti, con motivo e numeri.
        if kind == ACTION_PAUSE and not target.has_resume_command:
            decision_action, decision_reason = (
                DECISION_STOP, REASON_STOP_LAST_RESORT,
            )
        elif kind == ACTION_PAUSE:
            decision_action, decision_reason = (
                DECISION_PAUSE, REASON_OVER_THRESHOLD,
            )
        else:
            decision_action, decision_reason = (
                DECISION_RESUME, REASON_UNDER_THRESHOLD,
            )
        self._record_decision(
            decision_action, decision_reason, target,
            estimated_draw_w=estimated, estimate_source=source,
        )
        self.hass.bus.async_fire(
            event,
            {
                "action": decision_action,
                "reason": decision_reason,
                "name": target.name,
                "entry_id": target.entry_id,
                "kind": target.kind,
                "entity_id": target.entity_id,
                "priority": target.priority,
                "power_w": power,
                "estimated_draw_w": estimated,
                "estimate_source": source,
                "threshold_w": threshold,
                "max_power_w": self.manager.max_power_w,
            },
        )
        await self._async_notify(icon, target.name, message)
        self._notify_listeners()

    async def _async_act_climate(
        self, kind: str, target: LoadCandidate, saved_state=None
    ) -> bool:
        """Pausa clima = spegni salvando stato; ripresa = ripristina."""
        entity_id = target.entity_id
        if not entity_id:
            return False
        try:
            if kind == ACTION_PAUSE:
                state = self.hass.states.get(entity_id)
                if state is not None and is_climate_running(state.state):
                    info = self.manager.paused_info.get(target.entry_id)
                    if info is not None:
                        info.saved_state = climate_saved_state(
                            state.state, state.attributes
                        )
                        self._persist()
                await self.hass.services.async_call(
                    "climate", "set_hvac_mode",
                    {"entity_id": entity_id, "hvac_mode": "off"},
                    blocking=False,
                )
            else:
                calls = climate_restore_calls(saved_state)
                if not calls:
                    _LOGGER.warning(
                        "Ripresa clima %s senza stato salvato: salto",
                        target.name,
                    )
                    return False
                for service, data in calls:
                    await self.hass.services.async_call(
                        "climate", service,
                        {"entity_id": entity_id, **data},
                        blocking=False,
                    )
        except Exception:  # noqa: BLE001
            _LOGGER.exception(
                "Comando clima gestione carichi fallito per %s", target.name
            )
            return False
        return True

    async def _async_notify(self, icon: str, name: str, message: str) -> None:
        service = (self.cfg.get(CONF_NOTIFY_SERVICE) or "").strip()
        if "." not in service:
            return
        domain, _, svc = service.partition(".")
        try:
            await self.hass.services.async_call(
                domain,
                svc,
                {"title": f"{icon} {name}", "message": message},
                blocking=False,
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Notifica gestione carichi fallita")
