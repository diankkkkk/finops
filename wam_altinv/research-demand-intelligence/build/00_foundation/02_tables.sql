-- ACME AI Demo Suite — Phase 0: full data model (all demos)
-- Catalog: ${catalog}  |  Schemas: ${schema} / ${schema} / ${schema}
-- Empty Delta tables; populated by later build steps.

-- =====================================================================
-- SHARED FOUNDATION (silver) — feeds all three demos
-- =====================================================================

-- Realistic client-flow executions (FIX-derived). Source of truth for all
-- flow aggregations across the three demos.
CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.client_flow_executions (
  exec_id      STRING   COMMENT 'Unique execution id',
  client_id    STRING   COMMENT 'FK -> ${schema}.client_master',
  ticker       STRING   COMMENT 'Instrument ticker (for equity/credit names)',
  product      STRING   COMMENT 'FX | Fixed Income | Commodities | Equities | Prime',
  side         STRING   COMMENT 'Buy | Sell',
  qty          BIGINT   COMMENT 'Quantity / contracts',
  notional_mm  DOUBLE   COMMENT 'Notional in $mm (negative => net sell context)',
  exec_ts      TIMESTAMP COMMENT 'Execution timestamp',
  venue        STRING   COMMENT 'Execution venue',
  rfq_id       STRING   COMMENT 'RFQ identifier (nullable for streaming flow)'
) USING DELTA
COMMENT 'client-flow executions — proprietary ACME flow spine (synthetic, FIX-derived).';

-- Institutional client master.
CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.client_master (
  client_id              STRING COMMENT 'Unique client id',
  client_name            STRING COMMENT 'Client display name',
  segment                STRING COMMENT 'Hedge Fund | Asset Manager | Corporate',
  primary_coverage_rep   STRING COMMENT 'ACME coverage rep / RM',
  relationship_start_date DATE  COMMENT 'Onboarding date'
) USING DELTA
COMMENT 'Institutional client master (synthetic).';

-- =====================================================================
-- DEMO 1 — MARKET RESEARCH (gold)
-- =====================================================================

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.covered_universe (
  company_id       STRING COMMENT 'Unique covered company id',
  ticker           STRING COMMENT 'Ticker',
  company_name     STRING COMMENT 'Company name',
  analyst_id       STRING COMMENT 'Covering analyst',
  sector           STRING COMMENT 'GICS sector',
  last_report_date DATE   COMMENT 'Date of last published note',
  recommendation   STRING COMMENT 'Buy | Hold | Sell'
) USING DELTA COMMENT 'Analyst coverage universe.';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.client_portfolio_exposure (
  client_id     STRING COMMENT 'FK -> client_master',
  company_id    STRING COMMENT 'FK -> covered_universe',
  position_size_mm DOUBLE COMMENT 'Position size $mm',
  direction     STRING COMMENT 'Long | Short',
  entry_date    DATE   COMMENT 'Position entry date'
) USING DELTA COMMENT 'Client portfolio exposure to covered names (for proactive client alerts).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.internal_flow_signal (
  company_id        STRING COMMENT 'FK -> covered_universe',
  date              DATE   COMMENT 'Session date',
  net_client_flow_mm DOUBLE COMMENT 'Net client flow $mm (negative => net sell)',
  session_count     INT    COMMENT 'Consecutive same-direction session counter'
) USING DELTA COMMENT 'Daily net client flow per covered name (aggregated from client_flow_executions).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.materiality_flags (
  company_id            STRING COMMENT 'FK -> covered_universe',
  kpi_name              STRING COMMENT 'KPI name (e.g., covenant_headroom, revenue_yoy)',
  prior_quarter_value   DOUBLE COMMENT 'Prior period value',
  current_value         DOUBLE COMMENT 'Current period value',
  pct_change            DOUBLE COMMENT 'Percent change',
  materiality_threshold DOUBLE COMMENT 'Threshold that triggers materiality'
) USING DELTA COMMENT 'Pre-aggregated KPI deltas; trigger source for proactive alerts.';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.doc_intelligence (
  company_id     STRING COMMENT 'FK -> covered_universe',
  kpi_name       STRING COMMENT 'Extracted finding type',
  finding        STRING COMMENT 'Plain-language extracted finding',
  value          STRING COMMENT 'Extracted value (string for flexibility)',
  doc_title      STRING COMMENT 'Source document title (citation)',
  paragraph_idx  INT    COMMENT 'Source paragraph index (citation)',
  source_excerpt STRING COMMENT 'Verbatim source excerpt (citation)'
) USING DELTA COMMENT 'Citation-linked extractions from filings/transcripts (document intelligence layer).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.draft_notes (
  note_id     STRING   COMMENT 'Unique note id',
  company_id  STRING   COMMENT 'FK -> covered_universe',
  analyst_id  STRING   COMMENT 'Target analyst',
  title       STRING   COMMENT 'Note title',
  body        STRING   COMMENT 'Drafted research note (markdown, house style)',
  created_ts  TIMESTAMP COMMENT 'Draft generation time'
) USING DELTA COMMENT 'Pre-generated first-draft research notes (one-click draft).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.style_guide_examples (
  guide_id   STRING COMMENT 'Style example id',
  title      STRING COMMENT 'Example note title',
  body       STRING COMMENT 'Example note body for tone mimicry'
) USING DELTA COMMENT 'House-style research note examples (LLM tone mimicry).';

-- =====================================================================
-- DEMO 2 — CROSS-SELL (gold)
-- =====================================================================

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.product_activity (
  client_id        STRING COMMENT 'FK -> client_master',
  product          STRING COMMENT 'FX | Fixed Income | Commodities | Equities | Prime',
  last_trade_date  DATE   COMMENT 'Last trade in this product',
  notional_90d_mm  DOUBLE COMMENT 'Trailing 90-day notional $mm',
  notional_ytd_mm  DOUBLE COMMENT 'YTD notional $mm'
) USING DELTA COMMENT 'Per-client product penetration / activity (aggregated from client_flow_executions).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.cross_sell_scores (
  client_id        STRING COMMENT 'FK -> client_master',
  target_product   STRING COMMENT 'Next-best product',
  propensity_score INT    COMMENT 'Propensity 0-100',
  score_drivers    ARRAY<STRING> COMMENT 'Top drivers behind the score',
  recommended_action STRING COMMENT 'Recommended outreach action'
) USING DELTA COMMENT 'Cross-sell propensity scores per client/product.';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.wallet_share_estimates (
  client_id              STRING COMMENT 'FK -> client_master',
  product                STRING COMMENT 'Product',
  firm_share_pct       DOUBLE COMMENT 'Estimated ACME wallet share %',
  estimated_total_wallet_mm DOUBLE COMMENT 'Estimated total client wallet $mm'
) USING DELTA COMMENT 'Estimated wallet share vs. total addressable per client/product.';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.trace_executions (
  trace_id    STRING COMMENT 'TRACE print id',
  client_id   STRING COMMENT 'Client (mapped from TRACE-observable counterparty)',
  product     STRING COMMENT 'Product (e.g., IG Credit)',
  notional_mm DOUBLE COMMENT 'Notional $mm',
  trade_date  DATE   COMMENT 'Trade date',
  competitor  STRING COMMENT 'Competitor venue (JPM | MS | Citi)'
) USING DELTA COMMENT 'TRACE-visible competitor flow (synthetic; competitor-mapped).';

-- =====================================================================
-- DEMO 3 — CHURN PREVENTION (gold)
-- =====================================================================

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.client_flow_history (
  client_id        STRING COMMENT 'FK -> client_master',
  date             DATE   COMMENT 'Date',
  product          STRING COMMENT 'Product',
  daily_notional_mm DOUBLE COMMENT 'Daily notional $mm',
  rfq_count        INT    COMMENT 'RFQ count for the day'
) USING DELTA COMMENT 'Per-client daily flow + RFQ history (aggregated from client_flow_executions).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.churn_risk_scores (
  client_id              STRING COMMENT 'FK -> client_master',
  churn_probability_pct  DOUBLE COMMENT 'Churn probability %',
  score_date             DATE   COMMENT 'Scoring date',
  top_signal_1           STRING COMMENT 'Top driving signal #1',
  top_signal_2           STRING COMMENT 'Top driving signal #2',
  top_signal_3           STRING COMMENT 'Top driving signal #3',
  days_to_predicted_churn INT   COMMENT 'Predicted days to churn'
) USING DELTA COMMENT 'Churn probability scores + explanatory signals.';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.historical_churn_signatures (
  signature_id        STRING COMMENT 'Signature id',
  flow_decline_rate   DOUBLE COMMENT 'Observed flow decline rate pre-churn',
  rfq_freq_drop       DOUBLE COMMENT 'RFQ frequency drop pre-churn',
  product_mix_shift   DOUBLE COMMENT 'Product mix shift magnitude',
  days_prior_to_churn INT    COMMENT 'Days prior to confirmed churn this pattern appeared'
) USING DELTA COMMENT 'Behavioral patterns observed before confirmed churn (model training/explanation).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.crm_interaction_log (
  interaction_id   STRING COMMENT 'Interaction id',
  client_id        STRING COMMENT 'FK -> client_master',
  interaction_date DATE   COMMENT 'Interaction date',
  type             STRING COMMENT 'Call | Email | Meeting',
  rep_id           STRING COMMENT 'Coverage rep id'
) USING DELTA COMMENT 'CRM interaction log (last-meaningful-interaction signal).';

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.intervention_templates (
  template_id STRING COMMENT 'Template id',
  scenario    STRING COMMENT 'Scenario the template applies to',
  body        STRING COMMENT 'Successful outreach example (tone-matching)'
) USING DELTA COMMENT 'Past successful intervention outreach examples.';

-- =====================================================================
-- CROSS-CUTTING — proactive alerts (gold), shared across demos
-- =====================================================================

CREATE TABLE IF NOT EXISTS ${catalog}.${schema}.alerts (
  alert_id    STRING   COMMENT 'Unique alert id',
  demo        STRING   COMMENT 'market_research | cross_sell | churn',
  entity_id   STRING   COMMENT 'company_id or client_id the alert concerns',
  entity_name STRING   COMMENT 'Display name of the entity',
  alert_type  STRING   COMMENT 'Alert type/category',
  severity    STRING   COMMENT 'low | medium | high',
  summary     STRING   COMMENT 'Human-readable alert summary',
  payload     STRING   COMMENT 'JSON payload (drivers, citations, draft refs)',
  confidence  DOUBLE   COMMENT 'Confidence / probability score',
  created_ts  TIMESTAMP COMMENT 'Alert generation time'
) USING DELTA COMMENT 'Pre-computed proactive alerts surfaced in-app before user login.';
