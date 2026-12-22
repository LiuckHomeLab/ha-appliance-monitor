# Appliance Monitor

![Appliance Monitor](custom_components/appliance_monitor/brand/logo.png)

Monitoraggio elettrodomestici per Home Assistant: stato del ciclo
(spento / programmata / in funzione / in pausa / finito da svuotare),
energia per ciclo, durata, conteggio cicli e notifiche di avvio/fine ciclo
e mancanza prodotti — **senza bisogno della potenza istantanea**. Include
card per elettrodomestici, climatizzatore, gestione carichi Casa e
basculante/cancello, tutte con illustrazioni integrate e editor visivo.

## Funzioni principali

- **Rilevamento ciclo** da sorgenti opzionali in ordine di priorità:
  binary_sensor «in esecuzione» (SmartThings, LG ThinQ, Home Connect…),
  sensore di stato testuale, oppure potenza istantanea con soglie (presa
  smart su elettrodomestici non connessi).
- **Partenza ritardata riconosciuta** dai valori di fase/stato
  (`delaywash`, `delaydry`, `delayedstart`, `scheduled`…): stato
  `scheduled`, fine stimata, niente notifica di avvio; tempi ed energia
  partono solo alla partenza vera.
- **Energia, durata e costo** per ciclo e mensili, con tariffa
  per-elettrodomestico o globale Casa. Senza energia misurata o tariffa il
  costo resta ignoto: nessun dato inventato.
- **Notifiche** avvio/fine ciclo, mancanza prodotti, manutenzione,
  sensore offline e anomalie, su un unico servizio notify configurabile
  (vuoto = solo eventi per le tue automazioni). Titoli sempre con icona
  iniziale (▶️ avvio, ✅ fine, ⚠️ prodotto mancante, 🔧 manutenzione).
- **Gestione carichi Casa**: sopra soglia mette in pausa i carichi
  pausabili in ordine di priorità — principio **«pausa, non arresto, dove
  possibile»**; arresto solo come ultima risorsa — e li riprende sotto
  soglia. Include i climatizzatori (opt-in).
- **Apprendimento cicli**: durata/energia abituali per programma,
  previsione fine senza ETA nativa e segnalazione cicli anomali.
- **Manutenzioni** a intervallo in giorni e/o cicli, allarme sensore
  offline e storico delle decisioni di gestione carichi.

Tipi supportati: lavatrice, asciugatrice, lavastoviglie, forno,
frigorifero, congelatore, microonde, addolcitore, pompa di risalita,
generico. Si aggiunge un elettrodomestico alla volta da **Impostazioni →
Dispositivi e servizi → Aggiungi integrazione → Appliance Monitor**;
ripeti per gli altri.

## Installazione

### Marketplace (repository personalizzato)

1. Impostazioni → **Marketplace** → **Aggiungi da link** → inserisci
   `LiuckHomeLab/ha-appliance-monitor` e conferma (serve collegare
   GitHub). Su versioni precedenti, con HACS: menu ⋮ → **Repository
   personalizzati** → aggiungi l'URL di questo repository, categoria
   **Integrazione**.
2. Scarica **Appliance Monitor**, riavvia Home Assistant, poi aggiungi
   l'integrazione da Dispositivi e servizi. Scaricare non basta: va anche
   aggiunta.

### Manuale

Copia `custom_components/appliance_monitor/` in `/config/custom_components/`
e riavvia Home Assistant.

## Card elettrodomestici

```yaml
type: custom:appliance-monitor-card
entity: sensor.lavatrice_stato
# title: Lavatrice        # opzionale
```

Illustrazione grande a sinistra, anello percentuale a destra con % e
«COMPLETATO», pill di stato, griglia metriche (fine stimata, energia,
durata, cicli), chip avvisi, azioni e pulsante «segna svuotato» a ciclo
finito. La card si registra da sola, nessuna risorsa da aggiungere a mano.
Comandi, programmazione, avanzamento e immagine si configurano
nell'integrazione, non nella card.

Esempi per tutti i tipi supportati (dati di esempio):

| Lavatrice | Asciugatrice | Lavastoviglie |
|---|---|---|
| ![Card lavatrice](docs/images/card-lavatrice.png) | ![Card asciugatrice](docs/images/card-asciugatrice.png) | ![Card lavastoviglie](docs/images/card-lavastoviglie.png) |
| **Forno** | **Frigorifero** | **Congelatore** |
| ![Card forno](docs/images/card-forno.png) | ![Card frigorifero](docs/images/card-frigorifero.png) | ![Card congelatore](docs/images/card-congelatore.png) |
| **Microonde** | **Addolcitore** | **Pompa di risalita** |
| ![Card microonde](docs/images/card-microonde.png) | ![Card addolcitore](docs/images/card-addolcitore.png) | ![Card pompa di risalita](docs/images/card-pompa.png) |
| **Generico** | | |
| ![Card generico](docs/images/card-generico.png) | | |

In configurazione (anche da **Configura**) puoi indicare:

- **sensore avanzamento percentuale** (opzionale, 0–100) per l'anello:
  a ciclo finito è pieno verde (100%), da spento vuoto, senza sensore in
  funzione mostra «—»;
- **entità informative** (lista libera opzionale): sempre visibili, anche a
  riposo e con controllo remoto disattivo. `sensor`/`select`/`number`
  diventano metriche con nome e unità, `binary_sensor`/`switch` chip
  colorate. Sensori mancanza prodotti e manutenzione compaiono come chip
  ok/allarme (verde ✓ / rosso ⚠) anche se le notifiche sono spente;
- **immagine elettrodomestico**: di default le illustrazioni integrate, una
  per tipo, con animazioni in funzione; il campo immagine è un override
  opzionale (percorso `/local/...` o URL).

Frigo/congelatore si possono monitorare anche da sola presa smart o dai
soli sensori temperatura/porta: con sensore temperatura e soglia allarme
(predefinita -12 °C) la card mostra temperatura, porta, consumo e pill
ALLARME/PORTA APERTA; il backend notifica ⚠️ se la temperatura resta sopra
soglia oltre il ritardo configurato (predefinito 30 min) o la porta resta
aperta troppo a lungo (predefinito 5 min), con notifica ✅ di rientro.
Addolcitore: livello sale con allarme basso sale (predefinito 20%). Pompa
di risalita: marcia attuale, avviamenti nell'ultima ora, allarme marcia
lunga (predefinito 10 min) e avviamenti frequenti (predefinito oltre
6/ora). Nessuno dei due mostra una percentuale di ciclo.

### Comandi e programmazione dalla card (opzionale)

- **entità comando avvio / pausa / arresto**: `button` o `switch`. La card
  mostra i pulsanti solo se configurati: Avvio disabilitato durante il
  ciclo, Pausa e Arresto attivi solo a ciclo in corso, arresto con conferma;
- **lista libera di entità di controllo/programmazione** (`select`,
  `switch`, `number`, `button`, `input_*`) in una sezione espandibile
  **Programmazione**, ognuna col controllo adatto al dominio. Nessun nome o
  opzione è assunto: funziona con SmartThings, ThinQ, Home Connect o helper
  propri;
- **abilitazione controllo remoto** (`binary_sensor` o `switch`,
  opzionale): se non attiva, la card mostra solo il monitoraggio — comandi
  e programmazione non compaiono affatto, info e chip restano visibili.

## Card climatizzatore, Casa e basculante

```yaml
type: custom:appliance-climate-card
entity: climate.clima_soggiorno
# title: Clima soggiorno   # opzionale
# info_entities:           # opzionali, metriche/chip
#   - sensor.umidita
#   - binary_sensor.finestra
```

Stesso stile delle card elettrodomestici: illustrazione split con aria
animata per modalità, cerchio con temperatura attuale e target regolabile
con −/+, pill di stato, pulsanti modo etichettati (solo gli `hvac_modes`
disponibili), select ventola/oscillazione e chip. Nessuna configurazione
nell'integrazione: legge tutto dall'entità `climate.*`.

![Card climatizzatore in raffreddamento](docs/images/card-clima.png)

```yaml
type: custom:appliance-home-card
entity: sensor.casa_potenza_casa
```

Potenza istantanea, barra verso il limite con tacca soglia, carichi in
funzione/in pausa e prossima azione della gestione carichi.

![Card Casa con gestione carichi](docs/images/card-casa.png)

È inclusa anche `custom:appliance-cover-card` con `entity: cover.…`
(basculante/cancello): illustrazione che si alza e abbassa in tempo reale,
stato colorato, pulsanti Apri/Stop/Chiudi; `name` e `transition_duration`
(secondi) opzionali. Tutte le card incluse sono nel selettore Lovelace con
anteprima ed editor.

## Gestione carichi (Casa)

Aggiungi una voce **Casa (gestione carichi)** dall'integrazione: sensore
potenza totale casa (W o kW, opzionale), potenza massima del contatore
(3000/4500/6000 W o valore libero), soglia di intervento in % (predefinita
90), minuti sopra soglia prima di agire (predefinito 2), minuti sotto
soglia prima di riprendere (predefinito 5) e servizio notify. Per ogni
elettrodomestico: **pausabile** sì/no (predefinito no) e **priorità**
numerica (1 = più importante, si pausa per ultimo). Servono `pause_entity`
e `start_entity` configurati; se il controllo remoto è spento,
l'elettrodomestico non viene comandato.

Sopra soglia per il tempo impostato, la pausa è automatica con notifica
⏸️, partendo dalla priorità più bassa, uno alla volta. Sotto soglia,
ripresa automatica ▶️ in ordine inverso, solo se potenza attuale + consumo
dell'elettrodomestico in pausa resta sotto soglia. Alla pausa il consumo si
segna dal sensore di consumo istantaneo se configurato, altrimenti si
stima dalla potenza tipica o dal calo di potenza casa. Eventi
`appliance_monitor_load_paused` / `appliance_monitor_load_resumed`; ogni
decisione (pausa, ripresa, arresto ultima risorsa, override manuale,
comando fallito) è registrata con motivo e potenza nello storico
persistente (`decision_log` di `sensor.casa_gestione_carichi`).

**Climatizzatori** (opt-in): ogni climatizzatore è una voce propria
dell'integrazione, con entità climate, abilitazione alla pausa automatica,
priorità, potenza tipica (predefinita 1200 W) e sensore consumo opzionale.
In pausa automatica il clima viene spento salvando
modo/temperatura/preset/ventola/swing e alla ripresa viene ripristinato;
riaccenderlo a mano lo toglie dalla gestione. Protezione compressore:
ripresa non prima di 3 minuti, nuova pausa non prima di 5 minuti dalla
ripresa.

Entità Casa: `sensor.casa_potenza_casa` (W, con attributi limite, soglia e
stato carichi), `sensor.casa_gestione_carichi`
(`ok`/`over_threshold`/`paused`), `binary_sensor.casa_sopra_soglia`.

*Test senza pinza reale*: crea un `input_number.potenza_casa_simulata`
(0–8000 W) e un template sensor che lo espone in W, poi selezionalo come
sensore potenza nella voce Casa.

## Notifiche ed eventi

Un unico **servizio notify** (es. `notify.famiglia`) e scelta di cosa
ricevere: avvio ciclo, fine ciclo (con durata ed energia, se disponibili),
mancanza prodotti e manutenzione (liste libere separate, allarme da
`binary_sensor` on, valore testuale personalizzabile o countdown numerico
alla soglia). Notifica **solo sulla transizione** verso l'allarme, mai
ripetuta finché persiste (promemoria ogni 24h attivabile); un allarme già
presente all'avvio non notifica.

Se lasci il servizio notify vuoto non parte nessuna notifica, ma vengono
comunque emessi gli eventi `appliance_monitor_cycle_started`,
`appliance_monitor_cycle_finished`, `appliance_monitor_product_low` e
`appliance_monitor_maintenance_due` per le tue automazioni.

> Se oggi hai automazioni di notifica inizio/fine ciclo o mancanza
> prodotti/manutenzione, **disattivale dopo l'installazione** per evitare
> doppioni: le sostituisce l'integrazione.

## Entità create (per elettrodomestico)

| Entità | Descrizione |
|---|---|
| `sensor.<nome>_stato` | `off` / `scheduled` / `running` / `paused` / `finished` |
| `binary_sensor.<nome>_in_funzione` | ciclo in corso |
| `sensor.<nome>_energia_ciclo` / `_energia_ultimo_ciclo` | kWh (se energia configurata) |
| `sensor.<nome>_durata_ultimo_ciclo` | minuti |
| `sensor.<nome>_cicli_totali` | contatore persistente |
| `sensor.<nome>_fine_stimata` | passthrough (se configurata) |
| `sensor.<nome>_fine_prevista` | fine prevista: ETA nativa o appresa |
| `sensor.<nome>_durata_abituale` | durata abituale appresa, minuti |
| `binary_sensor.<nome>_ciclo_anomalo` | ultimo ciclo fuori banda appresa |
| `sensor.<nome>_costo_ultimo_ciclo` | costo stimato € ultimo ciclo |
| `sensor.<nome>_energia_mese_corrente` / `_costo_mese_corrente` | mese corrente (se energia configurata) |
| `binary_sensor.<nome>_sensore_offline` | problema sensore offline (se allarme attivo) |
| `sensor.<nome>_manutenzione_<n>` / `button.<nome>_segna_manutenzione_<n>` | giorni/cicli alla manutenzione n, segna fatta |
| `binary_sensor.<nome>_manutenzione_scaduta` | problema manutenzione scaduta |
| `button.<nome>_segna_svuotato` | reset `finished → off` |

## Dettagli utili

- **Allarme sensore offline** (opt-in, consigliato per pompa
  risalita/salvamotore, frigo e freezer): sensore `unavailable`/`unknown`
  oltre il ritardo configurato → notifica ⚠️ e
  `binary_sensor.<nome>_sensore_offline`; al rientro notifica ✅. Una
  notifica per episodio, niente falsi allarmi allo startup. Ritardo:
  per-elettrodomestico, altrimenti globale Casa, altrimenti 15 minuti.
- **Manutenzioni a intervallo**: fino a 4 compiti per elettrodomestico
  (nome + intervallo in giorni e/o cicli; vale la prima scadenza che
  matura), ultima esecuzione persistente, pulsante «segna fatta», sensore
  con giorni/cicli rimanenti, notifica 🔧 alla scadenza con promemoria
  ogni 24h. Alla prima configurazione il conto parte da quel momento.
- **Costo ciclo e mensile**: tariffa €/kWh per-elettrodomestico o globale
  Casa (la locale vince). Il costo mensile somma i delta positivi osservati
  del sensore energia totale, con base dichiarata negli attributi; un delta
  maturato a Home Assistant spento va al mese della prima lettura successiva.
- **Apprendimento**: a ogni ciclo completato, durata ed energia nel profilo
  del programma attivo (sensore/select programma opzionale; senza, un unico
  profilo). Mediana degli ultimi 30 campioni, confidenza bassa/media/alta.
  Anomalie fuori banda (predefinito durata 30%, energia 40%, minimo 5
  campioni) con evento, binary sensor e notifica ⚠️ opzionale. La
  previsione fine usa l'ETA nativa se interpretabile, altrimenti inizio
  ciclo + durata abituale appresa, con fonte/campioni/confidenza dichiarati;
  senza base sufficiente resta ignota.
- **Formattazione in card**: valori leggibili nella lingua di Home
  Assistant (tempo rimanente in minuti interi, nomi programma/fasi tradotti,
  numeri con massimo un decimale). Le previsioni energia/acqua Home Connect
  (percentuali) diventano consumi stimati `≈X,XX kWh` / `≈X,X l`, con basi
  configurabili nella card (`forecast_energy_base_kwh`,
  `forecast_water_base_l`).
- Svuotare un campo opzionale nelle opzioni lo cancella davvero: non
  riemerge il valore originale.

## Limitazioni

- La fine ciclo viene confermata dopo i minuti di debounce configurati
  (predefinito 2); cicli più brevi della durata minima (predefinita 1
  minuto) vengono ignorati. Stato, contatori e ultimo ciclo sopravvivono
  ai riavvii.
- Senza sensore energia o tariffa, energia/costo restano ignoti e vengono
  omessi; senza campioni sufficienti, previsione fine e anomalie restano
  ignote. Nessun dato inventato.
- La gestione carichi comanda solo elettrodomestici pausabili con entità di
  pausa/avvio configurate e controllo remoto attivo; senza comando di
  ripresa, l'arresto è solo ultima risorsa.

---

# Appliance Monitor (English, summary)

Appliance cycle monitoring for Home Assistant: cycle state
(off / scheduled / running / paused / finished-to-empty), per-cycle and
monthly energy, duration, cycle counter, learned typical duration with
predicted finish and cycle anomalies, and start/end + low-product +
maintenance notifications — **no instant power sensor required**. Sources
are all optional: running binary_sensor (SmartThings, LG ThinQ, Home
Connect…), text state sensor, or instant power thresholds from a smart
plug. Types: washer, dryer, dishwasher, oven, fridge, freezer, microwave,
water softener, sewage pump, generic, each with a built-in illustration
card; plus climate, home load-management (“pause, not stop, where
possible”) and cover cards. Install via Marketplace/HACS custom repository
(`LiuckHomeLab/ha-appliance-monitor`), restart, then add the integration
under Devices & services, or copy `custom_components/appliance_monitor/`
manually.
