"""Governed warehouse writes for monitoring analyst decisions."""
from __future__ import annotations

import os
import copy
import json
from typing import Any

from agent_framework.ids import new_ulid
from agent_framework.schema import fq
from agent_framework.sql import run_query, safe_identifier
from agent_framework.warehouses import get_configured_warehouse_id

_lakebase: Any | None = None


def configure_lakebase(client: Any) -> None:
    global _lakebase
    _lakebase = client


def score_and_persist_detection() -> dict:
    """Score the current governed snapshot through Model Serving and append its Delta result."""
    if _lakebase is None:
        raise RuntimeError("monitoring Lakebase projection is unavailable")
    source = _lakebase.execute(
        "SELECT d.feature_values FROM monitoring_pg.monitoring_detections d "
        "JOIN monitoring_pg.alerts a ON a.alert_id=d.alert_id "
        "WHERE a.alert_type=%s ORDER BY a.created_at DESC LIMIT 1", ("monitoring",))
    if len(source) != 1:
        raise RuntimeError("no Lakebase monitoring feature snapshot is available to rescore")
    feature_values = source[0]["feature_values"]
    if isinstance(feature_values, str):
        feature_values = json.loads(feature_values)
    names = ("related_party_cycle_closure_3hop", "threshold_proximity_ratio_90d",
             "flow_amplitude_trend_14w", "cycle_time_compression", "declared_activity_variance")
    record = {f"feature_{index}": float(feature_values[name]) for index, name in enumerate(names)}
    from databricks.sdk import WorkspaceClient
    endpoint_name = os.environ.get("DEMO_MONITORING_ENDPOINT", "").strip()
    if not endpoint_name:
        raise RuntimeError("DEMO_MONITORING_ENDPOINT is required")
    workspace = WorkspaceClient()
    response = workspace.serving_endpoints.query(name=endpoint_name, dataframe_records=[record])
    predictions = response.predictions or []
    if len(predictions) != 1 or not isinstance(predictions[0], dict):
        raise RuntimeError("monitoring endpoint returned an invalid prediction")
    prediction = predictions[0]
    score = float(prediction["alert_score"])
    attributions = json.loads(prediction["feature_attributions"])
    if score < 0.80:
        raise RuntimeError(f"relationship score {score} did not cross the alert threshold")
    endpoint = workspace.serving_endpoints.get(endpoint_name)
    entity = endpoint.config.served_entities[0]
    model_version = f"models:/{entity.entity_name}/{entity.entity_version}"
    alert_id, detection_id, snapshot_id = new_ulid(), new_ulid(), f"fs_{new_ulid()}"
    catalog = safe_identifier(os.environ["CATALOG"], what="catalog")
    warehouse_id = get_configured_warehouse_id()
    common = [
        {"name": "alert", "value": alert_id, "type": "STRING"},
        {"name": "model", "value": model_version, "type": "STRING"},
    ]
    run_query(
        f"INSERT INTO {fq(catalog, 'gold', 'alerts')} (alert_id,alert_type,customer_id,transaction_id,screening_id,"
        "alert_score,typology_version_id,model_version,alert_status,case_id,created_at,triaged_at,closed_at,updated_at) "
        "VALUES (:alert,'monitoring','CUST-US-4471902',NULL,NULL,CAST(:score AS DECIMAL(5,4)),"
        "'TYP-042-2026-08-V1',:model,'open',NULL,current_timestamp(),NULL,NULL,current_timestamp())",
        warehouse_id=warehouse_id, parameters=common + [{"name": "score", "value": score, "type": "DOUBLE"}],
    )
    run_query(
        f"INSERT INTO {fq(catalog, 'gold', 'monitoring_detections')} (monitoring_detection_id,alert_id,subject_customer_ids,"
        "observation_started_at,observation_ended_at,feature_snapshot_id,model_version,peer_group,feature_values,"
        "feature_attributions,detected_at) VALUES (:detection,:alert,array('CUST-US-4471902','ORG-US-2207',"
        "'ORG-US-0417'),timestamp'2026-05-25 00:00:00',timestamp'2026-08-31 00:00:00',:snapshot,:model,"
        "'cash-intensive small business',:features,:attrs,current_timestamp())",
        warehouse_id=warehouse_id, parameters=common + [
            {"name": "detection", "value": detection_id, "type": "STRING"},
            {"name": "snapshot", "value": snapshot_id, "type": "STRING"},
            {"name": "features", "value": json.dumps(feature_values, sort_keys=True), "type": "STRING"},
            {"name": "attrs", "value": json.dumps(attributions, sort_keys=True), "type": "STRING"},
        ],
    )
    return {"alert_id": alert_id, "feature_snapshot_id": snapshot_id, "alert_score": score,
            "model_version": model_version}


def configured() -> bool:
    return bool(os.environ.get("CATALOG", "").strip())


def read_detection_projection(template: dict) -> dict:
    if _lakebase is None:
        raise RuntimeError("monitoring Lakebase projection is unavailable")
    rows = _lakebase.execute(
        "SELECT a.alert_id, a.alert_score, a.model_version, d.feature_snapshot_id, "
        "d.peer_group, d.feature_values, d.feature_attributions "
        "FROM monitoring_pg.alerts a JOIN monitoring_pg.monitoring_detections d "
        "ON d.alert_id=a.alert_id WHERE a.alert_type=%s ORDER BY a.created_at DESC LIMIT 1",
        ("monitoring",),
    )
    if len(rows) != 1:
        raise RuntimeError(f"expected one current monitoring detection in Lakebase, found {len(rows)}")
    row = rows[0]
    projection = copy.deepcopy(template)
    projection["alert"].update({
        "alert_id": row["alert_id"], "score": float(row["alert_score"]),
        "model_version": "Relationship XGBoost · champion",
        "technical_model_version": row["model_version"],
        "feature_snapshot_id": row["feature_snapshot_id"],
        "peer_group": row["peer_group"],
    })
    values = json.loads(row["feature_attributions"])
    projection["alert"]["attributions"] = [
        {"feature": name, "value": float(value)} for name, value in values.items()
    ]
    feature_values = json.loads(row["feature_values"])
    evidence = feature_values.get("presentation_evidence")
    if not isinstance(evidence, dict):
        raise RuntimeError("monitoring detection is missing calculated presentation_evidence")
    projection["evidence"] = {
        "growth": f'{evidence["amplitude_growth_ratio"]:.2f}×',
        "near_threshold": f'{evidence["threshold_proximity_percent"]:.1f}%',
        "cycles": int(evidence["complete_cycle_count"]),
        "cycle_days": f'{evidence["cycle_days_first"]:g}d → {evidence["cycle_days_latest"]:g}d',
        "cycle_days_latest": f'{evidence["cycle_days_latest"]:g}',
        "declared": f'${evidence["declared_monthly_volume"] / 1000:g}K/mo',
        "actual": f'${evidence["actual_monthly_volume"] / 1000:.1f}K/mo',
        "threshold_count": int(evidence["near_threshold_count"]),
        "cash_count": int(evidence["cash_transaction_count"]),
        "loop_amounts": evidence["loop_amounts"],
        "loop_growth_ratio": float(evidence["loop_growth_ratio"]),
        "cash_amounts": evidence["cash_amounts"],
        "cycle_durations": evidence["cycle_durations"],
    }
    alert_counts = evidence["account_alert_counts"]
    for account in projection["accounts"]:
        count = int(alert_counts[account["customer_id"]])
        account["alerts"] = count
        account["result"] = "clean" if count == 0 else "alert"
    edge_amounts = evidence["edge_weekly_amounts"]
    customer_by_account = {account["id"]: account["customer_id"] for account in projection["accounts"]}
    for edge in projection["network"]["edges"]:
        key = f'{customer_by_account[edge["source"]]}->{customer_by_account[edge["target"]]}'
        edge["amount"] = f'${edge_amounts[key]:,.0f}/wk'
    projection["network"]["cash_daily_average"] = f'${evidence["cash_daily_average"]:,.0f}/day cash'
    return projection


def write_disposition(*, alert_id: str, decision: str, rationale: str) -> dict:
    if _lakebase is None:
        raise RuntimeError("monitoring Lakebase write path is unavailable")
    disposition_id = new_ulid()
    actor = os.environ.get("DEMO_MONITORING_ANALYST", "monitoring.analyst")
    policy_id = os.environ.get("DEMO_MONITORING_POLICY_ID", "")
    if not policy_id:
        raise RuntimeError("DEMO_MONITORING_POLICY_ID is required for a governed analyst decision")
    rows = _lakebase.execute(
        "WITH inserted AS (INSERT INTO monitoring_events.monitoring_alert_dispositions "
        "(monitoring_disposition_id, alert_id, disposition_decision, disposition_rationale, "
        "policy_id, decided_by, decided_at) VALUES (%s,%s,%s,%s,%s,%s,clock_timestamp()) "
        "ON CONFLICT (alert_id, disposition_decision, disposition_rationale) DO NOTHING "
        "RETURNING monitoring_disposition_id, decided_at) "
        "SELECT monitoring_disposition_id, decided_at FROM inserted UNION ALL "
        "SELECT monitoring_disposition_id, decided_at FROM monitoring_events.monitoring_alert_dispositions "
        "WHERE alert_id=%s AND disposition_decision=%s AND disposition_rationale=%s "
        "AND NOT EXISTS (SELECT 1 FROM inserted) LIMIT 1",
        (disposition_id, alert_id, decision, rationale, policy_id, actor,
         alert_id, decision, rationale),
    )
    if len(rows) != 1:
        raise RuntimeError("Lakebase did not acknowledge the monitoring disposition")
    return {"monitoring_disposition_id": rows[0]["monitoring_disposition_id"], "alert_id": alert_id,
            "decision": decision, "rationale": rationale, "decided_by": actor,
            "decided_at": rows[0]["decided_at"].isoformat(), "persisted": True,
            "persistence": "lakebase_cdf"}
