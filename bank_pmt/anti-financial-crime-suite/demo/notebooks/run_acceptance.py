# Databricks notebook source
# MAGIC %md
# MAGIC # AFC Demo — real onboarding acceptance run
# MAGIC Executes the same orchestrator used by the app, without requiring an interactive browser OAuth session.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_demo", "Demo catalog")
dbutils.widgets.text("warehouse_id", "", "SQL warehouse ID")
dbutils.widgets.text("model_endpoint", "databricks-claude-sonnet-4-5", "Extraction model endpoint")
dbutils.widgets.text("risk_endpoint", "afc-demo-risk-engine", "Risk endpoint")
dbutils.widgets.text("risk_challenger_endpoint", "afc-demo-risk-engine-challenger", "Challenger endpoint")
dbutils.widgets.text("transcription_endpoint", "whisper-large-v3", "Transcription endpoint")
dbutils.widgets.text("fixture_root", "", "Workspace fixture directory")
dbutils.widgets.text("ledger_extract_job_id", "", "Agent Ledger extract job ID")

catalog = dbutils.widgets.get("catalog").strip()
# --- single-schema physical layout adapter (mirrors agent_framework.schema) -------------------
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
_single = (dbutils.widgets.get("schema_mode").strip() or "multi") == "single"
_demo_schema = dbutils.widgets.get("demo_schema").strip()
import os as _os
_os.environ["SCHEMA_MODE"] = dbutils.widgets.get("schema_mode").strip() or "multi"
_os.environ["DEMO_SCHEMA"] = _demo_schema
if _single and not _demo_schema:
    raise ValueError("schema_mode=single requires demo_schema")
_PREFIX = {"silver": "silver_", "gold": "gold_", "reference": "reference_", "audit": "audit_",
           "reporting": "reporting_", "governance": "governance_", "agent_ledger": "agent_ledger_",
           "agent_ledger_pg": "pg_", "investigations_demo": "inv_", "reporting_demo": "rep_"}
def _fq(schema, table):
    """Single-mode-aware fully-qualified name (mirrors agent_framework.schema.fq)."""
    if _single:
        return f"{catalog}.{_demo_schema}.{_PREFIX[schema]}{table}"
    return f"{catalog}.{schema}.{table}"

warehouse_id = dbutils.widgets.get("warehouse_id").strip()
model_endpoint = dbutils.widgets.get("model_endpoint").strip()
risk_endpoint = dbutils.widgets.get("risk_endpoint").strip()
risk_challenger_endpoint = dbutils.widgets.get("risk_challenger_endpoint").strip()
transcription_endpoint = dbutils.widgets.get("transcription_endpoint").strip()
fixture_root = dbutils.widgets.get("fixture_root").strip()
ledger_extract_job_id = dbutils.widgets.get("ledger_extract_job_id").strip()
if not all((catalog, warehouse_id, model_endpoint, risk_endpoint, fixture_root)):
    raise RuntimeError("catalog, warehouse_id, model_endpoint, risk_endpoint and fixture_root are required")

# COMMAND ----------
import json
from pathlib import Path

from onboarding.config import Settings
from onboarding.events import EventStore
from onboarding.fixtures import FixtureRegistry
from onboarding.orchestrator import Orchestrator
from onboarding.tools import DatabricksTools
from onboarding.tracing import setup_tracing

settings = Settings(
    catalog=catalog,
    warehouse_id=warehouse_id,
    warehouse_name=None,
    model_endpoint=model_endpoint,
    risk_endpoint=risk_endpoint,
    risk_challenger_endpoint=risk_challenger_endpoint,
    transcription_endpoint=transcription_endpoint,
    payment_network_app_name="afc-payment-network",
    # Acceptance exercises the same deployed integration contract as the app. Agent Ledger is
    # registered against this experiment's demo_kyc_* trace tables; using a private acceptance
    # experiment would produce valid traces that the Ledger can never discover.
    mlflow_experiment=f"/Shared/afc-demo-onboarding-traces-{catalog}",
    trace_table_prefix="demo_kyc",
    ledger_extract_job_id=ledger_extract_job_id or None,
    ledger_extract_job_name=None,
    fixture_root=Path(fixture_root),
)
registry = FixtureRegistry(settings.fixture_root)
fixture_count = registry.verify_all()
tools = DatabricksTools(settings)
setup_tracing(tools.settings)
store = EventStore()
orchestrator = Orchestrator(registry, tools, store)

_, before_rows = tools._sql(f"SELECT count(*) AS span_count FROM {_fq('audit', 'demo_kyc_otel_spans')}")
span_count_before = int(before_rows[0][0])

run_id = orchestrator.start()
await orchestrator.start_lane(run_id, "business")
await orchestrator.start_lane(run_id, "charity")
await orchestrator.wait(run_id)
await orchestrator.wait_for_ledger(run_id)

_, after_rows = tools._sql(f"SELECT count(*) AS span_count FROM {_fq('audit', 'demo_kyc_otel_spans')}")
span_count_after = int(after_rows[0][0])

events = store.snapshot(run_id)
failed = [event for event in events if event["status"] == "failed"]
lanes = [event for event in events if event["kind"] == "lane"]
charity_score = next(
    event for event in events
    if event["lane"] == "charity" and event["title"] == "Score non-profit risk"
    and event["status"] == "completed"
)
monitoring_alert_id = f"ALERT-MON-{run_id.removeprefix('RUN-')}"
tools._sql(
    f"""
INSERT INTO {_fq('gold', 'alerts')}
(alert_id, alert_type, customer_id, transaction_id, screening_id, alert_score,
 typology_version_id, model_version, alert_status, case_id, created_at, triaged_at,
 closed_at, updated_at)
VALUES (:alert_id, 'monitoring', :customer_id, NULL, NULL, :alert_score,
 NULL, :model_version, 'open', NULL, current_timestamp(), NULL, NULL, current_timestamp())
""",
    [
        {"name": "alert_id", "value": monitoring_alert_id, "type": "STRING"},
        {"name": "customer_id", "value": "ORG-US-0417", "type": "STRING"},
        {"name": "alert_score", "value": "0.9400", "type": "DECIMAL(5,4)"},
        {"name": "model_version", "value": "demo-monitoring-pattern-v1", "type": "STRING"},
    ],
)
rescore_features = dict(charity_score["details"]["features"])
rescore_features["cash_intensity"] = 1.0
rescore_features["transaction_geography_level"] = "prohibited"
rescore = await tools.rescore_risk(
    features=rescore_features,
    trigger_alert_id=monitoring_alert_id,
    rescore_reason="Monitoring detected intensive cross-border cash activity",
    previous_risk_profile_id=charity_score["details"]["result"]["risk_profile_id"],
)
result = {
    "run_id": run_id,
    "fixture_count": fixture_count,
    "event_count": len(events),
    "span_count_before": span_count_before,
    "span_count_after": span_count_after,
    "failed": failed,
    "lanes": lanes,
    "monitoring_alert_id": monitoring_alert_id,
    "post_monitoring_rescore": rescore,
}
print(json.dumps(result, indent=2, default=str))
if (failed or len(lanes) != 3 or any(event["status"] != "completed" for event in lanes)
        or span_count_after < span_count_before + 3):
    raise RuntimeError(json.dumps(result, default=str))
dbutils.notebook.exit(json.dumps(result, default=str))
