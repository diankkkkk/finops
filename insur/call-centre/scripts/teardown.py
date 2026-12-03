#!/usr/bin/env python3
"""
Teardown — remove everything the setup created, idempotently.

Pairs with scripts/setup.py. Every drop/delete tolerates a missing resource, so
this is safe to re-run and the cycle `setup -> teardown -> setup` ends in a clean,
working state with no orphans.

Removes:
  - Unity Catalog schemas <prefix>bronze/silver/gold/rag (CASCADE — drops all
    tables, views, and the call_audio Volume within them)
  - Vector Search indexes + endpoint
  - the Lakeview dashboard (if DB_DASH_ID is set)
  - the Genie space (if DB_GENIE_ID is set)
  - the optional Lakebase schema (if LAKEBASE_HOST is set)

The Databricks App itself is a bundle-managed resource — remove it with
`databricks bundle destroy`.

Usage:
    python3 scripts/teardown.py
"""

import json
import os
import subprocess
import sys

from db import (CATALOG, SCHEMA_PREFIX as SP, SINGLE_SCHEMA, MEDALLION_LAYERS,
                api, cli, ok, require, schema_fqn, sql, sql_quiet, step, tfqn, warn)

VS_ENDPOINT = os.environ.get("VS_ENDPOINT", "callcentre-vs")
DOC_INDEX = tfqn('rag', 'policy_documents_index')
PROD_INDEX = tfqn('rag', 'product_catalog_index')
DASH_ID = os.environ.get("DB_DASH_ID", "")
GENIE_ID = os.environ.get("DB_GENIE_ID", "")
LAKEBASE_HOST = os.environ.get("LAKEBASE_HOST", "")
LAKEBASE_DB = os.environ.get("LAKEBASE_DB", "databricks_postgres")
LAKEBASE_SCHEMA = os.environ.get("LAKEBASE_SCHEMA", "callcentre")
DB_USER = os.environ.get("DB_USER", "")


def _delete(path, label):
    """DELETE a REST resource, tolerating 'not found'."""
    try:
        api("DELETE", path)
        ok(f"deleted {label}")
    except Exception as exc:
        msg = str(exc).lower()
        absent = any(s in msg for s in (
            "does not exist", "not found", "resource_does_not_exist",
            "no such", "404", "doesn't exist", "cannot be found"))
        if absent:
            ok(f"{label} already absent")
        else:
            warn(f"{label}: {str(exc).splitlines()[-1][:140]}")


def delete_vector_search():
    step("Deleting Vector Search indexes + endpoint")
    for idx in (DOC_INDEX, PROD_INDEX):
        _delete(f"/api/2.0/vector-search/indexes/{idx}", f"index {idx}")
    _delete(f"/api/2.0/vector-search/endpoints/{VS_ENDPOINT}", f"endpoint {VS_ENDPOINT}")


def delete_dashboard():
    if not DASH_ID:
        return
    step("Deleting Lakeview dashboard")
    # Trash (soft-delete) is the supported DELETE for Lakeview dashboards.
    _delete(f"/api/2.0/lakeview/dashboards/{DASH_ID}", f"dashboard {DASH_ID}")


def delete_genie():
    if not GENIE_ID:
        warn("DB_GENIE_ID not set — skipping Genie space (set it to tear the space down)")
        return
    step("Deleting Genie space")
    for path in (f"/api/2.0/genie/spaces/{GENIE_ID}", f"/api/2.0/data-rooms/{GENIE_ID}"):
        try:
            api("DELETE", path)
            ok(f"deleted genie space {GENIE_ID}")
            return
        except Exception:
            continue
    warn("genie space not deleted (check id / API availability)")


def drop_objects():
    if SINGLE_SCHEMA:
        # Single-schema mode: the schema is usually gateway-provisioned, so remove
        # the demo's OBJECTS (layer-prefixed tables/views + the audio Volume) and
        # leave the schema itself intact.
        step(f"Dropping demo objects in {schema_fqn('gold')}")
        cat, sch = CATALOG, SINGLE_SCHEMA
        prefixes = tuple(f"{layer}_" for layer in MEDALLION_LAYERS)
        like = " OR ".join(f"table_name LIKE '{p}%'" for p in prefixes)
        rows = sql(f"""SELECT table_name, table_type
                       FROM {cat}.information_schema.tables
                       WHERE table_schema = '{sch}' AND ({like})""")
        for name, ttype in rows:
            kind = "VIEW" if str(ttype).upper().endswith("VIEW") else "TABLE"
            okf, err = sql_quiet(f"DROP {kind} IF EXISTS {cat}.{sch}.{name}")
            ok(f"{kind.lower()} {name}") if okf else warn(f"{name}: {err.splitlines()[0][:100]}")
        okf, _ = sql_quiet(f"DROP VOLUME IF EXISTS {cat}.{sch}.rag_call_audio")
        if okf:
            ok("volume rag_call_audio")
        return
    step("Dropping Unity Catalog schemas (CASCADE)")
    # Multi-schema mode: CASCADE removes every table, view, and the Volume.
    for s in MEDALLION_LAYERS:
        okf, err = sql_quiet(f"DROP SCHEMA IF EXISTS {CATALOG}.{SP}{s} CASCADE")
        if okf:
            ok(f"{CATALOG}.{SP}{s}")
        else:
            warn(f"{SP}{s}: {err.splitlines()[0][:120]}")


def drop_lakebase():
    if not LAKEBASE_HOST:
        return
    step("Dropping Lakebase schema (optional serving layer)")
    try:
        token = json.loads(cli(["auth", "token"], timeout=60))["access_token"]
        conn = (f"host={LAKEBASE_HOST} port=5432 dbname={LAKEBASE_DB} "
                f"user={DB_USER} sslmode=require")
        env = dict(os.environ, PGPASSWORD=token)
        proc = subprocess.run(
            ["psql", conn, "-q", "-c", f"DROP SCHEMA IF EXISTS {LAKEBASE_SCHEMA} CASCADE"],
            capture_output=True, text=True, env=env, timeout=120)
        if proc.returncode == 0:
            ok(f"lakebase schema {LAKEBASE_SCHEMA}")
        else:
            warn(f"lakebase: {proc.stderr.strip()[:140]}")
    except Exception as exc:
        warn(f"lakebase teardown skipped: {str(exc)[:140]}")


def main():
    require("CATALOG")
    print("=" * 64)
    print(f"TEARDOWN: {CATALOG} · schemas {SP}bronze/silver/gold/rag")
    print("=" * 64)
    delete_vector_search()
    delete_dashboard()
    delete_genie()
    drop_lakebase()
    drop_objects()
    print("\n" + "=" * 64)
    print("TEARDOWN COMPLETE — re-run `python3 scripts/setup.py` to rebuild.")
    print("App resource: `databricks bundle destroy` removes it.")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
