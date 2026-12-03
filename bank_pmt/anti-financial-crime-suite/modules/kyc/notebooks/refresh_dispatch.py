# Databricks notebook source
# MAGIC %md
# MAGIC # KYC — event-driven refresh dispatcher (KYC-040, AMLR Art. 26)
# MAGIC ONE job, table-update triggered on ALL the tables that carry a CDD-relevant change. When any of
# MAGIC them commits, this runs, reads which table(s) fired (`{{job.trigger.table_update.updated_tables}}`),
# MAGIC derives the affected COHORT from each fired table's delta, unions them, and runs the SAME CDD the
# MAGIC batch uses over that cohort via `refresh_cohort` (re-screen all lists → decide → write). No
# MAGIC per-trigger verdict logic and no per-list job: the trigger picks WHO, the CDD decides WHAT.
# MAGIC
# MAGIC Tables watched → how the cohort is derived from each:
# MAGIC   * `customer_risk_profiles`  → customers whose champion tier moved past what their current CDD used
# MAGIC   * `customers_individuals` / `customers_legal_entities` → customers whose scored attributes drifted
# MAGIC     (residence/creation country or nationalities ≠ the baseline the score used) — RESCORE these
# MAGIC   * `sanctions_lists` / `pep_lists` / `watchlists` → customers matching a
# MAGIC     newly-added list entry (delta ⨝ book, one pass)
# MAGIC
# MAGIC Onboard-exclusion is automatic (a fresh customer's current attrs == its scored baseline → no drift;
# MAGIC and it isn't newly-list-matched). Manual/backfill runs with no `updated_tables` process ALL sources.
# MAGIC Fail-closed: an error raises (the job goes red); the customers stay detectable next run.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.text("kyc_schema", "gold", "Schema holding the KYC UC functions")
dbutils.widgets.text("updated_tables", "", "Comma-sep tables that fired the trigger (job param)")
# The model the compliance gate judges each refreshed case's evidence with, and the warehouse the
# agent's evidence checks execute on — the same as the onboarding batch uses.
dbutils.widgets.text("compliance_endpoint", "databricks-claude-sonnet-4-5", "Compliance gate endpoint")
dbutils.widgets.text("warehouse_name", "AFC Suite KYC warehouse", "SQL warehouse for evidence checks")
# Where the review traces land, for the Agent Ledger to extract from.
dbutils.widgets.text("batch_mlflow_experiment", "", "MLflow experiment for the headless traces")
dbutils.widgets.text("trace_schema", "audit", "UC schema holding the trace tables")
dbutils.widgets.text("batch_trace_table_prefix", "kyc_batch", "Table prefix for the headless traces")
# The Lakebase instance holding the reviewer's work list and the LangGraph checkpoints.
dbutils.widgets.text("lakebase_instance", "kyc-onboarding-db", "Lakebase instance for the review queue")
catalog = dbutils.widgets.get("catalog")
kyc_schema = dbutils.widgets.get("kyc_schema")
updated_raw = dbutils.widgets.get("updated_tables")

import os
os.environ["KYC_COMPLIANCE_ENDPOINT"] = dbutils.widgets.get("compliance_endpoint")
os.environ["DATABRICKS_WAREHOUSE_NAME"] = dbutils.widgets.get("warehouse_name")
os.environ["CATALOG"] = catalog
os.environ["KYC_SCHEMA"] = kyc_schema
# The headless runs trace to their OWN experiment and trace tables: MLflow 3 links an experiment to one
# UC trace location permanently, so they cannot share the intake app's. The Agent Ledger reads both.
os.environ["KYC_BATCH_MLFLOW_EXPERIMENT"] = dbutils.widgets.get("batch_mlflow_experiment")
os.environ["KYC_TRACE_SCHEMA"] = dbutils.widgets.get("trace_schema")
os.environ["KYC_BATCH_TRACE_TABLE_PREFIX"] = dbutils.widgets.get("batch_trace_table_prefix")
# Where the reviewer's work list and the LangGraph checkpoints live. A re-review that escalates is queued
# there and its human-review step suspended, so a reviewer's decision resumes the same graph and the ledger
# shows one journey. A run without it still decides every case, and says loudly that none reached a reviewer.
os.environ["LAKEBASE_INSTANCE_NAME"] = dbutils.widgets.get("lakebase_instance")

from kyc.orchestration.refresh_cohort import refresh_cohort

# Which sources fired. Robust to what the trigger param resolves to: on a table-update run it carries
# the fired table name(s); on a MANUAL run the `{{job.trigger...}}` reference resolves to empty / a
# literal placeholder / "null" — none of which name a real table. So: a source fired if its table NAME
# (last path segment) is a substring of updated_tables; and if NONE of the known tables is named at all
# (manual / unresolved), treat it as a full manual run over ALL sources. This never mis-reads the
# placeholder as a table, and never silently no-ops a manual run.
_ALL = ("customer_risk_profiles", "customers_individuals", "customers_legal_entities",
        "sanctions_lists", "pep_lists", "watchlists")
raw = (updated_raw or "").lower()
named = {t for t in _ALL if t in raw}
manual = not named               # nothing recognisable named → manual/unresolved → all sources
def _fired(name):
    return manual or (name in named)

risk_fired = _fired("customer_risk_profiles")
cust_fired = _fired("customers_individuals") or _fired("customers_legal_entities")
list_fired = any(_fired(t) for t in ("sanctions_lists", "pep_lists", "watchlists"))
print(f"updated_tables raw={updated_raw!r} named={sorted(named) or 'ALL (manual)'} "
      f"→ risk={risk_fired} customer={cust_fired} list={list_fired}")

# COMMAND ----------
# Build the affected cohort from each fired source as a set of customer_ids, then UNION. Each is a delta
# query (never a whole-book scan). The cohort view carries the v_customers_current columns refresh_cohort
# reads. `_needs_rescore` = did a scoring INPUT change (only the customer-attribute source moves inputs).
cohort_selects = []

if risk_fired:
    # tier moved past what the current CDD pinned (rule 6: compare to the profile the last decision used)
    cohort_selects.append(f"""
        SELECT v.customer_id
        FROM {catalog}.gold.v_customers_current v
        JOIN (SELECT customer_id, risk_classification AS champ_tier, scored_at,
                     ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY scored_at DESC, risk_profile_id DESC) rn
              FROM {catalog}.gold.customer_risk_profiles WHERE scoring_role='champion') ch
          ON ch.customer_id=v.customer_id AND ch.rn=1
        JOIN (SELECT c.customer_id, p.risk_classification AS cdd_tier, c.completed_at
              FROM {catalog}.gold.v_cdd_current c
              LEFT JOIN {catalog}.gold.customer_risk_profiles p ON p.risk_profile_id=c.trigger_risk_profile_id) cc
          ON cc.customer_id=v.customer_id
        WHERE ch.scored_at > cc.completed_at AND NOT (ch.champ_tier <=> cc.cdd_tier)
    """)

if cust_fired:
    # current scored attributes drifted from the baseline the champion score used (contract-mandated diff)
    cohort_selects.append(f"""
        SELECT v.customer_id
        FROM {catalog}.gold.v_customers_current v
        JOIN (SELECT customer_id, country_of_residence_scored, nationalities_scored,
                     ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY scored_at DESC, risk_profile_id DESC) rn
              FROM {catalog}.gold.customer_risk_profiles WHERE scoring_role='champion') ch
          ON ch.customer_id=v.customer_id AND ch.rn=1
        WHERE NOT (v.risk_country <=> ch.country_of_residence_scored)
           OR NOT (sort_array(coalesce(v.nationalities,array())) <=> sort_array(coalesce(ch.nationalities_scored,array())))
    """)

if list_fired:
    # Customers whose name matches a designation ADDED since the prior list version.
    # Delta per source (current open version minus the version it superseded), matched to the book.
    # Exact match here; fuzzy-at-scale is Module 2's screening engine.
    cohort_selects.append(f"""
        SELECT v.customer_id
        FROM {catalog}.gold.v_customers_current v
        JOIN {catalog}.gold.v_cdd_current cc ON cc.customer_id=v.customer_id
        JOIN (
          WITH cur AS (SELECT list_source, list_version FROM {catalog}.silver.sanctions_list_versions WHERE effective_to IS NULL),
               prior AS (SELECT list_source, list_version,
                                ROW_NUMBER() OVER (PARTITION BY list_source ORDER BY effective_to DESC) rn
                         FROM {catalog}.silver.sanctions_list_versions WHERE effective_to IS NOT NULL)
          SELECT DISTINCT s.designated_name
          FROM cur JOIN {catalog}.silver.sanctions_lists s ON s.list_version=cur.list_version
          LEFT JOIN prior ON prior.list_source=cur.list_source AND prior.rn=1
          WHERE NOT EXISTS (SELECT 1 FROM {catalog}.silver.sanctions_lists p
                            WHERE p.list_version=prior.list_version
                              AND lower(p.designated_name)=lower(s.designated_name))
        ) d ON lower(v.display_name)=lower(d.designated_name)
        -- A cleared customer is the obvious case: they are onboarded, and a designation changes that. An
        -- OPEN review matters as much — the reviewer is assessing the file as it stood BEFORE the
        -- designation, so leaving them out means nobody tells the person deciding that the party in front of
        -- them is now designated. Rejected and failed customers are excluded: there is no relationship to
        -- revisit.
        --
        -- Read on effective_decision, the verdict that actually STANDS. cdd_decision is the machine's
        -- as-found verdict and is never rewritten, so a customer a reviewer cleared still reads 'review'
        -- there — matching neither branch below, and dropping out of every list-change refresh for good.
        WHERE (cc.cdd_status='complete' AND cc.effective_decision='clear')
           OR cc.cdd_status='in_progress'
    """)

if not cohort_selects:
    dbutils.notebook.exit("refreshed=0 (no relevant source fired)")

spark.sql(f"""
    CREATE OR REPLACE TEMP VIEW kyc_event_cohort AS
    SELECT v.customer_id, v.customer_type, v.segment, v.display_name, v.risk_country, v.risk_classification
    FROM {catalog}.gold.v_customers_current v
    JOIN (SELECT DISTINCT customer_id FROM ({" UNION ".join(cohort_selects)})) ids
      ON ids.customer_id = v.customer_id
""")
n = spark.table("kyc_event_cohort").count()
print(f"{n} affected customer(s) across the fired source(s)")

# COMMAND ----------
if n == 0:
    dbutils.notebook.exit("refreshed=0 (no affected customers)")   # deterministic no-op

# Re-score only if a scoring INPUT changed (the customer-attribute source). A risk-tier move already
# has a fresh score; a list update is not a scoring input. The re-screen + decide always run.
result = refresh_cohort(
    spark, catalog, "kyc_event_cohort",
    cdd_trigger_type="event_driven", score_trigger_type="manual",
    rescore_reason="Event-driven refresh (AMLR Art. 26 ongoing monitoring)",
    rescore=cust_fired,
    # A designation is a fact an open review cannot have seen, and the reviewer must decide on it rather
    # than on the file as it stood without it — so a list change supersedes an open review instead of
    # skipping the customer. A tier move or an attribute change does not: the open review will reach the
    # same place, and interrupting a reviewer mid-assessment for it would discard their work for nothing.
    supersede_open_reviews=list_fired,
    kyc_schema=kyc_schema)
print(f"event refresh: cohort={result['cohort']} decisions={result['decisions']}")

# COMMAND ----------
dbutils.notebook.exit(f"refreshed={result['cohort']} decisions={result['decisions']}")
