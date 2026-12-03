"""DEMO-OPS (src/demo/reset.py, src/demo/preflight.py, resources/jobs_demo.yml) on fakes: the rewind plan
refuses an unaudited write and otherwise deletes the approved versions and reactivates version 1; the reset's
verify finds every reason the demo is not at beat 1; the preflight passes a ready demo and each planted failure
fails exactly its own check; the job order puts the agent after create_functions and the pick after the agent."""
import copy
import json
import re
from pathlib import Path

import pytest
import yaml

from src.agent import supersede as S
from src.demo import preflight as P
from src.demo import reset as RS

ROOT = Path(__file__).resolve().parents[2]
CAT = "cat"
ROUTED = ["T3OXTRV", "T3PXTRV"]
WINDOW = {"window_start": "2026-10-07T00:00:00Z", "window_end": "2026-10-22T00:00:00Z"}
T4_RUN = "job-570_212_291_752_809"
T_STAR = 432.78


def v1(code, rid, status="active"):
    return {"rule_version_id": rid, "version_number": "1", "rule_version_status": status, "approved_by": RS.SEED_BY,
            "segment_code": code, "deciding_source": "network_di_rules", "decline_threshold": 700.0,
            "review_threshold": 650.0, "static_rules": [], "fraud_rule_id": rid - 1000}


# --- the rewind ---

def test_rewind_deletes_the_approved_versions_and_reactivates_version_1():
    versions = [v1("T3OXTRV", 3048, "superseded"), v1("T3PXTRV", 3056, "superseded"), v1("T1PDRET", 3001),
                {"rule_version_id": 2048002, "version_number": "2", "rule_version_status": "active", "approved_by": "a@x"},
                {"rule_version_id": 2056002, "version_number": "2", "rule_version_status": "active", "approved_by": "a@x"}]
    plan = RS.rewind_plan(versions, {(2048002, "2"), (2056002, "2")})
    assert plan == {"delete": [2048002, 2056002], "reactivate": [3048, 3056]}
    assert RS.rewind_plan([v1("T1PDRET", 3001)], set()) == {"delete": [], "reactivate": []}  # already at beat 1


def test_rewind_refuses_to_erase_an_unaudited_write():
    orphan = {"rule_version_id": 2048002, "version_number": "2", "rule_version_status": "active", "approved_by": "a@x"}
    with pytest.raises(SystemExit, match=r"orphans \['2048002 v2'\]"):
        RS.rewind_plan([v1("T3OXTRV", 3048, "superseded"), orphan], set())
    with pytest.raises(SystemExit, match=r"not from the seed \['3048'\]"):
        RS.rewind_plan([{**v1("T3OXTRV", 3048), "approved_by": "someone@x"}], set())


def test_rewind_sql_is_bound_to_the_plan_and_deletes_only_audited_rows():
    plan = {"delete": [2048002, 2056002], "reactivate": [3048, 3056]}
    stmt = " ".join(RS.rewind_sql(CAT, plan).split())
    assert stmt.startswith("MERGE INTO `cat`.`fraud`.`rule_version` t")
    assert "WHERE r.rule_version_id IN (2048002, 2056002) AND r.version_number <> '1'" in stmt
    assert "WHERE r.rule_version_id IN (3048, 3056) AND r.version_number = '1'" in stmt
    # A delete needs the audit row at statement time; the audit is only joined, never written.
    assert "JOIN (SELECT DISTINCT CAST(rule_version_id AS BIGINT) AS rule_version_id, version_number FROM `cat`.`fraud_ops`.`routing_change_audit`) a" in stmt
    assert "WHEN MATCHED AND s.action = 'delete' AND t.version_number <> '1' THEN DELETE" in stmt
    assert "USING (SELECT rule_version_id FROM" not in stmt  # no longer every row of the table
    assert RS.rewind_sql(CAT, {"delete": [], "reactivate": []}) is None
    assert "'reactivate' AS action" not in RS.rewind_sql(CAT, {"delete": [2048002], "reactivate": []})
    q = RS.sql(CAT)
    writes = [k for k, v in q.items() if v.lstrip().upper().startswith(("INSERT", "MERGE", "UPDATE", "DELETE"))]
    # The only routing write is the bound rewind; the one other write deletes demo injections from the feed table.
    assert writes == ["clear_injected"]
    assert "`fraud_ops`.`feed_event`" in q["clear_injected"] and "rule_version" not in q["clear_injected"]


class _Store:
    """fraud.rule_version and the audit, with a hook that lands a concurrent write between the plan and the MERGE."""

    def __init__(self, versions, audited, between=None):
        self.versions, self.audited, self.between, self.executed = versions, audited, between, []

    def query(self, stmt):
        if "routing_change_audit" in stmt:
            return [{"rule_version_id": i, "version_number": v} for i, v in self.audited]
        return [dict(r) for r in self.versions]

    def execute(self, stmt):
        if self.between:
            self.between(self)
            self.between = None
        self.executed.append(stmt)
        ids = {int(x) for x in __import__("re").findall(r"IN \(([\d, ]+)\) AND r.version_number <> '1'", stmt)[0].split(", ")} \
            if "'delete'" in stmt else set()
        keep = []
        for r in self.versions:
            audited = (int(r["rule_version_id"]), str(r["version_number"])) in self.audited
            if int(r["rule_version_id"]) in ids and audited and str(r["version_number"]) != "1":
                continue
            if str(r["version_number"]) == "1":
                r = {**r, "rule_version_status": "active"}
            keep.append(r)
        self.versions = keep


def test_rewind_never_deletes_a_write_that_lands_after_the_plan():
    approved = {"rule_version_id": 2048002, "version_number": "2", "rule_version_status": "active", "approved_by": "a@x"}
    late = {"rule_version_id": 2056002, "version_number": "2", "rule_version_status": "active", "approved_by": "b@x"}
    store = _Store([v1("T3OXTRV", 3048, "superseded"), v1("T3PXTRV", 3056), approved], {(2048002, "2")},
                   between=lambda st: st.versions.append(late))  # an approval's UC MERGE, audit not written yet
    with pytest.raises(SystemExit, match=r"rewind left \['2056002 still at version 2'\]"):
        RS.rewind_uc(store, CAT, RS.sql(CAT), lambda: None)
    assert any(r["rule_version_id"] == 2056002 for r in store.versions)  # the late write is still there
    assert not any(r["rule_version_id"] == 2048002 for r in store.versions)  # the planned, audited one went


def test_rewind_at_beat_1_runs_no_merge():
    store = _Store([v1("T1PDRET", 3001)], set())
    plan, _ = RS.rewind_uc(store, CAT, RS.sql(CAT), lambda: "rt")
    assert plan == {"delete": [], "reactivate": []} and store.executed == []


def test_the_reset_locks_routing_before_it_reads_uc():
    src = (ROOT / "src" / "demo" / "reset.py").read_text()
    main = src[src.index("    if args.step == \"rewind\":"):]
    assert RS.LOCK_ROUTING == "LOCK TABLE routing.segment_routing_active IN EXCLUSIVE MODE"
    assert main.index("conn.execute(LOCK_ROUTING)") < main.index("rewind_uc(") < main.index("write_routing(conn, rt)")


def test_a_gate_run_blocks_the_reset():
    runs = [{"run_name": "fraud-demo gate_t5", "run_id": 1}, {"run_name": "fraud-demo feed_simulator", "run_id": 2}]
    assert RS.blocking_runs(runs) == ["fraud-demo gate_t5 (1)"]


def test_online_routing_compares_on_the_signed_fields():
    uc = [v1("T3OXTRV", 3048)]
    assert RS.online_problems(uc, [{**uc[0], "static_rules": "[]", "updated_at": "later"}]) == []
    assert RS.online_problems(uc, [{**uc[0], "rule_version_id": 2048002, "version_number": "2"}]) == [
        "T3OXTRV: Lakebase 2 differs from UC"]
    assert RS.online_problems(uc, []) == ["T3OXTRV: missing in Lakebase"]


def ready_verify(**over):
    current = [{"proposal_id": "prop-20261023-1", "segment_codes": ROUTED, "created_at": "2026-10-23T01:00:00Z"}]
    base = dict(versions=[v1("T3OXTRV", 3048)], uc_rows=[v1("T3OXTRV", 3048)], online_rows=[v1("T3OXTRV", 3048)],
                current=current, superseded=[], proposal_created_at="2026-10-23T01:00:00Z", feed_active=True,
                pick={"pick_id": "pick-1", "authorization_id": 7, "segment_code": "T3PXTRV", "picked_at": "2026-10-23 01:05:00"})
    return RS.verify_problems(**{**base, **over})


def test_reset_verify_fails_when_the_pick_still_shows_a_later_version():
    # Live audit 10/24 P0-1: the pick's newest feed row was the v2 approve injected in a rehearsal.
    assert ready_verify(pick_latest={"recommendation": "decline", "routing_version": "1"}) == []
    assert ready_verify(pick_latest=None) == []  # no feed row: the detail page rescores under live routing (v1)
    assert ready_verify(pick_latest={"recommendation": "approve", "routing_version": "2"}) == [
        "injector pick 7: its newest feed row reads approve at routing version 2, so its detail page would not show "
        "the beat 1 decline"]


def test_rewind_deletes_only_injected_feed_rows():
    q = RS.sql("cat")
    assert q["clear_injected"] == "DELETE FROM `cat`.`fraud_ops`.`feed_event` WHERE injected"
    assert "authorization_id = :authorization_id" in q["pick_latest"] and "ORDER BY scored_at DESC" in q["pick_latest"]


def test_reset_verify_passes_at_beat_1_and_names_each_gap():
    assert ready_verify() == []
    assert ready_verify(pick={"pick_id": "p", "authorization_id": 9, "segment_code": "T3MXTRV", "picked_at": "2026-10-23 01:05:00"}) == [
        "injector pick 9 is in T3MXTRV, not routed by prop-20261023-1 (T3OXTRV, T3PXTRV)"]
    assert ready_verify(pick={"pick_id": "p", "authorization_id": 9, "segment_code": "T3PXTRV", "picked_at": "2026-10-22 23:00:00"}) == [
        "injector pick p predates prop-20261023-1"]
    assert ready_verify(current=[]) == ["0 current pending proposals, need exactly 1"]
    # The app now shows and refuses superseded drafts itself (review M7), so they no longer block beat 1.
    assert ready_verify(superseded=[{"proposal_id": "prop-0", "reasons": ["x"]}]) == []
    assert ready_verify(feed_active=False) == ["feed_simulator has no active run"]
    assert ready_verify(versions=[{"rule_version_id": 2048002, "version_number": "2", "rule_version_status": "active"}]) == [
        "2048002 still at version 2"]


# --- the preflight ---

REPLAY_ALL = {"segment_code": "ALL", "n_auth": 30199, "revenue_kept": 525.1, "approvals_recovered": 2450}
REPLAY_ROWS = [REPLAY_ALL, {**REPLAY_ALL, "segment_code": "T3OXTRV"}, {**REPLAY_ALL, "segment_code": "T3PXTRV"}]
CURRENT_ROWS = [v1("T3OXTRV", 3048), v1("T3PXTRV", 3056)]
PROPOSED = [{**r, "deciding_source": "issuer_inhouse", "decline_threshold": T_STAR, "review_threshold": T_STAR,
             "rule_version_id": r["fraud_rule_id"] * 1000 + 2, "version_number": "2"} for r in CURRENT_ROWS]
PROPOSAL = {"proposal_id": "prop-20261023-1", "created_at": "2026-10-23T01:00:00Z", "segment_codes": json.dumps(ROUTED),
            "current_rows": json.dumps(CURRENT_ROWS), "proposed_rows": json.dumps(PROPOSED),
            "card": json.dumps({"numbers": {"revenue_kept": 525.1}, "replay_rows": REPLAY_ROWS}),
            "evidence_refs": json.dumps(["segment_metrics:sm-1", f"t4:{T4_RUN}", "replay:abc"])}


def feed(n=60, declines=12, hero=True):
    def item(i, rec, is_hero):
        return {"request": {"authorization_id": i}, "response": {"recommendation": rec},
                "context": {"is_hero_cohort": is_hero, "is_fraud": False}}
    rows = [item(i, "decline", hero and i == 0) for i in range(declines)]
    return rows + [item(i, "approve", False) for i in range(declines, n)]


class FakeStore:
    def __init__(self, probe):
        self.p = probe

    def query(self, statement, **params):
        q = S.sql(CAT)
        if statement == q["pending_full"]:
            return copy.deepcopy(self.p.pending)
        if statement == q["active_rows"]:
            return [{**r, "static_rules": json.dumps(r["static_rules"])} for r in self.p.active]
        if statement == q["hero_window"]:
            return [{**WINDOW, "t4_run_id": self.p.metrics_t4}]  # read_segment_metrics: the T4 the metrics read
        if statement == q["replay"]:
            assert params["decline_threshold"] == T_STAR and json.loads(params["segment_codes"]) == ROUTED
            return copy.deepcopy(self.p.replay)
        if statement == q["demo_run_start"]:
            return [{"started_at": self.p.demo_run_started}]
        raise AssertionError(statement[:60])


class FakeProbe:
    """A demo at beat 1. Each planted failure below changes one field."""

    catalog = CAT

    def __init__(self):
        self.app_state = {"app_status": {"state": "RUNNING"}, "url": "https://app",
                          "active_deployment": {"create_time": "2026-10-23T01:10:00Z", "status": {"state": "SUCCEEDED"}}}
        self.bundle_at, self.sha = "2026-10-23T01:00:00Z", "a" * 40
        self.data_mode, self.app_routing = "live", "1"
        self.uc_versions = [{"version_number": "1", "n": "73"}]
        self.pending, self.active, self.replay = [PROPOSAL], CURRENT_ROWS, REPLAY_ROWS
        self.app_pending = [{"proposal_id": "prop-20261023-1", "status": "pending_approval"},
                            {"proposal_id": "prop-20261022-1", "status": "approved"}]
        self.demo_run_started = "2026-10-23T00:30:00Z"  # the reset's begin_run row; the pending draft is after it
        self.gate_t4, self.metrics_t4, self.t_star = T4_RUN, T4_RUN, T_STAR
        self.pick_segment = "T3PXTRV"
        self.pick_detail = {"recommendation": "decline", "routing_version": "1"}
        self.feed, self.streaming = feed(), True
        self.genie = {"source": "Genie space", "text": "Here are the chargebacks", "queries": [{"row_count": 18}]}
        self.suggestions = [P.CLOSING_QUESTION]
        self.endpoint_state = {"ready": "READY", "config_update": "NOT_UPDATING"}
        self.grants = ("SUCCESS", "GRANTS_OK gate 2 UC and Lakebase grants equal the files")

    def t(self, schema, name):
        return f"`{CAT}`.`{schema}`.`{name}`"

    def store(self):
        return FakeStore(self)

    def sql(self, statement, **params):
        if "FROM `cat`.`fraud`.`rule_version`" in statement:
            return self.uc_versions
        if "`fraud_ops`.`gate_run`" in statement:
            # A newer passing candidate T4 run exists; only the champion filter skips it.
            if "get_json_object(config, '$.candidate_version') IS NULL" in statement:
                return [{"run_id": self.gate_t4}]
            return [{"run_id": "job-candidate-newer"}, {"run_id": self.gate_t4}]
        if "`fraud_ops`.`t4_offline_result`" in statement:
            return [{"t_star": self.t_star}] if params["run_id"] == self.gate_t4 else []
        if "`fraud_ops`.`injector_pick`" in statement:
            return [{"pick_id": "pick-1", "authorization_id": 7, "segment_code": self.pick_segment}]
        if "`fraud_ops`.`demo_run`" in statement:
            return [{"started_at": self.demo_run_started}]
        raise AssertionError(statement[:60])

    def app(self):
        return self.app_state

    def bundle_deployed_at(self):
        return self.bundle_at

    def deployed_sha(self):
        return self.sha

    def api(self, method, path, body=None):
        if path == "/api/me":
            return {"data_mode": self.data_mode}
        if path == "/api/routing":
            return {"routing_version": self.app_routing, "rows": []}
        if path == "/api/proposals":
            return self.app_pending
        if path.startswith("/api/feed"):
            return {"items": self.feed, "streaming": self.streaming}
        if path == "/api/genie/space":
            return {"suggestions": self.suggestions}
        if path == "/api/auth/7":
            return {"response": self.pick_detail}
        if path == "/api/genie/ask":
            assert body == {"question": P.CLOSING_QUESTION}
            return self.genie
        raise AssertionError(path)

    def endpoint(self):
        return {"state": self.endpoint_state}

    def run_verify_grants(self):
        return self.grants


def results(probe):
    return {c.name: c for c in P.run_checks(probe, expect_sha="a" * 40)}


def test_a_ready_demo_passes_every_check():
    checks = results(FakeProbe())
    assert all(c.ok for c in checks.values()), P.render(list(checks.values()))
    assert len(checks) == 13 and "0 FAIL" in P.render(list(checks.values()))


def _app_older(p):
    p.app_state["active_deployment"]["create_time"] = "2026-10-22T20:42:02Z"


def _stale_card(p):
    stale_rows = [{**r, "revenue_kept": 571.66} for r in REPLAY_ROWS]  # drafted before c55ea92: gross
    p.pending = [{**PROPOSAL, "card": json.dumps({"numbers": {"revenue_kept": 571.66}, "replay_rows": stale_rows})}]


PLANTS = {
    "app older than the bundle": (_app_older, "app running at the expected SHA"),
    "jobs at another SHA": (lambda p: setattr(p, "sha", "b" * 40), "app running at the expected SHA"),
    "mock mode": (lambda p: setattr(p, "data_mode", "mock"), "data mode live"),
    "routing left at v2": (lambda p: setattr(p, "app_routing", "2"), "routing version 1"),
    "UC left at v2": (lambda p: setattr(p, "uc_versions", [{"version_number": "1", "n": "71"}, {"version_number": "2", "n": "2"}]),
                      "routing version 1"),
    "two pending in the app": (lambda p: p.app_pending.append({"proposal_id": "prop-0", "status": "pending_approval"}),
                               "exactly one pending proposal, current"),
    "T4 evidence not the latest gate row": (lambda p: setattr(p, "gate_t4", "job-999"), "proposal numbers trace to fraud_ops.gate_run"),
    "threshold not t*": (lambda p: setattr(p, "t_star", 420.0), "proposal numbers trace to fraud_ops.gate_run"),
    "beat 4 pick in T3MXTRV": (lambda p: setattr(p, "pick_segment", "T3MXTRV"), "injector pick in a routed segment"),
    # Live audit 10/24 P0-1: a left over injected version 2 row made the beat 1 hero read approved.
    "hero detail left at v2 approve": (lambda p: setattr(p, "pick_detail", {"recommendation": "approve", "routing_version": "2"}),
                                       "injector pick detail reads the beat 1 decline"),
    "declines too rare": (lambda p: setattr(p, "feed", feed(declines=1)), "feed streaming, declines 15 to 30%"),
    "feed stopped": (lambda p: setattr(p, "streaming", False), "feed streaming, declines 15 to 30%"),
    "no hero false decline": (lambda p: setattr(p, "feed", feed(hero=False)), "hero false decline in the feed"),
    "endpoint updating": (lambda p: setattr(p, "endpoint_state", {"ready": "READY", "config_update": "IN_PROGRESS"}),
                          "scoring endpoint ready"),
    "Genie returns no rows": (lambda p: setattr(p, "genie", {**p.genie, "queries": [{"row_count": 0}]}),
                              "Genie answers the closing question"),
    "grants drift": (lambda p: setattr(p, "grants", ("FAILED", "GRANTS_DRIFT uc SELECT on fraud.rule_version")), "grants equal IaC"),
}


@pytest.mark.parametrize("plant", sorted(PLANTS))
def test_each_planted_failure_fails_its_own_check(plant):
    probe, (apply, check) = FakeProbe(), PLANTS[plant]
    apply(probe)
    failed = sorted(name for name, c in results(probe).items() if not c.ok)
    assert check in failed, failed
    assert failed == [check], failed  # nothing else fails


def test_a_stale_card_supersedes_the_proposal_and_fails_the_preflight():
    """The live prop-20261022-1 card showed revenue kept 571.66 (gross); c55ea92 made the replay net."""
    probe = FakeProbe()
    _stale_card(probe)
    failed = {name: c.detail for name, c in results(probe).items() if not c.ok}
    assert set(failed) == {"exactly one pending proposal, current", "demo run current; the pending proposal is in it",
                           "proposal numbers trace to fraud_ops.gate_run", "injector pick in a routed segment"}, failed
    current, superseded = S.current_pending(probe.store(), CAT)
    assert current == [] and superseded[0]["reasons"][0].startswith("ALL.revenue_kept: drafted")


def test_a_newer_identical_champion_t4_row_supersedes_the_proposal():
    """Freeze sweep 10/24: a champion T4 rerun with the same results is a newer gate row. demo_reset refreshes the
    segment metrics from it, so the pending proposal citing the older run is stale and the agent drafts afresh;
    the preflight still compares run ids strictly."""
    probe = FakeProbe()
    probe.gate_t4 = probe.metrics_t4 = "job-1_200_000_000_000_001"  # same t_star, same replay, newer run
    current, superseded = S.current_pending(probe.store(), CAT)
    assert current == [] and [s["proposal_id"] for s in superseded] == ["prop-20261023-1"]
    assert superseded[0]["reasons"] == [f"cites T4 {T4_RUN}; the current champion T4 run is job-1_200_000_000_000_001"]
    failed = {name for name, c in results(probe).items() if not c.ok}
    assert {"exactly one pending proposal, current", "proposal numbers trace to fraud_ops.gate_run"} <= failed, failed
    # A proposal citing the newer run is current again: the redraft clears it.
    probe.pending = [{**PROPOSAL, "evidence_refs": json.dumps(["segment_metrics:sm-2", "t4:job-1_200_000_000_000_001"])}]
    current, superseded = S.current_pending(probe.store(), CAT)
    assert [c["proposal_id"] for c in current] == ["prop-20261023-1"] and superseded == []


def test_supersede_ignores_t4_when_the_metrics_carry_no_run_id():
    assert S.t4_reasons({"evidence_refs": json.dumps([f"t4:{T4_RUN}"])}, None) == []
    assert S.t4_reasons({"evidence_refs": json.dumps(["segment_metrics:sm-1"])}, T4_RUN) == [
        f"cites T4 None; the current champion T4 run is {T4_RUN}"]


def test_a_newer_candidate_t4_run_does_not_fail_a_correct_proposal():
    # The fake returns a newer passing candidate T4 row unless the query carries the champion filter.
    assert results(FakeProbe())["proposal numbers trace to fraud_ops.gate_run"].ok
    q = P.check_proposal_traces.__code__.co_consts
    assert any(isinstance(c, str) and "candidate_version') IS NULL" in c for c in q)


def test_a_check_that_raises_is_a_fail_not_a_skip():
    probe = FakeProbe()
    probe.endpoint = lambda: (_ for _ in ()).throw(RuntimeError("endpoint gone"))
    c = results(probe)["scoring endpoint ready"]
    assert not c.ok and c.detail == "RuntimeError: endpoint gone"


def test_feed_wait_polls_until_60_rows():
    probe, calls, now = FakeProbe(), [], [0.0]
    short = {"items": feed()[:20], "streaming": True}
    probe.api = lambda method, path, body=None: (calls.append(path), short if len(calls) < 3 else {"items": feed(), "streaming": True})[1]
    body, items = P.feed_rows(probe, 120, sleep=lambda s: now.__setitem__(0, now[0] + s), clock=lambda: now[0])
    assert len(items) == 60 and len(calls) == 3


# --- the job ---

def test_demo_reset_job_order_and_no_retries():
    jobs = yaml.safe_load((ROOT / "resources" / "jobs_demo.yml").read_text())["resources"]["jobs"]
    reset = jobs["demo_reset"]
    order = [t["task_key"] for t in reset["tasks"]]
    assert order == ["begin_run", "rewind", "segment_metrics", "create_functions", "apply_grants", "portfolio_agent",
                     "injector_pick", "restart_feed", "verify"]
    # The demo run is the first step: nothing is rewound or drafted before its row exists (DEMO-OPS 2026-10-24).
    assert order[0] == "begin_run" and "begin_run" not in [t["task_key"] for t in reset["tasks"][1:]]
    # The agent drafts from fraud.segment_metrics, so the reset refreshes it before the agent runs (10/23).
    assert order.index("segment_metrics") < order.index("portfolio_agent")
    for i, task in enumerate(reset["tasks"]):
        assert task["max_retries"] == 0, task["task_key"]
        if i:
            assert task["depends_on"] == [{"task_key": order[i - 1]}], task["task_key"]
    by_key = {t["task_key"]: t for t in reset["tasks"]}
    assert by_key["portfolio_agent"]["run_job_task"]["job_parameters"]["mode"] == "run_now"
    assert by_key["injector_pick"]["run_job_task"]["job_parameters"] == {"mode": "pick"}
    assert "run_as" not in reset  # the deployer; the agent and injector jobs keep their own run_as
    all_jobs = {}
    for f in (ROOT / "resources").glob("*.yml"):
        all_jobs.update((yaml.safe_load(f.read_text()).get("resources") or {}).get("jobs") or {})
    for t in reset["tasks"]:
        if "run_job_task" in t:
            key = t["run_job_task"]["job_id"].removeprefix("${resources.jobs.").removesuffix(".id}")
            assert key in all_jobs, key
    for job in jobs.values():
        for env in job["environments"]:
            deps = env["spec"]["dependencies"]
            assert "psycopg==3.3.6" in deps and any(d.startswith("databricks-sdk==") for d in deps)
    assert jobs["verify_grants_gate2"]["tasks"][0]["spark_python_task"]["parameters"][-1] == "--verify-only"


# --- the demo run (DEMO-OPS 2026-10-24): begin_run writes one row first ---

class _RunSpark:
    def __init__(self):
        self.calls = []

    def sql(self, stmt, args=None):
        self.calls.append((stmt, args))
        return type("D", (), {"collect": lambda self: []})()


def test_begin_run_creates_the_table_then_writes_one_row_bound_to_the_reset():
    spark = _RunSpark()
    run_id = RS.begin_run(spark, CAT, started_by="approver@example.com", reset_job_run_id="123")
    stmts = [c[0] for c in spark.calls]
    assert any(s.startswith("CREATE TABLE IF NOT EXISTS") and "`demo_run`" in s for s in stmts)
    assert all("${catalog}" not in s for s in stmts)
    insert, args = spark.calls[-1]
    assert insert.startswith(f"INSERT INTO `{CAT}`.`fraud_ops`.`demo_run` (run_id, started_at, started_by, reset_job_run_id)")
    assert "current_timestamp()" in insert and "current_user()" in insert  # no started_by: the deployer
    assert args == {"run_id": run_id, "started_by": "approver@example.com", "reset_job_run_id": "123"}
    assert len(run_id) == 36  # a UUID


class _RequestSpark(_RunSpark):
    """The request lookup answers with one approver; the CREATE and INSERT statements answer nothing."""

    def sql(self, stmt, args=None):
        self.calls.append((stmt, args))
        rows = [("approver@example.com",)] if stmt.startswith("SELECT") and "demo_reset_request" in stmt else []
        return type("D", (), {"collect": lambda self, r=rows: r})()


def test_a_triggered_run_takes_its_starter_from_the_latest_unserved_request():
    """The trigger passes no parameter (10/24): begin_run records the approver whose request is not yet served."""
    spark = _RequestSpark()
    RS.begin_run(spark, CAT)
    lookups = [s for s, _ in spark.calls if s.startswith("SELECT") and "demo_reset_request" in s]
    assert len(lookups) == 1
    assert "requested_at > COALESCE((SELECT max(started_at) FROM" in lookups[0] and "ORDER BY requested_at DESC LIMIT 1" in lookups[0]
    insert, args = spark.calls[-1]
    assert insert.startswith(f"INSERT INTO `{CAT}`.`fraud_ops`.`demo_run`") and args["started_by"] == "approver@example.com"


def test_a_run_by_hand_with_a_parameter_does_not_look_up_a_request():
    spark = _RequestSpark()
    RS.begin_run(spark, CAT, started_by="by-hand@example.com")
    assert not [s for s, _ in spark.calls if s.startswith("SELECT")]
    assert spark.calls[-1][1]["started_by"] == "by-hand@example.com"


WRITERS = ("reset.py", "start_run.py")


def test_begin_run_is_the_only_writer_of_demo_run_and_nothing_deletes_it():
    insert = re.compile(r"INSERT\s+INTO\s+[`{}$\w.]*demo_run", re.I)
    mutate = re.compile(r"\b(UPDATE|DELETE\s+FROM|MERGE\s+INTO|TRUNCATE(\s+TABLE)?)\s+[`{}$\w.]*demo_run\b", re.I)
    writers, mutations = [], []
    for base in ("src", "app/src", "scripts", "resources"):
        for f in (ROOT / base).rglob("*"):
            if f.suffix in (".py", ".sql", ".sh", ".yml", ".ts", ".tsx") and "node_modules" not in f.parts:
                text = f.read_text(errors="ignore")
                if insert.search(text) and f.name not in WRITERS:
                    writers.append(f.name)
                mutations += [f"{f.name}: {m.group(0)}" for m in mutate.finditer(text)]
    # Two append-only writers: reset.py's begin_run (the single-run tile) and start_run.py (per-presenter runs, one row
    # per presenter's run, docs/PER-PRESENTER-RUNS-PLAN.md). The table is still never updated, merged or deleted.
    assert writers == [] and mutations == []


# --- the demo run check (DEMO-OPS 2026-10-24): the pending proposal must be drafted in the current run ---

def test_the_demo_run_check_names_a_missing_run_row():
    probe = FakeProbe()
    probe.demo_run_started = None
    c = results(probe)["demo run current; the pending proposal is in it"]
    assert not c.ok and "no fraud_ops.demo_run row" in c.detail


def test_a_proposal_drafted_before_the_current_run_fails_the_check():
    probe = FakeProbe()
    probe.demo_run_started = "2026-10-23T02:00:00Z"  # the run started after the draft (01:00)
    c = results(probe)["demo run current; the pending proposal is in it"]
    assert not c.ok and "prop-20261023-1 was drafted before the current demo run" in c.detail


def test_a_proposal_drafted_in_the_current_run_passes_the_check():
    probe = FakeProbe()
    probe.demo_run_started = "2026-10-23T00:59:59Z"  # the draft (01:00:00) is at or after the start
    c = results(probe)["demo run current; the pending proposal is in it"]
    assert c.ok, c.detail


def test_a_draft_from_an_earlier_demo_run_is_superseded_and_does_not_block_the_next_draft():
    """A reset starts a new run; a pending draft from before it is not current, even on the same routing and replay,
    so the agent drafts a fresh one (and the screens show only that one)."""
    probe = FakeProbe()
    probe.demo_run_started = "2026-10-23T02:00:00Z"  # the draft (01:00) is older than the run
    current, superseded = S.current_pending(probe.store(), CAT)
    assert current == []
    assert superseded == [{"proposal_id": "prop-20261023-1", "reasons": ["drafted in an earlier demo run"]}]


def test_no_demo_run_row_supersedes_nothing_by_age():
    probe = FakeProbe()
    probe.demo_run_started = None
    current, superseded = S.current_pending(probe.store(), CAT)
    assert [p["proposal_id"] for p in current] == ["prop-20261023-1"] and superseded == []

