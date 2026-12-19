"""Logica pura apprendimento cicli e costo mensile (v0.6.0).

Senza Home Assistant, testabile da sola:

1. apprendimento durata/energia abituali per programma (se il
   programma e' distinguibile da un'entita' configurata, altrimenti
   un unico profilo per elettrodomestico), persistente, con numero
   di campioni e confidenza;
2. anomalie di fine ciclo: durata/energia fuori dalla banda appresa
   (mediana +/- tolleranza configurabile), mai con campioni
   insufficienti;
3. previsione di fine ciclo dalla durata abituale appresa, da usare
   quando manca una ETA nativa della macchina;
4. energia mensile dal sensore energia totale cumulativo: somma dei
   delta osservati, con denominatore dichiarato (da quando si
   osserva, quanti delta, baseline iniziale esclusa).
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field

# Campioni conservati per programma/metrica: la mediana sugli ultimi
# N cicli segue i cambiamenti reali (nuovo detersivo, carico medio)
# senza crescere all'infinito nello storage.
MAX_SAMPLES = 30
DEFAULT_PROGRAM_KEY = "default"

_UNAVAILABLE = {"unavailable", "unknown", "none", "", "off", "idle",
                "finished", "standby"}


def program_key(label: str | None) -> str:
    """Chiave stabile per un programma; default se non distinguibile."""
    if not label:
        return DEFAULT_PROGRAM_KEY
    value = str(label).strip().lower()
    if value in _UNAVAILABLE:
        return DEFAULT_PROGRAM_KEY
    key = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    return key or DEFAULT_PROGRAM_KEY


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def _confidence(samples: int, values: list[float]) -> dict:
    """Confidenza da numero campioni e dispersione relativa.

    ``pct`` cresce coi campioni (100 a 10+) e cala se i campioni sono
    molto dispersi (coefficiente di variazione alto = previsione
    poco affidabile anche con tanti campioni). Etichetta qualitativa
    low/medium/high per la card e le automazioni.
    """
    if samples <= 0:
        return {"samples": 0, "pct": 0, "level": "none"}
    pct = min(100.0, samples * 10.0)
    if len(values) >= 2:
        mean = statistics.fmean(values)
        if mean > 0:
            cv = statistics.pstdev(values) / mean
            pct *= max(0.3, 1.0 - min(cv, 0.7))
    pct = round(pct)
    level = "high" if pct >= 70 else "medium" if pct >= 40 else "low"
    return {"samples": samples, "pct": pct, "level": level}


@dataclass
class CycleStatsTracker:
    """Profili appresi per programma + ultimo esito/anomalia.

    Per programma: etichetta leggibile, campioni durata (s) ed
    energia (kWh) degli ultimi ``MAX_SAMPLES`` cicli, contatori
    totali osservati. ``current_program`` e' il programma del ciclo
    in corso (persistito: sopravvive a un riavvio a ciclo avviato).
    ``last_result`` e' l'esito dell'ultimo ciclo chiuso, anomalie
    incluse, per binary_sensor/attributi.
    """

    programs: dict = field(default_factory=dict)
    current_program_key: str | None = None
    current_program_label: str | None = None
    last_result: dict | None = None

    # -- programma ciclo in corso ---------------------------------------
    def note_current_program(self, label: str | None) -> bool:
        """Registra il programma del ciclo in corso. True se cambiato.

        Un valore ignoto/non distinguibile non cancella un programma
        gia' noto per questo ciclo (la macchina puo' smettere di
        riportarlo a fine ciclo).
        """
        key = program_key(label)
        if key == DEFAULT_PROGRAM_KEY and self.current_program_key not in (
            None,
            DEFAULT_PROGRAM_KEY,
        ):
            return False
        label_text = (
            str(label).strip()
            if key != DEFAULT_PROGRAM_KEY and label
            else None
        )
        if (
            key == self.current_program_key
            and label_text == self.current_program_label
        ):
            return False
        self.current_program_key = key
        self.current_program_label = label_text
        return True

    def clear_current_program(self) -> None:
        self.current_program_key = None
        self.current_program_label = None

    # -- profili ---------------------------------------------------------
    def _profile(self, key: str) -> dict:
        return self.programs.setdefault(
            key,
            {
                "label": None,
                "duration_samples_s": [],
                "energy_samples_kwh": [],
                "duration_count": 0,
                "energy_count": 0,
            },
        )

    def profile_status(self, key: str | None = None) -> dict:
        """Statistiche abituali di un programma (default: corrente)."""
        key = key or self.current_program_key or DEFAULT_PROGRAM_KEY
        profile = self.programs.get(key) or {}
        durations = list(profile.get("duration_samples_s") or [])
        energies = list(profile.get("energy_samples_kwh") or [])
        duration_median = _median(durations)
        energy_median = _median(energies)
        return {
            "program_key": key,
            "program": profile.get("label")
            or (self.current_program_label if key == self.current_program_key else None),
            "duration_samples": int(profile.get("duration_count") or 0),
            "energy_samples": int(profile.get("energy_count") or 0),
            "typical_duration_s": (
                round(duration_median) if duration_median else None
            ),
            "typical_duration_min": (
                round(duration_median / 60) if duration_median else None
            ),
            "typical_energy_kwh": (
                round(energy_median, 3) if energy_median is not None else None
            ),
            "duration_range_s": (
                [round(min(durations)), round(max(durations))]
                if durations
                else None
            ),
            "energy_range_kwh": (
                [round(min(energies), 3), round(max(energies), 3)]
                if energies
                else None
            ),
            "duration_confidence": _confidence(
                int(profile.get("duration_count") or 0), durations
            ),
            "energy_confidence": _confidence(
                int(profile.get("energy_count") or 0), energies
            ),
        }

    def all_profiles_status(self) -> list[dict]:
        return [
            self.profile_status(key) for key in sorted(self.programs)
        ]

    def _overall_durations(self) -> list[float]:
        values: list[float] = []
        for profile in self.programs.values():
            values.extend(profile.get("duration_samples_s") or [])
        return values[-MAX_SAMPLES:]

    # -- previsione fine --------------------------------------------------
    def predicted_finish(
        self, started_at: float | None, min_samples: int = 2
    ) -> dict | None:
        """Fine prevista = inizio + durata abituale (mediana).

        Preferisce il profilo del programma corrente; se quel
        programma non ha abbastanza campioni ripiega sul complesso
        dei programmi dell'elettrodomestico, dichiarandolo in
        ``source``. None se non c'e' base sufficiente: mai inventata.
        """
        if started_at is None:
            return None
        status = self.profile_status()
        durations = list(
            (self.programs.get(status["program_key"]) or {}).get(
                "duration_samples_s"
            )
            or []
        )
        source = "learned_program"
        count = status["duration_samples"]
        if len(durations) < max(min_samples, 1):
            overall = self._overall_durations()
            if len(overall) >= max(min_samples, 1) and len(overall) > len(durations):
                durations = overall
                count = sum(
                    int(p.get("duration_count") or 0)
                    for p in self.programs.values()
                )
                source = "learned_overall"
            else:
                return None
        typical = _median(durations)
        if not typical:
            return None
        return {
            "finish_at": started_at + typical,
            "typical_duration_s": round(typical),
            "samples": count,
            "confidence": _confidence(count, durations),
            "source": source,
            "program_key": status["program_key"],
            "program": status["program"],
        }

    # -- chiusura ciclo: anomalie + apprendimento -------------------------
    def record_cycle(
        self,
        duration_s: float | None,
        energy_kwh: float | None,
        now: float,
        min_samples: int = 5,
        duration_tolerance_pct: float = 30.0,
        energy_tolerance_pct: float = 40.0,
    ) -> dict:
        """Valuta anomalie contro il profilo appreso, poi apprende.

        Il confronto avviene PRIMA di aggiungere il campione, cosi'
        il ciclo anomalo non allarga subito la propria banda. Con
        meno di ``min_samples`` campioni per quella metrica nessuna
        anomalia viene segnalata (base insufficiente).
        """
        key = self.current_program_key or DEFAULT_PROGRAM_KEY
        label = self.current_program_label
        profile = self._profile(key)
        if label:
            profile["label"] = label
        anomalies: list[dict] = []
        checks = (
            (
                "duration",
                duration_s,
                list(profile.get("duration_samples_s") or []),
                int(profile.get("duration_count") or 0),
                duration_tolerance_pct,
            ),
            (
                "energy",
                energy_kwh,
                list(profile.get("energy_samples_kwh") or []),
                int(profile.get("energy_count") or 0),
                energy_tolerance_pct,
            ),
        )
        for kind, value, samples, count, tolerance_pct in checks:
            if value is None or count < max(min_samples, 1) or not samples:
                continue
            typical = _median(samples)
            if not typical or typical <= 0:
                continue
            tolerance = max(tolerance_pct, 0.0) / 100.0
            low = typical * (1.0 - tolerance)
            high = typical * (1.0 + tolerance)
            if value < low or value > high:
                anomalies.append(
                    {
                        "kind": kind,
                        "value": round(float(value), 3),
                        "typical": round(float(typical), 3),
                        "low": round(low, 3),
                        "high": round(high, 3),
                        "samples": count,
                        "direction": "low" if value < low else "high",
                    }
                )
        if duration_s is not None and duration_s > 0:
            profile["duration_samples_s"] = (
                list(profile.get("duration_samples_s") or [])
                + [float(duration_s)]
            )[-MAX_SAMPLES:]
            profile["duration_count"] = (
                int(profile.get("duration_count") or 0) + 1
            )
        if energy_kwh is not None and energy_kwh >= 0:
            profile["energy_samples_kwh"] = (
                list(profile.get("energy_samples_kwh") or [])
                + [float(energy_kwh)]
            )[-MAX_SAMPLES:]
            profile["energy_count"] = (
                int(profile.get("energy_count") or 0) + 1
            )
        self.last_result = {
            "at": now,
            "program_key": key,
            "program": label or profile.get("label"),
            "duration_s": duration_s,
            "energy_kwh": energy_kwh,
            "anomalies": anomalies,
            "anomaly": bool(anomalies),
        }
        self.clear_current_program()
        return self.last_result

    # -- persistenza -------------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "programs": {
                key: {
                    "label": profile.get("label"),
                    "duration_samples_s": list(
                        profile.get("duration_samples_s") or []
                    ),
                    "energy_samples_kwh": list(
                        profile.get("energy_samples_kwh") or []
                    ),
                    "duration_count": int(
                        profile.get("duration_count") or 0
                    ),
                    "energy_count": int(profile.get("energy_count") or 0),
                }
                for key, profile in self.programs.items()
            },
            "current_program_key": self.current_program_key,
            "current_program_label": self.current_program_label,
            "last_result": self.last_result,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "CycleStatsTracker":
        tracker = cls()
        if not data:
            return tracker
        for key, profile in (data.get("programs") or {}).items():
            if not isinstance(profile, dict):
                continue
            tracker.programs[str(key)] = {
                "label": profile.get("label"),
                "duration_samples_s": [
                    float(v)
                    for v in (profile.get("duration_samples_s") or [])
                ][-MAX_SAMPLES:],
                "energy_samples_kwh": [
                    float(v)
                    for v in (profile.get("energy_samples_kwh") or [])
                ][-MAX_SAMPLES:],
                "duration_count": int(profile.get("duration_count") or 0),
                "energy_count": int(profile.get("energy_count") or 0),
            }
        tracker.current_program_key = data.get("current_program_key")
        tracker.current_program_label = data.get("current_program_label")
        last = data.get("last_result")
        tracker.last_result = last if isinstance(last, dict) else None
        return tracker


# -- energia / costo mensile ----------------------------------------------
# Dal sensore energia totale cumulativo (kWh): ogni delta positivo
# osservato va nel mese (ora locale) della lettura. La prima lettura
# e' solo baseline e non conta. Un reset del contatore (lettura che
# cala) conta la nuova lettura come delta, come nel calcolo energia
# ciclo. Denominatore dichiarato: tracking_since + numero di delta
# conteggiati per mese; un delta maturato a HA spento viene attribuito
# al mese della prima lettura successiva (limite dichiarato).


def previous_month_key(month_key: str) -> str:
    """'2026-01' -> '2025-12'."""
    year, _, month = month_key.partition("-")
    year_i, month_i = int(year), int(month)
    if month_i == 1:
        return f"{year_i - 1:04d}-12"
    return f"{year_i:04d}-{month_i - 1:02d}"


@dataclass
class MonthlyEnergyTracker:
    """Energia per mese da delta del contatore cumulativo."""

    months: dict = field(default_factory=dict)
    # "YYYY-MM" -> {"energy_kwh": float, "deltas": int,
    #               "first_at": epoch, "last_at": epoch}
    last_reading_kwh: float | None = None
    last_reading_at: float | None = None
    tracking_since: float | None = None
    max_months: int = 13

    def update(
        self, reading_kwh: float | None, now: float, month_key: str
    ) -> bool:
        """Registra una lettura cumulativa. True se stato cambiato."""
        if reading_kwh is None:
            return False
        try:
            reading = float(reading_kwh)
        except (TypeError, ValueError):
            return False
        if reading < 0:
            return False
        if self.last_reading_kwh is None:
            self.last_reading_kwh = reading
            self.last_reading_at = now
            if self.tracking_since is None:
                self.tracking_since = now
            return True
        if reading == self.last_reading_kwh:
            return False
        delta = reading - self.last_reading_kwh
        if delta < 0:
            # Reset contatore: la nuova lettura e' il consumo dal reset.
            delta = reading
        self.last_reading_kwh = reading
        self.last_reading_at = now
        if delta <= 0:
            return True
        bucket = self.months.setdefault(
            month_key,
            {
                "energy_kwh": 0.0,
                "deltas": 0,
                "first_at": now,
                "last_at": now,
            },
        )
        bucket["energy_kwh"] = round(
            float(bucket.get("energy_kwh") or 0.0) + delta, 3
        )
        bucket["deltas"] = int(bucket.get("deltas") or 0) + 1
        bucket["last_at"] = now
        if len(self.months) > self.max_months:
            for old in sorted(self.months)[: -self.max_months]:
                del self.months[old]
        return True

    def month_status(self, month_key: str) -> dict:
        bucket = self.months.get(month_key) or {}
        return {
            "month": month_key,
            "energy_kwh": round(float(bucket.get("energy_kwh") or 0.0), 3),
            "deltas": int(bucket.get("deltas") or 0),
            "first_at": bucket.get("first_at"),
            "last_at": bucket.get("last_at"),
        }

    def status(self, current_month_key: str) -> dict:
        """Mese corrente/precedente con denominatore dichiarato."""
        return {
            "current": self.month_status(current_month_key),
            "previous": self.month_status(
                previous_month_key(current_month_key)
            ),
            "tracking_since": self.tracking_since,
            "last_reading_kwh": self.last_reading_kwh,
            "last_reading_at": self.last_reading_at,
            # Base di calcolo esplicita, mai implicita.
            "basis": (
                "sum of observed positive deltas of the cumulative "
                "energy sensor; first reading is baseline only; a "
                "delta accrued while Home Assistant was off is "
                "attributed to the month of the next reading"
            ),
        }

    def to_dict(self) -> dict:
        return {
            "months": {
                key: dict(bucket) for key, bucket in self.months.items()
            },
            "last_reading_kwh": self.last_reading_kwh,
            "last_reading_at": self.last_reading_at,
            "tracking_since": self.tracking_since,
        }

    @classmethod
    def from_dict(cls, data: dict | None) -> "MonthlyEnergyTracker":
        tracker = cls()
        if not data:
            return tracker
        for key, bucket in (data.get("months") or {}).items():
            if isinstance(bucket, dict):
                tracker.months[str(key)] = {
                    "energy_kwh": float(bucket.get("energy_kwh") or 0.0),
                    "deltas": int(bucket.get("deltas") or 0),
                    "first_at": bucket.get("first_at"),
                    "last_at": bucket.get("last_at"),
                }
        for attr in (
            "last_reading_kwh",
            "last_reading_at",
            "tracking_since",
        ):
            value = data.get(attr)
            setattr(tracker, attr, float(value) if value is not None else None)
        return tracker
