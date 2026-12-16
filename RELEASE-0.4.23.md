## 0.4.23

- **Climatizzatori come dispositivi propri**: ogni climatizzatore è
  ora una voce dell'integrazione (menu «Climatizzatore» accanto a
  elettrodomestico e Casa), non più uno slot nelle opzioni della
  voce Casa. Campi: nome, entità climate, abilitazione alla pausa
  automatica, priorità, potenza tipica (default 1200 W), sensore
  consumo istantaneo opzionale; tutto modificabile dalle opzioni
  della voce (svuotare il sensore lo cancella davvero).
- Ogni voce clima crea un **dispositivo dedicato** con
  `sensor.<nome>_stato` (spento/in funzione/in pausa da gestione
  carichi, con attributi modo HVAC, priorità, potenza tipica e
  consumo), `binary_sensor.<nome>_in_funzione` e, se il sensore
  consumo è configurato, `sensor.<nome>_potenza` (W).
- **Migrazione automatica**: gli slot clima configurati nelle
  opzioni Casa (v0.4.21/0.4.22) vengono importati come voci proprie
  al primo avvio dopo l'aggiornamento, conservando priorità,
  potenza tipica e sensore; uno slot disabilitato diventa una voce
  con pausa automatica disabilitata. Poi gli slot vengono azzerati.
  Se una voce clima per la stessa entità esiste già, lo slot viene
  ignorato (niente duplicati); se l'import fallisce, lo slot resta
  attivo come prima. Un clima in pausa automatica durante
  l'aggiornamento resta riprendibile (chiave legacy rimappata sul
  nuovo entry_id, stato salvato conservato).
- Gestione carichi invariata per i clima: pausa spegnendo con
  salvataggio modo/temperatura/preset/ventola/swing, ripresa con
  ripristino e margine (potenza attuale + consumo < soglia),
  protezione compressore 3/5 minuti, riaccensione manuale fuori
  dalla gestione. Card Casa invariata.
- Include la 0.4.22: icone per tutti i carichi nella card Casa.
