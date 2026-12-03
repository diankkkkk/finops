# /// script
# requires-python = ">=3.10"
# dependencies = ["databricks-sdk==0.146.0", "psycopg[binary]==3.2.10"]
# ///
"""Workspace-side setup steps that used to be manual (see scripts/setup.sh for the order).

  app         create the Databricks App if missing; attach the warehouse (CAN_USE) and, if
              configured, the Lakebase database (CAN_CONNECT_AND_CREATE) as app resources
  grants      UC grants for the app service principal on the demo catalog/schema
  embedding   allow the app's domain to embed AI/BI dashboards (workspace setting; needs admin)
  lakebase    create the Lakebase instance if missing, the helix_chat tables, and SP grants
  teardown    remove the app, Lakebase instance, and the embedding-domain entry

Every step is idempotent. All config comes from helix.config.env via scripts/helix_env.py.
Usage: uv run -q scripts/setup_workspace.py <step>
"""
from __future__ import annotations

import sys
import time
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import helix_env  # noqa: E402

from databricks.sdk import WorkspaceClient  # noqa: E402
from databricks.sdk.errors import NotFound, ResourceDoesNotExist  # noqa: E402
from databricks.sdk.service import apps as A  # noqa: E402
from databricks.sdk.service.sql import StatementState  # noqa: E402

HELIX_CHAT_DDL = [
    "CREATE SCHEMA IF NOT EXISTS helix_chat",
    """CREATE TABLE IF NOT EXISTS helix_chat.conversations (
        id TEXT PRIMARY KEY, persona_id TEXT NOT NULL, user_email TEXT, title TEXT,
        created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), last_message_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
        message_count INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS helix_chat.messages (
        id BIGSERIAL PRIMARY KEY,
        conversation_id TEXT NOT NULL REFERENCES helix_chat.conversations(id) ON DELETE CASCADE,
        role TEXT NOT NULL, content TEXT NOT NULL, persona_id TEXT, pathname TEXT, mas_route TEXT,
        latency_ms INTEGER, error TEXT, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW())""",
    "CREATE INDEX IF NOT EXISTS idx_conversations_persona ON helix_chat.conversations (persona_id, last_message_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_conversations_user ON helix_chat.conversations (user_email, last_message_at DESC)",
    "CREATE INDEX IF NOT EXISTS idx_messages_convo ON helix_chat.messages (conversation_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_messages_route ON helix_chat.messages (mas_route)",
]


def client(cfg) -> WorkspaceClient:
    return WorkspaceClient(profile=cfg["HELIX_PROFILE"])


def sql(w: WorkspaceClient, warehouse: str, stmt: str) -> None:
    r = w.statement_execution.execute_statement(warehouse_id=warehouse, statement=stmt, wait_timeout="50s")
    while r.status.state in (StatementState.PENDING, StatementState.RUNNING):
        time.sleep(1)
        r = w.statement_execution.get_statement(r.statement_id)
    if r.status.state != StatementState.SUCCEEDED:
        raise RuntimeError(f"{r.status.error.message if r.status.error else r.status.state}\n  {stmt}")


def lakebase_exists(w: WorkspaceClient, cfg) -> bool:
    if not cfg.get("HELIX_LAKEBASE_INSTANCE"):
        return False
    try:
        w.database.get_database_instance(cfg["HELIX_LAKEBASE_INSTANCE"])
        return True
    except (NotFound, ResourceDoesNotExist):
        return False


def app_resources(w: WorkspaceClient, cfg) -> list[A.AppResource]:
    res = [A.AppResource(name="sql-warehouse", sql_warehouse=A.AppResourceSqlWarehouse(
        id=cfg["HELIX_WAREHOUSE_ID"], permission=A.AppResourceSqlWarehouseSqlWarehousePermission.CAN_USE))]
    # The database resource can only point at an existing instance; the lakebase step creates it
    # and then calls attach_resources again.
    if lakebase_exists(w, cfg):
        res.append(A.AppResource(name="database", database=A.AppResourceDatabase(
            instance_name=cfg["HELIX_LAKEBASE_INSTANCE"], database_name="databricks_postgres",
            permission=A.AppResourceDatabaseDatabasePermission.CAN_CONNECT_AND_CREATE)))
    return res


def step_app(cfg) -> None:
    w = client(cfg)
    name = cfg["HELIX_APP_NAME"]
    try:
        app = w.apps.get(name)
        print(f"  app {name}: exists")
    except (NotFound, ResourceDoesNotExist):
        print(f"  app {name}: creating (compute start takes a few minutes)")
        app = w.apps.create_and_wait(A.App(name=name, description="Helix data-provider demo"))
    attach_resources(w, cfg, app)


def wait_compute_settled(w: WorkspaceClient, name: str, timeout_s: int = 900):
    """Apps can only be updated when compute is ACTIVE or STOPPED (a just-provisioned app, e.g. the
    blank one the FINS gateway creates, is STARTING for a few minutes)."""
    deadline = time.time() + timeout_s
    while True:
        app = w.apps.get(name)
        state = app.compute_status.state.value if app.compute_status and app.compute_status.state else "?"
        if state in ("ACTIVE", "STOPPED", "ERROR"):
            return app
        if time.time() > deadline:
            sys.exit(f"✗ app {name} compute still {state} after {timeout_s}s; re-run setup.sh")
        print(f"  app {name}: compute {state}, waiting")
        time.sleep(15)


def attach_resources(w: WorkspaceClient, cfg, app=None) -> None:
    """Keep anything else already attached to the app, (re)declare ours."""
    name = cfg["HELIX_APP_NAME"]
    app = wait_compute_settled(w, name)
    mine = app_resources(w, cfg)
    ours = {r.name for r in mine}
    keep = [r for r in (app.resources or []) if r.name not in ours]
    w.apps.update(name, A.App(name=name, description=app.description, resources=keep + mine))
    print(f"  app {name}: resources = {sorted(ours | {r.name for r in keep})}; SP {app.service_principal_client_id}")


def step_grants(cfg) -> None:
    env = helix_env.resolve(cfg)
    sp, cat, sch = env["HELIX_APP_SP"], cfg["HELIX_CATALOG"], cfg["HELIX_SCHEMA"]
    if not sp:
        sys.exit("✗ app has no service principal yet; run the app step first")
    w = client(cfg)
    for g in (f"GRANT USE CATALOG ON CATALOG `{cat}` TO `{sp}`",
              f"GRANT USE SCHEMA, SELECT ON SCHEMA `{cat}`.`{sch}` TO `{sp}`"):
        sql(w, cfg["HELIX_WAREHOUSE_ID"], g)
    print(f"  granted USE CATALOG {cat}, USE SCHEMA + SELECT {cat}.{sch} to app SP {sp}")


def _embedding_api(w):
    s = w.settings
    return s.aibi_dashboard_embedding_approved_domains, s.aibi_dashboard_embedding_access_policy


def step_embedding(cfg) -> None:
    from databricks.sdk.service import settings as S
    w = client(cfg)
    url = w.apps.get(cfg["HELIX_APP_NAME"]).url or ""
    domain = url.replace("https://", "").rstrip("/")
    if not domain:
        sys.exit("✗ app has no URL yet; run the app step first")
    domains_api, policy_api = _embedding_api(w)
    try:
        cur = domains_api.get()
        have = list(cur.aibi_dashboard_embedding_approved_domains.approved_domains or [])
        if domain not in have:
            domains_api.update(allow_missing=True, field_mask="aibi_dashboard_embedding_approved_domains.approved_domains",
                               setting=S.AibiDashboardEmbeddingApprovedDomainsSetting(
                                   etag=cur.etag, aibi_dashboard_embedding_approved_domains=
                                   S.AibiDashboardEmbeddingApprovedDomains(approved_domains=have + [domain])))
        pol = policy_api.get()
        ptype = pol.aibi_dashboard_embedding_access_policy.access_policy_type
        if ptype == S.AibiDashboardEmbeddingAccessPolicyAccessPolicyType.DENY_ALL_DOMAINS:
            policy_api.update(allow_missing=True, field_mask="aibi_dashboard_embedding_access_policy.access_policy_type",
                              setting=S.AibiDashboardEmbeddingAccessPolicySetting(
                                  etag=pol.etag, aibi_dashboard_embedding_access_policy=S.AibiDashboardEmbeddingAccessPolicy(
                                      access_policy_type=S.AibiDashboardEmbeddingAccessPolicyAccessPolicyType.ALLOW_APPROVED_DOMAINS)))
            ptype = "ALLOW_APPROVED_DOMAINS (was DENY_ALL_DOMAINS)"
        print(f"  dashboard embedding: {domain} approved; policy {getattr(ptype, 'value', ptype)}")
    except Exception as e:  # noqa: BLE001 - non-admins can't change workspace settings
        print(f"  ! dashboard embedding not configured ({str(e).splitlines()[0][:120]}).\n"
              f"    Ask a workspace admin: Settings > Security > Embed dashboards > allow approved domains, add {domain}")


def _pg_connect(w, cfg, host: str):
    import psycopg
    cred = w.database.generate_database_credential(request_id=str(uuid.uuid4()),
                                                   instance_names=[cfg["HELIX_LAKEBASE_INSTANCE"]])
    return psycopg.connect(host=host, port=5432, dbname="databricks_postgres", sslmode="require",
                           user=w.current_user.me().user_name, password=cred.token, autocommit=True)


def step_lakebase(cfg) -> None:
    from databricks.sdk.service.database import DatabaseInstance
    name = cfg.get("HELIX_LAKEBASE_INSTANCE")
    if not name:
        print("  Lakebase: HELIX_LAKEBASE_INSTANCE empty, skipped (dock history + live /audit disabled)")
        return
    w = client(cfg)
    try:
        inst = w.database.get_database_instance(name)
        print(f"  Lakebase {name}: exists ({inst.state.value if inst.state else '?'})")
    except (NotFound, ResourceDoesNotExist):
        print(f"  Lakebase {name}: creating CU_1 instance (several minutes)")
        inst = w.database.create_database_instance_and_wait(DatabaseInstance(name=name, capacity="CU_1"))
    for _ in range(60):  # wait until it accepts connections
        if inst.state and inst.state.value == "AVAILABLE":
            break
        time.sleep(10)
        inst = w.database.get_database_instance(name)
    attach_resources(w, cfg)  # now that the instance exists, give the app its `database` resource
    env = helix_env.resolve(cfg)
    sp = env["HELIX_APP_SP"]
    with _pg_connect(w, cfg, inst.read_write_dns) as conn:
        for stmt in HELIX_CHAT_DDL:
            conn.execute(stmt)
        # Attaching the `database` resource creates the SP's Postgres role, asynchronously.
        for _ in range(30):
            if conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (sp,)).fetchone():
                break
            time.sleep(10)
        else:
            sys.exit(f"✗ Postgres role for app SP {sp} never appeared; re-run setup.sh")
        for g in ('GRANT USAGE ON SCHEMA helix_chat TO "{sp}"',
                  'GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA helix_chat TO "{sp}"',
                  'GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA helix_chat TO "{sp}"'):
            conn.execute(g.format(sp=sp))
    print(f"  Lakebase {name}: helix_chat tables ready, app SP {sp} granted")


def step_teardown(cfg) -> None:
    from databricks.sdk.service import settings as S
    w = client(cfg)
    name = cfg["HELIX_APP_NAME"]
    domain = ""
    try:
        domain = (w.apps.get(name).url or "").replace("https://", "").rstrip("/")
        w.apps.delete(name)
        print(f"  app {name}: deleted")
    except (NotFound, ResourceDoesNotExist):
        print(f"  app {name}: already gone")
    if domain:
        try:
            domains_api, _ = _embedding_api(w)
            cur = domains_api.get()
            have = list(cur.aibi_dashboard_embedding_approved_domains.approved_domains or [])
            if domain in have:
                domains_api.update(allow_missing=True, field_mask="aibi_dashboard_embedding_approved_domains.approved_domains",
                                   setting=S.AibiDashboardEmbeddingApprovedDomainsSetting(
                                       etag=cur.etag, aibi_dashboard_embedding_approved_domains=
                                       S.AibiDashboardEmbeddingApprovedDomains(approved_domains=[d for d in have if d != domain])))
                print(f"  dashboard embedding: {domain} removed")
        except Exception as e:  # noqa: BLE001
            print(f"  ! could not remove embedding domain {domain}: {str(e).splitlines()[0][:100]}")
    lb = cfg.get("HELIX_LAKEBASE_INSTANCE")
    if lb:
        try:
            w.database.delete_database_instance(lb, purge=True)
            print(f"  Lakebase {lb}: deleted")
        except (NotFound, ResourceDoesNotExist):
            print(f"  Lakebase {lb}: already gone")


STEPS = {"app": step_app, "grants": step_grants, "embedding": step_embedding,
         "lakebase": step_lakebase, "teardown": step_teardown}

if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in STEPS:
        sys.exit(__doc__)
    STEPS[sys.argv[1]](helix_env.read_config())
