"""Routes FP&A reads/writes to Unity Catalog or offline fixtures based on AppConfig."""

from __future__ import annotations

from typing import Any

from databricks.sdk import WorkspaceClient

from .core._config import AppConfig, logger
from .demo_store import store as memory_store
from .models import (
    AsOfOut,
    AssumptionCategory,
    AssumptionCreate,
    AssumptionOut,
    ChannelAlertOut,
    ChannelFunnelOut,
    DashboardSummaryOut,
    ForecastKpiOut,
    InteractionEventType,
    InteractionLogOut,
    KeyAssumptionBridgeOut,
    PerformanceMetricOut,
    PnlLineOut,
)
from .offline_fixtures import (
    apply_assumption_overrides,
    channel_alerts as fx_channel_alerts,
    channel_funnel as fx_channel_funnel,
    forecast_kpis as fx_forecast_kpis,
    key_assumption_bridge as fx_key_bridge,
    pnl_lines as fx_pnl_lines,
)
from .uc_backend import UcFpaBackend


class FpaFacade:
    def __init__(self, config: AppConfig, ws: WorkspaceClient):
        self.config = config
        self.ws = ws
        self._uc: UcFpaBackend | None = None
        if config.use_uc and config.warehouse_id:
            self._uc = UcFpaBackend(ws, config)

    def _try_uc(self):
        return self._uc is not None

    def _fallback_ok(self) -> bool:
        return self.config.uc_fallback_to_memory

    def as_of(self) -> AsOfOut:
        """Single as-of period anchor (Fix #2). Reads UC dim_as_of if available, else fixture."""
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                row = uc.read_as_of()
                if row:
                    return row
            except Exception as e:
                logger.warning("UC dim_as_of read failed (using fixture): %s", e)
        # Fixture default — matches dim_as_of seed row.
        return AsOfOut(
            as_of_date="2026-05-15",
            current_period_label="May MTD",
            fiscal_year="FY2026",
            fiscal_period="May",
            week_start="2026-05-04",
        )

    def _record_interaction(
        self,
        event_type: InteractionEventType,
        assumption_id: str,
        actor_name: str | None,
        payload: dict[str, Any],
    ) -> None:
        """Mirror in memory (always) and append to UC when configured (best-effort)."""
        memory_store.record_interaction(event_type, assumption_id, actor_name or "", payload)
        if not self._try_uc():
            return
        uc = self._uc
        assert uc is not None
        try:
            uc.append_interaction_log(event_type, assumption_id, actor_name, payload)
        except Exception as e:
            logger.warning("UC interaction log insert failed (grant DDL on app_interaction_log?): %s", e)

    def list_assumptions(
        self,
        lob: str | None,
        locked: bool | None,
        category: AssumptionCategory | None,
    ) -> list[AssumptionOut]:
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                rows = uc.list_assumptions(lob, locked, category)
            except Exception as e:
                logger.warning("UC assumptions read failed: %s", e)
                if self._fallback_ok():
                    rows = memory_store.list_assumptions(lob, locked, category)
                else:
                    raise
        else:
            rows = memory_store.list_assumptions(lob, locked, category)
        # Round 2: enrich UC-backed rows with seed-only fields (plan_value_num,
        # forecast_value_num, variance_why_plan, ai_recommended_action) when the UC
        # `assumption_register` table does not yet carry those columns. Match by
        # (lob, metric_name).
        return self._enrich_assumptions(rows)

    def _enrich_assumptions(self, rows: list[AssumptionOut]) -> list[AssumptionOut]:
        from .assumption_seed import demo_assumption_rows

        seed_index: dict[tuple[str, str], dict] = {}
        for s in demo_assumption_rows():
            key = (str(s.get("lob") or "").lower(), str(s.get("metric_name") or "").lower())
            seed_index[key] = s
        enriched: list[AssumptionOut] = []
        for r in rows:
            seed = seed_index.get((r.lob.lower(), r.metric_name.lower()))
            if not seed:
                enriched.append(r)
                continue
            updates: dict = {}
            for fld in (
                "plan_value_num",
                "forecast_value_num",
                "variance_why_plan",
                "variance_why_forecast",
                "ai_recommended_action",
            ):
                if getattr(r, fld) is None and seed.get(fld) is not None:
                    updates[fld] = seed.get(fld)
            enriched.append(r.model_copy(update=updates) if updates else r)
        return enriched

    def create_assumption(self, body: AssumptionCreate) -> AssumptionOut:
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                out = uc.create_assumption(body)
                self._record_interaction(
                    "assumption_created",
                    out.id,
                    body.submitted_by,
                    body.model_dump(mode="json"),
                )
                return out
            except Exception as e:
                logger.warning("UC assumption create failed: %s", e)
                if self._fallback_ok():
                    out = memory_store.create_assumption(body)
                    self._record_interaction(
                        "assumption_created",
                        out.id,
                        body.submitted_by,
                        body.model_dump(mode="json"),
                    )
                    return out
                raise
        out = memory_store.create_assumption(body)
        self._record_interaction(
            "assumption_created",
            out.id,
            body.submitted_by,
            body.model_dump(mode="json"),
        )
        return out

    def lock_assumption(self, assumption_id: str, actor_name: str) -> AssumptionOut:
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                out = uc.lock_assumption(assumption_id, actor_name)
                self._record_interaction(
                    "assumption_locked",
                    assumption_id,
                    actor_name,
                    {"actor_name": actor_name},
                )
                return out
            except Exception as e:
                logger.warning("UC lock failed: %s", e)
                if self._fallback_ok():
                    out = memory_store.lock_assumption(assumption_id, actor_name)
                    self._record_interaction(
                        "assumption_locked",
                        assumption_id,
                        actor_name,
                        {"actor_name": actor_name},
                    )
                    return out
                raise
        out = memory_store.lock_assumption(assumption_id, actor_name)
        self._record_interaction(
            "assumption_locked",
            assumption_id,
            actor_name,
            {"actor_name": actor_name},
        )
        return out

    def unlock_assumption(self, assumption_id: str) -> AssumptionOut:
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                out = uc.unlock_assumption(assumption_id)
                self._record_interaction("assumption_unlocked", assumption_id, None, {})
                return out
            except Exception as e:
                logger.warning("UC unlock failed: %s", e)
                if self._fallback_ok():
                    out = memory_store.unlock_assumption(assumption_id)
                    self._record_interaction("assumption_unlocked", assumption_id, None, {})
                    return out
                raise
        out = memory_store.unlock_assumption(assumption_id)
        self._record_interaction("assumption_unlocked", assumption_id, None, {})
        return out

    def list_performance(self, lob: str | None) -> list[PerformanceMetricOut]:
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                return uc.list_performance(lob)
            except Exception as e:
                logger.warning("UC performance read failed: %s", e)
                if self._fallback_ok():
                    return memory_store.list_performance(lob)
                raise
        return memory_store.list_performance(lob)

    def dashboard_summary(self) -> DashboardSummaryOut:
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                return uc.dashboard_summary()
            except Exception as e:
                logger.warning("UC summary failed: %s", e)
                if self._fallback_ok():
                    return memory_store.dashboard_summary()
                raise
        return memory_store.dashboard_summary()

    def forecast_kpis(self) -> list[ForecastKpiOut]:
        rows: list[ForecastKpiOut] = []
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                rows = uc.forecast_kpis()
            except Exception as e:
                logger.warning("UC forecast KPIs failed: %s", e)
                if self._fallback_ok():
                    rows = fx_forecast_kpis()
                else:
                    raise
        else:
            rows = fx_forecast_kpis()
        # Round 2 augment: ensure NIM % and Provision rows exist even when UC
        # serves the legacy 10-row baseline. Fixture rows are merged by name.
        existing = {r.kpi_name for r in rows}
        for fx in fx_forecast_kpis():
            if fx.kpi_name not in existing:
                rows.append(fx)
        rows.sort(key=lambda r: r.display_order)
        # Live UC: overlay model-driven NCO/Provision/Net income from the registered
        # forecast model's latest prediction (emitted by `fpa-bank-nco-forecast-refresh`).
        rows = self._overlay_nco_model(rows)
        return rows

    # ------------------------------------------------------------------ #
    # NCO-model integration (Live UC)
    # ------------------------------------------------------------------ #

    # ---------- 5-model routing ----------
    #
    # Each spec describes one specialty model: its serving endpoint, the ordered list
    # of features the model expects, an ordered list of (output_index, kpi_name) tuples
    # for assigning predictions back to KPI rows, and a mapping of assumption
    # metric_names → feature names so slider moves route to the right model(s).
    _MODEL_REGISTRY: list[dict[str, Any]] = [
        {
            "name": "nco_forecast",
            "endpoint": "fpa-bank-nco-forecast",
            "features": ["unemployment_pct", "gdp_growth_pct", "cof_pct", "roll_rate_pct", "balances_usd", "active_accounts"],
            "outputs": [(0, "Losses / NCO ($)"), (1, "Provision ($)"), (2, "Net income ($)")],
            "feature_routes": {
                "Unemployment rate": "unemployment_pct",
                "GDP growth": "gdp_growth_pct",
                "Cost of funds (COF)": "cof_pct",
                "Roll rates (current → 30+ DPD)": "roll_rate_pct",
                "Balances / receivables ($)": "balances_usd",
                "Active accounts": "active_accounts",
            },
        },
        {
            "name": "nim_forecast",
            "endpoint": "fpa-bank-nim-forecast",
            "features": ["balances_usd", "fed_funds_pct", "cof_pct", "asset_yield_pct", "ftp_pool_pct", "deposit_beta_pct"],
            "outputs": [(0, "Interest income ($)"), (1, "Interest expense / COF ($)"), (2, "NIM %")],
            "feature_routes": {
                "Balances / receivables ($)": "balances_usd",
                "Benchmark interest rate (Fed path)": "fed_funds_pct",
                "Cost of funds (COF)": "cof_pct",
                "FTP (transfer pricing) — card receivables": "ftp_pool_pct",
                "Deposit beta assumptions": "deposit_beta_pct",
            },
        },
        {
            "name": "acquisition_forecast",
            "endpoint": "fpa-bank-acquisition-forecast",
            "features": ["marketing_spend_usd", "blended_cpa_usd", "conversion_rate_pct", "attrition_rate_pct", "unemployment_pct"],
            "outputs": [(0, "Active accounts"), (1, "Balances / receivables ($)")],
            "feature_routes": {
                "Unemployment rate": "unemployment_pct",
                "Attrition rate": "attrition_rate_pct",
                "New accounts (portfolio-level)": "blended_cpa_usd",
                "Activation rate (new accounts)": "conversion_rate_pct",
            },
        },
        {
            "name": "spend_forecast",
            "endpoint": "fpa-bank-spend-forecast",
            "features": ["active_accounts", "gdp_growth_pct", "dpi_growth_pct", "interchange_bps", "fee_yield_bps", "balances_usd"],
            "outputs": [(0, "Purchase volume ($)"), (1, "Interchange income ($)"), (2, "Other fee income ($)")],
            "feature_routes": {
                "Active accounts": "active_accounts",
                "GDP growth": "gdp_growth_pct",
                "Disposable personal income (DPI)": "dpi_growth_pct",
                "Spend per active account": "interchange_bps",
                "Interchange rate (effective)": "interchange_bps",
                "Balances / receivables ($)": "balances_usd",
            },
        },
        {
            "name": "rewards_forecast",
            "endpoint": "fpa-bank-rewards-forecast",
            "features": ["purchase_volume_usd", "points_accrual_cpp", "partner_trueup_rate"],
            "outputs": [(0, "Rewards expense ($)")],
            "feature_routes": {
                "Rewards expense (contra revenue)": "points_accrual_cpp",
            },
        },
    ]

    # Sensible centroid feature values used as defaults when no override is supplied.
    # Pulled from the training panel centroids so model predictions land near plan.
    _BASELINE_FEATURES: dict[str, float] = {
        "unemployment_pct": 4.1,
        "gdp_growth_pct": 2.4,
        "fed_funds_pct": 5.25,
        "cof_pct": 5.75,
        "roll_rate_pct": 1.5,
        "dpi_growth_pct": 2.4,
        "balances_usd": 90_000_000_000.0,
        "active_accounts": 37_500_000.0,
        "marketing_spend_usd": 178_000_000.0,
        "blended_cpa_usd": 220.0,
        "conversion_rate_pct": 6.8,
        "attrition_rate_pct": 0.45,
        "asset_yield_pct": 8.4,
        "ftp_pool_pct": 4.9,
        "deposit_beta_pct": 54.0,
        "purchase_volume_usd": 4_125_000_000.0,
        "interchange_bps": 178.0,
        "fee_yield_bps": 26.0,
        "points_accrual_cpp": 1.12,
        "partner_trueup_rate": 1.05,
    }

    def _overrides_to_features(
        self, overrides: dict[str, float], lookup: dict[str, dict]
    ) -> dict[str, float]:
        """Translate assumption-id → new-value overrides into the model feature space.

        A single slider may feed multiple models (e.g., Unemployment → NCO + Acquisition).
        Walks every model's feature_routes and assigns the new value to the first matching
        feature it finds for each assumption.
        """
        feats: dict[str, float] = {}
        for aid, new_val in overrides.items():
            info = lookup.get(aid)
            if not info:
                continue
            metric = str(info.get("metric_name") or "")
            for spec in self._MODEL_REGISTRY:
                feat = spec["feature_routes"].get(metric)
                if feat:
                    feats[feat] = float(new_val)
        return feats

    def _score_all_models(self, features: dict[str, float]) -> dict[str, dict[str, Any]]:
        """Call every registered serving endpoint in parallel with the same feature
        dict (each model picks its own subset). Returns a map of
        {kpi_name: {"value": float, "endpoint": str, "model": str}}.
        """
        from concurrent.futures import ThreadPoolExecutor

        if not self._try_uc():
            return {}
        uc = self._uc
        assert uc is not None

        def _call(spec: dict[str, Any]) -> tuple[dict[str, Any], list[float] | None]:
            payload = {k: features[k] for k in spec["features"] if k in features}
            preds = uc.score_endpoint(spec["endpoint"], payload)
            return spec, preds

        updates: dict[str, dict[str, Any]] = {}
        with ThreadPoolExecutor(max_workers=5) as pool:
            for spec, preds in pool.map(_call, self._MODEL_REGISTRY):
                if not preds:
                    continue
                for idx, kpi_name in spec["outputs"]:
                    if idx < len(preds):
                        updates[kpi_name] = {
                            "value": float(preds[idx]),
                            "endpoint": spec["endpoint"],
                            "model": spec["name"],
                        }
        return updates

    def _overlay_all_models(
        self, rows: list[ForecastKpiOut], overrides: dict[str, float] | None = None
    ) -> list[ForecastKpiOut]:
        """Score every specialty model in parallel and overlay predictions onto matching
        KPI rows. Each row's `variance_why` is stamped with `Model-driven (predicted via
        {endpoint} serving endpoint)` so the UI can render a per-row link to the model.

        Live UC only — Demo mode returns the rows unchanged.
        """
        if not self._try_uc():
            return rows
        features = dict(self._BASELINE_FEATURES)
        if overrides:
            features.update(overrides)
        updates = self._score_all_models(features)
        if not updates:
            return rows
        out: list[ForecastKpiOut] = []
        for r in rows:
            r2 = r.model_copy()
            upd = updates.get(r.kpi_name)
            if upd is not None:
                r2.value_usd = upd["value"]
                if r2.plan_usd != 0:
                    r2.delta_pct = (r2.value_usd - r2.plan_usd) / abs(r2.plan_usd) * 100.0
                r2.variance_why = (
                    f"Model-driven (predicted via {upd['endpoint']} serving endpoint)"
                )
            out.append(r2)
        return out

    # Keep the old NCO-only entry point pointed at the new generic overlay so any
    # callsite that still uses it doesn't break. Will be removed once all callsites
    # are migrated to _overlay_all_models.
    def _overlay_nco_model(self, rows: list[ForecastKpiOut]) -> list[ForecastKpiOut]:
        return self._overlay_all_models(rows)

    def forecast_recompute(self, overrides: dict[str, float]) -> list[ForecastKpiOut]:
        """Apply slider-driven scenario overrides to the baseline KPIs.

        Demo / fallback: linear sensitivity matrix (`apply_assumption_overrides`).
        Live UC: matrix pass first as a baseline, then every one of the 5 specialty
        models is called in parallel and overlays predictions onto its assigned KPIs.
        Each model-driven row's `variance_why` carries the source endpoint so the UI
        can render a per-row link to the model behind that number.
        """
        baseline = fx_forecast_kpis()

        try:
            all_a = self.list_assumptions(None, None, None)
            lookup = {a.id: {"metric_name": a.metric_name, "value_num": a.value_num} for a in all_a}
        except Exception as e:
            logger.warning("forecast_recompute: assumption lookup failed: %s", e)
            lookup = {}

        # Matrix pass — structural baseline for any KPIs the models don't cover.
        rows = apply_assumption_overrides(baseline, overrides, lookup) if overrides else baseline

        # Model pass — each spec independently overlays its outputs onto its KPIs.
        if self._try_uc():
            feat_overrides = self._overrides_to_features(overrides, lookup) if overrides else {}
            rows = self._overlay_all_models(rows, feat_overrides)
        return rows

    def pnl_lines(self, lob: str | None) -> list[PnlLineOut]:
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                rows = uc.pnl_lines(lob)
                if rows:
                    return self._enrich_pnl(rows, lob)
                if self._fallback_ok():
                    logger.warning(
                        "UC P&L returned 0 rows (catalog may be empty); using offline fixtures"
                    )
                    return fx_pnl_lines(lob)
                return rows
            except Exception as e:
                logger.warning("UC P&L lines failed: %s", e)
                if self._fallback_ok():
                    return fx_pnl_lines(lob)
                raise
        return fx_pnl_lines(lob)

    def _enrich_pnl(self, uc_rows: list[PnlLineOut], lob: str | None) -> list[PnlLineOut]:
        """Merge UC P&L rows with fixture-only structural rows (section headers,
        Net Revenue subtotal) and overlay `plan_annual_usd` + `kind` from the fixture.
        Matching by (lob, line_item) — the fixture's `kind` (subtotal vs row) wins
        for matching rows so Net Income renders as a single subtotal line."""
        fx_rows = fx_pnl_lines(lob)
        fx_by_key: dict[tuple[str, str], PnlLineOut] = {}
        for r in fx_rows:
            if r.kind in ("row", "subtotal"):
                fx_by_key[(r.lob.lower(), r.line_item.lower())] = r
        merged: list[PnlLineOut] = []
        seen_keys: set[tuple[str, str]] = set()
        for r in uc_rows:
            key = (r.lob.lower(), r.line_item.lower())
            seen_keys.add(key)
            fx_match = fx_by_key.get(key)
            if fx_match:
                updates = {}
                if r.plan_annual_usd == 0 and fx_match.plan_annual_usd != 0:
                    updates["plan_annual_usd"] = fx_match.plan_annual_usd
                if r.kind == "row" and fx_match.kind != "row":
                    updates["kind"] = fx_match.kind
                merged.append(r.model_copy(update=updates) if updates else r)
            else:
                merged.append(r)
        # Append fixture-only structural rows that the UC table does not carry
        # (section_header, plus any subtotal/row rows missing from UC).
        for fx in fx_rows:
            key = (fx.lob.lower(), fx.line_item.lower())
            if fx.kind == "section_header":
                merged.append(fx)
            elif key not in seen_keys:
                merged.append(fx)
        merged.sort(key=lambda r: r.display_order)
        return merged

    def key_assumption_bridge(self, lob: str | None) -> list[KeyAssumptionBridgeOut]:
        """Always serve the curated bridge from fixtures.

        The bridge view is a demo-curated story (locked-vs-actual + WHY + AI action per
        assumption). UC's `gold.key_assumption_bridge` table holds an older 4-row subset;
        the fixture covers every assumption in the workspace (Macro / Treasury / Portfolio
        / Marketing / Loss). Driving from fixture keeps the demo narrative consistent and
        avoids a UC schema migration just to refresh demo copy.
        """
        return fx_key_bridge(lob)

    def channel_funnel(self) -> list[ChannelFunnelOut]:
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                return uc.channel_funnel()
            except Exception as e:
                logger.warning("UC channel funnel failed: %s", e)
                if self._fallback_ok():
                    return fx_channel_funnel()
                raise
        return fx_channel_funnel()

    def channel_alerts(self) -> list[ChannelAlertOut]:
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                return uc.channel_alerts()
            except Exception as e:
                logger.warning("UC channel alerts failed: %s", e)
                if self._fallback_ok():
                    return fx_channel_alerts()
                raise
        return fx_channel_alerts()

    def interaction_log(self, limit: int = 200) -> list[InteractionLogOut]:
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                return uc.list_interaction_log(limit)
            except Exception as e:
                logger.warning("UC interaction log read failed: %s", e)
                if self._fallback_ok():
                    return memory_store.list_interactions(limit)
                raise
        return memory_store.list_interactions(limit)

    # =========================================================================
    # Fix #5 — Waterfall bridge
    # =========================================================================

    def bridge_waterfall(self, kpi: str = "Net income ($)") -> list:
        """Read bridge_contributions from UC; fall back to in-memory fixture."""
        from .models import BridgeStepOut

        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                from .sql_exec import run_sql_json_rows, sql_string

                sql = f"""
                SELECT step_label, step_kind, contribution_usd, driver_detail, display_order
                FROM {uc.cat}.gold.v_bridge_waterfall
                WHERE kpi_name = {sql_string(kpi)}
                ORDER BY display_order
                """
                rows = run_sql_json_rows(uc.ws, warehouse_id=uc.wh, statement=sql)
                if rows:
                    return [
                        BridgeStepOut(
                            step_label=str(r.get("step_label") or ""),
                            step_kind=str(r.get("step_kind") or "delta"),  # type: ignore[arg-type]
                            contribution_usd=float(r.get("contribution_usd") or 0),
                            driver_detail=str(r.get("driver_detail") or ""),
                            display_order=int(r.get("display_order") or 0),
                        )
                        for r in rows
                    ]
            except Exception as e:
                logger.warning("UC bridge_waterfall read failed: %s", e)
        # Fixture (matches the UC seed in infra/fpa_demo/11_bridge.sql)
        # Driver-bucketed waterfall: names specific drivers, not FP&A taxonomy.
        return [
            BridgeStepOut(step_label="Plan",                               step_kind="baseline", contribution_usd=117_000_000, driver_detail="Annual budget / 12 = $117M MTD. Net Revenue $625M − OpEx $267M − Risk $241M.", display_order=1),
            BridgeStepOut(step_label="Rate-driven revenue lift",           step_kind="delta",    contribution_usd=10_000_000,  driver_detail="Interest income +$5M (yield up 10bps) + Interchange +$3M + Fee income +$2M. Premium-mix and travel-MCC tailwind on the revenue side.", display_order=2),
            BridgeStepOut(step_label="Rewards & COF (deposit beta shock)", step_kind="delta",    contribution_usd=-12_000_000, driver_detail="Rewards accrual −$6M (holiday partner true-up) + COF −$6M (competitor CD reset moved market beta). Largest single bucket of variance.", display_order=3),
            BridgeStepOut(step_label="Marketing CPA drift",                step_kind="delta",    contribution_usd=-3_000_000,  driver_detail="Digital SEM premium-SKU bid inflation; channel funnel −9% vs plan. SEM-cohort issue, not a structural marketing cost change.", display_order=4),
            BridgeStepOut(step_label="Risk (NCO + Fraud)",                 step_kind="delta",    contribution_usd=-4_000_000,  driver_detail="NCO −$3M (thin-file vintage migration) + Fraud −$1M (first-party scams in 2 metros). Cohort-specific, not systemic.", display_order=5),
            BridgeStepOut(step_label="CECL provision release",             step_kind="delta",    contribution_usd=3_000_000,   driver_detail="Provision $79M actual vs $82M plan — $3M release as late-vintage roll rates came within tolerance.", display_order=6),
            BridgeStepOut(step_label="Actual",                             step_kind="final",    contribution_usd=111_000_000, driver_detail="Net Revenue $623M − OpEx $270M − Risk $242M = $111M MTD (−5.13% vs plan).", display_order=99),
        ]

    # =========================================================================
    # Fix #4 — Real Genie + FMAPI integration
    # =========================================================================

    @staticmethod
    def _append_ai_log_via_uc(
        uc,
        *,
        assumption_id: str,
        model_endpoint: str,
        source: str,
        urgency: str,
        action: str,
        reasoning: str,
        latency_ms: int,
    ) -> None:
        """Insert a row into fpa_demo_v2.gold.ai_recommendation_log via the UC backend."""
        import uuid

        from .sql_exec import run_sql_exec, sql_string

        eid = str(uuid.uuid4())
        ins = f"""
        INSERT INTO {uc.cat}.gold.ai_recommendation_log
        (id, invoked_at, assumption_id, model_endpoint, source, urgency, action, reasoning, latency_ms, persona)
        VALUES (
          {sql_string(eid)},
          current_timestamp(),
          {sql_string(assumption_id)},
          {sql_string(model_endpoint)},
          {sql_string(source)},
          {sql_string(urgency)},
          {sql_string(action)},
          {sql_string(reasoning)},
          {int(latency_ms)},
          {sql_string("")}
        )
        """
        run_sql_exec(uc.ws, warehouse_id=uc.wh, statement=ins, catalog=uc.cat, schema="gold")

    def ai_recommend_action(self, assumption_id: str):
        """FMAPI-backed recommended action for a single assumption."""
        from .llm_client import FmapiClient
        from .models import AiRecommendationOut

        # Look up assumption context — iterate the full list and match by ID.
        assumption_ctx: dict[str, Any] = {}
        try:
            for row in self.list_assumptions(None, None, None):
                if row.id == assumption_id:
                    assumption_ctx = {
                        "metric_name": row.metric_name,
                        "category": row.category,
                        "lob": row.lob,
                        "value_num": row.value_num,
                        "unit": row.unit,
                        "rationale": row.rationale,
                        "plan_value_num": getattr(row, "plan_value_num", None),
                        "forecast_value_num": getattr(row, "forecast_value_num", None),
                        "variance_why_plan": getattr(row, "variance_why_plan", None),
                        "ai_recommended_action": getattr(row, "ai_recommended_action", None),
                    }
                    break
        except Exception as e:
            logger.warning("Failed to load assumption %s for AI recommend: %s", assumption_id, e)

        if not assumption_ctx:
            return AiRecommendationOut(
                action="(assumption not found)",
                urgency="low",
                reasoning="",
                model="",
                latency_ms=0,
                source="fallback",
            )

        client = FmapiClient(self.ws)
        result = client.recommend_action(assumption_ctx)

        # Best-effort UC audit log
        if self._try_uc():
            uc = self._uc
            assert uc is not None
            try:
                self._append_ai_log_via_uc(
                    uc,
                    assumption_id=assumption_id,
                    model_endpoint=result.get("model", ""),
                    source=result.get("source", "fallback"),
                    urgency=result.get("urgency", "medium"),
                    action=result.get("action", ""),
                    reasoning=result.get("reasoning", ""),
                    latency_ms=int(result.get("latency_ms", 0)),
                )
            except Exception as e:
                logger.warning("UC ai_recommendation_log insert failed: %s", e)

        return AiRecommendationOut(**result)

    def ai_committee_chat(self, message: str, context: str = ""):
        """FMAPI-backed Committee & Genie discussion."""
        from .llm_client import FmapiClient
        from .models import CommitteeChatResponse

        # Inject canonical as-of + Net Income summary into context so the model is grounded.
        try:
            as_of = self.as_of()
            ctx_lines = [
                f"As of: {as_of.as_of_date} ({as_of.current_period_label})",
                f"Fiscal: {as_of.fiscal_year} / {as_of.fiscal_period}",
            ]
            # Net Income summary from forecast KPIs
            for k in self.forecast_kpis():
                if k.kpi_name == "Net income ($)":
                    ctx_lines.append(
                        f"Net Income: actual ${k.value_usd:,.0f} / plan ${k.plan_usd:,.0f} / forecast ${k.forecast_usd:,.0f} ({k.delta_pct:+.2f}% vs plan)"
                    )
                    break
            context = (context + "\n" + "\n".join(ctx_lines)).strip()
        except Exception:
            pass

        client = FmapiClient(self.ws)
        result = client.committee_chat(message, context)
        return CommitteeChatResponse(**result)


def get_fpa_facade(config: AppConfig, ws: WorkspaceClient) -> FpaFacade:
    return FpaFacade(config, ws)
