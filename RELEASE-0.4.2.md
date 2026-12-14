## Appliance Monitor v0.4.2

- **Correzione opzioni**: svuotare un campo opzionale nelle opzioni
  (per esempio l'entità di controllo remoto / Smart Control, un'entità
  informativa o il servizio di notifica) ora lo cancella davvero.
  Prima il valore originale restava attivo in silenzio, perché la
  configurazione effettiva unisce dati iniziali e opzioni e il campo
  svuotato spariva dal salvataggio. Vale per la voce elettrodomestico
  e per la voce Casa.
- **README con immagini delle card**: anteprime di tutti i tipi di
  card (lavatrice, asciugatrice, lavastoviglie, forno, frigorifero,
  microonde, generico), della card climatizzatore e della card Casa
  con gestione carichi.

- **Ritocchi card da uso reale**: le entità informative con valore
  vuoto o `None` (per esempio un codice allarme assente) non
  mostrano più il riquadro; le etichette informative iniziano sempre
  con la maiuscola; a elettrodomestico fermo tempo rimanente e
  previsioni energia/acqua, residui del ciclo precedente, vengono
  nascosti (ultimo ciclo, cicli totali e prodotti restano visibili);
  la card climatizzatore non mostra più riquadri di default che
  duplicano i controlli (modalità, ventola, oscillazione, target).

Nessuna modifica a monitoraggio, notifiche o logica di gestione
carichi.
