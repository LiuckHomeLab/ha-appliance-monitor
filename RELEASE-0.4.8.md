# Appliance Monitor v0.4.8

- Fix pannello Storico: accensioni calcolate da `hvac_action` (heating) invece che dallo stato heat, che in Auto/Eco/Manuale resta heat anche in idle gonfiando timeline e tempo acceso. Tempo acceso in minuti interi sotto l'ora.
