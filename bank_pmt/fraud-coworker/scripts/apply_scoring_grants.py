"""Apply and verify the scoring SP's Lakebase read grants (src/schema/lakebase/scoring_grants.sql).

Runs locally as the project owner with a short-lived OAuth credential from the Databricks CLI:
    uv run --with "psycopg[binary]==3.3.6" python scripts/apply_scoring_grants.py -p disputes-demo \
        --project fraud-demo-online --scoring-sp <application id>
Verification fails if the SP can read anything outside the declared tables or can write anywhere.
"""
import argparse
import json
import subprocess
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
GRANTS = ROOT / "src" / "schema" / "lakebase" / "scoring_grants.sql"
SCHEMAS = ("features", "routing")


def cli(profile, *args):
    return json.loads(subprocess.check_output(["databricks", *args, "-p", profile, "-o", "json"]))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("-p", "--profile", required=True)
    ap.add_argument("--project", required=True)
    ap.add_argument("--scoring-sp", required=True)
    ap.add_argument("--database", default="fraud_online")
    args = ap.parse_args()

    branch = f"projects/{args.project}/branches/production"
    ep = cli(args.profile, "postgres", "list-endpoints", branch)[0]
    host = ep["status"]["hosts"]["host"]
    user = cli(args.profile, "current-user", "me")["userName"]
    token = cli(args.profile, "postgres", "generate-database-credential", ep["name"])["token"]

    stmts = [s.replace("${scoring_sp}", args.scoring_sp) for s in GRANTS.read_text().splitlines()
             if s.strip() and not s.startswith("--")]
    with psycopg.connect(host=host, dbname=args.database, user=user, password=token, sslmode="require") as conn:
        with conn.cursor() as cur:
            for s in stmts:
                cur.execute(s)
            conn.commit()
            cur.execute("""SELECT table_schema || '.' || table_name, privilege_type FROM information_schema.role_table_grants
                           WHERE grantee = %s ORDER BY 1, 2""", (args.scoring_sp,))
            grants = cur.fetchall()
    readable = sorted({t for t, p in grants if p == "SELECT"})
    writes = sorted({(t, p) for t, p in grants if p != "SELECT"})
    print("SELECT on:", readable)
    assert not writes, f"scoring SP must not write: {writes}"
    assert "routing.segment_routing_active" in readable and any(t.startswith("features.") for t in readable), readable
    assert all(t.split(".")[0] in SCHEMAS for t in readable), readable
    print(f"GRANTS ok: {len(stmts)} statements, {len(readable)} readable tables, no write privileges")


if __name__ == "__main__":
    main()
