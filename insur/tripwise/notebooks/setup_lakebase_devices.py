# Databricks notebook source
# MAGIC %md
# MAGIC # Deploy Lakebase device-registration table
# MAGIC
# MAGIC Creates the `${lakebase_schema}.devices` table (and schema) in the Lakebase
# MAGIC (Postgres) instance that the app and `register_devices_streaming` use. Idempotent.
# MAGIC
# MAGIC **Params** — `lakebase_host`, `lakebase_instance_name`, `lakebase_endpoint`,
# MAGIC `lakebase_user`, `lakebase_schema`, `lakebase_database`. Autoscaling instances
# MAGIC authenticate via the postgres credentials API using `lakebase_endpoint`; provisioned
# MAGIC instances use `lakebase_instance_name`.

# COMMAND ----------

# MAGIC %pip install psycopg2-binary databricks-sdk --upgrade --quiet

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

import psycopg2
from databricks.sdk import WorkspaceClient

dbutils.widgets.text("lakebase_host", "", "Lakebase (Postgres) endpoint host")
dbutils.widgets.text("lakebase_instance_name", "", "Lakebase instance name (provisioned tier)")
dbutils.widgets.text("lakebase_endpoint", "", "Autoscaling Lakebase endpoint path")
dbutils.widgets.text("lakebase_user", "", "Postgres role (identity that runs this job)")
dbutils.widgets.text("lakebase_schema", "tripwise_demo", "Lakebase Postgres schema")
dbutils.widgets.text("lakebase_database", "databricks_postgres", "Lakebase database name")

LAKEBASE_HOST = dbutils.widgets.get("lakebase_host")
INSTANCE_NAME = dbutils.widgets.get("lakebase_instance_name")
LAKEBASE_ENDPOINT = dbutils.widgets.get("lakebase_endpoint")
LAKEBASE_USER = dbutils.widgets.get("lakebase_user")
LAKEBASE_SCHEMA = dbutils.widgets.get("lakebase_schema")
LAKEBASE_DATABASE = dbutils.widgets.get("lakebase_database")
LAKEBASE_PORT = 5432

# COMMAND ----------

w = WorkspaceClient()
if LAKEBASE_ENDPOINT:
    token = w.api_client.do("POST", "/api/2.0/postgres/credentials",
                            body={"endpoint": LAKEBASE_ENDPOINT})["token"]
else:
    token = w.database.generate_database_credential(instance_names=[INSTANCE_NAME]).token

conn = psycopg2.connect(host=LAKEBASE_HOST, port=LAKEBASE_PORT, database=LAKEBASE_DATABASE,
                        user=LAKEBASE_USER, password=token, sslmode="require")
conn.autocommit = True
cur = conn.cursor()

# COMMAND ----------

cur.execute(f"CREATE SCHEMA IF NOT EXISTS {LAKEBASE_SCHEMA}")
cur.execute(f"""
    CREATE TABLE IF NOT EXISTS {LAKEBASE_SCHEMA}.devices (
        device_id text PRIMARY KEY,
        driver_name text,
        registered_at timestamp,
        last_active timestamp,
        timestamp timestamp,
        registration_latitude double precision,
        registration_longitude double precision
    )
""")
print(f"Deployed {LAKEBASE_SCHEMA}.devices")

cur.close()
conn.close()

