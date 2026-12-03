"""setup_op_risk_ai.py — Reproducible setup for the Op Risk AI Triage demo.

Provisions the Vector Search infrastructure needed by the
`/api/op-risk/classify-incident` endpoint and the AI Incident Triage
panel on /op-risk:

  1. Enables Change Data Feed on `op_loss_events` (required for DELTA_SYNC)
  2. Creates the Vector Search endpoint `grc-vs-endpoint` (STANDARD)
  3. Creates the DELTA_SYNC index `op_loss_events_idx`, embedding
     `description` via `databricks-gte-large-en`
  4. Polls until the index is ONLINE

The notebook itself (`notebooks/op_risk_ai_classification.sql`) is
uploaded separately by `upload_notebooks.py`.

Idempotent: all create calls are upsert-style; safe to re-run.

Usage:
  python setup_op_risk_ai.py
"""
from __future__ import annotations
import json
import subprocess
import sys
import time

PROFILE       = "fevm-suresh"
WAREHOUSE     = "cf2f0bfeff1b2c61"
CATALOG       = "serverless_stable_suresh_catalog.global_risk_cockpit"
ENDPOINT_NAME = "grc-vs-endpoint"
INDEX_NAME    = f"{CATALOG}.op_loss_events_idx"
SOURCE_TABLE  = f"{CATALOG}.op_loss_events"
EMBED_MODEL   = "databricks-gte-large-en"


def db_api(method: str, path: str, payload: dict | None = None) -> dict:
    args = ["databricks", "api", method, path, "--profile", PROFILE]
    if payload is not None:
        args.extend(["--json", json.dumps(payload)])
    r = subprocess.run(args, capture_output=True, text=True, timeout=180)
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
    print(f"  {label}: {state}" + (f" — {err[:200]}" if err else ""))


def enable_cdf() -> None:
    run_sql(
        f"ALTER TABLE {SOURCE_TABLE} SET TBLPROPERTIES (delta.enableChangeDataFeed = true)",
        "enable CDF on op_loss_events",
    )


def create_endpoint() -> None:
    print(f"Creating Vector Search endpoint '{ENDPOINT_NAME}' (idempotent)…")
    payload = {"name": ENDPOINT_NAME, "endpoint_type": "STANDARD"}
    r = db_api("post", "/api/2.0/vector-search/endpoints", payload)
    state = r.get("endpoint_status", {}).get("state") or r.get("state") or r.get("_raw") or "?"
    if "already exists" in json.dumps(r).lower() or state in ("ONLINE", "PROVISIONING"):
        print(f"  ✓ endpoint state: {state}")
    else:
        print(f"  endpoint API: {json.dumps(r)[:200]}")


def wait_endpoint_online(max_wait: int = 600) -> bool:
    print("Waiting for endpoint to reach ONLINE…")
    deadline = time.time() + max_wait
    while time.time() < deadline:
        r = db_api("get", f"/api/2.0/vector-search/endpoints/{ENDPOINT_NAME}")
        state = r.get("endpoint_status", {}).get("state") or r.get("state")
        print(f"  state={state}")
        if state == "ONLINE":
            return True
        time.sleep(15)
    return False


def create_index() -> None:
    print(f"Creating Vector Search index '{INDEX_NAME}' (idempotent)…")
    payload = {
        "name": INDEX_NAME,
        "endpoint_name": ENDPOINT_NAME,
        "primary_key": "event_id",
        "index_type": "DELTA_SYNC",
        "delta_sync_index_spec": {
            "source_table": SOURCE_TABLE,
            "embedding_source_columns": [
                {"name": "description", "embedding_model_endpoint_name": EMBED_MODEL}
            ],
            "pipeline_type": "TRIGGERED",
            "columns_to_sync": [
                "event_id", "event_date", "business_line", "basel_event_type",
                "description", "severity", "net_loss_usd", "root_cause",
            ],
        },
    }
    r = db_api("post", "/api/2.0/vector-search/indexes", payload)
    if "already exists" in json.dumps(r).lower():
        print("  ✓ index already exists")
    elif r.get("name"):
        print(f"  ✓ index created (pipeline {r.get('delta_sync_index_spec', {}).get('pipeline_id')})")
    else:
        print(f"  index API: {json.dumps(r)[:300]}")


def wait_index_online(max_wait: int = 600) -> bool:
    print("Waiting for index to reach ONLINE…")
    deadline = time.time() + max_wait
    while time.time() < deadline:
        r = db_api("get", f"/api/2.0/vector-search/indexes/{INDEX_NAME}")
        state = r.get("status", {}).get("detailed_state") or r.get("status", {}).get("ready")
        msg = r.get("message", "")
        print(f"  state={state} · {msg[:80]}")
        if state == "ONLINE" or state == "ONLINE_NO_PENDING_UPDATE":
            return True
        time.sleep(15)
    return False


def main() -> None:
    print("Stage 1 — CDF on op_loss_events")
    enable_cdf()
    print()

    print("Stage 2 — Vector Search endpoint")
    create_endpoint()
    if not wait_endpoint_online(max_wait=600):
        print("  ⚠ endpoint did not reach ONLINE within 10 min — re-run to retry")
        sys.exit(1)
    print()

    print("Stage 3 — Vector Search index")
    create_index()
    if wait_index_online(max_wait=600):
        print("\n✓ Op Risk AI Triage infrastructure ready.")
        print(f"  Endpoint: {ENDPOINT_NAME}")
        print(f"  Index:    {INDEX_NAME}")
        print(f"  Embed:    {EMBED_MODEL}")
    else:
        print("\n⚠ Index still syncing. The endpoint may still be queryable — check Catalog Explorer.")


if __name__ == "__main__":
    main()
