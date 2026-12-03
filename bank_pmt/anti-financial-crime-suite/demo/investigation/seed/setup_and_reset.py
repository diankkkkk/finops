#!/usr/bin/env python3
"""Setup + reset for the Scene 4 investigation demo — so a fresh deploy is one command and re-running
between back-to-back meetings is one clean button (not hand-run SQL).

  --grants   grant the app service principal exactly what it needs (idempotent)
  --reset    restore the case to pre-investigation and clear this run's decision spans so the scene
             re-runs clean (the ONE sanctioned deletion — the case's own agent_decision spans — leaving
             the seeded world intact)
  --views    (re)create the v_agent_decisions view the Genie space + ledger panel read

Default (no flags) runs all three. Reads the app SP client id from the deployed app.

Run: python3 demo/investigation/seed/setup_and_reset.py --profile afc [--grants|--reset|--views]
"""
from __future__ import annotations
import os

import argparse
import json
import subprocess
import sys

CATALOG = os.environ.get("DEMO_CATALOG") or os.environ.get("CATALOG") or "anti_financial_crime_catalog"
SCHEMA = "investigations_demo"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
APP_NAME = "afc-demo"
CASE_ID = "CASE-2026-04417"
_PROFILE = "afc"

import sys as _sys
_af_libs = os.path.join(os.path.dirname(os.path.abspath(globals().get("__file__", "."))), "..", "..", "..", "libs")
if _af_libs not in _sys.path:
    _sys.path.insert(0, _af_libs)
from agent_framework.schema import fq as _fqn


def T(table: str) -> str:
    """Fully-qualified name of an investigations_demo table (single-mode aware)."""
    return _fqn(CATALOG, SCHEMA, table)


def FQ_SCHEMA(logical: str) -> str:
    """Physical schema reference (single mode folds every logical schema into the one schema)."""
    return _fqn(CATALOG, logical)


def FQ_VOL(logical: str, volume: str) -> str:
    """Physical volume reference (prefixed in single mode, same 3-part shape as a table)."""
    return _fqn(CATALOG, logical, volume)


_WS = None
def _ws():
    """Lazily build one WorkspaceClient. Ambient auth in a job; the --profile arg sets
    DATABRICKS_CONFIG_PROFILE for local runs (see main)."""
    global _WS
    if _WS is None:
        from databricks.sdk import WorkspaceClient
        _WS = WorkspaceClient()
    return _WS


def sql(stmt: str, *, quiet: bool = False):
    # Statement Execution API via the SDK — runs locally (profile) AND inside a job cluster
    # (ambient auth), with no databricks-CLI dependency. Fails loud on any non-SUCCEEDED state.
    from agent_framework.sql import run_query
    rows = run_query(stmt, warehouse_id=WAREHOUSE_ID, workspace_client=_ws(),
                     wait_timeout="50s", catalog=CATALOG)
    if not quiet:
        print("  ok:", " ".join(stmt.split())[:88])
    return rows


def app_sp() -> str:
    return (_ws().apps.get(name=APP_NAME).service_principal_client_id or "")


def do_grants():
    sp = app_sp()
    if not sp:
        raise SystemExit("could not resolve the app service principal")
    print(f"grants for app SP {sp}")
    stmts = [
        f"GRANT USE CATALOG ON CATALOG {CATALOG} TO `{sp}`",
        f"GRANT USE SCHEMA ON SCHEMA {FQ_SCHEMA('gold')} TO `{sp}`",
        f"GRANT READ VOLUME ON VOLUME {FQ_VOL('gold', 'artifacts')} TO `{sp}`",
        f"GRANT USE SCHEMA ON SCHEMA {FQ_SCHEMA(SCHEMA)} TO `{sp}`",
        f"GRANT SELECT ON SCHEMA {FQ_SCHEMA(SCHEMA)} TO `{sp}`",
        f"GRANT CREATE TABLE ON SCHEMA {FQ_SCHEMA(SCHEMA)} TO `{sp}`",
        f"GRANT READ VOLUME ON VOLUME {FQ_VOL(SCHEMA, 'evidence')} TO `{sp}`",
    ]
    # In a managed catalog the deploy identity may lack MANAGE, so grants are best-effort: surface the
    # ones an admin must run rather than aborting (the app SP may already carry them from provisioning).
    ungranted = []
    for s in stmts:
        try:
            sql(s)
        except SystemExit as e:
            if any(k in str(e) for k in ("PERMISSION_DENIED", "does not have MANAGE", "UNAUTHORIZED_ACCESS")):
                ungranted.append(s)
            else:
                raise
    if ungranted:
        print("  WARNING: deploy identity lacks MANAGE — these grants were NOT applied; an admin must run them:")
        for s in ungranted:
            print("    " + s)
    # Genie spaces have their OWN ACL, separate from table grants — the app SP needs CAN_RUN or the
    # in-app chatbot gets "does not have read permission for node". Idempotent.
    import os
    genie_sid = os.environ.get("INV_GENIE_SPACE_ID", "01f1a08e2e2a18f5b714194f668ab652")
    if genie_sid:
        try:
            _ws().api_client.do("PATCH", f"/api/2.0/permissions/genie/{genie_sid}",
                                body={"access_control_list": [
                                    {"service_principal_name": sp, "permission_level": "CAN_RUN"}]})
            print("  ok: Genie space CAN_RUN")
        except Exception as e:  # noqa: BLE001
            print(f"  WARN genie ACL: {str(e)[:80]}")


def do_views():
    print("views")
    sql(f'CREATE OR REPLACE VIEW {T('v_agent_decisions')} AS '
        f'SELECT CAST(attributes:["decision.session"] AS STRING) AS case_id, '
        f'CAST(attributes:["decision.actor"] AS STRING) AS actor, '
        f'CAST(attributes:["decision.outcome"] AS STRING) AS recommendation, '
        f'CAST(attributes:["decision.investigation_risk"] AS STRING) AS investigation_risk, '
        f'CAST(attributes:["decision.confidence"] AS DOUBLE) AS confidence, '
        f'CAST(attributes:["decision.routed_for_review"] AS STRING) AS routed_for_review, '
        f'CAST(attributes:["decision.review_reason"] AS STRING) AS review_reason, trace_id, '
        f'from_unixtime(start_time_unix_nano/1e9) AS decided_at '
        f'FROM {T('demo_inv_otel_spans')} WHERE name = "agent_decision"')


def do_reset():
    print(f"reset {CASE_ID} to pre-investigation")
    # restore case status (state table — mutable, single-writer = us)
    sql(f"UPDATE {T('cases')} SET case_status='open', updated_at=current_timestamp() "
        f"WHERE case_id='{CASE_ID}'")
    # clear this case's decision spans (the sanctioned deletion — the case's own agent_decision events),
    # leaving the seeded world (transactions, ownership, evidence, alert) untouched.
    n = sql(f"SELECT count(*) FROM {T('demo_inv_otel_spans')} "
            f"WHERE name='agent_decision'", quiet=True)
    before = n[0][0] if n else 0
    sql(f"DELETE FROM {T('demo_inv_otel_spans')} WHERE name='agent_decision'")
    print(f"  cleared {before} prior decision spans (seeded world left intact)")


def main():
    global _PROFILE, CATALOG, WAREHOUSE_ID, APP_NAME
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="afc")
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", default=WAREHOUSE_ID)
    ap.add_argument("--app-name", default=APP_NAME)
    ap.add_argument("--grants", action="store_true")
    ap.add_argument("--reset", action="store_true")
    ap.add_argument("--views", action="store_true")
    ap.add_argument("--schema-mode", default=os.environ.get("SCHEMA_MODE", "multi"))
    ap.add_argument("--demo-schema", default=os.environ.get("DEMO_SCHEMA", ""))
    a = ap.parse_args()
    os.environ["SCHEMA_MODE"] = a.schema_mode
    os.environ["DEMO_SCHEMA"] = a.demo_schema
    _PROFILE = a.profile
    # Local runs authenticate the SDK via the named CLI profile; a job cluster has ambient
    # auth (DATABRICKS_RUNTIME_VERSION set), where forcing a profile would break it.
    if _PROFILE and not os.environ.get("DATABRICKS_RUNTIME_VERSION"):
        os.environ["DATABRICKS_CONFIG_PROFILE"] = _PROFILE
    CATALOG = a.catalog
    WAREHOUSE_ID = a.warehouse_id
    APP_NAME = a.app_name
    any_flag = a.grants or a.reset or a.views
    if a.grants or not any_flag:
        do_grants()
    if a.views or not any_flag:
        do_views()
    if a.reset or not any_flag:
        do_reset()
    print("done.")


if __name__ == "__main__":
    main()
