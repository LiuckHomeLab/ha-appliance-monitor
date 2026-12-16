# Appliance Monitor 0.4.36

- Card addolcitore: livello sale sempre primario nell'anello e nelle metriche, anche in attesa del sensore (segnaposto `sensor.addolcitore_livello_sale` non ancora esistente); la potenza resta solo metrica secondaria se presente.
- Anello addolcitore riempito in proporzione al livello sale.
- Fix stato "in attesa sensore" per gli elettrodomestici senza ciclo: non più mascherato dall'entità interna `running_entity`.
