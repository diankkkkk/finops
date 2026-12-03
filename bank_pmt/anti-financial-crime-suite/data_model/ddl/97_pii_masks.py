# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # PII column masks
# MAGIC GENERATED from the `pii: true` contract tags — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
# MAGIC
# MAGIC Native Unity Catalog column masks (rule 9). Members of `afc_pii_reader` read cleartext; everyone else sees a redacted value. Masking is generated straight from the tags so it never drifts from the model. Run after the per-domain DDL + constraints.

# COMMAND ----------

dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
catalog = dbutils.widgets.get("catalog")
dbutils.widgets.text("pii_reader_group", "afc_pii_reader", "Group that sees unmasked PII")
pii_reader_group = dbutils.widgets.get("pii_reader_group")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Mask functions (one per PII type — a mask must return the column's own type)

# COMMAND ----------

# MAGIC mask function mask_pii_string
spark.sql("""
CREATE OR REPLACE FUNCTION {catalog}.reference.mask_pii_string(val STRING)
RETURNS STRING
COMMENT 'PII column mask (STRING): cleartext to afc_pii_reader members, redacted otherwise. Generated from pii:true tags.'
RETURN CASE WHEN is_account_group_member('{pii_reader_group}') THEN val ELSE '***REDACTED***' END
""".replace("{catalog}", catalog).replace("{pii_reader_group}", pii_reader_group))

# COMMAND ----------

# MAGIC mask function mask_pii_date
spark.sql("""
CREATE OR REPLACE FUNCTION {catalog}.reference.mask_pii_date(val DATE)
RETURNS DATE
COMMENT 'PII column mask (DATE): cleartext to afc_pii_reader members, redacted otherwise. Generated from pii:true tags.'
RETURN CASE WHEN is_account_group_member('{pii_reader_group}') THEN val ELSE NULL END
""".replace("{catalog}", catalog).replace("{pii_reader_group}", pii_reader_group))

# COMMAND ----------

# MAGIC mask function mask_pii_array
spark.sql("""
CREATE OR REPLACE FUNCTION {catalog}.reference.mask_pii_array(val ARRAY<STRING>)
RETURNS ARRAY<STRING>
COMMENT 'PII column mask (ARRAY<STRING>): cleartext to afc_pii_reader members, redacted otherwise. Generated from pii:true tags.'
RETURN CASE WHEN is_account_group_member('{pii_reader_group}') THEN val ELSE array('***REDACTED***') END
""".replace("{catalog}", catalog).replace("{pii_reader_group}", pii_reader_group))

# COMMAND ----------

# MAGIC mask function mask_pii_variant
spark.sql("""
CREATE OR REPLACE FUNCTION {catalog}.reference.mask_pii_variant(val VARIANT)
RETURNS VARIANT
COMMENT 'PII column mask (VARIANT): cleartext to afc_pii_reader members, redacted otherwise. Generated from pii:true tags.'
RETURN CASE WHEN is_account_group_member('{pii_reader_group}') THEN val ELSE parse_json('{"redacted":true}') END
""".replace("{catalog}", catalog).replace("{pii_reader_group}", pii_reader_group))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Apply masks to every `pii: true` column
# MAGIC
# MAGIC NOTE: Unity Catalog does not allow a column mask on a table that also has CHECK constraints (`COLUMN_MASKS_FEATURE_NOT_SUPPORTED.CHECK_CONSTRAINT`). The suite's tables carry enum CHECK constraints, so on such a table the SET MASK is DEFERRED (counted + reported, not failed) — the mask functions above are still registered and ready. Masking is enforced via the `v_<table>_masked` reader views / a bank catalog without the coexistence limit. A missing table (module-output before its module runs) is tolerated too; anything else fails loud.

# COMMAND ----------

applied = deferred_checks = 0
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers ALTER COLUMN tax_id SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_individuals ALTER COLUMN full_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_individuals ALTER COLUMN place_of_birth SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_individuals ALTER COLUMN date_of_birth SET MASK {catalog}.reference.mask_pii_date
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_individuals ALTER COLUMN nationalities SET MASK {catalog}.reference.mask_pii_array
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_individuals ALTER COLUMN national_id_number SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_individuals ALTER COLUMN residence_address SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_legal_entities ALTER COLUMN legal_representatives SET MASK {catalog}.reference.mask_pii_array
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_legal_entities ALTER COLUMN nominee_shareholders SET MASK {catalog}.reference.mask_pii_array
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_legal_entities ALTER COLUMN nominee_directors SET MASK {catalog}.reference.mask_pii_array
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.customers_legal_entities ALTER COLUMN ownership_graph SET MASK {catalog}.reference.mask_pii_variant
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_identity_verifications ALTER COLUMN document_number SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.beneficial_owners ALTER COLUMN full_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.beneficial_owners ALTER COLUMN date_of_birth SET MASK {catalog}.reference.mask_pii_date
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.beneficial_owners ALTER COLUMN nationalities SET MASK {catalog}.reference.mask_pii_array
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.beneficial_owner_verifications ALTER COLUMN discrepancy_details SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.ownership_structures ALTER COLUMN parent_party_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.ownership_structures ALTER COLUMN child_party_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.cdd_records ALTER COLUMN decision_rationale SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.cdd_dispositions ALTER COLUMN rationale SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_risk_profiles ALTER COLUMN nationalities_scored SET MASK {catalog}.reference.mask_pii_array
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.documents ALTER COLUMN parsed_fields SET MASK {catalog}.reference.mask_pii_variant
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.sanctions_lists ALTER COLUMN designated_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.sanctions_lists ALTER COLUMN aliases SET MASK {catalog}.reference.mask_pii_array
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.sanctions_lists ALTER COLUMN date_of_birth SET MASK {catalog}.reference.mask_pii_date
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.sanctions_lists ALTER COLUMN nationalities SET MASK {catalog}.reference.mask_pii_array
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.pep_lists ALTER COLUMN entry_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.pep_lists ALTER COLUMN aliases SET MASK {catalog}.reference.mask_pii_array
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.pep_lists ALTER COLUMN date_of_birth SET MASK {catalog}.reference.mask_pii_date
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.watchlists ALTER COLUMN entry_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.watchlists ALTER COLUMN aliases SET MASK {catalog}.reference.mask_pii_array
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.adverse_media ALTER COLUMN subject_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.adverse_media ALTER COLUMN headline SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.screening_dispositions ALTER COLUMN rationale SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.transactions ALTER COLUMN originator_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.transactions ALTER COLUMN beneficiary_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.payment_messages ALTER COLUMN debtor_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.payment_messages ALTER COLUMN debtor_account SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.payment_messages ALTER COLUMN creditor_name SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.payment_messages ALTER COLUMN creditor_account SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.payment_messages ALTER COLUMN remittance_info SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.crypto_transfers ALTER COLUMN originator_data SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.crypto_transfers ALTER COLUMN beneficiary_data SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.monitoring_alert_dispositions ALTER COLUMN disposition_rationale SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.case_actions ALTER COLUMN action_details SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.case_actions ALTER COLUMN override_justification SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.case_dispositions ALTER COLUMN rationale SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.audit.override_records ALTER COLUMN override_justification SET MASK {catalog}.reference.mask_pii_string
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    msg = str(e).lower()
    if "column_masks_feature_not_supported" in msg:
        deferred_checks += 1
    elif "table_or_view_not_found" in msg or "cannot be found" in msg or "already" in msg:
        pass
    else:
        raise
print(f"PII masks applied: {applied}; deferred (table has CHECK constraints): {deferred_checks}")
