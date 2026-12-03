#!/usr/bin/env python3
"""Seed the investigation to Alasdair's content spec (demo/docs/AFC_Demo_Investigation_Content_Spec.md).

His design rule: every workstream is something an investigator WENT AND FOUND (an RFI, a public-records
lookup, an adverse-media adjudication, a cross-border trace) — not derivable from the transaction feed.
Each workstream is seeded into its own table in investigations_demo (a schema we own) and surfaced as a
rich agent-check card + modal. Canon numbers are the investigation's seeded findings (per the decision to
adopt his numbers as display facts); the live agent + gates + SAR machinery on CASE-2026-04417 is
unchanged and still runs for real.

The one genuinely-real exhibit: the cash-deposit histogram reads live from real rows, so this script also
appends BUS-2207 cash deposits with his exact distribution (68 in the $9,000-9,999 band, 0 above $10k).

Writes ONLY into investigations_demo. Idempotent (CREATE OR REPLACE + delete-appended-rows-first).
Run: python3 demo/investigation/seed/seed_content_spec.py --profile afc
"""
from __future__ import annotations
import os

import argparse
import datetime as dt
import json
import random
import subprocess
from decimal import Decimal, ROUND_HALF_UP

CATALOG = os.environ.get("DEMO_CATALOG") or os.environ.get("CATALOG") or "anti_financial_crime_catalog"
SCHEMA = "investigations_demo"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
FQ = f"{CATALOG}.{SCHEMA}"
import sys as _sys, os as _os
_af_libs = _os.path.join(_os.path.dirname(_os.path.abspath(globals().get("__file__", "."))), "..", "..", "..", "libs")
if _af_libs not in _sys.path:
    _sys.path.insert(0, _af_libs)
from agent_framework.schema import fq as _fqn, physical_schema as _pschema, physical_table as _ptable, is_single as _is_single


def T(table: str) -> str:
    """Fully-qualified name of an investigations_demo table (single-mode aware)."""
    return _fqn(CATALOG, SCHEMA, table)

CASE_ID = "CASE-2026-04417"
BUS = "ORG-US-2207"
SEED = 20260907
_PROFILE = "afc"

ANCHOR = dt.date.today()
def bts(n: int, hour: int = 11) -> str:
    d = ANCHOR - dt.timedelta(days=(186 - n))
    return dt.datetime.combine(d, dt.time(hour, 0)).strftime("%Y-%m-%d %H:%M:%S")


_WS = None
def _ws():
    """Lazily build one WorkspaceClient. Ambient auth in a job; the --profile arg sets
    DATABRICKS_CONFIG_PROFILE for local runs (see main)."""
    global _WS
    if _WS is None:
        from databricks.sdk import WorkspaceClient
        _WS = WorkspaceClient()
    return _WS


def sql(stmt: str, *, quiet: bool = False):
    # Statement Execution API via the SDK — runs locally (profile) AND inside a job cluster
    # (ambient auth), with no databricks-CLI dependency. Fails loud on any non-SUCCEEDED state.
    from agent_framework.sql import run_query
    rows = run_query(stmt, warehouse_id=WAREHOUSE_ID, workspace_client=_ws(),
                     wait_timeout="50s", catalog=CATALOG)
    if not quiet:
        print("  ok:", " ".join(stmt.split())[:88])
    return rows


def esc(s) -> str:
    return str(s).replace("'", "''")


# ── Workstream 5 exhibit: the cash-deposit histogram, real rows on BUS-2207 ────────────────────────
def seed_cash_histogram():
    print("workstream 5 · cash-deposit histogram (real rows on BUS-2207)")
    # remove any prior histogram rows (tagged purpose) so this is idempotent
    sql(f"DELETE FROM {T('transactions')} WHERE customer_id='{BUS}' AND purpose_label='cash_structuring_exhibit'",
        quiet=True)
    rnd = random.Random(SEED)
    # his exact distribution: <5k:4, 5-9k:11, 9-9,999:68, >10k:0
    buckets = [(4, 800, 4900), (11, 5000, 8999), (68, 9000, 9999)]
    branches = ["CASH·ABQ-WESTSIDE", "CASH·ABQ-NOB-HILL", "CASH·ABQ-DOWNTOWN", "CASH·ABQ-UPTOWN"]
    rows, i = [], 0
    for count, lo, hi in buckets:
        for _ in range(count):
            amt = Decimal(rnd.randint(lo * 100, hi * 100)) / 100
            amt = amt.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            wk = rnd.randint(1, 14)
            day = 20 + (wk - 1) * 7 + rnd.randint(0, 6)   # spread across the 14-wk review period
            ch = branches[i % len(branches)]
            rows.append((f"TXN-CASH-{i:04d}", amt, ch, day, wk)); i += 1
    for tid, amt, ch, day, wk in rows:
        sql(f"INSERT INTO {T('transactions')} (transaction_id, customer_id, transaction_type, amount, "
            f"currency, originator_name, beneficiary_name, originator_country, beneficiary_country, "
            f"transaction_channel, event_ts, purpose_label, leg_key, ramp_week) VALUES "
            f"('{tid}','{BUS}','deposit',{amt},'USD','cash','A1A Car Wash LLC','US','US','{ch}',"
            f"TIMESTAMP'{bts(day)}','cash_structuring_exhibit','cash_deposit',{wk})", quiet=True)
    agg = sql(f"SELECT count(*), round(sum(amount)) FROM {T('transactions')} WHERE customer_id='{BUS}' "
              f"AND purpose_label='cash_structuring_exhibit'", quiet=True)
    print(f"    seeded {agg[0][0]} cash deposits totalling ${agg[0][1]} (all < $10k, 0 CTRs)")


# ── Per-workstream findings tables (the investigator-found detail behind each card) ────────────────
def seed_workstream_tables():
    print("workstream findings tables")

    # WS1 — entity resolution: linked accounts, shared identifiers, registered-agent overlap, DATA GAP
    sql(f"CREATE OR REPLACE TABLE {T('ws_entity_resolution')} ("
        f"case_id STRING, item STRING, value STRING, detail STRING, flag STRING)")
    er = [
        ("Linked accounts", "3 accounts · confidence 0.91", "PERS-8841 · BUS-2207 · NPO-0417", ""),
        ("Shared signatory", "WHITE, Skyler M.", "PERS-8841, BUS-2207 · CPA (professional capability to structure)", "AGGRAVATING"),
        ("Shared address", "308 Negra Arroyo Lane, Albuquerque NM 87111", "all 3 accounts", ""),
        ("Shared phone", "+1 505 ***-4451", "all 3 accounts", ""),
        ("Registered agent", "GOODMAN, S.", "on NPO-0417; same agent on 2 further MNB customers", ""),
        ("Spawned alerts", "MON-2026-24203 · MON-2026-24211", "registered-agent overlap opened two new investigations", "SPAWNED"),
        ("Beneficial owner", ">25% UBO undisclosed on NPO-0417", "not resolvable from available records", "DATA GAP"),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{esc(r[0])}','{esc(r[1])}','{esc(r[2])}','{esc(r[3])}')" for r in er
    )
    sql(f"INSERT OVERWRITE {T('ws_entity_resolution')} VALUES {values}", quiet=True)

    # WS2 — source of funds: two contradictory SoW claims + the false-positive path NOT taken
    sql(f"CREATE OR REPLACE TABLE {T('ws_source_of_funds')} ("
        f"case_id STRING, claim STRING, as_of STRING, status STRING, detail STRING, kind STRING)")
    sof = [
        ("Casino winnings — blackjack", "CDD refresh 03 Feb 2026", "UNVERIFIED",
         "No W-2G on file; no casino statements. Claimed winnings period overlaps 41 days of full-time employment.", "claim"),
        ("Proceeds from Gray Matter Technologies equity", "CDD refresh 22 Jan 2024", "UNCORROBORATED",
         "Public filings show founder exit valued at $5,000 (1997).", "claim"),
        ("Two materially different origin stories, two cycles apart", "", "INCONSISTENCY",
         "Only surfaced by an analyst reviewing CDD file history across cycles.", "inconsistency"),
        ("Cancer diagnosis / treatment costs", "tested", "FALSE POSITIVE — NOT TAKEN",
         "Plausible innocent explanation for elevated personal outflows. Tested and rejected: flow direction is wrong "
         "— money moves INTO the personal account from the entities, not out to providers.", "fp_not_taken"),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{esc(r[0])}','{esc(r[1])}','{esc(r[2])}','{esc(r[3])}','{esc(r[4])}')" for r in sof
    )
    sql(f"INSERT OVERWRITE {T('ws_source_of_funds')} VALUES {values}", quiet=True)

    # WS3 — screening & adverse media: held adverse-media match + Hank Schrader handling restriction
    sql(f"CREATE OR REPLACE TABLE {T('ws_screening')} ("
        f"case_id STRING, kind STRING, subject STRING, result STRING, detail STRING, flag STRING)")
    scr = [
        ("adverse_media", "Alias “Heisenberg”", "HELD FOR HUMAN REVIEW — insufficient to link",
         "Regional press, 3 articles, methamphetamine distribution. Adjudication: insufficient to link; re-run on new evidence.", "HELD"),
        ("relationship", "SCHRADER, Henry R. — brother-in-law (household, PERS-8841)", "law-enforcement adjacency",
         "Employment: DEA, Albuquerque Field Division. Handling restriction applied: limited internal distribution, no RM tip-off.", "RESTRICTED"),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{esc(r[0])}','{esc(r[1])}','{esc(r[2])}','{esc(r[3])}','{esc(r[4])}')" for r in scr
    )
    sql(f"INSERT OVERWRITE {T('ws_screening')} VALUES {values}", quiet=True)

    # WS4 — the shell entity: Ice Station Zebra Associates
    sql(f"CREATE OR REPLACE TABLE {T('ws_shell_entity')} ("
        f"case_id STRING, item STRING, value STRING)")
    shell = [
        ("Entity", "Ice Station Zebra Associates"),
        ("Incorporated", "04 May 2026 (112 days before first credit)"),
        ("Registered agent", "GOODMAN, S. — attorney"),
        ("Registered address", "PO box, shared with 14 other entities"),
        ("Employees", "0 reported"),
        ("Filings", "none due yet"),
        ("Stated purpose", "management consulting"),
        ("Inbound", "$188,900 from 2 related parties in 14 weeks"),
        ("Outbound", "$186,400 to 1 related party"),
        ("Value retention", "98.7% pass-through"),
        ("Conclusion", "A consulting firm with no staff that passes through 98.7% of receipts is not a consulting firm."),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{esc(r[0])}','{esc(r[1])}')" for r in shell
    )
    sql(f"INSERT OVERWRITE {T('ws_shell_entity')} VALUES {values}", quiet=True)

    # WS5 — full transaction analysis: the per-account table + channel mix (histogram reads live from txns)
    sql(f"CREATE OR REPLACE TABLE {T('ws_txn_analysis')} ("
        f"case_id STRING, account STRING, credits BIGINT, debits BIGINT, txns INT, counterparties INT, note STRING)")
    txa = [
        ("PERS-8841", 94220, 91880, 412, 18, ""),
        ("BUS-2207", 261340, 248110, 963, 41, "Cash 71% · ACH 19% · Cheque 8% · Wire 2%"),
        ("NPO-0417", 188900, 186400, 127, 6, ""),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{r[0]}',{r[1]},{r[2]},{r[3]},{r[4]},'{esc(r[5])}')" for r in txa
    )
    sql(f"INSERT OVERWRITE {T('ws_txn_analysis')} VALUES {values}", quiet=True)

    # WS6 — cross-border: Madrigal, trade-based
    sql(f"CREATE OR REPLACE TABLE {T('ws_cross_border')} ("
        f"case_id STRING, item STRING, value STRING)")
    xb = [
        ("Counterparty", "Madrigal Electromotive GmbH (Hannover, DE)"),
        ("Route", "A1A Car Wash → Madrigal → Houston TX warehouse (methylamine consignments)"),
        ("Contact", "L. Rodarte-Quayle, Madrigal logistics"),
        ("Correspondent exposure", "DE, CZ"),
        ("Trade documentation", "invoiced quantity inconsistent with declared business use by ~40x"),
        ("Typology", "trade-based money laundering"),
        ("Control", "justifies a 314(b) information request to the counterparty institution"),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{esc(r[0])}','{esc(r[1])}')" for r in xb
    )
    sql(f"INSERT OVERWRITE {T('ws_cross_border')} VALUES {values}", quiet=True)

    # WS7 — related scheme: SaveWalterWhite.com micro-deposit aggregation
    sql(f"CREATE OR REPLACE TABLE {T('ws_related_scheme')} ("
        f"case_id STRING, item STRING, value STRING)")
    rs = [
        ("Account", "SaveWalterWhite.com — donation aggregation"),
        ("Inbound", "3,140 donations · median $18 · 14 weeks"),
        ("Funding", "71% prepaid debit cards"),
        ("Geolocation", "62% non-US IP, concentrated in 3 ranges"),
        ("Card BIN concentration", "4 issuers account for 81%"),
        ("Scenario", "TM-022 Micro-deposit aggregation → MON-2026-24188"),
        ("Typology", "smurfing into a crowdfunding rail"),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{esc(r[0])}','{esc(r[1])}')" for r in rs
    )
    sql(f"INSERT OVERWRITE {T('ws_related_scheme')} VALUES {values}", quiet=True)

    # Outcome block
    sql(f"CREATE OR REPLACE TABLE {T('ws_outcome')} ("
        f"case_id STRING, item STRING, value STRING)")
    out = [
        ("Disposition", "SAR filed 11 Sep 2026 — day 18 of 30"),
        ("FinCEN reference", "SAR-2026-4417"),
        ("Typologies cited", "Structuring · Round-tripping via related party · Trade-based money laundering · Micro-deposit aggregation"),
        ("Aggregate subject", "$1,284,900 across 4 accounts, 14 weeks"),
        ("Spawned", "3 further alerts · 1 × 314(b) request"),
        ("Account action", "Relationship exit recommended → Exit module"),
        ("Handling", "Restricted — law-enforcement adjacency"),
    ]
    values = ",\n        ".join(
        f"('{CASE_ID}','{esc(r[0])}','{esc(r[1])}')" for r in out
    )
    sql(f"INSERT OVERWRITE {T('ws_outcome')} VALUES {values}", quiet=True)
    print("    seeded 8 workstream tables (entity, sof, screening, shell, txn, cross-border, scheme, outcome)")


def main():
    global _PROFILE, CATALOG, WAREHOUSE_ID, FQ
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=_PROFILE)
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", default=WAREHOUSE_ID)
    ap.add_argument("--schema-mode", default=os.environ.get("SCHEMA_MODE", "multi"))
    ap.add_argument("--demo-schema", default=os.environ.get("DEMO_SCHEMA", ""))
    a = ap.parse_args()
    os.environ["SCHEMA_MODE"] = a.schema_mode
    os.environ["DEMO_SCHEMA"] = a.demo_schema
    _PROFILE = a.profile
    # Local runs authenticate the SDK via the named CLI profile; a job cluster has ambient
    # auth (DATABRICKS_RUNTIME_VERSION set), where forcing a profile would break it.
    if _PROFILE and not os.environ.get("DATABRICKS_RUNTIME_VERSION"):
        os.environ["DATABRICKS_CONFIG_PROFILE"] = _PROFILE
    CATALOG = a.catalog
    WAREHOUSE_ID = a.warehouse_id
    FQ = f"{CATALOG}.{SCHEMA}"
    print(f"seed content spec into {FQ}")
    seed_cash_histogram()
    seed_workstream_tables()
    print("done.")


if __name__ == "__main__":
    main()
