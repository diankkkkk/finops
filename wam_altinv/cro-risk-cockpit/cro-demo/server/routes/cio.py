"""IC / CIO dashboard — cross-fund executive view.

Reads live data from Delta (fund_metrics, risk_limits, risk_signals,
risk_limit_breaches, positions). Falls back to mock_store per-request on SQL
failure so the page stays up if the warehouse is cold.

Endpoints:
  GET /api/cio/summary           — top KPIs (AUM, gross + diversified VaR, alerts)
  GET /api/cio/fund-comparison   — one row per fund (the scorecard table)
  GET /api/cio/concentration     — top issuers aggregated across all funds
  GET /api/cio/signals-rollup    — cross-fund signal counts + net impact
"""
from datetime import datetime, timezone
from fastapi import APIRouter

import server.db as _db
import server.mock_store as mock_store

router = APIRouter(prefix="/api/cio", tags=["cio"])

# Diversification benefit assumed for the aggregate-VaR calc when we don't
# have a full inter-fund correlation matrix. Real bank books typically see
# 25–35% diversification benefit; we use 28% as a defensible mid-point.
_DIVERSIFICATION_BENEFIT = 0.28


def _live_or_mock(live_fn, mock_fn, *args, **kwargs):
    """Run live_fn; on any exception, fall back to mock_fn."""
    if _db.IS_MOCK:
        return mock_fn(*args, **kwargs)
    try:
        return live_fn()
    except Exception as e:
        print(f"[cio] DB error, falling back to mock: {e}")
        return mock_fn(*args, **kwargs)


@router.get("/summary")
def get_cio_summary():
    """Top KPIs for the IC dashboard."""

    def _live():
        # Sum NAV + standalone VaR across all funds in fund_metrics
        rows = _db.sql(
            "SELECT COUNT(*) AS n_funds, "
            "       ROUND(SUM(nav), 0)    AS total_aum, "
            "       ROUND(SUM(var_95), 0) AS gross_var_95 "
            "FROM fund_metrics"
        )
        agg = rows[0] if rows else {}
        n_funds      = int(agg.get("n_funds") or 0)
        total_aum    = float(agg.get("total_aum") or 0)
        gross_var_95 = float(agg.get("gross_var_95") or 0)
        diversified  = round(gross_var_95 * (1 - _DIVERSIFICATION_BENEFIT), 0)

        # Active alert count from risk_limit_breaches (not yet acknowledged)
        try:
            br = _db.sql(
                "SELECT COUNT(*) AS n FROM risk_limit_breaches "
                "WHERE COALESCE(acknowledged, FALSE) = FALSE"
            )
            total_alerts = int(br[0].get("n") or 0)
        except Exception:
            total_alerts = 0

        return {
            "total_aum":            total_aum,
            "gross_var_95":         gross_var_95,
            "diversified_var_95":   diversified,
            "diversification_benefit_pct": round(_DIVERSIFICATION_BENEFIT * 100, 1),
            "aggregate_var_95":     diversified,  # legacy field — points to diversified now
            "total_active_alerts":  total_alerts,
            "funds_count":          n_funds,
            "as_of":                datetime.now(timezone.utc).isoformat(),
        }

    def _mock():
        funds = mock_store.get_funds() or []
        total_aum = 0.0
        gross_var = 0.0
        total_alerts = 0
        for f in funds:
            s_list = mock_store.get_portfolio_summary(fund_id=f["fund_id"]) or []
            s = s_list[0] if s_list else {}
            total_aum += s.get("total_nav", 0.0)
            gross_var += s.get("var_95_1d", 0.0)
            a = mock_store.get_alerts_summary(f["fund_id"])
            total_alerts += a.get("active", a.get("total", 0))
        return {
            "total_aum":          total_aum,
            "gross_var_95":       gross_var,
            "diversified_var_95": gross_var * (1 - _DIVERSIFICATION_BENEFIT),
            "diversification_benefit_pct": round(_DIVERSIFICATION_BENEFIT * 100, 1),
            "aggregate_var_95":   gross_var * (1 - _DIVERSIFICATION_BENEFIT),
            "total_active_alerts": total_alerts,
            "funds_count":        len(funds),
            "as_of":              datetime.now(timezone.utc).isoformat(),
        }

    return _live_or_mock(_live, _mock)


@router.get("/fund-comparison")
def get_fund_comparison():
    """One row per fund — scorecard table."""

    def _live():
        # Per-fund metrics from fund_metrics + peak limit utilization +
        # active alert count + breach count
        rows = _db.sql(
            """
            WITH base AS (
              SELECT fund_id, fund_name, nav, daily_pnl, daily_return,
                     ytd_return, sharpe_ratio, max_drawdown,
                     var_95, active_risk
              FROM fund_metrics
            ),
            limits_agg AS (
              SELECT fund_id,
                     ROUND(MAX(utilization_pct) * 100, 2) AS peak_util_pct,
                     ROUND(AVG(utilization_pct) * 100, 2) AS avg_util_pct,
                     SUM(CASE WHEN status = 'Breach'  THEN 1 ELSE 0 END) AS n_breach,
                     SUM(CASE WHEN status = 'Warning' THEN 1 ELSE 0 END) AS n_warning
              FROM risk_limits GROUP BY fund_id
            ),
            breach_agg AS (
              SELECT fund_id,
                     SUM(CASE WHEN COALESCE(acknowledged, FALSE) = FALSE THEN 1 ELSE 0 END) AS n_active_breaches
              FROM risk_limit_breaches GROUP BY fund_id
            ),
            signals_agg AS (
              SELECT fund_id,
                     COUNT(*) AS n_signals,
                     SUM(CASE WHEN severity = 'critical' THEN 1 ELSE 0 END) AS n_signal_critical
              FROM risk_signals GROUP BY fund_id
            )
            SELECT b.fund_id, b.fund_name, b.nav,
                   b.daily_pnl, b.daily_return, b.ytd_return,
                   b.sharpe_ratio, b.max_drawdown,
                   b.var_95,
                   COALESCE(la.peak_util_pct, 0) AS peak_util_pct,
                   COALESCE(la.avg_util_pct, 0)  AS avg_util_pct,
                   COALESCE(la.n_breach, 0)      AS n_breach,
                   COALESCE(la.n_warning, 0)     AS n_warning,
                   COALESCE(ba.n_active_breaches, 0) AS n_active_breaches,
                   COALESCE(sa.n_signals, 0)         AS n_signals,
                   COALESCE(sa.n_signal_critical, 0) AS n_signal_critical
            FROM base b
            LEFT JOIN limits_agg  la ON la.fund_id = b.fund_id
            LEFT JOIN breach_agg  ba ON ba.fund_id = b.fund_id
            LEFT JOIN signals_agg sa ON sa.fund_id = b.fund_id
            ORDER BY b.nav DESC
            """
        )
        out = []
        for r in rows:
            nav = float(r.get("nav") or 0)
            var_95 = float(r.get("var_95") or 0)
            ytd_return = float(r.get("ytd_return") or 0)
            daily_return = float(r.get("daily_return") or 0)
            n_breach = int(r.get("n_breach") or 0)
            n_active_breaches = int(r.get("n_active_breaches") or 0)
            n_signal_critical = int(r.get("n_signal_critical") or 0)
            peak_util = float(r.get("peak_util_pct") or 0)
            # Health: red if any breach OR critical signal OR peak >= 100%
            # Amber if warning limit OR peak >= 80% OR active breach
            if n_breach > 0 or n_signal_critical > 0 or peak_util >= 100:
                health = "red"
            elif n_active_breaches > 0 or peak_util >= 80 or int(r.get("n_warning") or 0) > 0:
                health = "amber"
            else:
                health = "green"
            out.append({
                "fund_id":              r.get("fund_id"),
                "fund_name":            r.get("fund_name"),
                "nav":                  nav,
                "ytd_return_pct":       round(ytd_return, 2),
                "daily_pnl_pct":        round(daily_return, 4),
                "var_95_pct":           round(var_95 / nav * 100, 4) if nav else 0,
                "sharpe_ratio":         round(float(r.get("sharpe_ratio") or 0), 2),
                "max_drawdown":         float(r.get("max_drawdown") or 0),
                "risk_budget_used_pct": peak_util,           # peak (worst) — not avg
                "active_alerts":        n_active_breaches + n_signal_critical,
                "n_signals":            int(r.get("n_signals") or 0),
                "n_signal_critical":    n_signal_critical,
                "health":               health,
            })
        return {"funds": out, "count": len(out)}

    def _mock():
        funds = mock_store.get_funds() or []
        out = []
        for f in funds:
            s_list = mock_store.get_portfolio_summary(fund_id=f["fund_id"]) or []
            s = s_list[0] if s_list else {}
            limits = mock_store.get_risk_limits(f["fund_id"]) or []
            peak_util = max((l["utilization_pct"] for l in limits), default=0) * 100
            alerts = mock_store.get_alerts_summary(f["fund_id"])
            nav = s.get("total_nav", 0)
            var_95 = s.get("var_95_1d", 0)
            ytd_return_pct = (s.get("ytd_pnl", 0) / nav * 100) if nav else 0
            health = (
                "red"   if alerts.get("critical", 0) > 0 or peak_util >= 100
                else "amber" if alerts.get("warning", 0) > 0 or peak_util >= 80
                else "green"
            )
            out.append({
                "fund_id":              f["fund_id"],
                "fund_name":            f["fund_name"],
                "nav":                  nav,
                "ytd_return_pct":       round(ytd_return_pct, 2),
                "daily_pnl_pct":        s.get("daily_pnl_pct", 0),
                "var_95_pct":           round(var_95 / nav * 100, 4) if nav else 0,
                "sharpe_ratio":         s.get("sharpe_ratio", 0),
                "max_drawdown":         s.get("max_drawdown", 0),
                "risk_budget_used_pct": round(peak_util, 2),
                "active_alerts":        alerts.get("active", alerts.get("total", 0)),
                "n_signals":            0,
                "n_signal_critical":    0,
                "health":               health,
            })
        return {"funds": out, "count": len(out)}

    return _live_or_mock(_live, _mock)


@router.get("/concentration")
def get_concentration(top_n: int = 8):
    """Top issuers / tickers aggregated across ALL funds. CRO concentration view."""

    def _live():
        rows = _db.sql(
            f"""
            SELECT issuer,
                   COUNT(DISTINCT fund_id) AS n_funds,
                   COUNT(*)                AS n_positions,
                   ROUND(SUM(market_value),    0) AS total_mv,
                   ROUND(SUM(COALESCE(cs01, 0)), 0) AS total_cs01,
                   ROUND(SUM(COALESCE(dv01, 0)), 0) AS total_dv01
            FROM positions
            WHERE issuer IS NOT NULL
            GROUP BY issuer
            ORDER BY total_mv DESC
            LIMIT {top_n}
            """
        )
        return {"by_issuer": rows, "n": len(rows)}

    def _mock():
        return {"by_issuer": [], "n": 0}

    return _live_or_mock(_live, _mock)


@router.get("/signals-rollup")
def get_signals_rollup():
    """Cross-fund signals summary: counts + net dollar impact."""

    def _live():
        rows = _db.sql(
            """
            SELECT severity,
                   COUNT(*) AS n,
                   ROUND(SUM(COALESCE(calculated_impact_usd, 0)), 0) AS total_impact
            FROM risk_signals
            GROUP BY severity
            """
        )
        n_critical = 0; n_warning = 0; n_info = 0
        net_impact = 0.0
        for r in rows:
            sev = r.get("severity")
            n = int(r.get("n") or 0)
            net_impact += float(r.get("total_impact") or 0)
            if sev == "critical": n_critical = n
            elif sev == "warning": n_warning = n
            elif sev == "info":    n_info = n
        return {
            "n_total":     n_critical + n_warning + n_info,
            "n_critical":  n_critical,
            "n_warning":   n_warning,
            "n_info":      n_info,
            "net_impact":  net_impact,
        }

    def _mock():
        return {"n_total": 0, "n_critical": 0, "n_warning": 0, "n_info": 0, "net_impact": 0}

    return _live_or_mock(_live, _mock)
