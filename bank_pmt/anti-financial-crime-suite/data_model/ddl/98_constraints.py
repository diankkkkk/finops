# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # Foreign keys
# MAGIC GENERATED — adds all informational FKs once every table exists. Run after the per-domain DDL notebooks. Idempotent (existing FKs tolerated).

# COMMAND ----------

dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
catalog = dbutils.widgets.get("catalog")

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
ALTER TABLE {catalog}.gold.customer_identity_verifications ADD CONSTRAINT fk_customer_identity_verifications_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_identity_verifications ADD CONSTRAINT fk_customer_identity_verifications_document_id FOREIGN KEY (document_id) REFERENCES {catalog}.gold.documents (document_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_profiles ADD CONSTRAINT fk_customer_profiles_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.beneficial_owners ADD CONSTRAINT fk_beneficial_owners_legal_entity_customer_id FOREIGN KEY (legal_entity_customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.beneficial_owners ADD CONSTRAINT fk_beneficial_owners_beneficial_owner_customer_id FOREIGN KEY (beneficial_owner_customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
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
ALTER TABLE {catalog}.gold.customer_relationships ADD CONSTRAINT fk_customer_relationships_customer_id_1 FOREIGN KEY (customer_id_1) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.customer_relationships ADD CONSTRAINT fk_customer_relationships_customer_id_2 FOREIGN KEY (customer_id_2) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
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
ALTER TABLE {catalog}.gold.documents ADD CONSTRAINT fk_documents_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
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
ALTER TABLE {catalog}.gold.travel_rule_validations ADD CONSTRAINT fk_travel_rule_validations_transaction_id FOREIGN KEY (transaction_id) REFERENCES {catalog}.silver.transactions (transaction_id) NOT ENFORCED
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
ALTER TABLE {catalog}.gold.screening_dispositions ADD CONSTRAINT fk_screening_dispositions_screening_id FOREIGN KEY (screening_id) REFERENCES {catalog}.gold.screening_checks (screening_id) NOT ENFORCED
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
ALTER TABLE {catalog}.silver.transactions ADD CONSTRAINT fk_transactions_counterparty_customer_id FOREIGN KEY (counterparty_customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.payment_messages ADD CONSTRAINT fk_payment_messages_transaction_id FOREIGN KEY (transaction_id) REFERENCES {catalog}.silver.transactions (transaction_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.silver.crypto_transfers ADD CONSTRAINT fk_crypto_transfers_transaction_id FOREIGN KEY (transaction_id) REFERENCES {catalog}.silver.transactions (transaction_id) NOT ENFORCED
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
ALTER TABLE {catalog}.gold.monitoring_detections ADD CONSTRAINT fk_monitoring_detections_alert_id FOREIGN KEY (alert_id) REFERENCES {catalog}.gold.alerts (alert_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.monitoring_alert_dispositions ADD CONSTRAINT fk_monitoring_alert_dispositions_alert_id FOREIGN KEY (alert_id) REFERENCES {catalog}.gold.alerts (alert_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.monitoring_alert_dispositions ADD CONSTRAINT fk_monitoring_alert_dispositions_policy_id FOREIGN KEY (policy_id) REFERENCES {catalog}.reference.policies (policy_id) NOT ENFORCED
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
ALTER TABLE {catalog}.gold.case_evidence ADD CONSTRAINT fk_case_evidence_case_id FOREIGN KEY (case_id) REFERENCES {catalog}.gold.cases (case_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.case_actions ADD CONSTRAINT fk_case_actions_case_id FOREIGN KEY (case_id) REFERENCES {catalog}.gold.cases (case_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.case_dispositions ADD CONSTRAINT fk_case_dispositions_case_id FOREIGN KEY (case_id) REFERENCES {catalog}.gold.cases (case_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.gold.case_dispositions ADD CONSTRAINT fk_case_dispositions_policy_id FOREIGN KEY (policy_id) REFERENCES {catalog}.reference.policies (policy_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.audit.compliance_checks ADD CONSTRAINT fk_compliance_checks_case_id FOREIGN KEY (case_id) REFERENCES {catalog}.gold.cases (case_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.audit.compliance_checks ADD CONSTRAINT fk_compliance_checks_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.audit.compliance_checks ADD CONSTRAINT fk_compliance_checks_policy_id FOREIGN KEY (policy_id) REFERENCES {catalog}.reference.policies (policy_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.audit.override_records ADD CONSTRAINT fk_override_records_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.audit.override_records ADD CONSTRAINT fk_override_records_case_id FOREIGN KEY (case_id) REFERENCES {catalog}.gold.cases (case_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.audit.override_records ADD CONSTRAINT fk_override_records_check_id FOREIGN KEY (check_id) REFERENCES {catalog}.audit.compliance_checks (check_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.audit.bwra_narrative_drafts ADD CONSTRAINT fk_bwra_narrative_drafts_bwra_assessment_id FOREIGN KEY (bwra_assessment_id) REFERENCES {catalog}.governance.bwra_assessments (bwra_assessment_id) NOT ENFORCED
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
try:
    spark.sql("""
ALTER TABLE {catalog}.reporting.sar_reports ADD CONSTRAINT fk_sar_reports_case_id FOREIGN KEY (case_id) REFERENCES {catalog}.gold.cases (case_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.reporting.sar_reports ADD CONSTRAINT fk_sar_reports_disposition_id FOREIGN KEY (disposition_id) REFERENCES {catalog}.gold.case_dispositions (disposition_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.reporting.sar_reports ADD CONSTRAINT fk_sar_reports_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.reporting.regulatory_submissions ADD CONSTRAINT fk_regulatory_submissions_sar_id FOREIGN KEY (sar_id) REFERENCES {catalog}.reporting.sar_reports (sar_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.reporting.regulatory_submissions ADD CONSTRAINT fk_regulatory_submissions_customer_id FOREIGN KEY (customer_id) REFERENCES {catalog}.silver.customers (customer_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.reporting.regulatory_submissions ADD CONSTRAINT fk_regulatory_submissions_verification_id FOREIGN KEY (verification_id) REFERENCES {catalog}.gold.beneficial_owner_verifications (verification_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.governance.bwra_assessments ADD CONSTRAINT fk_bwra_assessments_risk_factors_version FOREIGN KEY (risk_factors_version) REFERENCES {catalog}.reference.risk_factor_versions (risk_factors_version) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.governance.bwra_assessments ADD CONSTRAINT fk_bwra_assessments_risk_category_weights_version FOREIGN KEY (risk_category_weights_version) REFERENCES {catalog}.reference.risk_category_weights (risk_category_weights_version) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.governance.bwra_assessments ADD CONSTRAINT fk_bwra_assessments_controls_quality_version FOREIGN KEY (controls_quality_version) REFERENCES {catalog}.reference.controls_quality (controls_quality_version) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
try:
    spark.sql("""
ALTER TABLE {catalog}.governance.bwra_publications ADD CONSTRAINT fk_bwra_publications_bwra_assessment_id FOREIGN KEY (bwra_assessment_id) REFERENCES {catalog}.governance.bwra_assessments (bwra_assessment_id) NOT ENFORCED
""".replace("{catalog}", catalog))
    applied += 1
except Exception as e:
    if "already exists" in str(e).lower() or "already been added" in str(e).lower():
        skipped += 1
    else:
        raise
print(f"foreign keys: {applied} applied, {skipped} already existed")
