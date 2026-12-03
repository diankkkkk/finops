#!/usr/bin/env python3
"""Tear down everything setup created in finance_hub.ai_tokenomics.

Idempotent and safe to re-run: drops every view, table and the
dashboard_sections payload in the schema (IF EXISTS), with no orphans left
behind. Optionally drops the schema itself and deletes the Genie space.

Config/auth via setup/common.py (DATABRICKS_CONFIG_PROFILE /
DATABRICKS_WAREHOUSE_ID / DATABRICKS_CATALOG / DATABRICKS_SCHEMA), or via
job/CLI parameters:

    --warehouse-id=<id>   --catalog=<cat>   --schema=<sch>
    --drop-schema         also DROP SCHEMA (leave unset when the schema is
                          bundle-managed; `databricks bundle destroy` drops it)
    --genie-space-id=<id> also delete that Genie space (or set GENIE_SPACE_ID)

The Genie space is deleted ONLY when an explicit id is given — never by title —
so a teardown can never take out a shared/live space by accident.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from setup.common import sql, fq, api, catalog, schema, apply_cli_args  # noqa: E402

apply_cli_args()
FQ = fq()

_argv = sys.argv[1:]
DROP_SCHEMA = "--drop-schema" in _argv
GENIE_SPACE_ID = os.getenv("GENIE_SPACE_ID") or next(
    (a.split("=", 1)[1].strip() for a in _argv if a.startswith("--genie-space-id=")), "")


def schema_exists():
    rows = sql(
        "SELECT 1 FROM %s.information_schema.schemata WHERE schema_name = '%s'"
        % (catalog(), schema()))
    return bool(rows)


def main():
    if not schema_exists():
        print("schema %s does not exist — nothing to drop" % FQ)
    else:
        objects = sql(
            "SELECT table_name, table_type FROM %s.information_schema.tables "
            "WHERE table_schema = '%s' ORDER BY table_type, table_name"
            % (catalog(), schema()))
        # Drop views first (they may depend on tables), then base tables.
        for kind in ("VIEW", "BASE TABLE", "MANAGED", "EXTERNAL"):
            for name, ttype in objects:
                if str(ttype).upper() != kind:
                    continue
                obj = "%s.%s" % (FQ, name)
                if kind == "VIEW":
                    sql("DROP VIEW IF EXISTS %s" % obj)
                else:
                    sql("DROP TABLE IF EXISTS %s" % obj)
                print("dropped %-6s %s" % (kind.split()[0].lower(), obj))
        if DROP_SCHEMA:
            sql("DROP SCHEMA IF EXISTS %s RESTRICT" % FQ)
            print("dropped schema %s" % FQ)

    if GENIE_SPACE_ID:
        try:
            api("delete", "/api/2.0/genie/spaces/%s" % GENIE_SPACE_ID)
            print("deleted Genie space %s" % GENIE_SPACE_ID)
        except RuntimeError as e:
            print("Genie space %s already gone or not deletable: %s" % (GENIE_SPACE_ID, str(e)[:160]))

    print("DONE")


if __name__ == "__main__":
    main()
