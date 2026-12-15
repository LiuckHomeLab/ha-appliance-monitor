## 0.4.20

- Gestione carichi: se l'elettrodomestico ha un sensore di consumo
  istantaneo (`power_entity`, W o kW), alla pausa automatica si segna
  la misura vera e la ripresa con margine la usa al posto della
  stima. Priorità: sensore > potenza tipica > calo potenza casa.
- Card Casa: consumo misurato senza `~` («820 W misurati»), stime con
  `~`; in funzione mostra il consumo istantaneo se il sensore c'è.
- Attributi carichi: `power_entity`, `current_draw_w`,
  `estimate_source` (`sensore`/`typical`/`drop`).
- Etichette opzioni chiarite: il sensore consumo serve a rilevamento
  ciclo e gestione carichi; potenza tipica solo come stima di
  ripiego. Sensore consumo in kW normalizzato anche per il ciclo.
