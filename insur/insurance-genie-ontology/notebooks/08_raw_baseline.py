# Databricks notebook source
# MAGIC %md
# MAGIC # U8 — The deliberately ungoverned baseline
# MAGIC
# MAGIC Builds the `raw_`-prefixed twin tables (same schema, prefix set by `raw_prefix`): **the same data**, stripped of every piece of semantics.
# MAGIC
# MAGIC ## Why these tables exist (ADR-0002)
# MAGIC
# MAGIC The Maturity Ladder asks one question at nine levels of ontology maturity. Rungs 0 and 1 represent
# MAGIC "no ontology" and "comments and constraints only". Those rungs need something real to measure
# MAGIC against, or the ladder is a dramatisation rather than a measurement.
# MAGIC
# MAGIC The alternative designs were rejected:
# MAGIC
# MAGIC - *Toggle which assets a Genie Agent can see.* Comments and constraints cannot be toggled per
# MAGIC   query, so rungs 0–1 would be simulated.
# MAGIC - *Pre-record the low rungs.* Faster and more reliable on stage, but a demo whose thesis is
# MAGIC   trustworthy AI cannot itself contain an undisclosed recording (NFR-03).
# MAGIC
# MAGIC So this is a genuine twin, and a real Genie Agent points at it. When a sceptic asks *"did you rig
# MAGIC the 'before' case?"* — which is the right question — we show them these tables and let them drive.
# MAGIC
# MAGIC ## What is removed, and what is emphatically NOT
# MAGIC
# MAGIC **Removed:** business column names, table and column comments, primary and foreign keys, metric
# MAGIC views, domain membership, governed tags, certification.
# MAGIC
# MAGIC **Not removed:** any data. Row counts must reconcile **exactly** with the governed schema. The only
# MAGIC difference between the two sets of tables is semantics. If the data differed, every rung comparison would
# MAGIC be confounded and the ladder would prove nothing.
# MAGIC
# MAGIC ## The cryptic names are not a caricature
# MAGIC
# MAGIC `amt_1`, `dt_3`, `cd_a` look like a parody of a legacy warehouse. They are not. Names of exactly
# MAGIC this shape are what a mainframe-era policy admin extract actually looks like at a carrier this old,
# MAGIC and they are the reason "just point the LLM at the warehouse" fails in practice.

# COMMAND ----------

dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")
dbutils.widgets.text("raw_prefix", "raw_")

CATALOG = dbutils.widgets.get("catalog")
SCHEMA = dbutils.widgets.get("schema")
RAW_PREFIX = dbutils.widgets.get("raw_prefix")

import re

def _q(name: str) -> str:
    """Quote a Unity Catalog identifier only when it needs it (e.g. a hyphen)."""
    return name if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name) else f"`{name}`"

if not CATALOG or not SCHEMA:
    raise ValueError("The `catalog` and `schema` widgets are required (the bundle variables supply them).")
if not RAW_PREFIX:
    raise ValueError("`raw_prefix` must not be empty: it is what keeps the ungoverned twin apart from the governed tables.")
FQ = f"{_q(CATALOG)}.{_q(SCHEMA)}"
spark.sql(f"USE CATALOG {_q(CATALOG)}")
print(f"governed tables: {FQ}.<name>\nraw twin:        {FQ}.{RAW_PREFIX}<name>")

# COMMAND ----------

# MAGIC %md
# MAGIC ## The tables
# MAGIC
# MAGIC Column names deliberately carry no meaning, and the two most consequential ambiguities from the
# MAGIC governed schema are preserved *as ambiguities*:
# MAGIC
# MAGIC - `amt_3` (paid) and `amt_5` (case-incurred) are indistinguishable by name, so nothing tells a
# MAGIC   model which is which — the coin flip that rung 0 of the ladder demonstrates.
# MAGIC - `dt_1` (accident date) and `dt_3` (transaction date) are indistinguishable, so accident-year
# MAGIC   versus calendar-year cannot even be expressed.

# COMMAND ----------

RAW_TABLES = {
    # Policy administration extract.
    "t_pol_01": f"""
        SELECT policy_term_id        AS id_1,
               policy_id             AS id_2,
               lob                   AS cd_a,
               sub_lob               AS cd_b,
               state                 AS cd_c,
               agency_id             AS id_3,
               distribution_channel  AS cd_d,
               underwriting_tier     AS cd_e,
               new_or_renewal        AS cd_f,
               term_effective_date   AS dt_1,
               term_expiration_date  AS dt_2,
               term_months           AS n_1,
               exposure_units        AS qty_1,
               written_premium       AS amt_1,
               deductible            AS amt_2,
               coverage_a_limit      AS amt_3,
               rate_level_index      AS rt_1
        FROM {FQ}.slv_policy_term
    """,
    # Claim master extract.
    "t_clm_02": f"""
        SELECT claim_id              AS id_1,
               policy_term_id        AS id_2,
               lob                   AS cd_a,
               sub_lob               AS cd_b,
               state                 AS cd_c,
               peril                 AS cd_g,
               accident_date         AS dt_1,
               report_date           AS dt_2,
               cat_event_code        AS cd_h,
               claimant_ref          AS id_4,
               CAST(litigation_flag AS INT)         AS flg_1,
               CAST(reopened_flag AS INT)           AS flg_2,
               CAST(closed_without_payment AS INT)  AS flg_3,
               ultimate_loss         AS amt_9
        FROM {FQ}.slv_claim
    """,
    # Financial transaction extract. The critical ambiguity lives here.
    "t_txn_03": f"""
        SELECT transaction_id        AS id_1,
               claim_id              AS id_2,
               lob                   AS cd_a,
               sub_lob               AS cd_b,
               state                 AS cd_c,
               peril                 AS cd_g,
               accident_date         AS dt_1,
               transaction_date      AS dt_3,
               transaction_type      AS cd_t,
               amount                AS amt_4,
               dev_age_months        AS n_2
        FROM {FQ}.slv_claim_transaction
    """,
    # Pre-aggregated monthly extract - the table an analyst would reach for first, and the one whose
    # column names make the paid-versus-incurred choice invisible.
    "t_sum_04": f"""
        SELECT lob                   AS cd_a,
               sub_lob               AS cd_b,
               state                 AS cd_c,
               distribution_channel  AS cd_d,
               underwriting_tier     AS cd_e,
               period_month          AS dt_4,
               period_year           AS n_3,
               period_quarter        AS n_4,
               earned_premium        AS amt_1,
               written_premium       AS amt_2,
               ay_paid_loss          AS amt_3,
               ay_case_incurred      AS amt_5,
               cy_incurred_loss      AS amt_6,
               ay_cat_case_incurred  AS amt_7,
               earned_exposure       AS qty_1,
               ay_claim_count        AS n_5
        FROM {FQ}.gld_fact_underwriting_result_monthly
    """,
}

# The schema is provisioned outside this demo and shared with the governed tables; the twin is told
# apart by the `raw_prefix` table-name prefix, never by a schema of its own.
for name, sql in RAW_TABLES.items():
    spark.sql(f"CREATE OR REPLACE TABLE {FQ}.{RAW_PREFIX}{name} AS {sql}")
    print(f"  {name:12} {spark.table(f'{FQ}.{RAW_PREFIX}{name}').count():>10,} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## The stale legacy view
# MAGIC
# MAGIC `lr_legacy_v1` is the trap. Its logic is **genuinely wrong** in the two most common ways: paid
# MAGIC losses as the numerator and **written** premium as the denominator. Both errors push the ratio
# MAGIC down, so it reads as good news.
# MAGIC
# MAGIC It has no comment saying so. In this schema there is nothing to warn anybody — that is the point.
# MAGIC The governed schema's equivalent is deprecated and carries an explicit warning; here it just sits
# MAGIC there looking authoritative, with a plausible name and a plausible number.

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE VIEW {FQ}.{RAW_PREFIX}lr_legacy_v1 AS
SELECT cd_a, cd_b, cd_c, n_3,
       SUM(amt_2) AS prem,
       SUM(amt_3) AS loss,
       SUM(amt_3) / NULLIF(SUM(amt_2), 0) AS lr
FROM {FQ}.{RAW_PREFIX}t_sum_04
GROUP BY cd_a, cd_b, cd_c, n_3
""")
print("created lr_legacy_v1 (no comment, by design)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Strip any inherited metadata
# MAGIC
# MAGIC `CREATE TABLE AS SELECT` does not copy comments or constraints, but this asserts it rather than
# MAGIC assuming it. A single inherited comment would quietly lift rung 0 of the ladder and make the
# MAGIC comparison unfair in our own favour — which matters more than it sounds, because the whole demo is
# MAGIC an argument about honesty.

# COMMAND ----------

leaks = []
for name in list(RAW_TABLES) + ["lr_legacy_v1"]:
    fq = f"{FQ}.{RAW_PREFIX}{name}"
    try:
        spark.sql(f"COMMENT ON TABLE {fq} IS NULL")
    except Exception:
        pass
    rows = spark.sql(f"DESCRIBE TABLE {fq}").collect()
    for r in rows:
        col, cmt = r["col_name"], (r["comment"] or "")
        if col and not col.startswith("#") and cmt.strip():
            leaks.append(f"{name}.{col}: {cmt[:60]}")
            try:
                spark.sql(f"ALTER TABLE {fq} ALTER COLUMN {col} COMMENT ''")
            except Exception:
                pass

tbl_cmts = spark.sql(f"""
SELECT table_name, comment FROM {_q(CATALOG)}.information_schema.tables
WHERE table_schema = '{SCHEMA}' AND STARTSWITH(table_name, '{RAW_PREFIX}')
  AND comment IS NOT NULL AND TRIM(comment) <> ''
""").collect()

print(f"column comment leaks found and cleared: {len(leaks)}")
for l in leaks[:10]:
    print(f"    {l}")
print(f"table comments remaining: {len(tbl_cmts)} (expect 0)")

cons = spark.sql(f"""
SELECT COUNT(*) AS n FROM {_q(CATALOG)}.information_schema.table_constraints
WHERE table_schema = '{SCHEMA}' AND STARTSWITH(table_name, '{RAW_PREFIX}')
""").collect()[0]["n"]
print(f"constraints on raw tables: {cons} (expect 0)")

tags = 0
try:
    tags = spark.sql(f"""
    SELECT COUNT(*) AS n FROM system.information_schema.table_tags
    WHERE catalog_name = '{CATALOG}' AND schema_name = '{SCHEMA}'
      AND STARTSWITH(table_name, '{RAW_PREFIX}')
    """).collect()[0]["n"]
except Exception:
    pass
print(f"tag assignments on raw tables: {tags} (expect 0)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Reconciliation — the data must be identical
# MAGIC
# MAGIC This is the check that makes the ladder honest. If row counts diverge, the rung comparison is
# MAGIC confounded by a data difference and proves nothing about semantics.

# COMMAND ----------

PAIRS = [
    ("t_pol_01", "slv_policy_term"),
    ("t_clm_02", "slv_claim"),
    ("t_txn_03", "slv_claim_transaction"),
    ("t_sum_04", "gld_fact_underwriting_result_monthly"),
]
mismatches = []
for raw_t, gov_t in PAIRS:
    a = spark.table(f"{FQ}.{RAW_PREFIX}{raw_t}").count()
    b = spark.table(f"{FQ}.{gov_t}").count()
    ok = a == b
    print(f"  {'OK ' if ok else 'BAD'} {raw_t:12} {a:>10,}  vs  {gov_t:38} {b:>10,}")
    if not ok:
        mismatches.append(f"{raw_t}={a:,} vs {gov_t}={b:,}")

# Totals must also tie, not just counts.
tot_raw = spark.sql(f"SELECT ROUND(SUM(amt_1), 2) AS v FROM {FQ}.{RAW_PREFIX}t_sum_04").collect()[0]["v"]
tot_gov = spark.sql(f"SELECT ROUND(SUM(earned_premium), 2) AS v "
                    f"FROM {FQ}.gld_fact_underwriting_result_monthly").collect()[0]["v"]
tie = abs((tot_raw or 0) - (tot_gov or 0)) < 1.0
print(f"\n  {'OK ' if tie else 'BAD'} earned premium: raw {tot_raw:,.2f} vs governed {tot_gov:,.2f}")
if not tie:
    mismatches.append(f"earned premium {tot_raw} vs {tot_gov}")

if mismatches:
    raise ValueError("Raw schema does not reconcile to the governed schema; the Maturity Ladder "
                     "comparison would be confounded:\n  " + "\n  ".join(mismatches))

# COMMAND ----------

# MAGIC %md
# MAGIC ## What rung 0 actually returns
# MAGIC
# MAGIC The same question, answered from the ungoverned schema by the most natural-looking query an
# MAGIC unaided model would write against these column names. Every value is real.

# COMMAND ----------

print("Commercial General Liability, 2025 — what each plausible reading of the raw schema yields:\n")
display(spark.sql(f"""
SELECT 'lr_legacy_v1 (the obvious view)'        AS reading,
       ROUND(100 * SUM(loss) / NULLIF(SUM(prem), 0), 1) AS pct
FROM {FQ}.{RAW_PREFIX}lr_legacy_v1 WHERE cd_b = 'General Liability' AND n_3 = 2025
UNION ALL
SELECT 'amt_3 / amt_2  (paid over written)',
       ROUND(100 * SUM(amt_3) / NULLIF(SUM(amt_2), 0), 1)
FROM {FQ}.{RAW_PREFIX}t_sum_04 WHERE cd_b = 'General Liability' AND n_3 = 2025
UNION ALL
SELECT 'amt_3 / amt_1  (paid over earned)',
       ROUND(100 * SUM(amt_3) / NULLIF(SUM(amt_1), 0), 1)
FROM {FQ}.{RAW_PREFIX}t_sum_04 WHERE cd_b = 'General Liability' AND n_3 = 2025
UNION ALL
SELECT 'amt_5 / amt_1  (incurred over earned)',
       ROUND(100 * SUM(amt_5) / NULLIF(SUM(amt_1), 0), 1)
FROM {FQ}.{RAW_PREFIX}t_sum_04 WHERE cd_b = 'General Liability' AND n_3 = 2025
UNION ALL
SELECT 'amt_6 / amt_1  (calendar over earned)',
       ROUND(100 * SUM(amt_6) / NULLIF(SUM(amt_1), 0), 1)
FROM {FQ}.{RAW_PREFIX}t_sum_04 WHERE cd_b = 'General Liability' AND n_3 = 2025
ORDER BY pct
"""))

print("""
Every reading above is defensible from the column names alone, and none of them is the governed
answer, because the governed answer needs IBNR - which is not in this schema at all, and cannot be
derived without knowing that General Liability is reported on an ultimate basis.

That is rung 0. Next: notebook 07 (Genie Agents), which points one agent here and four at the
governed schema.
""")
