# Arkitektur

`main.py` åpner Pygame-vinduet og kjører løkka. Den leser hendelser, oppdaterer spillet og tegner neste bilde. Skjermen tegnes i et fast format og skaleres til vinduet. `Game` holder styr på hvilken skjerm som er aktiv og kobler sammen spilløkka med menyene og den pågående turen.

## En tur fra start til lagring

1. Når spilleren velger **Start kjøring**, oppretter `Game` en `Run` med valgt kjøretøy, terreng og oppgraderinger.
2. `Run` oppdaterer bilen i faste fysikksteg og holder rede på drivstoff, mynter, distanse og eventuelle pakker. `Vehicle` bruker høyde og stigning fra `Terrain` for å beregne kontakt med underlaget.
3. `Camera` velger utsnittet. `Scenery` tegner bakgrunnen, og `UI` viser enten instrumentene eller en meny.
4. `ReplayRecorder` tar vare på målepunkter under turen. `ProgressStore` lagrer resultatet, oppdaterer saldo og summerer profilstatistikken i samme lagring. `GhostReplay` kan senere tegne en tidligere tur fra opptaket.

## Ressurser og profil

`game/paths.py` finner prosjektmappen ut fra hvor filen ligger, slik at grafikk og lyd lastes fra samme sted enten spillet åpnes fra VS Code eller en annen terminalmappe. Spillerprofilen ligger i `saves/saves.json`. Tester sender inn en midlertidig sti. Se [README](../README.md) for mappestrukturen og [Draw.io-diagrammet](Peakbound-UML.drawio) for en visuell oversikt.
