"""Routing version 1 seed rows (FR-3, FR-4): the 72 segment definitions, one fraud_rule per
segment plus the fallback, and rule_version 1 for each. Gate 1 never writes another version.
"""
import datetime as dt
import json

import pandas as pd

from src.common import ids, segments
from src.common.routing import NETWORK_RULES

SEED_BY = "seed:gate1"


def codes():
    return segments.all_segments() + [segments.FALLBACK_CODE]


def active_row(cfg, code):
    r = cfg["routing_v1"]
    assert r["deciding_source"] == NETWORK_RULES
    return {"segment_code": code, "deciding_source": r["deciding_source"], "decline_threshold": float(r["decline_threshold"]),
            "review_threshold": float(r["review_threshold"]), "static_rules": r["static_rules"]}


def tables(cfg):
    start = dt.datetime.fromisoformat(cfg["start_date"])
    activated = start - dt.timedelta(days=1)
    seg_rows, rule_rows, ver_rows = [], [], []
    for i, code in enumerate(codes()):
        fallback = code == segments.FALLBACK_CODE
        row = active_row(cfg, code)
        rule_id, ver_id = ids.RULE_BASE + i, ids.RULE_VERSION_BASE + i
        if not fallback:
            name, desc, criteria = segments.describe(code)
            hero_tier = code in segments.HERO_SEGMENTS
            seg_rows.append({
                "segment_id": ids.SEGMENT_BASE + i, "segment_code": code, "segment_name": name, "segment_description": desc,
                "criteria_definition": criteria, "criteria_version": segments.CRITERIA_VERSION, "assignment_method": "rule_based",
                "segment_type": "risk", "segment_tier": "premium" if hero_tier else "mass_market", "segment_status": "active",
                "is_default": False, "effective_start_date": activated.date()})
        rule_rows.append({
            "fraud_rule_id": rule_id, "rule_code": code,
            "rule_name": "Fallback routing" if fallback else f"Routing for segment {code}",
            "rule_type": "threshold", "action": "decline", "risk_score_threshold": row["decline_threshold"],
            "fraud_rule_status": "active", "version_number": "1", "effective_from": activated})
        ver_rows.append({
            "rule_version_id": ver_id, "fraud_rule_id": rule_id, "version_number": "1",
            "condition_logic": json.dumps(row, sort_keys=True), "risk_score_threshold": row["decline_threshold"],
            "threshold_unit": "points", "rule_version_status": "active", "is_fallback_rule": fallback,
            "rule_source": "internal", "activation_timestamp": activated, "approved_by": SEED_BY,
            "approved_timestamp": activated})
    return {"segment": pd.DataFrame(seg_rows), "fraud_rule": pd.DataFrame(rule_rows), "rule_version": pd.DataFrame(ver_rows)}


def rule_ids(cfg):
    """segment_code -> (fraud_rule_id, rule_version_id)."""
    return {code: (ids.RULE_BASE + i, ids.RULE_VERSION_BASE + i) for i, code in enumerate(codes())}


def online_rows(cfg):
    """routing.segment_routing_active rows for version 1 (72 segments plus the fallback)."""
    activated = dt.datetime.fromisoformat(cfg["start_date"]) - dt.timedelta(days=1)
    return [{**active_row(cfg, code), "fraud_rule_id": rid, "rule_version_id": vid, "version_number": "1", "updated_at": activated}
            for code, (rid, vid) in rule_ids(cfg).items()]
