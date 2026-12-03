"""G6: logging the portfolio agent never runs it. MLflow predicts on the input example while logging, so the
example must take the validate path: no FRAUD_DEMO_* env, no Spark, no Lakebase, no model call."""
import json
import os

import mlflow
import pytest

from src.agent import log_agent, run_agent

CAT = "fraud_false_decline_demo_catalog"


@pytest.fixture
def local_mlflow(tmp_path, monkeypatch):
    for k in [k for k in os.environ if k.startswith(("FRAUD_DEMO_", "DATABRICKS_"))]:
        monkeypatch.delenv(k)
    monkeypatch.chdir(tmp_path)  # the default artifact root is ./mlruns
    mlflow.set_tracking_uri(f"sqlite:///{tmp_path}/mlflow.db")
    mlflow.set_experiment("log_agent_test")
    yield
    mlflow.set_tracking_uri(None)


def test_log_agent_does_not_run_the_agent(local_mlflow, monkeypatch):
    calls = []

    def forbidden(*a, **k):
        calls.append(a)
        raise AssertionError("the agent ran at log time")

    monkeypatch.setattr(run_agent, "run", forbidden)
    monkeypatch.setattr(run_agent.Settings, "from_environment", classmethod(forbidden))
    with mlflow.start_run():
        info = mlflow.pyfunc.log_model(
            name=log_agent.MODEL,
            **log_agent.log_kwargs(CAT, "databricks-claude-sonnet-5-5", "databricks-claude-haiku-5-5"))
    assert calls == []
    local = mlflow.artifacts.download_artifacts(info.model_uri)
    assert mlflow.models.Model.load(local).load_input_example(local)["custom_inputs"] == {"mode": "validate"}
    model = mlflow.pyfunc.load_model(info.model_uri)
    out = model.predict(log_agent.INPUT_EXAMPLE)
    assert json.loads(out["output"][0]["content"][0]["text"]) == {"outcome": "validate"}
    assert calls == []


def test_real_modes_still_run_the_agent(monkeypatch):
    """The validate shortcut is only for mode=validate: scheduled (the default) still runs the agent."""
    from mlflow.types.responses import ResponsesAgentRequest

    from src.agent import responses_agent as RA

    seen = []
    monkeypatch.setattr(run_agent.Settings, "from_environment", classmethod(lambda cls: "settings"))
    monkeypatch.setattr(run_agent, "run", lambda s, mode, pid, rid: seen.append(mode) or {"outcome": "no_change"})
    for ci in ({}, {"mode": "run_now"}):
        RA.PortfolioAgent().predict(ResponsesAgentRequest(input=[{"role": "user", "content": "x"}], custom_inputs=ci))
    assert seen == ["scheduled", "run_now"]
