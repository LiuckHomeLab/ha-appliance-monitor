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

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.event import (
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

from .const import (
    CONF_ENTRY_KIND,
    CONF_HOME_POWER_ENTITY,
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
    DEFAULT_LOAD_PRIORITY,
    DEFAULT_MAX_POWER_W,
    DEFAULT_OVER_MINUTES,
    DEFAULT_THRESHOLD_PCT,
    DEFAULT_UNDER_MINUTES,
    DOMAIN,
    ENTRY_KIND_HOME,
    EVENT_LOAD_PAUSED,
    EVENT_LOAD_RESUMED,
    STATE_RUNNING,
)
from .cycle import parse_float
from .load import ACTION_PAUSE, LoadCandidate, LoadManager, normalize_power_w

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
        ]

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
                    "resume_below_w": (
                        round(self.manager.threshold_w - estimated)
                        if estimated
                        else None
                    ),
                }
            )
        return result

    async def async_start(self) -> None:
        stored = await self._store.async_load() or {}
        self.manager = LoadManager.from_dict(
            stored,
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
        candidates = self.candidates()
        self.manager.forget_missing({c.entry_id for c in candidates})
        self.manager.forget_stopped(candidates)
        estimates_before = {
            entry_id: (info.estimated_draw_w, info.estimate_source)
            for entry_id, info in self.manager.paused_info.items()
        }
        action = self.manager.update(
            self.power_w, dt_util.utcnow().timestamp(), candidates
        )
        if action is not None:
            kind, target = action
            self.hass.async_create_task(
                self._async_act(
                    kind, target, estimates_before.get(target.entry_id)
                )
            )
            self.hass.async_create_task(
                self._store.async_save(self.manager.to_dict())
            )
        self._notify_listeners()

    async def _async_act(self, kind: str, target: LoadCandidate, estimated_before=None) -> None:
        coord = self.hass.data.get(DOMAIN, {}).get(target.entry_id)
        if coord is None:
            return
        entity_id = coord.cfg.get(
            CONF_PAUSE_ENTITY if kind == ACTION_PAUSE else CONF_START_ENTITY
        )
        if not entity_id:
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
                service[0], service[1], {"entity_id": entity_id}, blocking=False
            )
        except Exception:  # noqa: BLE001
            _LOGGER.exception("Comando gestione carichi fallito per %s", target.name)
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
        self.hass.bus.async_fire(
            event,
            {
                "name": target.name,
                "entry_id": target.entry_id,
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
