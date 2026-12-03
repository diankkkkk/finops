#!/usr/bin/env python3
"""Tear down everything setup created — safe to re-run, no orphans, no manual steps.

Removes all three things setup provisions:
  1. Unity Catalog `${TD_CATALOG}`  -> DROP CATALOG ... CASCADE (all schemas/tables/views)
  2. Lakebase instance `${LAKEBASE_INSTANCE}`  -> delete-database-instance (the db goes with it)
  3. Genie space (by GENIE_SPACE_ID, or found by title)  -> trash-space

Setup creates no jobs, pipelines or serving endpoints. The Databricks App is managed
by the bundle; remove it with `databricks bundle destroy -t <target>` (run separately
so this script never needs a bundle target).

    python setup/teardown.py --yes
    TD_CATALOG=scratch LAKEBASE_INSTANCE=td-ci python setup/teardown.py --yes

Guarded: without --yes (or TD_TEARDOWN_CONFIRM=1) it only prints what it would remove.
Each removal is independent and idempotent — a missing resource is skipped, not an error.

Env: DATABRICKS_CONFIG_PROFILE, WAREHOUSE_ID, TD_CATALOG, LAKEBASE_INSTANCE,
     GENIE_SPACE_ID (optional), GENIE_SPACE_TITLE.
"""
import json
import os
import subprocess
import sys
import time
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem-serverless-demo")
WID = os.environ.get("WAREHOUSE_ID", "19878da49c41243d")
CATALOG = os.environ.get("TD_CATALOG", "tokenized_deposits_demo")
INSTANCE = os.environ.get("LAKEBASE_INSTANCE", "cfo-treasury-tokens-db")
GENIE_ID = os.environ.get("GENIE_SPACE_ID", "")
GENIE_TITLE = os.environ.get("GENIE_SPACE_TITLE", "Atlas Tokenized Banking Intelligence")
CONFIRMED = "--yes" in sys.argv or os.environ.get("TD_TEARDOWN_CONFIRM") == "1"


def cli(*args, check=True):
    return subprocess.run(["databricks", *args, "-p", PROFILE],
                          capture_output=True, text=True, check=check)


def drop_catalog(w):
    print(f"- catalog `{CATALOG}` -> DROP CATALOG ... CASCADE")
    r = w.statement_execution.execute_statement(
        warehouse_id=WID, statement=f"DROP CATALOG IF EXISTS `{CATALOG}` CASCADE", wait_timeout="50s")
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(r.status.error.message if r.status and r.status.error else "unknown error")
    print("  catalog removed.")


def delete_lakebase():
    r = cli("database", "get-database-instance", INSTANCE, "-o", "json", check=False)
    if r.returncode != 0:
        print(f"- Lakebase instance `{INSTANCE}` not found — skipping.")
        return
    print(f"- Lakebase instance `{INSTANCE}` -> delete-database-instance")
    d = cli("database", "delete-database-instance", INSTANCE, check=False)
    if d.returncode != 0:
        print(f"  WARN: delete failed: {(d.stderr or d.stdout).strip()[:200]}")
    else:
        print("  instance deletion requested (database goes with it).")


def trash_genie():
    if GENIE_ID:
        ids = [GENIE_ID]
    else:
        # Trash every space matching the title (exact or timestamp-suffixed dup) — no orphans.
        out = cli("genie", "list-spaces", "-o", "json", check=False).stdout or "{}"
        ids = [s.get("space_id") for s in (json.loads(out).get("spaces") or [])
               if (s.get("title") or "") == GENIE_TITLE or (s.get("title") or "").startswith(GENIE_TITLE + " ")]
    if not ids:
        print(f"- Genie space (title '{GENIE_TITLE}') not found — skipping.")
        return
    for sid in ids:
        print(f"- Genie space `{sid}` -> trash-space")
        cli("genie", "trash-space", sid, check=False)
    print(f"  {len(ids)} space(s) trashed.")


def main():
    targets = (f"  catalog       : {CATALOG}\n"
               f"  Lakebase inst : {INSTANCE}\n"
               f"  Genie space   : {GENIE_ID or ('title=' + GENIE_TITLE)}")
    if not CONFIRMED:
        print("[dry run] Would remove:\n" + targets)
        print("Re-run with --yes (or TD_TEARDOWN_CONFIRM=1) to actually remove them.")
        print("App (separate): databricks bundle destroy -t <target>")
        return
    print("Removing:\n" + targets + "\n")
    w = WorkspaceClient(profile=PROFILE)
    drop_catalog(w)
    delete_lakebase()
    trash_genie()
    print("\nDone (idempotent — safe to re-run).")
    print("App (separate): databricks bundle destroy -t <target>")


if __name__ == "__main__":
    main()
