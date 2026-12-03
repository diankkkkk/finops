"""Coherent offline projection of the governed Walter relationship detection."""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

DETECTION = {
    "subject": {"name": "Walter H. White", "customer_id": "CUST-US-4471902", "business_day": 169},
    "metrics": {"alerts_today": 38417, "to_analyst": 2104, "latency": "4m 08s", "typologies": 46},
    "accounts": [
        {"id": "PERS-8841", "customer_id": "CUST-US-4471902", "name": "Personal", "alerts": 0, "result": "clean"},
        {"id": "BUS-2207", "customer_id": "ORG-US-2207", "name": "A1A Car Wash", "alerts": 0, "result": "clean", "detail": "100% cash deposits below $10K"},
        {"id": "NPO-0417", "customer_id": "ORG-US-0417", "name": "Blue Sky Trust", "alerts": 0, "result": "clean"},
    ],
    "network": {
        "nodes": [
            {"id": "BUS-2207", "label": "A1A Car Wash", "x": 22, "y": 23},
            {"id": "NPO-0417", "label": "Blue Sky Trust", "x": 78, "y": 40},
            {"id": "PERS-8841", "label": "Walter personal", "x": 40, "y": 80},
        ],
        "edges": [
            {"source": "BUS-2207", "target": "NPO-0417", "amount": "$14,000/wk", "purpose": "community sponsorship"},
            {"source": "NPO-0417", "target": "PERS-8841", "amount": "$6,800/wk", "purpose": "treatment expenses"},
            {"source": "PERS-8841", "target": "BUS-2207", "amount": "$7,400/wk", "purpose": "prepaid detailing"},
        ],
    },
    "alert": {
        "alert_id": "ALT-TM-9931204", "score": 0.94, "typology_id": "TYP-042",
        "typology": "Related-party round-tripping through a cash-intensive business and non-profit conduit",
        "model_version": "tm_relationship_xgb v1", "feature_snapshot_id": "fs_88214",
        "peer_group": "NM car wash SMB · n=1,204",
        "attributions": [
            {"feature": "related_party_cycle_closure_3hop", "value": 0.31},
            {"feature": "threshold_proximity_ratio_90d", "value": 0.24},
            {"feature": "flow_amplitude_trend_14w", "value": 0.22},
            {"feature": "cycle_time_compression", "value": 0.11},
            {"feature": "declared_activity_variance", "value": 0.12},
        ],
    },
    "evidence": {"growth": "5.4×", "near_threshold": "96.2%", "cycles": 19, "cycle_days": "11d → 3d", "declared": "$4–6K/mo", "actual": "$66.6K/mo"},
}


def disposition(decision: str, rationale: str) -> dict:
    return {
        "monitoring_disposition_id": f"fixture-{uuid4()}", "alert_id": DETECTION["alert"]["alert_id"],
        "decision": decision, "rationale": rationale, "decided_by": "M. Schaefer",
        "decided_at": datetime.now(timezone.utc).isoformat(), "persisted": False,
        "note": "Fixture mode: preview only; no governed row was written.",
    }
