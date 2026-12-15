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
    pausable: bool = False
    remote_ok: bool = True
    has_pause_command: bool = False
    has_resume_command: bool = False
    typical_power_w: float | None = None
    power_entity: str | None = None
    current_draw_w: float | None = None  # lettura sensore, gia' in W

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


@dataclass
class PausedInfo:
    """Consumo stimato al momento della pausa."""

    estimated_draw_w: float | None = None
    paused_at: float | None = None
    power_before_w: float | None = None
    estimate_source: str | None = None  # "sensore" | "typical" | "drop" | None

    def to_dict(self) -> dict:
        return {
            "estimated_draw_w": self.estimated_draw_w,
            "paused_at": self.paused_at,
            "power_before_w": self.power_before_w,
            "estimate_source": self.estimate_source,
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
                estimates=None):
    """Ripresa: piu' importante tra i pausati che rientra nel margine.

    estimates: dict entry_id -> PausedInfo (o None). Senza power/
    threshold si comporta come prima (solo priorita').
    """
    eligible = [c for c in candidates if c.entry_id in paused and c.can_resume]
    if not eligible:
        return None
    ordered = sorted(eligible, key=lambda c: (c.priority, c.name.lower()))
    if power_w is None or threshold_w is None:
        return ordered[0]
    estimates = estimates or {}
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
            target = pick_pause(candidates, self.paused)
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
            threshold_w=self.threshold_w, estimates=self._paused,
        )
        if target is None:
            # Nessuno rientra nel margine: non azzerare il timer,
            # ricontrolla al prossimo giro appena cala la potenza.
            return None
        self._under_since = now
        self._paused.pop(target.entry_id, None)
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

    def forget_missing(self, known_entry_ids: set[str]) -> None:
        """Dimentica pausati rimossi/riconfigurati."""
        self._paused = {
            k: v for k, v in self._paused.items() if k in known_entry_ids
        }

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
            }
        }

    @classmethod
    def from_dict(cls, data: dict | None, **kwargs) -> "LoadManager":
        manager = cls(**kwargs)
        if data:
            paused = data.get("paused") or {}
            # Formato vecchio: lista di entry_id senza stime.
            manager.paused = paused
        return manager
