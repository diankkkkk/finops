"""
Provision the Helix research Vector Search index in a flat-schema deployment,
and grant the app service principal access. Reproducible replacement for the
manual VS steps in docs/bundle/fresh-workspace.md (step 4).

Creates (idempotent):
  1. A VS endpoint (default `helix_endpoint`, STANDARD) — reused if it exists.
  2. Change Data Feed on the source table (required for DELTA_SYNC).
  3. A DELTA_SYNC index `<catalog>.<schema>.analyst_reports_idx` over
     analyst_reports, managed embeddings (databricks-gte-large-en on `body`),
     primary key report_id.
  4. CAN_USE on the endpoint for the app SP.

The app queries this index by name (src/app/api/vector-search/query/route.ts),
qualified from DATABRICKS_DEFAULT_CATALOG/SCHEMA — so a fresh deployment just
needs those env vars set.

Usage:
    python bundle/seed/vector_search.py \
        --profile <profile> --warehouse <warehouse-id> \
        --endpoint helix_endpoint \
        --app-sp <app-sp-client-id>

    # after search_corpus.py: block until both indexes have finished their first sync
    python bundle/seed/vector_search.py --profile <profile> --warehouse <warehouse-id> \
        --app-sp <app-sp-client-id> --wait-ready

Env: HELIX_SEED_CATALOG, HELIX_SEED_SCHEMA (required; scripts/setup.sh sets them).
"""
from __future__ import annotations

import argparse
import os
import sys
import time

from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

EMBED_MODEL = "databricks-gte-large-en"
# A brand-new STANDARD endpoint can take 15+ min to come ONLINE; first index syncs a few more.
ENDPOINT_TIMEOUT_S = 30 * 60
INDEX_TIMEOUT_S = 30 * 60
INDEXES = ("analyst_reports_idx", "search_corpus_idx")


def wait_indexes_ready(w: WorkspaceClient, catalog: str, schema: str) -> int:
    """Block until every Helix index reports ready, so later steps (data refresh re-sync,
    smoke) don't run against an index that's still provisioning."""
    pending = [f"{catalog}.{schema}.{n}" for n in INDEXES]
    deadline = time.time() + INDEX_TIMEOUT_S
    while pending and time.time() < deadline:
        for name in list(pending):
            st = w.api_client.do("GET", f"/api/2.0/vector-search/indexes/{name}").get("status", {})
            if st.get("ready"):
                print(f"[vs] index {name}: ready ({st.get('indexed_row_count')} rows)")
                pending.remove(name)
        if pending:
            print(f"[vs] waiting for {len(pending)} index(es) to finish first sync...")
            time.sleep(30)
    if pending:
        print(f"[vs] ✗ not ready after {INDEX_TIMEOUT_S // 60} min: {', '.join(pending)}. "
              "Check the index in Catalog Explorer, then re-run scripts/setup.sh.")
        return 1
    return 0


def run_sql(w: WorkspaceClient, warehouse: str, sql: str) -> None:
    r = w.statement_execution.execute_statement(warehouse_id=warehouse, statement=sql, wait_timeout="40s")
    s = r.status.state
    while s in (StatementState.RUNNING, StatementState.PENDING):
        r = w.statement_execution.get_statement(r.statement_id)
        s = r.status.state
    if s != StatementState.SUCCEEDED:
        raise RuntimeError(r.status.error.message if r.status and r.status.error else f"SQL {s}")


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile", required=True)
    p.add_argument("--warehouse", required=True)
    p.add_argument("--endpoint", default="helix_endpoint")
    p.add_argument("--app-sp", required=True, help="App service principal client id")
    p.add_argument("--wait-ready", action="store_true",
                   help="Only wait for both Helix indexes to finish syncing, then exit")
    args = p.parse_args()

    catalog = os.environ["HELIX_SEED_CATALOG"]
    schema = os.environ["HELIX_SEED_SCHEMA"]
    if args.wait_ready:
        return wait_indexes_ready(WorkspaceClient(profile=args.profile), catalog, schema)
    source = f"{catalog}.{schema}.analyst_reports"
    index = f"{catalog}.{schema}.analyst_reports_idx"
    w = WorkspaceClient(profile=args.profile)
    print(f"[vs] endpoint={args.endpoint} index={index}")

    # 1. Endpoint (idempotent).
    try:
        w.api_client.do("POST", "/api/2.0/vector-search/endpoints",
                        body={"name": args.endpoint, "endpoint_type": "STANDARD"})
        print(f"[vs] endpoint {args.endpoint}: created (provisioning)")
    except Exception as e:
        print(f"[vs] endpoint {args.endpoint}: exists or {str(e)[:80]}")
    # wait until ONLINE (indexes created before this sit "pending endpoint provisioning")
    deadline, state = time.time() + ENDPOINT_TIMEOUT_S, None
    while time.time() < deadline:
        ep = w.api_client.do("GET", f"/api/2.0/vector-search/endpoints/{args.endpoint}")
        state = (ep.get("endpoint_status") or {}).get("state")
        if state == "ONLINE":
            break
        print(f"[vs] endpoint {args.endpoint}: {state}, waiting...")
        time.sleep(60)
    if state != "ONLINE":
        print(f"[vs] ✗ endpoint {args.endpoint} not ONLINE after {ENDPOINT_TIMEOUT_S // 60} min "
              f"(state {state}). Re-run scripts/setup.sh once it is.")
        return 1

    # 2. CDF on source.
    run_sql(w, args.warehouse, f"ALTER TABLE {source} SET TBLPROPERTIES (delta.enableChangeDataFeed = true)")
    print(f"[vs] CDF enabled on {source}")

    # 3. Index (idempotent — ResourceConflict if it exists).
    try:
        w.api_client.do("POST", "/api/2.0/vector-search/indexes", body={
            "name": index,
            "endpoint_name": args.endpoint,
            "primary_key": "report_id",
            "index_type": "DELTA_SYNC",
            "delta_sync_index_spec": {
                "source_table": source,
                "pipeline_type": "TRIGGERED",
                "embedding_source_columns": [{"name": "body", "embedding_model_endpoint_name": EMBED_MODEL}],
            },
        })
        print(f"[vs] index {index}: created (syncing)")
    except Exception as e:
        print(f"[vs] index {index}: exists or {str(e)[:80]}")

    # 4. Grant the app SP CAN_USE on the endpoint.
    ep = w.api_client.do("GET", f"/api/2.0/vector-search/endpoints/{args.endpoint}")
    eid = ep.get("id")
    if eid and args.app_sp:
        w.api_client.do("PATCH", f"/api/2.0/permissions/vector-search-endpoints/{eid}",
                        body={"access_control_list": [
                            {"service_principal_name": args.app_sp, "permission_level": "CAN_USE"}]})
        print(f"[vs] granted CAN_USE on endpoint to SP {args.app_sp}")

    # report sync status
    idx = w.api_client.do("GET", f"/api/2.0/vector-search/indexes/{index}")
    st = idx.get("status", {})
    print(f"[vs] index ready={st.get('ready')} rows={st.get('indexed_row_count')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
