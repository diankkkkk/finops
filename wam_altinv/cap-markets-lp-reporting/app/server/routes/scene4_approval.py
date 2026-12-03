"""SCENE 4 -- Four-eyes approval + straight-through distribution.

Four eyes means TWO PEOPLE: the approvals table carries one row per approver ROLE
(mirroring the sibling app's nav_pack_approvals), and both must approve before the
artifact is final. A single-login approval demonstrates nothing to an auditor.
"""
from __future__ import annotations

import sys
from pathlib import Path

from fastapi import APIRouter

REPO = next((p for p in Path(__file__).resolve().parents
             if (p / "config" / "demo_config.py").exists()),
            Path(__file__).resolve().parents[3])
sys.path.insert(0, str(REPO))
from server.config import SCHEMA, PERIOD, HERO_ACCOUNT, COMPARE_ACCOUNT  # noqa: E402
from server.sql_client import query                                       # noqa: E402

router = APIRouter(tags=["scene4"])


@router.get("/artifacts")
def artifacts():
    return {"rows": query(f"""
        SELECT a.artifact_id, a.account_id, i.investor_name, a.fund_id, a.period,
               a.version, a.status, a.generated_at, a.restatement_reason,
               a.template, a.page_count
        FROM {SCHEMA}.report_artifacts a
        JOIN {SCHEMA}.lp_investors i USING (investor_id)
        WHERE a.period = '{PERIOD}'
        ORDER BY a.account_id, a.version""")}


@router.get("/provenance/{artifact_id}")
def provenance(artifact_id: str):
    """What the CFO sees before approving: every source, inference and decision."""
    events = query(f"""SELECT actor, action, object_ref, occurred_at, model_version
                       FROM {SCHEMA}.audit_chain_of_custody
                       WHERE artifact_id = '{artifact_id}' ORDER BY occurred_at""")
    approvals = query(f"""SELECT approver_role, approver_name, status, decision_at, comment
                          FROM {SCHEMA}.report_approvals
                          WHERE artifact_id = '{artifact_id}' ORDER BY decision_at""")
    delivery = query(f"""SELECT channel, delivered_at, status, recipient
                         FROM {SCHEMA}.distribution_log
                         WHERE artifact_id = '{artifact_id}'""")
    roles = {a["approver_role"] for a in approvals if a.get("status") == "approved"}
    return {
        "artifact_id": artifact_id,
        "events": events,
        "approvals": approvals,
        "delivery": delivery,
        "four_eyes_satisfied": len(roles) >= 2,
        "approver_roles": sorted(roles),
    }


@router.get("/restatement/{account_id}")
def restatement(account_id: str):
    """PRD Problem 3: 'has it been restated since first reported?' -- with the diff."""
    versions = query(f"""SELECT artifact_id, version, status, generated_at, restatement_reason
                         FROM {SCHEMA}.report_artifacts
                         WHERE account_id = '{account_id}' AND period = '{PERIOD}'
                         ORDER BY version""")
    diff = None
    if len(versions) > 1:
        fees = query(f"""SELECT ROUND(mgmt_fee_usd, 2) charged,
                                ROUND(mgmt_fee_entitled_usd, 2) entitled,
                                ROUND(fee_variance_usd, 2) variance
                         FROM {SCHEMA}.lp_capital_accounts
                         WHERE account_id = '{account_id}' AND period = '{PERIOD}'""")
        if fees:
            f = fees[0]
            diff = {
                "field": "management_fee_usd",
                "v1_value": f["charged"],
                "v2_value": f["entitled"],
                "delta": -abs(float(f["variance"] or 0)),
                "driver": "MFN matched rate applied per side letter clause 3.2",
            }
    return {"account_id": account_id, "versions": versions, "restated": len(versions) > 1,
            "diff": diff}


@router.get("/compare")
def compare():
    """TWO LPs SIDE BY SIDE, same fund, same period, visibly different reports.
    Converts 'bespoke does not scale' from a claim into a demonstration."""
    out = []
    for acct in (HERO_ACCOUNT, COMPARE_ACCOUNT):
        a = query(f"""SELECT account_id, investor_name, investor_type, domicile,
                             ROUND(commitment_usd, 2) commitment_usd,
                             ROUND(ending_nav_usd, 2) ending_nav_usd,
                             net_irr_pct, dpi, tvpi, ROUND(fee_variance_usd, 2) fee_variance_usd
                      FROM {SCHEMA}.vw_lp_capital_account
                      WHERE account_id = '{acct}' AND period = '{PERIOD}'""")
        t = query(f"""SELECT template, frequency, delivery_channel, mgmt_fee_basis,
                             ROUND(mgmt_fee_rate_pct, 4) mgmt_fee_rate_pct, mfn_clause,
                             ROUND(catch_up_pct, 1) catch_up_pct, co_invest_rights,
                             regulatory_obligations
                      FROM {SCHEMA}.vw_lp_requirements_matrix WHERE account_id = '{acct}'""")
        out.append({"account": a[0] if a else {}, "requirements": t[0] if t else {}})
    return {"period": PERIOD, "lps": out}
