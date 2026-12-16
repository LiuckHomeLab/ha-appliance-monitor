# Appliance Monitor 0.4.25

- Energia e durata ciclo sopravvivono ai riavvii di Home Assistant: inizio ciclo e baseline energia persistiti e ripristinati.
- Partenza ritardata partita mentre HA era spento: energia calcolata dalla baseline registrata in stato programmata, durata omessa perché l'inizio reale non è stato osservato.
- Prima installazione a ciclo già in corso: notifica senza energia 0.00 e senza durata inventata.
