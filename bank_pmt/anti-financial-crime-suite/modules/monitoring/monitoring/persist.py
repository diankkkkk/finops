"""Fail-closed persistence for an immutable monitoring detection and its operational alert."""
from __future__ import annotations

import json
from datetime import datetime

from agent_framework.ids import new_ulid
from agent_framework.schema import fq
from pyspark.sql import functions as F

from .core.scoring import MonitoringScore


def persist_detection(
    spark, catalog: str, *, customer_id: str, subject_customer_ids: list[str],
    typology_version_id: str, model_version: str, feature_snapshot_id: str,
    peer_group: str, observation_started_at: datetime, observation_ended_at: datetime,
    result: MonitoringScore,
) -> tuple[str, str]:
    if len(set(subject_customer_ids)) < 2:
        raise ValueError("relationship detection requires at least two distinct customers")
    if abs(sum(result.feature_attributions.values()) - 1.0) > 1e-6:
        raise ValueError("normalized feature attributions must sum to one")
    if not typology_version_id or not model_version or not feature_snapshot_id:
        raise ValueError("typology, model and feature snapshot versions are required")
    alert_id, detection_id = new_ulid(), new_ulid()
    alert = spark.range(1).select(
        F.lit(alert_id).alias("alert_id"), F.lit("monitoring").alias("alert_type"),
        F.lit(customer_id).alias("customer_id"), F.lit(None).cast("string").alias("transaction_id"),
        F.lit(None).cast("string").alias("screening_id"),
        F.lit(result.alert_score).cast("decimal(5,4)").alias("alert_score"),
        F.lit(typology_version_id).alias("typology_version_id"), F.lit(model_version).alias("model_version"),
        F.lit("open").alias("alert_status"), F.lit(None).cast("string").alias("case_id"),
        F.current_timestamp().alias("created_at"), F.lit(None).cast("timestamp").alias("triaged_at"),
        F.lit(None).cast("timestamp").alias("closed_at"), F.current_timestamp().alias("updated_at"),
    )
    detection = spark.range(1).select(
        F.lit(detection_id).alias("monitoring_detection_id"), F.lit(alert_id).alias("alert_id"),
        F.array(*[F.lit(i) for i in subject_customer_ids]).alias("subject_customer_ids"),
        F.lit(observation_started_at).cast("timestamp").alias("observation_started_at"),
        F.lit(observation_ended_at).cast("timestamp").alias("observation_ended_at"),
        F.lit(feature_snapshot_id).alias("feature_snapshot_id"), F.lit(model_version).alias("model_version"),
        F.lit(peer_group).alias("peer_group"),
        F.lit(json.dumps(result.feature_values, sort_keys=True, separators=(",", ":"))).alias("feature_values"),
        F.lit(json.dumps(result.feature_attributions, sort_keys=True, separators=(",", ":"))).alias("feature_attributions"),
        F.current_timestamp().alias("detected_at"),
    )
    # Alert first because the immutable detection FK must never point at a missing operational row.
    # Resolve through the schema resolver so single-schema deployments (one physical schema, logical
    # name → table-name prefix) write to the prefixed table; unchanged in the default multi mode.
    alert.writeTo(fq(catalog, "gold", "alerts")).append()
    detection.writeTo(fq(catalog, "gold", "monitoring_detections")).append()
    return alert_id, detection_id
