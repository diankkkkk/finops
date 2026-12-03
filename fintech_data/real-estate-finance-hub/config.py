"""Central configuration for the Finance Intelligence Hub.

All values are environment-overridable so the same code runs locally (against a
CLI profile) and inside a Databricks App (service-principal auth, env injected).

PORTABLE build: workspace-specific IDs (warehouse, dashboard, genie space,
workspace host/org) have NO hardcoded default — set them per-workspace via
app.yaml / the app's env after deploy. See DEPLOY.md.
"""
import os

CATALOG = os.environ.get("RFH_CATALOG", "real_estate_finance_hub")
SCHEMA = os.environ.get("RFH_SCHEMA", "finance")
FQ = f"{CATALOG}.{SCHEMA}"  # fully-qualified schema prefix

WAREHOUSE_ID = os.environ.get("RFH_WAREHOUSE_ID", "")
LLM_ENDPOINT = os.environ.get("RFH_LLM_ENDPOINT", "databricks-claude-sonnet-4-6")

# ── Branding ────────────────────────────────────────────────────────────────
# Everything customer-specific in the UI + LLM prompts reads from here, so the
# same codebase re-skins for any customer. Each value is env-overridable
# (BRAND_*), so you can rebrand a deployment without editing code — set them in
# app.yaml. Defaults below are generic ("Real Estate Finance Hub").
def _b(key, default):
    return os.environ.get(f"BRAND_{key}", default)


BRAND = {
    # Company / product identity
    "company_name":   _b("COMPANY_NAME", "Real Estate Finance"),
    "company_upper":  _b("COMPANY_UPPER", "REAL ESTATE FINANCE"),
    "app_name":       _b("APP_NAME", "Real Estate Finance Hub"),
    "app_short":      _b("APP_SHORT", "Finance Hub"),
    "tagline":        _b("TAGLINE", "Portfolio expense & forecasting intelligence"),
    "logo_sub":       _b("LOGO_SUB", "Intelligence hub"),
    # Persona (top-right + report author + saved-scenario/audit author)
    "persona_name":   _b("PERSONA_NAME", "Jordan Avery"),
    "persona_initials": _b("PERSONA_INITIALS", "JA"),
    "persona_role":   _b("PERSONA_ROLE", "VP Finance"),
    "persona_email":  _b("PERSONA_EMAIL", "jordan.avery@example.com"),
    # Industry framing for LLM system prompts
    "industry":       _b("INDUSTRY", "real estate investment firm"),
    "industry_short": _b("INDUSTRY_SHORT", "real estate portfolio"),
    "portfolio_desc": _b("PORTFOLIO_DESC", "a diversified portfolio across multiple US markets"),
    # Notification / distribution targets (used by agent workflows)
    "cfo_email":      _b("CFO_EMAIL", "cfo@example.com"),
    "ir_email":       _b("IR_EMAIL", "ir@example.com"),
    "slack_alerts":   _b("SLACK_ALERTS", "#finance-alerts"),
    "slack_board":    _b("SLACK_BOARD", "#board-updates"),
}
# Convenience derived strings
BRAND["persona_role_line"] = f"{BRAND['persona_role']} · {BRAND['company_name']}"
BRAND["prepared_by"] = f"{BRAND['persona_name']}, {BRAND['persona_role']}"
BRAND["assistant_name"] = f"{BRAND['app_short']} AI"

# Headline base financial model (quarterly, $M) — the consensus plan.
BASE_REVENUE = 46.5
BASE_EXPENSES = 35.1
BASE_NOI = BASE_REVENUE - BASE_EXPENSES
BASE_OCCUPANCY = 95.2
BASE_NOI_MARGIN = 24.5
CAP_RATE_HURDLE = 5.5
PROPERTY_COUNT = "61,000+"

# The GL star schema is a representative 90-property sample. Scale its dollar
# figures to the full ~61K portfolio so dashboards read at Vantage scale while
# preserving the real data's shape/trends. (~$0.58M/qtr sample → ~$46.5M/qtr.)
PORTFOLIO_SCALE = 80.0

MARKETS = ["Phoenix", "Atlanta", "Dallas", "Charlotte", "Nashville", "Tampa",
           "Denver", "Las Vegas", "Indianapolis", "Jacksonville", "Raleigh", "Orlando"]

# Brand palette (mirrors assets/styles.css :root)
COLORS = {
    "coral": "#E8623A", "coral2": "#F07A56", "coral_light": "#FDF0EB",
    "navy": "#1B2A47", "navy2": "#243355", "navy3": "#16213A",
    "green": "#2A7A55", "green_light": "#E8F5EE",
    "gold": "#C8972A", "gold_light": "#FBF4E3",
    "red": "#C0392B",
    "bg": "#F5F4F1", "surface": "#FFFFFF", "surface2": "#F9F8F6",
    "text": "#1B2A47", "text2": "#4A5A78", "text3": "#8A9AB6",
    "border": "#E2DDD6", "slate": "#4A5A78", "slate3": "#9AAABB",
}

APP_PORT = int(os.environ.get("DATABRICKS_APP_PORT", os.environ.get("PORT", "8050")))

# Embedded Lakeview dashboard + Genie space — set these per target workspace.
# NOTE: set WORKSPACE_HOST to the WORKSPACE url explicitly — inside a Databricks
# App, DATABRICKS_HOST can resolve to the app's own host, which would make the
# iframe embed the app itself.
#   RFH_WORKSPACE_HOST   e.g. https://adb-1234567890123456.7.azuredatabricks.net
#   RFH_WORKSPACE_ID     the workspace org id (the ?o= param)
#   RFH_DASHBOARD_ID     printed by setup/02_build_dashboard.py after publish
#   RFH_GENIE_SPACE_ID   the Genie space to ground answers on (optional)
WORKSPACE_HOST = os.environ.get("RFH_WORKSPACE_HOST", "")
WORKSPACE_ORG = os.environ.get("RFH_WORKSPACE_ID", "")
DASHBOARD_ID = os.environ.get("RFH_DASHBOARD_ID", "")
GENIE_SPACE_ID = os.environ.get("RFH_GENIE_SPACE_ID", "")
