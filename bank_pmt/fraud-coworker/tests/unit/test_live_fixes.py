"""G5: one behavior test per live fix from the first disputes runs (10/22). Each fails if its fix is reverted.
4e42706 (list answers) and 0593c21 (blocks as a JSON string) are pinned in test_run_agent.py."""
import contextlib
import sys
from types import SimpleNamespace

from langchain_core.messages import AIMessage

from src.agent import graph as G
from src.agent import run_agent as R

AGENT_SP = "33e72d77-b4c3-4986-b3f1-f6e4267a8330"


def test_tier_models_tags_in_extra_body_and_no_temperature(monkeypatch):
    """6cc890c: a top-level usage_context went to the OpenAI client as a kwarg (TypeError). 7703a7b: the Claude 5.5
    endpoints reject temperature."""
    import databricks_langchain

    made = []
    monkeypatch.setattr(databricks_langchain, "ChatDatabricks", lambda **kw: made.append(kw) or kw)
    models = G.tier_models("heavy-ep", "fast-ep", "run-7")
    assert {m["model"] for m in models.values()} == {"heavy-ep", "fast-ep"}
    for node, kw in models.items():
        assert kw["extra_params"] == {"extra_body": {"usage_context": G.request_tags(node, "run-7")}}, node
        assert "temperature" not in kw and "temperature" not in kw["extra_params"]


def test_a_gateway_model_sends_every_agent_node_through_the_ai_gateway_service(monkeypatch):
    """Demo PRD Rev 3 F8: with the fraud-agent model service set, every node calls it on the AI Gateway route."""
    import databricks_langchain

    monkeypatch.setattr(databricks_langchain, "ChatDatabricks", lambda **kw: kw)
    models = G.tier_models("heavy-ep", "fast-ep", "run-7", gateway_model="cat_x.fraud_ops.fraud-agent")
    assert set(models) == set(G.NODE_TIER)
    assert all(kw == {"model": "cat_x.fraud_ops.fraud-agent", "use_ai_gateway": True} for kw in models.values())


def test_uc_tools_lift_the_100_row_result_cap(monkeypatch):
    """3aa9248: unitycatalog-ai cut function results at 100 rows; the segment read is 290 (72 x 4 + 2 hero)."""
    import databricks_langchain

    seen = {}
    caps = ("UCAI_DATABRICKS_SERVERLESS_EXECUTION_RESULT_ROW_LIMIT", "UCAI_DATABRICKS_WAREHOUSE_EXECUTE_FUNCTION_ROW_LIMIT")
    for v in caps:
        monkeypatch.delenv(v, raising=False)

    class Toolkit:
        def __init__(self, function_names, **kw):
            import os
            seen.update({v: os.environ.get(v) for v in caps})
            self.tools = [SimpleNamespace(name=f.replace(".", "__")) for f in function_names]

    monkeypatch.setattr(databricks_langchain, "UCFunctionToolkit", Toolkit)
    assert sorted(G.uc_tools("cat")) == sorted(G.TOOL_NAMES)
    assert all(seen[v] is not None and int(seen[v]) >= 290 for v in caps), seen


def test_tool_loop_answer_drops_reasoning_blocks():
    """321836a: with extended thinking the answer message is [reasoning, text] blocks; json.dumps of the list
    was handed to the JSON parser."""
    answer = '{"segment_codes": ["T3OXTRV"]}'

    class Bound:
        def invoke(self, msgs):
            return AIMessage(content=[{"type": "reasoning", "summary": [{"text": "thinking"}]},
                                      {"type": "text", "text": answer}])

    model = SimpleNamespace(bind_tools=lambda tools: Bound())
    text, calls = G.tool_loop(model, {}, "system", "user")
    assert text == answer and calls == []


class _Recorder:
    def __init__(self):
        self.events = []

    def __call__(self, name, returns=None):
        return lambda *a, **k: self.events.append((name, a)) or returns


def _fake_workspace():
    me = SimpleNamespace(user_name=AGENT_SP, display_name="fraud-demo-agent-sp")
    return SimpleNamespace(current_user=SimpleNamespace(me=lambda: me),
                           workspace=SimpleNamespace(mkdirs=lambda path: None))


def test_run_sets_an_experiment_before_the_agent_runs(monkeypatch):
    """28b70c5: serverless script jobs have no default experiment, and the draft node logs to MLflow."""
    import databricks.sdk
    import mlflow
    import pyspark.sql

    rec = _Recorder()
    monkeypatch.setattr(databricks.sdk, "WorkspaceClient", _fake_workspace)
    monkeypatch.setattr(pyspark.sql, "SparkSession", SimpleNamespace(builder=SimpleNamespace(getOrCreate=lambda: None)))
    monkeypatch.setattr(mlflow, "get_experiment_by_name", lambda name: None)
    monkeypatch.setattr(mlflow, "set_experiment", rec("set_experiment"))
    monkeypatch.setattr(mlflow.langchain, "autolog", lambda *a, **k: None)
    monkeypatch.setattr(R, "lakebase_saver", lambda *a, **k: contextlib.nullcontext("saver"))
    monkeypatch.setattr(R, "read_gateway_status", lambda w, s: {})
    monkeypatch.setattr(G, "tier_models", lambda *a, **k: {})
    monkeypatch.setattr(G, "uc_tools", lambda *a: {})
    monkeypatch.setattr(R, "execute", rec("execute", {"outcome": "no_change"}))
    R.run(R.Settings("cat", AGENT_SP, "h", "f", "proj"), "scheduled")
    names = [e[0] for e in rec.events]
    assert names == ["set_experiment", "execute"], names
    assert rec.events[0][1][0].endswith("/fraud-demo-mlflow/portfolio_agent")


def test_log_agent_sets_an_experiment_before_logging(monkeypatch):
    """4ff1162: log_portfolio_agent failed with "Could not find experiment with ID None" on serverless."""
    import databricks.sdk
    import mlflow

    from src.agent import log_agent

    rec = _Recorder()
    monkeypatch.setattr(databricks.sdk, "WorkspaceClient", _fake_workspace)
    monkeypatch.setattr(mlflow, "set_registry_uri", lambda uri: None)
    monkeypatch.setattr(mlflow, "set_experiment", rec("set_experiment"))
    monkeypatch.setattr(mlflow, "start_run", rec("start_run", contextlib.nullcontext()))
    monkeypatch.setattr(mlflow.pyfunc, "log_model", rec("log_model", SimpleNamespace(registered_model_version="1")))
    monkeypatch.setattr(mlflow, "MlflowClient", lambda: SimpleNamespace(set_registered_model_alias=lambda *a: None))
    monkeypatch.setattr(log_agent, "log_kwargs", lambda *a: {})
    monkeypatch.setattr(sys, "argv", ["log_agent", "--catalog", "cat", "--catalog-guard", "cat",
                                      "--llm-heavy-endpoint", "h", "--llm-fast-endpoint", "f"])
    log_agent.main()
    names = [e[0] for e in rec.events]
    assert names[:3] == ["set_experiment", "start_run", "log_model"], names


def test_tool_loop_answers_a_repeated_call_from_the_first_result():
    # go/fins-demo 10/28: the fast tier re-read read_segment_metrics three times with the same arguments (220K tokens).
    from langchain_core.messages import AIMessage, ToolMessage
    seen_msgs = []
    script = [AIMessage(content="", tool_calls=[{"name": "read_segment_metrics", "args": {"scope": "segment"}, "id": "a"}]),
              AIMessage(content="", tool_calls=[{"name": "read_segment_metrics", "args": {"scope": "segment"}, "id": "b"}]),
              AIMessage(content="", tool_calls=[{"name": "read_segment_metrics", "args": {"scope": "hero"}, "id": "c"}]),
              AIMessage(content="done")]

    class Bound:
        def invoke(self, msgs):
            seen_msgs.append(list(msgs))
            return script[len(seen_msgs) - 1]

    runs = []
    tool = SimpleNamespace(name="read_segment_metrics", invoke=lambda args: runs.append(args) or "x" * 1000)
    model = SimpleNamespace(bind_tools=lambda tools: Bound())
    text, calls = G.tool_loop(model, {"read_segment_metrics": tool}, "system", "user")
    assert text == "done"
    assert runs == [{"scope": "segment"}, {"scope": "hero"}]  # the repeat did not run the tool
    assert [c[1] for c in calls] == [{"scope": "segment"}, {"scope": "hero"}]
    tool_msgs = [m for m in seen_msgs[-1] if isinstance(m, ToolMessage)]
    assert [len(m.content) for m in tool_msgs] == [1000, len(G.REPEAT_NOTE), 1000]
