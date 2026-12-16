## 0.4.24

- **Partenza ritardata riconosciuta**: nuovo stato `scheduled`
  (Programmata) per lavatrice, asciugatrice e lavastoviglie
  programmabili. Rilevata dai valori testuali di avanzamento, fase
  o stato macchina — `delaywash` (lavatrice Samsung), `delaydry`
  (asciugatrice Samsung), `delayedstart` (lavastoviglie Home
  Connect), `scheduled`, "partenza ritardata", "in attesa" —
  anche quando il valore sta in un'entità sorella di quella
  configurata (es. `sensor.lavatrice_avanzamento_2` accanto alla
  percentuale `sensor.lavatrice_avanzamento_percentuale`), senza
  bisogno di riconfigurare nulla.
- Card elettrodomestico in partenza ritardata: pill blu
  "◷ PROGRAMMATA", testo "Partenza ritardata · fine stimata HH:MM",
  cestello fermo, anello senza percentuale fuorviante,
  programmazione nascosta, **Arresto attivo** per annullare,
  Avvio/Pausa disabilitati.
- **Niente notifica di avvio** alla programmazione: la notifica
  "ciclo avviato" parte alla partenza vera; durata ed energia del
  ciclo contano da lì. Annullare la partenza ritardata torna a
  `off` senza eventi né conteggio cicli. Se lo stato era rimasto
  `running` da prima dell'aggiornamento, il falso avvio viene
  azzerato.
- **Gestione carichi**: un elettrodomestico programmato non è un
  carico attivo e non viene mai messo in pausa; nella card Casa
  compare come "programmata" in blu.
- Sensore stato: nuova opzione enum `scheduled`, attributi
  `progress_state` e `scheduled`.
