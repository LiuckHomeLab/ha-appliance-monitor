# Appliance Monitor

![Appliance Monitor](custom_components/appliance_monitor/brand/logo.png)

Monitoraggio elettrodomestici per Home Assistant: stato del ciclo
(spento / programmata / in funzione / in pausa / finito da svuotare), energia per ciclo, durata,
conteggio cicli e notifiche di avvio/fine ciclo e mancanza prodotti —
**senza bisogno della potenza
istantanea**.

## Come rileva il ciclo

Le sorgenti sono tutte opzionali e configurabili, in ordine di priorità:

1. **binary_sensor "in esecuzione"** (es. SmartThings Samsung, LG ThinQ,
   Home Connect) — la via consigliata;
2. **sensore di stato testuale** (valori tipo `run`, `wash`, `dry`,
   configurabili);
3. **potenza istantanea** con soglie di avvio/fine — fallback per prese
   smart su elettrodomestici non connessi.

La **partenza ritardata** viene riconosciuta dai valori testuali di
avanzamento/fase/stato (`delaywash` lavatrice Samsung, `delaydry`
asciugatrice Samsung, `delayedstart` lavastoviglie Home Connect,
`scheduled`, "partenza ritardata", ...), anche quando stanno in
un'entità sorella di quella configurata (la percentuale di
avanzamento non basta): lo stato diventa `scheduled` (card:
"◷ PROGRAMMATA", fine stimata, niente animazione), senza notifica di
avvio; tempi ed energia del ciclo partono solo alla partenza vera,
e la gestione carichi non la considera un carico attivo. Annullare
la partenza ritardata torna a `off` senza eventi.

Se configuri anche il sensore di **energia totale (kWh)**, calcola
l'energia del ciclo in corso e dell'ultimo ciclo. Il sensore porta
(opzionale) resetta automaticamente lo stato "finito da svuotare".

## Entità create (per elettrodomestico)

| Entità | Descrizione |
|---|---|
| `sensor.<nome>_stato` | `off` / `scheduled` / `running` / `paused` / `finished` |
| `binary_sensor.<nome>_in_funzione` | ciclo in corso |
| `sensor.<nome>_energia_ciclo` | kWh ciclo in corso (se energia configurata) |
| `sensor.<nome>_energia_ultimo_ciclo` | kWh ultimo ciclo |
| `sensor.<nome>_durata_ultimo_ciclo` | minuti |
| `sensor.<nome>_cicli_totali` | contatore persistente |
| `sensor.<nome>_fine_stimata` | passthrough (se configurata) |
| `button.<nome>_segna_svuotato` | reset `finished → off` |
| `sensor.<nome>_costo_ultimo_ciclo` | costo stimato € ultimo ciclo (se energia configurata; ignoto senza energia/tariffa) |
| `binary_sensor.<nome>_sensore_offline` | problema sensore offline (se allarme offline attivo) |
| `sensor.<nome>_manutenzione_<n>` | giorni alla manutenzione n (se configurata) |
| `button.<nome>_segna_manutenzione_<n>` | segna fatta la manutenzione n |
| `binary_sensor.<nome>_manutenzione_scaduta` | problema manutenzione scaduta (se configurata) |
| `sensor.<nome>_fine_prevista` | fine prevista: ETA nativa o appresa (v0.6.0) |
| `sensor.<nome>_durata_abituale` | durata abituale appresa, minuti (v0.6.0) |
| `binary_sensor.<nome>_ciclo_anomalo` | ultimo ciclo fuori banda appresa (v0.6.0) |
| `sensor.<nome>_energia_mese_corrente` | kWh mese corrente (se energia configurata, v0.6.0) |
| `sensor.<nome>_costo_mese_corrente` | costo € mese corrente (se energia configurata, v0.6.0) |

Tipi supportati: lavatrice, asciugatrice, lavastoviglie, forno,
frigorifero, congelatore, microonde, generico. Frigo/congelatore si
possono monitorare anche da sola presa smart (potenza con soglie
avvio/fine) o dai soli sensori temperatura/porta: con sensore
temperatura e soglia allarme (default -12 °C) la card mostra
temperatura, porta, consumo e pill ALLARME/PORTA APERTA, e il backend
notifica ⚠️ se la temperatura resta sopra soglia oltre il ritardo
configurato (default 30 min, niente falsi allarmi da apertura
porta/sbrinamento) o se la porta resta aperta troppo a lungo
(default 5 min), con notifica ✅ di rientro. Una notifica per
episodio, sul servizio notify configurato (eventi
`appliance_monitor_cold_alarm` / `..._recovered` per le automazioni). Si aggiunge un elettrodomestico alla
volta da **Impostazioni → Dispositivi e servizi → Aggiungi integrazione →
Appliance Monitor**; ripeti per gli altri.

## Card Lovelace inclusa

```yaml
type: custom:appliance-monitor-card
entity: sensor.lavatrice_stato
# title: Lavatrice        # opzionale
```

Illustrazione grande dell'elettrodomestico a sinistra, anello
percentuale separato a destra con % e "COMPLETATO", pill di stato,
griglia metriche (fine stimata, energia, durata, cicli), chip avvisi,
azioni e pulsante "segna svuotato" quando ha finito. La card si
registra da sola, nessuna risorsa da aggiungere a mano.

Esempi per tutti i tipi supportati (dati di esempio):

| Lavatrice | Asciugatrice | Lavastoviglie |
|---|---|---|
| ![Card lavatrice](docs/images/card-lavatrice.png) | ![Card asciugatrice](docs/images/card-asciugatrice.png) | ![Card lavastoviglie](docs/images/card-lavastoviglie.png) |
| **Forno** | **Frigorifero** | **Microonde** |
| ![Card forno](docs/images/card-forno.png) | ![Card frigorifero](docs/images/card-frigorifero.png) | ![Card microonde](docs/images/card-microonde.png) |
| **Generico** | | |
| ![Card generico](docs/images/card-generico.png) | | |


In configurazione (anche da **Configura**) puoi indicare:

- **sensore avanzamento percentuale** (opzionale, 0–100): alimenta
  l'anello percentuale separato a destra dell'illustrazione. A ciclo
  finito l'anello è pieno verde (100%), da spento è vuoto. Senza
  sensore, in funzione mostra "—". Esempi: lavatrice
  `sensor.lavatrice_avanzamento_percentuale`, asciugatrice
  `sensor.asciugatrice_avanzamento_percentuale`, lavastoviglie
  `sensor.cucina_lavastoviglie_avanzamento_programma`;
- **entità informative per la card** (lista libera opzionale,
  `sensor`/`binary_sensor`/`switch`/`select`/`number`): la card le
  mostra **sempre**, anche a riposo e con controllo remoto disattivo.
  `sensor`/`select`/`number` diventano metriche con nome e unità
  (programma attivo, fase programma, durata prevista, avvio tra,
  previsione energia/acqua...), `binary_sensor`/`switch` diventano
  chip colorate con stato leggibile (porta, connessione,
  alimentazione...). In più, i sensori **mancanza prodotti** e
  **manutenzione** configurati compaiono come chip ok/allarme
  (verde ✓ / rosso ⚠) anche se le notifiche sono spente. Esempio
  lavastoviglie Home Connect: info =
  `sensor.cucina_lavastoviglie_programma_attivo`,
  `sensor.cucina_lavastoviglie_fase_programma`,
  `sensor.cucina_lavastoviglie_previsione_energia`,
  `sensor.cucina_lavastoviglie_previsione_acqua`,
  `binary_sensor.cucina_lavastoviglie_porta`,
  `binary_sensor.cucina_lavastoviglie_connessione`,
  `switch.cucina_lavastoviglie_alimentazione`; prodotti =
  `sensor.cucina_lavastoviglie_sale`,
  `sensor.cucina_lavastoviglie_brillantante`; manutenzione =
  `sensor.cucina_lavastoviglie_promemoria_cura_lavastoviglie`;
- **immagine elettrodomestico**: di default la card usa le
  **illustrazioni integrate** dettagliate, una per tipo (lavatrice,
  asciugatrice, lavastoviglie, forno, frigorifero, microonde,
  generico), tutte nello stesso stile (gradienti, vetro scuro,
  animazioni in funzione: tamburo che ruota, onde in lavastoviglie,
  calore in forno/microonde). Il campo immagine resta come override
  opzionale (percorso `/local/...` o URL); vuoto = illustrazione
  integrata, che ricompare anche se l'immagine non si carica.

## Card climatizzatore inclusa

```yaml
type: custom:appliance-climate-card
entity: climate.clima_piano_terra
# title: Clima piano terra   # opzionale
# info_entities:             # opzionali, metriche/chip
#   - sensor.umidita
#   - binary_sensor.finestra
```

Stesso stile delle card elettrodomestici: illustrazione split a
sinistra con aria animata per modalità (raffreddamento blu, auto
teal, deumidificazione azzurra con gocce, riscaldamento arancio,
solo ventola grigia, spento senza aria), cerchio a destra con
temperatura attuale e target regolabile con −/+ (passo
`target_temp_step`, limiti min/max dell'entità), pill di stato,
pulsanti modo etichettati con icone (solo i `hvac_modes`
disponibili), select velocità ventola e oscillazione (solo se
l'entità le espone), metriche modalità/ventola/oscillazione/target
e chip. Le `info_entities` opzionali seguono la stessa regola
delle card elettrodomestici: `sensor`/`select`/`number` metriche,
`binary_sensor`/`switch` chip. Etichette italiano/inglese secondo
la lingua di Home Assistant. Nessuna configurazione
nell'integrazione: la card legge tutto dall'entità `climate.*` e
usa i servizi `climate.set_hvac_mode`, `set_temperature`,
`set_fan_mode`, `set_swing_mode`. Si registra da sola insieme
all'altra card, nessuna risorsa da aggiungere a mano.

![Card climatizzatore in raffreddamento](docs/images/card-clima.png)

## Comandi e programmazione dalla card (opzionale)

In configurazione (anche da **Configura** su un elettrodomestico già
aggiunto) puoi indicare, tutti opzionali:

- **entità comando avvio / pausa / arresto**: `button` o `switch` (es.
  Samsung SmartThings `button.lavatrice_avvio`, `button.lavatrice_pausa`,
  `button.lavatrice_arresto`). La card mostra i pulsanti solo se
  configurati: Avvio è disabilitato durante il ciclo, Pausa e Arresto
  sono attivi solo a ciclo in corso, e l'arresto chiede conferma;
- **lista libera di entità di controllo/programmazione**: seleziona le
  entità che vuoi comandare (`select`, `switch`, `number`, `button`,
  `input_select`, `input_boolean`, `input_number`). La card le mostra in
  una sezione espandibile **Programmazione**, ognuna col controllo adatto
  al dominio: menu per le select, interruttore per gli switch, slider +
  campo numerico per i number, pulsante per i button. Nessun nome o
  opzione è assunto: funziona con SmartThings, ThinQ, Home Connect o
  helper propri;
- **abilitazione controllo remoto** (`binary_sensor` o `switch`,
  opzionale): se configurata e non attiva (`off`/`unavailable`), la card
  mostra solo il monitoraggio: comandi e programmazione non compaiono
  affatto, senza avvisi né pulsanti disabilitati; info e chip restano
  visibili. Quando torna attiva (`on`), ricompaiono. Per Samsung è lo
  Smart Control, es. `binary_sensor.lavatrice_smart_control`: senza, le
  entità di comando esistono ma la macchina non risponde. Per la
  lavastoviglie Home Connect puoi usare lo switch di alimentazione,
  es. `switch.cucina_lavastoviglie_alimentazione`: finché è spento, la
  programmazione non è disponibile.

Esempio lavatrice Samsung (asciugatrice analoga):

- avvio/pausa/arresto: `button.lavatrice_avvio`, `button.lavatrice_pausa`,
  `button.lavatrice_arresto`
- programmazione: `select.lavatrice_ciclo`, `select.lavatrice_temperatura`,
  `select.lavatrice_centrifuga`, `select.lavatrice_risciacquo`,
  `switch.lavatrice_prelavaggio`, `switch.lavatrice_intensivo`,
  `number.lavatrice_ritardo_di_avvio` (più, se vuoi, quantità
  detersivo/ammorbidente)
- controllo remoto: `binary_sensor.lavatrice_smart_control`

Per l'asciugatrice: `button.asciugatrice_avvio/pausa/arresto`,
`select.asciugatrice_ciclo`, `select.asciugatrice_livello_asciugatura`,
`select.asciugatrice_tempo_di_asciugatura`, `switch.asciugatrice_antipiega`,
`number.asciugatrice_ritardo_di_avvio`,
`binary_sensor.asciugatrice_smart_control`.

## Notifiche: avvio, fine ciclo, mancanza prodotti, manutenzione

In configurazione (anche da **Configura**) indichi un unico **servizio
notify** (es. `notify.famiglia`) e scegli cosa ricevere:

- **notifica avvio ciclo** e **notifica fine ciclo**: toggle separati.
  La fine include durata ed energia dell'ultimo ciclo, se disponibili;
  l'avvio include la fine stimata, se configurata;
- **sensori mancanza prodotti**: lista libera opzionale (`binary_sensor`
  e `sensor`) per detersivo, ammorbidente, sale, brillantante ecc.
  Allarme quando un `binary_sensor` va `on`, un sensore testuale assume
  un valore di allarme (predefiniti: `low`, `empty`, `refill`, `aggiungi`,
  `basso`, `vuoto`, `esaurito`...; personalizzabili) o un sensore
  numerico scende a 0. Notifica **solo sulla transizione** verso
  l'allarme, mai ripetuta finché persiste (promemoria ogni 24h
  attivabile); un allarme già presente all'avvio non notifica. Il testo
  usa il nome del sensore, es. "Lavatrice: Aggiungi detersivo".

- **sensori manutenzione / machine care**: lista libera separata dai
  prodotti (testi ed eventi distinti), stesso anti-spam. Allarme da
  `binary_sensor` on, valore testuale (`due`, `required`, `necessaria`,
  `promemoria`...; personalizzabili) o **countdown numerico** — es.
  cicli rimanenti alla pulizia cestello — quando scende alla soglia
  configurabile o sotto (default 0; metti es. 2 per essere avvisato con
  qualche ciclo di anticipo).

Se lasci il servizio notify vuoto non parte nessuna notifica, ma vengono
comunque emessi gli eventi `appliance_monitor_cycle_started`,
`appliance_monitor_cycle_finished` e `appliance_monitor_product_low` e `appliance_monitor_maintenance_due`
(con nome/tipo elettrodomestico e, per la fine, durata/energia), così
puoi gestire tutto con le tue automazioni.

Esempio (Samsung SmartThings + lavastoviglie):

- **Lavatrice**: avvio+fine attivi, prodotti
  `binary_sensor.lavatrice_aggiungi_detersivo`,
  `binary_sensor.lavatrice_aggiungi_ammorbidente`, manutenzione
  `sensor.lavatrice_pulizia_cestello_fra` (countdown cicli)
- **Asciugatrice**: avvio+fine attivi, nessun sensore prodotto
- **Lavastoviglie**: avvio+fine attivi, prodotti
  `sensor.cucina_lavastoviglie_sale`,
  `sensor.cucina_lavastoviglie_brillantante`, manutenzione
  `sensor.cucina_lavastoviglie_promemoria_cura_lavastoviglie`

> Se oggi hai automazioni di notifica inizio/fine ciclo o mancanza
> prodotti o manutenzione, **disattivale dopo l'installazione** per evitare doppioni:
> le sostituisce l'integrazione.

## Allarme offline, manutenzioni a intervallo, costo ciclo (v0.5.0)

- **Allarme sensore offline** (opt-in per elettrodomestico,
  consigliato per pompa risalita/salvamotore, frigo e freezer): se un
  sensore sorvegliato resta `unavailable`/`unknown` o sparisce per
  più del ritardo configurato, arriva una notifica ⚠️ e
  `binary_sensor.<nome>_sensore_offline` va on; al rientro notifica
  ✅. Una notifica per episodio. Allo startup il ritardo parte dalla
  prima valutazione: niente falsi allarmi mentre le integrazioni
  sorgente ripopolano gli stati, ma un sensore che non torna allarma
  comunque dopo il ritardo. Ritardo: per-elettrodomestico, altrimenti
  globale nella voce Casa, altrimenti 15 minuti. Entità sorvegliate:
  lista libera opzionale, altrimenti le sorgenti principali
  configurate (in esecuzione/stato/potenza/energia/temperatura/
  porta/sale). Eventi `appliance_monitor_sensor_offline` /
  `..._recovered`. Servizio notify quello dell'elettrodomestico,
  vuoto = solo eventi e binary_sensor.
- **Manutenzioni a intervallo**: fino a 4 compiti per
  elettrodomestico (nome + intervallo in giorni: brillantante,
  filtri, sale, pulizia lavatrice/asciugatrice...), distinti dai
  sensori manutenzione della macchina. Ultima esecuzione persistente,
  pulsante `button.<nome>_segna_manutenzione_<n>` per segnarla fatta
  (anche via `button.press` da automazioni), sensore con i giorni
  rimanenti e attributi ultima esecuzione/prossima scadenza,
  `binary_sensor.<nome>_manutenzione_scaduta`. Alla scadenza
  notifica 🔧 (disattivabile) con promemoria ogni 24h finché non
  viene segnata fatta; evento
  `appliance_monitor_maintenance_task_due`. Alla prima
  configurazione il conto parte da quel momento: prima scadenza
  dopo un intervallo intero. Servizio notify vuoto di default =
  nessuna notifica, restano eventi e sensori.
- **Costo stimato per ciclo**: tariffa €/kWh per-elettrodomestico o
  globale nella voce Casa (la locale vince; svuotarla torna alla
  globale). `sensor.<nome>_costo_ultimo_ciclo` e attributi
  `last_cycle_cost_eur` / `current_cycle_cost_eur` sul sensore stato;
  il costo compare anche nella notifica di fine ciclo e
  nell'evento `appliance_monitor_cycle_finished` (`cost_eur`).
  Senza energia misurata o senza tariffa il costo resta ignoto e
  viene omesso: nessun dato inventato.
- **Storico decisioni gestione carichi**: ogni pausa, ripresa,
  arresto ultima risorsa (nessun comando di ripresa: principio
  «pausa, non arresto, dove possibile»), override manuale e comando
  fallito viene registrato con motivo, potenza, soglia, consumo
  stimato e fonte della stima. Persistente, ultimi N eventi
  (configurabile nella voce Casa, default 50) negli attributi
  `decision_log` / `last_decision` di
  `sensor.casa_gestione_carichi`; gli eventi
  `appliance_monitor_load_paused` / `..._resumed` includono ora
  `action` e `reason`.

Svuotare un campo opzionale nelle opzioni (ritardo offline, entità
offline, tariffa, nome/intervallo manutenzione, ritardo e tariffa
globali Casa) lo cancella davvero: non riemerge il valore originale.

## Apprendimento cicli, anomalie, manutenzioni a cicli, costo mensile (v0.6.0)

- **Apprendimento per programma**: a ogni ciclo completato vengono
  registrati durata ed energia (se misurata) nel profilo del
  programma attivo. Il programma si distingue con il nuovo campo
  opzionale **sensore/select programma attivo**; senza, un unico
  profilo per elettrodomestico. Profili persistenti (mediana degli
  ultimi 30 campioni per metrica), con numero di campioni e
  confidenza (bassa/media/alta, da campioni e dispersione) in
  `sensor.<nome>_durata_abituale` e negli attributi `learning` del
  sensore stato. Disattivabile con **Apprendi durata/energia
  abituali**.
- **Anomalie di ciclo**: a fine ciclo, durata/energia fuori dalla
  banda appresa (mediana ± tolleranza configurabile, default durata
  30%, energia 40%) generano evento
  `appliance_monitor_cycle_anomaly`, `binary_sensor.<nome>_ciclo_anomalo`
  e notifica ⚠️ (disattivabile; servizio notify vuoto di default =
  solo eventi/sensori). Con meno campioni del minimo configurato
  (default 5) per quella metrica nessuna anomalia viene segnalata.
  Il confronto avviene prima di apprendere il nuovo campione.
- **Previsione fine senza ETA nativa**: `sensor.<nome>_fine_prevista`
  (timestamp) usa la fine stimata nativa se configurata e
  interpretabile (timestamp/epoch, attributo `source: native`);
  altrimenti inizio ciclo + durata abituale appresa del programma
  (`source: learned_program`, ripiego sul complesso dei programmi
  `learned_overall` se quel programma ha pochi campioni), con
  campioni/confidenza/minuti rimanenti negli attributi. Senza base
  sufficiente resta ignota: nessun dato inventato.
- **Manutenzioni anche per numero di cicli**: ogni compito accetta
  intervallo in giorni, in cicli, o entrambi (vale la prima
  scadenza che matura; es. pulizia cestello ogni 30 cicli o 90
  giorni). Contatore cicli persistente dall'ultima esecuzione;
  «segna fatta» azzera entrambi i conti. Attivando l'intervallo in
  cicli su un elettrodomestico con storico, la baseline parte da
  quel momento (niente scadenza immediata). Sensore con giorni o
  cicli rimanenti e attributi `cycles_since`/`cycles_left`/
  `due_reason`; evento e notifica 🔧 come per i giorni.
- **Costo mensile per elettrodomestico**: `sensor.<nome>_energia_mese_corrente`
  e `sensor.<nome>_costo_mese_corrente` (tariffa già esistente,
  locale o globale Casa; costo ignoto senza tariffa), con energia/
  costo del mese precedente negli attributi. Base dichiarata negli
  attributi (`basis`, `tracking_since`, numero di delta): somma dei
  delta positivi osservati del sensore energia totale cumulativo,
  prima lettura solo baseline; un delta maturato a HA spento viene
  attribuito al mese della prima lettura successiva.

Gestione carichi invariata (principio «pausa, non arresto, dove
possibile»); card Lovelace invariata, nessuna dipendenza da altre
integrazioni. Svuotare programma attivo o intervallo cicli nelle
opzioni li cancella davvero.

## Installazione

**Marketplace/HACS**: aggiungi questo repository come repository
personalizzato (categoria *Integrazione*), scarica **Appliance Monitor**,
riavvia Home Assistant, poi aggiungi l'integrazione da Dispositivi e
servizi. Scaricare non basta: va anche aggiunta.

**Manuale**: copia `custom_components/appliance_monitor/` in
`/config/custom_components/` e riavvia.

## Note

- La fine ciclo viene confermata dopo i minuti di debounce configurati
  (default 2), così pause e ammollo non chiudono il ciclo in anticipo.
- Cicli più brevi della durata minima (default 1 minuto) vengono ignorati.
- Stato, contatori e ultimo ciclo sopravvivono ai riavvii.

---

# Appliance Monitor (English)

Appliance cycle monitoring for Home Assistant: cycle state
(off / running / paused / finished-to-empty), per-cycle energy, duration, cycle
counter and cycle start/end + low-product notifications — **no instant
power sensor required**.

Sources are all optional and configurable, in priority order:
1. **running binary_sensor** (SmartThings, LG ThinQ, Home Connect, ...);
2. **text state sensor** (`run`, `wash`, `dry`, ... configurable);
3. **instant power** with start/end thresholds — fallback for smart plugs.

With a **total energy (kWh)** sensor it computes current and last cycle
energy. An optional door sensor auto-resets the "finished" state.
Appliance types: washer, dryer, dishwasher, oven, fridge, freezer,
microwave, water_softener, sewage_pump, generic. Fridge/freezer can be monitored from a smart plug
alone or from temperature/door sensors alone: with a temperature
sensor and alarm threshold (default -12 °C) the card shows
temperature, door, power and an ALARM/DOOR OPEN pill, and the backend
sends a ⚠️ notification if the temperature stays above the threshold
longer than the configured delay (default 30 min, no false alarms
from door openings/defrost) or the door stays open too long (default
5 min), plus a ✅ recovery notification. One notification per
episode, via the configured notify service
(`appliance_monitor_cold_alarm` / `..._recovered` events for
automations). Water softener: optional salt-level sensor with low-salt alarm
(default 20%). Sewage lift pump: smart-plug/binary run detection,
current run, starts in the last hour, long-run alarm (default
10 min) and frequent-starts alarm (default over 6/hour), with
recovery notifications and `appliance_monitor_utility_alarm` events.
Neither shows a cycle percentage. Add one appliance at a time via
Settings → Devices & services.

Included climate card: `custom:appliance-climate-card` with
`entity: climate.<name>` (optional `title` and `info_entities`):
split illustration with animated air per mode (cooling blue, auto
teal, dehumidify light blue with drops, heating orange, fan-only
grey), current/target temperature ring with −/+ buttons, status
pill, labelled mode buttons (available `hvac_modes` only), fan and
swing selects, metrics and chips. No integration configuration
needed; it reads everything from the climate entity.

Included Lovelace card: `custom:appliance-monitor-card` with
`entity: sensor.<name>_stato` (state sensor): large appliance
illustration on the left, separate percentage ring on the right,
status pill, metrics grid, alert chips, actions and a "mark emptied"
button. Optional in the integration options: a **progress percentage
sensor** (0–100; full green ring at 100% when finished, empty when
off, "—" while running if unset). Illustrations are **built in** for
every type (washer, dryer, dishwasher, oven, fridge, freezer, microwave, water softener, sewage pump,
generic — one consistent detailed style with running animations); an
optional image field (`/local/...` path or URL) overrides them.

Optional control from the card: configure start/pause/stop command
entities (`button` or `switch`; stop asks for confirmation) and a free
list of programming entities (`select`/`switch`/`number`/`button`/
`input_*`), rendered per domain in an expandable "Programming" section.
An optional remote-control enable entity (`binary_sensor` or `switch`,
e.g. Samsung Smart Control or a Home Connect dishwasher power switch)
hides commands and programming entirely while not `on`, leaving
monitoring only (info/chips stay visible); they reappear when it
turns on. The Programming section is also hidden while a cycle is
running.

Notifications: separate toggles for cycle start and cycle end (with
duration/energy when available) plus a free list of low-product sensors
(detergent, softener, salt, rinse aid...; `binary_sensor` on, alarm text
values, or numeric <= 0), notified only on the transition into alarm,
with an optional 24h reminder, plus a separate free list of
maintenance/machine-care sensors (binary on, alarm text, or a numeric
cycles-left countdown at/below a configurable threshold). Notification titles always start with a standard icon (▶️ start,
✅ finish, ⚠️ low product, 🔧 maintenance). All use one
configurable notify service;
leave it empty to get only the `appliance_monitor_cycle_started` /
`_finished` / `_product_low` / `_maintenance_due` events for your own automations. Disable
any pre-existing notification automations after installing to avoid
duplicates.

v0.5.0: opt-in **sensor offline alarm** per appliance (recommended
for sewage pump/breaker, fridge, freezer) with configurable delay
(per-appliance, else home-global, else 15 min; no false alarms at
startup while sources repopulate, one notification per episode plus
recovery, `binary_sensor.<name>_sensore_offline`,
`appliance_monitor_sensor_offline`/`..._recovered` events); up to 4
**interval maintenance tasks** per appliance (name + days: rinse aid,
filters, salt, cleaning...) with persistent last-done, a mark-done
button, days-left sensor, due binary sensor, 🔧 notification with
24h reminders (empty notify service by default = events/sensors
only); **estimated cycle cost** from a per-appliance or home-global
EUR/kWh price (`sensor.<name>_costo_ultimo_ciclo`, omitted when
energy or price is unknown); persistent **load decision log** (last
N pause/resume/last-resort-stop/manual-override/failed decisions
with reason) in the `decision_log` attribute of
`sensor.casa_gestione_carichi`. Clearing any of the new optional
fields in options really deletes the stored value.

v0.6.0: **cycle learning per program** (optional active-program
sensor/select; one profile per appliance without it): persistent
typical duration/energy (median of last 30 samples) with sample
count and confidence (`sensor.<name>_durata_abituale`, `learning`
attributes); **cycle anomalies** outside the learned band (median
± configurable tolerance, default 30% duration / 40% energy, never
below the configurable minimum samples, default 5) with
`appliance_monitor_cycle_anomaly` event,
`binary_sensor.<name>_ciclo_anomalo` and ⚠️ notification (empty
notify service by default = events/sensors only); **predicted
finish** `sensor.<name>_fine_prevista` from the native ETA when
parseable, else start + learned typical duration with declared
source/samples/confidence, unknown without enough samples;
**maintenance tasks by cycle count** as well as days (either or
both, first due wins, mark-done resets both, baseline starts when
enabled); **monthly energy/cost** per appliance
(`sensor.<name>_energia_mese_corrente` /
`sensor.<name>_costo_mese_corrente`, previous month in attributes,
declared basis: observed positive deltas of the cumulative energy
sensor, first reading baseline only). Load management unchanged
("pause, not stop, where possible"); card unchanged.

Install via HACS/Marketplace custom repository, restart, then add the
integration under Devices & services (downloading alone is not enough),
or copy `custom_components/appliance_monitor/` manually.

## Gestione carichi (v0.4.0)

Aggiungi una voce **Casa (gestione carichi)** dall'integrazione:
sensore potenza totale casa (W o kW, opzionale), potenza massima del
contatore configurabile (3000/4500/6000 W o valore libero), soglia di
intervento in % (default 90), minuti sopra soglia prima di agire
(default 2), minuti sotto soglia prima di riprendere (default 5) e
servizio notify.

Per ogni elettrodomestico, nelle opzioni: **pausabile** sì/no
(default no) e **priorità** numerica configurabile (1 = più
importante, si pausa per ultimo). Servono `pause_entity` e
`start_entity` configurati; se il controllo remoto
(`remote_control_entity`) è spento, l'elettrodomestico non viene
comandato.

Sopra soglia per il tempo impostato, la pausa è **automatica** con
notifica ⏸️, partendo dalla priorità più bassa tra gli
elettrodomestici in funzione e pausabili, uno alla volta. Sotto
soglia per il tempo impostato, ripresa automatica ▶️ in ordine
inverso, una alla volta, ma solo se potenza attuale + consumo
dell'elettrodomestico in pausa resta sotto soglia. Alla pausa il
consumo si segna dal **sensore di consumo istantaneo**
dell'elettrodomestico (`power_entity`, W o kW) se configurato;
altrimenti si stima dalla potenza tipica configurata o dal calo di
potenza casa dopo la pausa. Eventi bus:
`appliance_monitor_load_paused` / `appliance_monitor_load_resumed`.

**Climatizzatori** (v0.4.23, opt-in): ogni climatizzatore è una
voce propria dell'integrazione (menu «Climatizzatore»), come gli
elettrodomestici: dispositivo dedicato con sensore stato
(`sensor.<nome>_stato`: spento/in funzione/in pausa gestione
carichi), binary in funzione e, se configurato, sensore potenza.
Nella voce si impostano entità climate, abilitazione alla pausa
automatica, priorità, potenza tipica (default 1200 W) e sensore
consumo opzionale. In pausa automatica il clima viene spento
salvando modo/temperatura/preset/ventola/swing e alla ripresa viene
ripristinato; riaccenderlo a mano lo toglie dalla gestione.
Protezione compressore: ripresa non prima di 3 minuti, nuova pausa
non prima di 5 minuti dalla ripresa. Gli slot clima nelle opzioni
Casa delle versioni precedenti vengono migrati automaticamente a
voci proprie al primo avvio (priorità/potenza/sensore conservati,
slot disabilitato = pausa automatica disabilitata) e poi azzerati.

Entità Casa: `sensor.casa_potenza_casa` (W, con attributi limite,
soglia e stato carichi), `sensor.casa_gestione_carichi`
(`ok`/`over_threshold`/`paused`), `binary_sensor.casa_sopra_soglia`.
Card inclusa: `custom:appliance-home-card` con `entity:
sensor.casa_potenza_casa` — potenza istantanea, barra verso il
limite con tacca soglia, carichi in funzione/in pausa.

Card inclusa: `custom:appliance-cover-card` con `entity: cover.…`
(basculante/cancello) — illustrazione che si alza e abbassa in tempo
reale, stato colorato, pulsanti Apri/Stop/Chiudi; `name` e
`transition_duration` (secondi) opzionali. Tutte le card incluse
sono nel selettore Lovelace con anteprima ed editor.

![Card Casa con gestione carichi](docs/images/card-casa.png)

### Test senza pinza reale

Crea un `input_number.potenza_casa_simulata` (0-8000 W) e un template
sensor che lo espone in W, poi selezionalo come sensore potenza nella
voce Casa. Alzando il valore sopra soglia per i minuti impostati
(usa 0-1 minuti per provare) gli elettrodomestici pausabili in
funzione vengono messi in pausa con notifica; riabbassandolo vengono
ripresi.

## Formattazione valori in card (v0.4.1)

Le metriche informative e le etichette dei select di programmazione
mostrano valori leggibili nella lingua di Home Assistant: tempo
rimanente in minuti interi (es. `64 min`), nomi programma e fasi
tradotti (es. `dishcare_dishwasher_program_auto2` → "Automatico",
`mainwash` → "Lavaggio principale") e numeri con massimo un decimale
(`45.0 %` → `45 %`). Cambia solo il testo mostrato: i valori inviati
ai servizi restano quelli originali.

### Previsioni Home Connect in consumi stimati

I sensori "Previsione energia/acqua" di Home Connect espongono una
percentuale rispetto a un consumo massimo di riferimento. Nella card
elettrodomestici vengono convertiti in consumi stimati: etichette
"Energia stimata" / "Acqua stimata", valori `≈X,XX kWh` e `≈X,X l`.
Le basi (100%) sono configurabili nella config della card, con default
ricavati dai valori dell'app Home Connect:

```yaml
type: custom:appliance-monitor-card
entity: sensor.lavastoviglie_stato_2
forecast_energy_base_kwh: 2.1   # default
forecast_water_base_l: 21       # default
```

Altri sensori in percentuale (es. avanzamento programma) non vengono
convertiti.
