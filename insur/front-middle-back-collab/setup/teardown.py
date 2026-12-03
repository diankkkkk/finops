# Databricks notebook source
# MAGIC %md
# MAGIC # Teardown
# MAGIC Removes everything the `setup` job created for one bundle target:
# MAGIC - the UC schema, with its tables and inference tables (`DROP SCHEMA ... CASCADE`)
# MAGIC - the Postgres schema on the shared Lakebase instance
# MAGIC
# MAGIC Bundle-owned resources (apps, jobs) are removed afterwards by `databricks bundle destroy`;
# MAGIC `setup/teardown.sh` runs both. Safe to re-run; anything already gone is skipped.

# COMMAND ----------

# MAGIC %pip install databricks-sdk psycopg2-binary --upgrade
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

import uuid

import psycopg2
from psycopg2 import sql
from databricks.sdk import WorkspaceClient

dbutils.widgets.text("catalog", "financial_services")
dbutils.widgets.text("schema", "")
dbutils.widgets.text("lakebase_instance", "databricks-demos-shared")
dbutils.widgets.text("lakebase_database", "databricks_postgres")
dbutils.widgets.text("pg_schema", "")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
instance_name = dbutils.widgets.get("lakebase_instance")
database_name = dbutils.widgets.get("lakebase_database")
pg_schema = dbutils.widgets.get("pg_schema")

# Never drop the shared defaults, only per-target objects
assert schema and schema != "front-to-back-office-collaboration", f"Refusing to drop shared schema {schema!r}"
assert pg_schema and pg_schema != "public", f"Refusing to drop shared Postgres schema {pg_schema!r}"

w = WorkspaceClient()

# COMMAND ----------

# DBTITLE 1,Unity Catalog schema (tables, inference tables)
spark.sql(f"DROP SCHEMA IF EXISTS `{catalog}`.`{schema}` CASCADE")
print(f"✓ Dropped schema {catalog}.{schema}")

# COMMAND ----------

# DBTITLE 1,Lakebase Postgres schema
instance = w.database.get_database_instance(name=instance_name)
cred = w.database.generate_database_credential(request_id=str(uuid.uuid4()), instance_names=[instance_name])
conn = psycopg2.connect(
    host=instance.read_write_dns,
    dbname=database_name,
    user=w.current_user.me().user_name,
    password=cred.token,
    sslmode="require",
)
with conn, conn.cursor() as cur:
    cur.execute(sql.SQL("DROP SCHEMA IF EXISTS {} CASCADE").format(sql.Identifier(pg_schema)))
conn.close()
print(f"✓ Dropped Postgres schema {pg_schema} on {instance_name}/{database_name}")
