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

- **Fri kjøring.** Kjør så langt du kan før bilen velter eller tanken går tom. Drivstoffkanner fyller tanken. Mynter gir poeng og kan brukes i garasjen. Poengsummen er lengste avstand fra start i hele meter, pluss fem poeng per opptjent mynt.
- **Fjellpost.** Lever pakker ved hyttene. Harde landinger skader pakken. En hel eller skadet pakke gir ti bonusmynter når den kommer fram. Ved neste hytte får du en ny pakke. Rekorden er flest leveringer, med distanse som avgjør hvis to turer har like mange.
- **Fjell og kjøretøy.** Velg Mount Everest, K2, Kilimanjaro eller den opprinnelige Fjellveien. Alle fire banene får gradvis brattere bakker, mer ujevne steinpartier og trebroer over juv. På Mount Everest kommer første bro etter omtrent 53 meter. Ridge er lett og rask. Tinde har mer kraft oppover og høyere drivstofforbruk.

Turen lagres ved game over eller når du avslutter den. Etterpå kan du velge **Slå denne turen**, eller velge et opptak under **Tidligere turer** for samme fjell og modus. Spøkelsesbilen gjentar den lagrede bevegelsen på banen. Oppgraderinger og myntsaldo er felles for de to spillmodusene, og rekorder er delt opp etter fjell og modus.

Trykk på en tast eller klikk på tittelskjermen. Velg **Velg fjell og modus** for å bytte bane og **Garasje** for å velge kjøretøy. Den originale instrumentskiven ligger midt nederst under kjøring. Farten i km/t står under skiven, med turdata til venstre og tank og pakkestatus til høyre. Når du fyller tanken, vises mengden som ble fylt på ved tankmåleren.

Når du tar en mynt eller fyller tanken, får du et kort lydsignal og ser et ikon over bilen. Etter et hopp virvler det opp støv ved hjulet som lander. Hardere treff gir mer kameraristing. Under **Innstillinger** kan du justere ristingen, velge **Reduser bevegelse** eller slå av **Effektlyd**.

Spillernavn, mynter, motor, tank, dekk, effektinnstillinger og turhistorikk lagres lokalt i `saves/saves.json`. Spillet beholder de fem siste turene og den beste turen per fjell og modus. Lagringen registrerer ferdige turer. En ny runde starter ved fjellets startpunkt.

## Slik henger koden sammen

| Fil | Ansvar |
|---|---|
| `main.py` | Åpner vinduet og kjører spilløkka. |
| `game/game.py`, `game/ui.py`, `game/menu.py` og `game/instruments.py` | Styrer skjermer, innstillinger, meny, instrument og tegnerekkefølge. |
| `game/run.py` | Regler for en tur, med tank, mynter, pakkestatus og game over. |
| `game/feedback.py` | Spiller av lydene ved innsamling og tegner effektene for innsamling og landing. |
| `game/vehicle.py` | Tyngdekraft, hjulkontakt, motor og rotasjon med Pygame-vektorer. |
| `game/terrain.py`, `game/scenery.py` og `game/camera.py` | Gjentakbar fjellform, bakgrunn og kamerafølging. |
| `game/replay.py` og `game/progress.py` | Opptak, avspilling og JSON-lagring. |

Spøkelsesløpet lagrer målepunkter med tid, posisjon og vinkel. Når spillet viser spøkelsesbilen, regner det ut en posisjon mellom to målepunkter. Nye turer lagrer også løypeversjonen. Når du velger et eldre opptak fra turhistorikken, gjenskaper spillet den gamle løypa og bilfysikken fra opptaket. Velg **Slå av spøkelsesbilen** for å starte på dagens løype igjen. Ved lange turer reduseres antall målepunkter for å holde lagringsfilen mindre.

## Grafikk og kilder

- **Kjøretøy og gjenstander.** Ridge bruker jeepen fra sprite-mappen og Tinde bruker monstertrucken. Begge har egne hjul og en sjåfør. Femmermynten, bensinkannen, pakken og leveringshytta kommer fra de vedlagte arkivene.
- **Landskap og instrumenter.** Himmelen, fjellene, trærne, steinteksturene, broplankene og instrumentskiven er hentet fra sprite-mappene. Pygame setter delene sammen, beveger kamerakuttet i menyen og roterer hjul og instrumentviser. Se filene og kildene i [grafikkoversikten](docs/asset-manifest.json).

[Utviklingsdiagrammene](docs/Peakbound-UML.drawio) kan åpnes i draw.io.
