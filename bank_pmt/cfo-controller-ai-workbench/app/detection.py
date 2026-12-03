"""Break detection job — derives the break population from real UC tables.

Config tables are the GOLDEN SOURCE. Each rule reconciles the positions
(gl_positions ⨝ risk_positions) against the authoritative config/reference
tables, so a break = a position value diverging from config:

  • FX_MISMATCH      risk.fx_rate      ≠ fx_rates.rate_to_gbp        (Treasury golden rate)
  • LEI_MAPPING_GAP  risk.lei          ≠ counterparty_master.lei     (KYC / GLEIF golden LEI)
  • MISCLASSIFICATION risk.risk_weight ≠ risk_weight_config weight    (Reg-policy golden class→weight)
  • COLLATERAL_GAP   secured asset with collateral in register but not attached in risk
  • CRM_INELIGIBLE   collateral present but eligibility flag differs
  • MATURITY_MISMATCH gl.maturity_date ≠ risk.maturity_date          (intrinsic; no config table)

Deterministic break_id = 'BRK-' + sha1(asset_id + '|' + break_type)[:8] so FSM
state / AI proposals / comments survive across detection runs. MERGE INTO
reconciliation_breaks (upsert; disappeared breaks auto-resolve in Lakebase).
"""

DETECTION_SQL_TEMPLATE = r"""
WITH fx_latest AS (
  -- authoritative FX rate per currency (latest rate_date)
  SELECT currency, rate_to_gbp,
         ROW_NUMBER() OVER (PARTITION BY currency ORDER BY rate_date DESC) rn
  FROM {CAT}.{SCH}.fx_rates
),
fx AS (SELECT currency, rate_to_gbp FROM fx_latest WHERE rn = 1),
joined AS (
  SELECT
    gl.asset_id, gl.counterparty, gl.lei, gl.sector, gl.country, gl.rating, gl.booking_entity,
    gl.book, gl.currency, gl.asset_type, gl.notional_gbp, gl.notional_local,
    gl.is_secured AS gl_secured, gl.collateral_id AS gl_coll, gl.collateral_value_gbp,
    gl.risk_category AS gl_rc, gl.risk_weight_pct AS gl_rw,
    gl.maturity_date AS gl_mat, gl.lei AS gl_lei_v, gl.fx_rate AS gl_fx,
    r.collateral_id AS risk_coll, r.is_secured AS risk_secured,
    r.risk_category AS risk_rc, r.risk_weight_pct AS risk_rw,
    r.notional_gbp AS risk_notional, r.maturity_date AS risk_mat,
    r.lei AS risk_lei, r.fx_rate AS risk_fx,
    -- golden config values
    fx.rate_to_gbp        AS gold_fx,
    cm.lei                AS gold_lei,
    rwc.risk_weight_pct   AS gold_rw,
    cr.collateral_id      AS reg_coll,
    cr.eligible           AS reg_eligible
  FROM {CAT}.{SCH}.gl_positions gl
  INNER JOIN {CAT}.{SCH}.risk_positions r USING (asset_id)
  LEFT JOIN fx                                   ON fx.currency = gl.currency
  LEFT JOIN {CAT}.{SCH}.counterparty_master cm   ON cm.counterparty = gl.counterparty
  LEFT JOIN {CAT}.{SCH}.risk_weight_config rwc   ON rwc.risk_category = gl.risk_category AND rwc.rating = gl.rating
  LEFT JOIN {CAT}.{SCH}.collateral_register cr   ON cr.collateral_id = gl.collateral_id
),
detected AS (
  -- COLLATERAL_GAP: collateral register has it (secured), but risk didn't attach it
  SELECT 'COLLATERAL_GAP' AS break_type, asset_id, counterparty, lei, sector, country,
    booking_entity, book, currency, asset_type, notional_gbp,
    'Collateral ' || COALESCE(reg_coll, gl_coll) || ' in register but missing in risk system' AS description,
    COALESCE(reg_coll, gl_coll) AS gl_value, COALESCE(risk_coll, 'None') AS risk_value,
    gl_rc AS gl_risk_category, risk_rc AS risk_risk_category,
    COALESCE(gold_rw, gl_rw) AS gl_risk_weight, risk_rw AS risk_risk_weight,
    notional_gbp AS gl_notional_gbp, notional_gbp AS risk_notional_gbp,
    ROUND(notional_gbp * risk_rw / 100.0, 0) AS rwa_current,
    ROUND(notional_gbp * COALESCE(gold_rw, gl_rw) / 100.0, 0) AS rwa_correct,
    'Re-ingest collateral from register (CMS) into risk system' AS resolution_path,
    NULL AS crm_reason
  FROM joined WHERE gl_secured = TRUE AND reg_coll IS NOT NULL
    AND (risk_coll IS NULL OR risk_coll <> reg_coll)

  UNION ALL
  -- MISCLASSIFICATION: risk weight ≠ golden class→weight from risk_weight_config
  SELECT 'MISCLASSIFICATION', asset_id, counterparty, lei, sector, country,
    booking_entity, book, currency, asset_type, notional_gbp,
    'Risk weight ' || CAST(risk_rw AS STRING) || '% differs from reg-policy weight '
      || CAST(gold_rw AS STRING) || '% for ' || gl_rc || ' / ' || rating,
    CAST(gold_rw AS STRING), CAST(risk_rw AS STRING), gl_rc, risk_rc, gold_rw, risk_rw,
    notional_gbp, notional_gbp,
    ROUND(notional_gbp * risk_rw / 100.0, 0),
    ROUND(notional_gbp * gold_rw / 100.0, 0),
    'Reclassify in risk system to reg-policy exposure class / weight', NULL
  FROM joined WHERE gold_rw IS NOT NULL AND risk_rw IS DISTINCT FROM gold_rw
    AND NOT (gl_secured = TRUE AND reg_coll IS NOT NULL AND (risk_coll IS NULL OR risk_coll <> reg_coll))

  UNION ALL
  -- FX_MISMATCH: risk FX rate ≠ golden Treasury rate (non-GBP)
  SELECT 'FX_MISMATCH', asset_id, counterparty, lei, sector, country,
    booking_entity, book, currency, asset_type, notional_gbp,
    'Risk FX rate ' || CAST(risk_fx AS STRING) || ' differs from golden ' || currency
      || '/GBP rate ' || CAST(gold_fx AS STRING),
    CAST(gold_fx AS STRING), CAST(risk_fx AS STRING), gl_rc, risk_rc, risk_rw, risk_rw,
    notional_gbp, ROUND(notional_local * risk_fx, 0),
    ROUND(ROUND(notional_local * risk_fx, 0) * risk_rw / 100.0, 0),
    ROUND(ROUND(notional_local * gold_fx, 0) * risk_rw / 100.0, 0),
    'Align risk FX to Treasury golden rate (fx_rates)', NULL
  FROM joined WHERE currency <> 'GBP' AND gold_fx IS NOT NULL AND risk_fx IS DISTINCT FROM gold_fx

  UNION ALL
  -- MATURITY_MISMATCH: gl vs risk maturity (intrinsic facility attr, no config)
  SELECT 'MATURITY_MISMATCH', asset_id, counterparty, lei, sector, country,
    booking_entity, book, currency, asset_type, notional_gbp,
    'Maturity date in risk (' || CAST(risk_mat AS STRING) || ') differs from GL (' || CAST(gl_mat AS STRING) || ')',
    CAST(gl_mat AS STRING), CAST(risk_mat AS STRING), gl_rc, risk_rc, gl_rw, risk_rw,
    notional_gbp, notional_gbp,
    ROUND(notional_gbp * risk_rw / 100.0 + 1500000, 0),
    ROUND(notional_gbp * COALESCE(gold_rw, gl_rw) / 100.0, 0),
    'Reconcile maturity in risk system from GL facility master', NULL
  FROM joined WHERE gl_mat IS NOT NULL AND risk_mat IS NOT NULL AND gl_mat <> risk_mat

  UNION ALL
  -- LEI_MAPPING_GAP: risk LEI ≠ golden counterparty master LEI
  SELECT 'LEI_MAPPING_GAP', asset_id, counterparty, lei, sector, country,
    booking_entity, book, currency, asset_type, notional_gbp,
    'Risk LEI ' || COALESCE(risk_lei, 'NULL') || ' does not match KYC master LEI ' || gold_lei,
    gold_lei, COALESCE(risk_lei, 'None'), gl_rc, risk_rc, gl_rw, risk_rw,
    notional_gbp, notional_gbp,
    ROUND(notional_gbp * COALESCE(gold_rw, gl_rw) / 100.0, 0),
    ROUND(notional_gbp * COALESCE(gold_rw, gl_rw) / 100.0, 0),
    'Refresh LEI from KYC counterparty master (GLEIF)', NULL
  FROM joined WHERE gold_lei IS NOT NULL AND risk_lei IS DISTINCT FROM gold_lei

  UNION ALL
  -- CRM_INELIGIBLE: collateral attached but eligibility flag in register says ineligible
  SELECT 'CRM_INELIGIBLE', asset_id, counterparty, lei, sector, country,
    booking_entity, book, currency, asset_type, notional_gbp,
    'Collateral ' || reg_coll || ' flagged ineligible in register but treated as CRM-eligible in risk',
    'Ineligible', 'Applied', gl_rc, gl_rc, gl_rw, gl_rw,
    notional_gbp, notional_gbp,
    ROUND(notional_gbp * COALESCE(gold_rw, gl_rw) / 100.0 + 2000000, 0),
    ROUND(notional_gbp * COALESCE(gold_rw, gl_rw) / 100.0, 0),
    'Apply register eligibility / haircut in risk CRM treatment', 'Eligibility flag differs from register'
  FROM joined WHERE risk_secured = TRUE AND reg_coll IS NOT NULL AND reg_eligible = FALSE
)
SELECT
  'BRK-' || UPPER(SUBSTRING(SHA1(CONCAT(asset_id, '|', break_type)), 1, 8)) AS break_id,
  break_type, asset_id, counterparty, lei, sector, country,
  booking_entity, book, currency, asset_type, notional_gbp,
  description, gl_value, risk_value,
  gl_risk_category, risk_risk_category, gl_risk_weight, risk_risk_weight,
  gl_notional_gbp, risk_notional_gbp, rwa_current, rwa_correct,
  GREATEST(rwa_current - rwa_correct, 0) AS rwa_excess,
  CASE WHEN GREATEST(rwa_current - rwa_correct, 0) >= 50000000 THEN 'Critical'
       WHEN GREATEST(rwa_current - rwa_correct, 0) >= 20000000 THEN 'High'
       ELSE 'Medium' END AS severity,
  CASE WHEN break_type IN ('COLLATERAL_GAP','MISCLASSIFICATION') THEN 5
       WHEN break_type IN ('FX_MISMATCH','MATURITY_MISMATCH','CRM_INELIGIBLE') THEN 15
       ELSE 30 END AS sla_days,
  resolution_path, crm_reason, notional_gbp AS aggregated_exposure_gbp
FROM detected
"""


def detection_sql(catalog: str, schema: str) -> str:
    return DETECTION_SQL_TEMPLATE.format(CAT=catalog, SCH=schema)
