# Databricks notebook source
# MAGIC %md
# MAGIC # Sync TCO Serving Datasets → Lakebase Postgres
# MAGIC
# MAGIC The Scene 1 product drill-down needs sub-second lookups. Querying the gold Delta
# MAGIC tables through the SQL warehouse adds a few seconds per click, so we materialize the
# MAGIC (small) trailing-12-month serving datasets into **Lakebase Postgres** and let the app
# MAGIC read them with indexed point queries.
# MAGIC
# MAGIC | Postgres table (`beacon_cfo.*`) | Grain | Rows |
# MAGIC |---|---|---|
# MAGIC | `serving_product_tco` | product | ~18 |
# MAGIC | `serving_product_cost_components` | product × category × component × service_group | ~few hundred |
# MAGIC | `serving_product_tco_trend` | product × month | ~450 |
# MAGIC
# MAGIC Numbers are computed from `product_tco_monthly` + `product_cost_detail_monthly`, so they
# MAGIC reconcile exactly to the gold layer. `GRANT SELECT ... TO PUBLIC` so the app SP can read.

# COMMAND ----------

# MAGIC %pip install -q --upgrade "psycopg[binary]" "databricks-sdk>=0.81.0"
# MAGIC %restart_python

# COMMAND ----------

dbutils.widgets.text("catalog", "classic_stable_af2etd_catalog")
dbutils.widgets.text("gold_schema", "beacon_gold")
dbutils.widgets.text("lakebase_instance", "beacon-cfo-pulse-db")

CATALOG = dbutils.widgets.get("catalog")
GOLD = dbutils.widgets.get("gold_schema")
INSTANCE_NAME = dbutils.widgets.get("lakebase_instance")
PG_SCHEMA = "beacon_cfo"

from pyspark.sql import functions as F

# COMMAND ----------

# MAGIC %md ## 1. Compute TTM serving aggregates (Spark)

# COMMAND ----------

tco = spark.table(f"`{CATALOG}`.`{GOLD}`.product_tco_monthly")
detail = spark.table(f"`{CATALOG}`.`{GOLD}`.product_cost_detail_monthly")

current_month = tco.agg(F.max("month")).collect()[0][0]
window_start = F.add_months(F.lit(current_month), -11)
in_ttm = (F.col("month") >= window_start) & (F.col("month") <= F.lit(current_month))
print(f"as-of month: {current_month}")

# Per-product TTM totals
product_tco = (tco.where(in_ttm)
    .groupBy("product_id", "product_name", "product_family")
    .agg(
        F.sum("revenue_usd").alias("revenue_ttm_usd"),
        F.sum("content_cost_usd").alias("content_cost_ttm_usd"),
        F.sum("cloud_cost_usd").alias("cloud_cost_ttm_usd"),
        F.sum("cloud_cost_aws_usd").alias("cloud_cost_aws_ttm_usd"),
        F.sum("cloud_cost_azure_usd").alias("cloud_cost_azure_ttm_usd"),
        F.sum("cloud_cost_gcp_usd").alias("cloud_cost_gcp_ttm_usd"),
        F.sum("personnel_cost_usd").alias("personnel_cost_ttm_usd"),
        F.sum("total_tco_usd").alias("total_tco_ttm_usd"),
        F.sum("gross_margin_usd").alias("gross_margin_ttm_usd"),
        F.sum("operating_margin_usd").alias("operating_margin_ttm_usd"),
    )
    .withColumn("gross_margin_pct", F.col("gross_margin_ttm_usd") / F.col("revenue_ttm_usd"))
    .withColumn("operating_margin_pct", F.col("operating_margin_ttm_usd") / F.col("revenue_ttm_usd")))

# Headcount = allocated FTE in the current (as-of) month
fte_now = (tco.where(F.col("month") == F.lit(current_month))
           .select("product_id", F.col("personnel_fte").alias("personnel_fte")))
product_tco = product_tco.join(fte_now, on="product_id", how="left")

# Per-product cost components (TTM)
components = (detail.where(in_ttm)
    .groupBy("product_id", "cost_category", "component", "service_group")
    .agg(F.round(F.sum("cost_usd"), 2).alias("cost_usd"), F.round(F.sum("fte"), 2).alias("fte"))
    .where(F.col("cost_usd") != 0))

# Per-product monthly trend (all months)
trend = (tco.select(
    "product_id", "month",
    F.round("revenue_usd", 2).alias("revenue_usd"),
    F.round("content_cost_usd", 2).alias("content_cost_usd"),
    F.round("cloud_cost_usd", 2).alias("cloud_cost_usd"),
    F.round("personnel_cost_usd", 2).alias("personnel_cost_usd"),
    F.round("operating_margin_usd", 2).alias("operating_margin_usd")))

tco_rows = [r.asDict() for r in product_tco.collect()]
comp_rows = [r.asDict() for r in components.collect()]
trend_rows = [r.asDict() for r in trend.collect()]
print(f"rows → tco:{len(tco_rows)}  components:{len(comp_rows)}  trend:{len(trend_rows)}")

# COMMAND ----------

# MAGIC %md ## 2. Write to Lakebase Postgres

# COMMAND ----------

import uuid
import psycopg
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()
# Lakebase Autoscaling (Database Projects) — uses w.postgres, not w.database.
ENDPOINT = f"projects/{INSTANCE_NAME}/branches/production/endpoints/primary"
ep = w.postgres.get_endpoint(name=ENDPOINT)
cred = w.postgres.generate_database_credential(endpoint=ENDPOINT)
me = w.current_user.me()
pg_user = me.user_name if me.user_name else me.display_name
conn_str = (f"host={ep.status.hosts.host} port=5432 dbname=databricks_postgres "
            f"user={pg_user} password={cred.token} sslmode=require")

DDL = f"""
CREATE SCHEMA IF NOT EXISTS {PG_SCHEMA};

DROP TABLE IF EXISTS {PG_SCHEMA}.serving_product_tco;
CREATE TABLE {PG_SCHEMA}.serving_product_tco (
  product_id TEXT PRIMARY KEY, product_name TEXT, product_family TEXT,
  revenue_ttm_usd NUMERIC, content_cost_ttm_usd NUMERIC, cloud_cost_ttm_usd NUMERIC,
  cloud_cost_aws_ttm_usd NUMERIC, cloud_cost_azure_ttm_usd NUMERIC, cloud_cost_gcp_ttm_usd NUMERIC,
  personnel_cost_ttm_usd NUMERIC, total_tco_ttm_usd NUMERIC,
  gross_margin_ttm_usd NUMERIC, operating_margin_ttm_usd NUMERIC,
  gross_margin_pct NUMERIC, operating_margin_pct NUMERIC, personnel_fte NUMERIC
);

DROP TABLE IF EXISTS {PG_SCHEMA}.serving_product_cost_components;
CREATE TABLE {PG_SCHEMA}.serving_product_cost_components (
  product_id TEXT, cost_category TEXT, component TEXT, service_group TEXT,
  cost_usd NUMERIC, fte NUMERIC
);
CREATE INDEX idx_spcc_product ON {PG_SCHEMA}.serving_product_cost_components(product_id);

DROP TABLE IF EXISTS {PG_SCHEMA}.serving_product_tco_trend;
CREATE TABLE {PG_SCHEMA}.serving_product_tco_trend (
  product_id TEXT, month DATE, revenue_usd NUMERIC, content_cost_usd NUMERIC,
  cloud_cost_usd NUMERIC, personnel_cost_usd NUMERIC, operating_margin_usd NUMERIC
);
CREATE INDEX idx_sptt_product ON {PG_SCHEMA}.serving_product_tco_trend(product_id);
"""

TCO_COLS = ["product_id", "product_name", "product_family", "revenue_ttm_usd",
            "content_cost_ttm_usd", "cloud_cost_ttm_usd", "cloud_cost_aws_ttm_usd",
            "cloud_cost_azure_ttm_usd", "cloud_cost_gcp_ttm_usd", "personnel_cost_ttm_usd",
            "total_tco_ttm_usd", "gross_margin_ttm_usd", "operating_margin_ttm_usd",
            "gross_margin_pct", "operating_margin_pct", "personnel_fte"]
COMP_COLS = ["product_id", "cost_category", "component", "service_group", "cost_usd", "fte"]
TREND_COLS = ["product_id", "month", "revenue_usd", "content_cost_usd", "cloud_cost_usd",
              "personnel_cost_usd", "operating_margin_usd"]

def insert(cur, table, cols, rows):
    if not rows:
        return
    placeholders = ", ".join(["%s"] * len(cols))
    sql = f"INSERT INTO {PG_SCHEMA}.{table} ({', '.join(cols)}) VALUES ({placeholders})"
    cur.executemany(sql, [[r.get(c) for c in cols] for r in rows])

with psycopg.connect(conn_str, autocommit=True) as conn:
    with conn.cursor() as cur:
        cur.execute(DDL)
        insert(cur, "serving_product_tco", TCO_COLS, tco_rows)
        insert(cur, "serving_product_cost_components", COMP_COLS, comp_rows)
        insert(cur, "serving_product_tco_trend", TREND_COLS, trend_rows)
        # Let the app service principal (any connecting role) read the serving tables.
        cur.execute(f"GRANT USAGE ON SCHEMA {PG_SCHEMA} TO PUBLIC;")
        cur.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {PG_SCHEMA} TO PUBLIC;")
        cur.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {PG_SCHEMA} GRANT SELECT ON TABLES TO PUBLIC;")
        for t in ("serving_product_tco", "serving_product_cost_components", "serving_product_tco_trend"):
            cur.execute(f"SELECT COUNT(*) FROM {PG_SCHEMA}.{t};")
            print(f"  {t}: {cur.fetchone()[0]} rows")

dbutils.notebook.exit(f"OK: TCO serving datasets synced to Lakebase {INSTANCE_NAME}.{PG_SCHEMA}")
