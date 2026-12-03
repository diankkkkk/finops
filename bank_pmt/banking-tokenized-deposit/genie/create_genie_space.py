#!/usr/bin/env python3
"""Author the ATLAS TOKENIZED BANKING INTELLIGENCE Genie space over the gold model.
Emits the create payload to /tmp/create_genie_space.json (POST it with databricks api)."""
import json
import os
import sys

sys.path.append(os.environ.get(
    "GENIE_ROOMS_RESOURCES",
    os.path.expanduser("~/.vibe/marketplace/plugins/fe-internal-tools/skills/genie-rooms/resources")))
from genie_space_builder import GenieSpaceBuilder

CAT = os.environ.get("TD_CATALOG", "tokenized_deposits_demo")
WID = os.environ.get("WAREHOUSE_ID", "19878da49c41243d")

space = GenieSpaceBuilder(
    title="Atlas Tokenized Banking Intelligence",
    description="Cross-rail banking intelligence for Atlas Global Bank — tokenized deposits + traditional rails: payments, AML, liquidity, reconciliation. Queries tokenized_deposits_demo.gold. Synthetic demo data.",
    warehouse_id=WID,
)

space.set_instructions(
    "You are ATLAS TOKENIZED BANKING INTELLIGENCE for Atlas Global Bank. Answer only from the "
    f"{CAT}.gold curated tables and mv_* metric views; never invent data. Definitions: "
    "'tokenized' = rail = 'TOKENIZED'; 'traditional rails' = SWIFT, FEDWIRE and ACH; "
    "'cross rail' = a customer moving money on both tokenized and traditional rails within a time "
    "window (see gold.cross_rail_activity); 'critical AML' = aml_risk_score >= 80 "
    "(gold.aml_alerts.risk_band = 'CRITICAL'); 'reconciliation rate' = matched / eligible transactions "
    "(gold.reconciliation_status); 'liquidity' defaults to current available liquidity "
    "(gold.liquidity_positions.current_liquidity) unless otherwise specified; a 'customer' is the legal "
    "corporate entity (customer_name), never a wallet address. The data is a fixed 30-day window ending "
    "2026-09-15 — treat that date as today. Prefer gold tables and metric views over raw data, and state "
    "the rail and any filters in your answer."
)

for t in ["transaction_360", "customer_risk_360", "aml_alerts", "reconciliation_status",
          "liquidity_positions", "cross_rail_activity", "executive_metrics"]:
    space.add_table(f"{CAT}.gold.{t}")
for t in ["customers", "wallets", "accounts"]:
    space.add_table(f"{CAT}.reference.{t}")
for v in ["mv_tokenized_share_of_volume", "mv_critical_aml_alert_count",
          "mv_reconciliation_rate", "mv_current_liquidity", "mv_tokenized_liquidity_outflow"]:
    space.add_view(f"{CAT}.gold.{v}")

space.add_example_sql(
    "Tell me everything we know about transaction 0xSIBOSDEMO001",
    "SELECT transaction_id, customer_name, rail, amount, currency, source_country, destination_country, "
    "customer_risk, kyc_status, aml_risk_score, liquidity_impact, reconciliation_status "
    "FROM gold.transaction_360 WHERE transaction_id = '0xSIBOSDEMO001'")
space.add_example_sql(
    "Why did Nova Shipping trigger a CRITICAL alert?",
    "SELECT customer_name, aml_risk_score, risk_band, rules_triggered, rail_mix, cross_rail, total_amount, narrative "
    "FROM gold.aml_alerts WHERE customer_name = 'Nova Shipping Ltd'")
space.add_example_sql(
    "Why did Singapore USD liquidity fall and was any activity suspicious?",
    "SELECT bank_location, currency, tokenized_outflows, traditional_outflows, current_liquidity "
    "FROM gold.liquidity_positions WHERE bank_location = 'Singapore' AND currency = 'USD'")
space.add_example_sql(
    "Which customers moved money across both tokenized and traditional rails?",
    "SELECT customer_name, tokenized_amount, traditional_amount, total_amount, rails_used, elapsed_minutes "
    "FROM gold.cross_rail_activity ORDER BY total_amount DESC")
space.add_example_sql(
    "What percentage of today's payment volume was tokenized?",
    "SELECT * FROM gold.mv_tokenized_share_of_volume")

for b in ["How much money moved through tokenized deposits today?",
          "Show me the highest-risk transactions today.",
          "What is our tokenized-payment reconciliation rate?",
          "Show current liquidity by location.",
          "Which AML rules triggered most frequently?"]:
    space.add_benchmark(b)

space.validate()
payload = {
    "title": space.title,
    "description": space._space.get("description") or "Atlas Tokenized Banking Intelligence",
    "warehouse_id": WID,
    "serialized_space": space.to_dict(),
}
with open("/tmp/create_genie_space.json", "w") as f:
    json.dump(payload, f, indent=2)
print("wrote /tmp/create_genie_space.json | tables:",
      len(space.to_dict().get("data_sources", {}).get("tables", [])))
