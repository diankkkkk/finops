"""SCENE 2 -- IR Analyst Workstation: the anomaly queue.

PII masked at queue level (the PRD's requirement). The mask is applied here in the
serving layer AND should be enforced by UC column masks -- defence in depth.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter, Query

REPO = next((p for p in Path(__file__).resolve().parents
             if (p / "config" / "demo_config.py").exists()),
            Path(__file__).resolve().parents[3])
sys.path.insert(0, str(REPO))
from server.config import SCHEMA, PERIOD, HERO_FUND        # noqa: E402
from server.sql_client import query                        # noqa: E402

router = APIRouter(tags=["scene2"])


def _mask(name: str) -> str:
    """Queue-level PII masking: keep enough to work the queue, not to identify."""
    if not name:
        return name
    parts = name.split()
    return (parts[0] + " " + "•" * max(len(" ".join(parts[1:])), 3)) if len(parts) > 1 else name


@router.get("/kpis")
def kpis():
    """The KPI row -- matches the sibling app's four-card pattern."""
    r = query(f"""
        SELECT
          (SELECT COUNT(*) FROM {SCHEMA}.lp_commitments)                                   AS lp_accounts,
          (SELECT COUNT(*) FROM {SCHEMA}.vw_lp_fee_reconciliation
             WHERE queue_status <> 'clean' AND period = '{PERIOD}')                         AS open_exceptions,
          (SELECT ROUND(SUM(fee_variance_usd), 2) FROM {SCHEMA}.lp_capital_accounts
             WHERE period = '{PERIOD}')                                                     AS fee_at_risk_usd,
          (SELECT COUNT(*) FROM {SCHEMA}.report_artifacts
             WHERE period = '{PERIOD}' AND status = 'final')                                AS reports_final
    """)
    return r[0] if r else {}


@router.get("/queue")
def queue(mask_pii: bool = Query(True)):
    """The analyst alert queue, exceptions first."""
    rows = query(f"""
        SELECT account_id, investor_name, investor_type, fund_name,
               ROUND(charged_rate_pct, 4) charged_rate_pct,
               ROUND(entitled_rate_pct, 4) entitled_rate_pct,
               ROUND(fee_variance_usd, 2) fee_variance_usd,
               terms_ambiguous, review_required, queue_status, source_clause
        FROM {SCHEMA}.vw_lp_fee_reconciliation
        WHERE period = '{PERIOD}'
        ORDER BY CASE queue_status WHEN 'exception_fee_variance' THEN 0
                                   WHEN 'escalate_ambiguous_terms' THEN 1 ELSE 2 END,
                 ABS(COALESCE(fee_variance_usd, 0)) DESC
    """)
    if mask_pii:
        for r in rows:
            r["investor_name_masked"] = _mask(r.get("investor_name", ""))
            r["investor_name"] = r["investor_name_masked"]
    return {"period": PERIOD, "rows": rows}


@router.get("/findings")
def findings():
    """Model findings with explainability -- 'show me your model' in one call."""
    sys.path.insert(0, str(REPO))
    from agents.monitor import scan, model_card
    f = scan()
    return {
        "model": model_card(),
        "findings": [{
            "account_id": x.account_id, "investor_name": x.investor_name,
            "fund_id": x.fund_id, "signal": x.signal, "severity": x.severity,
            "metric_value": x.metric_value, "threshold": x.threshold,
            "breach_magnitude": x.breach_magnitude, "explanation": x.explanation,
            "model_name": x.model_name, "model_version": x.model_version,
        } for x in f],
    }


@router.get("/account/{account_id}")
def account(account_id: str):
    """Drill-down: the full ILPA s3 capital account + s9 metrics."""
    rows = query(f"""SELECT * FROM {SCHEMA}.vw_lp_capital_account
                     WHERE account_id = '{account_id}' AND period = '{PERIOD}'""")
    perf = query(f"""SELECT basis, allocation, contributed_usd, distributed_usd, nav_usd,
                            net_irr_pct, dpi, rvpi, tvpi
                     FROM {SCHEMA}.vw_lp_performance
                     WHERE account_id = '{account_id}' AND allocation = 'LP'
                     ORDER BY CASE basis WHEN 'QTD' THEN 0 WHEN 'YTD' THEN 1 ELSE 2 END""")
    return {"account": rows[0] if rows else {}, "performance": perf}
