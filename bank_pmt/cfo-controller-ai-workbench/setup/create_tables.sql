-- ============================================================
-- Agentic Controller Workbench (CFO) — Unity Catalog source tables
--
-- Recreates the exact table set the app reads/writes at runtime.
-- Tokens @CATALOG@ / @SCHEMA@ are substituted by setup.py (defaults:
-- serverless_stable_7wiqr3_catalog / rwa). The Lakebase/Postgres workflow
-- tables are NOT here — api.py creates those automatically on first startup.
--
-- Notes:
--  * Change-Data-Feed is enabled on reconciliation_breaks and resolved_break_kb
--    (resolved_break_kb feeds the DELTA_SYNC Vector Search index).
--  * resolved_break_kb.id is an identity column (matches production); setup.py
--    inserts every other column and lets ids regenerate.
--  * Column-level comments from production are omitted for portability; column
--    names/types/constraints are identical.
-- ============================================================

CREATE SCHEMA IF NOT EXISTS @CATALOG@.@SCHEMA@;

-- ---------- Reference / golden config (and their immutable *_seed copies) ----------

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.collateral_register (
  collateral_id STRING, asset_id STRING, value_gbp DOUBLE, haircut_pct DOUBLE,
  eligible BOOLEAN, updated_by STRING, valuation_date STRING, appraiser STRING,
  mtm_confirmed BOOLEAN, collateral_type STRING, valuation_age_days INT,
  legally_enforceable BOOLEAN, eligibility_reason STRING) USING delta;

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.collateral_register_seed (
  collateral_id STRING, asset_id STRING, value_gbp DOUBLE, haircut_pct DOUBLE,
  eligible BOOLEAN, updated_by STRING, valuation_date STRING, appraiser STRING,
  mtm_confirmed BOOLEAN, collateral_type STRING, valuation_age_days INT,
  legally_enforceable BOOLEAN, eligibility_reason STRING) USING delta;

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.counterparty_credit_status (
  counterparty STRING, performing BOOLEAN, watchlist BOOLEAN, days_past_due INT,
  last_review_date STRING, outlook STRING, lei_registration_status STRING,
  lei_last_verified STRING) USING delta;

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.counterparty_master (
  counterparty STRING, lei STRING, sector STRING, country STRING, rating STRING,
  updated_by STRING) USING delta;

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.counterparty_master_seed (
  counterparty STRING, lei STRING, sector STRING, country STRING, rating STRING,
  updated_by STRING) USING delta;

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.facility_terms (
  asset_id STRING, contractual_maturity STRING, amortization_type STRING,
  extension_option BOOLEAN, last_amendment_date STRING, amendment_note STRING,
  source_document STRING) USING delta;

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.fx_rates (
  currency STRING, rate_date STRING, rate_to_gbp DOUBLE, source STRING,
  updated_by STRING) USING delta;

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.fx_rates_seed (
  currency STRING, rate_date STRING, rate_to_gbp DOUBLE, source STRING,
  updated_by STRING) USING delta;

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.risk_weight_config (
  risk_category STRING, rating STRING, risk_weight_pct DOUBLE, exposure_class STRING,
  crr_article STRING, updated_by STRING) USING delta;

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.risk_weight_config_seed (
  risk_category STRING, rating STRING, risk_weight_pct DOUBLE, exposure_class STRING,
  crr_article STRING, updated_by STRING) USING delta;

-- ---------- Evidence tables (AI investigation tools) ----------

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.gl_entries (
  asset_id STRING, entry_date STRING, entry_type STRING, amount_gbp DOUBLE,
  narrative STRING) USING delta;

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.payment_history (
  asset_id STRING, payment_date STRING, amount_gbp DOUBLE, days_past_due INT,
  status STRING) USING delta;

-- ---------- Core GL vs Risk position snapshots ----------

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.gl_positions (
  asset_id STRING, counterparty STRING, lei STRING, sector STRING, country STRING,
  rating STRING, asset_type STRING, currency STRING, notional_local DOUBLE,
  fx_rate DOUBLE, fx_rate_date STRING, notional_gbp DOUBLE, booking_date STRING,
  maturity_date STRING, maturity_years DOUBLE, risk_category STRING,
  exposure_class STRING, risk_weight_pct DOUBLE, is_secured BOOLEAN,
  collateral_id STRING, collateral_value_gbp DOUBLE, booking_entity STRING,
  book STRING, pd_pct DOUBLE, lgd_pct DOUBLE, ead_gbp DOUBLE, rwa_amount DOUBLE)
  USING delta COMMENT 'Daily snapshot from the General Ledger (finance source of truth). One row per asset.';

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.risk_positions (
  asset_id STRING, counterparty STRING, lei STRING, sector STRING, country STRING,
  rating STRING, asset_type STRING, currency STRING, notional_local DOUBLE,
  fx_rate DOUBLE, fx_rate_date STRING, notional_gbp DOUBLE, booking_date STRING,
  maturity_date STRING, maturity_years DOUBLE, risk_category STRING,
  exposure_class STRING, risk_weight_pct DOUBLE, is_secured BOOLEAN,
  collateral_id STRING, collateral_value_gbp DOUBLE, booking_entity STRING,
  book STRING, pd_pct DOUBLE, lgd_pct DOUBLE, ead_gbp DOUBLE, rwa_amount DOUBLE)
  USING delta COMMENT 'Daily snapshot from the Risk engine (feeds regulatory capital reporting). One row per asset.';

-- ---------- Reconciliation output ----------

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.reconciliation_break_trend (
  month STRING, collateral INT, fx INT, misclass INT, crm INT, maturity INT,
  lei INT, total_rwa_excess DOUBLE)
  USING delta COMMENT 'Six-month aggregate of break counts and total RWA excess. One row per month.';

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.reconciliation_breaks (
  break_id STRING NOT NULL, asset_id STRING, counterparty STRING, lei STRING,
  sector STRING, country STRING, booking_entity STRING, book STRING, currency STRING,
  asset_type STRING, notional_gbp DOUBLE, break_type STRING, description STRING,
  gl_value STRING, risk_value STRING, gl_risk_category STRING, risk_risk_category STRING,
  gl_risk_weight DOUBLE, risk_risk_weight DOUBLE, gl_notional_gbp DOUBLE,
  risk_notional_gbp DOUBLE, rwa_current DOUBLE, rwa_correct DOUBLE, rwa_excess DOUBLE,
  default_status STRING, default_assignee STRING, resolution_path STRING,
  detected_date STRING, severity STRING, sla_days INT, days_outstanding INT,
  sla_breached BOOLEAN, audit_trail_json STRING, crm_reason STRING,
  aggregated_exposure_gbp DOUBLE, search_text STRING,
  CONSTRAINT reconciliation_breaks_pk PRIMARY KEY (break_id))
  USING delta
  COMMENT 'Output of the GL-vs-Risk reconciliation pipeline. One row per detected break, auto-resolved when the underlying mismatch disappears on the next run.'
  TBLPROPERTIES (delta.enableChangeDataFeed = true);

-- ---------- Resolution knowledge base (Vector Search source) ----------

CREATE TABLE IF NOT EXISTS @CATALOG@.@SCHEMA@.resolved_break_kb (
  id BIGINT NOT NULL GENERATED ALWAYS AS IDENTITY (START WITH 1 INCREMENT BY 1),
  source STRING, break_type STRING, asset_type STRING, counterparty STRING,
  sector STRING, country STRING, search_text STRING NOT NULL, proposed_action STRING,
  root_cause STRING, regulatory_reference STRING, rwa_recovered_gbp DOUBLE,
  severity_at_resolution STRING, source_break_id STRING, resolved_at TIMESTAMP,
  lessons_learned STRING, resolved_by STRING,
  CONSTRAINT resolved_break_kb_pk PRIMARY KEY (id))
  USING delta
  COMMENT 'Knowledge base of resolved breaks (curated playbook + live resolutions). Embedded into Vector Search for AI proposal grounding.'
  TBLPROPERTIES (delta.enableChangeDataFeed = true);
