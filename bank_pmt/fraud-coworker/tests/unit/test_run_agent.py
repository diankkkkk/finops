"""The portfolio_agent runner (FR-7, FR-8) on a fake store and the scripted models and tools of
test_agent_graph: the AC-11 and AC-13 paths offline. The workspace runs are tests/gates/test_gate2_agent.py."""
import datetime as dt
import json

import pytest
from langgraph.checkpoint.memory import InMemorySaver

from src.agent import graph as G
from src.agent import run_agent as R
from src.agent import supersede as S
from tests.unit.test_agent_graph import CURRENT, REPLAY_ARGS, evaluate, models, tools

AGENT_SP = "33e72d77-b4c3-4986-b3f1-f6e4267a8330"
NOW = dt.datetime(2026, 10, 21, 15, 0, tzinfo=dt.timezone.utc)
Q = R.sql("cat")
SQ = S.sql("cat")


class FakeStore:
    """Answers the runner's statements by identity; records the inserts."""

    def __init__(self, pending=(), metrics_run_id="m-1", applied=None):
        self.pending, self.metrics_run_id, self.applied, self.inserts = list(pending), metrics_run_id, applied, []
        self.replay_patch, self.current_patch = {}, {}  # what changed since the draft: replay fields, routing rows
        self.t4_run_id = "t4-run-7"  # the champion T4 the latest segment metrics read (read_segment_metrics)

    def query(self, statement, **params):
        if statement == SQ["pending_full"]:
            return [r for r in self.inserts if r["proposal_id"] in self.pending]
        if statement == SQ["hero_window"]:
            return [{"window_start": REPLAY_ARGS["window_start"], "window_end": REPLAY_ARGS["window_end"],
                     "t4_run_id": self.t4_run_id}]
        if statement == SQ["replay"]:
            drafted = json.loads(self.inserts[-1]["card"])["replay_rows"]
            return [{**r, **self.replay_patch} for r in drafted]
        if statement == Q["latest_metrics"]:
            return [{"metrics_run_id": self.metrics_run_id}]
        if statement == Q["current_rows"]:
            return [{**r, "static_rules": json.dumps(r["static_rules"]), "fraud_rule_id": str(r["fraud_rule_id"]),
                     **self.current_patch.get(r["segment_code"], {})} for r in CURRENT]
        if statement == Q["proposals_today"]:
            return [{"n": sum(r["proposal_id"].startswith(params["prefix"]) for r in self.inserts)}]
        if statement == Q["applied"]:
            return [{"version": self.applied}]
        if statement == SQ["demo_run_start"]:
            return [{"started_at": None}]  # no demo run row: nothing is from an earlier run
        raise AssertionError(f"unexpected statement: {statement[:60]}")

    def execute(self, statement, **params):
        assert statement == Q["insert"], statement[:60]
        self.inserts.append(params)
        self.pending.append(params["proposal_id"])


def env(store, ms=None, saver=None, principal=AGENT_SP):
    return R.Env(catalog="cat", store=store, saver=saver or InMemorySaver(), models=ms or models(), tools=tools(),
                 evaluate=evaluate, principal=principal, principal_name="fraud-demo-agent-sp",
                 agent_sp_application_id=AGENT_SP, clock=lambda: NOW)


def test_run_now_appends_one_attested_proposal_and_pauses_for_approval():
    store, saver = FakeStore(), InMemorySaver()
    out = R.execute("run_now", None, "901", env(store, saver=saver))
    assert out["outcome"] == "pending_approval" and out["proposal_id"] == "prop-20261021-1"
    assert out["next"] == ["human_approve"]
    [row] = store.inserts
    assert row["proposed_by"] == AGENT_SP and row["thread_id"] == row["proposal_id"] == "prop-20261021-1"
    assert json.loads(row["segment_codes"]) == ["T3MXTRV", "T3OXTRV"]
    refs = json.loads(row["evidence_refs"])
    assert refs[0] == "segment_metrics:m-1" and refs[1] == "t4:t4-run-7" and refs[2].startswith("replay:")
    assert row["proposal_digest"] == R.proposal_digest(row["proposal_id"], json.loads(row["segment_codes"]),
                                                       json.loads(row["current_rows"]), json.loads(row["proposed_rows"]),
                                                       json.loads(row["replay"]), refs)
    card = json.loads(row["card"])
    assert card["title"].startswith("Route ") and card["footer"].startswith("Drafted for your review")
    trail = json.loads(row["trail"])
    assert [t["seq"] for t in trail] == list(range(1, len(trail) + 1)) and trail[-1]["event"] == "proposal_recorded"
    assert all(len(t["time"]) == 8 for t in trail)
    assert all(json.loads(row["copy_check"])["checks"][k]["passed"] for k in json.loads(row["copy_check"])["checks"])
    # The proposal thread waits at the kit's human_approve with the digest in its interrupt.
    pg = G.build_graph(models(), tools(), evaluate, checkpointer=saver, pause=True)
    snap = pg.get_state(G.thread_config("prop-20261021-1"))
    assert snap.interrupts[0].value["decision_draft"]["proposal_digest"] == row["proposal_digest"]


def test_scheduled_runs_dedupe_while_pending_with_no_model_call():
    store, saver = FakeStore(), InMemorySaver()
    R.execute("run_now", None, "901", env(store, saver=saver))
    ms = models()
    for run_id in ("902", "903"):
        out = R.execute("scheduled", None, run_id, env(store, ms=ms, saver=saver))
        assert out["outcome"] == "no_change" and out["proposal_id"] is None
    assert out["trail"][-2:] == ["no_change", "no_change"]
    assert (ms["triage"].invocations, ms["investigate"].invocations, len(store.inserts)) == (0, 0, 1)
    assert out["superseded"] == []  # the replay and the routing still equal the draft: the proposal is current


@pytest.mark.parametrize("change", ["replay", "routing", "t4"])
def test_a_superseded_pending_proposal_does_not_block_a_fresh_draft(change):
    """A stale card (c55ea92 made revenue kept net, so a card drafted before it shows the gross figure), a
    routing change and a newer champion T4 run with identical numbers (freeze sweep 10/24) all supersede the
    pending proposal by state: the next run drafts against today's numbers."""
    store, saver = FakeStore(), InMemorySaver()
    R.execute("run_now", None, "901", env(store, saver=saver))
    if change == "replay":
        store.replay_patch = {"revenue_kept": 525.1}
    elif change == "routing":
        store.current_patch = {"T3OXTRV": {"rule_version_id": 2048002, "version_number": "2"}}
    else:
        store.t4_run_id = "t4-run-8"
    out = R.execute("run_now", None, "902", env(store, saver=saver))
    assert [s["proposal_id"] for s in out["superseded"]] == ["prop-20261021-1"], out["superseded"]
    reason = out["superseded"][0]["reasons"][0]
    assert {"replay": "revenue_kept: drafted", "routing": "routing changed since the draft",
            "t4": "cites T4 t4-run-7; the current champion T4 run is t4-run-8"}[change] in reason
    assert out["outcome"] == "pending_approval" and out["proposal_id"] == "prop-20261021-2" and len(store.inserts) == 2


def test_replay_within_half_a_cent_is_still_current():
    stored = [{"segment_code": "ALL", "revenue_kept": 571.66, "n_auth": 10}]
    assert S.replay_reasons(stored, [{"segment_code": "ALL", "revenue_kept": 571.664, "n_auth": 10}]) == []
    assert S.replay_reasons(stored, [{"segment_code": "ALL", "revenue_kept": 525.10, "n_auth": 10}]) == [
        "ALL.revenue_kept: drafted 571.66, replay now 525.1"]


def test_scheduled_run_skips_unchanged_metrics():
    saver, store = InMemorySaver(), FakeStore()
    first = models(replay_args={**REPLAY_ARGS, "segment_codes": ["T3OXTRV"]})  # rejected: nothing drafted, metrics m-1 seen
    assert R.execute("scheduled", None, "901", env(store, ms=first, saver=saver))["outcome"] == "arguments_rejected"
    ms = models()
    assert R.execute("scheduled", None, "902", env(store, ms=ms, saver=saver))["outcome"] == "no_change"
    assert ms["triage"].invocations == ms["investigate"].invocations == 0
    store.metrics_run_id = "m-2"
    assert R.execute("scheduled", None, "903", env(store, ms=models(), saver=saver))["outcome"] == "pending_approval"


def test_resume_confirms_only_after_the_version_is_written():
    store, saver = FakeStore(), InMemorySaver()
    pid = R.execute("run_now", None, "901", env(store, saver=saver))["proposal_id"]
    out = R.execute("resume", pid, "904", env(store, saver=saver))
    assert out["outcome"] == "routing_version_not_found"
    pg = G.build_graph(models(), tools(), evaluate, checkpointer=saver, pause=True)
    assert pg.get_state(G.thread_config(pid)).next == ("human_approve",)  # still paused
    store.applied = 2
    out = R.execute("resume", pid, "905", env(store, saver=saver))
    assert out["outcome"] == "routing_version_confirmed" and out["applied_version"] == "2"
    assert pg.get_state(G.thread_config(pid)).values["trail"][-1]["event"] == "routing_version_confirmed"
    assert R.execute("resume", pid, "906", env(store, saver=saver))["outcome"] == "routing_version_confirmed"
    assert len(store.inserts) == 1


def test_refuses_to_run_as_any_principal_but_the_agent_sp():
    store = FakeStore()
    with pytest.raises(PermissionError):
        R.execute("run_now", None, "901", env(store, principal="spencer.cook@databricks.com"))
    assert store.inserts == []


def test_runner_sql_is_parameterized_and_writes_only_the_proposal_table():
    writes = [k for k, v in Q.items() if v.lstrip().upper().startswith(("INSERT", "MERGE", "UPDATE", "DELETE"))]
    assert writes == ["insert"] and "`fraud_ops`.`routing_proposal`" in Q["insert"].split("(")[0]
    assert "rule_version" not in Q["insert"] and "segment_routing_active" not in "".join(Q.values())
    assert "'" not in Q["insert"].replace("'ARRAY<STRING>'", "")  # no inlined values


def test_app_reads_the_runner_row_pending_and_approved():
    """Cross-lane contract: the app's live proposals reader (`_proposal_from_row`) validates the row this runner
    appends, before and after an approval. Runs in the app venv (see test_card_copy); skipped in the root venv."""
    D = pytest.importorskip("fraud_false_decline_demo.backend.datasource", exc_type=ImportError)
    store = FakeStore()
    R.execute("run_now", None, "901", env(store, saver=InMemorySaver()))
    row = {**store.inserts[0], "applied_version": None, "approver_email": None, "executed_at": None,
           "approval_envelope_digest": None}
    p = D._proposal_from_row(row)
    assert p.status == "pending_approval" and p.proposal_hash == row["proposal_digest"]
    assert p.proposed_by == "fraud-demo-agent-sp" and p.trail[-1].event == "proposal_recorded"
    assert p.replay.model_dump() == json.loads(row["replay"])
    approved = D._proposal_from_row({**row, "applied_version": "2", "approver_email": "spencer.cook@databricks.com",
                                     "executed_at": "2026-10-21T15:05:00Z", "approval_envelope_digest": "a" * 64})
    assert approved.status == "approved" and approved.applied_routing_version == "2"


def test_agent_job_tasks_never_retry():
    """max_retries 0 alone does not stop serverless auto-optimization from retrying a failed task (gate 1, 10/21)."""
    import pathlib

    import yaml

    jobs = yaml.safe_load((pathlib.Path(__file__).parents[2] / "resources" / "jobs_agent.yml").read_text())["resources"]["jobs"]
    tasks = [(name, t) for name, job in jobs.items() for t in job["tasks"]]
    assert {name for name, _ in tasks} >= {"create_functions", "log_portfolio_agent", "portfolio_agent", "configure_gateway"}
    for name, task in tasks:
        assert task.get("max_retries") == 0 and task.get("disable_auto_optimization") is True, (name, task["task_key"])


def test_request_tags_travel_in_the_request_body():
    # 10/22: a top-level usage_context kwarg made the OpenAI client raise TypeError on the first live run.
    import inspect
    from src.agent import graph
    src = inspect.getsource(graph.tier_models)
    assert '"extra_body": {"usage_context"' in src and 'extra_params={"usage_context"' not in src
    assert "temperature" not in src.split("ChatDatabricks(", 1)[1].split(")", 1)[0]  # Claude 5.5 rejects it


def test_answer_normalizes_list_shapes():
    from src.agent.graph import _answer
    obj = {"segment_codes": ["T3OXTRV"], "deciding_source": "issuer_inhouse"}
    assert _answer('{"segment_codes": ["T3OXTRV"], "deciding_source": "issuer_inhouse"}') == obj
    assert _answer('[{"segment_codes": ["T3OXTRV"], "deciding_source": "issuer_inhouse"}]') == obj
    assert _answer('```json\n["T3OXTRV", "T3MXTRV"]\n```') == {"segment_codes": ["T3OXTRV", "T3MXTRV"]}
    import pytest
    with pytest.raises(ValueError):
        _answer('[1, 2]')


def test_message_text_drops_reasoning_blocks():
    from src.agent.graph import message_text, _answer
    content = [{"type": "reasoning", "summary": [{"type": "summary_text", "text": ""}]},
               {"type": "text", "text": '{"segment_codes": ["T3OXTRV"], "deciding_source": "issuer_inhouse"}'}]
    assert _answer(message_text(content)) == {"segment_codes": ["T3OXTRV"], "deciding_source": "issuer_inhouse"}
    assert message_text("plain") == "plain"
    import json
    assert _answer(message_text(json.dumps(content)))["segment_codes"] == ["T3OXTRV"]  # serialized blocks


def test_runs_and_reports_when_gateway_features_are_absent(capsys):
    """G7: configure_gateway is not approved. The disputes tiers have usage tracking only (10/21); the run goes on
    and the status names what is absent. A config that cannot be read is reported, never raised."""
    from types import SimpleNamespace

    from databricks.sdk.service.serving import (AiGatewayConfig, AiGatewayInferenceTableConfig, AiGatewayRateLimit,
                                                AiGatewayRateLimitKey, AiGatewayRateLimitRenewalPeriod,
                                                AiGatewayUsageTrackingConfig)

    usage_only = AiGatewayConfig(usage_tracking_config=AiGatewayUsageTrackingConfig(enabled=True))
    other_sp = AiGatewayRateLimit(calls=10, key=AiGatewayRateLimitKey.SERVICE_PRINCIPAL, principal="someone-else",
                                  renewal_period=AiGatewayRateLimitRenewalPeriod.MINUTE)
    full = AiGatewayConfig(usage_tracking_config=AiGatewayUsageTrackingConfig(enabled=True),
                           inference_table_config=AiGatewayInferenceTableConfig(enabled=True, catalog_name="cat",
                                                                               schema_name="fraud_ops", table_name_prefix="x"),
                           rate_limits=[other_sp, AiGatewayRateLimit(calls=30, key=AiGatewayRateLimitKey.SERVICE_PRINCIPAL,
                                                                     principal=AGENT_SP,
                                                                     renewal_period=AiGatewayRateLimitRenewalPeriod.MINUTE)])
    st = R.gateway_status({"heavy": ("h", usage_only), "fast": ("f", None)}, AGENT_SP)
    assert st["heavy"]["absent"] == ["inference_table", "agent_rate_limit"] and st["heavy"]["usage_tracking"] is True
    assert st["fast"]["absent"] == ["usage_tracking", "inference_table", "agent_rate_limit"]
    assert R.gateway_status({"heavy": ("h", full)}, AGENT_SP)["heavy"]["absent"] == []
    only_other = AiGatewayConfig(rate_limits=[other_sp])
    assert "agent_rate_limit" in R.gateway_status({"fast": ("f", only_other)}, AGENT_SP)["fast"]["absent"]

    class Endpoints:
        def get(self, name):
            if name == "f":
                raise PermissionError("no CAN_VIEW")
            return SimpleNamespace(ai_gateway=usage_only)

    settings = R.Settings("cat", AGENT_SP, "h", "f", "proj")
    st = R.read_gateway_status(SimpleNamespace(serving_endpoints=Endpoints()), settings)
    assert st["fast"]["absent"] == ["unreadable"] and "PermissionError" in st["fast"]["error"]
    out = capsys.readouterr().out
    assert "GATEWAY heavy tier h: absent inference_table, agent_rate_limit" in out and "GATEWAY fast tier f" in out


def test_runner_does_not_import_configure_gateway():
    """G7: the agent's code path never imports the unapproved gateway writer."""
    import ast
    from pathlib import Path

    for f in ("run_agent.py", "graph.py", "responses_agent.py", "log_agent.py"):
        tree = ast.parse((Path(R.__file__).parent / f).read_text())
        names = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
        mods = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        assert "configure_gateway" not in names | {m.rsplit(".", 1)[-1] for m in mods if m}, f
