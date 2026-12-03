# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["databricks-sdk", "psycopg[binary]", "pandas", "numpy"]
# ///
"""Read-only diagnostic (parent 10/21): EXPLAIN (ANALYZE, BUFFERS) of feature_provider.LOOKUP_SQL
against the Lakebase online store, plus pg_indexes on the card and account feature tables.

Runs inside a READ ONLY transaction as the current user. Changes no table, index or setting
outside this session. Prints the custom plan for one request key pair, the generic plan
(what a psycopg server-side prepared statement can switch to after 5 executions), and
warm EXPLAIN ANALYZE timings over 20 repeats.

uv run scripts/lookup_explain.py --profile fraud-demo
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import psycopg
from databricks.sdk import WorkspaceClient

from src.serving.feature_provider import LOOKUP_SQL

ENDPOINT = "projects/fraud-demo-online/branches/production/endpoints/primary"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="fraud-demo")
    a = ap.parse_args()
    ws = WorkspaceClient(profile=a.profile)
    host = ws.postgres.get_endpoint(name=ENDPOINT).status.hosts.host
    token = ws.postgres.generate_database_credential(endpoint=ENDPOINT).token
    out = {}
    with psycopg.connect(host=host, dbname="fraud_online", user=ws.current_user.me().user_name, password=token,
                         sslmode="require", autocommit=False) as conn:
        cur = conn.cursor()
        cur.execute("SET TRANSACTION READ ONLY")
        cur.execute("SELECT pan_record_id FROM features.card_features ORDER BY pan_record_id OFFSET 1000 LIMIT 1")
        pan = cur.fetchone()[0]
        cur.execute("SELECT cardholder_account_id FROM features.vendor_signals ORDER BY cardholder_account_id "
                    "OFFSET 1000 LIMIT 1")
        acct = cur.fetchone()[0]
        out["keys"] = {"pan_record_id": pan, "cardholder_account_id": acct}
        cur.execute("SELECT schemaname, tablename, indexname, indexdef FROM pg_indexes "
                    "WHERE schemaname IN ('features', 'routing') ORDER BY 1, 2, 3")
        out["pg_indexes"] = [dict(zip(["schema", "table", "index", "def"], r)) for r in cur.fetchall()]
        cur.execute("SELECT relname, n_live_tup, seq_scan, idx_scan, pg_size_pretty(pg_total_relation_size(relid)) "
                    "FROM pg_stat_user_tables WHERE schemaname IN ('features', 'routing') ORDER BY 1")
        out["table_stats"] = [dict(zip(["table", "n_live_tup", "seq_scan", "idx_scan", "total_size"], r))
                              for r in cur.fetchall()]
        explain = "EXPLAIN (ANALYZE, BUFFERS, VERBOSE, SETTINGS) " + LOOKUP_SQL
        cur.execute(explain, ([pan], [acct]))
        out["custom_plan"] = [r[0] for r in cur.fetchall()]
        times = []
        for _ in range(20):
            cur.execute("EXPLAIN (ANALYZE, FORMAT JSON) " + LOOKUP_SQL, ([pan], [acct]))
            p = cur.fetchone()[0][0]
            times.append({"planning_ms": p["Planning Time"], "execution_ms": p["Execution Time"]})
        out["warm_repeats"] = times
        cur.execute("SET LOCAL plan_cache_mode = force_generic_plan")
        cur.execute("PREPARE lookup_diag(bigint[], bigint[]) AS " + LOOKUP_SQL.replace("%s::bigint[], %s::bigint[]",
                                                                                         "$1, $2"))
        cur.execute(f"EXPLAIN (ANALYZE, BUFFERS) EXECUTE lookup_diag(ARRAY[{int(pan)}]::bigint[], "
                    f"ARRAY[{int(acct)}]::bigint[])")
        out["generic_plan"] = [r[0] for r in cur.fetchall()]
        cur.execute("DEALLOCATE lookup_diag")
        conn.rollback()
    print("LOOKUP_EXPLAIN " + json.dumps(out, default=str))


if __name__ == "__main__":
    main()
