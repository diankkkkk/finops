#!/usr/bin/env python3
"""Compare live target row counts against manifest.json. Exit 1 on any mismatch."""
import json, subprocess, sys
snap, profile, wh, cat, sch = sys.argv[1:6]
with open(f"{snap}/manifest.json") as f:
    man = json.load(f)
expected = man.get("row_counts", {})
if not expected:
    print("  manifest has no row_counts (pyarrow absent at export) — skipping parity check")
    sys.exit(0)
bad = 0
for t, exp in sorted(expected.items()):
    stmt = f"SELECT COUNT(*) FROM {cat}.{sch}.{t}"
    p = subprocess.run(["databricks","--profile",profile,"api","post","/api/2.0/sql/statements",
        "--json", json.dumps({"warehouse_id":wh,"statement":stmt,"wait_timeout":"50s"})],
        capture_output=True, text=True)
    try:
        got = int(json.loads(p.stdout)["result"]["data_array"][0][0])
    except Exception:
        print(f"  [??] {t}: could not read count"); bad += 1; continue
    flag = "ok" if got == exp else "MISMATCH"
    if got != exp: bad += 1
    print(f"  [{flag}] {t}: expected {exp}, got {got}")
print(f"verify: {bad} mismatch(es)")
sys.exit(1 if bad else 0)
