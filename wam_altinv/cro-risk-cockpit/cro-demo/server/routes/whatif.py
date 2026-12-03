"""What-If Analyzer — simulate trade impact on NAV, VaR, ES, DV01, CS01.

For FI books (positions carry dv01/cs01), the response includes the FRTB-aligned
sensitivity metrics. For equity books those fields are returned as null/0 and the
frontend hides those cards.

Reads live data from Delta via server.db; falls back to mock_store on exception.
"""
from typing import List, Optional
from fastapi import APIRouter
from pydantic import BaseModel

import server.db as _db
import server.mock_store as mock_store

router = APIRouter(prefix="/api/whatif", tags=["whatif"])

# Approximate VaR scaling per asset class (parametric one-day shock proxy)
ASSET_VAR_FACTORS = {
    "Equity":       0.012,
    "Fixed Income": 0.003,
    "FX":           0.007,
    "Commodity":    0.018,
    "Derivatives":  0.022,
}

# ES (97.5%) ≈ 1.25 × VaR 95 under the calibration we use across the app
ES_RATIO = 1.25


class PositionChange(BaseModel):
    ticker: str
    asset_class: str
    delta_market_value: float


class WhatIfRequest(BaseModel):
    fund_id: str = "GLOBAL_ALPHA"
    changes: List[PositionChange]


def _live_book(fund_id: str) -> tuple[list[dict], dict]:
    """Return (positions, fund_metrics_row) from Delta. Falls back to mock if needed."""
    try:
        positions = _db.sql(
            "SELECT ticker, asset_class, market_value, dv01, cs01 "
            "FROM positions WHERE fund_id = :f",
            {"f": fund_id},
        )
        fm_rows = _db.sql(
            "SELECT fund_id, fund_name, nav, daily_pnl, sharpe_ratio, "
            "       max_drawdown, var_95, active_risk "
            "FROM fund_metrics WHERE fund_id = :f",
            {"f": fund_id},
        )
        if positions and fm_rows:
            return positions, fm_rows[0]
    except Exception as e:
        print(f"[whatif] live read failed, falling back to mock: {e}")

    # Mock fallback
    mock_positions = mock_store.get_positions(fund_id=fund_id) or []
    summaries = mock_store.get_portfolio_summary(fund_id=fund_id) or [{}]
    fm = summaries[0]
    return (
        [{
            "ticker":       p.get("ticker"),
            "asset_class":  p.get("asset_class"),
            "market_value": p.get("market_value", 0.0),
            "dv01":         None,
            "cs01":         None,
        } for p in mock_positions],
        {
            "fund_id":  fund_id,
            "nav":      fm.get("total_nav", 0.0),
            "var_95":   fm.get("var_95_1d", 0.0),
        },
    )


def _per_dollar_sensitivity(positions: list[dict], ticker: str, asset_class: str,
                            field: str) -> float:
    """$ sensitivity per $1 of MV.
    Look first for an exact ticker match; otherwise fall back to the FI book average."""
    same = [p for p in positions
            if p.get("ticker") == ticker
            and p.get(field) is not None and p.get("market_value")]
    if same:
        p = same[0]
        return float(p[field]) / float(p["market_value"])
    fi = [p for p in positions
          if p.get("asset_class") == asset_class
          and p.get(field) is not None and p.get("market_value")]
    if not fi:
        return 0.0
    total_field = sum(float(p[field]) for p in fi)
    total_mv    = sum(abs(float(p["market_value"])) for p in fi)
    return total_field / total_mv if total_mv else 0.0


@router.post("/analyze")
def analyze_whatif(req: WhatIfRequest):
    fund_id = req.fund_id
    positions, summary = _live_book(fund_id)

    current_nav = float(summary.get("nav") or summary.get("total_nav") or 0.0)
    current_var = float(summary.get("var_95") or summary.get("var_95_1d") or 0.0)

    # ── Aggregate FI sensitivities from live positions ───────────────────────
    def _sum(field):
        return sum(float(p[field]) for p in positions
                   if p.get(field) is not None)
    current_dv01 = _sum("dv01")
    current_cs01 = _sum("cs01")
    has_fi_sensitivities = (current_dv01 != 0.0 or current_cs01 != 0.0)
    current_es = current_var * ES_RATIO

    # ── Apply changes: NAV, VaR, ES, DV01, CS01 deltas ───────────────────────
    delta_nav  = sum(c.delta_market_value for c in req.changes)
    delta_var  = 0.0
    delta_dv01 = 0.0
    delta_cs01 = 0.0
    for c in req.changes:
        ac = c.asset_class
        f = ASSET_VAR_FACTORS.get(ac, 0.01)
        sign = 1.0 if c.delta_market_value >= 0 else -1.0
        delta_var += abs(c.delta_market_value) * f * sign
        if has_fi_sensitivities:
            dv01_per_d = _per_dollar_sensitivity(positions, c.ticker, ac, "dv01")
            cs01_per_d = _per_dollar_sensitivity(positions, c.ticker, ac, "cs01")
            delta_dv01 += dv01_per_d * c.delta_market_value
            delta_cs01 += cs01_per_d * c.delta_market_value

    after_nav  = current_nav + delta_nav
    after_var  = current_var + delta_var
    after_es   = after_var * ES_RATIO
    after_dv01 = current_dv01 + delta_dv01
    after_cs01 = current_cs01 + delta_cs01

    before_var_pct = (current_var / current_nav * 100) if current_nav else 0.0
    after_var_pct  = (after_var / after_nav * 100)     if after_nav     else 0.0
    before_te      = (current_var / current_nav * 100 * 0.6) if current_nav else 0.0
    after_te       = (after_var / after_nav * 100 * 0.6)     if after_nav     else 0.0

    # ── Asset-class exposure shift ───────────────────────────────────────────
    before_exposure: dict[str, float] = {}
    for p in positions:
        ac = p["asset_class"]
        before_exposure[ac] = before_exposure.get(ac, 0.0) + float(p["market_value"])
    after_exposure = dict(before_exposure)
    for c in req.changes:
        after_exposure[c.asset_class] = after_exposure.get(c.asset_class, 0.0) + c.delta_market_value
    factor_impact = []
    for ac in sorted(set(before_exposure) | set(after_exposure)):
        bef = before_exposure.get(ac, 0.0)
        aft = after_exposure.get(ac, 0.0)
        factor_impact.append({
            "asset_class":     ac,
            "before_exposure": bef,
            "after_exposure":  aft,
            "delta":           aft - bef,
            "before_weight":   round(bef / current_nav * 100, 4) if current_nav else 0.0,
            "after_weight":    round(aft / after_nav * 100, 4)   if after_nav     else 0.0,
        })

    # ── Per-position trade impact ────────────────────────────────────────────
    position_impacts = []
    for c in req.changes:
        f = ASSET_VAR_FACTORS.get(c.asset_class, 0.01)
        sign = 1.0 if c.delta_market_value >= 0 else -1.0
        var_impact = abs(c.delta_market_value) * f * sign
        row = {
            "ticker":             c.ticker,
            "asset_class":        c.asset_class,
            "delta_market_value": c.delta_market_value,
            "var_impact":         var_impact,
        }
        if has_fi_sensitivities:
            row["dv01_impact"] = _per_dollar_sensitivity(positions, c.ticker, c.asset_class, "dv01") * c.delta_market_value
            row["cs01_impact"] = _per_dollar_sensitivity(positions, c.ticker, c.asset_class, "cs01") * c.delta_market_value
        position_impacts.append(row)

    return {
        "fund_id": fund_id,
        "is_fi_book": has_fi_sensitivities,
        "before": {
            "nav":            current_nav,
            "var_95_1d":      current_var,
            "var_95_pct":     round(before_var_pct, 4),
            "es_97_5":        current_es,
            "tracking_error": round(before_te, 4),
            "dv01":           current_dv01 if has_fi_sensitivities else None,
            "cs01":           current_cs01 if has_fi_sensitivities else None,
        },
        "after": {
            "nav":            after_nav,
            "var_95_1d":      after_var,
            "var_95_pct":     round(after_var_pct, 4),
            "es_97_5":        after_es,
            "tracking_error": round(after_te, 4),
            "dv01":           after_dv01 if has_fi_sensitivities else None,
            "cs01":           after_cs01 if has_fi_sensitivities else None,
        },
        "delta": {
            "nav_change":     delta_nav,
            "var_change":     delta_var,
            "es_change":      delta_var * ES_RATIO,
            "dv01_change":    delta_dv01 if has_fi_sensitivities else None,
            "cs01_change":    delta_cs01 if has_fi_sensitivities else None,
            "var_change_pct": round((delta_var / current_var * 100) if current_var else 0.0, 4),
            "te_change":      round(after_te - before_te, 4),
        },
        "factor_impact":   factor_impact,
        "position_impacts": position_impacts,
    }
