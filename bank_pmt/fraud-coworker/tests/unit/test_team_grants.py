"""Teams by segment (coworker parity, Spencer 2026-11-13), offline half: team_uc_ddl.sql, team_uc_grants.sql and
team_lakebase.sql say what the design needs, the checks apply_grants_gate2 runs catch each way the workspace could
differ, and teams stay off for a target that sets no team groups. The live half (a domestic approver's upsert of a
cross-border routing row refused by Lakebase, and the row filters as a desk member) is a gate test to run after the job.
"""
import re

import pytest

from src.common.segments import all_segments, team_of
from src.schema.grants import apply_grants as G
from src.schema.grants import team_grants as T

from tests.unit.test_gate2_grants_iac import P

TEAMS = {"xb_team_group": "fraud-xb-desk", "dom_team_group": "fraud-dom-desk",
         "xb_approvers_group": "fraud-xb-approvers", "dom_approvers_group": "fraud-dom-approvers"}
V = {**P, **TEAMS}
XB, DOM = TEAMS["xb_approvers_group"], TEAMS["dom_approvers_group"]


def stmts(path):
    return [" ".join(s.split()) for s in G.statements(G.render(path.read_text(), V))]


# --- the switch -------------------------------------------------------------------------------------------------------


def test_teams_are_off_when_no_group_is_set():
    assert T.team_values({}) == {} and T.team_values({k: " " for k in T.TEAM_KEYS}) == {}
    assert T.team_values({k: "off" for k in T.TEAM_KEYS}) == {}  # the bundle default


def test_no_app_env_value_can_render_empty():
    """An app env entry whose value is empty fails `bundle run` ("Must specify environment variable source using either
    value or valueFrom"), as the 2026-11-17 deploy did. Every ${var.x} the app env reads needs a non-empty default, or
    is set per deploy (variable-overrides) and named here."""
    import yaml

    from tests.unit.test_gate2_grants_iac import ROOT
    app = yaml.safe_load((ROOT / "resources" / "app.yml").read_text())
    env = app["resources"]["apps"]["demo_app"]["config"]["env"]
    defaults = {}
    for f in (ROOT / "resources").glob("*.yml"):
        for k, v in (yaml.safe_load(f.read_text()) or {}).get("variables", {}).items():
            defaults[k] = v.get("default") if isinstance(v, dict) else v
    for k, v in (yaml.safe_load((ROOT / "databricks.yml").read_text()).get("variables") or {}).items():
        defaults[k] = v.get("default") if isinstance(v, dict) else v
    set_per_deploy = {"auditors_group", "genie_space_id", "lakebase_host", "agent_sp_application_id", "app_data_mode",
                      "catalog", "lakebase_project_id", "chat_gateway_model", "per_presenter_runs"}
    empty = []
    for e in env:
        m = re.fullmatch(r"\$\{var\.(\w+)\}", str(e.get("value", "")))
        if m and m[1] not in set_per_deploy and not str(defaults.get(m[1], "") or "").strip():
            empty.append(e["name"])
    assert empty == []


def test_teams_need_all_four_distinct_well_formed_groups():
    assert T.team_values(TEAMS) == TEAMS
    with pytest.raises(ValueError, match="missing: dom_approvers_group"):
        T.team_values({**TEAMS, "dom_approvers_group": ""})
    with pytest.raises(ValueError, match="not a group name"):
        T.team_values({**TEAMS, "xb_team_group": "x'); DROP TABLE t; --"})
    with pytest.raises(ValueError, match="four different"):
        T.team_values({**TEAMS, "dom_approvers_group": XB})


# --- the UC files -----------------------------------------------------------------------------------------------------


def test_row_filters_cover_the_batch_tables_and_never_the_cdf_table():
    ddl = stmts(T.UC_DDL_FILE)
    filtered = {re.search(r"ALTER TABLE `[^`]+`\.`([^`]+)`\.`([^`]+)` SET ROW FILTER `[^`]+`\.`[^`]+`\.`([^`]+)`", s).groups()
                for s in ddl if "SET ROW FILTER" in s}
    assert filtered == set(T.ROW_FILTERED)
    assert not any("routing_proposal`" in s and "SET ROW FILTER" in s for s in ddl)  # CDF + DESCRIBE HISTORY (attestor)
    view = next(s for s in ddl if "CREATE OR REPLACE VIEW" in s)
    assert "`v_routing_proposal_team`" in view and "forall(segment_codes, s ->" in view


def test_the_filter_restricts_only_desk_members_and_follows_the_segment_rule():
    fn = next(s for s in stmts(T.UC_DDL_FILE) if "`team_segment_visible`(segment_code STRING)" in s)
    assert "ELSE TRUE END" in fn  # neither desk (the SPs, jobs, auditors, deployer): not narrowed, so no job reads zero rows
    assert f"is_account_group_member('{TEAMS['xb_team_group']}')" in fn
    assert "segment_code = 'FALLBACK'" in fn and "segment_code = 'HERO'" in fn
    # The SQL letter test is the same rule as segments.team_of for every real code.
    assert {c[3] for c in all_segments() if team_of(c) == "cross_border"} == {"X"}
    assert {c[3] for c in all_segments() if team_of(c) == "domestic"} == {"D"}


def test_the_view_grants_are_the_proposal_readers():
    grants = G.uc_grants(G.render(T.UC_GRANTS_FILE.read_text(), V))
    assert {(g.principal, g.privilege) for g in grants} == {(P["approvers_group"], "SELECT"), (P["readers_group"], "SELECT")}
    assert {g.object_key for g in grants} == {f"{P['catalog']}.fraud_ops.v_routing_proposal_team"}


class _Spark:
    def __init__(self, existing):
        self.existing, self.ran = set(existing), []
        self.catalog = self

    def tableExists(self, name):
        return name in self.existing

    def sql(self, stmt):
        self.ran.append(stmt)


def test_a_row_filter_on_a_table_not_created_yet_is_pending_not_an_error():
    cat = P["catalog"]
    spark = _Spark({f"`{cat}`.`fraud_ops`.`routing_change_audit`"})
    pending = T.apply_ddl(spark, G.render(T.UC_DDL_FILE.read_text(), V), G.statements)
    assert sorted(pending) == ["fraud.segment_metrics", "fraud_ops.feed_event"]
    assert any("routing_change_audit` SET ROW FILTER" in s for s in spark.ran)
    assert sum("CREATE OR REPLACE" in s for s in spark.ran) == 3  # two functions and the view always run


def test_row_filter_drift():
    good = {(s, t): fn for s, t, fn in T.ROW_FILTERED}
    assert T.row_filter_findings(good) == []
    assert T.row_filter_findings({**good, ("fraud", "segment_metrics"): None}) == [
        "fraud.segment_metrics has row filter None, expected 'team_segment_visible'"]
    pending = {k: v for k, v in good.items() if k != ("fraud_ops", "feed_event")}
    assert T.row_filter_findings(pending) == []  # not created yet: pending, not drift


# --- the Lakebase file ------------------------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def pg():
    tables = {"features": ["card_features", "vendor_signals"], "routing": ["segment_routing_active"],
              "approvals": ["coworker_approval_claims", "coworker_approval_executions"], "agent": []}
    text = G.render(G.LAKEBASE_FILE.read_text(), V) + "\n" + G.render(T.LAKEBASE_FILE.read_text(), V)
    return G.pg_grants(text, lambda s: tables[s])


def test_each_team_role_holds_what_the_approvers_role_holds(pg):
    def rights(role):
        return {(g.object, g.privilege) for g in pg if g.role == role}

    assert rights(XB) == rights(DOM) == rights(P["approvers_group"])


def test_rls_is_on_and_reads_stay_whole():
    s = stmts(T.LAKEBASE_FILE)
    assert "ALTER TABLE routing.segment_routing_active ENABLE ROW LEVEL SECURITY" in s
    assert not any("FORCE ROW LEVEL SECURITY" in x for x in s)  # the owner (seed, reset) bypasses
    assert "CREATE POLICY routing_read ON routing.segment_routing_active FOR SELECT USING (true)" in s


def test_the_file_and_the_checker_agree():
    created = {}
    for s in stmts(T.LAKEBASE_FILE):
        m = re.match(r'CREATE POLICY (\w+) ON routing\.segment_routing_active FOR (\w+)(?: TO "([^"]+)")?'
                     r"(?: USING \((.*?)\))?(?: WITH CHECK \((.*)\))?$", s)
        if m:
            created[m[1]] = (m[2], m[3] or "public", T._norm(m[4]), T._norm(m[5]))
    expected = {p.name: (p.command, p.roles[0], T._norm(p.using), T._norm(p.check)) for p in T.expected_policies(V)}
    assert created == expected


def _as_postgres_reports(policies):
    """pg_policies' own spelling: casts and extra parentheses."""
    def pgify(e):
        return None if e is None else f"({e.replace(chr(39) + 'X' + chr(39), chr(39) + 'X' + chr(39) + '::text')})"
    return {p._replace(using=pgify(p.using), check=pgify(p.check)) for p in policies}


def test_policy_drift():
    exp = T.expected_policies(V)
    assert T.policy_findings(True, _as_postgres_reports(exp), V) == []
    assert T.policy_findings(False, exp, V) == ["row-level security is off on routing.segment_routing_active"]
    no_dom_write = {p for p in exp if p.name != "routing_update_domestic"}
    assert T.policy_findings(True, no_dom_write, V) == ["RLS policy routing_update_domestic is missing on routing.segment_routing_active"]
    widened = {p._replace(using="true", check="true") if p.name == "routing_update_cross_border" else p for p in exp}
    assert len(T.policy_findings(True, widened, V)) == 1 and "routing_update_cross_border differs" in T.policy_findings(True, widened, V)[0]
    extra = exp | {T.Policy("let_everyone_write", "UPDATE", ("public",), "true", "true")}
    assert T.policy_findings(True, extra, V) == ["undeclared RLS policy let_everyone_write on routing.segment_routing_active"]


def test_the_team_roles_are_allowed_writers_and_no_one_else_is(pg):
    sps = (P["app_sp"], P["agent_sp"], P["scoring_sp"])
    owner = "deployer@example.com"
    grantees = [(g.role, g.privilege) for g in pg if g.object == G.ROUTING_ACTIVE]
    assert G.pg_write_violations(pg, grantees, P["approvers_group"], sps, owner, (XB, DOM)) == []
    # Without the team roles declared, their writes are violations: the check is not vacuous.
    assert G.pg_write_violations(pg, grantees, P["approvers_group"], sps, owner) != []
