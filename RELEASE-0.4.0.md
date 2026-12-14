## Appliance Monitor v0.4.0

Gestione carichi automatica: nuova voce **Casa** con sensore potenza
totale (W/kW, opzionale), potenza massima contatore configurabile
(3/4,5/6 kW o valore libero), soglia intervento % (default 90),
minuti sopra soglia prima della pausa (default 2) e sotto soglia
prima della ripresa (default 5).

Ogni elettrodomestico può essere **pausabile** con **priorità
configurabile** (1 = più importante): sopra soglia pausa automatica
con notifica ⏸️ dalla priorità più bassa, sotto soglia ripresa ▶️ in
ordine inverso, una alla volta, rispettando il controllo remoto.
Riusa `pause_entity`/`start_entity` già configurati. Eventi
`appliance_monitor_load_paused`/`_resumed`.

Nuove entità `sensor.casa_potenza_casa`,
`sensor.casa_gestione_carichi`, `binary_sensor.casa_sopra_soglia` e
card `custom:appliance-home-card` (potenza, barra verso il limite,
stato carichi). Testabile con un sensore potenza simulato
(input_number + template) senza pinza reale.
