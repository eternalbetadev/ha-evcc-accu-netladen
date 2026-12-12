# tests/profiel_check.py
# Onafhankelijke Python-versie van de automation "Accu netladen verbruiksprofiel".
#
#   python3 -I tests/profiel_check.py
#       draait de ingebouwde zelftest (synthetische data).
#   python3 -I tests/profiel_check.py antwoord.json [Europe/Amsterdam]
#       antwoord.json = {"profiel": "<uitkomst uit HA>", "stats": <service_response van recorder.get_statistics>}
#       rekent het profiel opnieuw uit en vergelijkt het met de uitkomst van HA.
import datetime as dt
import json
import sys
from zoneinfo import ZoneInfo

SENSOR = "sensor.accu_huisverbruik"
MIN_METINGEN = 3
STANDAARD_KW = 0.5


def profiel(stats, tz):
    rijen = (stats.get("statistics") or {}).get(SENSOR, [])
    per_uur = {h: [] for h in range(24)}
    for r in rijen:
        m = r.get("mean")
        if isinstance(m, (int, float)) and not isinstance(m, bool):
            uur = dt.datetime.fromisoformat(r["start"]).astimezone(tz).hour
            per_uur[uur].append(m / 1000)
    waarden = [max(sum(v) / len(v), 0) if len(v) >= MIN_METINGEN else STANDAARD_KW for v in per_uur.values()]
    return "; ".join(f"{w:.2f}" for w in waarden)


def zelftest():
    tz = ZoneInfo("Europe/Amsterdam")
    start = dt.datetime(2026, 3, 20, tzinfo=dt.timezone.utc)   # loopt over de zomertijdwissel van 29 maart heen
    rijen = []
    for i in range(14 * 24):
        t = start + dt.timedelta(hours=i)
        lokaal_uur = t.astimezone(tz).hour
        mean = 300 + 100 * lokaal_uur            # W: uur h = 0,3 + 0,1·h kW
        if lokaal_uur == 3:
            mean = -50 if i < 48 else None       # uur 3: alleen ongeldige of negatieve waarden
        rijen.append({"start": t.isoformat(), "end": (t + dt.timedelta(hours=1)).isoformat(), "mean": mean})
    p = profiel({"statistics": {SENSOR: rijen}}, tz).split("; ")
    assert len(p) == 24, p
    assert p[0] == "0.30" and p[23] == "2.60", p
    assert p[3] == "0.50", p                     # 2 negatieve metingen (< 3) en verder None -> standaard
    assert profiel({"statistics": {}}, tz) == "; ".join(["0.50"] * 24)
    assert profiel({"statistics": None}, tz) == "; ".join(["0.50"] * 24)
    weinig = {"statistics": {SENSOR: rijen[:48]}}  # 2 dagen: elk uur < 3 metingen
    assert profiel(weinig, tz) == "; ".join(["0.50"] * 24)
    drie_neg = [{"start": (start + dt.timedelta(days=d)).isoformat(), "mean": -200} for d in range(3)]
    assert profiel({"statistics": {SENSOR: drie_neg}}, tz).split("; ")[1] == "0.00"   # negatief gemiddelde -> 0
    assert len(profiel({"statistics": {SENSOR: rijen}}, tz)) <= 255
    print("zelftest: OK")


if __name__ == "__main__":
    zelftest()
    if len(sys.argv) > 1:
        d = json.load(open(sys.argv[1]))
        tz = ZoneInfo(sys.argv[2] if len(sys.argv) > 2 else "Europe/Amsterdam")
        verwacht = profiel(d["stats"], tz)
        n = len((d["stats"].get("statistics") or {}).get(SENSOR, []))
        print(f"{n} uurrijen")
        print("HA:    ", d["profiel"])
        print("Python:", verwacht)
        if d["profiel"] != verwacht:
            print("VERSCHIL"); sys.exit(1)
        print("gelijk: OK")
