"""Capital adequacy routes — CET1/AT1/T2, RWA, buffers, leverage ratio.

Bank-level (BANK_TREASURY entity). Basel III standardized approach for RWA.
"""
from fastapi import APIRouter, Query
import server.db as _db

router = APIRouter()


def _try(fn, default):
    try:
        return fn()
    except Exception as e:
        print(f"[capital] live query failed: {e}")
        return default


@router.get("/api/capital/snapshot")
def get_snapshot(days: int = Query(90)):
    def _live():
        latest = _db.sql(
            """SELECT * FROM capital_stack WHERE entity = 'BANK_TREASURY'
               ORDER BY calc_date DESC LIMIT 1"""
        )
        history = _db.sql(
            f"""SELECT calc_date, cet1_ratio, tier1_ratio, total_capital_ratio,
                       leverage_ratio, cet1_buffer_headroom, total_rwa_usd, cet1_usd
                FROM capital_stack WHERE entity = 'BANK_TREASURY'
                ORDER BY calc_date DESC LIMIT {int(days)}"""
        )
        return {"latest": latest[0] if latest else {}, "history": list(reversed(history))}
    return _try(_live, {"latest": {}, "history": []})


@router.get("/api/capital/rwa")
def get_rwa():
    def _live():
        rows = _db.sql(
            """SELECT business_line, credit_rwa_usd, market_rwa_usd, op_rwa_usd,
                      cva_rwa_usd, settlement_rwa_usd, total_rwa_usd, approach
               FROM rwa_components WHERE entity = 'BANK_TREASURY'
               ORDER BY total_rwa_usd DESC"""
        )
        return {"by_business_line": rows}
    return _try(_live, {"by_business_line": []})


@router.get("/api/capital/stress")
def get_stress_impact():
    def _live():
        rows = _db.sql(
            """SELECT scenario_id, rwa_increase_pct, cet1_decline_usd, cet1_decline_pct,
                      post_stress_cet1_ratio, headroom_change_pct, flagged_for_capital_action
               FROM stress_capital_impact WHERE entity = 'BANK_TREASURY'
                 AND calc_date = (SELECT MAX(calc_date) FROM stress_capital_impact)
               ORDER BY post_stress_cet1_ratio"""
        )
        return {"impacts": rows}
    return _try(_live, {"impacts": []})
