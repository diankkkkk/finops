"""Grant the suite app's service principal read access to the screening Lakebase.

The Screening scene runs in-process in the suite app and reads `payments_live` (plus the subject
profile/accounts/threshold tables) from the `afc_demo` database on the `afc-screening-rt` project,
authenticating as the app's service principal via a per-connection OAuth credential. Postgres accepts
that credential only if the service principal is registered as a Lakebase OAuth role and holds the
in-database privileges — neither of which any app resource binding provides (an autoscaling project
cannot be attached as an app database resource). This script registers the role and grants it.

Read-only by design: the scene only SELECTs. The RTM pipeline and seed write as the deploying user.

Run locally:  python demo/payment_network/notebooks/lakebase_grant.py --profile fevm-afc --app-name afc-demo
Idempotent + fail-loud.
"""
from __future__ import annotations

import argparse
import json
import subprocess

import psycopg

PROFILE, PROJECT, DB, APP_NAME = "afc", "afc-screening-rt", "afc_demo", "afc-demo"


def _cli(args):
    return json.loads(subprocess.run(["databricks", *args, "--profile", PROFILE, "-o", "json"],
                                     capture_output=True, text=True, check=True).stdout)


def _resolve_app_sp() -> str:
    """The app's service-principal client id, read from the app itself.

    The app SP does not exist until the app is created, so it cannot be a static value — resolve it
    from the deployed app. Fail loud if the app or its SP is not available yet.
    """
    app = _cli(["apps", "get", APP_NAME])
    sp = (app.get("service_principal_client_id") or "").strip()
    if not sp:
        raise RuntimeError(
            f"app {APP_NAME!r} has no service_principal_client_id yet — deploy the app and wait for it "
            f"to be RUNNING, then re-run. Without the SP the Screening scene cannot connect.")
    return sp


def _admin_conn(dbname: str):
    branch = f"projects/{PROJECT}/branches/production"
    host = _cli(["postgres", "list-endpoints", branch])[0]["status"]["hosts"]["host"]
    token = _cli(["postgres", "generate-database-credential", f"{branch}/endpoints/primary"])["token"]
    user = _cli(["current-user", "me"])["userName"]
    return psycopg.connect(host=host, port=5432, dbname=dbname, user=user, password=token,
                           sslmode="require", autocommit=True)


def main():
    global PROFILE, PROJECT, DB, APP_NAME
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", default=PROFILE)
    ap.add_argument("--project", default=PROJECT)
    ap.add_argument("--database", default=DB)
    ap.add_argument("--app-name", default=APP_NAME)
    ap.add_argument("--app-service-principal", default="",
                    help="Override the app SP client id (blank = resolve from --app-name)")
    a = ap.parse_args()
    PROFILE, PROJECT, DB, APP_NAME = a.profile, a.project, a.database, a.app_name
    sp = a.app_service_principal.strip() or _resolve_app_sp()
    print(f"Screening Lakebase grant — SP {sp} on {DB} ({PROJECT})")
    with _admin_conn(DB) as conn:
        conn.execute("CREATE EXTENSION IF NOT EXISTS databricks_auth")
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname=%s", (sp,)).fetchone():
            conn.execute("SELECT databricks_create_role(%s, 'SERVICE_PRINCIPAL')", (sp,))
            print(f"  created Lakebase OAuth role {sp}")
        else:
            print(f"  Lakebase role {sp} already exists")
        conn.execute(f'GRANT CONNECT ON DATABASE "{DB}" TO "{sp}"')
        conn.execute(f'GRANT USAGE ON SCHEMA public TO "{sp}"')
        conn.execute(f'GRANT SELECT ON ALL TABLES IN SCHEMA public TO "{sp}"')
        conn.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO "{sp}"')
        ok = conn.execute("SELECT has_database_privilege(%s,%s,'CONNECT'), has_schema_privilege(%s,'public','USAGE')",
                          (sp, DB, sp)).fetchone()
        if not (ok and ok[0] and ok[1]):
            raise RuntimeError(f"grant verification failed for {sp}: CONNECT/USAGE = {ok}")
    print("  granted + verified read access")


if __name__ == "__main__":
    main()
