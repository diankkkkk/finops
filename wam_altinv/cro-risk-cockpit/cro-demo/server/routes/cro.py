"""CRO Dashboard — consolidated cross-risk top-of-house view.
Includes the live Mosaic AI Agent endpoint for fresh recommendations."""
from fastapi import APIRouter
from pydantic import BaseModel
import server.db as _db
from server.agents.recommendation_agent import generate_recommendation

router = APIRouter()


class GenerateRecRequest(BaseModel):
    signal_id: str


def _try(fn, default):
    try:
        return fn()
    except Exception as e:
        print(f"[cro] live query failed: {e}")
        return default


@router.get("/api/cro/summary")
def get_cro_summary():
    """Top KPIs per risk category + active signal counts."""
    def _live():
        # Capital
        cap = _db.sql("SELECT cet1_ratio, total_capital_ratio, cet1_buffer_headroom FROM capital_stack ORDER BY calc_date DESC LIMIT 1")
        # Liquidity
        liq = _db.sql("SELECT lcr, nsfr, total_hqla FROM liquidity_daily ORDER BY calc_date DESC LIMIT 1")
        # IRRBB worst scenario
        eve = _db.sql(
            """SELECT s.scenario_name, e.delta_eve_usd, e.delta_eve_pct_cet1, e.breach_15pct
               FROM irrbb_eve_sensitivity e
               JOIN irrbb_scenarios s ON s.scenario_id = e.scenario_id
               ORDER BY e.delta_eve_usd ASC LIMIT 1"""
        )
        # CCAR trough (Severely Adverse)
        ccar = _db.sql(
            """SELECT MIN(cet1_ratio) AS trough_pct
               FROM ccar_projections WHERE scenario_id = 'SEVERELY_ADVERSE'"""
        )
        # Market — diversified VaR estimate (sum of fund VaR)
        mkt = _db.sql(
            """SELECT ROUND(SUM(var_95), 0) AS sum_var,
                      (SELECT MAX(var_95) FROM fund_metrics) AS max_fund_var
               FROM fund_metrics"""
        )
        # Op
        op = _db.sql(
            """SELECT SUM(sma_capital_usd) AS total_sma,
                      (SELECT SUM(net_loss_usd) FROM op_loss_events
                       WHERE event_date >= date_sub(current_date(), 365)) AS losses_ttm,
                      (SELECT COUNT(*) FROM key_risk_indicators
                       WHERE current_value >= threshold_red AND threshold_red > threshold_amber) AS red_kris
               FROM op_risk_capital
               WHERE calc_date = (SELECT MAX(calc_date) FROM op_risk_capital)"""
        )
        # Active signals by category
        signals_by_cat = _db.sql(
            """SELECT risk_category,
                      COUNT(*) AS total,
                      SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) AS critical,
                      SUM(CASE WHEN severity = 'warning' THEN 1 ELSE 0 END) AS warning,
                      SUM(CASE WHEN severity = 'info' THEN 1 ELSE 0 END) AS info,
                      SUM(calculated_impact_usd) AS net_impact_usd
               FROM risk_signals
               WHERE acknowledged = false
               GROUP BY risk_category ORDER BY risk_category"""
        )
        return {
            "capital":   cap[0] if cap else {},
            "liquidity": liq[0] if liq else {},
            "irrbb":     eve[0] if eve else {},
            "ccar":      ccar[0] if ccar else {},
            "market":    mkt[0] if mkt else {},
            "op":        op[0] if op else {},
            "signals_by_category": signals_by_cat,
        }
    return _try(_live, {})


@router.get("/api/cro/signals")
def get_cross_risk_signals():
    """All active signals across risk categories — for the unified feed."""
    def _live():
        rows = _db.sql(
            """SELECT signal_id, risk_category, signal_type, severity, headline,
                      source_event, calculated_impact_usd, impact_direction,
                      affected_count, valid_at, entity, fund_id
               FROM risk_signals WHERE acknowledged = false
               ORDER BY CASE severity WHEN 'critical' THEN 0 WHEN 'warning' THEN 1 ELSE 2 END,
                        ABS(calculated_impact_usd) DESC"""
        )
        return {"signals": rows}
    return _try(_live, {"signals": []})


@router.get("/api/cro/recommendations")
def get_recommendations(signal_id: str = ""):
    """Recommendations — either for a specific signal_id or all unactioned."""
    def _live():
        if signal_id:
            rows = _db.sql(
                """SELECT * FROM risk_signal_recommendations WHERE signal_id = :sid
                   ORDER BY confidence_score DESC""",
                {"sid": signal_id}
            )
        else:
            rows = _db.sql(
                """SELECT * FROM risk_signal_recommendations
                   WHERE executed = false ORDER BY confidence_score DESC LIMIT 50"""
            )
        return {"recommendations": rows}
    return _try(_live, {"recommendations": []})


@router.post("/api/cro/generate-recommendation")
def post_generate_recommendation(req: GenerateRecRequest):
    """Live Mosaic AI agent invocation — generates a FRESH recommendation
    for the given signal using tool-calling against the Lakehouse.

    Pre-computed recommendations from `risk_signal_recommendations` are
    static seed. This endpoint calls the Llama 3.3 70B agent with 4 tools
    (signal lookup, position lineage, capital headroom, historical analogs)
    and returns the synthesized recommendation + every tool call made.

    Every invocation is captured by mlflow.trace decorators on the agent
    and its tools, visible in the MLflow Experiments UI for SR 11-7 audit.
    """
    result = generate_recommendation(req.signal_id)
    return result
