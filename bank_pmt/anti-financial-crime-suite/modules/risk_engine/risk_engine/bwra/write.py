"""BWRA write helpers — append a computed assessment row, and supersede+insert a publication.

VARIANT columns (the exposure breakdowns + classification_distribution) are written by serializing the
Python dicts to JSON and wrapping in ``parse_json(...)`` in the INSERT — the same shape MLflow/other
writers use for VARIANT. Decimals are passed as string literals so no float rounding creeps in.
"""
from __future__ import annotations

from agent_framework.schema import fq

import json
import uuid
from decimal import Decimal


def _sql_str(v) -> str:
    """A SQL string literal (single-quote-escaped), or NULL."""
    if v is None:
        return "NULL"
    return "'" + str(v).replace("'", "''") + "'"


def _sql_num(v) -> str:
    return "NULL" if v is None else str(v)


def _variant(d) -> str:
    """A parse_json(...) VARIANT literal from a Python dict."""
    if d is None:
        return "NULL"
    return "parse_json('" + json.dumps(d).replace("'", "''") + "')"


def write_assessment(
    spark, catalog: str, agg: dict, *,
    scope: str, scope_entity_id: str, input_as_of: str,
    trigger_type: str, computed_by: str, rescore_reason: str | None = None,
) -> str:
    """Append one governance.bwra_assessments row from the aggregate dict. Returns bwra_assessment_id.
    Idempotent on the dedup key (scope, scope_entity_id, computed_at) only within a run — a re-run at a
    new timestamp is a new row by design (append-only)."""
    aid = str(uuid.uuid4())
    cols_vals = {
        "bwra_assessment_id": _sql_str(aid),
        "scope": _sql_str(scope),
        "scope_entity_id": _sql_str(scope_entity_id),
        "overall_inherent_risk_score": _sql_num(agg["overall_inherent_risk_score"]),
        "overall_controls_quality": _sql_num(agg["overall_controls_quality"]),
        "overall_residual": _sql_num(agg["overall_residual"]),
        "overall_classification": _sql_str(agg["overall_classification"]),
        "classification_distribution": _variant(agg["classification_distribution"]),
        "customers_assessed": _sql_num(agg["customers_assessed"]),
        "current_customers_without_score": _sql_num(agg["current_customers_without_score"]),
        "score_completeness": _sql_num(agg["score_completeness"]),
        "channel_decomposable": "true" if agg["channel_decomposable"] else "false",
        "methodology_homogeneous": "true" if agg["methodology_homogeneous"] else "false",
        "exposure_by_customer": _variant(agg["exposure_by_customer"]),
        "exposure_by_geography": _variant(agg["exposure_by_geography"]),
        "exposure_by_product": _variant(agg["exposure_by_product"]),
        "exposure_by_channel": _variant(agg["exposure_by_channel"]),
        "exposure_by_sanctions_and_proliferation_financing": "NULL",  # no book-derivable signal in v1
        "input_as_of": f"to_timestamp('{input_as_of}')",
        "risk_factors_version": _sql_str(agg["risk_factors_version"]),
        "risk_category_weights_version": _sql_str(agg["risk_category_weights_version"]),
        "controls_quality_version": _sql_str(agg["controls_quality_version"]),
        "trigger_type": _sql_str(trigger_type),
        "computed_by": _sql_str(computed_by),
        "rescore_reason": _sql_str(rescore_reason),
        "computed_at": "current_timestamp()",
    }
    cols = ", ".join(cols_vals)
    vals = ", ".join(cols_vals.values())
    spark.sql(f"INSERT INTO {fq(catalog, 'governance', 'bwra_assessments')} ({cols}) VALUES ({vals})")
    return aid


def write_draft(
    spark, catalog: str, *,
    bwra_assessment_id: str, scope: str, scope_entity_id: str,
    narrative: str, flagged_gaps: dict | None, model_endpoint: str, drafted_by: str,
) -> str:
    """Append one audit.bwra_narrative_drafts row — the agent's draft, BEFORE any human ratifies it
    (rule-7 machine half). Returns draft_id. Append-only: every draft run is a new row."""
    did = str(uuid.uuid4())
    cols_vals = {
        "draft_id": _sql_str(did),
        "bwra_assessment_id": _sql_str(bwra_assessment_id),
        "scope": _sql_str(scope),
        "scope_entity_id": _sql_str(scope_entity_id),
        "narrative": _sql_str(narrative),
        "flagged_gaps": _variant(flagged_gaps),
        "model_endpoint": _sql_str(model_endpoint),
        "drafted_by": _sql_str(drafted_by),
        "drafted_at": "current_timestamp()",
    }
    cols = ", ".join(cols_vals)
    vals = ", ".join(cols_vals.values())
    spark.sql(f"INSERT INTO {fq(catalog, 'audit', 'bwra_narrative_drafts')} ({cols}) VALUES ({vals})")
    return did


# NOTE: BWRA publication (ratifying a snapshot into governance.bwra_publications) lives in publish.py —
# the rule-7 HUMAN half (MLRO sign-off, approved-only). The agent DRAFT it ratifies is written here
# (write_draft → audit.bwra_narrative_drafts) by the ai_query draft job; publish.py never drafts and
# write.py never publishes.
