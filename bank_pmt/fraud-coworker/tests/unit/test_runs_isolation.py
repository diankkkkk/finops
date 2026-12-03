"""Per-presenter runs, slice 5: the RUNS gate's verdict and its refusal reading (src/gates/runs_isolation.py)."""
import asyncio
import sys
from pathlib import Path
from types import SimpleNamespace

import yaml
from fins_coworker import ApprovalDeniedError, ApprovalUnavailableError
from fins_coworker.runs import Hat, hat_grant_statements

from src.demo.hats import FRAUD_HAT_POLICY
from src.gates import plants, t5_kit
from src.gates import runs_isolation as g

ROOT = Path(__file__).resolve().parents[2]


def test_passes_only_when_every_refusal_holds_and_the_hats_were_joined():
    assert g.verdict(True, True, True, True)
    assert not g.verdict(False, True, True, True)  # regrant_group or auditor_writes: the group write got through
    assert not g.verdict(True, False, True, True)  # production refused too: not a per-branch refusal
    assert not g.verdict(True, True, False, True)  # quorum_one: a single approval executed
    assert not g.verdict(True, True, True, False)  # a probe hat was not joined: nothing was shown about it


def test_the_plants_are_declared():
    for p in ("regrant_group", "auditor_writes", "quorum_one"):
        plants.check("RUNS", p)


def test_auditor_writes_plants_the_write_on_the_auditor_hat_only():
    planted = g.policy_for("auditor_writes")
    assert g.policy_for("none") is FRAUD_HAT_POLICY
    assert 'GRANT INSERT, UPDATE ON routing.segment_routing_active TO "fraud-demo-approvers"' in hat_grant_statements(
        Hat.AUDITOR, "fraud-demo-approvers", planted)
    for hat in (Hat.VIEWER, Hat.CO_APPROVER):
        assert planted.grants[hat] == FRAUD_HAT_POLICY.grants[hat]


class Broker:
    def __init__(self, error=None, tripwire=None):
        self.error, self.tripwire = error, tripwire

    async def approve(self, proposal, *, identity, approved_at):
        return "envelope"

    async def execute_quorum(self, proposal, approvals, *, quorum, identity, issued, executed_at, lock):
        assert approvals == ["envelope"] and quorum == lock.quorum
        if self.tripwire is not None:
            self.tripwire.reached = True
        if self.error:
            raise self.error
        return {}, None


def test_only_the_quorums_own_refusal_before_the_transaction_counts():
    import datetime as dt
    now, lock = dt.datetime(2026, 11, 5, tzinfo=dt.timezone.utc), SimpleNamespace(quorum=2)

    def run(broker, tripwire):
        return asyncio.run(g.quorum_attempt(broker, "proposal", "me", lock, tripwire, now))

    t = SimpleNamespace(reached=False)
    assert run(Broker(ApprovalDeniedError("quorum of 2 needs 2 different approvers")), t)[0] is True
    assert run(Broker(), SimpleNamespace(reached=False)) == (False, "accepted")
    assert run(Broker(ApprovalDeniedError("approver lacks approve capability")), SimpleNamespace(reached=False))[0] is False
    t = SimpleNamespace(reached=False)
    assert run(Broker(ApprovalUnavailableError("halted"), tripwire=t), t)[0] is False


def test_the_gate_loads_the_apps_run_quorum_without_the_fastapi_app():
    run_record, run_quorum = t5_kit.load_live(ROOT, "run_record", "run_quorum")
    assert callable(run_quorum.lock_for) and callable(run_record.RunBook)


def test_the_gate_job_names_both_sps():
    job = yaml.safe_load((ROOT / "resources" / "jobs_gates2.yml").read_text())["resources"]["jobs"]["gate_runs"]
    params = job["tasks"][0]["spark_python_task"]["parameters"]
    assert params[params.index("--agent-sp") + 1] == "${var.agent_sp_application_id}"
    assert params[params.index("--app-sp") + 1] == "${var.app_sp_application_id}"


class Refusing:
    def __init__(self, exc):
        self.exc = exc

    def __call__(self, **kw):
        raise self.exc


def test_attempt_reads_a_postgres_privilege_refusal_and_nothing_else():
    InsufficientPrivilege = type("InsufficientPrivilege", (Exception,), {})
    refused, detail = g.attempt(Refusing(InsufficientPrivilege("permission denied for table segment_routing_active")), "h", "r", "t", "d")
    assert refused and "InsufficientPrivilege" in detail
    refused, _ = g.attempt(Refusing(TimeoutError("no route")), "h", "r", "t", "d")
    assert not refused


def test_t7_scans_exactly_the_schemas_the_governed_target_declares():
    """The bank catalog is shared by tiles (credit, 11/02): T7 scans the Fraud tile's own schemas, the ones its bundle
    target creates, plus the plant scratch, and nothing another tile owns."""
    from pathlib import Path

    import yaml

    from src.gates import t7_pan_scan as t7

    root = Path(__file__).resolve().parents[2]
    target = yaml.safe_load((root / "databricks.yml").read_text())["targets"]["governed"]
    declared = {s["name"] for s in target["resources"]["schemas"].values()}
    assert set(t7.TILE_SCHEMAS) == declared | {t7.PLANT_SCHEMA}


def test_the_session_catalog_is_set_before_the_app_ledger_runs_its_unqualified_sql():
    """The app's ledger SQL is unqualified (fraud_ops.routing_proposal), so the Spark session must be on the gate's
    catalog before UcProposalLedger wraps it (as t5_attempt does)."""
    src = (ROOT / "src" / "gates" / "runs_isolation.py").read_text()
    call = "spark.catalog.setCurrentCatalog(catalog)"
    assert call in src
    assert src.index(call) < src.index("UcProposalLedger(")
