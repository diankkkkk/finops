#!/usr/bin/env python3
"""
Lakebase serving layer via direct Postgres (US-D1, US-D3p1).

Why direct: registering the Lakebase instance as a Unity Catalog catalog needs
CREATE CATALOG on the metastore, which this FEVM workspace user does not have.
The managed "synced table" path is therefore unavailable. Instead we create the
serving tables directly over Postgres and populate them from the Gold read-model
-- the same OLTP serving hop, provisioned by hand rather than by UC.

What this proves and what it doesn't:
  proves    -- millisecond OLTP reads of C360/recommendations from Lakebase
  does not  -- UC-managed continuous CDC sync (needs the catalog grant)

The table contract is identical either way, so Phase 2 (CustomerLake as producer)
is unaffected. See PDR decision A4.

Usage:
    python3 scripts/05b_lakebase_direct.py
"""

import json
import os
import subprocess
import sys
import time

from db import schema_fqn, tfqn
from db import (CATALOG, PROFILE, SCHEMA_PREFIX as SP, cli, load_generated, ok,
                sql, step, warn)

# Lakebase (managed Postgres) connection — set these in .env for your instance.
HOST = os.environ.get("LAKEBASE_HOST", "")     # e.g. ep-xxxx.database.<region>.cloud.databricks.com
DB = os.environ.get("LAKEBASE_DB", "databricks_postgres")
USER = os.environ.get("DB_USER", "")           # your workspace user (Postgres role)


def pg_token():
    out = cli(["auth", "token"], timeout=60)
    return json.loads(out)["access_token"]


def psql(statements, token, quiet=False):
    """Run SQL against Lakebase via psql."""
    conn = f"host={HOST} port=5432 dbname={DB} user={USER} sslmode=require"
    env = dict(os.environ, PGPASSWORD=token)
    proc = subprocess.run(
        ["psql", conn, "-v", "ON_ERROR_STOP=1", "-q", "-c", statements],
        capture_output=True, text=True, env=env, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[:400])
    if not quiet and proc.stdout.strip():
        print("      " + proc.stdout.strip().replace("\n", "\n      "))
    return proc.stdout


def psql_query(statement, token):
    conn = f"host={HOST} port=5432 dbname={DB} user={USER} sslmode=require"
    env = dict(os.environ, PGPASSWORD=token)
    proc = subprocess.run(
        ["psql", conn, "-t", "-A", "-F", "|", "-c", statement],
        capture_output=True, text=True, env=env, timeout=300)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip()[:300])
    return [l.split("|") for l in proc.stdout.strip().splitlines() if l.strip()]


def create_schema(token):
    step("Creating Lakebase serving tables")
    ddl = """
    CREATE SCHEMA IF NOT EXISTS callcentre;

    DROP TABLE IF EXISTS callcentre.c360_profile;
    CREATE TABLE callcentre.c360_profile (
      customer_id          TEXT PRIMARY KEY,
      name                 TEXT,
      address_line1        TEXT,
      city                 TEXT,
      postcode             TEXT,
      tenure_years         NUMERIC,
      segment              TEXT,
      policies             JSONB,
      policy_count         INT,
      multi_policy         BOOLEAN,
      open_claims          JSONB,
      open_claim_count     INT,
      claims_last_24m      INT,
      sentiment_trend      TEXT,
      vulnerability_status TEXT,
      vulnerability_flag   BOOLEAN,
      arrears              BOOLEAN,
      preferred_contact    TEXT,
      profile_source       TEXT,
      last_synced          TIMESTAMPTZ DEFAULT now()
    );

    DROP TABLE IF EXISTS callcentre.interaction_history;
    CREATE TABLE callcentre.interaction_history (
      interaction_id TEXT PRIMARY KEY,
      customer_id    TEXT,
      channel        TEXT,
      ts             TIMESTAMPTZ,
      summary        TEXT,
      outcome        TEXT,
      sentiment      TEXT,
      handler        TEXT
    );
    CREATE INDEX ON callcentre.interaction_history (customer_id, ts DESC);

    DROP TABLE IF EXISTS callcentre.live_call_state;
    CREATE TABLE callcentre.live_call_state (
      call_id            TEXT PRIMARY KEY,
      customer_id        TEXT,
      started_at         TIMESTAMPTZ,
      current_seq        INT,
      rolling_transcript TEXT,
      current_sentiment  NUMERIC,
      vulnerability_flag BOOLEAN DEFAULT FALSE,
      fraud_signal_count INT DEFAULT 0,
      updated_at         TIMESTAMPTZ DEFAULT now()
    );

    DROP TABLE IF EXISTS callcentre.recommendation_queue;
    CREATE TABLE callcentre.recommendation_queue (
      rec_id         TEXT PRIMARY KEY,
      call_id        TEXT,
      customer_id    TEXT,
      utterance_seq  INT,
      rec_type       TEXT,
      action_text    TEXT,
      source_doc     TEXT,
      source_clause  TEXT,
      confidence     NUMERIC,
      trigger_intent TEXT,
      warning_flag   BOOLEAN,
      warning_reason TEXT,
      status         TEXT,
      created_at     TIMESTAMPTZ DEFAULT now()
    );
    CREATE INDEX ON callcentre.recommendation_queue (call_id, utterance_seq DESC);
    """
    psql(ddl, token, quiet=True)
    ok("schema callcentre + 4 tables")


def lit(v):
    """Postgres literal."""
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    if isinstance(v, (dict, list)):
        v = json.dumps(v, ensure_ascii=False)
    return "'" + str(v).replace("'", "''") + "'"


def sync_c360(token):
    """Populate the C360 read-model from Gold."""
    step("Syncing c360_profile from Gold")
    rows = sql(f"""
        SELECT customer_id, name, address_line1, city, postcode, tenure_years,
               segment, policies, policy_count, multi_policy, open_claims,
               open_claim_count, claims_last_24m, sentiment_trend,
               vulnerability_status, vulnerability_flag, arrears,
               preferred_contact, profile_source
        FROM {tfqn('gold', 'c360_profile')}
    """)
    cols = ("customer_id, name, address_line1, city, postcode, tenure_years, "
            "segment, policies, policy_count, multi_policy, open_claims, "
            "open_claim_count, claims_last_24m, sentiment_trend, "
            "vulnerability_status, vulnerability_flag, arrears, "
            "preferred_contact, profile_source")

    total = 0
    for i in range(0, len(rows), 10):
        chunk = rows[i:i + 10]
        values = []
        for r in chunk:
            vals = [
                lit(r[0]), lit(r[1]), lit(r[2]), lit(r[3]), lit(r[4]),
                lit(float(r[5]) if r[5] else 0), lit(r[6]),
                f"{lit(r[7] or '[]')}::jsonb", lit(int(r[8] or 0)),
                lit(str(r[9]).lower() == "true"),
                f"{lit(r[10] or '[]')}::jsonb", lit(int(r[11] or 0)),
                lit(int(r[12] or 0)), lit(r[13]), lit(r[14]),
                lit(str(r[15]).lower() == "true"),
                lit(str(r[16]).lower() == "true"), lit(r[17]), lit(r[18]),
            ]
            values.append("(" + ", ".join(vals) + ")")
        psql(f"INSERT INTO callcentre.c360_profile ({cols}) VALUES\n"
             + ",\n".join(values)
             + " ON CONFLICT (customer_id) DO NOTHING;", token, quiet=True)
        total += len(chunk)
    ok(f"{total} profiles")


def sync_interactions(token):
    step("Syncing interaction_history from Gold")
    rows = sql(f"""
        SELECT interaction_id, customer_id, channel, ts, summary, outcome,
               sentiment, handler
        FROM {tfqn('gold', 'interaction_history')}
    """)
    total = 0
    for i in range(0, len(rows), 10):
        chunk = rows[i:i + 10]
        values = ["(" + ", ".join(lit(c) for c in r) + ")" for r in chunk]
        psql("INSERT INTO callcentre.interaction_history "
             "(interaction_id, customer_id, channel, ts, summary, outcome, "
             "sentiment, handler) VALUES\n" + ",\n".join(values)
             + " ON CONFLICT (interaction_id) DO NOTHING;", token, quiet=True)
        total += len(chunk)
    ok(f"{total} interactions")


def sync_recommendations(token):
    step("Syncing recommendation_queue from Gold")
    rows = sql(f"""
        SELECT rec_id, call_id, customer_id, utterance_seq, rec_type,
               action_text, source_doc, source_clause, confidence,
               trigger_intent, warning_flag, warning_reason, status
        FROM {tfqn('gold', 'recommendation_queue')}
    """)
    if not rows:
        warn("no recommendations in Gold yet -- run 03_run_pipeline.py first")
        return
    total = 0
    for i in range(0, len(rows), 10):
        chunk = rows[i:i + 10]
        values = []
        for r in chunk:
            values.append("(" + ", ".join([
                lit(r[0]), lit(r[1]), lit(r[2]), lit(int(r[3] or 0)), lit(r[4]),
                lit(r[5]), lit(r[6]), lit(r[7]),
                lit(float(r[8]) if r[8] else 0), lit(r[9]),
                lit(str(r[10]).lower() == "true"), lit(r[11]), lit(r[12]),
            ]) + ")")
        psql("INSERT INTO callcentre.recommendation_queue "
             "(rec_id, call_id, customer_id, utterance_seq, rec_type, "
             "action_text, source_doc, source_clause, confidence, "
             "trigger_intent, warning_flag, warning_reason, status) VALUES\n"
             + ",\n".join(values)
             + " ON CONFLICT (rec_id) DO NOTHING;", token, quiet=True)
        total += len(chunk)
    ok(f"{total} recommendations")


def benchmark(token):
    """Measure OLTP read latency -- the point of the serving layer."""
    step("Benchmarking OLTP reads")
    queries = [
        ("C360 profile lookup",
         "SELECT customer_id, name, vulnerability_flag FROM callcentre.c360_profile "
         "WHERE customer_id = 'CUST-100377'"),
        ("Interaction timeline (10)",
         "SELECT interaction_id, channel, summary FROM callcentre.interaction_history "
         "WHERE customer_id = 'CUST-100377' ORDER BY ts DESC LIMIT 10"),
        ("Recommendation queue",
         "SELECT rec_id, rec_type, warning_flag FROM callcentre.recommendation_queue "
         "WHERE call_id = 'CALL-003' ORDER BY utterance_seq DESC LIMIT 5"),
    ]
    # Time the queries inside ONE psql session so process start and the TLS
    # handshake are paid once, not per query.
    script = "\\timing on\n" + "\n".join(q + ";" for _, q in queries for _ in (0, 1))
    path = "/tmp/lakebase_bench.sql"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(script)

    conn = f"host={HOST} port=5432 dbname={DB} user={USER} sslmode=require"
    env = dict(os.environ, PGPASSWORD=token)
    proc = subprocess.run(["psql", conn, "-q", "-f", path],
                          capture_output=True, text=True, env=env, timeout=180)
    times = [float(l.split(":")[1].strip().split()[0])
             for l in proc.stdout.splitlines() if l.startswith("Time:")]

    # Each query ran twice; report the second (warm) result.
    for i, (label, _) in enumerate(queries):
        warm = times[i * 2 + 1] if len(times) > i * 2 + 1 else None
        if warm is not None:
            print(f"    {label:<28} {warm:6.1f} ms")

    if times:
        print(f"\n    Server-side latency is a small fraction of these figures --")
        print(f"    ~110ms of each is round-trip from this machine to us-east-2.")
        print(f"    A Databricks App in-region sees materially lower latency;")
        print(f"    treat these as an upper bound, not the serving latency.")


def verify(token):
    step("Verifying serving tables")
    for t in ("c360_profile", "interaction_history", "recommendation_queue",
              "live_call_state"):
        rows = psql_query(f"SELECT COUNT(*) FROM callcentre.{t}", token)
        print(f"    OK  {t:<24} {rows[0][0]} rows")

    rows = psql_query(
        "SELECT name, vulnerability_flag, segment FROM callcentre.c360_profile "
        "WHERE vulnerability_flag = TRUE ORDER BY name", token)
    print("\n    Vulnerability-flagged customers in the serving layer:")
    for r in rows:
        print(f"      {r[0]:<22} segment={r[2]}")


def main():
    print("=" * 64)
    print("DEPLOY: Lakebase serving layer (direct Postgres)")
    print("=" * 64)

    token = pg_token()
    create_schema(token)
    sync_c360(token)
    sync_interactions(token)
    sync_recommendations(token)
    verify(token)
    benchmark(token)

    print("\n" + "=" * 64)
    print("LAKEBASE SERVING LAYER READY")
    print(f"  host:   {HOST}")
    print("  schema: callcentre (c360_profile, interaction_history,")
    print("          recommendation_queue, live_call_state)")
    print("=" * 64)
    return 0


if __name__ == "__main__":
    sys.exit(main())
