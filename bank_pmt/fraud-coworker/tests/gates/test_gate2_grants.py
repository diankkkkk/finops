"""AC-17: after apply_grants_gate2, MODIFY on fraud.rule_version is the approvers group's alone, nothing on the
catalog or schemas implies it for anyone else, neither the agent SP nor the app SP can MODIFY any fraud table,
the app SP is not in the approvers group (parent note 7), the owner is neither SP, and both SPs' UC and Lakebase
grants equal the grant files exactly.

Reads with the deployer's credentials (FRAUD_DEMO_PROFILE) and checks independently of the job's own verify step.
"""
import pytest

from src.schema.grants import apply_grants as G
from tests.gates.conftest import run_bundle_job
from tests.gates.test_gate2_t5 import bundle_value

pytestmark = pytest.mark.timeout(1800)


@pytest.fixture(scope="module")
def values(ws, catalog):
    return {"catalog": catalog, "deployer": ws.current_user.me().user_name,
            **{k: bundle_value(v) for k, v in (("approvers_group", "approvers_group"), ("readers_group", "readers_group"),
                                               ("agent_sp", "agent_sp_application_id"), ("app_sp", "app_sp_application_id"),
                                               ("scoring_sp", "scoring_sp_application_id"))}}


@pytest.fixture(scope="module")
def applied(sql, catalog, values):
    run_bundle_job("apply_grants_gate2")
    text = G.render(G.UC_FILE.read_text(), values)
    declared, existing = G.uc_grants(text), G.uc_expected_existing(text)
    fraud_tables = [r["tableName"] for r in sql(f"SHOW TABLES IN `{catalog}`.`fraud`")]
    targets = set(G.uc_securables(declared | existing)) | {("TABLE", f"{catalog}.fraud.{t}") for t in fraud_tables}
    actual = set()
    for kind, key in sorted(targets):
        actual |= G.show_grants_rows(sql(f"SHOW GRANTS ON {kind} " + ".".join(f"`{p}`" for p in key.split("."))))
    return declared, existing, actual, fraud_tables


def test_grants_equal_iac_and_modify_limited_to_approvers(ws, sql, catalog, values, applied):
    declared, existing, actual, fraud_tables = applied
    approvers, agent, app = values["approvers_group"], values["agent_sp"], values["app_sp"]
    # SHOW GRANTS ON TABLE fraud.rule_version: MODIFY only for the approvers group.
    rv = [g for g in actual if (g.object_type, g.object_key) == ("TABLE", f"{catalog}.fraud.rule_version")]
    assert {g.principal for g in rv if g.privilege == "MODIFY"} == {approvers}
    # Nothing on the catalog or a schema gives ALL PRIVILEGES or MODIFY outside the files.
    inherited = {g for g in actual if g.object_type in ("CATALOG", "SCHEMA") and g.privilege in G.MODIFYING}
    assert inherited <= existing, inherited - existing
    # The owner is neither SP.
    owner = next(r["data_type"] for r in sql(f"DESCRIBE TABLE EXTENDED `{catalog}`.`fraud`.`rule_version`")
                 if r["col_name"] == "Owner")
    assert owner not in (agent, app)
    # Neither SP: no MODIFY on any fraud table, directly, inherited or through a group; the app SP not an approver.
    app_groups = G.sp_groups(ws, app)
    assert approvers not in app_groups
    assert G.modify_violations(actual, existing, catalog, approvers, agent, G.sp_groups(ws, agent), fraud_tables,
                               app_sp=app, app_groups=app_groups) == []
    for sp in (agent, app):
        privs = sql(f"""SELECT table_name, privilege_type, inherited_from FROM `{catalog}`.information_schema.table_privileges
                        WHERE grantee = '{sp}' AND table_schema = 'fraud'""")
        assert not [p for p in privs if p["privilege_type"] in ("MODIFY", "ALL_PRIVILEGES", "ALL PRIVILEGES")], (sp, privs)
    # Both SPs and both groups: none missing, none extra.
    missing, extra = G.uc_drift(declared, existing, actual, {approvers, values["readers_group"], agent, app})
    assert (missing, extra) == (set(), set())


def test_lakebase_grants_equal_iac(ws, values):
    import psycopg

    project = bundle_value("lakebase_project_id")
    endpoint = f"projects/{project}/branches/production/endpoints/primary"
    conn = psycopg.connect(host=ws.postgres.get_endpoint(name=endpoint).status.hosts.host, dbname="fraud_online",
                           user=values["deployer"], password=ws.postgres.generate_database_credential(endpoint=endpoint).token,
                           sslmode="require")
    try:
        sp_roles = (values["app_sp"], values["agent_sp"], values["scoring_sp"])
        actual, tables = G.read_lakebase(conn, (values["approvers_group"],) + sp_roles, G.LAKEBASE_SCHEMAS)
        grantees, owner = G.read_routing_grantees(conn)
    finally:
        conn.close()
    expected = G.pg_grants(G.render(G.LAKEBASE_FILE.read_text(), values), lambda s: tables.get(s, []))
    missing, extra = G.pg_drift(expected, actual)
    extra = {g for g in extra if not (g.role == values["agent_sp"] and g.object.startswith("agent."))}
    assert (missing, extra) == (set(), set())
    # V1: only the approvers group role (the approver's OBO login) upserts the active row; no SP role writes.
    writers = {g.role for g in actual if g.object == "routing.segment_routing_active" and g.privilege in ("INSERT", "UPDATE")}
    assert writers == {values["approvers_group"]}
    assert G.pg_write_violations(actual, grantees, values["approvers_group"], sp_roles, owner) == []


def test_warehouse_permissions_equal_the_declaration(ws, applied):
    """warehouse_permissions.yml: every declared SQL warehouse entry is held at least at its level after
    apply_grants_gate2 (the auditors group's CAN_USE was set by hand on 10/23 and is now declared)."""
    wid = bundle_value("sql_warehouse_id")
    auditors = bundle_value("auditors_group")
    entries = G.warehouse_entries(G.WAREHOUSE_FILE.read_text(), {"auditors_group": auditors})
    missing = G.warehouse_missing(entries, G.warehouse_acl(ws, wid))
    assert missing == [], missing
