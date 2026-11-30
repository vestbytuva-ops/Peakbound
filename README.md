# Peakbound

Peakbound er et fysikkbasert 2D-kjørespill laget i Python og Pygame som et prosjekt i Informasjonsteknologi 2. Bruk farten over toppene og prøv å slå dine egne rekorder. Fjellene har spilltilpasset terreng inspirert av de virkelige fjellene.

## Start i VS Code

Åpne Peakbound-mappen i VS Code. Velg Python-tolken du har installert Pygame CE i, åpne `main.py` og trykk på kjøreknappen. Fra terminalen kan du starte med `python main.py`.

Hvis Pygame mangler, installer avhengighetene med `python -I -m pip install -r requirements.txt` fra Peakbound-mappen.

| Tast | Handling |
|---|---|
| **D** eller **→** | Gass på bakken, løft fronten i svevet |
| **A** eller **←** | Brems og rygg på bakken, senk fronten i svevet |
| **Q / E** eller **↑ / ↓** | Vipp bilen i lufta |
| **Esc** | Pause eller fortsett |
| **R** | Start turen på nytt |
| **Tab og Enter** eller **mus** | Bruk menyene |

På nye turer kan du bruke de samme to pedalene hele veien. Slipp gassen rett før en bakketopp hvis du trenger et kortere hopp. I svevet kan du gi et kort trykk på bremsen for å senke fronten mot landingen. **Q/E** og **↑/↓** gir fortsatt direkte kontroll over vinkelen. [Slik fungerer kjørefysikken](docs/physics.md).

## Spillmåter og rekorder

- **Fri kjøring.** Kjør så langt du kan før tanken går tom eller bilen blir liggende veltet. Treffer førerens hode bakken, avsluttes turen med én gang. Drivstoffkanner fyller tanken. Poengsummen er lengste avstand fra start i hele meter, pluss fem poeng per opptjent mynt.
- **Fjellpost.** Du starter med to gaver. Hard bremsing og harde landinger kan få en gave til å falle av. Hvert hus du når med minst én gave, gir 10 mynter og fyller opp til to gaver igjen. Turen slutter når du mister den siste gaven. Rekorden er flest leveringer, med distanse som avgjør hvis to turer har like mange.
- **Flukt.** Kjør fra skjelettene. Gruppen bak deg vokser underveis. Farten øker hvert tiende sekund opp til 85 % av den oppsatte toppfarten for bilmodellen med motor på maks. Grensen er den samme på alle motornivåer for den bilmodellen. Ved tankmåleren ser du hvor mange skjeletter som jager deg. Turen slutter også hvis de tar deg. Modusen har egne rekorder og spøkelsesløp.
- **Fjell.** Fjellveien er lettest, med slakere bakker. Kilimanjaro har lengre og brattere stigninger. På Mount Everest møter du høye snørygger, is og gjørme. K2 har de bratteste kneikene og flere krevende partier med is og gjørme. Kilimanjaro koster 100 mynter, Mount Everest 250 og K2 500. Ett kjøp åpner fjellet for alle bilene og alle spillmodusene.
- **Garasje.** Velg Ridge, Tinde, Rally eller Formel før du kjøper motor, tank eller dekk. Hver bil har egne nivåer og tar med seg oppgraderingene til alle fjell.

Turen lagres ved game over eller når du avslutter den. Etterpå kan du velge **Slå denne turen**, eller velge et opptak under **Tidligere turer** for samme fjell og modus. Spøkelsesbilen gjentar den lagrede bevegelsen på banen. Mynter fra alle spillmodusene går til samme saldo, og rekorder er delt opp etter fjell og modus.

Trykk på en tast eller klikk på **Åpne hovedmenyen** på tittelskjermen. Velg **Velg fjell og modus** for å bytte bane og **Garasje** for å velge kjøretøy. Den originale instrumentskiven ligger midt nederst under kjøring. Farten i km/t står under skiven, med turdata til venstre og tank og gavestatus til høyre. Når du fyller tanken, vises mengden som ble fylt på ved tankmåleren.

Motorlyden følger fart og pedal. Den fortsetter når du slipper gassen og bilen triller, også ved lav fart. Når du tar en mynt eller fyller tanken, får du et kort lydsignal og ser et ikon over bilen. Etter et hopp virvler det opp støv ved hjulet som lander, og ved harde landinger hører du et dunk. Under **Innstillinger** kan du justere kameraristingen, velge **Reduser bevegelse** eller slå av **Effektlyd**.

Spillernavn, mynter, åpne fjell, oppgraderinger per bil, effektinnstillinger og turhistorikk lagres lokalt i `saves/saves.json`. Når en eldre profil tas i bruk, beholder Ridge og Tinde sine tidligere oppgraderinger. Fjell der profilen allerede har lagrede turer, åpnes automatisk så du fortsatt kan konkurrere mot opptakene dine. Spillet beholder de fem siste turene og den beste turen per fjell og modus. En ny runde starter ved fjellets startpunkt.

Åpne **Spillerprofil** for å se registrerte turer, samlet distanse, opptjente mynter og saldoen du kan bruke. Distanse summerer den lengste avstanden fra start på hver registrerte tur. For eldre profiler begynner oversikten med turene som fortsatt finnes i historikken. Nye turer teller med selv etter at de faller ut av historikken. Ved oppstart foreslår hovedmenyen fjellet, modusen og bilen fra siste lagrede tur.

## Mapper

| Mappe | Innhold |
|---|---|
| `game/` | Spillregler, fysikk, lagring og Pygame-skjermene. Start spillet fra `main.py` i rotmappen. |
| `assets/` | Spillressurser ordnet etter bruk. Tidligere grafikkforsøk ligger i `assets/prototypes/`. |
| `tests/` | Automatiske tester med midlertidige lagringsfiler. |
| `docs/` | UML, fysikkforklaring, [arkitektur](docs/architecture.md) og ressurskilder. |
| `saves/` | Lokal spillerprofil og eventuelle sikkerhetskopier. |
| `ovingsoppgaver/` | Separate IT2-øvinger. |

## Slik henger koden sammen

`main.py` starter Pygame og kjører den samme løkka for alle skjermer. For hvert bilde leser løkka hendelser som tastetrykk og museklikk, oppdaterer spillet og tegner den aktive skjermen. Kjøringen bruker faste fysikksteg på 1/120 sekund. Menyene bruker vanlige Pygame-rektangler både til å tegne knappene og til å avgjøre hva du trykket på.

| Fil | Ansvar |
|---|---|
| `main.py` | Åpner vinduet og kjører spilløkka. |
| `game/paths.py` | Finner ressursene og spillerprofilen relativt til spillmappen. |
| `game/game.py`, `game/ui.py`, `game/menu.py` og `game/instruments.py` | Styrer skjermer, innstillinger, meny, instrument og tegnerekkefølge. |
| `game/run.py` | Regler for en tur, med tank, mynter, pakkestatus og game over. |
| `game/cargo.py` og `game/chase.py` | Pakkens bevegelse i Fjellpost og skjelettene i Flukt. |
| `game/feedback.py` | Spiller av lydene ved innsamling og tegner effektene for innsamling og landing. |
| `game/vehicle.py` | Tyngdekraft, hjulkontakt, motor og rotasjon med Pygame-vektorer. |
| `game/terrain.py`, `game/scenery.py` og `game/camera.py` | Gjentakbar fjellform, bakgrunn og kamerafølging. |
| `game/replay.py` og `game/progress.py` | Opptak, avspilling og JSON-lagring. |

Spøkelsesløpet lagrer målepunkter med tid, posisjon og vinkel. Når spillet viser spøkelsesbilen, regner det ut en posisjon mellom to målepunkter. Nye turer lagrer også løypeversjonen. Når du velger et eldre opptak fra turhistorikken, gjenskaper spillet den gamle løypa og bilfysikken fra opptaket. Velg **Slå av spøkelsesbilen** for å starte på dagens løype igjen. Ved lange turer reduseres antall målepunkter for å holde lagringsfilen mindre.

## Grafikk og kilder

- **Kjøretøy og gjenstander.** Jeepen, monstertrucken, rallybilen og formelbilen bruker karosserier og hjul fra sprite-arkivene. Femmermynten, bensinkannen, pakken og leveringshytta kommer også fra arkivene.
- **Landskap og instrumenter.** Himmelen, fjellene, trærne, steinteksturene, broplankene og instrumentskiven er hentet fra sprite-mappene. Pygame setter delene sammen, beveger kamerakuttet i menyen og roterer hjul og instrumentviser. Se filene og kildene i [grafikkoversikten](docs/asset-manifest.json).

[Utviklingsdiagrammene](docs/Peakbound-UML.drawio) kan åpnes i draw.io.
