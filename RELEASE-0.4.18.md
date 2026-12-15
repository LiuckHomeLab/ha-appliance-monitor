## 0.4.18

- Stato **pausa** vero: nuovo valore `paused` del sensore stato, rilevato dall'entità stato macchina (`state_entity`, es. `sensor.lavatrice_stato_macchina` = `pause`/`paused`) a ciclo attivo.
- Card: in pausa mostra «In pausa» con pill ambra, pulsante **Riprendi** abilitato, Pausa disabilitata, Arresto abilitato, programmazione nascosta, animazione cestello ferma. Senza `state_entity`, la card ricorda la pressione di Pausa nella sessione e abilita comunque Riprendi.
- Pausa/ripresa non generano notifiche di avvio/fine ciclo né eventi started/finished; durata ed energia del ciclo conservate. Arresto da pausa chiude il ciclo normalmente.
- Gestione carichi: un elettrodomestico in pausa non conta come in funzione per lo shedding.
- Etichetta opzione chiarita: «Entità stato macchina (opzionale, es. pause/run)».
