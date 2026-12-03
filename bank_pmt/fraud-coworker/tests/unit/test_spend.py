"""G9: every portfolio agent model call is tagged with the kit's request tags and metered in the kit's SpendLedger
against the agent SP's ceiling. A spent budget ends the run with outcome budget_spent and a plain message."""
import contextlib
from types import SimpleNamespace

from langchain_core.messages import AIMessage

from src.agent import graph as G
from src.agent import run_agent as R
from src.agent import spend
from tests.unit import test_agent_graph as T
from tests.unit.test_live_fixes import _fake_workspace

AGENT_SP = "33e72d77-b4c3-4986-b3f1-f6e4267a8330"
PER_CALL = 1000


class TokenChat(T.FakeChat):
    """The scripted chat model, with the usage block a gateway response carries."""

    def invoke(self, msgs):
        ai = super().invoke(msgs)
        return AIMessage(content=ai.content, tool_calls=ai.tool_calls,
                         usage_metadata={"input_tokens": 800, "output_tokens": 200, "total_tokens": PER_CALL})


def metered(budget):
    raw = {k: TokenChat(m.steps) for k, m in T.models().items()}
    actor = G.actor(AGENT_SP, "901")
    return raw, {k: spend.Metered(m, budget, actor) for k, m in raw.items()}


def test_ledger_meters_every_call_against_the_agent_sp():
    budget = spend.OperatorBudget(ceiling=100_000)
    raw, ms = metered(budget)
    out = T.build(ms).invoke(T.start(), T.cfg("watch-2026-10-21"))
    assert G.outcome(out) == "drafted"
    calls = raw["triage"].invocations + raw["investigate"].invocations
    assert calls == 5
    assert budget.summary(G.actor(AGENT_SP, "901")) == {"operator": AGENT_SP, "tokens": calls * PER_CALL, "ceiling": 100_000}
    assert budget.ledger.total() == calls * PER_CALL and budget.ledger.per_user("fleet") == 0
    # The kit's tags (tier, analyst, run) ride with the FR-9 tags on each node.
    tags = G.request_tags("triage", "901", AGENT_SP)
    assert tags == {"tier": "fast", "analyst": AGENT_SP, "run": "portfolio_agent.901",
                    "project": "fraud-false-decline-demo", "feature": "portfolio_agent.triage", "agent_run_id": "901"}
    assert G.request_tags("investigate", "901", AGENT_SP)["tier"] == "heavy"


def test_tier_models_are_metered_when_given_a_budget(monkeypatch):
    import databricks_langchain

    monkeypatch.setattr(databricks_langchain, "ChatDatabricks", lambda **kw: kw)
    budget = spend.OperatorBudget()
    models = G.tier_models("heavy-ep", "fast-ep", "901", operator=AGENT_SP, budget=budget)
    for node, m in models.items():
        assert isinstance(m, spend.Metered) and m.budget is budget and m.actor["analyst"] == AGENT_SP
        assert m._model["extra_params"]["extra_body"]["usage_context"] == G.request_tags(node, "901", AGENT_SP)


def test_spent_budget_ends_the_run_with_a_plain_outcome():
    # Ceiling inside triage: the second fast call is refused, so investigate never runs.
    budget = spend.OperatorBudget(ceiling=PER_CALL)
    raw, ms = metered(budget)
    out = T.build(ms).invoke(T.start(), T.cfg("watch-2026-10-21"))
    assert G.outcome(out) == "budget_spent" and out["_lifecycle"][-1] == "halted"
    assert (raw["triage"].invocations, raw["investigate"].invocations) == (1, 0)
    assert [e["event"] for e in out["trail"]] == ["budget_spent"] and out["trail"][0]["source"] == "spend_ledger.triage"
    assert not out.get("card_draft")
    # Ceiling inside investigate: the gather round halts the same way, before the replay.
    budget = spend.OperatorBudget(ceiling=3 * PER_CALL)
    raw, ms = metered(budget)
    out = T.build(ms).invoke(T.start(), T.cfg("watch-2026-10-21"))
    assert G.outcome(out) == "budget_spent" and raw["investigate"].invocations == 1
    assert out["trail"][-1]["event"] == "budget_spent" and out["trail"][-1]["source"] == "spend_ledger.investigate"
    assert not out.get("card_draft") and budget.summary(G.actor(AGENT_SP, "901"))["tokens"] == 3 * PER_CALL


def test_runner_reports_a_spent_budget(monkeypatch, capsys):
    import databricks.sdk
    import mlflow
    import pyspark.sql

    seen = {}

    def tier_models(*a, **k):
        seen.update(k)
        return {}

    def execute(mode, proposal_id, run_id, env):
        k = seen["budget"]
        k.meter({"usage": {"total_tokens": 7}}, G.actor(AGENT_SP, run_id))
        return {"outcome": "budget_spent", "proposal_id": None}

    monkeypatch.setattr(databricks.sdk, "WorkspaceClient", _fake_workspace)
    monkeypatch.setattr(pyspark.sql, "SparkSession", SimpleNamespace(builder=SimpleNamespace(getOrCreate=lambda: None)))
    monkeypatch.setattr(mlflow, "get_experiment_by_name", lambda name: object())
    monkeypatch.setattr(mlflow, "set_experiment", lambda name: None)
    monkeypatch.setattr(mlflow.langchain, "autolog", lambda *a, **k: None)
    monkeypatch.setattr(R, "lakebase_saver", lambda *a, **k: contextlib.nullcontext("saver"))
    monkeypatch.setattr(R, "read_gateway_status", lambda w, s: {})
    monkeypatch.setattr(G, "tier_models", tier_models)
    monkeypatch.setattr(G, "uc_tools", lambda *a: {})
    monkeypatch.setattr(R, "execute", execute)
    out = R.run(R.Settings("cat", AGENT_SP, "h", "f", "proj", model_budget_tokens=5), "run_now", agent_run_id="901")
    assert seen["operator"] == AGENT_SP and seen["budget"].ceiling == 5
    assert out["spend"] == {"operator": AGENT_SP, "tokens": 7, "ceiling": 5}
    assert f"BUDGET portfolio_agent {AGENT_SP}: 7 of 5 model tokens spent" in capsys.readouterr().out
