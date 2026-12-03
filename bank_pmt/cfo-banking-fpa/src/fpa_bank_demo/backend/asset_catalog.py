"""Asset catalog — maps each section of the FP&A app to its underlying Databricks asset(s).

Used by the AssetPill UI component to deep-link from a rendered panel/KPI to the actual
Unity Catalog table / metric view / Genie space / Model Serving endpoint that powers it.

Only rendered in LIVE UC mode. In DEMO mode the pills are hidden because the offline
fixtures don't correspond to real assets.
"""

from __future__ import annotations

import os
from typing import Literal

from pydantic import BaseModel

AssetType = Literal["table", "view", "metric_view", "genie", "model", "agent", "pipeline"]


class Asset(BaseModel):
    name: str  # short label shown on the pill, e.g. "gold.pnl_actuals_vs_plan"
    type: AssetType
    url: str  # absolute workspace URL the pill opens in a new tab
    description: str = ""


# Genie space ID — override per workspace with FPA_BANK_DEMO_GENIE_SPACE_ID.
# Default is the reference space created 2026-05-24 via POST /api/2.0/data-rooms.
GENIE_SPACE_ID = os.environ.get("FPA_BANK_DEMO_GENIE_SPACE_ID") or "01f1573283da16c6a645a068cdf8e2dc"

# Model + Agent endpoint names — single forecast model; all LLM insights are
# direct FMAPI (databricks-claude-sonnet-4-5), no supervisor agent layer.
FORECAST_MODEL_ENDPOINT = "fpa-bank-nco-forecast"
FMAPI_MODEL_ENDPOINT = "databricks-claude-sonnet-4-5"

# Lakeflow Declarative Pipeline names (Live UC only — bundled in databricks.yml)
PIPELINE_CHANNEL_ALERTS = "fpa-bank-channel-alerts-pipeline"
PIPELINE_MEDALLION = "fpa-bank-medallion-pipeline"
PIPELINE_FORECAST_REFRESH = "fpa-bank-nco-forecast-refresh"


def _host() -> str:
    h = os.environ.get("DATABRICKS_HOST", "fe-vm-naeem-serverless-demo.cloud.databricks.com")
    if h and not h.startswith("http"):
        h = f"https://{h}"
    return h.rstrip("/")


def _warehouse() -> str:
    return os.environ.get("FPA_BANK_DEMO_WAREHOUSE_ID") or "25af9f5d0284e416"


def _catalog() -> str:
    return os.environ.get("FPA_BANK_DEMO_UC_CATALOG", "fpa_demo_v2")


def table_url(table: str, *, schema: str = "gold") -> str:
    """`gold.pnl_actuals_vs_plan` → workspace catalog explorer URL."""
    return f"{_host()}/explore/data/{_catalog()}/{schema}/{table}"


def model_url(endpoint: str) -> str:
    return f"{_host()}/ml/endpoints/{endpoint}"


def serving_url(endpoint: str) -> str:
    """Foundation Model API or Agent serving endpoint URL."""
    return f"{_host()}/ml/endpoints/{endpoint}"


def genie_url(space_id: str) -> str:
    return f"{_host()}/genie/rooms/{space_id}"


def pipeline_url_by_name(name: str) -> str:
    """Workspace pipelines list — filtered by name search.
    (Direct pipeline ID URL is `/pipelines/{id}` but ID is created at deploy time;
    this filtered list URL is stable and lands on the right pipeline.)"""
    return f"{_host()}/pipelines?searchTerm={name}"


def _table_asset(name: str, *, schema: str = "gold", description: str = "", type_override: AssetType = "table") -> Asset:
    return Asset(
        name=f"{schema}.{name}",
        type=type_override,
        url=table_url(name, schema=schema),
        description=description,
    )


def asset_catalog() -> dict[str, list[Asset]]:
    """Map of section_id → list of pill assets to render in Live UC mode.

    Gold tables only (per Fix #5/6 brief — Bronze/Silver hidden for cleanliness).
    """
    return {
        # ============ Overview ============
        "overview.assumptions_total": [
            _table_asset("assumption_register", description="Submitter, team, rationale, lock state per assumption"),
        ],
        "overview.performance_status": [
            _table_asset("performance_vs_forecast", description="Status (on_track / soft / critical) per tracked metric"),
        ],

        # ============ Performance KPI strip ============
        "performance.kpi.net_income": [
            _table_asset("net_income_usd", schema="metrics", type_override="metric_view",
                         description="Single source of truth — Net Income derived from line items"),
            _table_asset("v_pnl_summary", type_override="view",
                         description="Aggregates P&L line items into Net Revenue / OpEx / Risk / Net Income"),
        ],
        "performance.kpi.nim_nco": [
            _table_asset("forecast_output_kpis", description="Top-line KPI cards — Active accounts, NIM%, NCO%, etc."),
            Asset(
                name=PIPELINE_FORECAST_REFRESH,
                type="pipeline",
                url=pipeline_url_by_name(PIPELINE_FORECAST_REFRESH),
                description="Lakeflow Declarative Pipeline: re-scores the registered NCO model against fresh macro + LoB features and writes predictions to gold.nco_forecast_predictions_dlt",
            ),
            Asset(
                name=FORECAST_MODEL_ENDPOINT,
                type="model",
                url=model_url(FORECAST_MODEL_ENDPOINT),
                description="Registered MLflow model invoked by the forecast-refresh pipeline (LightGBM, MAE 0.04%)",
            ),
        ],
        "performance.kpi.new_account_spend": [
            _table_asset("channel_funnel", description="Per-channel apps / booked / active / spend"),
        ],

        # ============ Performance — Full P&L ============
        "performance.pnl.lines": [
            _table_asset("pnl_actuals_vs_plan", description="Line items — actual / plan / forecast / variance"),
            Asset(
                name=PIPELINE_MEDALLION,
                type="pipeline",
                url=pipeline_url_by_name(PIPELINE_MEDALLION),
                description="Lakeflow Declarative Pipeline: streams bronze → silver → gold for the P&L line-item feed (DQ expectations + auto-materialized gold)",
            ),
        ],
        "performance.pnl.net_revenue": [
            _table_asset("net_revenue_usd", schema="metrics", type_override="metric_view",
                         description="Net Revenue subtotal — derived from line items in v_pnl_summary"),
        ],
        "performance.pnl.net_income": [
            _table_asset("net_income_usd", schema="metrics", type_override="metric_view",
                         description="Net Income subtotal — derived from line items in v_pnl_summary"),
            Asset(
                name=FORECAST_MODEL_ENDPOINT,
                type="model",
                url=model_url(FORECAST_MODEL_ENDPOINT),
                description="UC-registered NCO/Net Income forecasting model (sklearn → Model Serving)",
            ),
        ],

        # ============ Performance — vs Key Assumptions (waterfall) ============
        "performance.bridge.waterfall": [
            _table_asset("bridge_contributions", description="Plan → driver-bucket deltas → Actual"),
            _table_asset("v_bridge_waterfall", type_override="view",
                         description="View ordered by display_order for the waterfall renderer"),
        ],

        # ============ Channels ============
        "channels.funnel": [
            _table_asset("channel_funnel", description="Applications → booked → active per channel, with plan"),
        ],
        "channels.alerts": [
            _table_asset("channel_alerts", description="Detected alerts — emitted by the Lakeflow rule-engine pipeline below"),
            Asset(
                name=PIPELINE_CHANNEL_ALERTS,
                type="pipeline",
                url=pipeline_url_by_name(PIPELINE_CHANNEL_ALERTS),
                description="Lakeflow Declarative Pipeline: scans gold.channel_funnel + applies rules (conv WoW, CPA ratio) to detect anomalies",
            ),
            Asset(
                name="databricks-claude-sonnet-4-5",
                type="model",
                url=model_url("databricks-claude-sonnet-4-5"),
                description="FMAPI Foundation Model — generates the recommended_action narrative per alert in Live UC",
            ),
        ],

        # ============ Assumptions workspace ============
        "assumptions.list": [
            _table_asset("assumption_register", description="All forecast assumptions across LoBs / categories"),
        ],
        "assumptions.audit_log": [
            _table_asset("app_interaction_log", description="Lock / unlock / create audit trail (UC append-only)"),
        ],
        "assumptions.forecast_outputs": [
            _table_asset("forecast_output_kpis", description="Forecast output KPIs that recompute as assumptions change"),
        ],

        # ============ As-of period anchor ============
        "global.as_of": [
            _table_asset("dim_as_of", description="Single-row canonical period (May MTD 2026 / FY2026)"),
        ],

        # ============ AI surfaces ============
        "ai.committee_chat": [
            Asset(
                name="Banking FP&A v2",
                type="genie",
                url=genie_url(GENIE_SPACE_ID),
                description="Databricks Genie space over fpa_demo_v2.gold.* — natural language Q&A",
            ),
            Asset(
                name=FMAPI_MODEL_ENDPOINT,
                type="model",
                url=model_url(FMAPI_MODEL_ENDPOINT),
                description="Foundation Model API — Claude Sonnet 4.5 (pay-per-token). All in-app AI insights call this endpoint directly.",
            ),
        ],
        "ai.recommend_action": [
            Asset(
                name="databricks-claude-sonnet-4-5",
                type="model",
                url=model_url("databricks-claude-sonnet-4-5"),
                description="FMAPI Foundation Model — backs AI Recommended Action + Committee chat",
            ),
            _table_asset("ai_recommendation_log", description="Every FMAPI call audited — model, latency, action, urgency"),
        ],
    }
