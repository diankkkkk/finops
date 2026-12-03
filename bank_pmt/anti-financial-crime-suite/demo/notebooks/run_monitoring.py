# Databricks notebook source
"""Extract the Walter relationship window, score it, and persist one governed monitoring alert."""
from datetime import datetime, timezone
from decimal import Decimal
import json

from databricks.sdk import WorkspaceClient
from monitoring.core.features import Transaction, extract_relationship_evidence, extract_relationship_features
from monitoring.core.scoring import MonitoringScore
from monitoring.persist import persist_detection

dbutils.widgets.text("catalog", "afc_demo", "Target catalog")
dbutils.widgets.text("force_rescore", "false", "Create a fresh scored result")
dbutils.widgets.text("endpoint_name", "afc-demo-monitoring", "Monitoring serving endpoint")
catalog = dbutils.widgets.get("catalog")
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

force_rescore = dbutils.widgets.get("force_rescore").lower() == "true"
endpoint_name = dbutils.widgets.get("endpoint_name").strip()
existing = spark.sql(f"""
SELECT d.alert_id FROM {_fq('gold', 'monitoring_detections')} d
JOIN {_fq('gold', 'alerts')} a ON a.alert_id=d.alert_id
WHERE d.feature_snapshot_id='fs_88219' AND a.alert_type='monitoring'
LIMIT 1
""").collect()
if existing and not force_rescore:
    print(f"Detection already present: {existing[0]['alert_id']}")
else:
    raw = spark.sql(f"""
    SELECT transaction_id,customer_id,counterparty_customer_id,amount,transaction_type,event_ts
    FROM {_fq('silver', 'transactions')}
    WHERE transaction_id LIKE 'TM-WALTER-%'
    ORDER BY event_ts,transaction_id
    """).collect()
    if len(raw) != 83:
        raise RuntimeError(f"Expected 83 governed monitoring transactions, found {len(raw)}")
    transactions = [Transaction(r.transaction_id,r.customer_id,r.counterparty_customer_id,
                                Decimal(str(r.amount)),r.transaction_type,r.event_ts) for r in raw]
    declared_volume = Decimal("6000")
    features = extract_relationship_features(transactions, declared_monthly_volume=declared_volume)
    evidence = extract_relationship_evidence(transactions, declared_monthly_volume=declared_volume)
    subject_ids = ["CUST-US-4471902","ORG-US-2207","ORG-US-0417"]
    prior_alert_counts = spark.sql(f"""
    SELECT a.customer_id, count(*) AS alert_count FROM {_fq('gold', 'alerts')} a
    JOIN {_fq('gold', 'monitoring_detections')} d ON d.alert_id=a.alert_id
    WHERE a.customer_id IN ('CUST-US-4471902','ORG-US-2207','ORG-US-0417')
      AND a.alert_type='monitoring'
      AND size(d.subject_customer_ids) = 1
    GROUP BY a.customer_id
    """).collect()
    counts = {row.customer_id: int(row.alert_count) for row in prior_alert_counts}
    evidence["account_alert_counts"] = {customer_id: counts.get(customer_id, 0) for customer_id in subject_ids}
    model_uri = f"models:/{_fq('gold', 'tm_relationship_xgb')}@champion"
    record = {f"feature_{index}": float(value) for index, value in enumerate(features.vector())}
    response = WorkspaceClient().serving_endpoints.query(
        name=endpoint_name,
        dataframe_records=[record],
    )
    predictions = response.predictions or []
    if len(predictions) != 1 or not isinstance(predictions[0], dict):
        raise RuntimeError("Monitoring endpoint returned an invalid prediction")
    prediction = predictions[0]
    feature_values = features.as_dict()
    feature_values["presentation_evidence"] = evidence
    result = MonitoringScore(
        alert_score=float(prediction["alert_score"]),
        feature_values=feature_values,
        feature_attributions=json.loads(prediction["feature_attributions"]),
    )
    if result.alert_score < 0.80:
        raise RuntimeError(f"Relationship model did not cross the alert threshold: {result.alert_score}")
    alert_id, detection_id = persist_detection(
        spark,catalog,customer_id="CUST-US-4471902",
        subject_customer_ids=subject_ids,
        typology_version_id="TYP-042-2026-08-V1",model_version=model_uri,
        feature_snapshot_id=(f"fs_{int(datetime.now(timezone.utc).timestamp())}" if force_rescore else "fs_88219"),peer_group="cash-intensive small business",
        observation_started_at=datetime(2026,5,25,tzinfo=timezone.utc),
        observation_ended_at=datetime(2026,8,31,tzinfo=timezone.utc),result=result)
    print({"alert_id":alert_id,"detection_id":detection_id,"score":result.alert_score,
           "attribution_sum":sum(result.feature_attributions.values())})
