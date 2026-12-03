"""AC-23: every gate (T2, T4, T7) failed on its plant before it passed, both at the same git SHA.
T1 is a stated limit (Spencer, 2026-10-21): its plant must fail, and a later real row at the same SHA
must be recorded with the four latency parts, but that row may fail the 50 ms bar. Reads fraud_ops.gate_run only."""
import json

import pytest

from src.gates import plants
from src.gates.t5_attempt import PLANTS as T5_PLANTS

pytestmark = pytest.mark.timeout(300)
STATED_LIMITS = {"T1"}  # recorded, not passed: e2e p99 288 ms at 50 clients (DEMO-PRD section 8)
PCTS = ("p50", "p95", "p99")
LATENCY_PARTS = ("e2e", "server_total", "serving_overhead", "feature_lookup")


def test_each_gate_failed_on_plant_before_passing(sql, catalog):
    rows = sql(f"""SELECT gate_id, unix_micros(run_ts) AS run_us, git_sha, plant, passed, metrics FROM `{catalog}`.`fraud_ops`.`gate_run`
                   ORDER BY run_ts""")
    missing = {}
    for gate, modes in plants.PLANTS.items():
        runs = [r for r in rows if r["gate_id"] == gate]
        real_ok = ("true", "false") if gate in STATED_LIMITS else ("true",)
        pairs = [(p, r) for p in runs for r in runs
                 if p["plant"] in modes and p["passed"] == "false" and r["plant"] == plants.NONE
                 and r["passed"] in real_ok and r["git_sha"] == p["git_sha"] and int(r["run_us"]) > int(p["run_us"])]
        if gate in STATED_LIMITS:
            pairs = [(p, r) for p, r in pairs if all(
                set(PCTS) <= set((json.loads(r["metrics"] or "{}").get("latency") or {}).get(part) or {})
                for part in LATENCY_PARTS)]
        if not pairs:
            missing[gate] = [(r["run_us"], r["git_sha"][:8], r["plant"], r["passed"]) for r in runs]
    assert not missing, f"no plant-fail then real-pass pair at one SHA: {missing}"


# AC-22 (gate 2): T4 live and T5 each failed on every one of their plants before a passing real run, all at one SHA.
GATE2_PLANTS = {"T4L": ("shift_window",), "T5": T5_PLANTS}


def test_gate2_plants_failed_before_passing(sql, catalog):
    rows = sql(f"""SELECT gate_id, unix_micros(run_ts) AS run_us, git_sha, plant, passed FROM `{catalog}`.`fraud_ops`.`gate_run`
                   WHERE gate_id IN ('T4L', 'T5')
                     -- an app press (gate_t5_press) writes T5 rows with trigger "app"; only gate runs count (review H4)
                     AND (gate_id <> 'T5' OR get_json_object(config, '$.trigger') = 'gate')
                   ORDER BY run_ts""")
    missing = {}
    for gate, modes in GATE2_PLANTS.items():
        runs = [r for r in rows if r["gate_id"] == gate]
        shas = [r["git_sha"] for r in runs if r["plant"] == plants.NONE and r["passed"] == "true"
                and all(any(p["plant"] == m and p["passed"] == "false" and p["git_sha"] == r["git_sha"]
                            and int(p["run_us"]) < int(r["run_us"]) for p in runs) for m in modes)]
        if not shas:
            missing[gate] = [(r["run_us"], r["git_sha"][:8], r["plant"], r["passed"]) for r in runs]
    assert not missing, f"no run where every plant failed before a real pass at one SHA: {missing}"
