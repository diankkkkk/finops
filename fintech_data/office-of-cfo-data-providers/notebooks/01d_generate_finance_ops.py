# Databricks notebook source
# MAGIC %md
# MAGIC # Generate Finance-Ops Feeds — FP&A, Revenue Assurance, Support
# MAGIC
# MAGIC Bronze feeds for three PRD workflows not covered by the core generator:
# MAGIC
# MAGIC | Table | Grain | Powers |
# MAGIC |---|---|---|
# MAGIC | `finance_opex_other` | function × month | FP&A functional opex (Sales & Marketing, G&A) |
# MAGIC | `support_tickets` | ticket | Support-cost attribution → client profitability |
# MAGIC | `invoices` | contract × month | Revenue Assurance (billing reconciliation) |
# MAGIC
# MAGIC Content / Cloud / Personnel / Customer-Support opex are sourced from the gold layer
# MAGIC (real numbers) in the DLT pipeline; this notebook only generates the pieces that have
# MAGIC no upstream feed. Deterministic (`rand(SEED)`), Spark-native.

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("bronze_schema", "beacon_bronze")
CATALOG = dbutils.widgets.get("catalog")
BRONZE = dbutils.widgets.get("bronze_schema")
SEED = 20260603
DEMO_TODAY = "2026-06-01"
PERIOD_START = "2024-06-01"

spark.sql(f"USE CATALOG `{CATALOG}`")
spark.sql(f"USE SCHEMA `{BRONZE}`")

from pyspark.sql import functions as F
from pyspark.sql.window import Window

months_df = spark.sql(
    f"SELECT explode(sequence(date'{PERIOD_START}', date'{DEMO_TODAY}', interval 1 month)) AS month")
N_MONTHS = months_df.count()

# COMMAND ----------

# MAGIC %md ## 1. `finance_opex_other` — Sales & Marketing and G&A actuals
# MAGIC Generated as a share of recognized revenue with monthly noise (these functions have no
# MAGIC product-level feed; Content/Cloud/Personnel/Support come from the gold layer in DLT).

# COMMAND ----------

rev_by_month = (spark.table("gl_revenue")
                .groupBy("revenue_month").agg(F.sum("recognized_revenue_usd").alias("rev"))
                .withColumnRenamed("revenue_month", "month"))

opex_functions = spark.createDataFrame(
    [("Sales & Marketing", 0.120), ("G&A", 0.062)],
    ["function", "pct_of_revenue"])

finance_opex_other = (rev_by_month.crossJoin(opex_functions)
    .withColumn("noise", F.rand(SEED + 60) * 0.10 + 0.95)
    .withColumn("actual_usd", F.round(F.col("rev") * F.col("pct_of_revenue") * F.col("noise"), 2))
    .select("function", "month", "actual_usd"))
finance_opex_other.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("finance_opex_other")
print(f"finance_opex_other: {finance_opex_other.count()} rows")

# COMMAND ----------

# MAGIC %md ## 2. `support_tickets` — Zendesk-style support ticket feed
# MAGIC One row per ticket with handle time by priority; DLT turns handle-minutes into a
# MAGIC loaded support cost and rolls it up per client × month.

# COMMAND ----------

N_TICKETS = 32000

clients_idx = (spark.table("client_master").select("client_id", "tier")
               .withColumn("ci", F.row_number().over(Window.orderBy("client_id")) - 1))
n_clients = clients_idx.count()
products_idx = (spark.table("product_catalog").select("product_id")
                .withColumn("pi", F.row_number().over(Window.orderBy("product_id")) - 1))
n_products = products_idx.count()

priority_bounds = spark.createDataFrame(
    # priority, cumulative upper bound, base handle minutes
    [("P1 - Critical", 0.08, 140.0), ("P2 - High", 0.28, 70.0),
     ("P3 - Normal", 0.70, 28.0), ("P4 - Low", 1.00, 12.0)],
    ["priority", "hi", "base_minutes"])
pri_w = Window.orderBy("hi")
priority_bounds = priority_bounds.withColumn("lo", F.lag("hi", 1, 0.0).over(pri_w))

channels = spark.createDataFrame(
    [("Email", 0.45), ("Portal", 0.75), ("Phone", 0.92), ("Chat", 1.00)], ["channel", "hi"])
ch_w = Window.orderBy("hi")
channels = channels.withColumn("lo", F.lag("hi", 1, 0.0).over(ch_w))

tickets = (spark.range(N_TICKETS).withColumnRenamed("id", "tnum")
    .withColumn("ticket_id", F.format_string("TCK%07d", F.col("tnum")))
    .withColumn("ci", (F.rand(SEED + 61) * n_clients).cast("int"))
    .withColumn("pi", (F.rand(SEED + 62) * n_products).cast("int"))
    .withColumn("mo", (F.rand(SEED + 63) * N_MONTHS).cast("int"))
    .withColumn("opened_month", F.add_months(F.lit(PERIOD_START), F.col("mo")))
    .withColumn("u_pri", F.rand(SEED + 64))
    .withColumn("u_ch", F.rand(SEED + 65))
    .withColumn("m_noise", F.rand(SEED + 66) * 0.5 + 0.75)
    .join(F.broadcast(clients_idx), on="ci", how="left")
    .join(F.broadcast(products_idx), on="pi", how="left")
    .join(F.broadcast(priority_bounds),
          (F.col("u_pri") >= F.col("lo")) & (F.col("u_pri") < F.col("hi")), "left").drop("lo", "hi")
    .join(F.broadcast(channels),
          (F.col("u_ch") >= F.col("lo")) & (F.col("u_ch") < F.col("hi")), "left").drop("lo", "hi")
    # Tier-1 clients run heavier tickets
    .withColumn("tier_mult", F.when(F.col("tier") == "Tier 1", 1.4)
                .when(F.col("tier") == "Tier 2", 1.1).otherwise(0.9))
    .withColumn("handle_minutes",
                F.round(F.col("base_minutes") * F.col("m_noise") * F.col("tier_mult"), 1))
    .select("ticket_id", "client_id", "product_id", "opened_month",
            "priority", "channel", "handle_minutes"))
tickets.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("support_tickets")
print(f"support_tickets: {tickets.count()} rows")

# COMMAND ----------

# MAGIC %md ### `bronze_servicenow_incident` (ServiceNow Lakeflow Connect shape)
# MAGIC `support_tickets` is really landed by the **ServiceNow Lakeflow Connector** as `incident`
# MAGIC records (native field names: `sys_id`, `number`, `priority`, `opened_at`, `contact_type`,
# MAGIC `time_worked`, …). We reproduce the native object here; `01g_conform_servicenow` conforms
# MAGIC it back to canonical. One native carrier per canonical column → byte-identical round-trip.

# COMMAND ----------

# ServiceNow priority labels use a numeric prefix; carry the canonical label verbatim in `priority`
# and add the native `number`/`sys_id`/audit fields for connector fidelity.
servicenow_incident = (spark.table("support_tickets").select(
        F.col("ticket_id").alias("sys_id"),
        F.col("ticket_id").alias("number"),
        F.col("client_id").alias("u_account"),
        F.col("product_id").alias("u_product"),
        F.col("opened_month").alias("opened_at"),
        F.col("priority").alias("priority"),
        F.col("channel").alias("contact_type"),
        F.col("handle_minutes").alias("time_worked_minutes"),
        # native/audit flavor
        F.lit("Resolved").alias("state"),
        F.lit("csm_case").alias("sys_class_name"),
        F.col("opened_month").cast("timestamp").alias("sys_created_on"),
        F.current_timestamp().alias("sys_updated_on"),
    ))
servicenow_incident.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_servicenow_incident")
print(f"bronze_servicenow_incident: {spark.table('bronze_servicenow_incident').count()} rows")

# COMMAND ----------

# MAGIC %md ## 3. `invoices` — billing feed for Revenue Assurance
# MAGIC One invoice per active contract × month. Most are Paid and aligned to the subscription
# MAGIC amount (ACV/12); a deliberate minority are Disputed (over-billed) or Open (unpaid), and
# MAGIC under-billing surfaces later where observed overage was never invoiced.

# COMMAND ----------

contracts = spark.table("contracts_clm")

# Plant one clear, explainable over-billing case for the Revenue Assurance demo: Quill Alpha
# Group's automated invoices omit its negotiated ~18% contract discount, so invoiced runs
# consistently above recognized revenue. Resolved by name (all matching client_ids — client
# names are not unique) so it survives data regeneration and reads as over-billed at the
# client-name grain the Genie view aggregates on.
_target_name = "Quill Alpha Group"
_target_ids = [r["client_id"] for r in spark.table("client_master")
               .where(F.col("client_name") == _target_name).select("client_id").collect()]
_is_target = F.col("c.client_id").isin(_target_ids) if _target_ids else F.lit(False)
print(f"{_target_name} client_ids for over-billing case: {_target_ids}")

invoices = (contracts.alias("c").crossJoin(months_df.alias("m"))
    .where("m.month BETWEEN c.contract_start AND c.contract_end")
    .withColumn("subscription_usd", F.col("annual_contract_value_usd") / F.lit(12.0))
    .withColumn("r_status", F.rand(SEED + 70))
    .withColumn("r_amt", F.rand(SEED + 71))
    .withColumn("invoice_status",
                # Keep the target's invoices Paid so the over-bill reads as a clean recognized-vs-invoiced gap.
                F.when(_is_target, F.lit("Paid"))
                 .when(F.col("r_status") < 0.08, "Disputed")
                 .when(F.col("r_status") < 0.15, "Open")
                 .otherwise("Paid"))
    # Disputed invoices are over-billed by 8-30%; others billed at subscription (± small noise)
    .withColumn("invoiced_amount_usd",
                # Quill Alpha Group: automated invoice omits the ~18% contract discount → over-billed.
                F.when(_is_target, F.col("subscription_usd") * F.lit(1.18))
                 .when(F.col("invoice_status") == "Disputed",
                       F.col("subscription_usd") * (F.lit(1.08) + F.col("r_amt") * 0.22))
                 .otherwise(F.col("subscription_usd") * (0.98 + F.col("r_amt") * 0.04)))
    .withColumn("billing_basis",
                F.when(F.col("price_model") == "Usage", "Usage / Overage").otherwise("Subscription"))
    .withColumn("invoice_id",
                F.format_string("INV%07d", F.row_number().over(Window.orderBy("contract_id", "m.month"))))
    .select(
        "invoice_id",
        F.col("c.client_id").alias("client_id"),
        F.col("c.product_id").alias("product_id"),
        F.col("c.contract_id").alias("contract_id"),
        F.col("m.month").alias("invoice_month"),
        F.round("invoiced_amount_usd", 2).alias("invoiced_amount_usd"),
        "invoice_status", "billing_basis"))
invoices.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("invoices")
print(f"invoices: {invoices.count()} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. NetSuite source objects (Lakeflow Connect shape) — Invoice + GL opex
# MAGIC `invoices` and `finance_opex_other` are landed by the **NetSuite Lakeflow Connector** as an
# MAGIC AR `Invoice` transaction and monthly GL account balances. We reproduce the native NetSuite
# MAGIC shape here; `01f_conform_netsuite` conforms them back to canonical. One native carrier per
# MAGIC canonical column → byte-identical round-trip.

# COMMAND ----------

# ── bronze_netsuite_invoice (from invoices) — AR Invoice transaction ──
netsuite_invoice = (spark.table("invoices").select(
        F.col("invoice_id").alias("transaction_id"),
        F.col("invoice_id").alias("tran_id"),
        F.col("client_id").alias("entity_external_id"),
        F.col("product_id").alias("item_external_id"),
        F.col("contract_id").alias("contract_external_id"),
        F.date_format("invoice_month", "yyyy-MM").alias("posting_period"),
        F.col("invoice_month").alias("posting_period_date"),
        F.col("invoiced_amount_usd").alias("total"),
        F.col("invoice_status").alias("status"),
        F.col("billing_basis").alias("billing_basis"),
        # native/audit flavor
        F.lit("CustInvc").alias("transaction_type"),
        F.lit("USD").alias("currency"),
        F.lit("Beacon Data Group Inc.").alias("subsidiary"),
        F.current_timestamp().alias("lastmodifieddate"),
    ))
netsuite_invoice.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_netsuite_invoice")
print(f"bronze_netsuite_invoice: {spark.table('bronze_netsuite_invoice').count()} rows")

# ── bronze_netsuite_gl_opex (from finance_opex_other) — monthly GL account balances ──
opex_account_map = spark.createDataFrame(
    [("Sales & Marketing", "60000", "Sales & Marketing Expense"),
     ("G&A", "70000", "General & Administrative Expense")],
    ["function", "account_number", "account_name"])
netsuite_gl_opex = (spark.table("finance_opex_other")
    .join(F.broadcast(opex_account_map), on="function", how="left")
    .select(
        F.col("function").alias("department"),
        F.col("account_number"),
        F.col("account_name"),
        F.date_format("month", "yyyy-MM").alias("posting_period"),
        F.col("month").alias("posting_period_date"),
        F.col("actual_usd").alias("amount"),
        # native/audit flavor
        F.lit("USD").alias("currency"),
        F.lit("Beacon Data Group Inc.").alias("subsidiary"),
        F.lit(True).alias("posting"),
    ))
netsuite_gl_opex.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable("bronze_netsuite_gl_opex")
print(f"bronze_netsuite_gl_opex: {spark.table('bronze_netsuite_gl_opex').count()} rows")

# COMMAND ----------

dbutils.notebook.exit("OK: finance_opex_other, support_tickets, invoices generated (+ NetSuite native objects)")
