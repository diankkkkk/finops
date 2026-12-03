#!/usr/bin/env python3
"""
Phase 1 / Epic D -- Lakebase OLTP serving layer (US-D1, US-D2, US-D3p1).

Registers the Lakebase Postgres instance as a UC catalog and creates synced
tables from the Gold C360 read-model. This is the serving hop the operator
console reads at OLTP latency.

The table contract here is what makes Phase 2 safe: in Phase 1 these tables are
fed from Delta; in Phase 2 CustomerLake becomes the producer via Agentic Identity
Resolution. Same schema, so the app never changes (PDR decision A4).

Usage:
    python3 scripts/05_deploy_lakebase.py
"""

import json
import sys
import time

from db import schema_fqn, tfqn
from db import CATALOG, SCHEMA_PREFIX as SP, api, ok, sql, sql_quiet, step, warn

INSTANCE = "callcentre-lakebase"
LB_CATALOG = "callcentre_lakebase"      # UC catalog backed by the LB instance
LB_DATABASE = "databricks_postgres"     # default LB database
LB_SCHEMA = "public"

# Tables the app reads. Order matters only for readability.
SYNC_TABLES = [
    ("c360_profile", "customer_id"),
    ("interaction_history", "interaction_id"),
    ("recommendation_queue", "rec_id"),
    ("nba_decision_trace", "decision_id"),
]


def instance_state():
    try:
        d = api("GET", f"/api/2.0/database/instances/{INSTANCE}")
        return d.get("state"), d.get("read_write_dns")
    except Exception as exc:
        warn(f"instance lookup failed: {str(exc)[:160]}")
        return None, None


def ensure_instance():
    step(f"Lakebase instance: {INSTANCE}")
    state, dns = instance_state()
    if state is None:
        try:
            api("POST", "/api/2.0/database/instances",
                {"name": INSTANCE, "capacity": "CU_1"})
            ok("creation requested")
        except Exception as exc:
            warn(f"create failed: {str(exc)[:200]}")
            return None, None
        state, dns = instance_state()

    for _ in range(40):
        if state == "AVAILABLE":
            ok(f"AVAILABLE at {dns}")
            return state, dns
        if state in ("FAILED", "DELETING"):
            warn(f"instance state {state}")
            return state, dns
        time.sleep(15)
        state, dns = instance_state()
        print(f"    state={state}", flush=True)

    warn("instance did not reach AVAILABLE in time")
    return state, dns


def register_catalog():
    """Expose the Lakebase instance as a Unity Catalog catalog."""
    step(f"Registering UC catalog {LB_CATALOG}")
    try:
        d = api("GET", f"/api/2.0/database/catalogs/{LB_CATALOG}")
        ok(f"already registered (instance={d.get('database_instance_name')})")
        return True
    except Exception:
        pass

    try:
        api("POST", "/api/2.0/database/catalogs", {
            "name": LB_CATALOG,
            "database_instance_name": INSTANCE,
            "database_name": LB_DATABASE,
            "create_database_if_not_exists": True,
        })
        ok("registered")
        return True
    except Exception as exc:
        warn(f"register failed: {str(exc)[:250]}")
        return False


def create_synced_tables():
    """Create Lakebase synced tables from the Gold source tables."""
    step("Creating synced tables (Delta -> Lakebase)")
    made = []
    for table, pk in SYNC_TABLES:
        source = f"{schema_fqn('gold')}.{table}"
        target = f"{LB_CATALOG}.{LB_SCHEMA}.{table}"

        try:
            api("GET", f"/api/2.0/database/synced_tables/{target}")
            ok(f"{table}: already exists")
            made.append(target)
            continue
        except Exception:
            pass

        payload = {
            "name": target,
            "spec": {
                "source_table_full_name": source,
                "primary_key_columns": [pk],
                "scheduling_policy": "SNAPSHOT",
                "create_database_objects_if_missing": True,
            },
        }
        try:
            api("POST", "/api/2.0/database/synced_tables", payload)
            ok(f"{table}: sync created (pk={pk})")
            made.append(target)
        except Exception as exc:
            warn(f"{table}: {str(exc)[:220]}")
    return made


def wait_for_sync(targets, minutes=12):
    if not targets:
        return
    step("Waiting for initial snapshot sync")
    deadline = time.time() + minutes * 60
    pending = list(targets)
    while pending and time.time() < deadline:
        still = []
        for t in pending:
            try:
                d = api("GET", f"/api/2.0/database/synced_tables/{t}")
                status = d.get("data_synchronization_status", {}) or {}
                state = (status.get("detailed_state")
                         or status.get("provisioning_status", {}).get("state")
                         or d.get("unity_catalog_provisioning_state") or "?")
                name = t.split(".")[-1]
                print(f"    {name:<22} {state}", flush=True)
                if "ONLINE" in str(state).upper() or "SUCCEEDED" in str(state).upper():
                    continue
                if "FAILED" in str(state).upper():
                    warn(f"{name}: sync FAILED")
                    continue
                still.append(t)
            except Exception as exc:
                print(f"    poll error {t.split('.')[-1]}: {str(exc)[:90]}", flush=True)
                still.append(t)
        pending = still
        if pending:
            time.sleep(20)
    if pending:
        warn(f"{len(pending)} table(s) still syncing at timeout")


def verify_reads():
    """Query the synced tables through UC to prove the serving path works."""
    step("Verifying Lakebase reads")
    for table, _ in SYNC_TABLES:
        target = f"{LB_CATALOG}.{LB_SCHEMA}.{table}"
        good, err = sql_quiet(f"SELECT COUNT(*) FROM {target}")
        if good:
            rows = sql(f"SELECT COUNT(*) FROM {target}")
            print(f"    OK  {table:<22} {rows[0][0]} rows")
        else:
            print(f"    !!  {table:<22} {str(err)[:110]}")


def main():
    print("=" * 64)
    print("DEPLOY: Lakebase serving layer")
    print("=" * 64)

    state, dns = ensure_instance()
    if state != "AVAILABLE":
        print("\nInstance not available -- stopping.")
        return 1

    if not register_catalog():
        print("\nCatalog registration failed -- stopping.")
        return 1

    targets = create_synced_tables()
    wait_for_sync(targets)
    verify_reads()

    print("\n" + "=" * 64)
    print("LAKEBASE DEPLOYMENT COMPLETE")
    print(f"  instance: {INSTANCE}  ({dns})")
    print(f"  catalog:  {LB_CATALOG}")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
