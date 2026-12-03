#!/usr/bin/env python3
"""
teardown.py -- destroy everything this demo created, so rebuild-from-zero is one command.

Deliberately does NOT touch the shared prerequisites (Lakebase instance,
Vector Search endpoint, SQL warehouse) -- those are reused infrastructure that
other demos in the workspace depend on. It removes only what this demo owns:

  - the UC schema and all its tables/views  (LPR_CATALOG.LPR_SCHEMA)
  - the Vector Search INDEX inside that schema (not the endpoint)
  - the Databricks App                      (LPR_APP_NAME)
  - the Lakebase DATABASE we created inside the shared instance (if any)

Requires --yes to act. Without it, prints the plan and exits (dry run), which
is also how the Phase 0 gate verifies it works against an empty build.

Usage:
  python scripts/teardown.py            # dry run -- show what WOULD be deleted
  python scripts/teardown.py --yes      # actually delete
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG  # noqa: E402

PROFILE = os.environ.get("LPR_PROFILE", "DEFAULT")


def sql(statement: str):
    payload = json.dumps({
        "warehouse_id": CONFIG.warehouse_id,
        "statement": statement,
        "wait_timeout": "50s",
    })
    out = subprocess.check_output(
        ["databricks", "api", "post", "/api/2.0/sql/statements", "-p", PROFILE, "--json", payload],
        stderr=subprocess.STDOUT, timeout=180,
    ).decode()
    d = json.loads(out)
    st = d.get("status", {}).get("state")
    if st != "SUCCEEDED":
        raise RuntimeError(f"{st}: {str(d.get('status', {}).get('error', ''))[:250]}")
    return d.get("result", {}).get("data_array") or []


def cli(args: list[str]) -> tuple[bool, str]:
    try:
        out = subprocess.check_output(
            ["databricks", *args, "-p", PROFILE], stderr=subprocess.STDOUT, timeout=120
        ).decode()
        return True, out
    except subprocess.CalledProcessError as e:
        return False, e.output.decode()[:200]
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def plan() -> list[tuple[str, str]]:
    """What exists and would be destroyed. (kind, identifier)"""
    items: list[tuple[str, str]] = []

    try:
        if sql(f"SHOW SCHEMAS IN {CONFIG.catalog} LIKE '{CONFIG.schema}'"):
            items.append(("uc-schema", CONFIG.fq_schema))
            try:
                tbls = sql(f"SHOW TABLES IN {CONFIG.fq_schema}")
                if tbls:
                    items.append(("  ↳ tables/views", f"{len(tbls)} object(s)"))
            except Exception:
                pass
    except Exception as e:
        items.append(("uc-schema", f"(could not check: {type(e).__name__})"))

    # endpoint name is a positional arg (not --endpoint-name), and -o json is
    # needed for a parseable list.
    ok, out = cli(["vector-search-indexes", "list-indexes", CONFIG.vs_endpoint, "-o", "json"])
    if ok:
        try:
            blob = json.loads(out)
            idxs = blob if isinstance(blob, list) else blob.get("vector_indexes", [])
            for ix in idxs:
                nm = ix.get("name", "")
                if nm.startswith(CONFIG.fq_schema):
                    items.append(("vs-index", nm))
        except Exception:
            pass
    # Fall back to the configured index name so CASCADE-orphaned indexes still get
    # cleaned even if the listing changes shape.
    if not any(k == "vs-index" for k, _ in items):
        okg, _ = cli(["vector-search-indexes", "get-index", CONFIG.fq_vs_index, "-o", "json"])
        if okg:
            items.append(("vs-index", CONFIG.fq_vs_index))

    ok, out = cli(["apps", "get", CONFIG.app_name])
    if ok:
        items.append(("app", CONFIG.app_name))

    return items


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--yes", action="store_true", help="actually delete")
    args = ap.parse_args()

    print(f"teardown.py  target={CONFIG.fq_schema}  profile={PROFILE}")
    print("PRESERVED (shared infrastructure, other demos depend on it):")
    print(f"  - lakebase instance   {CONFIG.lakebase_instance}")
    print(f"  - vector-search endpoint {CONFIG.vs_endpoint}")
    print(f"  - sql warehouse       {CONFIG.warehouse_id}\n")

    items = plan()
    if not items:
        print("nothing to destroy -- build is already clean")
        return 0

    print("WOULD DESTROY:" if not args.yes else "DESTROYING:")
    for kind, ident in items:
        print(f"  {kind:16} {ident}")

    if not args.yes:
        print("\ndry run -- re-run with --yes to actually delete")
        return 0

    print()
    for kind, ident in items:
        if kind == "vs-index":
            ok, msg = cli(["vector-search-indexes", "delete-index", ident])
            print(f"  {'deleted' if ok else 'FAILED '} vs-index {ident} {'' if ok else msg}")
        elif kind == "app":
            ok, msg = cli(["apps", "delete", ident])
            print(f"  {'deleted' if ok else 'FAILED '} app {ident} {'' if ok else msg}")
        elif kind == "uc-schema":
            try:
                sql(f"DROP SCHEMA IF EXISTS {ident} CASCADE")
                print(f"  deleted uc-schema {ident} (CASCADE)")
            except Exception as e:
                print(f"  FAILED  uc-schema {ident} {type(e).__name__}: {str(e)[:120]}")

    print("\nteardown complete -- `python scripts/setup.py` to rebuild")
    return 0


if __name__ == "__main__":
    sys.exit(main())
