# Peakbound

Kjør over fjellpass, hold balansen på isen og ta sats før neste motbakke. På første tur starter du på Fjellveien. Topper du samler underveis, kan brukes til å åpne flere fjell eller oppgradere bilen i garasjen.

## Start spillet

1. Pakk ut hele ZIP-filen i en mappe du kan skrive til.
2. Åpne en terminal i mappen som inneholder `main.py`, `game` og `assets`.
3. Med Python og pygame installert starter du spillet med `python main.py`. Hvis Python heter `py` eller `python3` på maskinen din, bruker du det navnet i kommandoen.
4. Velg **Spill**, en modus og **Start kjøring**.

Ved første lagring oppretter spillet `saves/saves.json`. Denne filen inneholder saldo, oppgraderinger, innstillinger og tidligere turer.

## Kontroller

| Handling | Tast |
| --- | --- |
| Gi gass | Høyrepil eller D |
| Brems og rygg | Venstrepil eller A |
| Vipp nesen opp eller ned i lufta | Pil opp eller pil ned |
| Pause og fortsett | Esc |
| Start turen på nytt | R |
| Velg i menyen | Klikk, eller flytt med piltastene og velg med Enter |

## Mål og belønninger

- **Fri kjøring.** Prøv å slå din egen distanserekord. Turen ender når bilen blir liggende på taket i 0,75 sekunder. På den løpende måleren synker distansen når du ruller bakover. Resultatet viser det lengste du nådde.
- **Fjellpost.** Nå fem forskjellige posthytter med minst én av de to gavene i behold. Kjør forbi hytta nær bakken for å registrere leveringen. Hver hytte teller én gang. Mister du begge gavene, er turen tapt. Velter bilen, settes den på hjul igjen.
- **Flukt.** Kjør så langt du kan før skjelettene tar deg. Turen ender også hvis bilen blir liggende på taket.

I Fjellpost kan en gave falle av når den sklir inn i kanten av lasteplanet med stor fart, eller når bilen lander hardt etter et hopp. Også en lettere landing kan koste en gave hvis lasten allerede har sklidd langt ut eller bilen roterer raskt. Etter at en gave faller av, går det minst et halvt sekund før den neste kan falle.

Et myntmerke langs veien gir **5 topper**. En hel forlengs eller baklengs rotasjon i lufta gir **10 topper** når du lander på hjulene. I **Tidligere turer** kan du velge et opptak og kjøre mot en spøkelsesbil på samme baneversjon. I Fjellpost blir målet da minst fem hytter og minst én mer enn i opptaket.

## Finn fram i koden

| Fil | Ansvar |
| --- | --- |
| `main.py` og `game/game.py` | Starter vinduet, behandler hendelser og bytter mellom menyer, kjøring, pause og resultat. |
| `game/run.py` og `game/cargo.py` | Teller distanse, topper og leveringer, sjekker turens slutt og beregner om lasten sitter fast. |
| `game/vehicle.py` | Beskriver bilene i `VEHICLES`. `VehicleSprite` tegner både spilleren og opptakene. `Vehicle` bruker den samme tegningen og legger til hjulkontakt og kjørefysikk. |
| `game/terrain.py` | Beskriver fjellene, former veien og bestemmer høyde og underlag ved en gitt posisjon. |
| `game/progress.py` og `game/replay.py` | Lagrer fremgang og opptak. Spøkelsesbilen finner posisjonen mellom to lagrede tidspunkter. |

Ved endringer i banene brukes baneversjonen i `game/__init__.py` for å skille nye turer fra eldre opptak. Eldre turer beholder baneversjonen de ble kjørt på.

[UML-kilden](docs/Peakbound-UML-kilde.puml) viser klassene, menytilstandene og hvordan en tur spilles inn og lagres. [Ressursoversikten](docs/asset-manifest.json) dokumenterer grafikk og lyd.

Ved endringer i Python-koden kan du kontrollere stilen med `ruff check .` og formateringen med `ruff format --check .`.
