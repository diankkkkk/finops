#!/usr/bin/env python3
"""Seed the Scene 4 investigation world via the SQL warehouse (Statement Execution API).

Why not a notebook: the serverless *notebook-job* path masked mid-cell errors and dropped cross-cell
state on this workspace image, which cost hours of blind debugging. The warehouse path is transparent
(one statement, one result, immediate error) and is what the rest of the demo already uses for reads.
This driver builds the SAME deterministic data as seed_investigation.py (seed 20260907, dates offset
from today) and issues it as governed SQL, statement by statement, failing loud on the first error.

Writes ONLY into `${catalog}.investigations_demo` (a schema we own). The single cross-schema read is a
one-time copy of the subject identity from live `silver` (read-only). Evidence artifacts are staged to
the schema's `evidence` Volume via the Files API.

Run locally:  python3 demo/investigation/seed/run_seed_via_warehouse.py --profile afc
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import os
import random
import subprocess
import sys
from decimal import Decimal, ROUND_HALF_UP

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(globals().get("__file__", "."))), "..", "..", "..", "libs"))
from agent_framework.schema import fq as _fqn, physical_schema, physical_table, is_single

WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
CATALOG = "anti_financial_crime_catalog"
SCHEMA = "investigations_demo"
SOURCE = "silver"
SEED = 20260907
FQ = f"{CATALOG}.{SCHEMA}"


def T(table: str) -> str:
    """Fully-qualified name of an investigations_demo table (single-mode aware)."""
    return _fqn(CATALOG, SCHEMA, table)


def SRC(table: str) -> str:
    """Fully-qualified name of a live silver source table (single-mode aware)."""
    return _fqn(CATALOG, SOURCE, table)

PERS = "CUST-US-4471902"
BUS = "ORG-US-2207"
NPO = "ORG-US-0417"
CASE_ID = "CASE-2026-04417"
ALERT_ID = "ALT-TM-9931204"
TYPOLOGY = "TYP-042"

ANCHOR = dt.date.today()
def bday(n: int) -> dt.date:
    return ANCHOR - dt.timedelta(days=(186 - n))
def bts(n: int, hour: int = 10) -> str:
    return dt.datetime.combine(bday(n), dt.time(hour, 0)).strftime("%Y-%m-%d %H:%M:%S")

_PROFILE = "afc"


_WS = None
def _ws():
    """Lazily build one WorkspaceClient. Ambient auth in a job; the --profile arg sets
    DATABRICKS_CONFIG_PROFILE for local runs (see main)."""
    global _WS
    if _WS is None:
        from databricks.sdk import WorkspaceClient
        _WS = WorkspaceClient()
    return _WS


def sql(statement: str, *, quiet: bool = False) -> list[list]:
    # Statement Execution API via the SDK — runs locally (profile) AND inside a job cluster
    # (ambient auth), with no databricks-CLI dependency. Fails loud on any non-SUCCEEDED state.
    from agent_framework.sql import run_query
    rows = run_query(statement, warehouse_id=WAREHOUSE_ID, workspace_client=_ws(),
                     wait_timeout="50s", catalog=CATALOG)
    if not quiet:
        print("  ok:", " ".join(statement.split())[:88])
    return rows


# ── deterministic data builders (mirrors seed_investigation.py) ───────────────────────────────────
THRESHOLD = Decimal("10000")
CEILING = float(THRESHOLD) * 0.96
def money(x: float) -> Decimal:
    return Decimal(str(x)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def build_transactions() -> list[tuple]:
    rng = random.Random(SEED)
    LEGS = {"cash_deposit": ("cash deposit", None, BUS, 4200.0, 0.066, True),
            "pers_to_bus": ("prepaid detailing", PERS, BUS, 1800.0, 0.115, False),
            "bus_to_npo": ("community sponsorship", BUS, NPO, 2500.0, 0.142, False),
            "npo_to_pers": ("treatment expenses", NPO, PERS, 900.0, 0.168, False)}
    NAMES = {"pers_to_bus": ("Walter H. White", "A1A Car Wash LLC"),
             "bus_to_npo": ("A1A Car Wash LLC", "Blue Sky Trust Inc."),
             "npo_to_pers": ("Blue Sky Trust Inc.", "Walter H. White")}
    BRANCHES = ["ABQ-DOWNTOWN", "ABQ-NOB-HILL", "ABQ-WESTSIDE"]
    def split(target: float) -> list[float]:
        n = max(1, math.ceil(target / CEILING))
        return [target / n] * n
    rows, tid = [], 0
    for week in range(1, 15):
        day0 = 71 + (week - 1) * 7
        for key, (label, src, dst, a1, g, per_day) in LEGS.items():
            weekly = a1 * ((1.0 + g) ** (week - 1))
            occasions = 5 if per_day else 1
            for occ in range(occasions):
                amt_target = (weekly / occasions) * (1.0 + rng.uniform(-0.06, 0.06))
                for k, dep in enumerate(split(amt_target)):
                    amt = money(min(dep, CEILING - 1))
                    if key == "cash_deposit":
                        ch, on, bn, cust = f"CASH·{BRANCHES[(week + occ) % 3]}", "Cash deposit", "A1A Car Wash LLC", BUS
                    else:
                        ch = "ACH·PPD" if key != "npo_to_pers" else "ACH·WEB"
                        on, bn = NAMES[key]; cust = src
                    tid += 1
                    day = day0 + (occ if per_day else (k % 5))
                    rows.append((f"TXN-INV-{tid:05d}", cust, "deposit" if key == "cash_deposit" else "transfer",
                                 amt, "USD", on, bn, "US", "US", ch, bts(day), label, key, week))
    device = hashlib.sha256(f"device::{SEED}".encode()).hexdigest()[:16]
    phone = hashlib.sha256(f"phone::{SEED}".encode()).hexdigest()[:16]
    for i, day in enumerate([150, 158, 166]):
        tid += 1
        rows.append((f"TXN-INV-{tid:05d}", NPO, "crypto_donation", money(9200.0 + i * 100), "USD",
                     "Heisenberg", "Blue Sky Trust Inc.", "US", "US", "CRYPTO·BTC", bts(day),
                     "donation", "heisenberg_donation", 0))
    return rows, device, phone


def esc(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, Decimal):
        return str(v)
    if isinstance(v, (int, float)):
        return str(v)
    return "'" + str(v).replace("'", "''") + "'"


def values_clause(rows: list[tuple]) -> str:
    return ",\n".join("(" + ",".join(esc(c) for c in r) + ")" for r in rows)


def stage_evidence(device: str, phone: str) -> list[tuple]:
    """Write the citation source artifacts into the Volume via the Files API; return manifest rows."""
    vol_dir = f"/Volumes/{CATALOG}/{physical_schema(SCHEMA)}/{physical_table(SCHEMA, 'evidence')}"
    sos = ("NEW MEXICO SECRETARY OF STATE — BUSINESS FILING\n"
           "Entity: A1A Car Wash LLC   Registration: NM-LLC-2207   NAICS: 811192 (Car Washes)\n"
           "Registered agent address: 2201 Menaul Blvd NE, Albuquerque, NM 87107\n\n"
           "OWNERSHIP DISCLOSURE (member schedule):\n"
           "  Wexler Holdings LLC holds 62.0% of A1A Car Wash LLC.\n"
           "  Ocotillo Investments LLC holds 44.2% of Wexler Holdings LLC.\n"
           "  Effective beneficial ownership resolves to a single natural person at 27.4%, "
           "exceeding the 25% FinCEN CDD Rule threshold (31 CFR 1010.230).\n"
           "This beneficial owner was NOT disclosed on the account-opening beneficial-ownership certification.\n")
    news = ("Court filings reference Los Pollos Hermanos Holdings LLC among entities sharing a registered "
            "agent address at 87107, raising questions about beneficial ownership.")
    call = ("BLUE SKY TRUST INC. — SOURCE-OF-FUNDS VERIFICATION CALL (business day 71)\n"
            "[00:01:02] REPRESENTATIVE: And what monthly inflow do you expect for the charity?\n"
            "[00:01:14] WALTER WHITE: We expect somewhere between $4,000 and $6,000 a month, mostly "
            "from family and friends who want to help cancer patients.\n"
            "[00:01:31] REPRESENTATIVE: Understood, thank you. That's consistent with a small community charity.\n")
    heis = ("CRYPTO-RAIL DONATION LEDGER — NPO-0417 (Blue Sky Trust Inc.)\n"
            'Originator name on all three inbound legs: "Heisenberg"\n'
            f"Shared device fingerprint hash: {device}\n"
            f"Shared phone hash: {phone}\n"
            "Account reuse: all three settle to the same beneficiary wallet also used by PERS-8841.\n"
            "Linkage confidence to CUST-US-4471902: 0.91 (below the 0.95 identity-resolution floor — "
            "human confirmation required).\n")
    arts = [
        ("finding_1_ownership", "sos_filing_a1a.txt", sos, "27.4%", "Beneficial owner 27.4% > 25% CDD Rule", None),
        ("finding_2_negative_news", "negative_news_lph.txt", news, "sharing a registered agent address at 87107",
         "Shared registered-agent address", None),
        ("contradiction", "blue_sky_call_excerpt.txt", call, "$4,000 and $6,000 a month",
         "Stated inflow $4,000–6,000/month", "00:01:14"),
        ("finding_3_alias", "heisenberg_donations.txt", heis, '"Heisenberg"', "Alias observed", None),
    ]
    import io
    manifest = []
    for evid, name, text, span, label, audio in arts:
        path = f"{vol_dir}/{name}"
        # Files API upload into the UC Volume — SDK path, no CLI dependency; overwrites idempotently.
        _ws().files.upload(path, io.BytesIO(text.encode()), overwrite=True)
        start = text.index(span)
        highlights = json.dumps([{"start": start, "end": start + len(span), "label": label}])
        manifest.append((evid, name, path, hashlib.sha256(text.encode()).hexdigest(), len(text),
                         highlights, audio))
    return manifest


def main() -> None:
    global _PROFILE, CATALOG, WAREHOUSE_ID, FQ
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default="afc")
    ap.add_argument("--catalog", default=CATALOG)
    ap.add_argument("--warehouse-id", default=WAREHOUSE_ID)
    ap.add_argument("--schema-mode", default=os.environ.get("SCHEMA_MODE", "multi"))
    ap.add_argument("--demo-schema", default=os.environ.get("DEMO_SCHEMA", ""))
    args = ap.parse_args()
    os.environ["SCHEMA_MODE"] = args.schema_mode
    os.environ["DEMO_SCHEMA"] = args.demo_schema
    _PROFILE = args.profile
    # Local runs authenticate the SDK via the named CLI profile; a job cluster has ambient
    # auth (DATABRICKS_RUNTIME_VERSION set), where forcing a profile would break it.
    if _PROFILE and not os.environ.get("DATABRICKS_RUNTIME_VERSION"):
        os.environ["DATABRICKS_CONFIG_PROFILE"] = _PROFILE
    CATALOG = args.catalog
    WAREHOUSE_ID = args.warehouse_id
    FQ = f"{CATALOG}.{SCHEMA}"

    print(f"Seeding {_fqn(CATALOG, SCHEMA)} (mode={'single' if is_single() else 'multi'}) "
          f"via warehouse {WAREHOUSE_ID} · anchor={ANCHOR} · seed={SEED}\n")

    print("0 · schema + volume")
    if not is_single():
        sql(f"CREATE SCHEMA IF NOT EXISTS {FQ} COMMENT 'Scene 4 investigation demo — Bart. Self-contained.'")
    sql(f"CREATE VOLUME IF NOT EXISTS {T('evidence')} COMMENT 'Click-to-source citation artifacts.'")

    print("1 · subject identity (one-time read-only copy from live silver)")
    have = sql(f"SELECT customer_id FROM {SRC('customers_legal_entities')} "
               f"WHERE customer_id IN ('{BUS}','{NPO}')", quiet=True)
    if {r[0] for r in have} != {BUS, NPO}:
        raise SystemExit(f"live {SOURCE} missing subject legal entities — found {have}")
    sql(f"CREATE OR REPLACE TABLE {T('subject_legal_entities')} AS SELECT customer_id, legal_name, "
        f"legal_form, registered_office_address, principal_place_of_business, country_of_creation, "
        f"registration_number, lei FROM {SRC('customers_legal_entities')} "
        f"WHERE customer_id IN ('{BUS}','{NPO}')")
    sql(f"CREATE OR REPLACE TABLE {T('subject_individuals')} AS SELECT customer_id, full_name, "
        f"date_of_birth, nationalities, country_of_residence, residence_address "
        f"FROM {SRC('customers_individuals')} WHERE customer_id = '{PERS}'")

    print("2 · 14-week ramp (every txn < $9,600 CTR ceiling)")
    txns, device, phone = build_transactions()
    sql(f"CREATE OR REPLACE TABLE {T('transactions')} (transaction_id STRING, customer_id STRING, "
        f"transaction_type STRING, amount DECIMAL(12,2), currency STRING, originator_name STRING, "
        f"beneficiary_name STRING, originator_country STRING, beneficiary_country STRING, "
        f"transaction_channel STRING, event_ts TIMESTAMP, purpose_label STRING, leg_key STRING, ramp_week INT)")
    # batch inserts (≤200 rows/statement)
    for i in range(0, len(txns), 200):
        chunk = txns[i:i + 200]
        sql(f"INSERT INTO {T('transactions')} VALUES\n{values_clause(chunk)}", quiet=True)
    maxamt = sql(f"SELECT max(amount) FROM {T('transactions')}", quiet=True)[0][0]
    print(f"  {len(txns)} transactions, max {maxamt} (< {CEILING})")

    print("3 · ownership chain → BO 27.4%")
    own = [("OWN-1", "RES-04417", BUS, "PARTY-WEXLER", "Wexler Holdings LLC", "legal_entity",
            "PARTY-A1A", "A1A Car Wash LLC", "legal_entity", Decimal("62.0"), 1, bts(170)),
           ("OWN-2", "RES-04417", BUS, "PARTY-OCOTILLO", "Ocotillo Investments LLC", "legal_entity",
            "PARTY-WEXLER", "Wexler Holdings LLC", "legal_entity", Decimal("44.2"), 2, bts(170)),
           ("OWN-3", "RES-04417", BUS, "PARTY-BO", "beneficial owner", "natural_person",
            "PARTY-OCOTILLO", "Ocotillo Investments LLC", "legal_entity", Decimal("27.4"), 3, bts(170))]
    sql(f"CREATE OR REPLACE TABLE {T('ownership_structures')} (structure_id STRING, resolution_id STRING, "
        f"legal_entity_customer_id STRING, parent_party_id STRING, parent_party_name STRING, "
        f"parent_party_type STRING, child_party_id STRING, child_party_name STRING, child_party_type STRING, "
        f"ownership_percentage DECIMAL(5,2), chain_depth INT, resolved_at TIMESTAMP)")
    sql(f"INSERT INTO {T('ownership_structures')} VALUES\n{values_clause(own)}")

    print("4 · negative news + 2-hop network overlap")
    news = [("NEWS-1", "Los Pollos Hermanos Holdings LLC", "Regional fast-food group named in narcotics-proceeds probe",
             "Southwest Ledger", str(bday(120)), Decimal("0.88"),
             "Federal investigators have linked Los Pollos Hermanos Holdings LLC to a money-laundering network operating through cash-intensive businesses across New Mexico."),
            ("NEWS-2", "Los Pollos Hermanos Holdings LLC", "Shell-company ties surface in Albuquerque asset-forfeiture case",
             "Rio Grande Business Journal", str(bday(96)), Decimal("0.83"),
             "Court filings reference Los Pollos Hermanos Holdings LLC among entities sharing a registered agent address at 87107, raising questions about beneficial ownership."),
            ("NEWS-3", "Los Pollos Hermanos Holdings LLC", "Prosecutors widen laundering inquiry to affiliated LLCs",
             "Southwest Ledger", str(bday(80)), Decimal("0.79"),
             "The inquiry now spans several affiliated limited-liability companies sharing officers and addresses.")]
    sql(f"CREATE OR REPLACE TABLE {T('negative_news')} (news_id STRING, subject_name STRING, headline STRING, "
        f"source STRING, published_date STRING, relevance_score DECIMAL(4,2), article_text STRING)")
    sql(f"INSERT INTO {T('negative_news')} VALUES\n{values_clause(news)}")
    net = [("LINK-1", BUS, "A1A Car Wash LLC", "PARTY-LPH", "Los Pollos Hermanos Holdings LLC",
            "SHARED_REGISTERED_AGENT_ADDRESS", "Albuquerque, NM 87107", 1),
           ("LINK-2", BUS, "A1A Car Wash LLC", "PARTY-LPH", "Los Pollos Hermanos Holdings LLC",
            "SHARED_OFFICER", "1 natural person on both NM SoS filings", 2)]
    sql(f"CREATE OR REPLACE TABLE {T('network_links')} (link_id STRING, from_customer_id STRING, from_name STRING, "
        f"to_party_id STRING, to_name STRING, link_type STRING, detail STRING, hop INT)")
    sql(f"INSERT INTO {T('network_links')} VALUES\n{values_clause(net)}")

    print("5 · alert + case (Scene 3 → Scene 4 handoff)")
    sql(f"CREATE OR REPLACE TABLE {T('alerts')} (alert_id STRING, customer_id STRING, case_id STRING, "
        f"alert_score DECIMAL(4,2), typology_code STRING, model_version STRING, feature_snapshot_id STRING, "
        f"raised_at TIMESTAMP)")
    sql(f"INSERT INTO {T('alerts')} VALUES {values_clause([(ALERT_ID, PERS, CASE_ID, Decimal('0.94'), TYPOLOGY, 'tm_ensemble_v7', 'fs_88214', bts(169))])}")
    sql(f"CREATE OR REPLACE TABLE {T('cases')} (case_id STRING, case_type STRING, customer_id STRING, "
        f"case_priority STRING, case_status STRING, assigned_to STRING, created_at TIMESTAMP, updated_at TIMESTAMP)")
    sql(f"INSERT INTO {T('cases')} VALUES {values_clause([(CASE_ID, 'full_edd', PERS, 'high', 'open', 'L. Brandt', bts(169), bts(169))])}")

    print("6 · evidence artifacts + manifest")
    manifest = stage_evidence(device, phone)
    sql(f"CREATE OR REPLACE TABLE {T('evidence_manifest')} (evidence_id STRING, artifact_name STRING, "
        f"artifact_path STRING, sha256 STRING, length INT, highlights_json STRING, audio_offset STRING)")
    sql(f"INSERT INTO {T('evidence_manifest')} VALUES\n{values_clause(manifest)}")

    print("\n7 · validation")
    checks = {
        "subject entities = 2": sql(f"SELECT count(*) FROM {T('subject_legal_entities')}", quiet=True)[0][0],
        "every txn < ceiling": sql(f"SELECT max(amount) < {CEILING} FROM {T('transactions')}", quiet=True)[0][0],
        "BO 27.4 present": sql(f"SELECT count(*) FROM {T('ownership_structures')} WHERE ownership_percentage=27.4", quiet=True)[0][0],
        "alert 0.94 TYP-042": sql(f"SELECT count(*) FROM {T('alerts')} WHERE alert_score=0.94 AND typology_code='{TYPOLOGY}'", quiet=True)[0][0],
        "case open": sql(f"SELECT count(*) FROM {T('cases')} WHERE case_id='{CASE_ID}' AND case_status='open'", quiet=True)[0][0],
        "4 evidence artifacts": sql(f"SELECT count(*) FROM {T('evidence_manifest')}", quiet=True)[0][0],
        "3 heisenberg donations": sql(f"SELECT count(*) FROM {T('transactions')} WHERE leg_key='heisenberg_donation'", quiet=True)[0][0],
    }
    for k, v in checks.items():
        print(f"  {k}: {v}")
    print(f"\nSeed complete — {_fqn(CATALOG, SCHEMA)} ready for Scene 4.")


if __name__ == "__main__":
    main()
