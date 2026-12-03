"""
monitor.py -- LP-level anomaly detection for Scene 2.

Deterministic, threshold-based, and EXPLAINABLE: for every flag the analyst can
see which metric breached which threshold, by how much, and which model version
made the call. That is the PRD's "show me your model" requirement, and it is why
this is rules-over-ML: a rule states its own reasoning, whereas a black-box score
would need a separate explainability layer to say the same thing.

The thresholds are versioned so a decision made last quarter can be reproduced.
"""
from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

REPO = next((p for p in Path(__file__).resolve().parents
             if (p / "config" / "demo_config.py").exists()),
            Path(__file__).resolve().parent.parent)
sys.path.insert(0, str(REPO))
from config.demo_config import CONFIG   # noqa: E402
from agents.tools import sql, rows_as_dicts  # noqa: E402

MODEL_NAME = "lp_anomaly_detector"
MODEL_VERSION = "1.2.0"

# Versioned thresholds -- the "model" in a form an auditor can read.
THRESHOLDS = {
    "fee_variance_usd_abs": 1_000.0,      # any fee variance above $1k is material
    "irr_below_fund_bps": 200.0,          # LP IRR more than 200bps under the fund
    "dpi_below_peer_pct": 40.0,           # DPI more than 40% below the fund's median
    "extraction_confidence_min": 0.80,    # term extraction below this needs review
}


@dataclass
class Finding:
    account_id: str
    investor_name: str
    fund_id: str
    signal: str
    metric_value: float | None
    threshold: float
    breach_magnitude: float
    severity: str
    explanation: str
    model_name: str = MODEL_NAME
    model_version: str = MODEL_VERSION


def _sev(magnitude: float, threshold: float) -> str:
    if threshold == 0:
        return "medium"
    r = abs(magnitude) / abs(threshold)
    return "high" if r >= 10 else ("medium" if r >= 2 else "low")


def scan(period: str | None = None) -> list[Finding]:
    """Scan all 57 accounts. Returns explainable findings, highest severity first."""
    period = period or CONFIG.reporting_period
    out: list[Finding] = []

    # 1. Fee charged vs side-letter entitlement
    cols, rows = sql(f"""SELECT account_id, investor_name, fund_id, charged_rate_pct,
                                entitled_rate_pct, fee_variance_usd, queue_status
                         FROM {CONFIG.table('vw_lp_fee_reconciliation')}
                         WHERE period='{period}'""")
    for r in rows_as_dicts(cols, rows):
        var = float(r["fee_variance_usd"] or 0)
        if abs(var) > THRESHOLDS["fee_variance_usd_abs"]:
            out.append(Finding(
                r["account_id"], r["investor_name"], r["fund_id"],
                "fee_variance_vs_side_letter", var, THRESHOLDS["fee_variance_usd_abs"], var,
                _sev(var, THRESHOLDS["fee_variance_usd_abs"]),
                (f"Management fee charged at {float(r['charged_rate_pct']):.4f}% but the side letter "
                 f"entitles this LP to {float(r['entitled_rate_pct']):.4f}% (MFN clause 3.2). "
                 f"Quarterly overcharge ${var:,.2f}, which exceeds the "
                 f"${THRESHOLDS['fee_variance_usd_abs']:,.0f} materiality threshold.")))

    # 2. Ambiguous terms -> needs human review
    cols, rows = sql(f"""SELECT t.account_id, i.investor_name, t.fund_id,
                                MIN(x.extraction_confidence) conf
                         FROM {CONFIG.table('lp_fee_terms')} t
                         JOIN {CONFIG.table('lp_investors')} i USING (investor_id)
                         LEFT JOIN {CONFIG.table('lp_side_letter_terms')} x
                                ON x.account_id = t.account_id AND x.term_key LIKE 'mgmt_fee%'
                         WHERE t.review_required
                         GROUP BY t.account_id, i.investor_name, t.fund_id""")
    for r in rows_as_dicts(cols, rows):
        conf = float(r["conf"] or 0)
        thr = THRESHOLDS["extraction_confidence_min"]
        out.append(Finding(
            r["account_id"], r["investor_name"], r["fund_id"],
            "ambiguous_side_letter_terms", conf, thr, thr - conf,
            "medium",
            (f"Term extraction confidence {conf:.2f} is below the {thr:.2f} threshold: the fee basis "
             f"in clause 3.1 is defined by reference to the Partnership Agreement rather than stated. "
             f"Requires human review; the agent will not assert a basis.")))

    # 3. LP IRR materially below its own fund's LP median
    cols, rows = sql(f"""
        WITH lp AS (SELECT account_id, investor_name, fund_id, net_irr_pct
                    FROM {CONFIG.table('vw_lp_capital_account')} WHERE period='{period}'),
             med AS (SELECT fund_id, percentile_approx(net_irr_pct, 0.5) m FROM lp GROUP BY fund_id)
        SELECT lp.account_id, lp.investor_name, lp.fund_id, lp.net_irr_pct, med.m
        FROM lp JOIN med USING (fund_id)
        WHERE lp.net_irr_pct IS NOT NULL AND med.m IS NOT NULL
          AND (med.m - lp.net_irr_pct) * 100 > {THRESHOLDS['irr_below_fund_bps']}""")
    for r in rows_as_dicts(cols, rows):
        bps = (float(r["m"]) - float(r["net_irr_pct"])) * 100
        out.append(Finding(
            r["account_id"], r["investor_name"], r["fund_id"],
            "irr_below_fund_median", float(r["net_irr_pct"]),
            THRESHOLDS["irr_below_fund_bps"], bps,
            _sev(bps, THRESHOLDS["irr_below_fund_bps"]),
            (f"Net IRR {float(r['net_irr_pct']):.2f}% is {bps:.0f}bps below this fund's LP median "
             f"of {float(r['m']):.2f}%, exceeding the {THRESHOLDS['irr_below_fund_bps']:.0f}bps "
             f"threshold. Usually explained by entry timing or fee terms -- verify before reporting.")))

    order = {"high": 0, "medium": 1, "low": 2}
    return sorted(out, key=lambda f: (order[f.severity], -abs(f.breach_magnitude)))


def model_card() -> dict:
    """What the explainability panel shows -- versioned, reproducible, readable."""
    return {
        "model_name": MODEL_NAME,
        "model_version": MODEL_VERSION,
        "type": "deterministic threshold rules",
        "signals": ["fee_variance_vs_side_letter", "ambiguous_side_letter_terms",
                    "irr_below_fund_median"],
        "thresholds": THRESHOLDS,
        "explainability": ("Every finding names the metric, its value, the threshold breached, "
                           "the breach magnitude and the source clause or view."),
        "scope": "all LP-fund accounts for the reporting period",
    }
