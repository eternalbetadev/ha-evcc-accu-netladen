# Ontwerp: zonbewust laden uit het net

Dit document legt uit waarom het systeem doet wat het doet. Voor installatie: zie de [README](../README.md).

## Doel

Elke nacht beslissen of de thuisaccu (bestuurd door evcc) uit het net laadt, en in welke kwartieren:

- **Harde regel:** nooit uit het net laden als de zon de accu morgen zelf vult.
- Alleen laden als de stroom later meer waard is dan hij kost, na laadverlies, slijtage en een marge.
- Binnen die regels de accu zo goed mogelijk benutten.

Buiten scope: ontladen naar het net, en het ontladen zelf sturen (dat doet evcc).

## Hoe evcc werkt (en waarom dat ertoe doet)

| Feit | Gevolg |
|---|---|
| evcc laadt de accu uit het net zolang `huidige prijs ≤ batteryGridChargeLimit`, zonder tijdvenster. Tijdens het laden ontlaadt de accu niet. | De limiet mag alleen in het gekozen venster staan; daarbuiten altijd `none`. |
| De limiet wordt in evcc **bewaard** en overleeft een herstart, tot hij overschreven wordt. | Een verloren `none` is gevaarlijk → 07:00-vangnet en watchdog. |
| `none` naar MQTT `evcc/site/batteryGridChargeLimit/set` wist de limiet. | Zo stuurt het pakket evcc aan. |
| `forecast.grid` bevat kwartierprijzen `[start, eind, prijs]`; een 4e element `1` betekent dat evcc de prijs zelf **schat**. | Schattingen tellen niet mee: alleen echte leveranciersprijzen. |
| `forecast.solar.timeseries` geeft per kwartier `[tijd, W]`. Als `solarAdjusted` false is, is de geleerde correctiefactor (`forecast.solar.scale`) nog niet toegepast. | Zie "Twee zonverwachtingen" hieronder. |
| Laden van de accu telt niet mee in evcc's lastbeheer: auto en accu kunnen tegelijk laden. | Het pakket voorkomt dat zelf (hoofdzekering). |

## Onderdelen

1. **`sensor.evcc_state`** — REST-sensor op evcc `/api/state`, elke minuut. State = tijdstip van de laatste poll.
2. **`script.accu_netladen_besluit`** — pure rekenfunctie: invoer als velden, besluit als antwoord, geen bijwerkingen. Daardoor los te testen.
3. **`automation.accu_netladen_plannen`** — om 22:30 en na een herstart: wist het oude plan, verzamelt de invoer, roept het besluit aan en bewaart start, eind en limiet.
4. **`automation.accu_netladen_uitvoeren`** — publiceert de limiet bij start, `none` bij eind en om 07:00, en stopt als de auto gaat laden.
5. **`automation.accu_netladen_watchdog`** — elk kwartier: limiet in evcc terwijl dat niet hoort? Opruimen en melden.
6. **`script.accu_netladen_publiceer`** — de enige plek die naar evcc stuurt; in schaduwmodus alleen loggen.
7. **`script.accu_netladen_controleer`** — leest 2 minuten na een publicatie terug wat evcc gebruikt.
8. **`sensor.accu_huisverbruik`** + **`automation.accu_netladen_verbruiksprofiel`** — het verbruiksprofiel. evcc's `homePower` is het huisverbruik zonder auto en accu; HA bewaart er uurgemiddelden van. Om 22:00 haalt de automation met `recorder.get_statistics` de laatste 14 dagen op en middelt per lokaal uur van de dag (uren met < 3 metingen: 0,5 kW). Het profiel wordt opgeslagen als `"0.45; 0.40; …"`: met `"; "` als scheidingsteken, omdat HA een tekst als `"0.45,0.40"` automatisch in een lijst zou omzetten. De planner leest de getallen er met een reguliere expressie uit, dus ook een met de hand ingevuld profiel met komma's werkt.

## Het besluit, stap voor stap

### 1. Controleren

- Prijzen die evcc schat worden weggelaten. Reiken de echte prijzen niet tot morgen 23:00: `prijzen nog niet bekend`.
- Ontbrekende of ongeldige invoer (laadniveau, profiel, prijzen): `data ontbreekt`.
- **Ontbrekende zon is nooit "geen zon".** Lege zonverwachting, evcc meldt de plandag als onvolledig, of een kwartier zonder exact passende zonwaarde: `data ontbreekt: zonverwachting`.

### 2. Horizon

Van nu (afgerond op het volgende kwartier) tot 23:00 van de plandag. De plandag is morgen als we na 12:00 plannen, en vandaag als we na middernacht opnieuw plannen (bv. na een herstart om 02:30).

### 3. Twee zonverwachtingen

- **Veiligheidsregels gebruiken de ruwe verwachting** (zonder geleerde correctiefactor): "vult de zon de accu?" en "schijnt de zon in dit kwartier?". Een lage factor door sneeuw of schaduw kan een zonnige dag zo nooit in "laden" veranderen. Het systeem vergist zich liever richting minder laden.
- **De waardeberekening gebruikt de gecorrigeerde verwachting**: dat is de realistische schatting van hoeveel het huis uit de accu haalt.

### 4. Hoeveel is nodig?

```
opgeslagen = (laadniveau − minsoc) / 100 × capaciteit
zonoverschot = Σ max(0, zon_ruw − verbruik) × 0,25 h   (over de plandag)
need = max(0, bruikbaar − zonoverschot − opgeslagen)
```

Minder dan 0,5 kWh: `zon dekt het / accu vol`.

### 5. Geschikte kwartieren

Uitgesloten:

- kwartieren waarin de ruwe zon ≥ het verbruik (nooit netstroom kopen terwijl de zon schijnt);
- kwartieren waarin de auto (gepland of via slim laden onder een prijsgrens) laadt.

Aantal kwartieren nodig: `n = ⌈need / (laadvermogen × 0,25)⌉`.

### 6. Het beste blok

Elk **aaneengesloten** blok van `n` geschikte kwartieren is een kandidaat (zo heeft de uitvoerder één start en één eind). Blokken waarvan de duurste prijs boven `max_prijs` ligt vallen af.

Per kandidaat wordt de tijd daarna gesimuleerd, kwartier voor kwartier:

- het huis gebruikt eerst wat er al in de accu zat, daarna de netstroom (`need × rendement`);
- per kwartier haalt het huis `max(0, verbruik − zon) × 0,25 h` uit de accu;
- de **waarde** van de netstroom = het gewogen gemiddelde van de prijzen waarop hij gebruikt wordt;
- wat aan het eind van de horizon over is, telt als €0 (voorzichtig).

```
winst = waarde − gemiddelde laadprijs / rendement − slijtage
```

Het blok met de **hoogste winst** wint, niet het goedkoopste: een goedkoop blok laat op de avond laat geen tijd meer om de stroom te gebruiken en zou een beter nachtblok verbergen. Bij gelijke winst wint het laatste blok.

Geen kandidaten: `geen geschikt laadblok`, of `boven prijsplafond` als ze er wel waren maar allemaal te duur.

### 7. Besluit

Laden alleen als `winst ≥ marge`, anders `spread te klein`. De limiet is de duurste prijs in het blok plus 0,000001, als tekst met 6 decimalen (nooit wetenschappelijke notatie of een komma).

## Waarom deze getallen?

**Factor tussen laden en ontladen.** Laden loont als `waarde ≥ laadprijs / 0,81 + 0,015 + 0,03`, ofwel een factor `1,235 + 0,045 / laadprijs`:

| Laadprijs | Ontladen moet minstens | Factor |
|---|---|---|
| €0,20 | €0,292 | 1,46× |
| €0,30 | €0,415 | 1,38× |
| €0,40 | €0,539 | 1,35× |

**Rendement 0,81** is gemeten aan de eigen accu over een maand: (ontladen naar huis + net) ÷ (geladen uit net + zon). Stand-by verbruik zit erin; in een maand met meer cycli ligt het waarschijnlijk hoger. Meet het voor je eigen accu.

**Slijtage €0,015.** Een LFP-accu haalt ~6.000 cycli. Bij weinig cycli per dag veroudert de accu eerder door leeftijd dan door gebruik; een extra cyclus kost dan weinig. €0,015 is een voorzichtige schatting.

**Marge €0,03** dekt onzekerheid in verbruik, zon en prijzen. Een hogere marge maakt de terugverdientijd van de accu niet korter maar langer: je laat kleine winsten liggen.

**Prijsplafond €0,40** is een vangnet. Mocht de limiet blijven hangen (HA uit bij het venstereinde), dan laadt evcc hooguit tegen dit tarief. In de praktijk blokkeert de winstberekening dure laadbeurten al.

## Foutafhandeling

- **HA uit tijdens het venster:** 07:00-vangnet; bij het opstarten eerst `none`, dan opnieuw plannen; watchdog meldt een achtergebleven limiet.
- **MQTT-publicatie mislukt of evcc weigert:** de controle 2 minuten later merkt het en meldt het. Opruimstappen gebruiken `continue_on_error`, zodat een brokerfout het wissen niet afbreekt.
- **Verloren `none`** (broker- of evcc-herstart, wintertijd waardoor eind ≤ start): de watchdog stuurt `none` als er buiten het venster een limiet staat. Hij slaat een ronde over binnen 3 minuten na een publicatie (vertraging van de REST-sensor).
- **Ongeldige limiet:** alles wat geen eindig getal met |x| ≤ 1 is, wordt `none`.
- **Verouderde evcc-data** (> 1 uur): geen besluit.
- **Helpers zonder `initial`**: schaduw/live, actief, profiel en venster overleven een herstart.

## Auto en hoofdzekering

De grens ligt **per fase**, niet in het totaal. Bij 3×25 A en een auto op 11 kW (3 × 16 A) blijft op elke fase 9 A (≈ 2 kW) over voor huis en accu. Een accu die op één fase met 3 kW laadt (13 A) komt daar met de auto samen al op 29 A, nog zonder huisverbruik. Een zekering houdt een korte overbelasting van 20–40% meestal minuten vol, maar een aanhoudende niet.

Daarom twee lagen:

1. **In HA (dit pakket) — voorkomen.** Auto en accu laden nooit bewust tegelijk:
   - het besluit slaat kwartieren over waarin de auto gepland of via slim laden laadt;
   - bij de start van het venster gaat de limiet alleen naar evcc als de auto niet laadt;
   - tijdens het venster kijkt de uitvoerder live mee (MQTT `evcc/loadpoints/1/chargePower`, met de REST-sensor als reserve). Laadt de auto meer dan 1 kW, dan gaat er meteen `none` naar evcc. Het venster wordt die nacht niet hervat — bewust simpel.

   Dit is geen harde garantie: tussen het begin van het laden en de verwerking van `none` zitten seconden tot een minuut, een auto die na 22:30 wordt aangesloten ziet de planning niet aankomen, en als HA uit staat bewaakt niemand iets.

2. **In evcc — begrenzen.** Lastbeheer met een circuit dat de netmeter gebruikt (`circuits:` met `maxCurrent` en `meter`, laadpunt gekoppeld via `circuit:`). evcc regelt dan op de gemeten stroom per fase, dus ook het laden van de accu telt mee, en knijpt de auto af als een fase boven het maximum komt. Zonder `meter` telt evcc alleen de laadpunten op en ziet het de accu niet. Dit is de harde vangrail; zie de README voor de instelling.

HA kan niet controleren of het laadpunt aan een circuit hangt (de openbare evcc-API toont dat niet), daarom is dit documentatie en geen controle in de code.
