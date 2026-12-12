# tests/make_fixtures.py
import json, datetime as dt
from zoneinfo import ZoneInfo
TZ = ZoneInfo("Europe/Amsterdam")
P = dict(marge=0.03, slijtage=0.015, rte=0.81, bruikbaar=6.3, laadkw=3.0, max_prijs=0.40, cap=7, minsoc=5)
LOAD = [0.5]*7 + [0.8]*10 + [1.2]*6 + [0.5]          # 24 h, kW
WINTER = {h: 0.33 for h in range(24)} | {3: 0.3236, 4: 0.3236} | {h: 0.45 for h in (7, 8, 9)} \
       | {h: 0.47 for h in range(10, 16)} | {h: 0.54 for h in range(16, 20)} | {h: 0.42 for h in (20, 21, 22)} | {23: 0.36}
BIG = WINTER | {h: 0.25 for h in range(1, 6)}          # wide night/day spread
FLAT = {h: 0.34 for h in range(24)} | {3: 0.335}

def ts(y, m, d, H=0, M=0):
    return dt.datetime(y, m, d, H, M, tzinfo=TZ).timestamp()

def slots(start, end, prices, est_from=None, override=None):
    """15-min slots in UTC epochs from start to end; price by local hour (prices: dict hour->price)."""
    out, t = [], start
    while t < end:
        h = dt.datetime.fromtimestamp(t, TZ).hour
        p = (override or {}).get(t, prices[h])
        s = [t, t + 900, p]
        if est_from is not None and t >= est_from:
            s.append(1)
        out.append(s); t += 900
    return out

def solar(start, end, w_by_hour):
    out, t = [], start
    while t < end:
        out.append([t, w_by_hour.get(dt.datetime.fromtimestamp(t, TZ).hour, 0)]); t += 900
    return out

WIN_PV = {h: 300 for h in range(10, 15)}                    # raw W, winter
SUN_PV = {h: 3000 for h in range(9, 17)}                     # raw W, clear day
EV0 = dict(connected=False, smart_cost_limit=0, plan_start=0, plan_end=0)

def case(name, now, expect, prices=WINTER, soc=10, pv=WIN_PV, scale=0.606, adjusted=False,
         ev=EV0, p=P, load=LOAD, est_from=None, override=None, horizon_days=2, mutate=None, complete=True):
    d0 = dt.datetime.fromtimestamp(now, TZ).replace(hour=0, minute=0, second=0, microsecond=0)
    start = d0.timestamp()
    end = (d0 + dt.timedelta(days=horizon_days)).timestamp()
    inp = dict(slots=slots(start, end, prices, est_from, override), solar_ts=solar(start, end, pv),
               solar_scale=scale, solar_adjusted=adjusted, solar_complete=complete, load_kw=load, now_ts=now, soc=soc, ev=ev, p=p)
    if mutate: mutate(inp)
    return dict(name=name, input=inp, expect=expect)

N = ts(2026, 12, 8, 22, 30)          # standard run time
C = []
# fix wave #5: block by gain picks 05:00-07:00 @0.33 (value 0.46, gain ~0.038) instead of the cheaper 03:00-05:00 @0.3236 (spread te klein)
C += [case("winter_realistisch_te_klein", N, dict(limit="charge", reason="laden", n=8, start=ts(2026, 12, 9, 5, 0)))]
C += [case("groot_verschil_laden", N, dict(limit="charge", reason="laden", n=8, start=ts(2026,12,9,4,0)))]
C[-1]["input"]["slots"] = slots(ts(2026,12,8), ts(2026,12,10), BIG)
C += [case("vlakke_prijzen", N, dict(limit="none", reason="spread te klein"), prices=FLAT)]
C += [case("zonnige_dag", N, dict(limit="none", reason="zon dekt het / accu vol"), pv=SUN_PV, prices=BIG)]
C += [case("half_zon_kleiner_blok", N, dict(limit="charge", reason="laden", n_lt=8), prices=BIG,
           pv={h: 1200 for h in range(10, 15)})]   # raw W (decision A: safety uses raw pv)
C += [case("soc_hoog", N, dict(limit="none", reason="zon dekt het / accu vol"), soc=95, prices=BIG)]
C += [case("soc_half", N, dict(limit="charge", reason="laden", n_lt=8), soc=55, prices=BIG)]
C += [case("boven_plafond", N, dict(limit="none", reason="boven prijsplafond"),
           prices=BIG, p=P | {"max_prijs": 0.20})]
C += [case("negatieve_prijzen", N, dict(limit="charge", reason="laden"),
           prices=BIG | {h: -0.05 for h in range(1, 6)})]
C += [case("alleen_schattingen", N, dict(limit="none", reason="prijzen nog niet bekend"),
           prices=BIG, est_from=ts(2026, 12, 9, 0, 0))]
C += [case("deels_geschat", N, dict(limit="none", reason="prijzen nog niet bekend"),
           prices=BIG, est_from=ts(2026, 12, 9, 18, 0))]
C += [case("lege_slots", N, dict(limit="none", reason="data ontbreekt"), mutate=lambda i: i.update(slots=[]))]
C += [case("geen_zon_data", N, dict(limit="none", reason="data ontbreekt: zonverwachting"), mutate=lambda i: i.update(solar_ts=[]))]
C += [case("prijs_geen_getal", N, dict(limit="none", reason="data ontbreekt"),
           mutate=lambda i: i["slots"][50].__setitem__(2, "x"))]
C += [case("soc_onbekend", N, dict(limit="none", reason="data ontbreekt"), mutate=lambda i: i.update(soc="unknown"))]
C += [case("profiel_kapot", N, dict(limit="none", reason="data ontbreekt"), load=[0.5]*23)]
C += [case("ev_slim_laden_overlapt", N, dict(limit="charge", reason="laden", start_not_in=(ts(2026,12,9,1,0), ts(2026,12,9,3,0))),
           prices=BIG | {1: 0.24, 2: 0.24}, ev=dict(connected=True, smart_cost_limit=0.245, plan_start=0, plan_end=0))]
C += [case("ev_plan_overlapt", N, dict(limit="charge", reason="laden", start_not_in=(ts(2026,12,9,1,0), ts(2026,12,9,5,0))),
           prices=BIG | {6: 0.26}, ev=dict(connected=True, smart_cost_limit=0, plan_start=ts(2026,12,9,1,0), plan_end=ts(2026,12,9,5,0)))]
C += [case("ha_herstart_0230_halverwege", ts(2026, 12, 9, 2, 30), dict(limit="charge", reason="laden", start_ge=ts(2026,12,9,2,30), n_lt=8),
           prices=BIG, soc=40)]
C += [case("now_midden_in_slot", ts(2026, 12, 8, 22, 37), dict(limit="charge", reason="laden", start_ge=ts(2026,12,8,22,45)), prices=BIG)]
C += [case("middagdal_met_zon_uitgesloten", N, dict(limit="charge", reason="laden", start_not_in=(ts(2026,12,9,12,0), ts(2026,12,9,14,0))),
           prices=BIG | {12: 0.10, 13: 0.10}, pv=WIN_PV | {12: 3000, 13: 3000})]
C += [case("solar_al_geschaald", N, dict(limit="none", reason="zon dekt het / accu vol"), pv=SUN_PV, scale=0.1, adjusted=True, prices=BIG)]
# decision A (fix wave): safety rules use the RAW forecast, so a low learned scale no longer turns a sunny day into a grid charge
C += [case("lage_schaal_ruwe_zon_telt", N, dict(limit="none", reason="zon dekt het / accu vol"), pv=SUN_PV, scale=0.1, adjusted=False, prices=BIG)]
C += [case("gelijke_prijs_tie", N, dict(limit="charge", reason="laden", n=8, start=ts(2026,12,9,5,0)), prices=BIG | {h: 0.25 for h in range(0, 7)})]
C += [case("dst_voorjaar_92", ts(2027, 3, 27, 22, 30), dict(limit="charge", reason="laden"), prices=BIG)]
C += [case("dst_najaar_100", ts(2027, 10, 30, 22, 30), dict(limit="charge", reason="laden"), prices=BIG)]
C += [case("voor_twaalf_horizon_vandaag", ts(2026, 12, 9, 0, 30), dict(limit="charge", reason="laden", eind_le=ts(2026,12,9,23,0)), prices=BIG)]
C += [case("klein_bedrag_formaat", N, dict(limit="charge", reason="laden", limit_re=r"^0\.000001$|^0\.0\d{5}$"),
           prices=BIG | {h: 0.0 for h in range(1, 6)})]
# fix wave: incomplete solar (#4), block by gain (#5), raw pv for slot exclusion (#6)
ZON = dict(limit="none", reason="data ontbreekt: zonverwachting")
C += [case("zon_afgekapt_voor_morgen_23", N, ZON, mutate=lambda i: i.update(solar_ts=[s for s in i["solar_ts"] if s[0] < ts(2026, 12, 9, 12, 0)]))]
C += [case("zon_niet_compleet", N, ZON, complete=False)]
C += [case("zon_verschoven_450s", N, ZON, mutate=lambda i: i.update(solar_ts=[[t + 450, w] for t, w in i["solar_ts"]]))]
R5 = {h: 0.30 for h in range(7)} | {7: 0.50, 8: 0.50} | {h: 0.42 for h in (9, 10, 11)} | {h: 0.40 for h in range(12, 24)}
C += [case("blok_op_winst_niet_prijs", N, dict(limit="charge", reason="laden", n=9, start=ts(2026, 12, 9, 4, 45)), prices=R5, soc=5,
           pv={}, load=[0.5] * 24, override={t: 0.28 for t in range(int(ts(2026, 12, 9, 20, 30)), int(ts(2026, 12, 9, 23, 0)), 900)})]
C += [case("winst_gelijk_laatste_wint", N, dict(limit="charge", reason="laden", n=3, start=ts(2026, 12, 9, 5, 15)), prices=BIG, soc=70)]
C += [case("middag_ruwe_zon_uitgesloten", N, dict(limit="charge", reason="laden", start_not_in=(ts(2026, 12, 9, 12, 0), ts(2026, 12, 9, 14, 0))),
           prices=BIG | {12: 0.10, 13: 0.10}, pv=WIN_PV | {12: 700, 13: 700}, load=[0.5] * 24)]
json.dump(C, open("tests/fixtures.json", "w"))
print(len(C), "cases")
