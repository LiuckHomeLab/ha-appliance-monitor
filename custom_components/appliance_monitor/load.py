"""Logica pura gestione carichi (load management), senza Home Assistant.

La potenza totale casa viene confrontata con una soglia (percentuale
della potenza massima del contatore). Sopra soglia per abbastanza
tempo si mette in pausa l'elettrodomestico pausabile in funzione con
priorita' piu' bassa (numero piu' alto = meno importante: priorita' 1
e' il piu' importante e si pausa per ultimo). Sotto soglia per
abbastanza tempo si riprende in ordine inverso, uno alla volta.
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
    pausable: bool = False
    remote_ok: bool = True
    has_pause_command: bool = False
    has_resume_command: bool = False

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


def pick_pause(candidates: list[LoadCandidate], paused: set[str]) -> LoadCandidate | None:
    """Priorita' piu' bassa (numero alto) tra pausabili in funzione."""
    eligible = [c for c in candidates if c.can_pause and c.entry_id not in paused]
    if not eligible:
        return None
    # A parita' di priorita', ordine alfabetico stabile.
    return sorted(eligible, key=lambda c: (-c.priority, c.name.lower()))[0]


def pick_resume(candidates: list[LoadCandidate], paused: set[str]) -> LoadCandidate | None:
    """Ripresa in ordine inverso: prima il piu' importante tra i pausati."""
    eligible = [c for c in candidates if c.entry_id in paused and c.can_resume]
    if not eligible:
        return None
    return sorted(eligible, key=lambda c: (c.priority, c.name.lower()))[0]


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
    paused: set[str] = field(default_factory=set)
    _over_since: float | None = None
    _under_since: float | None = None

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
        if power_w > self.threshold_w:
            self._under_since = None
            if self._over_since is None:
                self._over_since = now
                return None
            if now - self._over_since < self.over_minutes * 60:
                return None
            target = pick_pause(candidates, self.paused)
            # Riparte il conteggio anche senza candidati: niente spam,
            # si riprova dopo un altro intervallo pieno.
            self._over_since = now
            if target is None:
                return None
            self.paused.add(target.entry_id)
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
        target = pick_resume(candidates, self.paused)
        self._under_since = now
        if target is None:
            return None
        self.paused.discard(target.entry_id)
        return (ACTION_RESUME, target)

    def forget_missing(self, known_entry_ids: set[str]) -> None:
        """Dimentica pausati rimossi/riconfigurati."""
        self.paused &= known_entry_ids

    def forget_stopped(self, candidates: list[LoadCandidate]) -> None:
        """Dimentica arrestati senza ripresa (es. lavastoviglie spenta
        come ultima risorsa): non possono riprendere, e restare nel set
        li escluderebbe per sempre dalle azioni future."""
        for c in candidates:
            if c.entry_id in self.paused and not c.running and not c.has_resume_command:
                self.paused.discard(c.entry_id)

    def to_dict(self) -> dict:
        return {"paused": sorted(self.paused)}

    @classmethod
    def from_dict(cls, data: dict | None, **kwargs) -> "LoadManager":
        manager = cls(**kwargs)
        if data:
            manager.paused = set(data.get("paused") or [])
        return manager
