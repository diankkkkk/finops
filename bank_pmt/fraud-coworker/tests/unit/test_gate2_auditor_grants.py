"""CS-10 (offline half): the auditor grant file gives the auditors group read access to the routing record and
nothing else, apply_grants applies it only once the group exists in the workspace, and the auditor check fails on a
planted MODIFY or any other grant beyond reading. The workspace half is tests/gates/test_gate2_auditor_grants.py."""
from src.schema.grants import apply_grants as G

CAT = "cat_x"
AUDITORS = "fraud-demo-auditors"
P = {"catalog": CAT, "auditors_group": AUDITORS}
RECORD = {f"{CAT}.fraud_ops.routing_change_audit", f"{CAT}.fraud_ops.routing_proposal", f"{CAT}.fraud.rule_version", f"{CAT}.fraud_ops.gate_run",
          # Rev 3 F8: the fraud-owned AI Gateway services' inference logs, read only.
          f"{CAT}.fraud_ops.fraud-chat_payload", f"{CAT}.fraud_ops.fraud-agent_payload"}


def grants():
    return G.uc_grants(G.render(G.AUDITOR_FILE.read_text(), P))


def test_the_file_grants_only_reads_and_only_to_the_auditors_group():
    g = grants()
    assert {x.principal for x in g} == {AUDITORS}
    assert {x.privilege for x in g} == {"USE CATALOG", "USE SCHEMA", "SELECT"}
    assert {x.object_key for x in g if x.privilege == "SELECT"} == RECORD
    assert not [x for x in g if x.privilege in G.MODIFYING]
    assert G.auditor_violations(g, AUDITORS) == []


def test_a_planted_modify_or_any_write_privilege_is_a_violation():
    planted = grants() | {G.Grant("TABLE", f"{CAT}.fraud.rule_version", AUDITORS, "MODIFY")}
    assert G.auditor_violations(planted, AUDITORS) == [
        f"auditors group {AUDITORS} holds MODIFY on TABLE {CAT}.fraud.rule_version"]
    inherited = grants() | {G.Grant("CATALOG", CAT, AUDITORS, "ALL PRIVILEGES")}
    assert G.auditor_violations(inherited, AUDITORS) == [f"auditors group {AUDITORS} holds ALL PRIVILEGES on CATALOG {CAT}"]
    create = grants() | {G.Grant("SCHEMA", f"{CAT}.fraud_ops", AUDITORS, "CREATE TABLE")}
    assert G.auditor_violations(create, AUDITORS)
    # Other principals' grants are not this check's business, and no group configured means no check.
    other = grants() | {G.Grant("TABLE", f"{CAT}.fraud.rule_version", "fraud-demo-approvers", "MODIFY")}
    assert G.auditor_violations(other, AUDITORS) == []
    assert G.auditor_violations(planted, "") == []


class _Groups:
    def __init__(self, names):
        self.names = names

    def list(self, filter):
        return [object() for n in self.names if f'"{n}"' in filter]


class _W:
    def __init__(self, names):
        self.groups = _Groups(names)


def test_the_file_applies_only_when_the_group_exists():
    assert G.auditor_grants(_W([]), {"catalog": CAT, "auditors_group": ""}) == ("", "off")
    assert G.auditor_grants(_W([]), {"catalog": CAT, "auditors_group": AUDITORS}) == ("", "pending")
    text, status = G.auditor_grants(_W([AUDITORS]), {"catalog": CAT, "auditors_group": AUDITORS})
    assert status == "on" and f"TO `{AUDITORS}`" in text and "${" not in text


def test_a_malformed_group_name_never_reaches_the_sql():
    import pytest

    with pytest.raises(ValueError):
        G.render(G.AUDITOR_FILE.read_text(), {"catalog": CAT, "auditors_group": "x`; DROP TABLE y; --"})


def test_the_jobs_pass_the_auditors_group():
    from pathlib import Path

    root = Path(G.__file__).resolve().parents[3]
    for f in ("resources/jobs_gates2.yml", "resources/jobs_demo.yml"):
        text = (root / f).read_text()
        assert '--auditors-group, "${var.auditors_group}"' in text, f
    assert "FRAUD_DEMO_AUDITORS_GROUP" in (root / "resources/app.yml").read_text()
