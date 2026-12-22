# Appliance Monitor 0.6.3

- Card (elettrodomestico, clima, casa, basculante) allineate al
  design system Habix: raggio 18 px, hero piatto neutro invece
  del gradiente di superficie, superfici governate dal tema
  Home Assistant con fallback nella palette neutra Home.
- Pulsante primario (Avvia/Riprendi/Svuotata) con gradiente
  sobrio Habix `linear-gradient(120deg,#1F4E5F,#2F4F74,#4B3F6E)`,
  unico gradiente della schermata. Pericolo come tinta rossa
  tenue; Apri/Chiudi basculante in tinta di stato.
- Stati ok/attenzione/allarme/info nei colori Habix
  (`#34D399` / `#FBBF24` / `#F87171` / `#6FA8BB`) per pill,
  chip, anello e carichi casa; testi secondari blu acciaio
  smorzati al grigio Habix. Illustrazioni macchine, colori di
  fase/modo clima e soglie invariati.
- Input raggio 12 px con focus `#4A7D8F`, slider con accento
  `#2F5F73`. Nessuna modifica a layout, testi, logica o
  notifiche. Versioni allineate a 0.6.3 (manifest e `VERSION`
  backend; la card non dichiara una propria costante versione).
