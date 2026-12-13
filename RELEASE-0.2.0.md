## Appliance Monitor v0.2.0

Card molto più ricca, in linea con le card originali:

- **Entità informative** (nuovo campo `info_entities`, lista libera):
  `sensor`/`select`/`number` compaiono come metriche con nome e unità
  (programma attivo, fase, durata prevista, previsioni energia/acqua),
  `binary_sensor`/`switch` come chip colorate con stato leggibile
  (porta, connessione, alimentazione). Sempre visibili, anche a
  riposo e con controllo remoto disattivo: in quel caso restano
  nascosti solo comandi e programmazione, come prima.
- **Chip prodotti/manutenzione automatiche**: i sensori mancanza
  prodotti e manutenzione configurati mostrano chip ok/allarme
  (verde ✓ / rosso ⚠) nella card, anche con le notifiche spente.
- **Id entità allineati**: nomi entità "Energia ciclo" e "Segna
  svuotato" così i nuovi id sono `sensor.<nome>_energia_ciclo` e
  `button.<nome>_segna_svuotato`; la card riconosce anche i vecchi id
  `energia_ciclo_in_corso` / `segna_come_svuotato` delle installazioni
  esistenti, senza bisogno di rinominare nulla.

Per usarle: Configura sull'elettrodomestico → compila "Entità
informative per la card" (e prodotti/manutenzione se non già fatti).
