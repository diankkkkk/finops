#!/usr/bin/env python3
"""Seed Lakebase operational state, kept consistent with the lakehouse.

Pulls the Nova alert, top HIGH alerts, reconciliation exceptions and the demo
wallets from gold/reference, then writes them to the atlas_control_tower
Postgres DB via psql (uses a fresh OAuth credential as the password).
"""
import os
import subprocess
import tempfile
import time
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import StatementState

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem-serverless-demo")
W = WorkspaceClient(profile=PROFILE)
WID = os.environ.get("WAREHOUSE_ID", "19878da49c41243d")
INSTANCE = os.environ.get("LAKEBASE_INSTANCE", "cfo-treasury-tokens-db")
CATALOG = os.environ.get("TD_CATALOG", "tokenized_deposits_demo")
HOST = os.environ.get("PGHOST", "ep-blue-firefly-d2xtagpj.database.us-east-1.cloud.databricks.com")
DB = os.environ.get("PGDATABASE", "atlas_control_tower")
USER = os.environ.get("PGUSER") or os.environ.get("LAKEBASE_USER") or W.current_user.me().user_name


def q(sql):
    r = W.statement_execution.execute_statement(warehouse_id=WID, statement=sql,
                                                 catalog=CATALOG, wait_timeout="50s")
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1); r = W.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(r.status.error.message if r.status.error else "?")
    return r.result.data_array or []


def sq(s):
    return "'" + str(s).replace("'", "''") + "'"


# ---- pull from lakehouse ----
nova = q("SELECT alert_id, customer_id, customer_name, aml_risk_score FROM gold.aml_alerts WHERE customer_name ILIKE '%nova%' LIMIT 1")[0]
highs = q("SELECT alert_id, customer_id, customer_name, aml_risk_score, risk_band FROM gold.aml_alerts WHERE customer_name NOT ILIKE '%nova%' ORDER BY aml_risk_score DESC LIMIT 5")
excs = q("SELECT transaction_id, reconciliation_status, amount, currency FROM gold.reconciliation_status WHERE reconciliation_status <> 'MATCHED' LIMIT 8")
wallets = q("SELECT wallet_id, customer_id, wallet_address, wallet_status, created_at FROM reference.wallets "
            "WHERE wallet_id IN ('wallet_acme_sg','wallet_acme_us','wallet_nova_main','wallet_nova_b','wallet_nova_c') "
            "OR wallet_id ILIKE 'wallet_00%' LIMIT 25")

lines = ["BEGIN;",
         "TRUNCATE aml_case_notes, aml_cases, transaction_exceptions, payment_instructions, wallet_registry RESTART IDENTITY CASCADE;"]

# wallet registry
for wid, cid, addr, status, cat in wallets:
    lines.append(f"INSERT INTO wallet_registry(wallet_id,customer_id,wallet_address,status,created_at) "
                 f"VALUES({sq(wid)},{sq(cid)},{sq(addr)},{sq(status or 'ACTIVE')},{sq(str(cat))}) ON CONFLICT DO NOTHING;")

# Nova CRITICAL case + notes
nova_case = "CASE-1001"
lines.append(f"INSERT INTO aml_cases(case_id,alert_id,customer_id,customer_name,status,priority,risk_score,assigned_to) "
             f"VALUES({sq(nova_case)},{sq(nova[0])},{sq(nova[1])},{sq(nova[2])},'OPEN','CRITICAL',{int(nova[3])},'j.okafor@atlasbank.com');")
for i, note in enumerate([
    "Auto-opened from CRITICAL cross-rail alert. Tokenized layering into a SWIFT payment toward a high-risk jurisdiction.",
    "Confirmed wallet nova_c is 4 days old. Requesting source-of-funds and beneficial-owner refresh.",
    "Escalation pending MLRO review; hold on outbound SWIFT leg placed.",
], 1):
    lines.append(f"INSERT INTO aml_case_notes(case_id,author,note) VALUES({sq(nova_case)},'j.okafor@atlasbank.com',{sq(note)});")

# a few HIGH cases (in review)
for i, (aid, cid, nm, sc, band) in enumerate(highs, 2):
    lines.append(f"INSERT INTO aml_cases(case_id,alert_id,customer_id,customer_name,status,priority,risk_score,assigned_to) "
                 f"VALUES('CASE-{1000+i}',{sq(aid)},{sq(cid)},{sq(nm)},'IN_REVIEW','HIGH',{int(sc)},'a.mensah@atlasbank.com');")

# transaction exceptions from recon
for i, (tx, kind, amt, ccy) in enumerate(excs, 1):
    lines.append(f"INSERT INTO transaction_exceptions(exception_id,transaction_id,exception_type,amount,currency,status,assigned_to) "
                 f"VALUES('EXC-{2000+i}',{sq(tx)},{sq(kind)},{float(amt or 0)},{sq(ccy or 'USD')},'OPEN','ops.recon@atlasbank.com');")

# in-flight payment instructions incl a queued tokenized one for the live demo
pi = [("PI-3001", nova[1], nova[2], 4000000, "USD", "TOKENIZED", "SCREENING"),
      ("PI-3002", "CUST_ACME", "Acme Manufacturing", 50000000, "USD", "TOKENIZED", "SETTLED"),
      ("PI-3003", "CUST_0007", "Alpha Corp 001", 12500000, "EUR", "SWIFT", "QUEUED"),
      ("PI-3004", "CUST_0012", "Global Retail Corp", 3750000, "GBP", "FEDWIRE", "SETTLING")]
for iid, cid, nm, amt, ccy, rail, st in pi:
    lines.append(f"INSERT INTO payment_instructions(instruction_id,customer_id,customer_name,amount,currency,rail,status) "
                 f"VALUES({sq(iid)},{sq(cid)},{sq(nm)},{amt},{sq(ccy)},{sq(rail)},{sq(st)});")

lines.append("COMMIT;")
sql_text = "\n".join(lines)

cred = W.database.generate_database_credential(request_id=str(time.time()), instance_names=[INSTANCE])
with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False) as f:
    f.write(sql_text); path = f.name
env = dict(os.environ, PGPASSWORD=cred.token)
r = subprocess.run(["psql", f"host={HOST} port=5432 dbname={DB} user={USER} sslmode=require", "-v", "ON_ERROR_STOP=1", "-f", path],
                   env=env, capture_output=True, text=True)
print(r.stdout[-1500:]); print(r.stderr[-1500:])
print("EXIT", r.returncode)
