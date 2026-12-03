#!/usr/bin/env python3
"""Seed ${TREASURY_CATALOG}.${TREASURY_SCHEMA}.dashboard_sections from the
checked-in snapshot (dashboard_sections_snapshot.json, served via MockBackend).

Idempotent: creates the schema/table if missing, then truncates and reinserts
the eight section payloads. Config + auth come from setup/common.py
(CLI-only or ambient SDK — no local databricks-sdk install required).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from setup.common import sql, fq  # noqa: E402
from backend_mock import MockBackend  # noqa: E402

FQ = fq()

print("creating schema + table ...")
sql("CREATE SCHEMA IF NOT EXISTS %s COMMENT 'CFO Treasury Command Center — governed tab data'" % FQ)
sql("""CREATE TABLE IF NOT EXISTS %s.dashboard_sections (
  section STRING, payload STRING, updated_at TIMESTAMP
) USING DELTA COMMENT 'One row per Command Center tab section (JSON payload)'""" % FQ)

data = MockBackend().get_dashboard_data()
sections = ["institution", "alerts", "command", "alm", "liquidity", "capital", "alco", "fednow"]

print("truncating + inserting sections ...")
sql("DELETE FROM %s.dashboard_sections" % FQ)
for sec in sections:
    payload = json.dumps(data[sec])
    sql(
        "INSERT INTO %s.dashboard_sections (section, payload, updated_at) "
        "VALUES (:sec, :payload, current_timestamp())" % FQ,
        params=[{"name": "sec", "value": sec, "type": "STRING"},
                {"name": "payload", "value": payload, "type": "STRING"}],
    )
    print("  seeded %s (%d bytes)" % (sec, len(payload)))

rows = sql("SELECT section, length(payload) FROM %s.dashboard_sections ORDER BY section" % FQ)
print("verify rows:", [(r[0], r[1]) for r in rows])
print("DONE")
