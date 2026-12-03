from fastapi import APIRouter
import server.db as _db
from server import mock_store
import server.db as _db_direct
from server.models import StressTestRequest
from server.monte_carlo import run_monte_carlo

router = APIRouter()

SCENARIOS = {
    "2008_gfc": {
        "name": "2008 Global Financial Crisis",
        "description": "Lehman collapse, credit freeze, global equity meltdown",
        "shocks": {"Equity": -0.38, "Fixed Income": 0.05, "FX": -0.08, "Commodity": -0.25, "Derivatives": -0.30},
    },
    "covid_2020": {
        "name": "COVID-19 March 2020",
        "description": "Pandemic lockdown panic, fastest bear market in history",
        "shocks": {"Equity": -0.34, "Fixed Income": 0.08, "FX": -0.05, "Commodity": -0.30, "Derivatives": -0.25},
    },
    "rate_shock": {
        "name": "Rate Shock +300bp",
        "description": "Aggressive Fed tightening, bond selloff, duration risk",
        "shocks": {"Equity": -0.10, "Fixed Income": -0.15, "FX": 0.03, "Commodity": -0.05, "Derivatives": -0.12},
    },
    "em_crisis": {
        "name": "Emerging Market Crisis",
        "description": "EM currency collapse, capital flight, contagion",
        "shocks": {"Equity": -0.20, "Fixed Income": -0.05, "FX": -0.15, "Commodity": -0.10, "Derivatives": -0.15},
    },
    "oil_shock": {
        "name": "Oil Price Spike +50%",
        "description": "Geopolitical supply disruption, energy crisis",
        "shocks": {"Equity": -0.08, "Fixed Income": -0.03, "FX": -0.05, "Commodity": 0.30, "Derivatives": -0.05},
    },
    "tech_crash": {
        "name": "Tech Sector Crash -30%",
        "description": "AI bubble burst, tech valuations reset, NASDAQ selloff",
        "shocks": {"Equity": -0.25, "Fixed Income": 0.03, "FX": -0.02, "Commodity": -0.05, "Derivatives": -0.20},
    },
}


@router.get("/api/stress-test/scenarios")
def get_scenarios():
    return [
        {"id": k, "name": v["name"], "description": v["description"], "shocks": v["shocks"]}
        for k, v in SCENARIOS.items()
    ]


@router.post("/api/stress-test/run")
def run_stress_test(req: StressTestRequest):  # noqa: C901
    if req.custom_shocks:
        shocks = req.custom_shocks
        scenario_name = "Custom Scenario"
    elif req.scenario_name and req.scenario_name in SCENARIOS:
        shocks = SCENARIOS[req.scenario_name]["shocks"]
        scenario_name = SCENARIOS[req.scenario_name]["name"]
    else:
        return {"error": "Provide scenario_name or custom_shocks"}

    try:
        if _db.IS_MOCK:
            positions = mock_store.get_positions_for_stress(req.fund_id)
            current_nav = mock_store.get_fund_nav(req.fund_id)
        else:
            try:
                positions = _db_direct.sql(
                    "SELECT * FROM positions WHERE fund_id = :f", {"f": req.fund_id}
                )
                for p in positions:
                    p["market_value"] = float(p.get("market_value") or 0)
                fund = _db_direct.sql(
                    "SELECT nav FROM fund_metrics WHERE fund_id = :f", {"f": req.fund_id}
                )
                current_nav = float(fund[0]["nav"]) if fund else 0
            except Exception as db_err:
                print(f"[stress] Live DB failed, falling back to mock: {db_err}")
                positions = mock_store.get_positions_for_stress(req.fund_id)
                current_nav = mock_store.get_fund_nav(req.fund_id)
    except Exception as e:
        import traceback; traceback.print_exc()
        return {"error": f"Data fetch failed: {e}"}

    # --- Monte Carlo simulation ---
    n_sims = getattr(req, "simulations", 10_000)
    try:
        mc_result = run_monte_carlo(positions, shocks, current_nav, n_sims=n_sims)
    except Exception as e:
        import traceback; traceback.print_exc()
        return {"error": f"Monte Carlo failed: {e}"}

    # Deterministic impact per position (using mean/expected shock for table)
    worst = []
    for p in positions:
        shock = shocks.get(p["asset_class"], 0)
        pos_impact = p["market_value"] * shock
        worst.append({
            "ticker": p["ticker"],
            "asset_name": p["asset_name"],
            "asset_class": p["asset_class"],
            "current_value": p["market_value"],
            "impact": pos_impact,
            "impact_pct": shock * 100,
        })

    worst.sort(key=lambda x: x["impact"])

    # Use MC mean for top-level numbers
    total_impact = mc_result["mean_impact"]
    impact_by_class = mc_result["mean_impact_by_asset_class"]

    return {
        "scenario_name": scenario_name,
        "fund_id": req.fund_id,
        "current_nav": current_nav,
        "projected_nav": current_nav + total_impact,
        "nav_change": total_impact,
        "nav_change_pct": mc_result["mean_impact_pct"],
        "impact_by_asset_class": impact_by_class,
        "worst_positions": worst[:10],
        "monte_carlo": mc_result,
    }
