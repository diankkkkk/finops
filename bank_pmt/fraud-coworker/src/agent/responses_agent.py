"""The portfolio agent as an MLflow ResponsesAgent (FR-7, models-from-code). One request is one agent
run: custom_inputs carry mode (scheduled | run_now | resume), proposal_id and agent_run_id. The graph
and its workspace dependencies are built per run by src/agent/run_agent.py from FRAUD_DEMO_* variables.
It needs Spark (the proposal append runs as the caller), so it runs in a job, as the portfolio_agent job does.
mode=validate is the log-time input example (G6): MLflow calls predict on it while logging, so it answers
without running the agent or touching the workspace."""
import json
import uuid

import mlflow
from mlflow.pyfunc import ResponsesAgent
from mlflow.types.responses import ResponsesAgentRequest, ResponsesAgentResponse

MODES = ("scheduled", "run_now", "resume")
VALIDATE = "validate"


class PortfolioAgent(ResponsesAgent):
    def predict(self, request: ResponsesAgentRequest) -> ResponsesAgentResponse:
        from src.agent import run_agent

        ci = dict(request.custom_inputs or {})
        mode = ci.get("mode", "scheduled")
        if mode == VALIDATE:
            item = self.create_text_output_item(text=json.dumps({"outcome": VALIDATE}), id=str(uuid.uuid4()))
            return ResponsesAgentResponse(output=[item], custom_outputs={"outcome": VALIDATE})
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        result = run_agent.run(run_agent.Settings.from_environment(), mode, ci.get("proposal_id"), ci.get("agent_run_id"))
        item = self.create_text_output_item(text=json.dumps({"outcome": result["outcome"]}), id=str(uuid.uuid4()))
        return ResponsesAgentResponse(output=[item], custom_outputs=result)


mlflow.models.set_model(PortfolioAgent())
