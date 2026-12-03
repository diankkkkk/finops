# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # Foreign keys
# MAGIC GENERATED — adds all informational FKs once every table exists. Run after the per-domain DDL notebooks. Idempotent (existing FKs tolerated).

# COMMAND ----------

dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
catalog = dbutils.widgets.get("catalog")
# --- single-schema physical layout adapter ---------------------------------------------------
# schema_mode=single folds every core schema into demo_schema (silver.transactions ->
# demo_schema.silver_transactions), installed as a spark.sql wrapper so every FK statement below
# is rewritten uniformly. Mirrors agent_framework.schema.remap_sql. No-op in the default multi mode.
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

applied = skipped = 0
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_individuals ADD CONSTRAINT fk_customers_individuals_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_legal_entities ADD CONSTRAINT fk_customers_legal_entities_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.ownership_structures ADD CONSTRAINT fk_ownership_structures_legal_entity_customer_id FOREIGN KEY (legal_entity_customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.cdd_records ADD CONSTRAINT fk_cdd_records_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.cdd_records ADD CONSTRAINT fk_cdd_records_trigger_screening_id FOREIGN KEY (trigger_screening_id) REFERENCES {catalog}.gold.screening_checks (screening_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.cdd_records ADD CONSTRAINT fk_cdd_records_trigger_alert_id FOREIGN KEY (trigger_alert_id) REFERENCES {catalog}.gold.alerts (alert_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.cdd_records ADD CONSTRAINT fk_cdd_records_trigger_risk_profile_id FOREIGN KEY (trigger_risk_profile_id) REFERENCES {catalog}.gold.customer_risk_profiles (risk_profile_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.cdd_evidence_plans ADD CONSTRAINT fk_cdd_evidence_plans_cdd_id FOREIGN KEY (cdd_id) REFERENCES {catalog}.gold.cdd_records (cdd_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.cdd_evidence_plans ADD CONSTRAINT fk_cdd_evidence_plans_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.cdd_dispositions ADD CONSTRAINT fk_cdd_dispositions_cdd_id FOREIGN KEY (cdd_id) REFERENCES {catalog}.gold.cdd_records (cdd_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_risk_profiles ADD CONSTRAINT fk_customer_risk_profiles_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_risk_profiles ADD CONSTRAINT fk_customer_risk_profiles_risk_factors_version FOREIGN KEY (risk_factors_version) REFERENCES {catalog}.reference.risk_factor_versions (risk_factors_version) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_risk_profiles ADD CONSTRAINT fk_customer_risk_profiles_risk_category_weights_version FOREIGN KEY (risk_category_weights_version) REFERENCES {catalog}.reference.risk_category_weights (risk_category_weights_version) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_risk_profiles ADD CONSTRAINT fk_customer_risk_profiles_controls_quality_version FOREIGN KEY (controls_quality_version) REFERENCES {catalog}.reference.controls_quality (controls_quality_version) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_risk_profiles ADD CONSTRAINT fk_customer_risk_profiles_country_risk_id FOREIGN KEY (country_risk_id) REFERENCES {catalog}.reference.country_risk (country_risk_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_risk_profiles ADD CONSTRAINT fk_customer_risk_profiles_trigger_screening_id FOREIGN KEY (trigger_screening_id) REFERENCES {catalog}.gold.screening_checks (screening_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_risk_profiles ADD CONSTRAINT fk_customer_risk_profiles_trigger_alert_id FOREIGN KEY (trigger_alert_id) REFERENCES {catalog}.gold.alerts (alert_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_risk_profiles ADD CONSTRAINT fk_customer_risk_profiles_trigger_case_id FOREIGN KEY (trigger_case_id) REFERENCES {catalog}.gold.cases (case_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_risk_profiles ADD CONSTRAINT fk_customer_risk_profiles_previous_risk_profile_id FOREIGN KEY (previous_risk_profile_id) REFERENCES {catalog}.gold.customer_risk_profiles (risk_profile_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.sanctions_lists ADD CONSTRAINT fk_sanctions_lists_list_version FOREIGN KEY (list_version) REFERENCES {catalog}.silver.sanctions_list_versions (list_version) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.screening_checks ADD CONSTRAINT fk_screening_checks_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.screening_checks ADD CONSTRAINT fk_screening_checks_transaction_id FOREIGN KEY (transaction_id) REFERENCES {catalog}.silver.transactions (transaction_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.transactions ADD CONSTRAINT fk_transactions_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.alerts ADD CONSTRAINT fk_alerts_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.alerts ADD CONSTRAINT fk_alerts_transaction_id FOREIGN KEY (transaction_id) REFERENCES {catalog}.silver.transactions (transaction_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.alerts ADD CONSTRAINT fk_alerts_screening_id FOREIGN KEY (screening_id) REFERENCES {catalog}.gold.screening_checks (screening_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.alerts ADD CONSTRAINT fk_alerts_typology_version_id FOREIGN KEY (typology_version_id) REFERENCES {catalog}.reference.typologies (typology_version_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.alerts ADD CONSTRAINT fk_alerts_case_id FOREIGN KEY (case_id) REFERENCES {catalog}.gold.cases (case_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.cases ADD CONSTRAINT fk_cases_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.reference.risk_factors ADD CONSTRAINT fk_risk_factors_risk_factors_version FOREIGN KEY (risk_factors_version) REFERENCES {catalog}.reference.risk_factor_versions (risk_factors_version) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.reference.risk_category_weights ADD CONSTRAINT fk_risk_category_weights_risk_factors_version FOREIGN KEY (risk_factors_version) REFERENCES {catalog}.reference.risk_factor_versions (risk_factors_version) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.reference.controls_quality_components ADD CONSTRAINT fk_controls_quality_components_controls_quality_version FOREIGN KEY (controls_quality_version) REFERENCES {catalog}.reference.controls_quality (controls_quality_version) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
print(f"foreign keys: {applied} applied, {skipped} already existed")
