## 0.4.21

Include anche la 0.4.20 (sensore consumo istantaneo per la ripresa
con margine) se si aggiorna da una versione precedente.

- **Climatizzatori come carichi gestiti** (opt-in): nelle opzioni
  della voce Casa fino a 4 slot clima, ciascuno con entità climate,
  abilitazione, priorità, potenza tipica e sensore consumo
  opzionale. Svuotare l'entità rimuove lo slot. Le zone di
  riscaldamento a gas non sono incluse di default.
- Pausa clima = spegnimento salvando modo HVAC, temperatura,
  preset, ventola e swing; ripresa = ripristino dello stato
  salvato. Se il clima viene riacceso a mano mentre è in pausa
  automatica, esce dalla gestione carichi (non lo si combatte).
- Stessa logica di margine degli elettrodomestici: consumo da
  sensore > potenza tipica > calo potenza casa; ripresa solo se
  potenza attuale + consumo del clima resta sotto soglia. Priorità
  intercalata con gli elettrodomestici nello stesso ordine di
  sacrificio.
- Protezione compressore: ripresa non prima di 3 minuti dalla
  pausa, nuova pausa non prima di 5 minuti dalla ripresa
  (anti short-cycle; nel frattempo si pausano altri carichi).
- Card Casa: righe clima con ❄️, stato spento/in funzione/in
  pausa, W misurati o stimati e soglia di ripresa. Attributi
  carichi: `kind`, `entity_id`. Eventi pausa/ripresa con `kind`
  ed `entity_id`.
