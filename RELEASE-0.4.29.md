# Appliance Monitor 0.4.29

Include anche il contenuto della 0.4.28: per chi aggiorna da una
versione precedente è un unico salto.

- Nuovo tipo **Congelatore** (freezer), oltre a frigorifero.
- Elettrodomestici non smart monitorabili da sola presa smart: sensore
  potenza istantanea con soglie avvio/fine ciclo già esistenti, più
  sensore energia opzionale. Frigo/congelatore si possono aggiungere
  anche con i soli sensori temperatura/porta, senza presa smart.
- Sensore temperatura opzionale per frigo/freezer con soglia allarme
  configurabile (default -12 °C); card mostra temperatura, porta,
  consumo e pill ALLARME/PORTA APERTA, senza comandi Avvio/Pausa.
- **Notifiche backend di allarme frigo/congelatore** (prima l'allarme
  era solo visivo in card), sul servizio notify configurato:
  - ⚠️ temperatura sopra soglia in modo persistente: notifica dopo
    il ritardo configurabile (default **30 min**), così apertura
    porta, sbrinamento e caricamento spesa non generano falsi
    allarmi;
  - ⚠️ porta aperta da troppo: notifica dopo il ritardo
    configurabile (default **5 min**), se il sensore porta è
    configurato;
  - ✅ notifica di rientro quando la temperatura torna sotto soglia
    o la porta viene richiusa dopo un allarme notificato.
  Una notifica per episodio, niente spam; lo stato dell'episodio è
  persistente ai riavvii di Home Assistant (niente duplicati, il
  ritardo non riparte da zero). Nuove opzioni: ritardi allarme
  temperatura/porta e toggle notifiche allarme (attivo di default;
  serve comunque il servizio notify impostato nell'elettrodomestico).
  Eventi per le automazioni: `appliance_monitor_cold_alarm` e
  `appliance_monitor_cold_alarm_recovered` (campo `kind`:
  `temperature`/`door`).
