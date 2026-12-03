"""AC-17 (offline half): the gate 2 grant files say exactly what D13 and FR-12 need, and the drift check the
apply_grants_gate2 job runs after applying them catches each way the workspace could differ.

The workspace half (SHOW GRANTS, information_schema, Lakebase has_table_privilege after the job ran) is
tests/gates/test_gate2_grants.py.
"""
import re
from pathlib import Path

import pytest

from src.schema.grants import apply_grants as G

ROOT = Path(__file__).resolve().parents[2]
CAT = "cat_x"
P = {"catalog": CAT, "deployer": "deployer@example.com", "approvers_group": "fraud-demo-approvers",
     "readers_group": "fraud-demo-readers", "agent_sp": "agent-0000", "app_sp": "app-1111", "scoring_sp": "score-2222"}
APPROVERS, READERS, AGENT, APP, SCORING = (P[k] for k in ("approvers_group", "readers_group", "agent_sp", "app_sp", "scoring_sp"))
FUNCTIONS = {f"{CAT}.fraud.{f}" for f in ("read_segment_metrics", "replay_routing", "draft_routing_proposal")}


@pytest.fixture(scope="module")
def uc():
    text = G.render(G.UC_FILE.read_text(), P)
    return G.uc_grants(text), G.uc_expected_existing(text)


@pytest.fixture(scope="module")
def pg():
    tables = {"features": ["card_features", "vendor_signals"], "routing": ["segment_routing_active"],
              "approvals": ["coworker_approval_claims", "coworker_approval_executions"], "agent": []}
    return G.pg_grants(G.render(G.LAKEBASE_FILE.read_text(), P), lambda s: tables[s])


def held(grants, principal, privilege=None):
    return {(g.object_type, g.object_key) for g in grants if g.principal == principal and privilege in (None, g.privilege)}


# --- the files ---

def test_render_binds_every_placeholder_and_rejects_injection():
    with pytest.raises(ValueError, match="unbound placeholders: app_sp"):
        G.render(G.UC_FILE.read_text(), {k: v for k, v in P.items() if k != "app_sp"})
    with pytest.raises(ValueError, match="not a principal name"):
        G.render(G.UC_FILE.read_text(), {**P, "agent_sp": "x` TO `everyone"})
    with pytest.raises(ValueError, match="not a principal name"):
        G.render(G.LAKEBASE_FILE.read_text(), {**P, "app_sp": 'a"; DROP SCHEMA routing; --'})


def test_uc_file_is_only_grants_to_the_four_principals(uc):
    declared, existing = uc
    assert {g.principal for g in declared} == {APPROVERS, READERS, AGENT, APP}
    assert existing == {G.Grant("CATALOG", CAT, P["deployer"], "ALL PRIVILEGES"), G.Grant("CATALOG", CAT, P["deployer"], "MANAGE")}
    assert not [g for g in declared if g.privilege == "ALL PRIVILEGES"]


def test_modify_on_rule_version_only_for_approvers(uc):
    declared, _ = uc
    rv = ("TABLE", f"{CAT}.fraud.rule_version")
    assert {g.principal for g in declared if (g.object_type, g.object_key) == rv and g.privilege == "MODIFY"} == {APPROVERS}
    # No schema- or catalog-level MODIFY anywhere: it would be inherited by every table below it (U1, R4).
    assert not [g for g in declared if g.object_type != "TABLE" and g.privilege in G.MODIFYING]
    # Parent note 7: the approver writes under OBO. The app SP may read rule_version and nothing more.
    assert {g.privilege for g in declared if g.principal == APP and (g.object_type, g.object_key) == rv} == {"SELECT"}


def test_app_sp_writes_no_fraud_table_and_approvers_write_the_audit(uc):
    """Note 7: T5 refuses the app SP's direct write. Its UC MODIFY is its own refusal rows (gate_t5), the injector's feed
    rows (FR-4) and the metered model-token rows (G9, fraud_ops.ai_spend), all in fraud_ops. Never a fraud table."""
    declared, _ = uc
    assert held(declared, APP, "MODIFY") == {("TABLE", f"{CAT}.fraud_ops.t5_refusal"), ("TABLE", f"{CAT}.fraud_ops.feed_event"),
                                             ("TABLE", f"{CAT}.fraud_ops.ai_spend"), ("TABLE", f"{CAT}.fraud_ops.ai_budget_events")}
    assert not [k for t, k in held(declared, APP, "MODIFY") if k.startswith(f"{CAT}.fraud.")]
    audit = ("TABLE", f"{CAT}.fraud_ops.routing_change_audit")
    assert {g.principal for g in declared if (g.object_type, g.object_key) == audit and g.privilege == "MODIFY"} == {APPROVERS}


def test_agent_sp_reads_executes_and_appends_only_its_own_tables(uc):
    declared, _ = uc
    assert held(declared, AGENT, "MODIFY") == {("TABLE", f"{CAT}.fraud_ops.routing_proposal"), ("TABLE", f"{CAT}.fraud_ops.t5_refusal")}
    assert not [k for t, k in held(declared, AGENT) if k.startswith(f"{CAT}.fraud.") and t == "TABLE"
                and k != f"{CAT}.fraud.segment_metrics" and k != f"{CAT}.fraud.rule_version"]
    assert {g.privilege for g in declared if g.principal == AGENT and g.object_key == f"{CAT}.fraud.rule_version"} == {"SELECT"}
    assert {k for t, k in held(declared, AGENT, "EXECUTE")} == FUNCTIONS
    assert not [g for g in declared if g.privilege == "EXECUTE" and g.principal != AGENT]
    assert {k for t, k in held(declared, AGENT, "USE SCHEMA")} == {f"{CAT}.{s}" for s in ("fraud", "fraud_ops", "idm_ext", "fraud_ml")}


def test_readers_and_approvers_share_the_obo_read_set(uc):
    declared, _ = uc
    reads = held(declared, READERS, "SELECT")
    # The approvers read tables the readers do not: the rule versions they write (fraud.rule_version), the request they insert
    # to press Reset the demo (fraud_ops.demo_reset_request), and Start my run's request and result (per-presenter runs:
    # readers cannot start a run; they watch one through fraud_ops.demo_run, which both read).
    assert reads == held(declared, APPROVERS, "SELECT") - {("TABLE", f"{CAT}.fraud.rule_version"),
                                                           ("TABLE", f"{CAT}.fraud_ops.demo_reset_request"),
                                                           ("TABLE", f"{CAT}.fraud_ops.run_request"),
                                                           ("TABLE", f"{CAT}.fraud_ops.run_result"),
                                                           ("TABLE", f"{CAT}.idm_ext.rule_version_run")}
    # Readers write one thing: their own Join a run request (ADR 0023 item 5).
    assert {g.privilege for g in declared if g.principal == READERS} == {"USE CATALOG", "USE SCHEMA", "SELECT", "MODIFY"}
    assert held(declared, READERS, "MODIFY") == {("TABLE", f"{CAT}.fraud_ops.run_join_request")}
    for t in ("fraud_ops.feed_event", "fraud.segment_metrics", "fraud_ops.routing_proposal", "fraud_ops.routing_change_audit",
              "idm_ext.v_authorization_enriched", "idm_ext.v_score_wide", "fraud_ops.t4_offline_result", "fraud_ops.t4_source_matrix",
              "fraud_ops.demo_run"):
        assert ("TABLE", f"{CAT}.{t}") in reads


def test_demo_run_is_read_by_the_screens_and_the_agent_and_written_by_nobody_here(uc):
    """The current demo run filter (DEMO-OPS 2026-10-24): the principals that show the screens, and the agent (it
    does not draft over an earlier run's draft: supersede.py), read fraud_ops.demo_run, read only. demo_reset writes it as
    the deployer, who owns the table."""
    declared, _ = uc
    table = ("TABLE", f"{CAT}.fraud_ops.demo_run")
    assert {g.principal for g in declared if (g.object_type, g.object_key) == table} == {APPROVERS, READERS, APP, AGENT}
    assert {g.privilege for g in declared if (g.object_type, g.object_key) == table} == {"SELECT"}


_APP_SQL = re.compile(r"\b(?:FROM|JOIN|INTO|MERGE INTO|HISTORY)\s+(?:table_changes\(')?([a-z_]+)\.([a-z_0-9]+)")


def test_every_uc_table_the_app_touches_is_granted(uc):
    """Cross-check with the app code: a live read of a table nobody was granted fails only in Phase B. The team proposal
    view is granted by team_uc_grants.sql (teams by segment), so its grants count too."""
    from src.schema.grants import team_grants

    team_values = {"xb_team_group": "xb-desk", "dom_team_group": "dom-desk", "xb_approvers_group": "xb-appr",
                   "dom_approvers_group": "dom-appr"}
    declared = uc[0] | G.uc_grants(G.render(team_grants.UC_GRANTS_FILE.read_text(), {**P, **team_values}))
    backend = ROOT / "app" / "src" / "fraud_false_decline_demo" / "backend"
    touched = {m.groups() for f in [backend / "datasource.py", *sorted((backend / "live").glob("*.py"))]
               for m in _APP_SQL.finditer(f.read_text())}
    uc_tables = {(s, t) for s, t in touched if s in ("fraud_ops", "fraud", "idm_ext")}
    assert ("fraud", "rule_version") in uc_tables and ("fraud_ops", "t5_refusal") in uc_tables  # not vacuous
    reachable = held(declared, APPROVERS) | held(declared, APP)
    assert sorted(f"{s}.{t}" for s, t in uc_tables if ("TABLE", f"{CAT}.{s}.{t}") not in reachable) == []


def test_reset_request_is_inserted_by_the_approvers_only(uc):
    """Reset the demo (10/24): the approver's press is one row on the approver's own session. Approvers hold SELECT
    (a serverless INSERT needs it) and MODIFY; nobody else, the app SP and the agent SP included, holds any grant on it."""
    declared, _ = uc
    table = ("TABLE", f"{CAT}.fraud_ops.demo_reset_request")
    assert {g.principal for g in declared if (g.object_type, g.object_key) == table} == {APPROVERS}
    assert {g.privilege for g in declared if (g.object_type, g.object_key) == table} == {"SELECT", "MODIFY"}
    assert {g.principal for g in declared if g.privilege == "MODIFY" and g.object_key == f"{CAT}.fraud_ops.demo_reset_request"} == {APPROVERS}


def test_override_is_recorded_by_the_approvers_only(uc):
    """Issue #89: an approver's override is one row on the approver's own session. Approvers hold SELECT and MODIFY; readers
    read the record beside the proposal (SELECT only); the app SP and the agent SP hold nothing on it. The override never
    writes routing, so no grant here touches fraud.rule_version or the routing audit."""
    declared, _ = uc
    table = ("TABLE", f"{CAT}.fraud_ops.routing_override")
    assert {(g.principal, g.privilege) for g in declared if (g.object_type, g.object_key) == table} == {
        (APPROVERS, "SELECT"), (APPROVERS, "MODIFY"), (READERS, "SELECT"),
    }
    assert {g.principal for g in declared if g.privilege == "MODIFY" and g.object_key == f"{CAT}.fraud_ops.routing_override"} == {APPROVERS}
    assert not {g.principal for g in declared if g.object_key == f"{CAT}.fraud_ops.routing_override"} & {AGENT, APP}


def test_lakebase_routing_write_is_the_approvers_role_only(pg):
    """V1: the active routing row is upserted only under the approver's OBO role (the approvers group role)."""
    routing = "routing.segment_routing_active"
    writers = {g.role for g in pg if g.object == routing and g.privilege in ("INSERT", "UPDATE", "DELETE", "TRUNCATE")}
    assert writers == {APPROVERS}
    assert {g.privilege for g in pg if g.role == APPROVERS and g.object == routing} == {"SELECT", "INSERT", "UPDATE"}
    # The app SP reads routing and holds nothing else in Lakebase.
    assert {(g.object, g.privilege) for g in pg if g.role == APP} == {("routing", "USAGE"), (routing, "SELECT")}
    assert {g.privilege for g in pg if g.role == SCORING and "." in g.object} == {"SELECT"}
    assert {g.privilege for g in pg if g.role == SCORING and "." not in g.object} == {"USAGE"}
    # The agent role exists only for its checkpointer schema.
    assert {(g.object, g.privilege) for g in pg if g.role == AGENT} == {("agent", "USAGE"), ("agent", "CREATE")}
    # The approval transaction may add claims but never update or delete one (a spent approval stays spent).
    assert {g.privilege for g in pg if g.role == APPROVERS and g.object.startswith("approvals.")} == {"SELECT", "INSERT"}


def test_lakebase_file_creates_the_approvers_group_role_and_revokes_the_old_app_write():
    stmts = [" ".join(x.split()) for x in G.statements(G.render(G.LAKEBASE_FILE.read_text(), P))]
    assert "CREATE EXTENSION IF NOT EXISTS databricks_auth" in stmts
    create = [x for x in stmts if "databricks_create_role" in x]
    assert len(create) == 1 and f"databricks_create_role('{APPROVERS}', 'GROUP')" in create[0]
    assert f"rolname = '{APPROVERS}'" in create[0]  # idempotent: a re-run after a rebuild does not fail
    assert f'REVOKE ALL ON routing.segment_routing_active FROM "{APP}"' in stmts
    assert f'REVOKE ALL ON ALL TABLES IN SCHEMA approvals FROM "{APP}"' in stmts


def test_lakebase_write_violations(pg):
    sps = (APP, AGENT, SCORING)
    owner = "deployer@example.com"
    grantees = [(g.role, g.privilege) for g in pg if g.object == G.ROUTING_ACTIVE] + [(owner, "INSERT")]
    assert G.pg_write_violations(pg, grantees, APPROVERS, sps, owner) == []
    app_write = G.PgGrant(APP, G.ROUTING_ACTIVE, "UPDATE")
    assert G.pg_write_violations(pg | {app_write}, grantees, APPROVERS, sps, owner) == [
        f"service principal role {APP} can UPDATE {G.ROUTING_ACTIVE}"]
    agent_claim = G.PgGrant(AGENT, "approvals.coworker_approval_claims", "INSERT")
    assert G.pg_write_violations(pg | {agent_claim}, grantees, APPROVERS, sps, owner) == [
        f"service principal role {AGENT} can INSERT approvals.coworker_approval_claims"]
    # A role the file never names is seen through the table's grant list.
    assert G.pg_write_violations(pg, grantees + [("someone@x", "DELETE")], APPROVERS, sps, owner) == [
        f"role someone@x can DELETE {G.ROUTING_ACTIVE}"]
    no_upsert = {g for g in pg if not (g.role == APPROVERS and g.privilege == "UPDATE")}
    assert G.pg_write_violations(no_upsert, grantees, APPROVERS, sps, owner) == [
        f"approvers role {APPROVERS} cannot upsert {G.ROUTING_ACTIVE}"]


def test_governance_ddl_has_change_data_feed_and_the_t5_columns():
    stmts = [s for s in G.statements(G.render(G.DDL_FILE.read_text(), P)) if s.startswith("CREATE TABLE")]
    # Nine: the eighth table plus idm_ext.rule_version_run (per-presenter runs' approved versions).
    assert len(stmts) == 9 and all(s.startswith("CREATE TABLE IF NOT EXISTS") for s in stmts)
    proposal = next(s for s in stmts if "`routing_proposal`" in s)
    assert "'delta.enableChangeDataFeed' = 'true'" in proposal and "delta_commit_version" not in proposal  # P10
    demo_run = next(s for s in stmts if "`demo_run`" in s)  # append only: a reset adds a row, never changes one
    for col in ("`run_id` STRING", "`started_at` TIMESTAMP", "`started_by` STRING", "`reset_job_run_id` STRING"):
        assert col in demo_run
    assert "'delta.appendOnly' = 'true'" in demo_run
    request = next(s for s in stmts if "`demo_reset_request`" in s)  # append only: a press adds a row, never changes one
    for col in ("`request_id` STRING", "`requested_at` TIMESTAMP", "`requested_by` STRING"):
        assert col in request
    assert "'delta.appendOnly' = 'true'" in request
    spend = next(s for s in stmts if "`ai_spend`" in s)  # append only: a metered call adds a row (G9)
    for col in ("`analyst` STRING", "`day` DATE", "`tokens` BIGINT"):
        assert col in spend
    assert "'delta.appendOnly' = 'true'" in spend
    budget = next(s for s in stmts if "`ai_budget_events`" in s)  # append only: a request or an approval adds a row (issue #82)
    for col in ("`kind` STRING", "`budget_window` STRING", "`tokens` BIGINT", "`self_approved` BOOLEAN"):
        assert col in budget
    assert "'delta.appendOnly' = 'true'" in budget
    override = next(s for s in stmts if "`routing_override`" in s)  # append only: an override adds a row (issue #89)
    for col in ("`override_id` STRING", "`subject_id` STRING", "`subject_hash` STRING", "`actor` STRING", "`reason` STRING",
                "`recorded_at` TIMESTAMP"):
        assert col in override
    assert "'delta.appendOnly' = 'true'" in override
    refusal = next(s for s in stmts if "`t5_refusal`" in s)
    for col in ("`run_id` STRING", "`layer`", "`principal`", "`refused` BOOLEAN", "`checksums_unchanged` BOOLEAN"):
        assert col in refusal


# --- the drift check apply_grants_gate2 runs after applying ---

def _rows(grants):
    return [{"Principal": g.principal, "ActionType": g.privilege.replace(" ", "_") if g.privilege == "ALL PRIVILEGES" else g.privilege,
             "ObjectType": g.object_type, "ObjectKey": g.object_key} for g in grants]


def _check(declared, existing, actual, groups=(), app_groups=()):
    missing, extra = G.uc_drift(declared, existing, actual, {APPROVERS, READERS, AGENT, APP})
    return missing, extra, G.modify_violations(actual, existing, CAT, APPROVERS, AGENT, list(groups),
                                               ["rule_version", "segment_metrics"], app_sp=APP, app_groups=list(app_groups))


def test_drift_check_passes_when_the_workspace_equals_the_files(uc):
    declared, existing = uc
    actual = G.show_grants_rows(_rows(declared | existing))
    assert actual == declared | existing  # ALL_PRIVILEGES from the API normalises to ALL PRIVILEGES
    assert _check(declared, existing, actual) == (set(), set(), [])


def test_drift_check_catches_each_kind_of_difference(uc):
    declared, existing = uc
    gone = G.Grant("TABLE", f"{CAT}.fraud_ops.t5_refusal", AGENT, "MODIFY")
    assert _check(declared, existing, declared - {gone} | existing)[0] == {gone}
    sneaked = G.Grant("TABLE", f"{CAT}.fraud.segment_metrics", AGENT, "MODIFY")
    _, extra, bad = _check(declared, existing, declared | existing | {sneaked})
    assert extra == {sneaked} and bad == ["agent SP can MODIFY fraud.segment_metrics"]
    # A14: MODIFY inherited from a schema grant to a group the agent SP is in. Not a grant to a gate 2 principal,
    # so only the effective check sees it.
    via_group = G.Grant("SCHEMA", f"{CAT}.fraud", "scratch-group", "MODIFY")
    _, extra, bad = _check(declared, existing, declared | existing | {via_group}, groups=["scratch-group"])
    assert extra == set()
    assert bad == ["MODIFY on fraud.rule_version held by scratch-group",
                   "agent SP can MODIFY fraud.rule_version through group scratch-group",
                   "agent SP can MODIFY fraud.segment_metrics through group scratch-group"]
    # Catalog ALL PRIVILEGES to anyone the files do not expect implies MODIFY on rule_version (U1).
    other = G.Grant("CATALOG", CAT, "someone@example.com", "ALL PRIVILEGES")
    assert _check(declared, existing, declared | existing | {other})[2] == ["MODIFY on fraud.rule_version held by someone@example.com"]


def test_drift_check_refuses_the_app_sp_as_an_approver_or_a_fraud_writer(uc):
    """Note 7: the app SP in fraud-demo-approvers would hold MODIFY on rule_version through the group, which
    no direct grant shows. Membership alone is a finding, and so is any effective fraud MODIFY."""
    declared, existing = uc
    actual = declared | existing
    assert _check(declared, existing, actual, app_groups=[APPROVERS])[2] == [
        "app SP can MODIFY fraud.rule_version through group fraud-demo-approvers",
        "app SP is a member of fraud-demo-approvers"]
    direct = G.Grant("TABLE", f"{CAT}.fraud.rule_version", APP, "MODIFY")
    _, extra, bad = _check(declared, existing, actual | {direct})
    assert extra == {direct}
    assert bad == ["MODIFY on fraud.rule_version held by app-1111", "app SP can MODIFY fraud.rule_version"]


def test_lakebase_drift_check(pg):
    assert G.pg_drift(pg, set(pg)) == (set(), set())
    agent_write = G.PgGrant(AGENT, "routing.segment_routing_active", "INSERT")
    assert G.pg_drift(pg, set(pg) | {agent_write}) == (set(), {agent_write})
    app_write = G.PgGrant(APP, "routing.segment_routing_active", "UPDATE")
    assert G.pg_drift(pg, set(pg) | {app_write}) == (set(), {app_write})
    approver_write = G.PgGrant(APPROVERS, "routing.segment_routing_active", "UPDATE")
    assert G.pg_drift(pg, set(pg) - {approver_write}) == ({approver_write}, set())


def test_grants_on_missing_tables_are_pending_not_applied():
    """10/21: fraud_ops.feed_event, fraud_ops.injector_pick and fraud.segment_metrics do not exist until their components run.
    Their grants are held back and reported; grants on existing tables still apply and are still verified."""
    from types import SimpleNamespace
    from src.schema.grants.apply_grants import split_pending
    have = {"c.fraud.rule_version"}
    seen = []
    # Spark's parser takes backtick-quoted parts; the names reach it quoted so a hyphen is legal (10/27).
    exists = lambda name: seen.append(name) or name.replace("`", "") in have  # noqa: E731
    spark = SimpleNamespace(catalog=SimpleNamespace(tableExists=exists, functionExists=lambda name: False))
    text = "\n".join(["GRANT SELECT ON TABLE `c`.`fraud`.`rule_version` TO `g`;",
                      "GRANT SELECT ON TABLE `c`.`fraud_ops`.`feed_event` TO `g`;",
                      "GRANT EXECUTE ON FUNCTION `c`.`fraud`.`read_segment_metrics` TO `g`;",
                      "GRANT USE SCHEMA ON SCHEMA `c`.`fraud_ops` TO `g`;"])
    kept, pending = split_pending(spark, text)
    assert pending == ["fraud.read_segment_metrics", "fraud_ops.feed_event"]
    assert "rule_version" in kept and "feed_event" not in kept and "USE SCHEMA" in kept
    assert all(n.startswith("`") for n in seen)


def test_platform_admin_role_is_not_a_routing_writer_violation():
    # 10/22: databricks_superuser (Lakebase admin, owner is a member) holds all rights by design; another role does not.
    from src.schema.grants.apply_grants import pg_write_violations
    grantees = [("databricks_superuser", "UPDATE"), ("someone_else", "INSERT")]
    bad = pg_write_violations([], grantees, "approvers", {"sp1"}, "owner")
    assert not any("databricks_superuser" in b for b in bad) and any("someone_else" in b for b in bad)


# --- review H1, H2: the approval record is append-only in Delta itself ---

def test_proposal_and_audit_are_append_only_in_the_ddl_and_the_migration():
    stmts = G.statements(G.render(G.DDL_FILE.read_text(), P))
    assert "routing_override" in G.APPEND_ONLY_TABLES  # issue #89: the override record is append only too
    for t in G.APPEND_ONLY_TABLES:
        create = next(s for s in stmts if s.startswith("CREATE TABLE") and f"`{t}`" in s)
        assert "'delta.appendOnly' = 'true'" in create, t
        assert f"ALTER TABLE `{CAT}`.`fraud_ops`.`{t}` SET TBLPROPERTIES ('delta.appendOnly' = 'true')" in stmts, t


class _PropSpark:
    def __init__(self, props):
        self.props = props

    def sql(self, stmt):
        table = re.search(r"`fraud_ops`\.`(\w+)`", stmt).group(1)
        value = self.props.get(table)
        rows = [] if value is None else [type("R", (), {"asDict": lambda self, v=value: {"key": "delta.appendOnly", "value": v}})()]
        return type("D", (), {"collect": lambda self: rows})()


def test_verify_reports_a_table_that_is_not_append_only():
    every = {"routing_proposal": "true", "routing_change_audit": "true", "demo_run": "true", "demo_reset_request": "true", "ai_spend": "true", "ai_budget_events": "true", "routing_override": "true"}
    assert G.append_only_missing(_PropSpark(every), CAT) == []
    assert G.append_only_missing(_PropSpark({**every, "demo_reset_request": "false"}), CAT) == ["demo_reset_request"]
    assert G.append_only_missing(_PropSpark({**every, "routing_change_audit": None}), CAT) == ["routing_change_audit"]
    assert G.append_only_missing(_PropSpark({**every, "demo_run": "false"}), CAT) == ["demo_run"]
    assert G.append_only_missing(_PropSpark({**every, "routing_proposal": "false"}), CAT) == ["routing_proposal"]


def test_no_code_updates_deletes_or_merges_the_approval_record():
    mutate = re.compile(r"\b(UPDATE|DELETE\s+FROM|MERGE\s+INTO|TRUNCATE(\s+TABLE)?|INSERT\s+OVERWRITE)\s+[`\w.{}$]*"
                        r"(routing_change_audit|routing_proposal)\b", re.I)
    hits = []
    for base in ("src", "app/src", "scripts", "resources"):
        for f in (ROOT / base).rglob("*"):
            if f.suffix in (".py", ".sql", ".sh", ".yml", ".ts", ".tsx") and "node_modules" not in f.parts:
                hits += [f"{f.relative_to(ROOT)}: {m.group(0)}" for m in mutate.finditer(f.read_text(errors="ignore"))]
    assert hits == []
