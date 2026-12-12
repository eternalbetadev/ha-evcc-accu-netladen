# Compare in-HA checksums (harness_out.json) with originals (compact.py), then write results.json and run check.py.
import json, math, subprocess, sys
sys.path.insert(0, "tests")
from compact import compact
F = json.load(open("tests/fixtures.json"))
H = json.load(open("tests/harness_out.json"))
bad = 0
for f in F:
    want = compact(f["name"], f["input"])[1]
    got = H[f["name"]]["chk"]
    for k, w in want.items():
        g = got[k]
        ok = (math.isclose(g, w, rel_tol=1e-9, abs_tol=1e-9) if isinstance(w, (int, float)) and not isinstance(w, bool) and isinstance(g, (int, float)) else g == w)
        if not ok: bad += 1; print("MISMATCH", f["name"], k, w, g)
print(f"checksums: {len(F)} cases compared, {bad} mismatches")
if bad: sys.exit(1)
json.dump({n: v["resp"] for n, v in H.items()}, open("tests/results.json", "w"))
sys.exit(subprocess.call([sys.executable, "-I", "tests/check.py"]))
