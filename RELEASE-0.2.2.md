## Appliance Monitor v0.2.2

L'abilitazione controllo remoto accetta anche uno `switch`, oltre al
`binary_sensor`: finché è `off` (o non disponibile) la card mostra solo
il monitoraggio, senza comandi né programmazione; info e chip restano
visibili. Pensato per la lavastoviglie Home Connect, usando lo switch di
alimentazione (es. `switch.cucina_lavastoviglie_alimentazione`): a
macchina spenta la programmazione non è disponibile, come con lo Smart
Control di lavatrice e asciugatrice.
