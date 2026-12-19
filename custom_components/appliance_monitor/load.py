"""Logica pura gestione carichi (load management), senza Home Assistant.

La potenza totale casa viene confrontata con una soglia (percentuale
della potenza massima del contatore). Sopra soglia per abbastanza
tempo si mette in pausa l'elettrodomestico pausabile in funzione con
priorita' piu' bassa (numero piu' alto = meno importante: priorita' 1
e' il piu' importante e si pausa per ultimo). Sotto soglia per
abbastanza tempo si riprende in ordine inverso, uno alla volta, ma
solo se potenza attuale + consumo stimato dell'elettrodomestico in
pausa resta sotto soglia (idea Luca 15/12/2026): alla pausa si segna
quanto stava consumando: sensore di consumo istantaneo
dell'elettrodomestico se configurato (misura vera), altrimenti
potenza tipica configurata, altrimenti calo di potenza casa
misurato dopo la pausa (idea Luca 15/12/2026 sera).
"""

from __future__ import annotations

from dataclasses import dataclass, field

ACTION_PAUSE = "pause"
ACTION_RESUME = "resume"


@dataclass
class LoadCandidate:
    """Elettrodomestico candidato alla pausa/ripresa."""

    entry_id: str
    name: str
    priority: int = 100
    running: bool = False
    scheduled: bool = False  # partenza ritardata: non e' un carico attivo
    pausable: bool = False
    remote_ok: bool = True
    has_pause_command: bool = False
    has_resume_command: bool = False
    typical_power_w: float | None = None
    power_entity: str | None = None
    current_draw_w: float | None = None  # lettura sensore, gia' in W
    kind: str = "appliance"  # "appliance" | "climate"
    appliance_type: str = "generic"  # washer/dryer/.../climate
    icon: str = "mdi:power-plug"
    entity_id: str | None = None  # entita' climate, se kind climate
    # Protezione compressore climatizzatori (0 = nessun vincolo).
    min_off_minutes: float = 0.0
    min_on_minutes: float = 0.0
    # True per i clima: se torna in funzione mentre e' in pausa da
    # gestione carichi, l'utente l'ha riacceso a mano: dimenticarlo.
    drop_if_running_while_paused: bool = False

    @property
    def can_pause(self) -> bool:
        return (
            self.pausable
            and self.running
            and self.remote_ok
            and self.has_pause_command
        )

    @property
    def can_resume(self) -> bool:
        return self.remote_ok and self.has_resume_command


def pick_pause(candidates, paused, now=None, resumed_at=None):
    """Priorita' piu' bassa (numero alto) tra pausabili in funzione.

    Anti short-cycle: chi e' appena ripreso (clima, min_on_minutes)
    viene saltato finche' ci sono altri carichi da pausare; se resta
    solo lui, si aspetta che il vincolo scada.
    """
    eligible = [c for c in candidates if c.can_pause and c.entry_id not in paused]
    if now is not None and resumed_at:
        eligible = [
            c for c in eligible
            if not (
                c.min_on_minutes
                and resumed_at.get(c.entry_id) is not None
                and now - resumed_at[c.entry_id] < c.min_on_minutes * 60
            )
        ]
    if not eligible:
        return None
    # A parita' di priorita', ordine alfabetico stabile.
    return sorted(eligible, key=lambda c: (-c.priority, c.name.lower()))[0]


@dataclass
class PausedInfo:
    """Consumo stimato al momento della pausa."""

    estimated_draw_w: float | None = None
    paused_at: float | None = None
    power_before_w: float | None = None
    estimate_source: str | None = None  # "sensore" | "typical" | "drop" | None
    # Clima: stato da ripristinare alla ripresa (hvac_mode, temperatura,
    # preset, ventola, swing), salvato al momento della pausa.
    saved_state: dict | None = None

    def to_dict(self) -> dict:
        return {
            "estimated_draw_w": self.estimated_draw_w,
            "paused_at": self.paused_at,
            "power_before_w": self.power_before_w,
            "estimate_source": self.estimate_source,
            "saved_state": self.saved_state,
        }

    @classmethod
    def from_dict(cls, data) -> "PausedInfo":
        if not isinstance(data, dict):
            return cls()
        return cls(
            estimated_draw_w=data.get("estimated_draw_w"),
            paused_at=data.get("paused_at"),
            power_before_w=data.get("power_before_w"),
            estimate_source=data.get("estimate_source"),
            saved_state=data.get("saved_state"),
        )


def normalize_power_w(value, unit=None):
    """Lettura sensore potenza in W, o None se non valida.

    Accetta W (default) e kW; stati unavailable/unknown/non numerici,
    valori <= 0 o assurdi (> 20 kW per un elettrodomestico) -> None,
    cosi' la gestione carichi ripiega sulla stima.
    """
    if value is None:
        return None
    try:
        watts = float(value)
    except (TypeError, ValueError):
        return None
    if str(unit or "W").strip().lower() in ("kw", "kilowatt", "kilowatts"):
        watts *= 1000.0
    if not (0 < watts <= 20000):
        return None
    return watts


def estimate_from_drop(power_before_w, power_after_w, max_power_w=None):
    """Stima dal calo di potenza casa dopo la pausa, se sensata."""
    if power_before_w is None or power_after_w is None:
        return None
    drop = power_before_w - power_after_w
    if drop < 50:  # troppo piccolo: rumore / altri carichi
        return None
    if max_power_w and drop > max_power_w:
        return None
    return drop


def fits_headroom(power_w, estimated_draw_w, threshold_w) -> bool:
    """True se riprendendo si resta sotto soglia (o stima ignota)."""
    if estimated_draw_w is None or power_w is None:
        return True  # fallback: comportamento precedente
    return power_w + estimated_draw_w < threshold_w


def pick_resume(candidates, paused, power_w=None, threshold_w=None,
                estimates=None, now=None):
    """Ripresa: piu' importante tra i pausati che rientra nel margine.

    estimates: dict entry_id -> PausedInfo (o None). Senza power/
    threshold si comporta come prima (solo priorita').
    """
    eligible = [c for c in candidates if c.entry_id in paused and c.can_resume]
    if not eligible:
        return None
    ordered = sorted(eligible, key=lambda c: (c.priority, c.name.lower()))
    estimates = estimates or {}
    if now is not None:
        # Protezione compressore: niente ripresa prima di min_off.
        ordered = [
            c for c in ordered
            if not (
                c.min_off_minutes
                and estimates.get(c.entry_id) is not None
                and estimates[c.entry_id].paused_at is not None
                and now - estimates[c.entry_id].paused_at
                < c.min_off_minutes * 60
            )
        ]
        if not ordered:
            return None
    if power_w is None or threshold_w is None:
        return ordered[0]
    for c in ordered:
        info = estimates.get(c.entry_id)
        est = info.estimated_draw_w if info else None
        if est is None:
            est = c.typical_power_w
        if fits_headroom(power_w, est, threshold_w):
            return c
    return None


@dataclass
class LoadManager:
    """Macchina a stati con isteresi temporale.

    update() va chiamata a ogni cambio potenza e periodicamente;
    restituisce (azione, candidato) quando e' ora di agire, altrimenti
    None. Dopo ogni azione i timer ripartono: una pausa per episodio
    di sovraccarico prolungato, poi eventualmente la successiva se la
    potenza resta sopra soglia per un altro intervallo pieno.
    """

    max_power_w: float = 4500.0
    threshold_pct: float = 90.0
    over_minutes: float = 2.0
    under_minutes: float = 5.0
    _paused: dict = field(default_factory=dict)
    _resumed_at: dict = field(default_factory=dict)
    _over_since: float | None = None
    _under_since: float | None = None

    @property
    def paused(self) -> set[str]:
        return set(self._paused)

    @paused.setter
    def paused(self, value) -> None:
        if isinstance(value, dict):
            self._paused = {
                k: (v if isinstance(v, PausedInfo) else PausedInfo.from_dict(v))
                for k, v in value.items()
            }
        else:
            self._paused = {entry_id: PausedInfo() for entry_id in (value or [])}

    @property
    def paused_info(self) -> dict:
        return self._paused

    @property
    def threshold_w(self) -> float:
        return self.max_power_w * self.threshold_pct / 100.0

    @property
    def over_threshold(self) -> bool:
        return self._over_since is not None

    def update(
        self,
        power_w: float | None,
        now: float,
        candidates: list[LoadCandidate],
    ) -> tuple[str, LoadCandidate] | None:
        if power_w is None:
            # Sensore assente/non disponibile: nessun timer, nessuna azione.
            self._over_since = None
            self._under_since = None
            return None
        self._measure_drops(power_w, now)
        if power_w > self.threshold_w:
            self._under_since = None
            if self._over_since is None:
                self._over_since = now
                return None
            if now - self._over_since < self.over_minutes * 60:
                return None
            target = pick_pause(
                candidates, self.paused, now=now,
                resumed_at=self._resumed_at,
            )
            # Riparte il conteggio anche senza candidati: niente spam,
            # si riprova dopo un altro intervallo pieno.
            self._over_since = now
            if target is None:
                return None
            measured = normalize_power_w(target.current_draw_w)
            if measured is not None:
                draw, source = measured, "sensore"
            elif target.typical_power_w:
                draw, source = target.typical_power_w, "typical"
            else:
                draw, source = None, None  # stima dal calo, dopo
            self._paused[target.entry_id] = PausedInfo(
                estimated_draw_w=draw,
                paused_at=now,
                power_before_w=power_w,
                estimate_source=source,
            )
            return (ACTION_PAUSE, target)
        # Sotto soglia.
        self._over_since = None
        if not self.paused:
            self._under_since = None
            return None
        if self._under_since is None:
            self._under_since = now
            return None
        if now - self._under_since < self.under_minutes * 60:
            return None
        target = pick_resume(
            candidates, self.paused, power_w=power_w,
            threshold_w=self.threshold_w, estimates=self._paused, now=now,
        )
        if target is None:
            # Nessuno rientra nel margine: non azzerare il timer,
            # ricontrolla al prossimo giro appena cala la potenza.
            return None
        self._under_since = now
        self._paused.pop(target.entry_id, None)
        self._resumed_at[target.entry_id] = now
        return (ACTION_RESUME, target)

    def _measure_drops(self, power_w: float, now: float) -> None:
        """Stima dal calo 30-180s dopo la pausa, se non gia' nota."""
        for info in self._paused.values():
            if info.estimated_draw_w is not None or info.paused_at is None:
                continue
            elapsed = now - info.paused_at
            if 30 <= elapsed <= 180:
                drop = estimate_from_drop(
                    info.power_before_w, power_w, self.max_power_w
                )
                if drop is not None:
                    info.estimated_draw_w = drop
                    info.estimate_source = "drop"

    def remap_paused(self, mapping: dict[str, str]) -> bool:
        """Rinomina chiavi pausati (slot clima -> entry clima).

        Usata nella migrazione v0.4.23: un clima in pausa automatica
        con chiave legacy "climate:<entity>" deve restare riprendibile
        sotto il nuovo entry_id, con stima e stato salvato intatti.
        """
        changed = False
        for old, new in mapping.items():
            if old in self._paused and new not in self._paused:
                self._paused[new] = self._paused.pop(old)
                changed = True
            if old in self._resumed_at and new not in self._resumed_at:
                self._resumed_at[new] = self._resumed_at.pop(old)
                changed = True
        return changed

    def forget_missing(self, known_entry_ids: set[str]) -> None:
        """Dimentica pausati rimossi/riconfigurati."""
        self._paused = {
            k: v for k, v in self._paused.items() if k in known_entry_ids
        }
        self._resumed_at = {
            k: v for k, v in self._resumed_at.items()
            if k in known_entry_ids
        }

    def forget_manual_overrides(
        self, candidates: list[LoadCandidate], now: float,
        grace_seconds: float = 60.0,
    ) -> list[str]:
        """Clima riacceso a mano mentre era in pausa: non combatterlo.

        Grazia iniziale: subito dopo il comando di spegnimento il
        clima puo' risultare ancora acceso per qualche secondo.
        Restituisce gli entry_id dimenticati.
        """
        dropped = []
        for c in candidates:
            info = self._paused.get(c.entry_id)
            if info is None or not c.drop_if_running_while_paused:
                continue
            if not c.running:
                continue
            if info.paused_at is not None and now - info.paused_at < grace_seconds:
                continue
            self._paused.pop(c.entry_id, None)
            self._resumed_at[c.entry_id] = now
            dropped.append(c.entry_id)
        return dropped

    def forget_stopped(self, candidates: list[LoadCandidate]) -> None:
        """Dimentica arrestati senza ripresa (es. lavastoviglie spenta
        come ultima risorsa): non possono riprendere, e restare nel set
        li escluderebbe per sempre dalle azioni future."""
        for c in candidates:
            if c.entry_id in self._paused and not c.running and not c.has_resume_command:
                self._paused.pop(c.entry_id, None)

    def to_dict(self) -> dict:
        return {
            "paused": {
                entry_id: info.to_dict()
                for entry_id, info in sorted(self._paused.items())
            },
            "resumed_at": dict(sorted(self._resumed_at.items())),
        }

    @classmethod
    def from_dict(cls, data: dict | None, **kwargs) -> "LoadManager":
        manager = cls(**kwargs)
        if data:
            paused = data.get("paused") or {}
            # Formato vecchio: lista di entry_id senza stime.
            manager.paused = paused
            manager._resumed_at = dict(data.get("resumed_at") or {})
        return manager


# -- Climatizzatori come carichi (logica pura) ------------------------

def climate_entry_config(cfg: dict, entry_id: str, name: str) -> dict | None:
    """Config carico da una entry climatizzatore (v0.4.23).

    None se manca l'entita' climate. pausable=False resta in lista
    (visibile in card) ma non viene mai pausato automaticamente.
    """
    entity_id = cfg.get("climate_entity") or None
    if not entity_id:
        return None
    priority = cfg.get("load_priority")
    typical = cfg.get("typical_power_w")
    return {
        "entry_id": entry_id,
        "entity_id": entity_id,
        "name": name,
        "priority": int(priority) if priority else 30,
        "typical_power_w": float(typical) if typical else 1200.0,
        "power_entity": cfg.get("power_entity") or None,
        "pausable": cfg.get("load_pausable") is not False,
    }


def climate_migration_plan(cfg: dict, existing_entity_ids, max_slots: int = 4) -> list[dict]:
    """Slot Casa (v0.4.21) da importare come entry clima.

    Esclude gli slot la cui entita' ha gia' una entry clima propria
    (soppressione duplicati) e quelli disabilitati/svuotati: uno slot
    disabilitato viene importato con pausable=False, cosi' la scelta
    dell'utente non si perde nella migrazione.
    """
    existing = set(existing_entity_ids or [])
    plan = []
    for index in range(1, max_slots + 1):
        entity_id = cfg.get(f"climate_{index}_entity") or None
        if not entity_id or entity_id in existing:
            continue
        priority = cfg.get(f"climate_{index}_priority")
        typical = cfg.get(f"climate_{index}_typical_power_w")
        plan.append({
            "entity_id": entity_id,
            "priority": int(priority) if priority else 30,
            "typical_power_w": float(typical) if typical else 1200.0,
            "power_entity": cfg.get(f"climate_{index}_power_entity") or None,
            "pausable": cfg.get(f"climate_{index}_enabled") is not False,
        })
    return plan


def build_climate_load_configs(cfg: dict, max_slots: int = 4, exclude_entity_ids=None) -> list[dict]:
    """Slot climatizzatori attivi dalla config della voce Casa.

    Uno slot e' attivo solo con entita' climate impostata e enabled
    non falso. Svuotare l'entita' nelle opzioni rimuove lo slot
    (il valore salvato diventa None e qui viene scartato).
    """
    exclude = set(exclude_entity_ids or [])
    result = []
    for index in range(1, max_slots + 1):
        entity_id = cfg.get(f"climate_{index}_entity") or None
        if not entity_id or entity_id in exclude:
            continue
        if cfg.get(f"climate_{index}_enabled") is False:
            continue
        priority = cfg.get(f"climate_{index}_priority")
        typical = cfg.get(f"climate_{index}_typical_power_w")
        result.append({
            "entry_id": f"climate:{entity_id}",
            "entity_id": entity_id,
            "priority": int(priority) if priority else 30,
            "typical_power_w": float(typical) if typical else 1200.0,
            "power_entity": cfg.get(f"climate_{index}_power_entity") or None,
        })
    return result


def is_climate_running(hvac_mode) -> bool:
    """In funzione = modo HVAC diverso da off/non disponibile."""
    return bool(hvac_mode) and str(hvac_mode).lower() not in (
        "off", "unavailable", "unknown", "none",
    )


def climate_saved_state(hvac_mode, attributes: dict | None) -> dict:
    """Stato clima da ripristinare alla ripresa."""
    attrs = attributes or {}
    saved = {"hvac_mode": hvac_mode}
    for key in ("temperature", "preset_mode", "fan_mode", "swing_mode"):
        if attrs.get(key) is not None:
            saved[key] = attrs[key]
    return saved


def climate_restore_calls(saved: dict | None) -> list[tuple[str, dict]]:
    """Chiamate climate.* per ripristinare lo stato salvato.

    Restituisce (servizio, dati senza entity_id) in ordine: modo,
    temperatura, preset, ventola, swing. Senza stato salvato o con
    modo off/non valido: nessuna chiamata (non riaccendere a caso).
    """
    if not saved or not is_climate_running(saved.get("hvac_mode")):
        return []
    mode = saved["hvac_mode"]
    calls: list[tuple[str, dict]] = [("set_hvac_mode", {"hvac_mode": mode})]
    if saved.get("temperature") is not None:
        calls.append(("set_temperature", {
            "temperature": saved["temperature"], "hvac_mode": mode,
        }))
    if saved.get("preset_mode") is not None:
        calls.append(("set_preset_mode", {"preset_mode": saved["preset_mode"]}))
    if saved.get("fan_mode") is not None:
        calls.append(("set_fan_mode", {"fan_mode": saved["fan_mode"]}))
    if saved.get("swing_mode") is not None:
        calls.append(("set_swing_mode", {"swing_mode": saved["swing_mode"]}))
    return calls



# -- Storico decisioni gestione carichi (v0.5.0) -----------------------
# Ogni azione (pausa/ripresa/arresto ultima risorsa/override manuale/
# comando fallito) viene registrata con motivo e numeri del momento,
# persistita dalla voce Casa ed esposta negli attributi del sensore
# gestione carichi: cosi' si capisce a posteriori perche' un carico
# e' stato pausato o arrestato. Principio: pausa, non arresto, dove
# possibile; l'arresto compare solo come ultima risorsa (nessun
# comando di ripresa) ed e' marcato come tale nel motivo.

DECISION_PAUSE = "pause"
DECISION_RESUME = "resume"
DECISION_STOP = "stop"
DECISION_OVERRIDE = "manual_override"
DECISION_FAILED = "command_failed"

REASON_OVER_THRESHOLD = "over_threshold"
REASON_STOP_LAST_RESORT = "over_threshold_last_resort_no_resume"
REASON_UNDER_THRESHOLD = "under_threshold_headroom"
REASON_MANUAL_RESTART = "manual_restart_while_paused"
REASON_COMMAND_FAILED = "command_failed"


@dataclass
class DecisionLog:
    """Ultimi N eventi di decisione, dal piu' vecchio al piu' nuovo."""

    max_size: int = 50
    entries: list = field(default_factory=list)

    def record(
        self,
        action: str,
        reason: str,
        now: float,
        entry_id: str | None = None,
        name: str | None = None,
        power_w: float | None = None,
        threshold_w: float | None = None,
        estimated_draw_w: float | None = None,
        estimate_source: str | None = None,
        priority: int | None = None,
    ) -> dict:
        entry = {
            "ts": now,
            "action": action,
            "reason": reason,
            "entry_id": entry_id,
            "name": name,
            "power_w": round(power_w) if power_w is not None else None,
            "threshold_w": (
                round(threshold_w) if threshold_w is not None else None
            ),
            "estimated_draw_w": (
                round(estimated_draw_w)
                if estimated_draw_w is not None
                else None
            ),
            "estimate_source": estimate_source,
            "priority": priority,
        }
        self.entries.append(entry)
        self._trim()
        return entry

    def _trim(self) -> None:
        size = max(int(self.max_size or 0), 0)
        if size and len(self.entries) > size:
            self.entries = self.entries[-size:]

    @property
    def last(self) -> dict | None:
        return self.entries[-1] if self.entries else None

    def to_list(self) -> list:
        """Copia per attributi sensore/diagnostica (vecchio -> nuovo)."""
        return [dict(entry) for entry in self.entries]

    def to_dict(self) -> dict:
        return {"entries": self.to_list()}

    @classmethod
    def from_dict(cls, data, max_size: int = 50) -> "DecisionLog":
        log = cls(max_size=max_size)
        entries = []
        if isinstance(data, dict):
            entries = data.get("entries") or []
        elif isinstance(data, list):
            entries = data
        log.entries = [dict(e) for e in entries if isinstance(e, dict)]
        log._trim()
        return log
