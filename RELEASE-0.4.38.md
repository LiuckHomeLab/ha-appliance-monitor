# Appliance Monitor 0.4.38

- Firme di render sulle card elettrodomestico, clima, Casa e basculante: il DOM si ricostruisce solo quando cambiano configurazione, lingua o entita' effettivamente mostrate (incluse info_entities e riferimenti negli attributi).
- Gli aggiornamenti Home Assistant di entita' estranee non sostituiscono piu' le card, evitando la perdita dell'ancora di scroll nelle plance (es. Riscaldamento).
- Tempo trascorso ciclo aggiornato al minuto; animazione basculante invariata.
