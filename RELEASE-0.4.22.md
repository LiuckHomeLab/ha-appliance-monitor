## 0.4.22

- **Icone per tutti i carichi nella card Casa**: ogni riga ha ora
  un'icona `ha-icon` mdi della stessa dimensione (20 px), colorata
  in base allo stato (verde in funzione, ambra in pausa, grigia
  ferma/spenta): lavatrice `mdi:washing-machine`, asciugatrice
  `mdi:tumble-dryer`, lavastoviglie `mdi:dishwasher`,
  climatizzatori `mdi:snowflake` (sostituisce l'emoji ❄️, che non
  cambiava colore), altri tipi secondo configurazione, fallback
  `mdi:power-plug`.
- Attributi carichi del sensore gestione carichi: aggiunti
  `appliance_type` e `icon` per ogni carico (elettrodomestici e
  clima), così la card non deve indovinare il tipo dal nome.
