"""Configuration for the AI Spend Intelligence app."""
import os

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

# "true" = synthetic mock backend; "false" = read governed data from Unity Catalog.
USE_MOCK_BACKEND = os.getenv("USE_MOCK_BACKEND", "false").lower() == "true"

DATABRICKS_WAREHOUSE_ID = os.getenv("DATABRICKS_WAREHOUSE_ID", "19878da49c41243d")
DATABRICKS_CATALOG = os.getenv("DATABRICKS_CATALOG", "finance_hub")
DATABRICKS_SCHEMA = os.getenv("DATABRICKS_SCHEMA", "ai_tokenomics")

# Genie space: "AI Spend Intelligence"
GENIE_SPACE_ID = os.getenv("GENIE_SPACE_ID", "01f19cea88251780b283f2ae1389a5ed")


def fq(table: str) -> str:
    return f"{DATABRICKS_CATALOG}.{DATABRICKS_SCHEMA}.{table}"
