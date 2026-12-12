# Compact spec per fixture + checksums; asserts the spec rebuilds the full input exactly.
import json, datetime as dt
from collections import Counter
from zoneinfo import ZoneInfo
TZ = ZoneInfo("Europe/Amsterdam")
hr = lambda t: dt.datetime.fromtimestamp(t, TZ).hour
isnum = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool)

def rebuild(c):
    s, so = c["slots"], c["solar"]
    sl = []
    for i in range(s["count"]):
        t = s["first"] + i * s["step"]
        row = [t, t + 900, c["overrides"][str(i)] if str(i) in c["overrides"] else c["prices"][hr(t)]]
        if c["est_from"] is not None and t >= c["est_from"]: row.append(1)
        sl.append(row)
    sol = [[so["first"] + i * 900, c["solar"]["w"][hr(so["first"] + i * 900)]] for i in range(so["count"])]
    return dict(slots=sl, solar_ts=sol, solar_scale=c["solar_scale"], solar_adjusted=c["solar_adjusted"], solar_complete=c["solar_complete"],
                load_kw=c["load_kw"], now_ts=c["now_ts"], soc=c["soc"], ev=c["ev"], p=c["p"])

def compact(name, i):
    sl, so = i["slots"], i["solar_ts"]
    by = {}
    for k, s in enumerate(sl): by.setdefault(hr(s[0]), []).append(s[2])
    prices = [Counter(map(repr, by.get(h, [0]))).most_common(1)[0][0] for h in range(24)]
    prices = [next(x for x in by.get(h, [0]) if repr(x) == prices[h]) for h in range(24)]
    ov = {str(k): s[2] for k, s in enumerate(sl) if s[2] != prices[hr(s[0])] or type(s[2]) is not type(prices[hr(s[0])]) and not isnum(s[2])}
    flags = [len(s) > 3 and bool(s[3]) for s in sl]
    est = next((s[0] for s, f in zip(sl, flags) if f), None)
    assert flags == [est is not None and s[0] >= est for s in sl], name
    w = {}
    for t, v in so: w.setdefault(hr(t), set()).add(v)
    assert all(len(v) == 1 for v in w.values()), name
    c = dict(name=name, slots=dict(first=sl[0][0] if sl else None, count=len(sl), step=900), prices=prices, overrides=ov,
             est_from=est, solar=dict(first=so[0][0] if so else None, count=len(so), w=[next(iter(w.get(h, {0}))) for h in range(24)]),
             solar_scale=i["solar_scale"], solar_adjusted=i["solar_adjusted"], solar_complete=i["solar_complete"], load_kw=i["load_kw"],
             now_ts=i["now_ts"], soc=i["soc"], ev=i["ev"], p=i["p"])
    assert rebuild(c) == i, name
    nums = [(k, s[2]) for k, s in enumerate(sl) if isnum(s[2])]
    chk = dict(n_slots=len(sl), sum_p=sum(p for _, p in nums), sum_ip=sum(k * p for k, p in nums), n_est=sum(flags),
               n_nonnum=len(sl) - len(nums), n_solar=len(so), sum_w=sum(v for _, v in so),
               sum_iw=sum(k * v for k, (_, v) in enumerate(so)), first=sl[0][0] if sl else None,
               last=sl[-1][0] if sl else None, soc=i["soc"], n_load=len(i["load_kw"]), sum_load=sum(i["load_kw"]),
               load=i["load_kw"], ev=i["ev"], p=i["p"], now_ts=i["now_ts"], solar_scale=i["solar_scale"],
               solar_adjusted=i["solar_adjusted"], solar_complete=i["solar_complete"])
    return c, chk

if __name__ == "__main__":
    F = json.load(open("tests/fixtures.json"))
    out = [compact(f["name"], f["input"]) for f in F]
    json.dump([c for c, _ in out], open("tests/compact.json", "w"))
    json.dump({c["name"]: k for c, k in out}, open("tests/checksums.json", "w"))
    print(len(out), "cases round-trip OK;", len(json.dumps([c for c, _ in out])), "bytes")
