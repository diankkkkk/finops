#!/usr/bin/env python3
"""Seed the bronze subledgers, silver facts and lineage_edges — deterministic.

Ported from the bronze/silver sections of data_model/treasury_data_model.py so
it runs as plain warehouse SQL (hash-based generation over range(), fixed
SEED=42 — every rerun reproduces identical rows; every statement is
CREATE OR REPLACE, so it is safe to re-run). The gold layer is deliberately
NOT built here: gold tables and the dashboard_sections serving payloads are
owned by scripts/seed_typed_tables.py and dashboard_sections_snapshot.json,
which carry the curated story numbers.

Creates in ${TREASURY_CATALOG}.${TREASURY_SCHEMA}:
  bronze: raw_deposit_account (~347k), raw_loan (~378k), raw_security (350),
          raw_funding, raw_capital_structure
  silver: fact_deposit, fact_loan, fact_security
  lineage_edges (deterministic snapshot of the medallion's edges — the app's
          service principal reads this instead of system.access.table_lineage)

Run standalone:  python3 setup/seed_medallion.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from setup.common import sql, fq  # noqa: E402

SEED = 42

# Deposit subledger: per-segment counts + balance means tuned to ~$62.5B book,
# ~59% insured. balance = base + u*span (uniform); insured = balance <= $250k.
DEP_SPECS = [  # segment, count, base, span
    ("Retail", 300000, 20000, 180000),
    ("Small Business", 40000, 30000, 300000),
    ("Wealth", 6000, 200000, 1300000),
    ("Institutional", 700, 3000000, 24000000),
    ("Public Fund", 150, 6000000, 28000000),
    ("Brokered", 400, 2000000, 14000000),
]

# Loan subledger: per-type counts + means tuned to ~$49B.
LOAN_SPECS = [  # type, count, base, span, float_prob, base_yield, risk_weight
    ("CRE", 1300, 2000000, 20000000, 0.45, 6.9, 100),
    ("C&I", 2500, 1000000, 8000000, 0.62, 7.1, 100),
    ("Resi mortgage", 30000, 120000, 500000, 0.22, 5.4, 50),
    ("Auto", 120000, 12000, 50000, 0.05, 7.4, 100),
    ("HELOC", 24000, 25000, 180000, 0.88, 8.2, 75),
    ("Consumer / card", 200000, 3000, 25000, 0.35, 9.5, 100),
]

# The medallion's edges, seeded deterministically (system.access.table_lineage
# only materializes after queries run, with lag — a fresh workspace needs the
# app's lineage story on day one).
LINEAGE_EDGES = [  # source_table, target_table, source_layer
    ("raw_deposit_account", "fact_deposit", "bronze"),
    ("raw_loan", "fact_loan", "bronze"),
    ("raw_security", "fact_security", "bronze"),
    ("fact_deposit", "deposit_stability", "silver"),
    ("fact_deposit", "funding_mix", "silver"),
    ("raw_funding", "funding_mix", "bronze"),
    ("fact_loan", "loan_portfolio", "silver"),
    ("fact_deposit", "nii_sensitivity", "silver"),
    ("fact_loan", "nii_sensitivity", "silver"),
    ("fact_loan", "rwa_by_type", "silver"),
    ("fact_security", "rwa_by_type", "silver"),
    ("fact_deposit", "reg_capital_metrics", "silver"),
    ("fact_loan", "reg_capital_metrics", "silver"),
    ("fact_security", "reg_capital_metrics", "silver"),
    ("raw_capital_structure", "reg_capital_metrics", "bronze"),
    ("rwa_by_type", "reg_capital_metrics", "gold"),
    ("reg_capital_metrics", "alco_limits", "gold"),
    ("reg_capital_metrics", "ccar_projection", "gold"),
]


def _seed_bronze(FQ):
    dep_sel = []
    for si, (seg, cnt, base, span) in enumerate(DEP_SPECS):
        prod = ("CASE WHEN r2<0.4 THEN 'MMDA' WHEN r2<0.7 THEN 'CD' ELSE 'NIB Checking' END"
                if seg in ("Institutional", "Public Fund", "Brokered")
                else "CASE WHEN r2<0.35 THEN 'NIB Checking' WHEN r2<0.7 THEN 'Savings' WHEN r2<0.9 THEN 'MMDA' ELSE 'CD' END")
        op = "true" if seg == "Retail" else "(r4 < 0.35)"
        dep_sel.append(f"""
          SELECT concat('DEP-{si}-', lpad(cast(id as string),7,'0')) AS account_id, '{seg}' AS segment,
            prod AS product, round({base} + r3*{span}, 2) AS balance,
            {op} AS is_operational, (r4 < 0.78) AS is_core,
            round(CASE prod WHEN 'CD' THEN 3.8 + r2*0.9 WHEN 'MMDA' THEN 2.4 + r2*0.8
                            WHEN 'Savings' THEN 1.2 + r2*0.6 ELSE 0.05 END, 2) AS rate_pct
          FROM (SELECT id, r2, r3, r4, {prod} AS prod FROM (
                  SELECT id,
                    (pmod(hash(id, {SEED}, {si}, 2),100000)/100000.0) AS r2,
                    (pmod(hash(id, {SEED}, {si}, 3),100000)/100000.0) AS r3,
                    (pmod(hash(id, {SEED}, {si}, 4),100000)/100000.0) AS r4
                  FROM range({cnt})))""")
    sql(f"CREATE OR REPLACE TABLE {FQ}.raw_deposit_account AS " + " UNION ALL ".join(dep_sel))
    print("  raw_deposit_account seeded")

    loan_sel = []
    for li, (lt, cnt, base, span, fp, yld, rw) in enumerate(LOAN_SPECS):
        loan_sel.append(f"""
          SELECT concat('LN-{li}-', lpad(cast(id as string),7,'0')) AS loan_id, '{lt}' AS loan_type,
            round({base} + r2*{span}, 2) AS balance, (r3 < {fp}) AS is_floating,
            round({yld} + r2*0.6, 2) AS yield_pct, {rw} AS risk_weight_pct
          FROM (SELECT id,
                  (pmod(hash(id, {SEED}, {li}, 12),100000)/100000.0) AS r2,
                  (pmod(hash(id, {SEED}, {li}, 13),100000)/100000.0) AS r3
                FROM range({cnt}))""")
    sql(f"CREATE OR REPLACE TABLE {FQ}.raw_loan AS " + " UNION ALL ".join(loan_sel))
    print("  raw_loan seeded")

    sql(f"""CREATE OR REPLACE TABLE {FQ}.raw_security AS
    SELECT concat('SEC-', lpad(cast(id as string),4,'0')) AS security_id,
      CASE WHEN a < 0.5 THEN 'UST' WHEN a < 0.75 THEN 'Agency MBS' WHEN a < 0.9 THEN 'Municipal' ELSE 'Corporate' END AS asset_class,
      CASE WHEN a < 0.5 THEN 'L1' WHEN a < 0.75 THEN 'L2A' ELSE 'L2B' END AS hqla_level,
      round(3000000 + pow(b,2) * 140000000, 2) AS market_value
    FROM (SELECT id,
            (pmod(hash(id, {SEED}, 21), 100000)/100000.0) AS a,
            (pmod(hash(id, {SEED}, 22), 100000)/100000.0) AS b
          FROM range(350))""")
    print("  raw_security seeded")

    sql(f"""CREATE OR REPLACE TABLE {FQ}.raw_funding AS
    SELECT * FROM VALUES
      ('FHLB advances', 4.5, 4.65), ('Brokered deposits', 2.4, 4.85),
      ('Repo', 3.0, 4.55), ('Senior debt', 2.0, 5.10)
      AS t(funding_source, balance_b, rate_pct)""")
    sql(f"""CREATE OR REPLACE TABLE {FQ}.raw_capital_structure AS
    SELECT * FROM VALUES (6.9, 0.6, 0.9, 3.20, 6.5)
      AS t(cet1_capital_b, at1_b, tier2_b, fed_balance_b, cash_total_b)""")
    print("  raw_funding + raw_capital_structure seeded")


def _seed_silver(FQ):
    sql(f"""CREATE OR REPLACE TABLE {FQ}.fact_deposit AS
    SELECT account_id, segment, product, balance, (balance <= 250000) AS is_insured,
           is_operational, is_core, rate_pct FROM {FQ}.raw_deposit_account""")
    sql(f"CREATE OR REPLACE TABLE {FQ}.fact_loan AS SELECT * FROM {FQ}.raw_loan")
    # L2B calibrated ×1.028 so the post-haircut ledger foots to the HQLA panel
    # (Level 1 $8.4B / L2A $3.2B / L2B $2.2B = the $13.8B tile).
    sql(f"""CREATE OR REPLACE TABLE {FQ}.fact_security AS
    SELECT security_id, asset_class, hqla_level,
           round(market_value * CASE WHEN hqla_level = 'L2B' THEN 1.028 ELSE 1.0 END, 2) AS market_value,
           CASE hqla_level WHEN 'L1' THEN 1.0 WHEN 'L2A' THEN 0.85 ELSE 0.50 END AS hqla_factor
    FROM {FQ}.raw_security""")
    print("  fact_deposit + fact_loan + fact_security seeded")


def _seed_lineage(FQ):
    sql(f"""CREATE OR REPLACE TABLE {FQ}.lineage_edges (
      source_table STRING, source_table_full_name STRING, target_table STRING, source_layer STRING
    ) COMMENT 'Medallion lineage edges the app renders (governed snapshot; the app SP has no system.access grant)'""")
    rows = ",".join("('%s','%s.%s','%s','%s')" % (s, FQ, s, t, layer)
                    for s, t, layer in LINEAGE_EDGES)
    sql(f"INSERT INTO {FQ}.lineage_edges VALUES {rows}")
    print("  lineage_edges seeded (%d edges)" % len(LINEAGE_EDGES))


def _verify(FQ):
    dep = sql(f"""SELECT round(sum(balance)/1e9,2),
                         round(100*sum(CASE WHEN is_insured THEN balance ELSE 0 END)/sum(balance),1),
                         count(*) FROM {FQ}.fact_deposit""")[0]
    loan = sql(f"SELECT round(sum(balance)/1e9,2), count(*) FROM {FQ}.fact_loan")[0]
    hqla = sql(f"""SELECT round(sum(market_value*hqla_factor)/1e9,2),
                          round(sum(CASE WHEN hqla_level='L2B' THEN market_value*hqla_factor ELSE 0 END)/1e9,2)
                   FROM {FQ}.fact_security""")[0]
    print("  verify: deposits $%sB / %s%% insured (%s accts) | loans $%sB (%s) | HQLA post-haircut $%sB (L2B $%sB)"
          % (dep[0], dep[1], dep[2], loan[0], loan[1], hqla[0], hqla[1]))
    assert abs(float(dep[0]) - 62.48) < 0.3, "fact_deposit total drifted: %s" % dep[0]
    assert abs(float(dep[1]) - 59.4) < 0.3, "insured %% drifted: %s" % dep[1]
    assert abs(float(loan[0]) - 49.18) < 0.3, "fact_loan total drifted: %s" % loan[0]
    assert abs(float(hqla[0]) - 13.84) < 0.1, "HQLA post-haircut drifted: %s" % hqla[0]


def main():
    FQ = fq()
    print("seeding medallion (bronze/silver/lineage) in %s ..." % FQ)
    _seed_bronze(FQ)
    _seed_silver(FQ)
    _seed_lineage(FQ)
    _verify(FQ)
    print("medallion DONE")


if __name__ == "__main__":
    main()
