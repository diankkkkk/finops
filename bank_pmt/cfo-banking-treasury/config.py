"""Configuration for Treasury Data Hub dashboard."""
import os
from dotenv import load_dotenv

load_dotenv()

# Backend: "true" = mock, "false" = Databricks SQL (real backend)
USE_MOCK_BACKEND = os.getenv("USE_MOCK_BACKEND", "false").lower() == "true"

# Databricks SQL Warehouse (required for real backend)
DATABRICKS_WAREHOUSE_ID = os.getenv(
    "DATABRICKS_WAREHOUSE_ID", "d5080ca821238922"
)

# Unity Catalog (used when USE_MOCK_BACKEND=false)
DATABRICKS_CATALOG = os.getenv("DATABRICKS_CATALOG", "bank_pmt")
DATABRICKS_SCHEMA_BRONZE = os.getenv(
    "DATABRICKS_SCHEMA_BRONZE", "cfo_banking_treasury"
)
DATABRICKS_SCHEMA_SILVER = os.getenv(
    "DATABRICKS_SCHEMA_SILVER", "cfo_banking_treasury"
)
DATABRICKS_SCHEMA_GOLD = os.getenv("DATABRICKS_SCHEMA_GOLD", "cfo_banking_treasury")

# Genie Space ID for /genie chat UI
GENIE_SPACE_ID = os.getenv("GENIE_SPACE_ID", "01f190f52f7c1942a4902e2730275336")

# Tables: schema → table name (catalog comes from DATABRICKS_CATALOG)
BRONZE_TABLES = {
    "fed_account_eod": "fed_account_eod_raw",
    "bank_account_eod": "bank_account_eod_raw",
    "deposit_subledger": "deposit_subledger_raw",
    "securities_positions": "securities_positions_raw",
    "funding_lines": "funding_lines_raw",
}
SILVER_TABLES = {
    "account_balance": "fact_account_balance",
    "deposit_balance": "fact_deposit_balance",
    "securities_position": "fact_securities_position",
    "funding_position": "fact_funding_position",
}
GOLD_TABLES = {
    "fed_position": "exec_fed_position_kpis",
    "cash_position": "exec_cash_position_kpis",
    "reg_headroom": "exec_reg_headroom_kpis",
    "deposit_stability": "exec_deposit_stability_kpis",
    "alerts": "alerts_events",
}


def gold_table(name: str) -> str:
    """Full name for a gold table: catalog.schema.table."""
    c, s, t = DATABRICKS_CATALOG, DATABRICKS_SCHEMA_GOLD, GOLD_TABLES[name]
    return f"{c}.{s}.{t}"


def silver_table(name: str) -> str:
    """Full name for a silver table."""
    c, s, t = DATABRICKS_CATALOG, DATABRICKS_SCHEMA_SILVER, SILVER_TABLES[name]
    return f"{c}.{s}.{t}"


def bronze_table(name: str) -> str:
    """Full name for a bronze table."""
    c, s, t = DATABRICKS_CATALOG, DATABRICKS_SCHEMA_BRONZE, BRONZE_TABLES[name]
    return f"{c}.{s}.{t}"
