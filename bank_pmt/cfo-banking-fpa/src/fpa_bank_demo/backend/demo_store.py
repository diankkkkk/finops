"""In-memory demo store when UC is disabled or as fallback."""

from __future__ import annotations

import threading
import uuid
from collections import deque
from datetime import UTC, datetime
from typing import Any, cast

from .assumption_seed import demo_assumption_rows
from .models import (
    AssumptionCategory,
    AssumptionCreate,
    AssumptionOut,
    DashboardSummaryOut,
    InteractionEventType,
    InteractionLogOut,
    PerformanceMetricOut,
)


def _now() -> datetime:
    return datetime.now(UTC)


class DemoStore:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._assumptions: dict[str, dict] = {}
        self._performance: list[dict] = []
        self._interactions: deque[dict[str, Any]] = deque(maxlen=2000)
        self._seed()

    def _seed(self) -> None:
        """Seed data aligned with `infra/fpa_demo/05_seed_data.sql` + Round 1 assumption taxonomy."""
        base = _now()
        assumptions_data = demo_assumption_rows()

        for row in assumptions_data:
            aid = str(uuid.uuid4())
            h = int(row.pop("_hours_ago", 0))
            from datetime import timedelta

            submitted_at = base - timedelta(hours=h)
            self._assumptions[aid] = {
                "id": aid,
                "submitted_at": submitted_at,
                # Defaults so AssumptionOut.model_validate() always succeeds even
                # for rows that don't seed plan/forecast/why fields.
                "plan_value_num": None,
                "forecast_value_num": None,
                "variance_why_plan": None,
                "variance_why_forecast": None,
                "ai_recommended_action": None,
                **row,
            }

        self._performance = [
            {
                "lob": "Credit Card",
                "metric_name": "Spend volume vs forecast",
                "period_label": "WTD (holiday)",
                "forecast_value": 412_000_000,
                "actual_value": 396_000_000,
                "unit": "USD",
                "velocity_note": "Soft vs plan: discretionary categories down 4.1% WoW.",
                "status": "soft",
                "downstream_impacts": [
                    "Lower revolver balances building slower — drag on net interest margin on card book.",
                    "Rewards liability accrual undershooting — modest upside to expense line if trend persists.",
                ],
                "recommended_action": "Reconcile promo calendar vs. cohort spend; stress-test revolver build for December wave.",
                "ai_recommendation": "Why soft: youth discretionary pulled forward in October promos — not a structural interchange break. Hold FTP sensitivity until two more weekly reads.",
            },
            {
                "lob": "Credit Card",
                "metric_name": "Interchange yield",
                "period_label": "May MTD",
                "forecast_value": 3.18,
                "actual_value": 3.21,
                "unit": "% of spend",
                "velocity_note": "On track; premium mix holding.",
                "status": "on_track",
                "downstream_impacts": [],
                "recommended_action": "No action — monitor travel SKU mix into Black Friday.",
                "ai_recommendation": "Why stable: premium travel share offset softer mass-market ticket; yield lift is mix-driven, not fee schedule change.",
            },
            {
                "lob": "Retail Banking",
                "metric_name": "Core deposit balances vs forecast",
                "period_label": "May MTD",
                "forecast_value": 87.2e9,
                "actual_value": 87.4e9,
                "unit": "USD",
                "velocity_note": "Inflows ahead of plan in commercial DD sweep.",
                "status": "on_track",
                "downstream_impacts": [
                    "Excess liquidity improves LCR headroom; opportunity cost vs wholesale deployment.",
                ],
                "recommended_action": "Size wholesale deployment opportunity vs. FTP drag with Treasury.",
                "ai_recommendation": "Why ahead: commercial sweeps lagged model by 10 days — likely transient quarter-end behavior.",
            },
            {
                "lob": "Retail Banking",
                "metric_name": "Cost of deposits (blended)",
                "period_label": "May MTD",
                "forecast_value": 2.05,
                "actual_value": 2.18,
                "unit": "%",
                "velocity_note": "Beta higher than locked assumption — promotional CDs competing harder.",
                "status": "critical",
                "downstream_impacts": [
                    "Retail NIM compression ~6 bps vs plan at current run-rate.",
                    "Triggers FP&A reforecast for FY26 margin bridge.",
                ],
                "recommended_action": "Escalate to ALCO: trim promotional CD tier or reprice money-market sweep.",
                "ai_recommendation": "Why elevated: local competitor CD promo reset the reference rate for rate-sensitive retail — beta shock is market-driven, not operational slippage.",
            },
        ]

    def list_assumptions(
        self,
        lob: str | None,
        locked: bool | None,
        category: AssumptionCategory | None,
    ) -> list[AssumptionOut]:
        with self._lock:
            rows = list(self._assumptions.values())
        out = [AssumptionOut.model_validate(r) for r in rows]
        if lob:
            out = [a for a in out if a.lob.lower() == lob.lower()]
        if locked is not None:
            out = [a for a in out if a.locked == locked]
        if category:
            out = [a for a in out if a.category == category]
        out.sort(key=lambda a: a.submitted_at, reverse=True)
        return out

    def create_assumption(self, body: AssumptionCreate) -> AssumptionOut:
        aid = str(uuid.uuid4())
        row = {
            "id": aid,
            "lob": body.lob,
            "metric_name": body.metric_name,
            "category": body.category,
            "period_label": body.period_label,
            "value_num": body.value_num,
            "unit": body.unit,
            "rationale": body.rationale,
            "submitted_by": body.submitted_by,
            "contributor_team": body.contributor_team,
            "locked": False,
            "locked_at": None,
            "locked_by": None,
            "submitted_at": _now(),
            "plan_value_num": None,
            "forecast_value_num": None,
            "variance_why_plan": None,
            "variance_why_forecast": None,
            "ai_recommended_action": None,
        }
        with self._lock:
            self._assumptions[aid] = row
        return AssumptionOut.model_validate(row)

    def record_interaction(
        self,
        event_type: InteractionEventType,
        assumption_id: str,
        actor_name: str,
        payload: dict[str, Any],
    ) -> None:
        with self._lock:
            self._interactions.appendleft(
                {
                    "event_id": str(uuid.uuid4()),
                    "occurred_at": _now(),
                    "event_type": event_type,
                    "assumption_id": assumption_id,
                    "actor_name": actor_name,
                    "payload": dict(payload),
                }
            )

    def list_interactions(self, limit: int = 200) -> list[InteractionLogOut]:
        lim = max(1, min(int(limit), 2000))
        with self._lock:
            chunk = list(self._interactions)[:lim]
        out: list[InteractionLogOut] = []
        for r in chunk:
            et = str(r["event_type"])
            if et not in ("assumption_created", "assumption_locked", "assumption_unlocked"):
                et = "assumption_created"
            pl = r.get("payload") or {}
            out.append(
                InteractionLogOut(
                    event_id=str(r["event_id"]),
                    occurred_at=r["occurred_at"],
                    event_type=cast(InteractionEventType, et),
                    assumption_id=str(r["assumption_id"]),
                    actor_name=str(r.get("actor_name") or ""),
                    payload=pl if isinstance(pl, dict) else {},
                )
            )
        return out

    def lock_assumption(self, assumption_id: str, actor_name: str) -> AssumptionOut:
        with self._lock:
            if assumption_id not in self._assumptions:
                raise KeyError(assumption_id)
            row = self._assumptions[assumption_id]
            row["locked"] = True
            row["locked_at"] = _now()
            row["locked_by"] = actor_name
            self._assumptions[assumption_id] = row
            copy = dict(row)
        return AssumptionOut.model_validate(copy)

    def unlock_assumption(self, assumption_id: str) -> AssumptionOut:
        with self._lock:
            if assumption_id not in self._assumptions:
                raise KeyError(assumption_id)
            row = self._assumptions[assumption_id]
            row["locked"] = False
            row["locked_at"] = None
            row["locked_by"] = None
            self._assumptions[assumption_id] = row
            copy = dict(row)
        return AssumptionOut.model_validate(copy)

    def list_performance(self, lob: str | None) -> list[PerformanceMetricOut]:
        rows = list(self._performance)
        if lob:
            rows = [r for r in rows if r["lob"].lower() == lob.lower()]
        result: list[PerformanceMetricOut] = []
        for r in rows:
            fv, av = float(r["forecast_value"]), float(r["actual_value"])
            variance_pct = ((av - fv) / fv * 100.0) if fv != 0 else 0.0
            result.append(
                PerformanceMetricOut(
                    lob=r["lob"],
                    metric_name=r["metric_name"],
                    period_label=r["period_label"],
                    forecast_value=fv,
                    actual_value=av,
                    unit=r["unit"],
                    variance_pct=variance_pct,
                    velocity_note=r["velocity_note"],
                    status=r["status"],
                    downstream_impacts=list(r["downstream_impacts"]),
                    recommended_action=str(r.get("recommended_action") or ""),
                    ai_recommendation=str(r.get("ai_recommendation") or ""),
                )
            )
        return result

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


store = DemoStore()
