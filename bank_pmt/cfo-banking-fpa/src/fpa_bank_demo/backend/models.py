from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

from .. import __version__


class VersionOut(BaseModel):
    version: str

    @classmethod
    def from_metadata(cls):
        return cls(version=__version__)


ContributorTeam = Literal["Marketing", "Treasury", "Product", "FP&A", "Risk"]
AssumptionCategory = Literal["Macro", "Treasury", "Portfolio", "Loss", "Marketing"]


class AssumptionOut(BaseModel):
    id: str
    lob: str = Field(description="Line of business / reporting segment")
    metric_name: str
    category: AssumptionCategory = Field(
        default="Portfolio",
        description="Planning category (Macro, Treasury, Portfolio, Loss, Marketing)",
    )
    period_label: str
    value_num: float
    unit: str
    rationale: str
    submitted_by: str
    contributor_team: ContributorTeam
    submitted_at: datetime
    locked: bool
    locked_at: datetime | None = None
    locked_by: str | None = None
    # Optional Plan/Forecast/WHY/Recommended-action surface (Round 2 — populated for hero rows only)
    plan_value_num: float | None = None
    forecast_value_num: float | None = None
    variance_why_plan: str | None = None
    variance_why_forecast: str | None = None
    ai_recommended_action: str | None = None


class AssumptionCreate(BaseModel):
    lob: str
    metric_name: str
    category: AssumptionCategory
    period_label: str
    value_num: float
    unit: str
    rationale: str
    submitted_by: str
    contributor_team: ContributorTeam


class LockBody(BaseModel):
    actor_name: str = Field(
        default="FP&A Controller",
        description="Who locked the assumption (e.g. LoB CFO)",
    )


class ForecastRecomputeBody(BaseModel):
    """Slider-driven scenario overrides; map of assumption_id -> proposed numeric value."""

    overrides: dict[str, float] = Field(default_factory=dict)


class PerformanceMetricOut(BaseModel):
    lob: str
    metric_name: str
    period_label: str
    forecast_value: float
    actual_value: float
    unit: str
    variance_pct: float
    velocity_note: str
    status: Literal["on_track", "soft", "critical"]
    downstream_impacts: list[str]
    recommended_action: str = ""
    ai_recommendation: str = ""


class DashboardSummaryOut(BaseModel):
    assumption_total: int
    assumptions_open: int
    assumptions_locked: int
    metrics_on_track: int
    metrics_soft: int
    metrics_critical: int


class ForecastKpiOut(BaseModel):
    kpi_name: str
    display_order: int
    value_usd: float
    plan_usd: float
    delta_pct: float
    as_of_date: str
    # Monthly rolling forecast (FP&A refresh); plan is annual budget held fixed.
    forecast_usd: float = 0.0
    variance_why: str = ""


class PnlLineOut(BaseModel):
    lob: str
    line_item: str
    period_label: str
    actual_usd: float
    plan_usd: float
    variance_pct: float
    display_order: int
    # Rolling monthly forecast (updated each close); plan = annual budget.
    forecast_usd: float = 0.0
    ai_insight_why: str = ""
    # Section structure for grouped P&L (Revenue / Contra / Net Revenue subtotal / OpEx / Risk).
    kind: Literal["row", "section_header", "subtotal"] = "row"
    # Annual plan held fixed (so the annual-view toggle does not re-scale the Plan column).
    plan_annual_usd: float = 0.0


class MonthlyTrendPoint(BaseModel):
    """One month of actual performance for an assumption — used to render a 6-mo sparkline."""

    month_label: str  # short month name, e.g. "Jun", "Jul"
    actual_value: float


class KeyAssumptionBridgeOut(BaseModel):
    lob: str
    category: AssumptionCategory
    metric_name: str
    assumed_value: float
    actual_value: float
    unit: str
    variance_pct: float
    ni_impact_usd: float
    period_label: str
    variance_comment: str = ""
    recommended_action: str = ""
    ai_recommendation: str = ""
    # Last 6 months of actuals (newest last). The locked plan (assumed_value) renders as the
    # horizontal reference line on the sparkline; this series is what tracks against it.
    monthly_trend: list[MonthlyTrendPoint] = Field(default_factory=list)


class ChannelFunnelOut(BaseModel):
    week_start: str
    channel: str
    applications: int
    booked_accounts: int
    active_accounts: int
    new_account_spend_usd: float
    cpa_plan_usd: float
    cpa_actual_usd: float
    app_to_book_pct: float
    book_to_active_pct: float


class ChannelAlertOut(BaseModel):
    severity: Literal["critical", "warning", "watch"]
    title: str
    body: str
    recommended_action: str
    sort_order: int
    # Fix #9 — rule-engine provenance (Lakeflow pipeline emits these)
    channel: str = ""
    rule_id: str = ""
    rule_threshold: str = ""


InteractionEventType = Literal["assumption_created", "assumption_locked", "assumption_unlocked"]


class InteractionLogOut(BaseModel):
    """Row from `gold.app_interaction_log` (or in-memory mirror when UC is unavailable)."""

    event_id: str
    occurred_at: datetime
    event_type: InteractionEventType
    assumption_id: str
    actor_name: str = ""
    payload: dict[str, Any] = Field(default_factory=dict)


class AsOfOut(BaseModel):
    """Single as-of period anchor for the whole app (Fix #2)."""

    as_of_date: str
    current_period_label: str
    fiscal_year: str
    fiscal_period: str
    week_start: str


class AiRecommendationOut(BaseModel):
    """FMAPI-backed recommended action + why-vs-plan for an assumption."""

    why_vs_plan: str = ""
    action: str
    urgency: Literal["low", "medium", "high"] = "medium"
    reasoning: str = ""
    model: str = ""
    latency_ms: int = 0
    source: Literal["fmapi", "fmapi_raw", "fallback"] = "fallback"


class CommitteeChatRequest(BaseModel):
    message: str
    context: str = ""


class CommitteeChatResponse(BaseModel):
    answer: str
    model: str = ""
    latency_ms: int = 0
    source: Literal["fmapi", "fallback"] = "fallback"


class GenieChatRequest(BaseModel):
    """A turn in the Genie chat dock. Pass `conversation_id` to thread a follow-up;
    omit on first message to start a new conversation in the space."""

    message: str
    conversation_id: str | None = None


class GenieChatResponse(BaseModel):
    conversation_id: str
    message_id: str
    status: str  # COMPLETED / FAILED / EXECUTING / UNKNOWN
    answer: str
    latency_ms: int = 0
    error: str = ""


class ForecastKpiRow(BaseModel):
    """One KPI passed into the LLM variance-why batch endpoint."""

    kpi_name: str
    value_usd: float
    plan_usd: float
    forecast_usd: float = 0.0
    delta_pct: float = 0.0
    fallback_why: str = ""  # seed string the FE can fall back to


class ForecastWhyRequest(BaseModel):
    """Batch request: one FMAPI call generates a one-sentence Why per KPI row."""

    rows: list[ForecastKpiRow]


class ForecastWhyResponse(BaseModel):
    """Map of kpi_name → LLM-generated one-sentence variance commentary.
    On total LLM failure the map is empty and the caller falls back to fallback_why."""

    insights: dict[str, str]
    model: str = ""
    latency_ms: int = 0
    source: Literal["fmapi", "fallback"] = "fallback"


class BridgeStepOut(BaseModel):
    """One step in a waterfall bridge (Fix #5)."""

    step_label: str
    step_kind: Literal["baseline", "delta", "final"]
    contribution_usd: float
    driver_detail: str = ""
    display_order: int = 0


class PerformanceExecSummaryRequest(BaseModel):
    """Top-of-page KPI bundle for an LLM-generated exec summary."""

    period_label: str  # e.g. "May 2026" or "YTD 2026"
    kpis: list[dict]  # [{label, value, plan, delta_pct, unit}, ...]


class PerformanceExecSummaryResponse(BaseModel):
    summary: str
    model: str = ""
    latency_ms: int = 0
    source: Literal["fmapi", "fallback"] = "fallback"


class BridgeTalkTrackRequest(BaseModel):
    """Waterfall bridge rows passed to FMAPI for a CFO-ready paragraph."""

    kpi: str
    steps: list[BridgeStepOut]


class BridgeTalkTrackResponse(BaseModel):
    talk_track: str
    model: str = ""
    latency_ms: int = 0
    source: Literal["fmapi", "fallback"] = "fallback"


class AssetOut(BaseModel):
    """Single rendered pill (Fix #6 — asset catalog deep-links)."""

    name: str
    type: Literal["table", "view", "metric_view", "genie", "model", "agent", "pipeline"]
    url: str
    description: str = ""


class BridgeInsightRequest(BaseModel):
    """Row context for diagnostic AI insight generation (Fix #7)."""

    metric_name: str
    category: str
    lob: str = "Credit Card"
    period_label: str = ""
    assumed_value: float
    actual_value: float
    unit: str = ""
    variance_pct: float = 0.0
    ni_impact_usd: float = 0.0
    variance_comment: str = ""
    ai_recommendation: str = ""  # fallback canned text


class BridgeInsightResponse(BaseModel):
    insight: str
    model: str = ""
    latency_ms: int = 0
    source: Literal["agent", "fmapi", "fallback"] = "fallback"


class ChannelRecRequest(BaseModel):
    """Single channel alert context for AI rec generation (Fix #9)."""

    channel: str
    severity: Literal["critical", "warning", "watch"]
    title: str
    body: str
    rule_id: str = ""
    rule_threshold: str = ""
    canned_action: str = ""


class ChannelRecResponse(BaseModel):
    action: str
    model: str = ""
    latency_ms: int = 0
    source: Literal["agent", "fmapi", "fallback"] = "fallback"
