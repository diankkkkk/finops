# Databricks notebook source
# MAGIC %md
# MAGIC # Apply Unity Catalog governance (defense-in-depth)
# MAGIC Adds a platform-level governance layer over the discovery corpus, complementing
# MAGIC (not replacing) the app's per-persona entitlement SQL:
# MAGIC   1. **Classification tags** (`classification = confidential`) on the client-identifying
# MAGIC      columns of `gold_discoverable_assets` (engagement_name, author_name, owner_partner_id).
# MAGIC   2. A **column-mask function** `mask_client_confidential` that returns the real value only
# MAGIC      for privileged principals (the app service principal, named admins, or the `admins`
# MAGIC      group) and masks it for everyone else.
# MAGIC   3. A **governed secure view** `gold_discoverable_assets_governed` that applies the mask to
# MAGIC      client name + author. Point Genie / dashboards / any external reader at this view to get
# MAGIC      entitlement-aware masking without touching the pipeline-managed materialized view.
# MAGIC
# MAGIC Idempotent (CREATE OR REPLACE / SET TAGS). Safe to run after the pipeline in the setup job.
# MAGIC The app itself keeps reading the unmasked mirror in Lakebase (it runs as the exempt app SP)
# MAGIC so the per-persona demo is unchanged.

# COMMAND ----------

dbutils.widgets.text("catalog", "proserv", "Catalog")
dbutils.widgets.text("schema", "knowledge_intelligence_hub", "Schema")
# Comma-separated principals (user emails / SP application-ids) exempt from masking, in
# addition to members of the `admins` account group. Default = the app SP for this deployment.
dbutils.widgets.text("privileged_principals",
                     "<app-service-principal-application-id>", "Exempt principals (CSV)")

catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
C = f"{catalog}.{schema}"
principals = [p.strip() for p in dbutils.widgets.get("privileged_principals").split(",") if p.strip()]
allow_list = ", ".join("'" + p.replace("'", "''") + "'" for p in principals) or "''"

# COMMAND ----------
# MAGIC %md ## 1. Classification tags on client-identifying columns

# COMMAND ----------

for col in ("engagement_name", "author_name", "owner_partner_id"):
    spark.sql(f"ALTER TABLE {C}.gold_discoverable_assets "
              f"ALTER COLUMN {col} SET TAGS ('classification' = 'confidential')")
print("tagged: engagement_name, author_name, owner_partner_id -> classification=confidential")

# COMMAND ----------
# MAGIC %md ## 2. Column-mask function (privileged principals + admins see full value)

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE FUNCTION {C}.mask_client_confidential(v STRING)
RETURNS STRING
RETURN CASE
  WHEN current_user() IN ({allow_list}) OR is_account_group_member('admins')
  THEN v
  ELSE '■ client-confidential (masked)'
END
""")
print("created function mask_client_confidential")

# COMMAND ----------
# MAGIC %md ## 3. Governed secure view (entitlement-aware masking)

# COMMAND ----------

spark.sql(f"""
CREATE OR REPLACE VIEW {C}.gold_discoverable_assets_governed AS
SELECT
  asset_id, title, content_type, format, practice, industry, geography,
  confidentiality_tier,
  {C}.mask_client_confidential(engagement_name) AS engagement_name,
  {C}.mask_client_confidential(author_name)     AS author_name,
  source_system, native_file_type, preview_uri, created_date, reuse_count,
  freshness_score, required_tier, required_practices
FROM {C}.gold_discoverable_assets
""")
print("created view gold_discoverable_assets_governed")

# COMMAND ----------

sample = spark.sql(
    f"SELECT engagement_name FROM {C}.gold_discoverable_assets_governed "
    f"WHERE engagement_name IS NOT NULL LIMIT 1").collect()
print("governance applied. sample (as current principal):", sample)
