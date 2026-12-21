# Appliance Monitor 0.6.2

- Card basculante (`custom:appliance-cover-card`) ora nel selettore
  Lovelace con anteprima (`preview: true`): prima era registrata solo
  come elemento e si poteva aggiungere solo da YAML.
- Editor dedicato per la card basculante: selettore entità `cover.*`,
  nome e durata movimento opzionali. Prima riusava l'editor clima
  (selettore solo `climate.*`, campo titolo non letto dalla card).
- Stub delle card elettrodomestico/clima/basculante: se non trovano
  un'entità adatta usano un'entità di esempio invece di una stringa
  vuota (che `setConfig` rifiutava, anteprima in errore) o di un
  default fisso `cover.garage_door`.
- Nessuna modifica a domain, entity_id e configurazioni esistenti.
