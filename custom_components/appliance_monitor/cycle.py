"""Logica pura di rilevamento ciclo, testabile senza Home Assistant.

La macchina a stati riceve un segnale booleano "in funzione" (o None se
ignoto) derivato, in ordine di priorita', da:

1. binary_sensor "in esecuzione" (il caso di Luca con SmartThings);
2. sensore di stato testuale mappato sui valori configurati;
3. potenza istantanea con isteresi (fallback per prese smart).

La potenza NON e' richiesta: senza di essa i punti 1 e 2 bastano.
L'energia totale e' opzionale e serve solo per i kWh per ciclo.
"""

from __future__ import annotations

import re as _re_paused
from dataclasses import dataclass, field

STATE_OFF = "off"
STATE_RUNNING = "running"
STATE_PAUSED = "paused"
STATE_SCHEDULED = "scheduled"
STATE_FINISHED = "finished"

PAUSED_VALUES = ["pause", "paused", "pausa", "in pausa", "sospeso", "sospesa"]

# Partenza ritardata: Samsung usa "delaywash" nell'avanzamento,
# Home Connect "delayedstart", altri "scheduled"/"attesa".
SCHEDULED_VALUES = [
    "delaywash", "delay wash", "delaydry", "delay dry",
    "delaydrying", "delayed start", "delayedstart", "delayed",
    "delay start", "delay", "scheduled", "schedule",
    "partenza ritardata", "avvio ritardato", "programmata",
    "programmato", "in attesa", "attesa",
]

EVENT_STARTED = "started"
EVENT_FINISHED = "finished"

_UNAVAILABLE = {"unavailable", "unknown", "none", ""}


def signal_from_binary(state: str | None) -> bool | None:
    """Segnale da un binary_sensor (on/off)."""
    if state is None:
        return None
    value = state.strip().lower()
    if value in _UNAVAILABLE:
        return None
    if value == "on":
        return True
    if value == "off":
        return False
    return None


def signal_from_text(state: str | None, running_values: list[str]) -> bool | None:
    """Segnale da un sensore di stato testuale.

    True se lo stato contiene uno dei valori "in funzione" configurati,
    False per qualsiasi altro stato valido (off, finished, idle, ...).
    """
    if state is None:
        return None
    value = state.strip().lower()
    if value in _UNAVAILABLE:
        return None
    for token in running_values:
        token = token.strip().lower()
        if token and token in value:
            return True
    return False


def is_paused_state(state: str | None, paused_values: list[str] | None = None) -> bool:
    """True se lo stato macchina testuale indica pausa (parola intera)."""
    if state is None:
        return False
    value = state.strip().lower()
    if value in _UNAVAILABLE:
        return False
    normalized = _re_paused.sub(r"[_\-]+", " ", value)
    for token in paused_values or PAUSED_VALUES:
        token = _re_paused.sub(r"[_\-]+", " ", token.strip().lower())
        if token and _re_paused.search(rf"\b{_re_paused.escape(token)}\b", normalized):
            return True
    return False


def is_scheduled_state(state: str | None) -> bool:
    """True se avanzamento/stato indica partenza ritardata.

    Confronto su forma normalizzata (separatori -> spazi) e compatta
    (delaywash/delayedstart senza separatore). "delay" da solo vale
    solo come parola intera, per non scattare su valori composti
    estranei; i composti noti sono elencati esplicitamente.
    """
    if state is None:
        return False
    value = state.strip().lower()
    if value in _UNAVAILABLE:
        return False
    normalized = _re_paused.sub(r"[_\-]+", " ", value)
    compact = normalized.replace(" ", "")
    for token in SCHEDULED_VALUES:
        token = token.strip().lower()
        if " " in token:
            if _re_paused.search(rf"\b{_re_paused.escape(token)}\b", normalized):
                return True
            if token.replace(" ", "") == compact:
                return True
        elif token in ("delaywash", "delaydry", "delaydrying", "delayedstart"):
            if token in compact:
                return True
        elif _re_paused.search(rf"\b{_re_paused.escape(token)}\b", normalized):
            return True
    return False


_SCHEDULED_SUFFIXES = (
    "_avanzamento_2", "_avanzamento", "_fase_programma",
    "_stato_funzionamento_2", "_stato_funzionamento",
    "_stato_macchina", "_operation_state", "_progress", "_phase",
)
_STRIP_SUFFIXES = (
    "_avanzamento_percentuale", "_avanzamento_programma",
    "_stato_funzionamento_2", "_stato_funzionamento",
    "_stato_macchina", "_avanzamento_2", "_avanzamento",
    "_fase_programma", "_operation_state", "_progress",
    "_phase", "_stato", "_state",
)


def scheduled_candidate_entity_ids(*entity_ids: str | None) -> list[str]:
    """Entita' da controllare per la partenza ritardata.

    La progress_entity configurata e' spesso la percentuale
    (sensor.lavatrice_avanzamento_percentuale), mentre il valore
    testuale "delaywash" sta nell'entita' sorella
    sensor.lavatrice_avanzamento_2. Deriva i candidati dal prefisso
    comune di state/progress entity: avanzamento testuale, fase
    programma, stato funzionamento (Home Connect: delayedstart).
    """
    result: list[str] = []
    for entity_id in entity_ids:
        if not entity_id or "." not in entity_id:
            continue
        if entity_id not in result:
            result.append(entity_id)
        domain, _, object_id = entity_id.partition(".")
        prefix = object_id
        for suffix in _STRIP_SUFFIXES:
            if prefix.endswith(suffix) and len(prefix) > len(suffix):
                prefix = prefix[: -len(suffix)]
                break
        for suffix in _SCHEDULED_SUFFIXES:
            candidate = f"{domain}.{prefix}{suffix}"
            if candidate not in result:
                result.append(candidate)
    return result


def signal_from_power(
    power_w: float | None, start_w: float, end_w: float
) -> bool | None:
    """Segnale da potenza istantanea con isteresi (None nella banda morta)."""
    if power_w is None:
        return None
    if power_w >= start_w:
        return True
    if power_w <= end_w:
        return False
    return None


def combine_signals(*signals: bool | None) -> bool | None:
    """Primo segnale noto in ordine di priorita'."""
    for signal in signals:
        if signal is not None:
            return signal
    return None


def parse_float(state: str | None) -> float | None:
    if state is None:
        return None
    try:
        return float(state)
    except (TypeError, ValueError):
        return None


@dataclass
class CycleTracker:
    """Macchina a stati off -> running -> finished -> off.

    I tempi sono epoch in secondi (float) per restare indipendente da HA.
    """

    finish_delay_s: float = 120.0
    min_cycle_s: float = 60.0

    state: str = STATE_OFF
    cycle_started_at: float | None = None
    energy_at_start: float | None = None
    pending_finish_since: float | None = None
    last_cycle_duration_s: float | None = None
    last_cycle_energy_kwh: float | None = None
    last_finished_at: float | None = None
    total_cycles: int = 0
    # Baseline energia registrata mentre il ciclo e' programmato:
    # se HA si riavvia e la transizione scheduled->running avviene
    # a HA spento, l'energia del ciclo resta calcolabile da qui
    # (consumo in attesa trascurabile).
    scheduled_energy: float | None = None
    # False se l'inizio reale non e' stato osservato (riavvio a
    # ciclo gia' partito / prima installazione a ciclo in corso):
    # durata ignota, da omettere in notifica.
    start_known: bool = True
    _last_energy: float | None = field(default=None, repr=False)
    # Prima valutazione dopo restore da storage.
    _restored_pending: bool = field(default=False, repr=False)

    # -- persistenza -----------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "state": self.state,
            "cycle_started_at": self.cycle_started_at,
            "energy_at_start": self.energy_at_start,
            "last_cycle_duration_s": self.last_cycle_duration_s,
            "last_cycle_energy_kwh": self.last_cycle_energy_kwh,
            "last_finished_at": self.last_finished_at,
            "total_cycles": self.total_cycles,
            "scheduled_energy": self.scheduled_energy,
            "start_known": self.start_known,
            "pending_finish_since": self.pending_finish_since,
            "last_energy": self._last_energy,
        }

    @classmethod
    def from_dict(cls, data: dict | None, **kwargs) -> "CycleTracker":
        tracker = cls(**kwargs)
        if data:
            state = data.get("state", STATE_OFF)
            tracker.state = state if state in (STATE_OFF, STATE_RUNNING, STATE_PAUSED, STATE_SCHEDULED, STATE_FINISHED) else STATE_OFF
            tracker.cycle_started_at = data.get("cycle_started_at")
            tracker.energy_at_start = data.get("energy_at_start")
            tracker.last_cycle_duration_s = data.get("last_cycle_duration_s")
            tracker.last_cycle_energy_kwh = data.get("last_cycle_energy_kwh")
            tracker.last_finished_at = data.get("last_finished_at")
            tracker.total_cycles = int(data.get("total_cycles") or 0)
            tracker.scheduled_energy = data.get("scheduled_energy")
            tracker.start_known = bool(data.get("start_known", True))
            tracker.pending_finish_since = data.get("pending_finish_since")
            tracker._last_energy = data.get("last_energy")
            tracker._restored_pending = True
        return tracker

    # -- energia ---------------------------------------------------------
    @property
    def current_cycle_energy_kwh(self) -> float | None:
        if self.energy_at_start is None or self._last_energy is None:
            return None
        return _energy_delta(self.energy_at_start, self._last_energy)

    # -- transizioni -----------------------------------------------------
    def update(
        self,
        signal: bool | None,
        now: float,
        energy_kwh: float | None = None,
        paused: bool = False,
        scheduled: bool = False,
    ) -> list[str]:
        """Aggiorna con un nuovo segnale; ritorna gli eventi generati.

        ``paused`` (da stato macchina "pause"/"paused") e' una
        sotto-condizione del ciclo attivo: running <-> paused non
        genera eventi started/finished (niente notifiche), conserva
        cycle_started_at ed energia iniziale. La pausa da sola tiene
        il ciclo attivo anche se il segnale "in funzione" cade.

        ``scheduled`` (partenza ritardata, es. avanzamento
        "delaywash"): ciclo armato ma non partito. Nessun evento
        started, tempi ed energia del ciclo partono solo alla
        transizione scheduled -> running. Annullare la partenza
        ritardata (segnale False senza scheduled) torna a off senza
        eventi ne' conteggio. Se scheduled compare mentre lo stato
        era running (es. primo avvio dopo aggiornamento, ciclo mai
        partito davvero), il falso avvio viene azzerato.
        """
        if energy_kwh is not None:
            self._last_energy = energy_kwh
        events: list[str] = []
        if scheduled:
            self.pending_finish_since = None
            self.cycle_started_at = None
            self.energy_at_start = None
            if energy_kwh is not None:
                self.scheduled_energy = energy_kwh
            self._restored_pending = False
            self.state = STATE_SCHEDULED
            return events
        if self.state == STATE_SCHEDULED and signal is False and not paused:
            # Partenza ritardata annullata: niente ciclo, niente eventi.
            self.state = STATE_OFF
            self.cycle_started_at = None
            self.energy_at_start = None
            self.scheduled_energy = None
            self.pending_finish_since = None
            self._restored_pending = False
            return events
        if paused and self.state in (STATE_RUNNING, STATE_PAUSED):
            self.pending_finish_since = None
            self.state = STATE_PAUSED
        elif signal is True or paused:
            self.pending_finish_since = None
            if self.state not in (STATE_RUNNING, STATE_PAUSED):
                was_scheduled = self.state == STATE_SCHEDULED
                self.cycle_started_at = now
                if was_scheduled and self._restored_pending and self.scheduled_energy is not None:
                    self.energy_at_start = self.scheduled_energy
                elif was_scheduled or not self._restored_pending:
                    self.energy_at_start = energy_kwh
                else:
                    # Prima valutazione dopo riavvio/installazione con
                    # ciclo gia' in corso: baseline ignota, energia
                    # da omettere invece di 0.00.
                    self.energy_at_start = None
                # Inizio reale non osservato se la transizione e'
                # avvenuta mentre HA era spento (restore + gia' in
                # funzione alla prima valutazione).
                self.start_known = not self._restored_pending
                self.scheduled_energy = None
                events.append(EVENT_STARTED)
            # Ripresa da pausa: nessun nuovo EVENT_STARTED.
            self.state = STATE_PAUSED if paused else STATE_RUNNING
        elif signal is False and self.state in (STATE_RUNNING, STATE_PAUSED):
            if self.pending_finish_since is None:
                self.pending_finish_since = now
            events.extend(self._maybe_finish(now))
        if signal is not None or paused:
            self._restored_pending = False
        return events

    def tick(self, now: float, energy_kwh: float | None = None) -> list[str]:
        """Controllo periodico: conferma la fine ciclo dopo il debounce."""
        if energy_kwh is not None:
            self._last_energy = energy_kwh
        if self.state in (STATE_RUNNING, STATE_PAUSED) and self.pending_finish_since is not None:
            return self._maybe_finish(now)
        return []

    def _maybe_finish(self, now: float) -> list[str]:
        if self.pending_finish_since is None:
            return []
        if now - self.pending_finish_since < self.finish_delay_s:
            return []
        finished_at = self.pending_finish_since
        self.pending_finish_since = None
        started = self.cycle_started_at
        duration = (
            finished_at - started
            if started is not None and self.start_known
            else None
        )
        self.cycle_started_at = None
        if self.start_known and duration is not None and duration < self.min_cycle_s:
            # Ciclo troppo breve: falso avvio, non conta e non notifica.
            self.state = STATE_OFF
            self.energy_at_start = None
            return []
        self.state = STATE_FINISHED
        self.last_finished_at = finished_at
        self.last_cycle_duration_s = duration
        if self.energy_at_start is not None and self._last_energy is not None:
            self.last_cycle_energy_kwh = _energy_delta(
                self.energy_at_start, self._last_energy
            )
        else:
            # Baseline ignota: niente 0.00 ne' valore del ciclo prima.
            self.last_cycle_energy_kwh = None
        self.energy_at_start = None
        self.scheduled_energy = None
        self.start_known = True
        self.total_cycles += 1
        return [EVENT_FINISHED]

    def mark_emptied(self) -> bool:
        """finished -> off (pulsante o apertura porta). True se cambiato."""
        if self.state == STATE_FINISHED:
            self.state = STATE_OFF
            return True
        return False


def _energy_delta(start: float, current: float) -> float:
    """Differenza kWh gestendo il reset del contatore (valore ripartito)."""
    delta = current - start
    if delta < 0:
        delta = current
    return round(max(delta, 0.0), 3)


# -- mancanza prodotti ---------------------------------------------------
# Sensori "aggiungi detersivo/ammorbidente", sale/brillantante ecc.:
# binary_sensor on = allarme; sensor testuale con valore di allarme;
# sensor numerico <= 0 = allarme. Notifica solo sulla transizione.

import re as _re

DEFAULT_PRODUCT_ALARM_VALUES = [
    "on", "low", "empty", "refill", "add",
    "aggiungi", "aggiungere", "basso", "bassa",
    "vuoto", "vuota", "esaurito", "esaurita",
    "mancante", "scarso", "scarsa",
]


def product_alarm_state(
    state: str | None,
    domain: str,
    alarm_values: list[str] | None = None,
) -> bool | None:
    """True = prodotto da rabboccare, False = ok, None = ignoto."""
    if state is None:
        return None
    value = state.strip().lower()
    if value in _UNAVAILABLE:
        return None
    if domain == "binary_sensor":
        if value == "on":
            return True
        if value == "off":
            return False
        return None
    numeric = parse_float(value)
    if numeric is not None:
        return numeric <= 0
    # Confronto per parola intera: "on" non deve scattare su "buono",
    # e i separatori _/- diventano spazi ("aggiungi_detersivo").
    normalized = _re.sub(r"[_\-]+", " ", value)
    for token in alarm_values or DEFAULT_PRODUCT_ALARM_VALUES:
        token = _re.sub(r"[_\-]+", " ", token.strip().lower())
        if token and _re.search(rf"\b{_re.escape(token)}\b", normalized):
            return True
    return False


@dataclass
class ProductAlarmTracker:
    """Anti-spam: notifica solo alla transizione verso l'allarme.

    Lo stato iniziale (seed) non notifica, cosi' un allarme gia' presente
    all'avvio di HA o alla configurazione non genera messaggi. Promemoria
    opzionale dopo `reminder_s` se l'allarme persiste.
    """

    reminder_s: float = 24 * 3600.0
    states: dict = field(default_factory=dict)  # entity_id -> bool
    last_notified: dict = field(default_factory=dict)  # entity_id -> epoch

    def update(
        self, entity_id: str, alarm: bool | None, now: float, seed: bool = False
    ) -> bool:
        """Registra lo stato; True se va notificato ora."""
        if alarm is None:
            return False
        previous = self.states.get(entity_id)
        self.states[entity_id] = alarm
        if not alarm:
            self.last_notified.pop(entity_id, None)
            return False
        if seed:
            # Niente notifica immediata; il promemoria 24h parte da qui.
            self.last_notified.setdefault(entity_id, now)
            return False
        if previous is True:
            return False
        self.last_notified[entity_id] = now
        return True

    def reminders_due(self, now: float) -> list[str]:
        """Entita' in allarme da almeno reminder_s dall'ultima notifica."""
        due = [
            entity_id
            for entity_id, alarm in self.states.items()
            if alarm
            and entity_id in self.last_notified
            and now - self.last_notified[entity_id] >= self.reminder_s
        ]
        for entity_id in due:
            self.last_notified[entity_id] = now
        return due

    def to_dict(self) -> dict:
        return {"states": self.states, "last_notified": self.last_notified}

    @classmethod
    def from_dict(cls, data: dict | None, **kwargs) -> "ProductAlarmTracker":
        tracker = cls(**kwargs)
        if data:
            tracker.states = dict(data.get("states") or {})
            tracker.last_notified = {
                k: float(v) for k, v in (data.get("last_notified") or {}).items()
            }
        return tracker


# -- manutenzione / machine care -----------------------------------------
# Pulizia cestello, machine care lavastoviglie ecc.: binary_sensor on,
# sensore testuale (due/required/necessaria...), oppure countdown
# numerico (cicli rimanenti) in allarme quando <= soglia.

DEFAULT_MAINTENANCE_ALARM_VALUES = [
    "on", "due", "required", "necessaria", "necessario",
    "reminder", "promemoria", "overdue", "scaduta", "scaduto",
    "clean", "pulizia", "care", "manutenzione",
]


def maintenance_alarm_state(
    state: str | None,
    domain: str,
    threshold: float = 0.0,
    alarm_values: list[str] | None = None,
) -> bool | None:
    """True = manutenzione dovuta, False = ok, None = ignoto."""
    if state is None:
        return None
    value = state.strip().lower()
    if value in _UNAVAILABLE:
        return None
    if domain == "binary_sensor":
        if value == "on":
            return True
        if value == "off":
            return False
        return None
    numeric = parse_float(value)
    if numeric is not None:
        return numeric <= threshold
    normalized = _re.sub(r"[_\-]+", " ", value)
    for token in alarm_values or DEFAULT_MAINTENANCE_ALARM_VALUES:
        token = _re.sub(r"[_\-]+", " ", token.strip().lower())
        if token and _re.search(rf"\b{_re.escape(token)}\b", normalized):
            return True
    return False


# -- allarmi frigo/congelatore -------------------------------------------
# Temperatura sopra soglia e porta aperta allarmano solo se la
# condizione persiste oltre il ritardo configurato (apertura porta,
# sbrinamento e caricamento spesa non devono generare notifiche).
# Una notifica per episodio, piu' quella di rientro se l'allarme era
# stato notificato. Stato ignoto (sensore unavailable) congela i
# timer: non resetta l'episodio e non conta come rientro.

COLD_ALARM_TEMPERATURE = "temperature"
COLD_ALARM_DOOR = "door"
COLD_EVENT_ALARM = "alarm"
COLD_EVENT_RECOVERED = "recovered"


def temperature_to_celsius(value: float | None, unit: str | None) -> float | None:
    """Converte in °C un sensore temperatura (°C/°F/K, default °C)."""
    if value is None:
        return None
    normalized = (unit or "°C").strip().lower()
    if normalized in ("°f", "f", "fahrenheit"):
        return (value - 32.0) * 5.0 / 9.0
    if normalized in ("k", "kelvin"):
        return value - 273.15
    return value


def temperature_alarm_state(
    temperature_c: float | None, threshold_c: float
) -> bool | None:
    """True = sopra soglia, False = a posto, None = ignoto."""
    if temperature_c is None:
        return None
    return temperature_c > threshold_c


@dataclass
class ColdAlarmTracker:
    """Episodi di allarme temperatura/porta con ritardo e anti-spam.

    Per tipo ("temperature"/"door") ricorda da quando la condizione e'
    attiva e se l'allarme e' gia' stato notificato. Persistito dal
    coordinator: un riavvio di HA non azzera il ritardo ne' duplica
    la notifica di un episodio gia' segnalato.
    """

    states: dict = field(default_factory=dict)
    # kind -> {"since": epoch | None, "notified": bool}

    def update(
        self, kind: str, active: bool | None, now: float, delay_s: float
    ) -> str | None:
        """Registra la condizione; "alarm"/"recovered" se va notificato."""
        if active is None:
            return None
        state = self.states.setdefault(kind, {"since": None, "notified": False})
        if not active:
            was_notified = bool(state.get("notified"))
            state["since"] = None
            state["notified"] = False
            return COLD_EVENT_RECOVERED if was_notified else None
        if state.get("since") is None:
            state["since"] = now
        if not state.get("notified") and now - float(state["since"]) >= delay_s:
            state["notified"] = True
            return COLD_EVENT_ALARM
        return None

    def reset(self, kind: str) -> None:
        """Dimentica l'episodio senza notifica (sensore rimosso/spento)."""
        self.states.pop(kind, None)

    def since(self, kind: str) -> float | None:
        state = self.states.get(kind) or {}
        value = state.get("since")
        return float(value) if value is not None else None

    def to_dict(self) -> dict:
        # Copia: il coordinator confronta prima/dopo per decidere
        # se persistere, un riferimento condiviso lo renderebbe
        # sempre uguale.
        return {"states": {kind: dict(state) for kind, state in self.states.items()}}

    @classmethod
    def from_dict(cls, data: dict | None) -> "ColdAlarmTracker":
        tracker = cls()
        if data:
            for kind, state in (data.get("states") or {}).items():
                if not isinstance(state, dict):
                    continue
                since = state.get("since")
                tracker.states[kind] = {
                    "since": float(since) if since is not None else None,
                    "notified": bool(state.get("notified")),
                }
        return tracker


def _entity_list(raw) -> list[str]:
    """Normalizza una lista libera di entita' da config (str o lista)."""
    if isinstance(raw, str):
        raw = [raw]
    if not isinstance(raw, (list, tuple)):
        return []
    seen: list[str] = []
    for entity_id in raw:
        if entity_id and entity_id not in seen:
            seen.append(entity_id)
    return seen


def build_display_config(cfg: dict) -> dict:
    """Attributi di visualizzazione per la card, dalla configurazione.

    Include avanzamento/immagine e le liste libere informative:
    info_entities (metriche/chip sempre visibili), product_entities e
    maintenance_entities (chip ok/allarme). Le liste sono sempre
    presenti (anche vuote) cosi' la card non deve indovinare.
    """
    display: dict = {}
    if cfg.get("progress_entity"):
        display["progress_entity"] = cfg["progress_entity"]
    image = (cfg.get("image_url") or "").strip()
    if image:
        display["image_url"] = image
    for key in ("temperature_entity", "door_entity", "power_entity", "salt_level_entity"):
        if cfg.get(key):
            display[key] = cfg[key]
    for key in ("temp_alarm_c", "salt_alarm_pct", "pump_long_run_minutes", "pump_max_starts_hour"):
        if cfg.get(key) is not None:
            display[key] = cfg[key]
    display["info_entities"] = _entity_list(cfg.get("info_entities"))
    display["product_entities"] = _entity_list(cfg.get("product_entities"))
    display["maintenance_entities"] = _entity_list(
        cfg.get("maintenance_entities")
    )
    return display


def salt_alarm_state(level_pct: float | None, threshold_pct: float) -> bool | None:
    """True se livello sale alla soglia o sotto; None se ignoto."""
    if level_pct is None:
        return None
    return level_pct <= threshold_pct


def prune_starts(starts: list[float], now: float, window_s: float = 3600) -> list[float]:
    return [t for t in starts if now - t < window_s]
