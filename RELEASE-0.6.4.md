# Appliance Monitor 0.6.4

- **Card climate onesta sullo stato reale**: pill, sottotitolo, chip, anello e illustrazione seguono `hvac_action`, non più solo la modalità. Una zona termosifoni in Caldo/Auto ma sopra target (`hvac_action: idle`) mostra **In attesa** in grigio, senza termosifone arancione/acceso; i pulsanti Caldo e Auto restano selezionati perché sono la modalità scelta.
- Stessa correzione per climatizzatori in raffrescamento/riscaldamento ma idle.
- Se `hvac_action` non è esposto, comportamento precedente invariato.
