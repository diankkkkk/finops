from fastapi import APIRouter, Query
import server.db as _db
from server import mock_store

router = APIRouter()


def _try(live_fn, fallback_fn, *args):
    if _db.IS_MOCK:
        return fallback_fn(*args)
    try:
        return live_fn()
    except Exception as e:
        print(f"[risk] DB error, fallback: {e}")
        return fallback_fn(*args)


@router.get("/api/risk/var")
def get_var(fund_id: str = Query(...)):
    def _live():
        fund = _db.sql(
            "SELECT var_95, nav FROM fund_metrics WHERE fund_id = :f", {"f": fund_id}
        )
        breakdown = _db.sql(
            """SELECT asset_class, SUM(var_contribution) AS var_contribution,
                      SUM(market_value) AS total_exposure
               FROM positions WHERE fund_id = :f
               GROUP BY asset_class ORDER BY var_contribution DESC""",
            {"f": fund_id}
        )
        f = fund[0] if fund else {}
        nav = float(f.get("nav") or 0)
        v95 = float(f.get("var_95") or 0)
        return {
            "fund_id":   fund_id,
            "var_95_1d": v95,
            "var_99_1d": v95 * 1.6,
            "total_nav": nav,
            "breakdown": [{**r, "var_contribution": float(r.get("var_contribution") or 0),
                           "total_exposure": float(r.get("total_exposure") or 0)} for r in breakdown],
        }
    return _try(_live, mock_store.get_var, fund_id)


@router.get("/api/risk/var-history")
def get_var_history(fund_id: str = Query(...), days: int = Query(90)):
    def _live():
        rows = _db.sql(
            """SELECT calc_date, var_95, var_99, cvar_95, portfolio_value
               FROM var_history WHERE fund_id = :f
               ORDER BY calc_date DESC LIMIT :days""",
            {"f": fund_id, "days": str(days)}
        )
        return [
            {
                "calc_date":       str(r["calc_date"]),
                "var_95_1d":       float(r["var_95"] or 0),
                "var_99_1d":       float(r["var_99"] or 0),
                "cvar_95":         float(r["cvar_95"] or 0),
                "portfolio_value": float(r["portfolio_value"] or 0),
            }
            for r in reversed(rows)
        ]
    return _try(_live, mock_store.get_var_history, fund_id, days)


@router.get("/api/risk/limits")
def get_risk_limits(fund_id: str = Query(...)):
    def _live():
        rows = _db.sql(
            "SELECT * FROM risk_limits WHERE fund_id = :f ORDER BY utilization_pct DESC",
            {"f": fund_id}
        )
        return [{**r,
                 "limit_value":     float(r.get("limit_value") or 0),
                 "current_value":   float(r.get("current_value") or 0),
                 "utilization_pct": float(r.get("utilization_pct") or 0)} for r in rows]
    return _try(_live, mock_store.get_risk_limits, fund_id)
