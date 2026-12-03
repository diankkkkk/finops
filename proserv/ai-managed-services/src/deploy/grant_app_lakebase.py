# Databricks notebook source
"""
Grant the App's service principal what it needs in the Lakebase database
(DAB setup-job task — replaces app/scripts/lakebase_grant_app_credential.sh on
the bundle path, so nothing runs on the deployer's machine).

The app's `postgres` binding (CAN_CONNECT_AND_CREATE) creates the SP's Postgres
role on `bundle deploy`. This task adds:
  - CREATE ON DATABASE   → the app creates + owns its `app` / `appkit` /
                           `drizzle` schemas on first boot (Drizzle migrations)
  - USAGE, CREATE + default privileges on `public`
  - best-effort ALL on `app` / `appkit` / `drizzle` if they already exist
Runs as the job owner (the bundle deployer = Lakebase project owner), with a
short-lived OAuth credential. Idempotent.

Parameters: app_name, lakebase_branch (projects/<p>/branches/<b>), pg_database
"""

# COMMAND ----------

try:
    import psycopg
except ModuleNotFoundError:
    import subprocess, sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "psycopg[binary]"])
    import psycopg

import os, tempfile, time
from databricks.sdk import WorkspaceClient

for k in ("app_name", "lakebase_branch", "pg_database"):
    dbutils.widgets.text(k, "", k)
APP_NAME, BRANCH, PG_DATABASE = (dbutils.widgets.get(k) for k in ("app_name", "lakebase_branch", "pg_database"))
assert all([APP_NAME, BRANCH, PG_DATABASE]), "app_name, lakebase_branch and pg_database are required"

w = WorkspaceClient()
sp = w.apps.get(name=APP_NAME).service_principal_client_id
assert sp, f"App '{APP_NAME}' has no service principal"
print(f"app SP: {sp}  branch: {BRANCH}  database: {PG_DATABASE}")

# COMMAND ----------

# The binding provisions the SP role asynchronously after the app is created —
# wait for it (up to ~5 min) rather than creating a competing role.
for attempt in range(30):
    roles = [r.status.postgres_role for r in w.postgres.list_roles(parent=BRANCH) if r.status]
    if sp in roles:
        break
    print(f"  waiting for the app SP's Postgres role ({attempt + 1}/30)…")
    time.sleep(10)
else:
    raise RuntimeError(f"No Postgres role for app SP {sp} in {BRANCH} — is the app's postgres binding deployed?")

# COMMAND ----------

ENDPOINT = f"{BRANCH}/endpoints/primary"
host = w.postgres.get_endpoint(name=ENDPOINT).status.hosts.host
user = w.current_user.me().user_name
token = w.postgres.generate_database_credential(endpoint=ENDPOINT).token
# libpq reads the short-lived token from a private 0600 temp file, removed
# right after connecting.
_fd, _cred = tempfile.mkstemp()
with os.fdopen(_fd, "w") as f:
    f.write(f"{host}:5432:{PG_DATABASE}:{user}:{token}\n")
os.chmod(_cred, 0o600)
try:
    conn = psycopg.connect(host=host, dbname=PG_DATABASE, user=user, sslmode="require",
                           autocommit=True, passfile=_cred)
finally:
    os.remove(_cred)

q = lambda s: '"' + s.replace('"', '""') + '"'
SQL = [
    f"GRANT CREATE ON DATABASE {q(PG_DATABASE)} TO {q(sp)}",
    f"GRANT USAGE, CREATE ON SCHEMA public TO {q(sp)}",
    f"GRANT ALL ON ALL TABLES IN SCHEMA public TO {q(sp)}",
    f"GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO {q(sp)}",
    f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON TABLES TO {q(sp)}",
    f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT ALL ON SEQUENCES TO {q(sp)}",
]
with conn.cursor() as cur:
    for s in SQL:
        print(f"  {s}")
        cur.execute(s)
    # The app's own schemas: normally created + owned by the SP on first boot.
    # If they already exist (re-run), grant best-effort; skip if not owner.
    cur.execute("SELECT nspname FROM pg_namespace WHERE nspname IN ('app','appkit','drizzle')")
    for (s,) in cur.fetchall():
        try:
            for stmt in (f"GRANT ALL ON SCHEMA {q(s)} TO {q(sp)}",
                         f"GRANT ALL ON ALL TABLES IN SCHEMA {q(s)} TO {q(sp)}",
                         f"GRANT ALL ON ALL SEQUENCES IN SCHEMA {q(s)} TO {q(sp)}"):
                cur.execute(stmt)
            print(f"  granted on existing schema {s}")
        except psycopg.errors.InsufficientPrivilege:
            print(f"  schema {s} is owned by the SP already — skipping")
conn.close()
print("Lakebase grants applied")
