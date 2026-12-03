# Databricks notebook source
"""Publish the deterministic Insights management snapshot to its governed Delta contract."""

dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
catalog = dbutils.widgets.get("catalog").strip()
# --- single-schema physical layout adapter (mirrors agent_framework.schema) -------------------
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
_single = (dbutils.widgets.get("schema_mode").strip() or "multi") == "single"
_demo_schema = dbutils.widgets.get("demo_schema").strip()
import os as _os
_os.environ["SCHEMA_MODE"] = dbutils.widgets.get("schema_mode").strip() or "multi"
_os.environ["DEMO_SCHEMA"] = _demo_schema
if _single and not _demo_schema:
    raise ValueError("schema_mode=single requires demo_schema")
_PREFIX = {"silver": "silver_", "gold": "gold_", "reference": "reference_", "audit": "audit_",
           "reporting": "reporting_", "governance": "governance_", "agent_ledger": "agent_ledger_",
           "agent_ledger_pg": "pg_", "investigations_demo": "inv_", "reporting_demo": "rep_"}
def _fq(schema, table):
    """Single-mode-aware fully-qualified name (mirrors agent_framework.schema.fq)."""
    if _single:
        return f"{catalog}.{_demo_schema}.{_PREFIX[schema]}{table}"
    return f"{catalog}.{schema}.{table}"

if not catalog:
    raise ValueError("catalog is required")

snapshot_version = "2026-08-31-v1"
target = _fq('reporting', 'insights_metrics')

spark.sql(f"""
INSERT INTO {target}
SELECT
  sha2(concat('{snapshot_version}:', cast(id AS STRING)), 256) AS insight_metric_id,
  '{snapshot_version}' AS snapshot_version,
  TIMESTAMP'2026-08-31 23:59:59' AS snapshot_at,
  element_at(array('Group','Americas','Meridian National Bank, N.A.','Retail Banking','Retail West'), org_i + 1) AS organisation,
  'Americas' AS region,
  element_at(array('Group','Retail','Retail','Retail','Retail'), org_i + 1) AS line_of_business,
  element_at(array('All jurisdictions','United States','FinCEN','OCC'), regulatory_i + 1) AS regulatory_scope,
  element_at(array('Rolling 12 months','Intraday','Day','Month to date','Quarter to date'), time_i + 1) AS time_window,
  element_at(array('Retail','Commercial','Correspondent','Cards','Payments','Crypto','Private'), product_i + 1) AS product_channel,
  element_at(array('Low','Standard','Increased','High','PEP','High-risk jurisdiction'), risk_i + 1) AS customer_risk_tier,
  element_at(array('Structuring','TBML','Fraud','Sanctions','HT','Narcotics','Cyber'), typology_i + 1) AS typology,
  element_at(array('Alert','Triage','Investigation','Referral','Decision','Filed','Customer Exit'), stage_i + 1) AS case_stage,
  CAST(ROUND(1284 * scale) AS BIGINT) AS open_items,
  CAST(ROUND(212 * scale) AS BIGINT) AS new_items,
  CAST(ROUND(198 * scale) AS BIGINT) AS closed_items,
  CAST(ROUND(37 * scale) AS BIGINT) AS service_level_risk_items,
  CAST(ROUND(6340 * scale) AS BIGINT) AS alerts,
  CAST(ROUND(551 * scale) AS BIGINT) AS escalated_cases,
  CAST(ROUND(147 * scale) AS BIGINT) AS suspicious_activity_reports_filed,
  CAST(ROUND(70 + 21.2 * scale, 2) AS DECIMAL(5,2)) AS quality_assurance_pass_rate,
  CAST(ROUND(13 * scale) AS BIGINT) AS alerts_aged_over_30_days,
  CAST(ROUND(1847 * scale) AS BIGINT) AS overdue_kyc_reviews
FROM (
  SELECT id, org_i, regulatory_i, time_i, product_i, risk_i, typology_i, stage_i, GREATEST(
    0.25,
    1.0 - org_i * 0.04 - regulatory_i * 0.03 - time_i * 0.04
        - product_i * 0.03 - risk_i * 0.03 - typology_i * 0.03 - stage_i * 0.03
  ) AS scale
  FROM (
    SELECT
      id,
      CAST(id % 5 AS INT) AS org_i,
      CAST(FLOOR(id / 5) % 4 AS INT) AS regulatory_i,
      CAST(FLOOR(id / 20) % 5 AS INT) AS time_i,
      CAST(FLOOR(id / 100) % 7 AS INT) AS product_i,
      CAST(FLOOR(id / 700) % 6 AS INT) AS risk_i,
      CAST(FLOOR(id / 4200) % 7 AS INT) AS typology_i,
      CAST(FLOOR(id / 29400) % 7 AS INT) AS stage_i
    FROM range(205800)
  ) dimensions
) metrics
WHERE NOT EXISTS (
  SELECT 1 FROM {target} existing
  WHERE existing.insight_metric_id = sha2(concat('{snapshot_version}:', cast(metrics.id AS STRING)), 256)
)
""")

detail_target = _fq('reporting', 'insights_detail_metrics')
spark.sql(f"""
INSERT INTO {detail_target} (
  insight_detail_metric_id, snapshot_version, snapshot_at, dashboard_page,
  dashboard_section, display_order, metric_label, metric_value,
  comparison_value, secondary_value, status_value, owner
)
SELECT
  sha2(concat('{snapshot_version}:', dashboard_page, ':', dashboard_section, ':', cast(display_order AS STRING)), 256),
  '{snapshot_version}', TIMESTAMP'2026-08-31 23:59:59', dashboard_page,
  dashboard_section, display_order, metric_label, metric_value,
  comparison_value, secondary_value, status_value, owner
FROM VALUES
  ('operations','capacity',1,'Analysts on shift','24',NULL,NULL,NULL,NULL),
  ('operations','capacity',2,'Median handling','18m',NULL,NULL,NULL,NULL),
  ('operations','capacity',3,'p90 handling','74m',NULL,NULL,NULL,NULL),
  ('operations','capacity',4,'Throughput / analyst','8.3/d',NULL,NULL,NULL,NULL),
  ('operations','capacity',5,'Forecast to clear','6.5d',NULL,NULL,NULL,NULL),
  ('operations','quality',1,'QA sample pass','91.2%',NULL,NULL,NULL,NULL),
  ('operations','quality',2,'Rework rate','8.8%',NULL,NULL,NULL,NULL),
  ('operations','quality',3,'L2 overturn of L1','6.1%',NULL,NULL,NULL,NULL),
  ('operations','quality',4,'FP re-alert ≤90d','4.2%',NULL,NULL,'▲',NULL),
  ('mlro','regulatory_obligations',1,'SARs filed','147',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',2,'Filed within 30d','100%',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',3,'Continuing activity due','23',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',4,'No-file decisions','17',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',5,'314(a) responses','8/8 ≤14d',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',6,'CTR filings','12,904',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',7,'Late filings','0',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',8,'Median days to file','19',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',9,'Overdue','0',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',10,'QA’d','17',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',11,'314(b) sent','6',NULL,NULL,NULL,NULL),
  ('mlro','regulatory_obligations',12,'Error rate','0.02%',NULL,NULL,NULL,NULL),
  ('mlro','scenario_effectiveness',1,'TM-014','412','31.2%','0.31','●','Feb 2026'),
  ('mlro','scenario_effectiveness',2,'TM-022','188','12.8%','0.13','●','Nov 2025'),
  ('mlro','scenario_effectiveness',3,'TM-003','2,140','0.4%','0.004','▲ RETUNE','Mar 2023'),
  ('mlro','scenario_effectiveness',4,'TM-009','890','0.0%','0.00','■ ZERO','Jan 2022'),
  ('mlro','below_the_line',1,'Sampled','1,200',NULL,NULL,NULL,NULL),
  ('mlro','below_the_line',2,'Would-have-filed','3',NULL,NULL,NULL,NULL),
  ('mlro','below_the_line',3,'Threshold verdict','Adequate',NULL,NULL,NULL,NULL),
  ('mlro','below_the_line',4,'Last run','Jul 2026',NULL,NULL,NULL,NULL),
  ('mlro','cost',1,'Cost per alert','$18.40',NULL,NULL,NULL,NULL),
  ('mlro','cost',2,'Cost per SAR','$793',NULL,NULL,NULL,NULL),
  ('mlro','cost',3,'Auto-triage rate','34%',NULL,NULL,'▲',NULL),
  ('mlro','cost',4,'FTE vs plan','24 / 28',NULL,NULL,'▲',NULL),
  ('audit','key_risk_indicators',1,'Late regulatory filings','0','0','→','●',NULL),
  ('audit','key_risk_indicators',2,'Alerts aged >30 days','13','<25','▼','●',NULL),
  ('audit','key_risk_indicators',3,'Overdue periodic KYC reviews','1,847','<1,000','▲','▲',NULL),
  ('audit','key_risk_indicators',4,'High-risk customers unreviewed','42','0','▲','■',NULL),
  ('audit','key_risk_indicators',5,'Models overdue validation','2','0','→','▲',NULL),
  ('audit','key_risk_indicators',6,'Sanctions screening downtime','0.02%','<0.1%','→','●',NULL),
  ('audit','key_risk_indicators',7,'AFC headcount vs approved plan','24/28','≥95%','▼','▲',NULL),
  ('audit','regulatory_standing',1,'Open exam findings / MRAs','3 (1 overdue)',NULL,NULL,NULL,NULL),
  ('audit','regulatory_standing',2,'Consent orders / enforcement','0',NULL,NULL,NULL,NULL),
  ('audit','regulatory_standing',3,'Regulatory interactions this quarter','4',NULL,NULL,NULL,NULL),
  ('audit','regulatory_standing',4,'Next exam','Nov 2026',NULL,NULL,NULL,NULL),
  ('audit','assurance',1,'1st line · Control self-assessment','92% complete',NULL,NULL,'●',NULL),
  ('audit','assurance',2,'2nd line · Compliance testing','14 tests, 2 fails',NULL,NULL,'▲',NULL),
  ('audit','assurance',3,'3rd line · Internal audit opinion','Satisfactory w/ exceptions',NULL,NULL,NULL,NULL),
  ('audit','assurance',4,'Last audit','Mar 2026 · 6 actions · 1 overdue',NULL,NULL,'▲',NULL),
  ('audit','assurance',5,'External · Model validation','Complete Feb 2026',NULL,NULL,'●',NULL),
  ('audit','remediation',1,'Periodic review backlog','1','1',NULL,NULL,'COO'),
  ('audit','remediation',2,'TM-009 scenario decommission','1','0',NULL,NULL,'MLRO'),
  ('audit','remediation',3,'Beneficial ownership data gaps','1','0',NULL,NULL,'CDO')
AS source(dashboard_page,dashboard_section,display_order,metric_label,metric_value,comparison_value,secondary_value,status_value,owner)
WHERE NOT EXISTS (
  SELECT 1 FROM {detail_target} existing
  WHERE existing.insight_detail_metric_id = sha2(concat(
    '{snapshot_version}:', source.dashboard_page, ':', source.dashboard_section, ':', cast(source.display_order AS STRING)
  ), 256)
)
""")

summary = spark.sql(f"""
SELECT
  COUNT(*) AS row_count,
  COUNT(DISTINCT organisation) AS organisations,
  COUNT(DISTINCT regulatory_scope) AS regulatory_scopes,
  COUNT(DISTINCT time_window) AS time_windows,
  COUNT(DISTINCT product_channel) AS product_channels,
  COUNT(DISTINCT customer_risk_tier) AS risk_tiers,
  COUNT(DISTINCT typology) AS typologies,
  COUNT(DISTINCT case_stage) AS case_stages,
  MAX(open_items) AS open_items,
  MAX(new_items) AS new_items,
  MAX(closed_items) AS closed_items,
  MAX(service_level_risk_items) AS service_level_risk_items,
  MAX(alerts) AS alerts,
  MAX(escalated_cases) AS escalated_cases,
  MAX(suspicious_activity_reports_filed) AS suspicious_activity_reports_filed,
  MAX(quality_assurance_pass_rate) AS quality_assurance_pass_rate
FROM {target}
WHERE snapshot_version = '{snapshot_version}'
""").first().asDict()

expected = {
    "row_count": 205800, "organisations": 5, "regulatory_scopes": 4,
    "time_windows": 5, "product_channels": 7, "risk_tiers": 6,
    "typologies": 7, "case_stages": 7, "open_items": 1284,
    "new_items": 212, "closed_items": 198, "service_level_risk_items": 37,
    "alerts": 6340, "escalated_cases": 551,
    "suspicious_activity_reports_filed": 147,
}
for field, value in expected.items():
    if int(summary[field]) != value:
        raise RuntimeError(f"Insights snapshot validation failed: {field}={summary[field]}, expected {value}")
if float(summary["quality_assurance_pass_rate"]) != 91.2:
    raise RuntimeError("Insights snapshot validation failed: quality_assurance_pass_rate must be 91.2")
detail_count = spark.sql(f"SELECT COUNT(*) FROM {detail_target} WHERE snapshot_version='{snapshot_version}'").first()[0]
if detail_count != 52:
    raise RuntimeError(f"Insights detail validation failed: row_count={detail_count}, expected 52")
print({"snapshot_version": snapshot_version, **summary})

# COMMAND ----------
# single-mode dashboard bridge: expose unprefixed views the AI/BI dashboard resolves via dataset_schema.
if _single:
    for _t in ("insights_metrics", "insights_detail_metrics"):
        spark.sql(f"CREATE OR REPLACE VIEW {catalog}.{_demo_schema}.{_t} AS SELECT * FROM {_fq('reporting', _t)}")
        print(f"bridged view {catalog}.{_demo_schema}.{_t}")
