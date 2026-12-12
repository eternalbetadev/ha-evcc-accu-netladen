# Accu netladen — zonbewust je thuisaccu uit het net laden met Home Assistant en evcc

> **Status: beta.** Draait sinds december 2026 in schaduwmodus bij één installatie (thuisaccu bestuurd door evcc 0.320). Gebruik op eigen risico en begin altijd in schaduwmodus.

*English summary: a Home Assistant package that decides each night whether an evcc-managed home battery should charge from the grid, and in which time window. It never grid-charges when tomorrow's sun will fill the battery, only charges when the price spread beats round-trip losses + wear + a margin, never while the EV charges, and fails safe on missing data. Entities and docs are in Dutch.*

## Wat doet het?

Met een dynamisch energiecontract is stroom 's nachts soms veel goedkoper dan overdag. Een thuisaccu kan die goedkope stroom opslaan. Maar:

- als het morgen zonnig is, vult de zon de accu gratis — dan wil je **niet** uit het net laden;
- door laadverliezen (bij mij ~19%) en slijtage loont laden alleen als het prijsverschil groot genoeg is;
- tegelijk de auto én de accu laden kan je hoofdzekering overbelasten.

evcc kan de accu uit het net laden zolang de stroomprijs onder een grens ligt (`batteryGridChargeLimit`), maar kijkt daarbij niet naar de zon of naar wat de stroom later waard is. Dit pakket doet dat wel:

1. **Om 22:30** rekent HA uit of laden loont, en zo ja in welk aaneengesloten blok kwartieren.
2. **Alleen in dat blok** krijgt evcc een laadlimiet; daarbuiten altijd `none`.
3. **Om 07:00** wordt de limiet hoe dan ook weggehaald (vangnet), en een **watchdog** controleert elk kwartier of er geen limiet achterblijft.

## Hoe beslist het?

Per nacht:

| Stap | Wat | Regel |
|---|---|---|
| 1 | Controleren | Alleen echte leveranciersprijzen (geen evcc-schattingen) tot morgen 23:00, een complete zonverwachting en een geldig laadniveau. Ontbreekt iets: **niet laden**. |
| 2 | Hoeveel is nodig? | `bruikbare capaciteit − wat er al in zit − zonoverschot morgen`. Minder dan 0,5 kWh: **niet laden** ("zon dekt het / accu vol"). |
| 3 | Welke kwartieren mogen? | Niet als de zon dan meer levert dan het huis verbruikt, en niet als de auto dan (gepland) laadt. |
| 4 | Welk blok? | Elk aaneengesloten blok onder het prijsplafond wordt doorgerekend: wanneer gebruikt het huis de netstroom, en tegen welke prijs? Het blok met de **hoogste winst** wint. |
| 5 | Loont het? | `winst = waarde later − laadprijs / rendement − slijtage`. Alleen laden als `winst ≥ marge`. |

Met de standaardinstellingen (rendement 0,81, slijtage €0,015, marge €0,03) moet de stroom later dus **ongeveer 1,35 à 1,45 keer zoveel waard zijn** als hij bij het laden kost. De volledige uitleg staat in [docs/ontwerp.md](docs/ontwerp.md).

## Vereisten

- **Home Assistant** met de actie `recorder.get_statistics` (versies van 2025 en later), met [packages](https://www.home-assistant.io/docs/configuration/packages/) aan.
- **evcc** (getest met 0.320) dat je thuisaccu bestuurt: de accu moet in evcc als `battery`-meter staan en "laden uit het net" moet werken.
- **MQTT**: evcc en HA aan dezelfde MQTT-broker (bv. de Mosquitto-app), met de MQTT-integratie in HA. evcc gebruikt standaard het topic `evcc`.
- Een **dynamisch energiecontract** met prijzen per uur of kwartier in evcc (`tariffs: grid:`).
- Een **zonverwachting** in evcc (`tariffs: solar:`). Zonder zonverwachting laadt het systeem nooit.

## Installatie

1. **Packages aanzetten.** Staat dit nog niet in je `configuration.yaml`, voeg het toe:
   ```yaml
   homeassistant:
     packages: !include_dir_named packages
   ```
2. **Bestand neerzetten.** Kopieer [`packages/accu_netladen.yaml`](packages/accu_netladen.yaml) naar `/config/packages/accu_netladen.yaml`.
3. **Aanpassen.** Zoek in het bestand naar `PAS AAN`:
   - het adres van evcc (`resource:`);
   - het blok `instellingen:` in de automation "Accu netladen plannen" (accugrootte, laadvermogen, rendement…);
   - als je auto niet op het eerste evcc-laadpunt zit: `laadpunt_index` en het MQTT-topic in "Accu netladen uitvoeren".
4. **Database sparen.** De evcc-sensor heeft grote attributen. Zet hem uit de recorder in `configuration.yaml`:
   ```yaml
   recorder:
     exclude:
       entities:
         - sensor.evcc_state
   ```
   (Heb je al een `recorder:`-blok, voeg de regels daaraan toe.)
5. **Controleren en herstarten.** Instellingen → Systeem → Herstarten → "Configuratie controleren", daarna herstarten.
6. **Controleren of de data binnenkomt.** In Ontwikkelhulpmiddelen → Statussen moet `sensor.evcc_state` een recent unix-tijdstip tonen, met attributen `forecast`, `battery`, `loadpoints` en `homePower`, en `sensor.accu_huisverbruik` je huidige huisverbruik in W.
7. **Aanzetten.** Zet `input_boolean.accu_netladen_actief` aan. `input_boolean.accu_netladen_live` blijft **uit**: dat is de schaduwmodus.

## Schaduwmodus en live gaan

Zolang `accu_netladen_live` **uit** staat, beslist het systeem elke nacht en schrijft het op wat het *zou* doen, maar het stuurt niets naar evcc.

- `input_text.accu_netladen_besluit` — het besluit van vannacht, bv. `14-01 22:30 spread te klein | gain -0.0412 need 4.20`.
- `input_text.accu_netladen_laatste_publicatie` — wat er naar evcc gestuurd zou zijn, bv. `SCHADUW none 15-01 07:00`.
- Het **logboek** (filter op "Accu netladen") toont elk besluit met alle getallen.

Laat het minstens een week in schaduwmodus draaien en kijk elke ochtend: zou het laden verstandig zijn geweest? Raakte de accu leeg? Was het zonnig? Pas als je de besluiten vertrouwt, zet je `accu_netladen_live` aan. Op dat moment wordt één keer `none` naar evcc gestuurd, zodat je schoon begint.

**Terugdraaien** kan altijd: zet `accu_netladen_actief` uit. De limiet in evcc wordt dan meteen weggehaald en het plan gewist.

## Verbruiksprofiel

**Je hoeft niets in te vullen.** Het systeem moet weten hoeveel je huis per uur verbruikt, om te schatten wanneer de accu leegloopt. Dat leert het zelf:

- evcc rekent het huisverbruik al uit (`homePower`), zonder het laden van de auto en zonder de accu. Het pakket bewaart dat als `sensor.accu_huisverbruik`.
- Elke avond om 22:00 middelt de automation "Accu netladen verbruiksprofiel" de uurgemiddelden van de afgelopen 14 dagen per uur van de dag, en zet de uitkomst in `input_text.accu_verbruiksprofiel` (24 waarden in kW, van 00–01 tot 23–24).
- Uren met minder dan 3 metingen krijgen 0,5 kW. De eerste dagen na installatie is het profiel dus grotendeels vlak; na ongeveer twee weken is het compleet, en daarna past het zich vanzelf aan het seizoen aan.

Wil je het meteen zien in plaats van om 22:00: voer de automation "Accu netladen verbruiksprofiel" één keer handmatig uit.

## Instellingen

In het blok `instellingen:` van de automation "Accu netladen plannen":

| Instelling | Standaard | Betekenis |
|---|---|---|
| `cap` | 7 | Nominale capaciteit van de accu (kWh). |
| `minsoc` | 5 | Minimaal laadniveau in %, zoals ingesteld in evcc. Daaronder ontlaadt de accu niet. |
| `bruikbaar` | 6.3 | kWh die je realistisch uit de accu haalt. |
| `laadkw` | 3.0 | Maximaal laadvermogen uit het net (kW). |
| `rte` | 0.81 | Rendement heen-en-terug: kWh eruit / kWh erin. **Meet dit zelf** over een paar weken (ontladen ÷ geladen). |
| `slijtage` | 0.015 | €/kWh voor accuslijtage per geladen kWh. |
| `marge` | 0.03 | €/kWh die laden minimaal moet opleveren, als buffer voor onzekerheid. Lager = vaker laden. |
| `max_prijs` | 0.40 | €/kWh. Vangnet: nooit laden boven deze prijs, wat de berekening ook zegt. |

Prijzen zijn all-in (inclusief energiebelasting en btw), zoals evcc ze toont.

## Veiligheid

- **Bij twijfel niet laden.** Ontbrekende prijzen, zonverwachting, laadniveau of verouderde evcc-data leiden altijd tot `none`.
- **Ruwe zonverwachting voor de veiligheidsregels.** De beslissing "vult de zon de accu?" gebruikt de verwachting zónder de correctiefactor die evcc leert, zodat een lage factor (sneeuw, schaduw) een zonnige dag nooit in "laden" verandert.
- **Alleen in het venster.** evcc laadt zolang de prijs onder de limiet ligt. Daarom staat de limiet alleen tussen start en eind, en daarbuiten altijd op `none`.
- **07:00-vangnet** en **watchdog** (elk kwartier): een achtergebleven limiet wordt opgeruimd en gemeld.
- **Herstart van HA**: eerst `none` naar evcc, dan opnieuw plannen.
- **Auto gaat laden tijdens het venster**: de accu stopt meteen met laden uit het net en gaat die nacht niet verder.
- **Controle na elke publicatie**: 2 minuten later wordt teruggelezen wat evcc echt gebruikt; klopt het niet, dan komt er een melding.

## Hoofdzekering beschermen (sterk aanbevolen)

Het pakket laat auto en accu niet tegelijk laden, maar dat is geen harde garantie: tussen het moment dat de auto begint en het moment dat evcc de `none` verwerkt, zitten seconden tot een minuut. En sluit je de auto later aan of laad je op "Snel", dan zag de planning dat niet aankomen. evcc telt het laden van de accu uit het net bovendien niet mee in zijn eigen lastbeheer.

**Reken per fase, niet in totaal.** Een aansluiting van 3×25 A geeft 25 A per fase. Voorbeeld met een auto op 11 kW (3 × 16 A) en een accu die op één fase met 3 kW laadt (13 A):

| | Fase met de accu |
|---|---|
| Hoofdzekering | 25 A |
| Auto 11 kW | −16 A |
| **Over voor accu + huis** | **9 A ≈ 2 kW** |
| Accu 3 kW | 13 A → al 29 A, zonder huisverbruik |

**De harde vangrail zit in evcc: lastbeheer met een circuit dat je netmeter gebruikt.** evcc meet dan de echte stroom per fase (inclusief accu, oven en waterkoker) en knijpt de auto af als een fase boven het maximum komt.

1. evcc → Configuratie → **Lastmanagement**. Maak een circuit met:
   ```yaml
   - name: hoofdaansluiting
     title: Hoofdzekering
     maxCurrent: 24        # A per fase; 1 A onder je zekering als buffer
     meter: <jouw netmeter>  # bv. "grid", of de interne naam (zoals "db:1") bij een via de UI ingestelde meter
   ```
   **Vul `meter` in.** Zonder meter telt evcc alleen de laadpunten op en ziet hij het laden van de accu niet.
2. Configuratie → **Laadpunten** → je laadpaal → **Stroomkring**: kies het circuit.
3. Herstart evcc. In `/api/state` staat het circuit daarna onder `circuits`, met hetzelfde vermogen als je netmeter.

Kanttekeningen: evcc noemt lastbeheer nog experimenteel, regelt per cyclus (standaard 30 s), en wil dat interne power sharing van de laadpaal uit staat. Je netmeter moet de stroom per fase doorgeven (`grid.currents` in `/api/state`).

Heb je een zware aansluiting (bv. 3×35 A) of laadt je auto op één fase, reken het dan na: misschien is er ruimte genoeg.

## Bekende beperkingen

- Het verbruiksprofiel is een gemiddelde over 14 dagen per uur van de dag; het kent geen verschil tussen werkdag en weekend.
- Eén laadblok per nacht, één laadpunt voor de auto.
- Begint de auto te laden tijdens het venster, dan gaat de accu die nacht niet meer verder.
- Ontladen regelt het niet: dat blijft aan evcc en je accu.
- Gebouwd en getest met de Nederlandse situatie (dynamische uurprijzen, salderen tot 2027).

## Testen

In [`tests/`](tests/) staan 34 testgevallen (zonnige dag, auto-overlap, zomertijd, ontbrekende data, negatieve prijzen…). De tests draaien het echte beslisscript in Home Assistant:

```bash
python3 -I tests/make_fixtures.py     # maakt tests/fixtures.json
python3 -I tests/compact.py           # maakt tests/compact.json (kleiner, om naar HA te sturen)
```

Zet [`tests/test_harness.yaml`](tests/test_harness.yaml) als script in HA, roep het aan met `cases:` = de inhoud van `compact.json`, sla het antwoord op als `tests/harness_out.json`, en draai:

```bash
python3 -I tests/run_harness_check.py
```

Het verbruiksprofiel heeft een eigen controle: [`tests/profiel_check.py`](tests/profiel_check.py) rekent het profiel onafhankelijk in Python uit. Zonder argumenten draait het een zelftest (o.a. zomertijdwissel, te weinig data, negatieve waarden); met een opgeslagen antwoord van HA (`{"profiel": …, "stats": <antwoord van recorder.get_statistics>}`) vergelijkt het de uitkomst van HA met die van Python:

```bash
python3 -I tests/profiel_check.py                 # zelftest
python3 -I tests/profiel_check.py antwoord.json   # vergelijk met HA
```

## Feedback

Graag! Gebruik de [Issues](../../issues) voor fouten en ideeën, en de [Discussions](../../discussions) voor vragen en ervaringen. Bij een fout helpt het als je meestuurt:

- je evcc-versie en accu;
- de inhoud van `input_text.accu_netladen_besluit`;
- de logboekregels "Accu netladen" van die nacht.

## Licentie

[MIT](LICENSE). Geen garantie: dit stuurt apparatuur aan die geld kost en je hoofdzekering belast. Begin in schaduwmodus.
