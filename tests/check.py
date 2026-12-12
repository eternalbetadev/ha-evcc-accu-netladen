# tests/check.py
import json, re, sys
F = {c["name"]: c for c in json.load(open("tests/fixtures.json"))}
R = json.load(open("tests/results.json"))       # {name: response dict}
fail = 0
for name, c in F.items():
    e, r = c["expect"], R.get(name)
    errs = []
    if r is None: errs.append("no result")
    else:
        lim = r.get("limit")
        if e["limit"] == "none" and lim != "none": errs.append(f"limit {lim} != none")
        if e["limit"] == "charge":
            if not re.fullmatch(r"-?\d+\.\d{6}", str(lim)): errs.append(f"bad limit format {lim!r}")
            if not r.get("start") or not r.get("eind") or r["eind"] <= r["start"]: errs.append("bad window")
            if r.get("gain", -1) < c["input"]["p"]["marge"] - 1e-9: errs.append("gain < marge on charge")
        if not str(r.get("reason", "")).startswith(e["reason"]): errs.append(f"reason {r.get('reason')!r}")
        if "n" in e and r.get("n") != e["n"]: errs.append(f"n {r.get('n')} != {e['n']}")
        if "n_lt" in e and not (0 < r.get("n", 0) < 8): errs.append(f"n {r.get('n')} not < 8")
        if "start" in e and r.get("start") != e["start"]: errs.append(f"start {r.get('start')} != {e['start']}")
        if "start_ge" in e and r.get("start", 0) < e["start_ge"]: errs.append("start too early")
        if "eind_le" in e and r.get("eind", 0) > e["eind_le"]: errs.append("eind beyond horizon")
        if "start_not_in" in e:
            a, b = e["start_not_in"]
            if r.get("start", 0) < b and r.get("eind", 0) > a: errs.append("window overlaps excluded period")
        if "limit_re" in e and not re.match(e["limit_re"], str(lim)): errs.append(f"limit format {lim!r}")
    print(("PASS " if not errs else "FAIL ") + name + ("" if not errs else ": " + "; ".join(errs)))
    fail += bool(errs)
print(f"{len(F) - fail}/{len(F)} passed"); sys.exit(1 if fail else 0)
