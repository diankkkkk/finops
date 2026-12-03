# Databricks notebook source
# MAGIC %md
# MAGIC # Validate detected-entity data quality (silver_sanitization)
# MAGIC Guards the sanitization corpus: every in-sanitization asset should carry a
# MAGIC well-formed detected-entity profile with in-range confidences. Fails the task
# MAGIC (raises) if coverage or schema drops below threshold, so a broken detection
# MAGIC run is caught before it reaches the console.

# COMMAND ----------

dbutils.widgets.text("catalog", "proserv", "Catalog")
dbutils.widgets.text("schema", "knowledge_intelligence_hub", "Schema")
catalog = dbutils.widgets.get("catalog"); schema = dbutils.widgets.get("schema")
C = f"{catalog}.{schema}"

# COMMAND ----------

row = spark.sql(f"""
SELECT
  COUNT(*)                                                        AS n_total,
  SUM(CASE WHEN entity_count > 0 THEN 1 ELSE 0 END)               AS n_with_entities,
  SUM(CASE WHEN confidence_score < 0 OR confidence_score > 1 THEN 1 ELSE 0 END) AS n_bad_conf,
  SUM(CASE WHEN triage_route NOT IN ('clear-pass','human-review','dual-review')
           THEN 1 ELSE 0 END)                                     AS n_bad_route
FROM {C}.silver_sanitization
""").collect()[0]

n_total = row["n_total"] or 0
coverage = (row["n_with_entities"] or 0) / n_total if n_total else 1.0
print(f"rows={n_total} coverage={coverage:.3f} bad_confidence={row['n_bad_conf']} bad_route={row['n_bad_route']}")

problems = []
if n_total == 0:
    problems.append("silver_sanitization is empty")
if coverage < 0.95:
    problems.append(f"entity coverage {coverage:.3f} < 0.95")
if (row["n_bad_conf"] or 0) > 0:
    problems.append(f"{row['n_bad_conf']} rows with out-of-range confidence_score")
if (row["n_bad_route"] or 0) > 0:
    problems.append(f"{row['n_bad_route']} rows with an invalid triage_route")

if problems:
    raise ValueError("Entity DQ failed: " + "; ".join(problems))
print("entity DQ passed")
