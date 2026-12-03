# Databricks notebook source
# MAGIC %md
# MAGIC # KYC — grant the intake app's service principal Lakebase access (idempotent)
# MAGIC The conversational intake app stores chat sessions + LangGraph checkpoints in the Lakebase
# MAGIC instance. On first startup it runs `ensure_schema()` + the checkpointer's `saver.setup()`,
# MAGIC which CREATE tables in schema `public` — so the app's service principal needs a Lakebase
# MAGIC OAuth role plus USAGE + CREATE on `public`. The DAB `CAN_CONNECT_AND_CREATE` resource binding
# MAGIC grants Databricks-level access; this notebook grants the Postgres-level privileges the SP's
# MAGIC role needs (the DAB binding does not do the in-database GRANT). Idempotent + fail-loud.
# MAGIC
# MAGIC Run once after the app + Lakebase instance exist (a task in the KYC app-provision job).

# COMMAND ----------
dbutils.widgets.text("lakebase_instance", "kyc-onboarding-db", "Lakebase instance name")
dbutils.widgets.text("app_name", "afc-kyc-intake", "The intake app (its SP is resolved automatically)")
dbutils.widgets.text("app_service_principal", "", "Override: the app's SP client id (blank = auto-resolve from app_name)")
lakebase_instance = dbutils.widgets.get("lakebase_instance")
app_name = dbutils.widgets.get("app_name").strip()
app_sp = dbutils.widgets.get("app_service_principal").strip()

# COMMAND ----------
import uuid as _uuid

from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

# Resolve the app's service-principal client id automatically from the app itself, so this runs as a
# plain `bundle run` with no hand-passed id (the app SP does not exist until the app is created, so it
# can't be a static config value). The widget is an override for edge cases. Fail-loud if neither the
# override is set NOR the app can be resolved — without the SP id the grant is meaningless.
if not app_sp:
    try:
        _app = w.apps.get(name=app_name)
        app_sp = (getattr(_app, "service_principal_client_id", None) or "").strip()
    except Exception as e:
        raise RuntimeError(
            f"could not resolve the SP for app {app_name!r}: {e}. Deploy the app first "
            f"(afc_kyc_intake), or pass app_service_principal explicitly. Fail-loud: without the SP "
            f"the app cannot create its chat tables and will crash on startup.")
    if not app_sp:
        raise RuntimeError(
            f"app {app_name!r} has no service_principal_client_id yet — its compute may still be "
            f"provisioning. Re-run after the app is RUNNING, or pass app_service_principal explicitly.")
    print(f"resolved app SP for {app_name}: {app_sp}")
instance = w.database.get_database_instance(name=lakebase_instance)
cred = w.database.generate_database_credential(
    request_id=str(_uuid.uuid4()), instance_names=[lakebase_instance])
me = w.current_user.me()

import psycopg

conn_str = (f"host={instance.read_write_dns} port=5432 dbname=databricks_postgres "
            f"user={me.user_name} password={cred.token} sslmode=require")
with psycopg.connect(conn_str, autocommit=True) as conn:
    conn.execute("CREATE EXTENSION IF NOT EXISTS databricks_auth")
    role_exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (app_sp,)).fetchone()
    if not role_exists:
        conn.execute("SELECT databricks_create_role(%s, 'SERVICE_PRINCIPAL')", (app_sp,))
        print(f"Created Lakebase OAuth role for SP {app_sp}")
    else:
        print(f"Lakebase role for SP {app_sp} already exists")
    conn.execute(f'GRANT CONNECT ON DATABASE databricks_postgres TO "{app_sp}"')
    conn.execute(f'GRANT USAGE ON SCHEMA public TO "{app_sp}"')
    conn.execute(f'GRANT CREATE ON SCHEMA public TO "{app_sp}"')
    conn.execute(f'GRANT ALL PRIVILEGES ON ALL TABLES IN SCHEMA public TO "{app_sp}"')
    conn.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL PRIVILEGES ON TABLES TO "{app_sp}"')
    # verify fail-loud
    ok = conn.execute("SELECT has_schema_privilege(%s,'public','CREATE'), "
                      "has_schema_privilege(%s,'public','USAGE')", (app_sp, app_sp)).fetchone()
    if not (ok and ok[0] and ok[1]):
        raise RuntimeError(f"Lakebase grant verification failed for {app_sp}: CREATE/USAGE = {ok}")
    print(f"Granted + verified Lakebase public-schema privileges for {app_sp}")

print("KYC Lakebase grant complete.")
