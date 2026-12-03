# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # Derived views
# MAGIC GENERATED — current-state and handshake views. Run after the DDL + constraints notebooks.

# COMMAND ----------

dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
catalog = dbutils.widgets.get("catalog")

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.gold.v_customers_current AS
SELECT
  c.*,
  COALESCE(p.full_name, e.legal_name)                 AS display_name,
  COALESCE(p.country_of_residence, e.country_of_creation) AS risk_country,
  p.full_name, p.place_of_birth, p.date_of_birth, p.nationalities,
  p.special_status, p.national_id_number, p.residence_address, p.country_of_residence,
  e.legal_name, e.legal_form, e.registered_office_address, e.principal_place_of_business,
  e.country_of_creation, e.registration_number, e.lei,
  e.legal_representatives, e.nominee_shareholders, e.nominee_directors,
  r.risk_score, r.risk_classification, r.scored_at AS risk_scored_at
FROM {catalog}.silver.customers c
LEFT JOIN {catalog}.silver.customers_individuals p
  ON p.customer_id = c.customer_id AND c.customer_type = 'individual'   -- typed join: wrong-type satellite rows cannot leak in
LEFT JOIN {catalog}.silver.customers_legal_entities e
  ON e.customer_id = c.customer_id AND c.customer_type = 'legal_entity'
LEFT JOIN (
  SELECT customer_id, risk_score, risk_classification, scored_at,
         ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY scored_at DESC, risk_profile_id DESC) AS rn
  FROM {catalog}.gold.customer_risk_profiles
  WHERE scoring_role = 'champion'   -- the official score; shadow challenger rows never drive reads
) r ON r.customer_id = c.customer_id AND r.rn = 1;

-- Latest CDD record per customer — the ONE canonical "current CDD". The perpetual-KYC
-- job, stale-detection, and the "no open review in flight" guard all read THIS view for a single definition. Tie-break on cdd_id (a real ULID) so
-- same-day completed_at ties resolve to the genuine latest, not an arbitrary row.
--
-- ``effective_decision`` is the verdict that ACTUALLY STANDS on the customer: the human's where a reviewer
-- concluded the case, the machine's otherwise. Both are exposed because they answer different questions and
-- a reader must choose. ``cdd_decision`` is the as-found MACHINE verdict an auditor reconstructs the
-- automated decision from, and is never rewritten — the human's conclusion lives on cdd_dispositions, not on
-- the machine's row. ``effective_decision`` is what the bank's position on this customer now IS. Anything
-- asking "is this customer onboarded?" — a list-change refresh, a periodic-review cohort — must read the
-- second: a customer a reviewer cleared still reads 'review' in the first, so a filter written on it matches
-- neither the cleared nor the open branch and the customer drops silently out of every downstream sweep.
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.gold.v_cdd_current AS
SELECT * EXCEPT(rn) FROM (
  SELECT c.*,
         coalesce(d.human_decision, c.cdd_decision) AS effective_decision,
         d.disposition_outcome AS effective_decision_source,
         -- Qualified on c: the disposition join carries its own cdd_id, so an unqualified reference is
         -- ambiguous and the view will not even compile.
         ROW_NUMBER() OVER (PARTITION BY c.customer_id
                            ORDER BY c.completed_at DESC NULLS LAST, c.cdd_id DESC) AS rn
  FROM {catalog}.gold.cdd_records c
  LEFT JOIN (
    -- The latest CONCLUDING disposition per verdict. A reroute or a request for more evidence concludes
    -- nothing, so neither changes what stands; and where a senior signature follows a first-line conclusion
    -- both carry the same verdict, so taking the latest is not a choice between two answers.
    SELECT cdd_id, human_decision, disposition_outcome,
           ROW_NUMBER() OVER (PARTITION BY cdd_id
                              ORDER BY reviewed_at DESC, disposition_id DESC) AS drn
    FROM {catalog}.gold.cdd_dispositions
    WHERE disposition_outcome IN ('concur', 'override', 'senior_approval')
  ) d ON d.cdd_id = c.cdd_id AND d.drn = 1
) WHERE rn = 1;

-- Customers whose current CDD is overdue for periodic review (AMLR Art. 26 ongoing monitoring, KYC-042):
-- a completed CDD whose risk-calibrated next_review_date has passed. An in-progress review (NULL
-- next_review_date) is not stale — it is already being worked.
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.gold.v_cdd_stale AS
SELECT customer_id, cdd_id, cdd_type, cdd_decision, next_review_date, completed_at
FROM {catalog}.gold.v_cdd_current
WHERE cdd_status = 'complete' AND next_review_date IS NOT NULL
  AND next_review_date < current_date();

-- Current beneficial-owner versions + latest verification outcome (verification lives in
-- beneficial_owner_verifications — same data-vs-verification split as customer identities).
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.gold.v_beneficial_owners_current AS
SELECT b.*, v.verification_method, v.verification_outcome, v.verified_at
FROM {catalog}.gold.beneficial_owners b
LEFT JOIN (
  SELECT beneficial_owner_id, verification_method, verification_outcome, verified_at,
         ROW_NUMBER() OVER (PARTITION BY beneficial_owner_id ORDER BY verified_at DESC, verification_id DESC) AS rn
  FROM {catalog}.gold.beneficial_owner_verifications
) v ON v.beneficial_owner_id = b.beneficial_owner_id AND v.rn = 1
WHERE b.effective_to IS NULL;

-- Latest ultimate-beneficial-owner resolution per customer: pick the newest
-- resolution_id (ULIDs are time-sortable), then return ALL edges of that run.
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.gold.v_ownership_structures_current AS
SELECT u.* FROM {catalog}.gold.ownership_structures u
JOIN (
  SELECT legal_entity_customer_id, MAX(resolution_id) AS latest_resolution_id
  FROM {catalog}.gold.ownership_structures GROUP BY legal_entity_customer_id
) latest ON latest.legal_entity_customer_id = u.legal_entity_customer_id
        AND u.resolution_id = latest.latest_resolution_id;

-- Alert->case membership: derived from alerts.case_id (single source of truth).
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.gold.v_case_alerts AS
SELECT case_id, alert_id, alert_type, alert_score, typology_version_id, created_at
FROM {catalog}.gold.alerts WHERE case_id IS NOT NULL;

-- Current-state readers for effective-dated reference data.
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.reference.v_typologies_current AS
SELECT * FROM {catalog}.reference.typologies WHERE effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.reference.v_policies_current AS
SELECT * FROM {catalog}.reference.policies WHERE effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.reference.v_country_risk_current AS
SELECT * FROM {catalog}.reference.country_risk WHERE effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.reference.v_country_designations_current AS
SELECT * FROM {catalog}.reference.country_designations WHERE effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.reference.v_risk_factors_current AS
SELECT f.* FROM {catalog}.reference.risk_factors f
JOIN {catalog}.reference.risk_factor_versions v ON v.risk_factors_version = f.risk_factors_version
WHERE v.effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.reference.v_controls_quality_current AS
SELECT * FROM {catalog}.reference.controls_quality WHERE effective_to IS NULL;

-- The labelled training set a future ML risk-scoring challenger learns from. Each CHAMPION
-- score's feature snapshot is joined to the FIRST realized adverse AML outcome that followed it within
-- an observation window — a filed SAR or an adverse case disposition (file_sar / exit_relationship) on
-- the same customer. This is a VIEW, not a write path — the engine stays single-writer; labels are
-- derived from investigations/reporting output, empty until those modules run.
-- Correctness the challenger depends on:
--   * ONE adverse event per customer (the earliest) — the two sources (dispositions, SAR filings) are
--     collapsed and deduped to the first per customer, so a customer with both a file_sar disposition
--     and its linked SAR (and any amended dispositions) yields exactly one label, not fan-out.
--   * FORWARD + BOUNDED window (0, LABEL_WINDOW_DAYS] after the score — strict > prevents leakage; the
--     upper bound stops an outcome years later labelling an unrelated earlier snapshot.
--   * label_adverse=1 only when such an outcome exists in-window for THAT score; else 0.
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.gold.v_risk_training_labels AS
WITH adverse_all AS (
  SELECT c.customer_id, d.disposition_outcome AS outcome, d.approved_at AS outcome_at
  FROM {catalog}.gold.case_dispositions d
  JOIN {catalog}.gold.cases c ON c.case_id = d.case_id
  WHERE d.disposition_outcome IN ('file_sar', 'exit_relationship') AND c.customer_id IS NOT NULL
  UNION ALL
  SELECT s.customer_id, 'sar_filed' AS outcome, s.filed_at AS outcome_at
  FROM {catalog}.reporting.sar_reports s
  WHERE s.sar_status = 'filed' AND s.filed_at IS NOT NULL
),
-- earliest adverse event per customer (dedup across both sources + amended dispositions)
adverse AS (
  SELECT customer_id, outcome, outcome_at FROM (
    SELECT customer_id, outcome, outcome_at,
           ROW_NUMBER() OVER (PARTITION BY customer_id ORDER BY outcome_at ASC) AS rn
    FROM adverse_all
  ) WHERE rn = 1
)
SELECT
  p.risk_profile_id, p.customer_id, p.scored_at,
  p.segment_scored, p.nationalities_scored, p.country_of_residence_scored,
  p.product_risk_scored, p.pep_status_scored,
  p.inherent_risk, p.controls_quality, p.residual_risk, p.risk_classification,
  p.risk_factors_version, p.risk_category_weights_version, p.controls_quality_version,
  p.scoring_model_version, p.score_completeness,
  CASE WHEN a.customer_id IS NOT NULL THEN 1 ELSE 0 END AS label_adverse,
  a.outcome AS outcome_type, a.outcome_at
FROM {catalog}.gold.customer_risk_profiles p
LEFT JOIN adverse a
  ON a.customer_id = p.customer_id
  AND a.outcome_at > p.scored_at
  AND a.outcome_at <= p.scored_at + INTERVAL 540 DAYS   -- ~18-month observation horizon
WHERE p.scoring_role = 'champion';

-- List current-state views live in silver, next to the ingested lists they read.
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.silver.v_sanctions_current AS
SELECT e.* FROM {catalog}.silver.sanctions_lists e
JOIN {catalog}.silver.sanctions_list_versions v ON v.list_version = e.list_version
WHERE v.effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.silver.v_watchlists_current AS
SELECT * FROM {catalog}.silver.watchlists WHERE effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.silver.v_pep_current AS
SELECT * FROM {catalog}.silver.pep_lists WHERE effective_to IS NULL;

-- Current firm-wide risk assessment of record (governance.bwra_publications). Only approved rows are
-- ever inserted, so the standard effective_to IS NULL test = current with no approval filter needed.
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.governance.v_bwra_current AS
SELECT * FROM {catalog}.governance.bwra_publications WHERE effective_to IS NULL
""".replace("{catalog}", catalog))
