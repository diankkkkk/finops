# Databricks notebook source
# MAGIC %md
# MAGIC # Sanitization quality metrics (leakage proxy) → sanitization_quality_log
# MAGIC Each run appends one snapshot row: redaction coverage and a **leakage proxy** —
# MAGIC how much the independent second detector (`detected_entities_secondary`, the
# MAGIC `ai_query`/`ai_classify` cross-check added in Phase 2) finds that the primary
# MAGIC detection missed. A rising secondary-only rate is an early warning that the
# MAGIC primary pass is under-detecting (potential leaks). Trend it in the MEASURE story.

# COMMAND ----------

dbutils.widgets.text("catalog", "proserv", "Catalog")
dbutils.widgets.text("schema", "knowledge_intelligence_hub", "Schema")
catalog = dbutils.widgets.get("catalog"); schema = dbutils.widgets.get("schema")
C = f"{catalog}.{schema}"

# COMMAND ----------

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {C}.sanitization_quality_log (
  measured_at        TIMESTAMP,
  n_assets           BIGINT,
  entity_coverage    DOUBLE,   -- fraction of assets with >=1 detected entity
  avg_entities       DOUBLE,
  secondary_only_rate DOUBLE,  -- leakage proxy: primary-missed / secondary-total
  notes              STRING
)
""")

# COMMAND ----------

# secondary vs primary agreement. detected_entities / detected_entities_secondary are
# JSON arrays of {entity_type, text, ...}; compare on the (lower) text set per asset.
metrics = spark.sql(f"""
WITH e AS (
  SELECT
    asset_id,
    entity_count,
    TRANSFORM(FROM_JSON(detected_entities, 'array<struct<text:string>>'),
              x -> lower(trim(x.text)))            AS prim,
    TRANSFORM(FROM_JSON(detected_entities_secondary, 'array<struct<text:string>>'),
              x -> lower(trim(x.text)))            AS sec
  FROM {C}.silver_sanitization
),
agg AS (
  SELECT
    COUNT(*)                                                       AS n_assets,
    AVG(CASE WHEN entity_count > 0 THEN 1.0 ELSE 0.0 END)          AS entity_coverage,
    AVG(entity_count)                                              AS avg_entities,
    SUM(SIZE(ARRAY_EXCEPT(COALESCE(sec, array()), COALESCE(prim, array())))) AS secondary_only,
    SUM(SIZE(COALESCE(sec, array())))                             AS secondary_total
  FROM e
)
SELECT n_assets, entity_coverage, avg_entities,
       CASE WHEN secondary_total > 0 THEN secondary_only / secondary_total ELSE 0.0 END AS secondary_only_rate
FROM agg
""").collect()[0]

print("n_assets=%s coverage=%.3f avg_entities=%.2f secondary_only_rate=%.3f" % (
    metrics["n_assets"], metrics["entity_coverage"] or 0, metrics["avg_entities"] or 0,
    metrics["secondary_only_rate"] or 0))

spark.sql(f"""
INSERT INTO {C}.sanitization_quality_log
SELECT current_timestamp(), {int(metrics['n_assets'] or 0)},
       {float(metrics['entity_coverage'] or 0)}, {float(metrics['avg_entities'] or 0)},
       {float(metrics['secondary_only_rate'] or 0)},
       'nightly sanitization-quality snapshot'
""")
print("appended snapshot to sanitization_quality_log")
