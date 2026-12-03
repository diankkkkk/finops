from fastapi import APIRouter
from ..lakehouse import sql, f
from ..config import DEMO_DATE

router = APIRouter()


@router.get("/liquidity")
def liquidity():
    rows = sql(f"""
        SELECT bank_location, currency, opening_liquidity,
               traditional_inflows, traditional_outflows,
               tokenized_inflows, tokenized_outflows,
               current_liquidity, forecast_liquidity
        FROM gold.liquidity_positions
        WHERE as_of_date = CAST('{DEMO_DATE}' AS DATE)
        ORDER BY bank_location, currency
    """)
    positions = [{
        "bank_location": r["bank_location"],
        "currency": r["currency"],
        "opening_liquidity": f(r["opening_liquidity"]),
        "traditional_inflows": f(r["traditional_inflows"]),
        "traditional_outflows": f(r["traditional_outflows"]),
        "tokenized_inflows": f(r["tokenized_inflows"]),
        "tokenized_outflows": f(r["tokenized_outflows"]),
        "current_liquidity": f(r["current_liquidity"]),
        "forecast_liquidity": f(r["forecast_liquidity"]),
        "net_tokenized": f(r["tokenized_inflows"]) - f(r["tokenized_outflows"]),
    } for r in rows]

    by_loc = {}
    for p in positions:
        d = by_loc.setdefault(p["bank_location"], {"bank_location": p["bank_location"],
                                                    "current_liquidity": 0.0,
                                                    "net_tokenized": 0.0})
        d["current_liquidity"] += p["current_liquidity"]
        d["net_tokenized"] += p["net_tokenized"]

    total_liq = sum(p["current_liquidity"] for p in positions)
    tok_out = sum(p["tokenized_outflows"] for p in positions)
    tok_in = sum(p["tokenized_inflows"] for p in positions)

    return {
        "as_of": DEMO_DATE,
        "positions": positions,
        "by_location": list(by_loc.values()),
        "totals": {
            "current_liquidity": total_liq,
            "tokenized_inflows": tok_in,
            "tokenized_outflows": tok_out,
        },
    }
