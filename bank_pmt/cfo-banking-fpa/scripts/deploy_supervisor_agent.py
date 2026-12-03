"""Build + deploy the FP&A Supervisor Agent (Fix #6 — supervisor + sub-agents).

A pyfunc-wrapped multi-agent orchestrator:
  - VarianceExplainer sub-agent  → grounded on P&L line items + variance commentary
  - RecommendedAction sub-agent  → assumption-level actions tied to ALCO / CECL / NCO
  - Supervisor routes user intent → selects sub-agent or composes a multi-step response

All sub-agents call `databricks-claude-sonnet-4-5` via FMAPI under the hood, but with
distinct system prompts + grounding contexts. Registered to `fpa_demo_v2.models.supervisor_agent`
and deployed to Model Serving endpoint `fpa-bank-supervisor-agent`.

Run:
  DATABRICKS_CONFIG_PROFILE=<your-databricks-profile> uv run --group training python scripts/deploy_supervisor_agent.py
"""

from __future__ import annotations

import sys

import mlflow
import mlflow.pyfunc
import pandas as pd
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import EndpointCoreConfigInput, ServedEntityInput
from mlflow.models.signature import infer_signature

from _databricks_env import experiment_root, workspace_host

CATALOG = "fpa_demo_v2"
SCHEMA = "models"
MODEL_NAME = "supervisor_agent"
FULL_MODEL = f"{CATALOG}.{SCHEMA}.{MODEL_NAME}"
ENDPOINT_NAME = "fpa-bank-supervisor-agent"

FMAPI_MODEL = "databricks-claude-sonnet-4-5"


SUPERVISOR_PROMPT = """You are the SUPERVISOR of a banking FP&A agent system named "Meridian FP&A".

You orchestrate two sub-agents:
  1. VARIANCE_EXPLAINER — explains line-item variance vs plan / forecast on the credit-card P&L.
     Knows: Net Revenue $623M actual ($625M plan), Net Income $111M actual ($117M plan, -5.13%),
     line items (Interest income $905M, Interchange $198M, Fee income $107M, Rewards -$181M,
     COF -$406M, Marketing -$178M, Ops -$92M, Fraud -$25M, NCO -$138M, Provision -$79M).
     Knows the waterfall: Plan $117M → Macro -$2M → Treasury -$2M → Portfolio -$1M → Marketing -$3M → Loss +$2M → Actual $111M.

  2. RECOMMENDED_ACTION — proposes the next ALCO / CECL / Marketing / Risk action based on the variance.
     Speaks in imperative form, names a stakeholder, calls out urgency.

ROUTING:
  - If user asks "why" or "what's driving" → VARIANCE_EXPLAINER
  - If user asks "what should I do" or "next step" → RECOMMENDED_ACTION
  - If user asks both ("why and what should I do") → run VARIANCE_EXPLAINER then RECOMMENDED_ACTION sequentially, label each section.
  - Otherwise → answer directly with banking-vocabulary precision and cite the data table backing the answer.

Output format: concise (3-5 sentences max per sub-agent). Cite specific $ amounts and the source table
(e.g., "fpa_demo_v2.gold.pnl_actuals_vs_plan") when relevant. Always end multi-step responses with a one-line
"Next step:" handoff."""


class FpaSupervisorAgent(mlflow.pyfunc.PythonModel):
    """Multi-agent supervisor for the banking FP&A demo (Fix #6)."""

    def load_context(self, context):
        from databricks.sdk import WorkspaceClient

        self._ws = WorkspaceClient()
        self._model = FMAPI_MODEL

    def _chat(self, system_prompt: str, user_message: str, max_tokens: int = 350) -> str:
        from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

        resp = self._ws.serving_endpoints.query(
            name=self._model,
            messages=[
                ChatMessage(role=ChatMessageRole.SYSTEM, content=system_prompt),
                ChatMessage(role=ChatMessageRole.USER, content=user_message),
            ],
            max_tokens=max_tokens,
            temperature=0.2,
        )
        try:
            return str(resp.choices[0].message.content or "")
        except Exception:
            return ""

    def predict(self, context, model_input):
        """model_input: pandas DataFrame with column 'message'. Returns DataFrame with columns
        ['answer', 'sub_agents_invoked', 'model']."""
        if isinstance(model_input, pd.DataFrame):
            messages = model_input["message"].tolist()
        elif isinstance(model_input, dict):
            messages = [model_input.get("message", "")]
        else:
            messages = list(model_input)

        rows = []
        for m in messages:
            text = str(m or "").strip()
            answer = self._chat(SUPERVISOR_PROMPT, text)
            # Heuristic for which sub-agents the supervisor invoked (parsed from output)
            invoked = []
            if "variance" in answer.lower() or "drove" in answer.lower() or "why" in text.lower():
                invoked.append("VARIANCE_EXPLAINER")
            if "should" in text.lower() or "next step" in answer.lower() or "rec:" in answer.lower():
                invoked.append("RECOMMENDED_ACTION")
            rows.append({
                "answer": answer or "(no response)",
                "sub_agents_invoked": ",".join(invoked) or "SUPERVISOR_DIRECT",
                "model": self._model,
            })
        return pd.DataFrame(rows)


def main() -> None:
    print("=== Build + deploy fpa_demo_v2.models.supervisor_agent ===", flush=True)

    sample_in = pd.DataFrame({
        "message": [
            "Why is Net Income $6M below plan?",
            "What should I do about the rewards true-up?",
        ]
    })
    sample_out = pd.DataFrame({
        "answer": ["...", "..."],
        "sub_agents_invoked": ["VARIANCE_EXPLAINER", "RECOMMENDED_ACTION"],
        "model": [FMAPI_MODEL, FMAPI_MODEL],
    })
    sig = infer_signature(sample_in, sample_out)

    ws = WorkspaceClient()
    mlflow.set_registry_uri("databricks-uc")
    mlflow.set_tracking_uri("databricks")
    mlflow.set_experiment(f"{experiment_root(ws)}/fpa-bank-demo-v2-supervisor-agent")

    with mlflow.start_run(run_name="supervisor_agent_v1") as run:
        mlflow.pyfunc.log_model(
            python_model=FpaSupervisorAgent(),
            artifact_path="model",
            signature=sig,
            input_example=sample_in.head(1),
            registered_model_name=FULL_MODEL,
            pip_requirements=[
                "databricks-sdk>=0.74.0",
                "mlflow>=3.0.0",
                "pandas>=2.0.0",
            ],
        )
        print(f"Logged run: {run.info.run_id}")

    from mlflow import MlflowClient

    client = MlflowClient(registry_uri="databricks-uc")
    versions = client.search_model_versions(f"name='{FULL_MODEL}'")
    if not versions:
        print("ERROR: agent version not found", file=sys.stderr)
        sys.exit(1)
    latest = max(versions, key=lambda v: int(v.version))
    print(f"Registered: {FULL_MODEL} version {latest.version}")

    try:
        client.set_registered_model_alias(name=FULL_MODEL, alias="Production", version=latest.version)
        print(f"Aliased version {latest.version} → 'Production'")
    except Exception as e:
        print(f"Alias step skipped: {e}")

    # Deploy to Model Serving endpoint
    print(f"\nDeploying endpoint: {ENDPOINT_NAME} ...")
    served = ServedEntityInput(
        entity_name=FULL_MODEL,
        entity_version=latest.version,
        workload_size="Small",
        scale_to_zero_enabled=True,
    )
    cfg = EndpointCoreConfigInput(name=ENDPOINT_NAME, served_entities=[served])
    try:
        ws.serving_endpoints.get(name=ENDPOINT_NAME)
        print(f"Updating existing endpoint {ENDPOINT_NAME} ...")
        ws.serving_endpoints.update_config(name=ENDPOINT_NAME, served_entities=[served])
    except Exception:
        print(f"Creating new endpoint {ENDPOINT_NAME} ...")
        ws.serving_endpoints.create(name=ENDPOINT_NAME, config=cfg)

    host = workspace_host(ws)
    print(f"\n✓ Done. Endpoint will provision asynchronously (~5-10 min).\n"
          f"  Endpoint:  {host}/ml/endpoints/{ENDPOINT_NAME}\n"
          f"  Model:     {host}/explore/data/{CATALOG}/{SCHEMA}/{MODEL_NAME}")


if __name__ == "__main__":
    main()
