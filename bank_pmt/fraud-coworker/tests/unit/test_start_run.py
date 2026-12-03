"""Per-presenter runs on the kit (ADR 0023 item 3): the pure parts of src/demo/start_run.py."""
from types import SimpleNamespace

import pytest
import yaml
from fins_coworker import runs as kit
from fins_coworker.databricks import runs as kit_db

from src.demo import start_run as s
from src.demo.hats import APP_SP_READS

OWNER = "marc.leprince@databricks.com"


def test_start_run_uses_the_kits_run_primitives_not_its_own_copies():
    assert s.run_branch_id is kit.run_branch_id and s.cap_refusal is kit.cap_refusal
    assert s.fork_branch is kit_db.fork_branch and s.apply_on_branch is kit_db.apply_on_branch
    assert s.RUN_TTL == kit.RUN_TTL and s.MAX_LIVE_RUNS == 20
    assert not hasattr(s, "branch_grant_statements")
    assert s.run_branch_id("1711f4ac-44ab-4a44-b6c1-b50a0a43cdea") == "run-1711f4ac"
    with pytest.raises(kit.RunError):
        s.run_branch_id("not-a-uuid")


def test_cap_refuses_at_twenty_and_not_before():
    assert s.cap_refusal(19) is None and s.cap_refusal(20).startswith("20 runs are live")


def test_owner_statements_create_the_record_take_the_group_write_and_grant_the_owner_the_co_approver_tables():
    stmts = s.owner_statements(OWNER, "fraud-demo-approvers", "app-1111")
    assert stmts[0] == s.RUN_DDL.read_text() and "CREATE SCHEMA IF NOT EXISTS run;" in stmts[0]
    assert stmts[1] == 'REVOKE INSERT, UPDATE ON routing.segment_routing_active FROM "fraud-demo-approvers"'
    assert f'GRANT SELECT, INSERT, UPDATE ON routing.segment_routing_active TO "{OWNER}"' in stmts
    assert f'GRANT SELECT, INSERT ON run.approval TO "{OWNER}"' in stmts
    assert 'GRANT USAGE ON SCHEMA run TO "app-1111"' in stmts
    assert [x for x in stmts if x.startswith("GRANT SELECT ON") and x.endswith('TO "app-1111"')] == [
        f'GRANT SELECT ON {t} TO "app-1111"' for t in APP_SP_READS]
    assert not [x for x in stmts if x.startswith("GRANT") and '"fraud-demo-approvers"' in x]
    with pytest.raises(kit.RunError):
        s.owner_statements('x"; DROP TABLE y; --', "fraud-demo-approvers", "app-1111")
    with pytest.raises(ValueError):
        s.owner_statements(OWNER, "fraud-demo-approvers", "")


def test_run_columns_are_added_once():
    assert s.missing_run_columns({"run_id", "started_at"}) == (
        "ADD COLUMNS (`presenter` STRING, `lakebase_branch` STRING, `expires_at` TIMESTAMP, `lakebase_host` STRING, "
        "`lakebase_endpoint` STRING)")
    assert s.missing_run_columns({"presenter", "lakebase_branch", "expires_at", "lakebase_host", "lakebase_endpoint"}) is None
    assert s.missing_run_columns({"proposal_id"}, s.PROPOSAL_COLUMNS) == "ADD COLUMNS (`run_id` STRING)"


def test_the_endpoint_is_waited_for_and_any_other_refusal_is_raised():
    calls, naps = [], []

    def soon(w, name):
        calls.append(name)
        if len(calls) < 3:
            raise kit.RunError("no_endpoint", "not yet")
        return SimpleNamespace(name=f"{name}/endpoints/primary")

    def never(w, name):
        raise kit.RunError("no_endpoint", "not yet")

    def gone(w, name):
        raise kit.RunError("bad_run_id", "no such run")

    assert s.ready_endpoint(object(), "b", sleep=naps.append, lookup=soon).name == "b/endpoints/primary"
    assert len(calls) == 3 and naps == [3.0, 3.0]
    with pytest.raises(kit.RunError, match="not yet"):
        s.ready_endpoint(object(), "b", tries=2, sleep=naps.append, lookup=never)
    with pytest.raises(kit.RunError, match="no such run"):
        s.ready_endpoint(object(), "b", sleep=naps.append, lookup=gone)


def test_the_join_tables_are_created_with_the_run_tables_and_append_only():
    ddl = " ".join(s.DDL)
    for t in ("run_request", "run_result", "run_join_request", "run_join_result"):
        assert f"`fraud_ops`.`{t}`" in ddl
    assert ddl.count("'delta.appendOnly' = 'true'") == 4


def test_the_job_passes_the_app_sp():
    job = yaml.safe_load((s.ROOT / "resources" / "jobs_demo.yml").read_text())["resources"]["jobs"]["start_run"]
    params = job["tasks"][0]["spark_python_task"]["parameters"]
    assert params[params.index("--app-sp") + 1] == "${var.app_sp_application_id}"
