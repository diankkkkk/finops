# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # AFC Demo onboarding views
# MAGIC GENERATED from the central contracts — do not hand-edit.

# COMMAND ----------

dbutils.widgets.text("catalog", "afc_demo", "Target catalog")
catalog = dbutils.widgets.get("catalog")
# --- single-schema physical layout adapter ---------------------------------------------------
# schema_mode=single folds every core schema into demo_schema (silver.transactions ->
# demo_schema.silver_transactions), installed as a spark.sql wrapper so every view below reads and
# writes the prefixed names. Mirrors agent_framework.schema.remap_sql. No-op in the default multi mode.
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
schema_mode = dbutils.widgets.get("schema_mode").strip() or "multi"
demo_schema = dbutils.widgets.get("demo_schema").strip()
_CORE_SCHEMAS = ('agent_ledger', 'audit', 'gold', 'governance', 'reference', 'reporting', 'silver')
if schema_mode == "single":
    import re as _re
    if not demo_schema:
        raise ValueError("schema_mode=single requires demo_schema")
    _remap_pat = _re.compile(
        r"`?" + _re.escape(catalog) + r"`?\.`?(" + "|".join(_CORE_SCHEMAS) + r")`?\.`?(\w+)`?")
    _orig_spark_sql = spark.sql
    spark.sql = lambda q, *a, **k: _orig_spark_sql(
        _remap_pat.sub(lambda m: f"`{catalog}`.`{demo_schema}`.`{m.group(1)}_{m.group(2)}`", q), *a, **k)

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.reference.v_controls_quality_current AS
SELECT controls_quality_version, controls_quality_score, change_description, published_by, effective_from, effective_to FROM {catalog}.reference.controls_quality WHERE effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.reference.v_country_designations_current AS
SELECT country_designation_id, country_code, sanctions_status, eu_high_risk_listed, on_fatf_grey_list, on_fatf_black_list, designation_date, effective_from, effective_to FROM {catalog}.reference.country_designations WHERE effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.reference.v_country_risk_current AS
SELECT country_risk_id, country_code, risk_level, effective_from, effective_to FROM {catalog}.reference.country_risk WHERE effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.silver.v_pep_current AS
SELECT pep_entry_version_id, pep_entry_id, entry_name, aliases, date_of_birth, public_function, jurisdiction, public_function_start_date, public_function_end_date, pep_status, entry_type, linked_pep_entry_id, effective_from, effective_to FROM {catalog}.silver.pep_lists WHERE effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.reference.v_risk_factors_current AS
SELECT f.risk_factor_id, f.risk_factors_version, f.segment, f.factor_category, f.factor_name, f.factor_weight, f.scoring_logic
FROM {catalog}.reference.risk_factors f
JOIN {catalog}.reference.risk_factor_versions v
  ON v.risk_factors_version = f.risk_factors_version
WHERE v.effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.silver.v_sanctions_current AS
SELECT e.entry_id, e.list_version, e.entity_type, e.designated_name, e.aliases, e.date_of_birth, e.nationalities, e.sanctions_program, e.designation_date, e.designation_reason
FROM {catalog}.silver.sanctions_lists e
JOIN {catalog}.silver.sanctions_list_versions v ON v.list_version = e.list_version
WHERE v.effective_to IS NULL
""".replace("{catalog}", catalog))

# COMMAND ----------

spark.sql("""
CREATE OR REPLACE VIEW {catalog}.silver.v_watchlists_current AS
SELECT watchlist_entry_version_id, watchlist_entry_id, entry_name, aliases, entry_type, watch_reason, added_by, effective_from, effective_to FROM {catalog}.silver.watchlists WHERE effective_to IS NULL
""".replace("{catalog}", catalog))
