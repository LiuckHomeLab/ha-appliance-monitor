## Appliance Monitor v0.1.0

Prima versione: monitoraggio elettrodomestici **senza potenza istantanea**.

### Novità
- Configurazione da interfaccia, un elettrodomestico alla volta (lavatrice, asciugatrice, lavastoviglie, forno, frigorifero, microonde, generico)
- Sorgenti tutte opzionali e configurabili, in priorità: binary "in esecuzione" → stato testuale (valori configurabili) → potenza istantanea come fallback per prese smart
- Sensori: stato (spento / in funzione / finito da svuotare), in funzione, energia ciclo in corso e ultimo ciclo (con sensore energia totale), durata ultimo ciclo, cicli totali, fine stimata
- Pulsante "segna come svuotato" e reset automatico con sensore porta
- Notifiche opzionali su un unico servizio notify a scelta: avvio ciclo e fine ciclo con toggle separati (fine con durata ed energia, avvio con fine stimata se disponibile)
- Notifiche mancanza prodotti: lista libera di sensori (detersivo, ammorbidente, sale, brillantante...), allarme da binary_sensor on, valore testuale configurabile o numerico a 0; notifica solo sulla transizione, promemoria 24h opzionale, niente avvisi per allarmi già presenti all'avvio
- Avvisi manutenzione/machine care: lista libera separata (pulizia cestello, cura lavastoviglie...), allarme da binary on, valore testuale o countdown cicli alla soglia configurabile, stesso anti-spam e promemoria 24h
- Eventi `appliance_monitor_cycle_started` / `_finished` / `_product_low` / `_maintenance_due` per automazioni proprie (emessi anche senza servizio notify)
- Debounce di fine ciclo e durata minima configurabili; stato persistente tra riavvii
- Card Lovelace inclusa `custom:appliance-monitor-card`, si registra da sola: **illustrazione grande a sinistra, anello percentuale separato a destra** (% e COMPLETATO), pill di stato, metriche, chip e azioni. Sensore avanzamento 0–100 opzionale in configurazione (es. `sensor.lavatrice_avanzamento_percentuale`, `sensor.asciugatrice_avanzamento_percentuale`, `sensor.cucina_lavastoviglie_avanzamento_programma`), anello pieno verde a ciclo finito
- **Illustrazioni elettrodomestici integrate** dettagliate, una per tipo (lavatrice, asciugatrice, lavastoviglie, forno, frigorifero, microonde, generico), tutte nello stesso stile con gradienti, vetro scuro e animazioni in funzione (tamburo, onde, calore). Campo immagine opzionale come override (percorso `/local/...` o URL), con fallback all'illustrazione integrata
- Comando dalla card (opzionale): entità avvio/pausa/arresto configurabili (button o switch), pulsanti attivi solo quando sensati e conferma prima dell'arresto
- Programmazione dalla card: lista libera di entità di controllo (select/switch/number/button/input_*) mostrata in sezione espandibile, ognuna col controllo del suo dominio — nessuna marca assunta
- Sensore abilitazione controllo remoto opzionale (es. Smart Control Samsung): se configurato e non attivo, la card mostra solo il monitoraggio, senza comandi né programmazione; ricompaiono quando si attiva
- Traduzioni italiano e inglese

### Esempio configurazione comandi (Samsung SmartThings)
Lavatrice: avvio/pausa/arresto `button.lavatrice_avvio`, `button.lavatrice_pausa`, `button.lavatrice_arresto`; programmazione `select.lavatrice_ciclo`, `select.lavatrice_temperatura`, `select.lavatrice_centrifuga`, `select.lavatrice_risciacquo`, `switch.lavatrice_prelavaggio`, `switch.lavatrice_intensivo`, `number.lavatrice_ritardo_di_avvio`; controllo remoto `binary_sensor.lavatrice_smart_control`. Asciugatrice analoga (`button.asciugatrice_*`, `select.asciugatrice_ciclo` ecc., `binary_sensor.asciugatrice_smart_control`).

### Esempio notifiche
 Lavatrice: avvio+fine attivi, prodotti `binary_sensor.lavatrice_aggiungi_detersivo` e `binary_sensor.lavatrice_aggiungi_ammorbidente`, manutenzione `sensor.lavatrice_pulizia_cestello_fra`. Asciugatrice: avvio+fine. Lavastoviglie: avvio+fine, prodotti `sensor.cucina_lavastoviglie_sale` e `sensor.cucina_lavastoviglie_brillantante`, manutenzione `sensor.cucina_lavastoviglie_promemoria_cura_lavastoviglie`. Servizio notify es. `notify.famiglia`. Dopo l'installazione disattiva le vecchie automazioni di notifica inizio/fine, mancanza prodotti e manutenzione (es. pulizia cestello) per evitare doppioni.

### Installazione
Aggiungi il repository al Marketplace/HACS come repository personalizzato, scarica Appliance Monitor, riavvia Home Assistant e aggiungi l'integrazione da Impostazioni → Dispositivi e servizi (una volta per elettrodomestico).
