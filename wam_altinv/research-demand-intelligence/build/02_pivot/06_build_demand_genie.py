#!/usr/bin/env python3
"""Build the Market & Demand Intelligence Genie space over the UDP star schema."""
import sys, json, os
# genie_space_builder ships with the fe-vibe / fe-internal-tools plugin. Point
# GENIE_BUILDER_PATH at its genie-rooms/resources dir (the default is the local
# fe-vibe plugin cache); or drop that module on PYTHONPATH another way.
sys.path.insert(0, os.environ.get(
    "GENIE_BUILDER_PATH",
    os.path.expanduser("~/.claude/plugins/cache/fe-vibe/fe-internal-tools/1.4.4/skills/genie-rooms/resources"),
))
from genie_space_builder import GenieSpaceBuilder

CATALOG = os.environ.get("APP_CATALOG", "ray_serverless_catalog")
SCHEMA = os.environ.get("APP_SCHEMA", "research_demand_intelligence")
U = f"{CATALOG}.{SCHEMA}"
WH = os.environ.get("APP_WAREHOUSE_ID", "")
# Workspace folder the Genie space is created under — set to your user/team path.
GENIE_PARENT_PATH = os.environ.get("GENIE_PARENT_PATH", "/Workspace/Shared")

space = GenieSpaceBuilder(
    title="ACME — Market & Demand Intelligence",
    description="Demand & flow intelligence over the wholesale franchise: what clients trade, "
                "by product, venue and region; demand trends and forecasts; whitespace opportunities.",
    warehouse_id=WH,
)
space.set_instructions(
    "This space answers quantitative market-research questions over executed client flow. "
    "FactTrades is the flow spine: notional_usd = traded notional, revenue_usd = commission, "
    "asset_class is the product line (Futures, FX, Rates, Equities, Crypto, Commodities). "
    "Join DimAccount (client_name, segment, region, tier) on account_id, DimInstrument (symbol, "
    "asset_class, sector) on instrument_id, DimExchange (name, region, venue_type) on exchange_id. "
    "'Demand' = traded notional or trade count over time; 'flow' = activity by client/segment. "
    "product_demand_forecast holds daily actual + forecast rows (column kind) per product with "
    "notional_usd and lo/hi bands. client_crosssell holds per-client whitespace, top_recommendation, "
    "propensity_score and est_opportunity_usd. Always state the period and any product/segment/region filter."
)
for t in ["FactTrades", "DimAccount", "DimInstrument", "DimExchange", "FactRevenue",
          "client_crosssell", "product_demand_forecast"]:
    space.add_table(f"{U}.{t}")

space.add_example_sql(
    title="Demand by asset class, last 90 days",
    sql=(f"SELECT t.asset_class, round(sum(t.notional_usd)/1e9,2) AS notional_bn, count(*) AS trades "
         f"FROM {U}.FactTrades t WHERE t.trade_date >= date_sub(current_date(),90) "
         f"GROUP BY t.asset_class ORDER BY notional_bn DESC"),
)
space.add_example_sql(
    title="Top clients by traded notional in Rates",
    sql=(f"SELECT a.client_name, a.segment, round(sum(t.notional_usd)/1e6,1) AS notional_mm "
         f"FROM {U}.FactTrades t JOIN {U}.DimAccount a ON a.account_id=t.account_id "
         f"WHERE t.asset_class='Rates' GROUP BY a.client_name, a.segment ORDER BY notional_mm DESC LIMIT 10"),
)
space.add_example_sql(
    title="Venue concentration for Futures",
    sql=(f"SELECT e.name AS venue, e.region, round(sum(t.notional_usd)/1e9,2) AS notional_bn "
         f"FROM {U}.FactTrades t JOIN {U}.DimExchange e ON e.exchange_id=t.exchange_id "
         f"WHERE t.asset_class='Futures' GROUP BY e.name, e.region ORDER BY notional_bn DESC"),
)
space.add_benchmark(
    "What's the demand trend by asset class over the last 90 days?",
    response_format="SQL",
    expected_response=(f"SELECT t.asset_class, round(sum(t.notional_usd)/1e9,2) AS notional_bn "
                       f"FROM {U}.FactTrades t WHERE t.trade_date >= date_sub(current_date(),90) "
                       f"GROUP BY t.asset_class ORDER BY notional_bn DESC"),
)
space.add_benchmark(
    "Which clients have the highest cross-sell propensity and what should we pitch?",
    response_format="SQL",
    expected_response=(f"SELECT client_name, top_recommendation, propensity_score, est_opportunity_usd "
                       f"FROM {U}.client_crosssell ORDER BY propensity_score DESC LIMIT 10"),
)
space.validate()

def sort_by_id(o):
    if isinstance(o, dict):
        for k, v in o.items():
            if isinstance(v, list) and v and all(isinstance(e, dict) and "id" in e for e in v):
                v.sort(key=lambda e: str(e["id"]))
            sort_by_id(v)
    elif isinstance(o, list):
        for e in o:
            sort_by_id(e)
    return o

payload = {
    "title": "ACME — Market & Demand Intelligence",
    "description": "Demand & flow intelligence over the wholesale franchise.",
    "parent_path": GENIE_PARENT_PATH,
    "warehouse_id": WH,
    "serialized_space": json.dumps(sort_by_id(space.to_dict())),
}
with open("/tmp/create_demand_genie.json", "w") as f:
    json.dump(payload, f)
print("payload ready")
