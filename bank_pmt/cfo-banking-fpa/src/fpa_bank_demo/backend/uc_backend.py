"""Unity Catalog reads/writes for `fpa_demo` gold tables (SQL warehouse)."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from typing import Any, Literal, cast

from databricks.sdk import WorkspaceClient

from .core._config import AppConfig
from .models import (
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
from .sql_exec import run_sql_exec, run_sql_json_rows, sql_string


def _as_category(s: str) -> AssumptionCategory:
    if s in ("Macro", "Treasury", "Portfolio", "Loss", "Marketing"):
        return cast(AssumptionCategory, s)
    return "Portfolio"


def _as_team(s: str) -> Literal["Marketing", "Treasury", "Product", "FP&A", "Risk"]:
    if s in ("Marketing", "Treasury", "Product", "FP&A", "Risk"):
        return cast(Literal["Marketing", "Treasury", "Product", "FP&A", "Risk"], s)
    return "FP&A"


def _as_perf_status(s: str) -> Literal["on_track", "soft", "critical"]:
    x = s.lower()
    if x in ("on_track", "soft", "critical"):
        return cast(Literal["on_track", "soft", "critical"], x)
    return "on_track"


def _as_alert_severity(s: str) -> Literal["critical", "warning", "watch"]:
    x = s.lower()
    if x in ("critical", "warning", "watch"):
        return cast(Literal["critical", "warning", "watch"], x)
    return "watch"


def _parse_dt(val: Any) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.astimezone(UTC) if val.tzinfo else val.replace(tzinfo=UTC)
    s = str(val).strip()
    if not s or s.upper() == "NULL":
        return None
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(s.replace(" ", "T"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    except ValueError:
        return None


def _row_get_ci(row: dict[str, Any], *names: str) -> Any:
    """Read a column case-insensitively (SQL warehouse manifests may vary casing)."""
    for n in names:
        if n in row:
            return row[n]
    lower = {str(k).lower(): v for k, v in row.items()}
    for n in names:
        if n.lower() in lower:
            return lower[n.lower()]
    return None


def _parse_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    s = str(val).lower()
    return s in ("true", "1", "t", "yes")


def _split_impacts(text: str | None) -> list[str]:
    if not text:
        return []
    parts = [p.strip() for p in str(text).split(";") if p.strip()]
    if len(parts) <= 1 and text:
        parts = [p.strip() for p in str(text).split(".") if p.strip()]
    return parts


class UcFpaBackend:
    def __init__(self, ws: WorkspaceClient, config: AppConfig) -> None:
        self.ws = ws
        self.config = config
        self.wh = config.warehouse_id or ""
        self.cat = config.uc_catalog

    def read_as_of(self):
        """Read the canonical as-of period from gold.dim_as_of (Fix #2)."""
        from .models import AsOfOut

        sql = f"""
        SELECT
          CAST(as_of_date AS STRING) AS as_of_date,
          current_period_label,
          fiscal_year,
          fiscal_period,
          CAST(week_start AS STRING) AS week_start
        FROM {self.cat}.gold.dim_as_of
        ORDER BY last_updated DESC
        LIMIT 1
        """
        rows = self._q(sql)
        if not rows:
            return None
        r = rows[0]
        return AsOfOut(
            as_of_date=str(r.get("as_of_date") or "2026-05-15"),
            current_period_label=str(r.get("current_period_label") or "May MTD"),
            fiscal_year=str(r.get("fiscal_year") or "FY2026"),
            fiscal_period=str(r.get("fiscal_period") or "May"),
            week_start=str(r.get("week_start") or "2026-05-04"),
        )

    def append_interaction_log(
        self,
        event_type: InteractionEventType,
        assumption_id: str,
        actor_name: str | None,
        payload: dict[str, Any],
    ) -> None:
        """Persist a user interaction to `gold.app_interaction_log` (best-effort for callers)."""
        eid = str(uuid.uuid4())
        pj = json.dumps(payload, separators=(",", ":"), default=str)
        ins = f"""
        INSERT INTO {self.cat}.gold.app_interaction_log
        (event_id, occurred_at, event_type, assumption_id, actor_name, payload)
        VALUES (
          {sql_string(eid)},
          current_timestamp(),
          {sql_string(event_type)},
          {sql_string(assumption_id)},
          {sql_string(actor_name or "")},
          {sql_string(pj)}
        )
        """
        run_sql_exec(
            self.ws,
            warehouse_id=self.wh,
            statement=ins,
            catalog=self.cat,
            schema="gold",
        )

    def list_interaction_log(self, limit: int = 200) -> list[InteractionLogOut]:
        lim = max(1, min(int(limit), 2000))
        sql = f"""
        SELECT event_id, occurred_at, event_type, assumption_id, actor_name, payload
        FROM {self.cat}.gold.app_interaction_log
        ORDER BY occurred_at DESC
        LIMIT {lim}
        """
        rows = self._q(sql)
        out: list[InteractionLogOut] = []
        for r in rows:
            raw_pl = r.get("payload") or "{}"
            try:
                pl = json.loads(str(raw_pl)) if isinstance(raw_pl, str) else dict(raw_pl)
            except json.JSONDecodeError:
                pl = {"_raw": str(raw_pl)}
            et = str(_row_get_ci(r, "event_type", "EVENT_TYPE") or "assumption_created")
            if et not in ("assumption_created", "assumption_locked", "assumption_unlocked"):
                et = "assumption_created"
            out.append(
                InteractionLogOut(
                    event_id=str(_row_get_ci(r, "event_id", "EVENT_ID") or ""),
                    occurred_at=_parse_dt(_row_get_ci(r, "occurred_at", "OCCURRED_AT")) or datetime.now(UTC),
                    event_type=cast(InteractionEventType, et),
                    assumption_id=str(_row_get_ci(r, "assumption_id", "ASSUMPTION_ID") or ""),
                    actor_name=str(_row_get_ci(r, "actor_name", "ACTOR_NAME") or ""),
                    payload=pl if isinstance(pl, dict) else {},
                )
            )
        return out

    def _q(self, sql: str) -> list[dict[str, Any]]:
        return run_sql_json_rows(
            self.ws,
            warehouse_id=self.wh,
            statement=sql,
            catalog=self.cat,
            schema="gold",
        )

    def list_assumptions(
        self,
        lob: str | None,
        locked: bool | None,
        category: AssumptionCategory | None,
    ) -> list[AssumptionOut]:
        sql = f"SELECT * FROM {self.cat}.gold.assumption_register WHERE 1=1"
        if lob:
            sql += f" AND lower(lob) = lower({sql_string(lob)})"
        if locked is not None:
            sql += f" AND locked = {'true' if locked else 'false'}"
        if category:
            sql += f" AND category = {sql_string(category)}"
        sql += " ORDER BY submitted_at DESC"
        rows = self._q(sql)
        out: list[AssumptionOut] = []
        for r in rows:
            out.append(self._row_assumption(r))
        return out

    def _row_assumption(self, r: dict[str, Any]) -> AssumptionOut:
        cat = _as_category(str(r.get("category") or "Portfolio"))
        team = _as_team(str(r.get("contributor_team") or "FP&A"))
        return AssumptionOut(
            id=str(r["assumption_id"]),
            lob=str(r["lob"]),
            metric_name=str(r["metric_name"]),
            category=cat,
            period_label=str(r["period_label"]),
            value_num=float(r["value_num"]),
            unit=str(r["unit"]),
            rationale=str(r["rationale"]),
            submitted_by=str(r["submitted_by"]),
            contributor_team=team,
            submitted_at=_parse_dt(r.get("submitted_at")) or datetime.now(UTC),
            locked=_parse_bool(r.get("locked")),
            locked_at=_parse_dt(r.get("locked_at")),
            locked_by=r.get("locked_by") if r.get("locked_by") else None,
        )

    def create_assumption(self, body: AssumptionCreate) -> AssumptionOut:
        aid = str(uuid.uuid4())
        ins = f"""
        INSERT INTO {self.cat}.gold.assumption_register
        (assumption_id, lob, metric_name, category, period_label, value_num, unit,
         rationale, submitted_by, contributor_team, submitted_at, locked, locked_at, locked_by)
        VALUES (
          {sql_string(aid)},
          {sql_string(body.lob)},
          {sql_string(body.metric_name)},
          {sql_string(body.category)},
          {sql_string(body.period_label)},
          {body.value_num},
          {sql_string(body.unit)},
          {sql_string(body.rationale)},
          {sql_string(body.submitted_by)},
          {sql_string(body.contributor_team)},
          current_timestamp(),
          false,
          NULL,
          NULL
        )
        """
        run_sql_exec(
            self.ws,
            warehouse_id=self.wh,
            statement=ins,
            catalog=self.cat,
            schema="gold",
        )
        rows = self._q(
            f"SELECT * FROM {self.cat}.gold.assumption_register WHERE assumption_id = {sql_string(aid)}"
        )
        return self._row_assumption(rows[0])

    def lock_assumption(self, assumption_id: str, actor_name: str) -> AssumptionOut:
        sql = f"""
        UPDATE {self.cat}.gold.assumption_register
        SET locked = true,
            locked_at = current_timestamp(),
            locked_by = {sql_string(actor_name)}
        WHERE assumption_id = {sql_string(assumption_id)}
        """
        run_sql_exec(self.ws, warehouse_id=self.wh, statement=sql, catalog=self.cat, schema="gold")
        rows = self._q(
            f"SELECT * FROM {self.cat}.gold.assumption_register WHERE assumption_id = {sql_string(assumption_id)}"
        )
        if not rows:
            raise KeyError(assumption_id)
        return self._row_assumption(rows[0])

    def unlock_assumption(self, assumption_id: str) -> AssumptionOut:
        sql = f"""
        UPDATE {self.cat}.gold.assumption_register
        SET locked = false,
            locked_at = NULL,
            locked_by = NULL
        WHERE assumption_id = {sql_string(assumption_id)}
        """
        run_sql_exec(self.ws, warehouse_id=self.wh, statement=sql, catalog=self.cat, schema="gold")
        rows = self._q(
            f"SELECT * FROM {self.cat}.gold.assumption_register WHERE assumption_id = {sql_string(assumption_id)}"
        )
        if not rows:
            raise KeyError(assumption_id)
        return self._row_assumption(rows[0])

    def list_performance(self, lob: str | None) -> list[PerformanceMetricOut]:
        sql = f"SELECT * FROM {self.cat}.gold.performance_vs_forecast WHERE 1=1"
        if lob:
            sql += f" AND lower(lob) = lower({sql_string(lob)})"
        rows = self._q(sql)
        out: list[PerformanceMetricOut] = []
        for r in rows:
            fv = float(r["forecast_value"])
            av = float(r["actual_value"])
            vpc = ((av - fv) / fv * 100.0) if fv != 0 else 0.0
            st = _as_perf_status(str(r["status"]))
            out.append(
                PerformanceMetricOut(
                    lob=str(r["lob"]),
                    metric_name=str(r["metric_name"]),
                    period_label=str(r["period_label"]),
                    forecast_value=fv,
                    actual_value=av,
                    unit=str(r["unit"]),
                    variance_pct=vpc,
                    velocity_note=str(r["velocity_note"]),
                    status=st,
                    downstream_impacts=_split_impacts(
                        r.get("downstream_impact") if r.get("downstream_impact") else None
                    ),
                    recommended_action=str(_row_get_ci(r, "recommended_action", "RECOMMENDED_ACTION") or ""),
                    ai_recommendation=str(_row_get_ci(r, "ai_recommendation", "AI_RECOMMENDATION") or ""),
                )
            )
        return out

    def dashboard_summary(self) -> DashboardSummaryOut:
        assumptions = self.list_assumptions(None, None, None)
        perf = self.list_performance(None)
        return DashboardSummaryOut(
            assumption_total=len(assumptions),
            assumptions_open=sum(1 for a in assumptions if not a.locked),
            assumptions_locked=sum(1 for a in assumptions if a.locked),
            metrics_on_track=sum(1 for p in perf if p.status == "on_track"),
            metrics_soft=sum(1 for p in perf if p.status == "soft"),
            metrics_critical=sum(1 for p in perf if p.status == "critical"),
        )

    def forecast_kpis(self) -> list[ForecastKpiOut]:
        sql = f"""
        SELECT kpi_name, display_order, value_usd, plan_usd, delta_pct, as_of_date,
               forecast_usd, variance_why
        FROM {self.cat}.gold.forecast_output_kpis
        ORDER BY display_order
        """
        rows = self._q(sql)
        out: list[ForecastKpiOut] = []
        for r in rows:
            ad = r.get("as_of_date")
            vu = float(_row_get_ci(r, "value_usd", "VALUE_USD") or 0.0)
            pu = float(_row_get_ci(r, "plan_usd", "PLAN_USD") or 0.0)
            fu = _row_get_ci(r, "forecast_usd", "FORECAST_USD")
            forecast_usd = float(fu) if fu is not None else vu
            out.append(
                ForecastKpiOut(
                    kpi_name=str(r["kpi_name"]),
                    display_order=int(r["display_order"]),
                    value_usd=vu,
                    plan_usd=pu,
                    delta_pct=float(r["delta_pct"]),
                    as_of_date=str(ad) if ad is not None else "",
                    forecast_usd=forecast_usd,
                    variance_why=str(_row_get_ci(r, "variance_why", "VARIANCE_WHY") or ""),
                )
            )
        return out

    def pnl_lines(self, lob: str | None) -> list[PnlLineOut]:
        sql = f"SELECT * FROM {self.cat}.gold.pnl_actuals_vs_plan WHERE 1=1"
        if lob:
            sql += f" AND lower(lob) = lower({sql_string(lob)})"
        sql += " ORDER BY display_order"
        rows = self._q(sql)
        return [
            PnlLineOut(
                lob=str(_row_get_ci(r, "lob", "LOB") or ""),
                line_item=str(_row_get_ci(r, "line_item", "LINE_ITEM") or ""),
                period_label=str(_row_get_ci(r, "period_label", "PERIOD_LABEL") or ""),
                actual_usd=float(_row_get_ci(r, "actual_usd", "ACTUAL_USD") or 0.0),
                plan_usd=float(_row_get_ci(r, "plan_usd", "PLAN_USD") or 0.0),
                variance_pct=float(_row_get_ci(r, "variance_pct", "VARIANCE_PCT") or 0.0),
                display_order=int(_row_get_ci(r, "display_order", "DISPLAY_ORDER") or 0),
                forecast_usd=float(
                    _row_get_ci(r, "forecast_usd", "FORECAST_USD")
                    or _row_get_ci(r, "plan_usd", "PLAN_USD")
                    or 0.0
                ),
                ai_insight_why=str(_row_get_ci(r, "ai_insight_why", "AI_INSIGHT_WHY") or ""),
            )
            for r in rows
        ]

    def key_assumption_bridge(self, lob: str | None) -> list[KeyAssumptionBridgeOut]:
        sql = f"SELECT * FROM {self.cat}.gold.key_assumption_bridge WHERE 1=1"
        if lob:
            sql += f" AND lower(lob) = lower({sql_string(lob)})"
        rows = self._q(sql)
        out: list[KeyAssumptionBridgeOut] = []
        for r in rows:
            cat = _as_category(str(r.get("category") or "Portfolio"))
            out.append(
                KeyAssumptionBridgeOut(
                    lob=str(r["lob"]),
                    category=cat,
                    metric_name=str(r["metric_name"]),
                    assumed_value=float(r["assumed_value"]),
                    actual_value=float(r["actual_value"]),
                    unit=str(r["unit"]),
                    variance_pct=float(r["variance_pct"]),
                    ni_impact_usd=float(r["ni_impact_usd"]),
                    period_label=str(r["period_label"]),
                    variance_comment=str(_row_get_ci(r, "variance_comment", "VARIANCE_COMMENT") or ""),
                    recommended_action=str(_row_get_ci(r, "recommended_action", "RECOMMENDED_ACTION") or ""),
                    ai_recommendation=str(_row_get_ci(r, "ai_recommendation", "AI_RECOMMENDATION") or ""),
                )
            )
        return out

    def channel_funnel(self) -> list[ChannelFunnelOut]:
        sql = f"""
        SELECT week_start, channel, applications, booked_accounts, active_accounts,
               new_account_spend_usd, cpa_plan_usd, cpa_actual_usd, app_to_book_pct, book_to_active_pct
        FROM {self.cat}.gold.channel_funnel
        ORDER BY channel
        """
        rows = self._q(sql)
        return [
            ChannelFunnelOut(
                week_start=str(r["week_start"]),
                channel=str(r["channel"]),
                applications=int(float(r["applications"])),
                booked_accounts=int(float(r["booked_accounts"])),
                active_accounts=int(float(r["active_accounts"])),
                new_account_spend_usd=float(r["new_account_spend_usd"]),
                cpa_plan_usd=float(r["cpa_plan_usd"]),
                cpa_actual_usd=float(r["cpa_actual_usd"]),
                app_to_book_pct=float(r["app_to_book_pct"]),
                book_to_active_pct=float(r["book_to_active_pct"]),
            )
            for r in rows
        ]

    def latest_nco_prediction(self) -> dict[str, Any] | None:
        """Latest model-driven NCO forecast row from `gold.nco_forecast_predictions_dlt`
        (emitted by the `fpa-bank-nco-forecast-refresh` Lakeflow pipeline).

        Returns a dict with predicted_nco_pct + feature snapshot, or None when the
        DLT table is empty / not yet materialized. The caller decides how to overlay
        the prediction onto the forecast KPI baseline.
        """
        sql = f"""
        SELECT predicted_nco_pct, predicted_nco_usd, predicted_provision_usd, predicted_net_income_usd,
               revenue_usd, plan_usd, revenue_variance_pct,
               fed_funds_pct, unemployment_pct, gdp_growth_pct, cof_pct, roll_rate_pct,
               balances_usd, active_accounts,
               CAST(as_of_date AS STRING) AS as_of_date, lob,
               CAST(scored_at AS STRING) AS scored_at, model_uri
        FROM {self.cat}.gold.nco_forecast_predictions_dlt
        ORDER BY as_of_date DESC, scored_at DESC
        LIMIT 1
        """
        try:
            rows = self._q(sql)
        except Exception:
            # Table may not exist yet (pipeline never run) — caller handles None.
            return None
        if not rows:
            return None
        r = rows[0]
        return {
            "predicted_nco_pct": float(r.get("predicted_nco_pct") or 0.0),
            "predicted_nco_usd": float(r.get("predicted_nco_usd") or 0.0),
            "predicted_provision_usd": float(r.get("predicted_provision_usd") or 0.0),
            "predicted_net_income_usd": float(r.get("predicted_net_income_usd") or 0.0),
            "revenue_usd": float(r.get("revenue_usd") or 0.0),
            "plan_usd": float(r.get("plan_usd") or 0.0),
            "revenue_variance_pct": float(r.get("revenue_variance_pct") or 0.0),
            "fed_funds_pct": float(r.get("fed_funds_pct") or 5.25),
            "unemployment_pct": float(r.get("unemployment_pct") or 4.0),
            "gdp_growth_pct": float(r.get("gdp_growth_pct") or 2.4),
            "cof_pct": float(r.get("cof_pct") or 5.75),
            "roll_rate_pct": float(r.get("roll_rate_pct") or 1.5),
            "balances_usd": float(r.get("balances_usd") or 90_000_000_000.0),
            "active_accounts": float(r.get("active_accounts") or 37_500_000.0),
            "as_of_date": str(r.get("as_of_date") or ""),
            "lob": str(r.get("lob") or ""),
            "scored_at": str(r.get("scored_at") or ""),
            "model_uri": str(r.get("model_uri") or ""),
        }

    def score_nco_model(self, features: dict[str, float]) -> float | None:
        """Call the deployed NCO forecast serving endpoint with a fresh feature vector
        and return the **predicted NCO rate** as a fraction (e.g. 0.02 ≈ 2.0%).

        The model is multi-output (nco_usd, provision_usd, net_income_usd) wrapping a
        MultiOutputRegressor. The endpoint returns predictions as a list of [nco_usd,
        provision_usd, net_income_usd] arrays; we convert NCO dollars → rate via
        `nco_usd * 12 / balances_usd`. Returns None on infra failure so the caller can
        fall back to the linear sensitivity matrix.

        Used by `forecast_recompute()` so slider moves in Live UC mode round-trip
        through the registered model instead of the matrix.
        """
        try:
            resp = self.ws.serving_endpoints.query(
                name="fpa-bank-nco-forecast",
                dataframe_records=[features],
            )
            preds = getattr(resp, "predictions", None)
            if not preds or len(preds) == 0:
                return None
            first = preds[0]
            # Multi-output → [nco_usd, provision_usd, net_income_usd]; single-output → scalar.
            if isinstance(first, (list, tuple)) and len(first) >= 1:
                nco_usd = float(first[0])
            else:
                nco_usd = float(first)
            balances = float(features.get("balances_usd") or 0.0)
            if balances > 0:
                return (nco_usd * 12.0) / balances
            return None
        except Exception as e:  # noqa: BLE001 — broad: endpoint may be cold or absent
            import logging

            logging.getLogger(__name__).warning(
                "NCO model scoring failed for features=%s: %s", features, e
            )
        return None

    def score_endpoint(
        self, endpoint_name: str, features: dict[str, float]
    ) -> list[float] | None:
        """Call a deployed Model Serving endpoint with a single feature row.
        Returns the raw prediction vector (list of doubles) or None on failure.

        Used by the per-model overlay routes (NIM, Acquisition, Spend, Rewards) so
        every specialty model goes through the same code path.
        """
        try:
            resp = self.ws.serving_endpoints.query(
                name=endpoint_name,
                dataframe_records=[features],
            )
            preds = getattr(resp, "predictions", None)
            if not preds or len(preds) == 0:
                return None
            first = preds[0]
            if isinstance(first, (list, tuple)):
                return [float(v) for v in first]
            return [float(first)]
        except Exception as e:  # noqa: BLE001
            import logging

            logging.getLogger(__name__).warning(
                "%s scoring failed for features=%s: %s", endpoint_name, features, e
            )
            return None

    def channel_alerts(self) -> list[ChannelAlertOut]:
        sql = f"""
        SELECT severity, title, body, recommended_action, sort_order,
               COALESCE(channel, '') AS channel,
               COALESCE(rule_id, '') AS rule_id,
               COALESCE(rule_threshold, '') AS rule_threshold
        FROM {self.cat}.gold.channel_alerts
        ORDER BY sort_order
        """
        rows = self._q(sql)
        out: list[ChannelAlertOut] = []
        for r in rows:
            sev = _as_alert_severity(str(r["severity"]))
            out.append(
                ChannelAlertOut(
                    severity=sev,
                    title=str(r["title"]),
                    body=str(r["body"]),
                    recommended_action=str(r["recommended_action"]),
                    sort_order=int(r["sort_order"]),
                    channel=str(r.get("channel") or ""),
                    rule_id=str(r.get("rule_id") or ""),
                    rule_threshold=str(r.get("rule_threshold") or ""),
                )
            )
        return out
