# Appliance Monitor 0.6.5

- **Fine stimata leggibile nelle notifiche di avvio**: i sensori timestamp ISO/UTC non vengono più copiati grezzi. Per asciugatrice, lavatrice, lavastoviglie e ogni altro elettrodomestico la notifica mostra l'ora locale italiana `HH:mm` (es. `Fine stimata: 04:03.`); se la fine cade il giorno dopo mostra `domani HH:mm`, altrimenti data breve `GG/MM HH:mm`.
- Stesso formato nella card quando la fine stimata è in un altro giorno.
- Valori non-data, come un tempo rimanente, restano invariati.
