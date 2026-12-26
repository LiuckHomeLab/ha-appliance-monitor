"""Logica pura monitoraggio extra (v0.5.0), senza Home Assistant.

Tre funzioni indipendenti dalla card e dal ciclo:

1. allarme sensore offline/unavailable con ritardo (critico per
   pompa risalita/salvamotore, frigo, freezer: se la presa smart o
   il sensore sparisce, va segnalato, ma senza falsi allarmi allo
   startup finche' lo stato e' ignoto);
2. promemoria manutenzioni a intervallo in giorni (brillantante,
   filtri, sale, pulizia lavatrice/asciugatrice) con ultima
   esecuzione persistente;
3. costo stimato per ciclo da tariffa EUR/kWh configurabile:
   senza energia misurata o senza tariffa il costo e' ignoto
   (None), mai inventato.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta

OFFLINE_EVENT_ALARM = "alarm"
OFFLINE_EVENT_RECOVERED = "recovered"

_UNAVAILABLE = {"unavailable", "unknown", "none", ""}


def is_offline_state(state: str | None) -> bool:
    """True se lo stato indica sensore offline/non disponibile.

    ``None`` = entita' assente da HA (rimossa o integrazione sorgente
    non caricata). ``unknown``/``unavailable`` = non sta riportando.
    """
    if state is None:
        return True
    return state.strip().lower() in _UNAVAILABLE


def format_estimated_finish(value: str | None, now: datetime) -> str | None:
    """Formatta la fine stimata per le notifiche in ora locale.

    I sensori timestamp di HA espongono ISO con offset (spesso UTC):
    in notifica va mostrata solo l'ora locale ``HH:mm``; se la fine
    cade in un altro giorno si aggiunge ``domani`` o la data breve.
    Valori non-data (es. tempo rimanente) restano invariati.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in _UNAVAILABLE:
        return None
    try:
        finish = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return text
    if finish.tzinfo is None:
        finish = finish.replace(tzinfo=now.tzinfo)
    local = finish.astimezone(now.tzinfo)
    clock = local.strftime("%H:%M")
    if local.date() == now.date():
        return clock
    if local.date() == now.date() + timedelta(days=1):
        return f"domani {clock}"
    if local.year == now.year:
        return f"{local:%d/%m} {clock}"
    return f"{local:%d/%m/%Y} {clock}"


@dataclass
class OfflineTracker:
    """Episodi offline per entita', con ritardo e anti-spam.

    Stato per entita': ``since`` (epoch inizio episodio offline),
    ``notified`` (allarme gia' segnalato), ``seen_known`` (almeno una
    lettura valida osservata). Persistito dal coordinator.

    Startup: un sensore offline alla prima valutazione non allarma
    subito: il ritardo parte da li' e l'allarme scatta solo se resta
    offline per tutto il ritardo (le integrazioni sorgente ci mettono
    tempo a ripopolare gli stati). Un episodio gia' notificato prima
    di un riavvio non viene rinotificato; se nel frattempo e'
    rientrato, il rientro viene segnalato.
    """

    states: dict = field(default_factory=dict)
    # entity_id -> {"since": epoch|None, "notified": bool, "seen_known": bool}

    def update(
        self, entity_id: str, offline: bool, now: float, delay_s: float
    ) -> str | None:
        """Registra lo stato; "alarm"/"recovered" se va notificato."""
        state = self.states.setdefault(
            entity_id,
            {"since": None, "notified": False, "seen_known": False},
        )
        if not offline:
            was_notified = bool(state.get("notified"))
            state["since"] = None
            state["notified"] = False
            state["seen_known"] = True
            return OFFLINE_EVENT_RECOVERED if was_notified else None
        if state.get("since") is None:
            state["since"] = now
        if (
            not state.get("notified")
            and now - float(state["since"]) >= max(delay_s, 0.0)
        ):
            state["notified"] = True
            return OFFLINE_EVENT_ALARM
        return None

    def forget(self, entity_id: str) -> None:
        """Dimentica l'episodio senza notifica (sensore rimosso/spento)."""
        self.states.pop(entity_id, None)

    def prune(self, entity_ids) -> None:
        """Tiene solo le entita' ancora sorvegliate."""
        keep = set(entity_ids)
        self.states = {
            entity_id: state
            for entity_id, state in self.states.items()
            if entity_id in keep
        }

    @property
    def alarm_entity_ids(self) -> list[str]:
        """Entita' con allarme offline attivo (gia' notificato)."""
        return sorted(
            entity_id
            for entity_id, state in self.states.items()
            if state.get("notified")
        )

    @property
    def offline_entity_ids(self) -> list[str]:
        """Entita' attualmente offline (anche prima del ritardo)."""
        return sorted(
            entity_id
            for entity_id, state in self.states.items()
            if state.get("since") is not None
        )

    def since(self, entity_id: str) -> float | None:
        state = self.states.get(entity_id) or {}
        value = state.get("since")
        return float(value) if value is not None else None

    def to_dict(self) -> dict:
        return {
            "states": {
                entity_id: dict(state)
                for entity_id, state in self.states.items()
            }
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "OfflineTracker":
        tracker = cls()
        if data:
            for entity_id, state in (data.get("states") or {}).items():
                if not isinstance(state, dict):
                    continue
                since = state.get("since")
                tracker.states[entity_id] = {
                    "since": float(since) if since is not None else None,
                    "notified": bool(state.get("notified")),
                    "seen_known": bool(state.get("seen_known")),
                }
        return tracker


# -- manutenzioni a intervallo -------------------------------------------
# Compiti ricorrenti non legati a un sensore della macchina:
# brillantante, filtri, sale, pulizia lavatrice/asciugatrice.
# Intervallo in giorni, ultima esecuzione persistente, pulsante
# "segna fatta". Alla prima configurazione la base parte da quel
# momento (niente allarme immediato all'installazione): la prima
# scadenza e' dopo un intervallo intero, salvo segnare fatta prima.


@dataclass
class MaintenanceTask:
    """Un compito di manutenzione configurato (slot).

    Scadenza per giorni, per numero di cicli, o per entrambi
    (v0.6.0): vale la prima delle due che matura. Almeno uno dei
    due intervalli deve essere > 0.
    """

    slot: int
    name: str
    interval_days: float = 0.0
    interval_cycles: int = 0

    @property
    def interval_s(self) -> float:
        return self.interval_days * 86400.0


def parse_maintenance_tasks(cfg: dict, max_tasks: int = 4) -> list[MaintenanceTask]:
    """Compiti validi: nome + intervallo giorni e/o cicli > 0."""
    tasks = []
    for slot in range(1, max_tasks + 1):
        name = (cfg.get(f"maintenance_task_{slot}_name") or "").strip()
        try:
            raw = cfg.get(f"maintenance_task_{slot}_interval_days")
            interval = float(raw) if raw is not None else 0.0
        except (TypeError, ValueError):
            interval = 0.0
        try:
            raw = cfg.get(f"maintenance_task_{slot}_interval_cycles")
            cycles = int(float(raw)) if raw is not None else 0
        except (TypeError, ValueError):
            cycles = 0
        if name and (interval > 0 or cycles > 0):
            tasks.append(
                MaintenanceTask(slot, name, max(interval, 0.0), max(cycles, 0))
            )
    return tasks


@dataclass
class MaintenanceTaskTracker:
    """Ultima esecuzione e notifiche per slot, persistenti.

    Per slot: ``last_done`` (epoch o None), ``first_seen`` (base
    iniziale se mai segnata fatta), ``last_notified`` (epoch ultima
    notifica di scadenza), ``cycles_at_done`` (contatore cicli
    totale all'ultima esecuzione; None = baseline da fissare alla
    prima valutazione, cosi' attivare l'intervallo in cicli su un
    elettrodomestico con storico non scade subito). Scadenza per
    giorni = (last_done o first_seen) + intervallo; scadenza per
    cicli = cicli dall'ultima esecuzione >= intervallo cicli; vale
    la prima che matura. "Segna fatta" azzera entrambi i conti.
    Notifica alla scadenza e promemoria ogni ``reminder_s``
    (default 24h) finche' non viene segnata fatta.
    """

    reminder_s: float = 24 * 3600.0
    states: dict = field(default_factory=dict)
    # str(slot) -> {"last_done": epoch|None, "first_seen": epoch,
    #               "last_notified": epoch|None,
    #               "cycles_at_done": int|None}

    def _state(
        self, slot: int, now: float, total_cycles: int | None = None
    ) -> dict:
        state = self.states.setdefault(
            str(slot),
            {
                "last_done": None,
                "first_seen": now,
                "last_notified": None,
                "cycles_at_done": total_cycles,
            },
        )
        if state.get("cycles_at_done") is None and total_cycles is not None:
            state["cycles_at_done"] = int(total_cycles)
        return state

    def due_at(
        self, task: MaintenanceTask, now: float
    ) -> float | None:
        """Scadenza temporale, None se solo intervallo in cicli."""
        if task.interval_days <= 0:
            return None
        state = self._state(task.slot, now)
        base = state.get("last_done")
        if base is None:
            base = state.get("first_seen", now)
        return float(base) + task.interval_s

    def cycles_since(
        self, task: MaintenanceTask, now: float, total_cycles: int
    ) -> int:
        """Cicli completati dall'ultima esecuzione segnata."""
        state = self._state(task.slot, now, total_cycles)
        baseline = state.get("cycles_at_done")
        if baseline is None:
            return 0
        return max(int(total_cycles) - int(baseline), 0)

    def cycles_left(
        self, task: MaintenanceTask, now: float, total_cycles: int
    ) -> int | None:
        if task.interval_cycles <= 0:
            return None
        return task.interval_cycles - self.cycles_since(
            task, now, total_cycles
        )

    def due_reason(
        self,
        task: MaintenanceTask,
        now: float,
        total_cycles: int | None = None,
    ) -> str | None:
        """'days'/'cycles' se scaduta per quel motivo, altrimenti None."""
        due_at = self.due_at(task, now)
        if due_at is not None and now >= due_at:
            return "days"
        if (
            task.interval_cycles > 0
            and total_cycles is not None
            and self.cycles_since(task, now, total_cycles)
            >= task.interval_cycles
        ):
            return "cycles"
        return None

    def is_due(
        self,
        task: MaintenanceTask,
        now: float,
        total_cycles: int | None = None,
    ) -> bool:
        return self.due_reason(task, now, total_cycles) is not None

    def days_left(
        self, task: MaintenanceTask, now: float
    ) -> float | None:
        """Giorni alla scadenza temporale (None se solo cicli)."""
        due_at = self.due_at(task, now)
        if due_at is None:
            return None
        return round((due_at - now) / 86400.0, 1)

    def last_done(self, slot: int) -> float | None:
        state = self.states.get(str(slot)) or {}
        value = state.get("last_done")
        return float(value) if value is not None else None

    def evaluate(
        self,
        task: MaintenanceTask,
        now: float,
        total_cycles: int | None = None,
    ) -> bool:
        """True se va notificata ora (scadenza o promemoria 24h)."""
        state = self._state(task.slot, now, total_cycles)
        if not self.is_due(task, now, total_cycles):
            return False
        last_notified = state.get("last_notified")
        if last_notified is not None:
            last_notified = float(last_notified)
            # Gia' notificata per questa scadenza: solo promemoria.
            if now - last_notified < self.reminder_s:
                return False
        state["last_notified"] = now
        return True

    def mark_done(
        self, slot: int, now: float, total_cycles: int | None = None
    ) -> None:
        """Segna fatta: azzera sia il conto giorni sia quello cicli."""
        state = self._state(slot, now, total_cycles)
        state["last_done"] = now
        state["last_notified"] = None
        if total_cycles is not None:
            state["cycles_at_done"] = int(total_cycles)

    def prune(self, slots) -> None:
        keep = {str(slot) for slot in slots}
        self.states = {
            slot: state for slot, state in self.states.items() if slot in keep
        }

    def to_dict(self) -> dict:
        return {
            "states": {slot: dict(state) for slot, state in self.states.items()}
        }

    @classmethod
    def from_dict(cls, data: dict | None, **kwargs) -> "MaintenanceTaskTracker":
        tracker = cls(**kwargs)
        if data:
            for slot, state in (data.get("states") or {}).items():
                if not isinstance(state, dict):
                    continue
                tracker.states[str(slot)] = {
                    "last_done": (
                        float(state["last_done"])
                        if state.get("last_done") is not None
                        else None
                    ),
                    "first_seen": float(state.get("first_seen") or 0.0),
                    "last_notified": (
                        float(state["last_notified"])
                        if state.get("last_notified") is not None
                        else None
                    ),
                    "cycles_at_done": (
                        int(state["cycles_at_done"])
                        if state.get("cycles_at_done") is not None
                        else None
                    ),
                }
        return tracker


# -- costo per ciclo ------------------------------------------------------


def cycle_cost_eur(
    energy_kwh: float | None, price_eur_kwh: float | None
) -> float | None:
    """Costo stimato in EUR, o None se energia/tariffa ignote.

    Mai dati inventati: senza energia misurata del ciclo o senza
    tariffa configurata (o con valori negativi/non validi) il costo
    resta ignoto e va omesso. Arrotondato a 3 decimali: su cicli
    piccoli 2 decimali perderebbero troppo (0,5 kWh a 0,15 = 0,075).
    """
    if energy_kwh is None or price_eur_kwh is None:
        return None
    try:
        energy = float(energy_kwh)
        price = float(price_eur_kwh)
    except (TypeError, ValueError):
        return None
    if energy < 0 or price < 0:
        return None
    return round(energy * price, 3)


def effective_price_eur_kwh(
    appliance_price, home_price
) -> float | None:
    """Tariffa effettiva: quella dell'elettrodomestico vince sulla
    globale della voce Casa; svuotata quella locale si torna alla
    globale, svuotate entrambe il costo e' ignoto."""
    for value in (appliance_price, home_price):
        if value is None or value == "":
            continue
        try:
            price = float(value)
        except (TypeError, ValueError):
            continue
        if price >= 0:
            return price
    return None


def effective_offline_delay_s(appliance_minutes, home_minutes, default_minutes):
    """Ritardo offline effettivo in secondi: per-elettrodomestico,
    altrimenti globale Casa, altrimenti default."""
    for value in (appliance_minutes, home_minutes, default_minutes):
        if value is None or value == "":
            continue
        try:
            minutes = float(value)
        except (TypeError, ValueError):
            continue
        return max(minutes, 0.0) * 60.0
    return 0.0
