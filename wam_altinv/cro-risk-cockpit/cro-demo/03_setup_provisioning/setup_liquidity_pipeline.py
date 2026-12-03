"""setup_liquidity_pipeline.py — Reproducible setup for the Liquidity Lakeflow demo.

Provisions everything the `grc-liquidity-pipeline` Lakeflow Declarative
Pipeline needs to run end-to-end:

  1. UC Volumes:
       - liquidity_raw            (CSV/JSON source drops)
       - liquidity_pipeline_state (Auto Loader checkpoints + schema state)
  2. 14 days × 3 source systems = 42 simulated data files
       - treasury_holdings_<date>.csv from the treasury mainframe
       - funding_sources_<date>.csv   from the ALM platform
       - intraday_<date>.jsonl        from payment-system feeds
  3. Lakeflow Declarative Pipeline `grc-liquidity-pipeline`:
       - Bronze: Auto Loader from /Volumes/.../liquidity_raw/
       - Silver: typed + @dlt.expect validated
       - Gold:   gold_liquidity_daily + gold_intraday_peaks_daily
  4. Triggers a full-refresh run and waits for COMPLETED

The pipeline notebook source lives at `pipelines/liquidity_pipeline.py` —
this script uploads it to the workspace as a raw .py file (NOT as a
notebook), since the Lakeflow Pipelines API requires raw .py sources.

Idempotent: re-running is safe. Volumes use IF NOT EXISTS; data drops
get overwritten; the pipeline is upserted by name.

Usage:
  python setup_liquidity_pipeline.py
"""
from __future__ import annotations
import csv
import json
import os
import random
import subprocess
import sys
import time
from datetime import date, timedelta
from pathlib import Path

PROFILE        = "fevm-suresh"
WAREHOUSE      = "cf2f0bfeff1b2c61"
CATALOG        = "serverless_stable_suresh_catalog"
SCHEMA         = "global_risk_cockpit"
FQN            = f"{CATALOG}.{SCHEMA}"
VOLUME         = f"/Volumes/{CATALOG}/{SCHEMA}/liquidity_raw"
PIPELINE_NAME  = "grc-liquidity-pipeline"
PIPELINE_SRC   = Path(__file__).parent.parent / "04_pipelines" / "liquidity_pipeline.py"
WORKSPACE_USER = os.environ.get("WORKSPACE_USER", "suresh.sethuramaswamy@databricks.com")
WORKSPACE_SRC  = f"/Workspace/Users/{WORKSPACE_USER}/global-risk-cockpit/pipelines/liquidity_pipeline.py"
DAYS           = 14
LOCAL_STAGE    = Path("/tmp/liq_drops")

random.seed(123)


# ── Helpers ──────────────────────────────────────────────────────────────────

def db_api(method: str, path: str, payload: dict | None = None) -> dict:
    args = ["databricks", "api", method, path, "--profile", PROFILE]
    if payload is not None:
        args.extend(["--json", json.dumps(payload)])
    r = subprocess.run(args, capture_output=True, text=True, timeout=300)
    out = r.stdout.strip()
    if not out:
        return {"_empty": True, "stderr": r.stderr}
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return {"_raw": out, "stderr": r.stderr}


def run_sql(sql: str, label: str) -> None:
    payload = {"statement": sql, "warehouse_id": WAREHOUSE, "format": "JSON_ARRAY", "wait_timeout": "30s"}
    r = db_api("post", "/api/2.0/sql/statements/", payload)
    state = r.get("status", {}).get("state", "?")
    err = r.get("status", {}).get("error", {}).get("message", "")
    print(f"  {label}: {state}" + (f" — {err[:160]}" if err else ""))


def cli(args: list[str]) -> tuple[int, str, str]:
    r = subprocess.run(args, capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout, r.stderr


# ── Stage 1 — Volumes ────────────────────────────────────────────────────────

def create_volumes() -> None:
    run_sql(
        f"CREATE SCHEMA IF NOT EXISTS {FQN}",
        "ensure schema",
    )
    run_sql(
        f"""CREATE VOLUME IF NOT EXISTS {FQN}.liquidity_raw
            COMMENT 'Raw data drops from treasury / ALM / payment systems.'""",
        "create liquidity_raw volume",
    )
    run_sql(
        f"""CREATE VOLUME IF NOT EXISTS {FQN}.liquidity_pipeline_state
            COMMENT 'Auto Loader checkpoint + schema location for the SDP pipeline.'""",
        "create liquidity_pipeline_state volume",
    )


# ── Stage 2 — Generate + upload 14 days × 3 systems ──────────────────────────

def _today() -> date:
    return date.today()


INSTRUMENTS = [
    ('CASH-FED',     'Cash and Balances at Federal Reserve',  'L1',  7_700_000_000 * 0.18),
    ('UST-PORT',     'US Treasury Securities Portfolio',      'L1',  7_700_000_000 * 0.42),
    ('AGENCY-PORT',  'US Agency Securities Portfolio',        'L1',  7_700_000_000 * 0.15),
    ('AGENCY-MBS',   'US Agency MBS (Explicit)',              'L1',  7_700_000_000 * 0.10),
    ('FGN-SOV',      'Foreign Sovereign 0% RW',               'L1',  7_700_000_000 * 0.15),
    ('NON-AGENCY-MBS','Non-Agency Senior MBS',                'L2A', 1_600_000_000 * 0.80),
    ('MUNI-IG',      'High-Grade Municipals',                 'L2A', 1_600_000_000 * 0.20),
    ('CORP-IG',      'Corporate IG Bonds',                    'L2B', 440_000_000 * 0.70),
    ('EQUITY-INDEX', 'Equity Index ETFs',                     'L2B', 440_000_000 * 0.30),
]
FUNDING = [
    ('FS-001', 'Retail Demand Deposits',  'Retail Deposits',     14_500_000_000, '5y+',     25,  0.92),
    ('FS-002', 'Retail Savings Deposits', 'Retail Deposits',     10_800_000_000, '5y+',     35,  0.88),
    ('FS-003', 'Small Business Checking', 'Retail Deposits',     3_200_000_000,  '1-5y',    42,  0.78),
    ('FS-004', 'Operational Deposits',    'Operational Deposits',8_100_000_000,  '1-5y',    85,  0.50),
    ('FS-005', 'Wholesale Unsecured CD',  'Wholesale Unsecured', 4_500_000_000,  '91-365d', 155, 0.25),
    ('FS-006', 'Commercial Paper',        'Wholesale Unsecured', 2_800_000_000,  '31-90d',  180, 0.10),
    ('FS-007', 'Wholesale Term Notes',    'Wholesale Unsecured', 2_200_000_000,  '1-5y',    220, 0.50),
    ('FS-008', 'Repo (Sov Collateral)',   'Secured/Repo',        3_400_000_000,  '8-30d',   95,  0.20),
    ('FS-009', 'Repo (Agency MBS)',       'Secured/Repo',        1_600_000_000,  '8-30d',   105, 0.20),
    ('FS-010', 'FHLB Advances',           'Term/FHLB',           2_500_000_000,  '1-5y',    165, 0.65),
    ('FS-011', 'Term Funding Note',       'Term/FHLB',           1_500_000_000,  '5y+',     245, 0.95),
]
PAYMENT_SYSTEMS = {'Fedwire': 1.0, 'CHIPS': 0.7, 'ACH': 0.4, 'SWIFT': 0.3}


def stage_files() -> None:
    today = _today()
    (LOCAL_STAGE / "treasury").mkdir(parents=True, exist_ok=True)
    (LOCAL_STAGE / "funding").mkdir(parents=True, exist_ok=True)
    (LOCAL_STAGE / "intraday").mkdir(parents=True, exist_ok=True)

    for d in range(DAYS):
        dt = today - timedelta(days=d)

        # Treasury CSV
        with open(LOCAL_STAGE / f"treasury/treasury_holdings_{dt}.csv", 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['as_of_date', 'instrument_id', 'instrument_name', 'hqla_level',
                        'market_value_usd', 'source_system', 'extract_ts'])
            for iid, name, lvl, base in INSTRUMENTS:
                mv = base * (1 + random.gauss(0, 0.008))
                w.writerow([dt.isoformat(), iid, name, lvl, f"{mv:.0f}",
                            'TREASURY-MAINFRAME', f"{dt}T22:30:00Z"])

        # Funding CSV
        with open(LOCAL_STAGE / f"funding/funding_sources_{dt}.csv", 'w', newline='') as f:
            w = csv.writer(f)
            w.writerow(['as_of_date', 'source_id', 'source_name', 'category', 'notional_usd',
                        'maturity_bucket', 'cost_bps', 'stable_share', 'source_system', 'extract_ts'])
            for sid, name, cat, amt, mat, cost, stable in FUNDING:
                adj_amt = amt * (1 + random.gauss(0, 0.003))
                w.writerow([dt.isoformat(), sid, name, cat, f"{adj_amt:.0f}", mat, cost, stable,
                            'ALM-PLATFORM', f"{dt}T20:00:00Z"])

        # Intraday JSONL
        with open(LOCAL_STAGE / f"intraday/intraday_{dt}.jsonl", 'w') as f:
            for hour in range(24):
                active = 0.3
                if hour in (9, 10, 13, 14): active = 1.8
                elif hour in (8, 11, 12, 15): active = 1.4
                elif hour in (7, 16): active = 1.0
                for ps, m in PAYMENT_SYSTEMS.items():
                    mult = m * active
                    inb = 600_000_000 * mult * (1 + random.gauss(0, 0.12))
                    outb = 590_000_000 * mult * (1 + random.gauss(0, 0.12))
                    gap = max(50_000_000 * mult, abs(outb - inb) * (1 + random.gauss(0, 0.2)))
                    cnt = int(800 * mult * (1 + random.gauss(0, 0.15)))
                    f.write(json.dumps({
                        "obs_date": dt.isoformat(), "hour_of_day": hour, "payment_system": ps,
                        "inbound_usd": round(inb, 0), "outbound_usd": round(outb, 0),
                        "peak_gap_usd": round(gap, 0), "count": cnt,
                        "source_system": f"PAY-{ps.upper()}-FEED",
                        "extract_ts": f"{dt}T{hour:02d}:55:00Z",
                    }) + "\n")
    print(f"  staged {DAYS} days × 3 systems = {DAYS * 3} files at {LOCAL_STAGE}")


def upload_files() -> None:
    for sub in ("treasury", "funding", "intraday"):
        # mkdirs on dbfs volume
        cli(["databricks", "fs", "mkdirs", f"dbfs:{VOLUME}/{sub}", "--profile", PROFILE])
    uploaded = 0
    for sub in ("treasury", "funding", "intraday"):
        for f in sorted((LOCAL_STAGE / sub).glob("*")):
            target = f"dbfs:{VOLUME}/{sub}/{f.name}"
            rc, _, err = cli(["databricks", "fs", "cp", str(f), target, "--overwrite", "--profile", PROFILE])
            if rc == 0:
                uploaded += 1
            else:
                print(f"  ✗ {f.name}: {err.strip()[:150]}")
    print(f"  uploaded {uploaded} files to {VOLUME}")


# ── Stage 3 — Upload pipeline source + register Lakeflow pipeline ────────────

def upload_pipeline_source() -> None:
    # Delete any pre-existing notebook at that path (Lakeflow needs raw .py)
    cli(["databricks", "workspace", "delete",
         WORKSPACE_SRC.replace(".py", ""), "--profile", PROFILE])
    cli(["databricks", "workspace", "mkdirs",
         os.path.dirname(WORKSPACE_SRC), "--profile", PROFILE])
    rc, _, err = cli([
        "databricks", "workspace", "import", WORKSPACE_SRC,
        "--file", str(PIPELINE_SRC),
        "--format", "AUTO", "--overwrite",
        "--profile", PROFILE,
    ])
    if rc != 0:
        print(f"  ✗ upload failed: {err.strip()[:200]}")
        sys.exit(1)
    print(f"  ✓ pipeline source uploaded → {WORKSPACE_SRC}")


def find_pipeline_id() -> str | None:
    r = db_api("get", "/api/2.0/pipelines?max_results=200")
    for p in r.get("statuses", []):
        if p.get("name") == PIPELINE_NAME:
            return p.get("pipeline_id")
    return None


def create_or_update_pipeline() -> str:
    existing_id = find_pipeline_id()
    spec = {
        "name": PIPELINE_NAME,
        "catalog": CATALOG,
        "target": SCHEMA,
        "serverless": True,
        "photon": True,
        "channel": "CURRENT",
        "development": True,
        "continuous": False,
        "edition": "ADVANCED",
        "libraries": [{"file": {"path": WORKSPACE_SRC}}],
    }
    if existing_id:
        spec["id"] = existing_id
        r = db_api("put", f"/api/2.0/pipelines/{existing_id}", spec)
        print(f"  ✓ pipeline updated: {existing_id}")
        return existing_id
    r = db_api("post", "/api/2.0/pipelines", spec)
    pid = r.get("pipeline_id")
    if not pid:
        print(f"  ✗ create failed: {json.dumps(r)[:300]}")
        sys.exit(1)
    print(f"  ✓ pipeline created: {pid}")
    return pid


def trigger_run(pid: str, max_wait: int = 900) -> bool:
    payload = {"full_refresh": True}
    r = db_api("post", f"/api/2.0/pipelines/{pid}/updates", payload)
    update_id = r.get("update_id")
    if not update_id:
        print(f"  ✗ failed to start update: {json.dumps(r)[:300]}")
        return False
    print(f"  ▸ update {update_id} started · polling…")
    deadline = time.time() + max_wait
    while time.time() < deadline:
        time.sleep(15)
        u = db_api("get", f"/api/2.0/pipelines/{pid}/updates/{update_id}")
        state = u.get("update", {}).get("state")
        print(f"     state={state}")
        if state == "COMPLETED":
            return True
        if state in ("FAILED", "CANCELED"):
            return False
    return False


def main() -> None:
    print("Stage 1 — UC Volumes")
    create_volumes()
    print()

    print(f"Stage 2 — generate + upload {DAYS} × 3 source-system drops")
    stage_files()
    upload_files()
    print()

    print("Stage 3 — Lakeflow pipeline (source upload + register)")
    upload_pipeline_source()
    pid = create_or_update_pipeline()
    print()

    print("Stage 4 — full-refresh run")
    if trigger_run(pid, max_wait=900):
        print("\n✓ Liquidity Lakeflow demo infrastructure ready.")
        print(f"  Pipeline ID: {pid}")
        print(f"  Volume: {VOLUME}")
        print(f"  Source:  {WORKSPACE_SRC}")
    else:
        print("\n⚠ Pipeline run did not COMPLETE within timeout — check the pipeline UI for errors.")


if __name__ == "__main__":
    main()
