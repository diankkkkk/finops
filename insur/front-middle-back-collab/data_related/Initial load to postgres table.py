# Databricks notebook source
# MAGIC %pip install databricks-sdk psycopg2-binary --upgrade
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

# DBTITLE 1,Cell 4
# Rollback any failed transaction and reconnect
try:
    conn.rollback()
except:
    pass

try:
    conn.close()
except:
    pass

# Reconnect
import psycopg2
from psycopg2 import sql
from databricks.sdk import WorkspaceClient
import uuid

dbutils.widgets.text("catalog", "financial_services")
dbutils.widgets.text("schema", "front-to-back-office-collaboration")
dbutils.widgets.text("lakebase_instance", "databricks-demos-shared")
dbutils.widgets.text("lakebase_database", "databricks_postgres")
dbutils.widgets.text("pg_schema", "public")
dbutils.widgets.text("reconciliation_app_name", "")
catalog = dbutils.widgets.get("catalog")
schema = dbutils.widgets.get("schema")
instance_name = dbutils.widgets.get("lakebase_instance")
database_name = dbutils.widgets.get("lakebase_database")
pg_schema = dbutils.widgets.get("pg_schema")
reconciliation_app_name = dbutils.widgets.get("reconciliation_app_name")
# One table per industry for the Reconciliation app's "Switch Industry" menu (written by setup/generate_reference_data.py)
BREAK_TABLES = ["reconciliation_breaks", "reconciliation_breaks_life", "reconciliation_breaks_pc", "reconciliation_breaks_reinsurance"]

w = WorkspaceClient()
instance = w.database.get_database_instance(name=instance_name)
cred = w.database.generate_database_credential(request_id=str(uuid.uuid4()), instance_names=[instance_name])

conn = psycopg2.connect(
    host = instance.read_write_dns,
    dbname = database_name,
    user = w.current_user.me().user_name,
    password = cred.token,
    sslmode = "require"
)


# COMMAND ----------


# (Re)create each table so re-runs start clean, then bulk-load it from its UC source
create_table_sql = """
CREATE SCHEMA IF NOT EXISTS {schema};
DROP TABLE IF EXISTS {table};
CREATE TABLE {table} (
  "BreakID" TEXT,
  "ValuationDate" DATE,
  "PortfolioID" TEXT,
  "AssetID" TEXT,
  "FieldName" TEXT,
  "IBORValue" DOUBLE PRECISION,
  "ABORValue" DOUBLE PRECISION,
  "Difference" DOUBLE PRECISION,
  "BreakStatus" TEXT,
  "RootCause" TEXT
);
"""
batch_size = 1000

for table_name in BREAK_TABLES:
    pg_table = sql.SQL("{}.{}").format(sql.Identifier(pg_schema), sql.Identifier(table_name))
    cur = conn.cursor()
    cur.execute(sql.SQL(create_table_sql).format(schema=sql.Identifier(pg_schema), table=pg_table))
    conn.commit()

    source_df = spark.table(f"`{catalog}`.`{schema}`.{table_name}")
    headers = source_df.columns
    quoted_headers = [f'"{h}"' for h in headers]
    insert_sql = sql.SQL(f"INSERT INTO {{}} ({', '.join(quoted_headers)}) VALUES ({', '.join(['%s'] * len(headers))})").format(pg_table)

    rows, count = [], 0
    for row in source_df.toLocalIterator():
        rows.append(list(row))
        if len(rows) == batch_size:
            cur.executemany(insert_sql, rows)
            conn.commit()
            count += len(rows)
            rows = []
    if rows:
        cur.executemany(insert_sql, rows)
        conn.commit()
        count += len(rows)

    cur.execute(sql.SQL('SELECT COUNT(*) FROM {}').format(pg_table))
    print(f"✓ Loaded {count:,} rows into {pg_schema}.{table_name} (table now has {cur.fetchone()[0]:,})")
    cur.close()

# COMMAND ----------

# DBTITLE 1,Grant the Reconciliation app access
# The app's service principal gets a Postgres role through its `database` app resource (resources/apps.yml)
if reconciliation_app_name:
    app_sp = w.apps.get(name=reconciliation_app_name).service_principal_client_id
    cur = conn.cursor()
    cur.execute(sql.SQL("GRANT USAGE ON SCHEMA {} TO {}").format(sql.Identifier(pg_schema), sql.Identifier(app_sp)))
    for table_name in BREAK_TABLES:
        pg_table = sql.SQL("{}.{}").format(sql.Identifier(pg_schema), sql.Identifier(table_name))
        cur.execute(sql.SQL("GRANT SELECT, UPDATE ON {} TO {}").format(pg_table, sql.Identifier(app_sp)))
    conn.commit()
    cur.close()
    print(f"✓ Granted {reconciliation_app_name} ({app_sp}) access to {', '.join(BREAK_TABLES)} in {pg_schema}")
