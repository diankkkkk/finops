from databricks.sdk.service.iam import User as UserOut
from fastapi import HTTPException

from .core import Dependencies, create_router
from .fpa_facade import get_fpa_facade
from .asset_catalog import asset_catalog
from .models import (
    AiRecommendationOut,
    AsOfOut,
    AssetOut,
    AssumptionCategory,
    AssumptionCreate,
    AssumptionOut,
    BridgeInsightRequest,
    BridgeInsightResponse,
    BridgeStepOut,
    BridgeTalkTrackRequest,
    BridgeTalkTrackResponse,
    PerformanceExecSummaryRequest,
    PerformanceExecSummaryResponse,
    ChannelAlertOut,
    ChannelFunnelOut,
    ChannelRecRequest,
    ChannelRecResponse,
    CommitteeChatRequest,
    CommitteeChatResponse,
    ForecastWhyRequest,
    ForecastWhyResponse,
    GenieChatRequest,
    GenieChatResponse,
    DashboardSummaryOut,
    ForecastKpiOut,
    ForecastRecomputeBody,
    InteractionLogOut,
    KeyAssumptionBridgeOut,
    LockBody,
    PerformanceMetricOut,
    PnlLineOut,
    VersionOut,
)

router = create_router()


@router.get("/version", response_model=VersionOut, operation_id="version")
async def version():
    return VersionOut.from_metadata()


@router.get("/fpa/as-of", response_model=AsOfOut, operation_id="fpaAsOf")
def fpa_as_of(
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    """Canonical as-of period for the whole app (Fix #2 — eliminates 4-clock confusion)."""
    return get_fpa_facade(config, ws).as_of()


@router.get("/current-user", response_model=UserOut, operation_id="currentUser")
def me(user_ws: Dependencies.UserClient):
    return user_ws.current_user.me()


@router.get(
    "/fpa/summary",
    response_model=DashboardSummaryOut,
    operation_id="fpaSummary",
)
def fp_a_summary(
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    return get_fpa_facade(config, ws).dashboard_summary()


@router.get(
    "/fpa/assumptions",
    response_model=list[AssumptionOut],
    operation_id="listAssumptions",
)
def list_assumptions(
    config: Dependencies.Config,
    ws: Dependencies.Client,
    lob: str | None = None,
    locked: bool | None = None,
    category: AssumptionCategory | None = None,
):
    return get_fpa_facade(config, ws).list_assumptions(lob, locked, category)


@router.post(
    "/fpa/assumptions",
    response_model=AssumptionOut,
    operation_id="createAssumption",
)
def create_assumption(
    body: AssumptionCreate,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    return get_fpa_facade(config, ws).create_assumption(body)


@router.post(
    "/fpa/assumptions/{assumption_id}/lock",
    response_model=AssumptionOut,
    operation_id="lockAssumption",
)
def lock_assumption(
    assumption_id: str,
    body: LockBody,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    try:
        return get_fpa_facade(config, ws).lock_assumption(assumption_id, body.actor_name)
    except KeyError:
        raise HTTPException(status_code=404, detail="Assumption not found")


@router.post(
    "/fpa/assumptions/{assumption_id}/unlock",
    response_model=AssumptionOut,
    operation_id="unlockAssumption",
)
def unlock_assumption(
    assumption_id: str,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    try:
        return get_fpa_facade(config, ws).unlock_assumption(assumption_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Assumption not found")


@router.get(
    "/fpa/performance",
    response_model=list[PerformanceMetricOut],
    operation_id="listPerformance",
)
def list_performance(
    config: Dependencies.Config,
    ws: Dependencies.Client,
    lob: str | None = None,
):
    return get_fpa_facade(config, ws).list_performance(lob)


@router.get(
    "/fpa/forecast_outputs",
    response_model=list[ForecastKpiOut],
    operation_id="listForecastOutputs",
)
def list_forecast_outputs(
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    return get_fpa_facade(config, ws).forecast_kpis()


@router.post(
    "/fpa/forecast/recompute",
    response_model=list[ForecastKpiOut],
    operation_id="recomputeForecast",
)
def recompute_forecast(
    body: ForecastRecomputeBody,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    """Slider-driven scenario recompute (demo-grade linear sensitivity)."""
    return get_fpa_facade(config, ws).forecast_recompute(body.overrides)


@router.get(
    "/fpa/pnl_lines",
    response_model=list[PnlLineOut],
    operation_id="listPnlLines",
)
def list_pnl_lines(
    config: Dependencies.Config,
    ws: Dependencies.Client,
    lob: str | None = None,
):
    return get_fpa_facade(config, ws).pnl_lines(lob)


@router.get(
    "/fpa/key_assumption_bridge",
    response_model=list[KeyAssumptionBridgeOut],
    operation_id="listKeyAssumptionBridge",
)
def list_key_assumption_bridge(
    config: Dependencies.Config,
    ws: Dependencies.Client,
    lob: str | None = None,
):
    return get_fpa_facade(config, ws).key_assumption_bridge(lob)


@router.get(
    "/fpa/channel_funnel",
    response_model=list[ChannelFunnelOut],
    operation_id="listChannelFunnel",
)
def list_channel_funnel(
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    return get_fpa_facade(config, ws).channel_funnel()


@router.get(
    "/fpa/channel_alerts",
    response_model=list[ChannelAlertOut],
    operation_id="listChannelAlerts",
)
def list_channel_alerts(
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    return get_fpa_facade(config, ws).channel_alerts()


@router.get(
    "/fpa/interaction_log",
    response_model=list[InteractionLogOut],
    operation_id="listInteractionLog",
)
def list_interaction_log(
    config: Dependencies.Config,
    ws: Dependencies.Client,
    limit: int = 200,
):
    """Audit trail of assumption creates, locks, and unlocks (UC `app_interaction_log` or in-memory)."""
    return get_fpa_facade(config, ws).interaction_log(limit)


@router.post(
    "/fpa/ai/recommend-action/{assumption_id}",
    response_model=AiRecommendationOut,
    operation_id="aiRecommendAction",
)
def ai_recommend_action(
    assumption_id: str,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    """FMAPI-backed AI Recommended Action for a given assumption (Fix #4)."""
    return get_fpa_facade(config, ws).ai_recommend_action(assumption_id)


@router.post(
    "/fpa/ai/committee-chat",
    response_model=CommitteeChatResponse,
    operation_id="aiCommitteeChat",
)
def ai_committee_chat(
    body: CommitteeChatRequest,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    """FMAPI-backed Committee & Genie discussion chat (Fix #4)."""
    return get_fpa_facade(config, ws).ai_committee_chat(body.message, body.context)


@router.post(
    "/fpa/ai/forecast-why",
    response_model=ForecastWhyResponse,
    operation_id="aiForecastWhy",
)
def ai_forecast_why(
    body: ForecastWhyRequest,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    """Batch LLM-generated WHY for the Forecast Output Panel rows.

    Lives only on the Assumption Workspace today. One FMAPI call covers every visible
    KPI so the model can write coherent commentary across the row set. The frontend
    overlays the returned strings onto each row in Live UC mode and falls back to the
    seed `fallback_why` if FMAPI is unavailable.
    """
    from .llm_client import FmapiClient

    client = FmapiClient(ws)
    payload = [r.model_dump() for r in body.rows]
    result = client.forecast_variance_why(payload)
    return ForecastWhyResponse(**result)


@router.post(
    "/fpa/ai/genie-chat",
    response_model=GenieChatResponse,
    operation_id="aiGenieChat",
)
def ai_genie_chat(
    body: GenieChatRequest,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    """Live Genie-space chat — used by the in-app chat docks in Live UC mode.

    Mirrors the Demo chat UI (composer + threaded transcript) but routes each turn
    through the configured Databricks Genie space (`asset_catalog.GENIE_SPACE_ID`).
    The first message starts a new conversation; subsequent messages thread through
    `conversation_id` so Genie maintains context.
    """
    from .asset_catalog import GENIE_SPACE_ID
    from .genie_client import GenieClient

    client = GenieClient(ws, GENIE_SPACE_ID)
    result = client.ask(body.message, conversation_id=body.conversation_id)
    return GenieChatResponse(**result)


@router.get(
    "/fpa/bridge/waterfall",
    response_model=list[BridgeStepOut],
    operation_id="bridgeWaterfall",
)
def bridge_waterfall(
    config: Dependencies.Config,
    ws: Dependencies.Client,
    kpi: str = "Net income ($)",
):
    """Waterfall bridge: Plan baseline → +/- driver buckets → Actual (Fix #5)."""
    return get_fpa_facade(config, ws).bridge_waterfall(kpi)


@router.post(
    "/fpa/ai/performance-exec-summary",
    response_model=PerformanceExecSummaryResponse,
    operation_id="aiPerformanceExecSummary",
)
def ai_performance_exec_summary(
    body: PerformanceExecSummaryRequest,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    """FMAPI-generated 2-sentence exec summary for the Performance page KPI strip."""
    from .llm_client import FmapiClient

    client = FmapiClient(ws)
    result = client.performance_exec_summary(body.period_label, body.kpis)
    return PerformanceExecSummaryResponse(**result)


@router.post(
    "/fpa/ai/bridge-talk-track",
    response_model=BridgeTalkTrackResponse,
    operation_id="aiBridgeTalkTrack",
)
def ai_bridge_talk_track(
    body: BridgeTalkTrackRequest,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    """FMAPI-generated CFO talk-track paragraph for a waterfall bridge.

    Frontend sends the rendered bridge rows; one Claude call returns a 2-4 sentence
    CFO-ready paragraph diagnosing the variance. Falls back to a deterministic
    template in the UI if FMAPI is unavailable.
    """
    from .llm_client import FmapiClient

    client = FmapiClient(ws)
    steps = [s.model_dump() for s in body.steps]
    result = client.bridge_talk_track(body.kpi, steps)
    return BridgeTalkTrackResponse(**result)


@router.get(
    "/fpa/asset-catalog",
    response_model=dict[str, list[AssetOut]],
    operation_id="fpaAssetCatalog",
)
def fpa_asset_catalog():
    """Asset deep-link map for Live UC pills (Fix #6).

    Returns {section_id: [{name, type, url, description}]} so the frontend can render
    pills that link to the underlying Databricks asset (UC table, Genie space,
    Model Serving endpoint, etc.) for each rendered surface.

    Only consumed when the app is in LIVE UC mode — DEMO mode hides the pills.
    """
    out = {}
    for k, assets in asset_catalog().items():
        out[k] = [AssetOut(**a.model_dump()) for a in assets]
    return out


@router.post(
    "/fpa/ai/bridge-insight",
    response_model=BridgeInsightResponse,
    operation_id="bridgeInsight",
)
def bridge_insight(
    body: BridgeInsightRequest,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    """Generate the diagnostic 'AI insight' (column 3) for a single bridge row.

    Direct FMAPI call to databricks-claude-sonnet-4-5.
    """
    from .llm_client import FmapiClient

    client = FmapiClient(ws)
    result = client.bridge_insight(body.model_dump())
    return BridgeInsightResponse(**result)


@router.post(
    "/fpa/ai/channel-rec",
    response_model=ChannelRecResponse,
    operation_id="channelRec",
)
def channel_rec(
    body: ChannelRecRequest,
    config: Dependencies.Config,
    ws: Dependencies.Client,
):
    """Generate the AI recommended-action for ONE channel alert.

    Detection is rule-based (Lakeflow pipeline). This endpoint only generates the
    prescriptive next-step narrative — direct FMAPI call.
    """
    from .llm_client import FmapiClient

    client = FmapiClient(ws)
    result = client.channel_rec(body.model_dump())
    return ChannelRecResponse(**result)
