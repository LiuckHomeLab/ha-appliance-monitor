## Appliance Monitor v0.4.1

Card più leggibile: i valori grezzi delle entità informative e delle
opzioni di programmazione vengono formattati in italiano (o inglese,
secondo la lingua di Home Assistant).

- Tempo rimanente in minuti interi: `1.06666666666667 h` → `64 min`.
- Nomi programma ripuliti e tradotti: `dishcare_dishwasher_program_auto2`
  → **Automatico**, `eco50` → **Eco 50°**, `intensive` → **Intensivo**,
  `quick` → **Rapido**, `glass` → **Bicchieri**, `favorite` → **Preferito**,
  `machine_care` → **Cura macchina**, e altri.
- Fasi tradotte: `mainwash` → **Lavaggio principale**, `prerinse` →
  **Prelavaggio**, `finalrinse` → **Risciacquo finale**, `drying` →
  **Asciugatura**, `delayedstart` → **Avvio ritardato**, e altre.
- Numeri arrotondati a massimo un decimale: `45.0 %` → `45 %`.
- Vale anche per le etichette dei select di programmazione: cambia solo
  il testo mostrato, il valore inviato al servizio resta l'originale.
- Valori già leggibili e date/ore ISO restano invariati.

Nessuna modifica funzionale a monitoraggio, notifiche o gestione carichi.

- Previsioni Home Connect parlanti: i sensori "Previsione energia" e
  "Previsione acqua" (percentuali rispetto a un massimo di riferimento)
  vengono mostrati come **Energia stimata ≈X,XX kWh** e **Acqua stimata
  ≈X,X l**. Basi configurabili nella config della card:
  `forecast_energy_base_kwh` (default 2.1) e `forecast_water_base_l`
  (default 21), ricavate dai valori dell'app Home Connect. Gli altri
  sensori in percentuale restano invariati.
