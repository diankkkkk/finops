# Databricks notebook source
import pathlib
# Idempotent setup: safe to re-run. Creates the schema if missing, then CREATE OR REPLACE
# each table from data/ddl and reloads it from data/seed. setup/teardown_data.py undoes this.
dbutils.widgets.text("catalog", "")
dbutils.widgets.text("schema", "")
dbutils.widgets.text("suffix", "")
dbutils.widgets.text("seed_dir", "")  # workspace path of the deployed data/ dir
dbutils.widgets.text("app_principal", "")  # app service principal client ID to grant read access

catalog = dbutils.widgets.get("catalog")
schema  = dbutils.widgets.get("schema")
suffix  = dbutils.widgets.get("suffix")
seed_dir = dbutils.widgets.get("seed_dir")
app_principal = dbutils.widgets.get("app_principal")
if not (catalog and schema and seed_dir):
    raise ValueError("catalog, schema and seed_dir parameters are required")

# Catalog must already exist; the schema is created on first run in a clean workspace.
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {catalog}.{schema}")

# One table per DDL file — data/ddl is the single source of truth for what setup creates.
TABLES = sorted(p.stem for p in pathlib.Path(f"{seed_dir}/ddl").glob("*.sql"))

for t in TABLES:
    # Read DDL text via Python open() — works on serverless because seed_dir is a
    # /Workspace/... path that the driver filesystem exposes directly (no file: needed).
    ddl = pathlib.Path(f"{seed_dir}/ddl/{t}.sql").read_text()
    ddl = ddl.format(catalog=catalog, schema=schema, table=t, suffix=suffix)
    fqtn = f"{catalog}.{schema}.{t}{suffix}"
    spark.sql(ddl.replace("CREATE TABLE", "CREATE OR REPLACE TABLE", 1))
    df = (spark.read.format("csv")
          .option("header", "true").option("multiLine", "true")
          .option("quote", '"').option("escape", '"').option("nullValue", "")
          # ISO-8601 timestamps in CSVs: "2025-07-16T01:11:36.134Z"
          # XXX handles both Z (UTC) and +HH:MM offsets.
          .option("timestampFormat", "yyyy-MM-dd'T'HH:mm:ss.SSSXXX")
          .schema(spark.table(fqtn).schema)     # enforce the DDL's types on the CSV
          # Spark treats bare /Workspace/... paths as DBFS (prepends dbfs:) which fails.
          # Use file: scheme so Spark reads from the driver's local FS, where
          # /Workspace/... is FUSE-mounted on serverless compute nodes.
          .load(f"file:{seed_dir}/seed/{t}.csv"))
    df.write.mode("overwrite").insertInto(fqtn)
    cnt = spark.table(fqtn).count()
    print(f"{fqtn}: loaded {cnt} rows")
    if app_principal:
        spark.sql(f"GRANT SELECT ON TABLE {fqtn} TO `{app_principal}`")

# The app queries the tables as its service principal. USE CATALOG / USE SCHEMA may
# already be covered by a group grant, or need the catalog owner, so failures only warn.
if app_principal:
    for stmt in (f"GRANT USE CATALOG ON CATALOG {catalog} TO `{app_principal}`",
                 f"GRANT USE SCHEMA ON SCHEMA {catalog}.{schema} TO `{app_principal}`"):
        try:
            spark.sql(stmt)
        except Exception as e:
            print(f"WARNING: could not run '{stmt}': {e}")
