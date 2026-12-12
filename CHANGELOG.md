# Changelog

## 0.1.0-beta — 2026-12-12

Eerste publieke versie.

- Nachtelijk besluit (22:30) met winstberekening per laadblok, ruwe zonverwachting voor de veiligheidsregels en uitsluiting van kwartieren waarin de auto laadt.
- Uitvoerder met 07:00-vangnet, pauze bij laden van de auto en controle na elke publicatie.
- Watchdog die een achtergebleven evcc-limiet opruimt.
- Schaduwmodus (`accu_netladen_live` uit) als standaard.
- Verbruiksprofiel vult zichzelf: `sensor.accu_huisverbruik` (evcc `homePower`) en een automation die elke avond om 22:00 het gemiddelde per uur over 14 dagen berekent.
- Documentatie: hoofdzekering per fase, en lastbeheer (circuit met netmeter) in evcc als harde vangrail.
- Tests: 34 testgevallen voor het beslisscript en `tests/profiel_check.py` voor het verbruiksprofiel.
