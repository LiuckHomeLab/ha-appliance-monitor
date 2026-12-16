"""Costruzione dei dati salvati dall'options flow (logica pura, testabile).

La configurazione effettiva e' ``{**entry.data, **entry.options}``: i
valori originali stanno in ``entry.data`` e le modifiche in
``entry.options``. Se un campo opzionale viene svuotato nel form, la
chiave sparisce dall'input: senza un marcatore esplicito, il merge
farebbe riemergere il valore originale da ``entry.data`` e il campo
non si potrebbe mai cancellare (bug visto dal vivo il 14/12/2026 con
``remote_control_entity``: tolto dalle opzioni, restava attivo).

Per questo ogni campo opzionale svuotato viene salvato come ``None``
nelle opzioni: nel merge sovrascrive il valore originale e tutti i
consumatori trattano ``None`` come "non configurato".
"""

from __future__ import annotations

from typing import Any, Iterable


def build_options(
    user_input: dict[str, Any], optional_keys: Iterable[str],
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Dati da salvare nelle opzioni a partire dall'input del form.

    I valori vuoti (``None``, ``""``, ``[]``) vengono rimossi, tranne
    per le chiavi opzionali: quelle restano come ``None`` esplicito,
    anche se assenti dall'input, cosi' cancellano il valore originale
    salvato in ``entry.data``.
    """
    optional = tuple(optional_keys)
    # Salvataggio parziale (es. via REST): le chiavi non presenti
    # nell'input conservano il valore esistente invece di sparire
    # dalle opzioni e far riemergere entry.data (soglia Casa 90 -> 100).
    data = {
        key: value
        for key, value in (existing or {}).items()
        if key not in optional and value not in (None, "", [])
    }
    data.update({
        key: value
        for key, value in user_input.items()
        if value not in (None, "", [])
    })
    for key in optional:
        if key not in data:
            data[key] = None
    return data
