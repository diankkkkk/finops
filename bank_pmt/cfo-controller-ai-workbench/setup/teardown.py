#!/usr/bin/env python3
"""
Idempotent teardown — removes everything setup/deploy_all.py created.

Mirror image of setup: it deletes, in dependency-safe order, exactly the objects
the setup path provisions and nothing it didn't. Safe to re-run — every step
probes for existence first and treats an already-absent object as success, so
`teardown` on a half-built or already-torn-down workspace is a no-op.

What it removes (each can be skipped):
  1. the Databricks App + its deployed workspace source folder
  2. the Vector Search index, then its endpoint
  3. the Lakebase (Postgres) instance
  4. the Unity Catalog schema + all its tables (DROP SCHEMA ... CASCADE)

What it deliberately does NOT touch (setup never creates these):
  - the Unity Catalog **catalog** (a prerequisite that must pre-exist)
  - the shared **Foundation Model** serving endpoints

By default this is a DRY RUN: it prints what it would delete and exits. Pass
`--yes` to actually delete. Auth is a CLI profile (or ambient DATABRICKS_* env).

Example:
    python setup/teardown.py \
        --profile   fe-vm-serverless-stable-7wiqr3 \
        --warehouse baaa70b3a1760612 \
        --catalog   serverless_stable_7wiqr3_catalog \
        --schema    rwa \
        --lakebase  rwa-recon-lakebase \
        --app       cfo-agent-controller-dev \
        --yes
"""
import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

import setup as S  # reuse the validated DB helper (sql, _api_get, _api)

HERE = Path(__file__).parent


def cli(cmd):
    """Run a CLI command, return (returncode, stdout, stderr) without raising."""
    p = subprocess.run(cmd, capture_output=True, text=True)
    return p.returncode, (p.stdout or ""), (p.stderr or "")


def cli_json(cmd):
    _, out, _ = cli(cmd)
    try:
        return json.loads(out or "{}")
    except json.JSONDecodeError:
        return {}


def pflag(profile):
    return ["-p", profile] if profile else []


# ------------------------------- steps -------------------------------

def drop_app(a, do_it):
    """Delete the app and its deployed workspace source folder."""
    got = cli_json(["databricks", "apps", "get", a.app, *pflag(a.profile)])
    if got.get("name") != a.app:
        print(f"    app '{a.app}': not present — skip")
    elif not do_it:
        print(f"    app '{a.app}': WOULD delete")
    else:
        rc, _, err = cli(["databricks", "apps", "delete", a.app, *pflag(a.profile)])
        print(f"    app '{a.app}': deleted" if rc == 0 else f"    app '{a.app}': delete returned: {err.strip()[:160]}")

    # Deployed source folder (created by deploy_all.py's sync).
    email = a.email or cli_json(["databricks", "current-user", "me", *pflag(a.profile)]).get("userName")
    wspath = a.source_path or (f"/Workspace/Users/{email}/{a.app}" if email else None)
    if wspath:
        exists = cli_json(["databricks", "workspace", "get-status", wspath, *pflag(a.profile)]).get("path")
        if not exists:
            print(f"    workspace source '{wspath}': not present — skip")
        elif not do_it:
            print(f"    workspace source '{wspath}': WOULD delete")
        else:
            cli(["databricks", "workspace", "delete", wspath, "--recursive", *pflag(a.profile)])
            print(f"    workspace source '{wspath}': deleted")


def drop_vector_search(db, a, do_it):
    index = f"{a.catalog}.{a.schema}.resolved_break_kb_idx"
    idx = db._api_get(f"/api/2.0/vector-search/indexes/{index}")
    if idx.get("name") != index:
        print(f"    VS index '{index}': not present — skip")
    elif not do_it:
        print(f"    VS index '{index}': WOULD delete")
    else:
        db._api("delete", f"/api/2.0/vector-search/indexes/{index}", {})
        print(f"    VS index '{index}': deleted")

    ep = db._api_get(f"/api/2.0/vector-search/endpoints/{a.vs_endpoint}")
    if ep.get("name") != a.vs_endpoint:
        print(f"    VS endpoint '{a.vs_endpoint}': not present — skip")
    elif not do_it:
        print(f"    VS endpoint '{a.vs_endpoint}': WOULD delete")
    else:
        # Let the index delete settle before removing the endpoint under it.
        for _ in range(12):
            if db._api_get(f"/api/2.0/vector-search/indexes/{index}").get("name") != index:
                break
            time.sleep(5)
        db._api("delete", f"/api/2.0/vector-search/endpoints/{a.vs_endpoint}", {})
        print(f"    VS endpoint '{a.vs_endpoint}': deleted")


def drop_lakebase(db, a, do_it):
    inst = db._api_get(f"/api/2.0/database/instances/{a.lakebase}")
    if inst.get("name") != a.lakebase:
        print(f"    Lakebase '{a.lakebase}': not present — skip")
    elif not do_it:
        print(f"    Lakebase '{a.lakebase}': WOULD delete")
    else:
        # purge=true removes it outright rather than soft-deleting.
        db._api("delete", f"/api/2.0/database/instances/{a.lakebase}?purge=true", {})
        print(f"    Lakebase '{a.lakebase}': deleted")


def drop_schema(db, a, do_it):
    fq = f"{a.catalog}.{a.schema}"
    exists = db.scalar(
        f"SELECT count(*) FROM information_schema.schemata "
        f"WHERE catalog_name = '{a.catalog}' AND schema_name = '{a.schema}'"
    )
    if not exists or int(exists) == 0:
        print(f"    UC schema '{fq}': not present — skip")
    elif not do_it:
        print(f"    UC schema '{fq}': WOULD DROP (CASCADE — all tables)")
    else:
        db.sql(f"DROP SCHEMA IF EXISTS {fq} CASCADE")
        print(f"    UC schema '{fq}': dropped (CASCADE)")


# ------------------------------- main -------------------------------

def main() -> int:
    ap = argparse.ArgumentParser(description="Tear down everything setup created (idempotent).")
    ap.add_argument("--profile", help="Databricks CLI profile (else ambient DATABRICKS_* env)")
    ap.add_argument("--warehouse", required=True, help="SQL warehouse id (to drop the UC schema)")
    ap.add_argument("--catalog", required=True)
    ap.add_argument("--schema", required=True)
    ap.add_argument("--app", help="Databricks App name to delete")
    ap.add_argument("--lakebase", default="rwa-recon-lakebase")
    ap.add_argument("--vs-endpoint", default="rwa-recon-vs")
    ap.add_argument("--email", help="Workspace user for the deployed source path (default: current user)")
    ap.add_argument("--source-path", help="Override the workspace source path to delete")
    ap.add_argument("--keep-app", action="store_true")
    ap.add_argument("--keep-vector-search", action="store_true")
    ap.add_argument("--keep-lakebase", action="store_true")
    ap.add_argument("--keep-schema", action="store_true")
    ap.add_argument("--yes", action="store_true", help="Actually delete (default is a dry run)")
    a = ap.parse_args()

    db = S.DB(a.profile, a.warehouse)
    do_it = a.yes
    mode = "DELETING" if do_it else "DRY RUN (pass --yes to delete)"
    print(f"Teardown of {a.catalog}.{a.schema} (profile {a.profile or 'ambient'}) — {mode}\n")

    # Reverse of setup: app → Vector Search → Lakebase → UC schema.
    if a.app and not a.keep_app:
        print("=== 1/4  App ===")
        drop_app(a, do_it)
    else:
        print("=== 1/4  App === (skipped)")

    if not a.keep_vector_search:
        print("\n=== 2/4  Vector Search ===")
        drop_vector_search(db, a, do_it)
    else:
        print("\n=== 2/4  Vector Search === (skipped)")

    if not a.keep_lakebase:
        print("\n=== 3/4  Lakebase ===")
        drop_lakebase(db, a, do_it)
    else:
        print("\n=== 3/4  Lakebase === (skipped)")

    if not a.keep_schema:
        print("\n=== 4/4  Unity Catalog schema ===")
        drop_schema(db, a, do_it)
    else:
        print("\n=== 4/4  Unity Catalog schema === (skipped)")

    print("\n=====================================================")
    if do_it:
        print("Teardown complete. Re-run setup/deploy_all.py to rebuild from zero.")
    else:
        print("Dry run only — nothing deleted. Re-run with --yes to delete the items above.")
    print("Note: the catalog and shared model endpoints are intentionally left in place.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
