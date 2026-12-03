"""Shared in-memory / demo assumption rows (Round 1 credit-card FP&A structure).

Every assumption carries Plan / Forecast / Current values + a "why vs plan" line +
an AI-recommended action so the workspace card consistently shows the same level
of governance across all 24 rows.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta


def _ts(hours_ago: int = 0) -> datetime:
    return datetime.now(UTC) - timedelta(hours=hours_ago)


def demo_assumption_rows() -> list[dict]:
    """Dicts compatible with DemoStore._assumptions values (before id/submitted_at)."""
    base = _ts(0)
    rows: list[dict] = []

    def add(
        lob: str,
        metric: str,
        cat: str,
        period: str,
        val: float,
        unit: str,
        rationale: str,
        by: str,
        team: str,
        locked: bool,
        locked_at: datetime | None = None,
        locked_by: str | None = None,
        hours_ago: int = 0,
        plan_value_num: float | None = None,
        forecast_value_num: float | None = None,
        variance_why_plan: str | None = None,
        variance_why_forecast: str | None = None,
        ai_recommended_action: str | None = None,
    ) -> None:
        rows.append(
            {
                "lob": lob,
                "metric_name": metric,
                "category": cat,
                "period_label": period,
                "value_num": val,
                "unit": unit,
                "rationale": rationale,
                "submitted_by": by,
                "contributor_team": team,
                "locked": locked,
                "locked_at": locked_at,
                "locked_by": locked_by,
                "_hours_ago": hours_ago,
                "plan_value_num": plan_value_num,
                "forecast_value_num": forecast_value_num,
                "variance_why_plan": variance_why_plan,
                "variance_why_forecast": variance_why_forecast,
                "ai_recommended_action": ai_recommended_action,
            }
        )

    # ────────────────────── Macro — Economist ──────────────────────
    add(
        "Credit Card", "Unemployment rate", "Macro", "FY2026",
        4.1, "%",
        "BLS baseline; slight uptick in long-duration unemployment.",
        "Jordan Lee — Economist", "FP&A",
        True, base, "Jordan Lee — Head of Economic Research", 120,
        plan_value_num=3.9,
        forecast_value_num=4.0,
        variance_why_plan="Plan locked Q3 below current BLS print; long-duration cohort widening vs assumption.",
        variance_why_forecast="Forecast holds at 4.0; current is 4.1 — directional creep but within sensitivity band.",
        ai_recommended_action="Refresh CECL macro overlay using +10 bps unemployment scenario; rerun NCO sensitivity for ALCO.",
    )
    add(
        "Credit Card", "GDP growth", "Macro", "FY2026",
        2.1, "% YoY",
        "Soft landing narrative; consumption slowing into H2.",
        "Jordan Lee — Economist", "FP&A",
        True, base, "Jordan Lee — Head of Economic Research", 118,
        plan_value_num=2.4,
        forecast_value_num=2.2,
        variance_why_plan="Plan baked Q1 desk consensus; subsequent prints came in softer with consumption deceleration.",
        variance_why_forecast="Forecast trimmed 20 bps last refresh; current trails forecast by 10 bps.",
        ai_recommended_action="Update spend-per-active sensitivity for slower GDP path; flag NIM impact for ALCO.",
    )
    add(
        "Credit Card", "Disposable personal income (DPI)", "Macro", "FY2026",
        3.4, "% YoY",
        "Real DPI tracks payroll + transfer income mix.",
        "Jordan Lee — Economist", "FP&A",
        False, None, None, 116,
        plan_value_num=3.6,
        forecast_value_num=3.5,
        variance_why_plan="Plan assumed steady transfer income; tax-credit phase-down reduced real DPI vs lock.",
        variance_why_forecast="Forecast lowered 10 bps; current within 10 bps of forecast.",
        ai_recommended_action="Cross-check spend-ramp curve assumption against revised DPI; adjust new-cohort balance build.",
    )
    add(
        "Credit Card", "House price index (HPI)", "Macro", "FY2026",
        2.8, "% YoY",
        "Regional cooling in Sun Belt; collateral LTV support stable.",
        "Jordan Lee — Economist", "FP&A",
        False, None, None, 114,
        plan_value_num=3.2,
        forecast_value_num=3.0,
        variance_why_plan="Plan held FHFA Q4 print; Sun Belt softness has compressed national HPI 40 bps below plan.",
        variance_why_forecast="Forecast trimmed; latest reads in line with revised forecast.",
        ai_recommended_action="Watch wealth-effect spillover into purchase volume; not credit-policy actionable yet.",
    )
    add(
        "Credit Card", "CPI (inflation)", "Macro", "FY2026",
        2.6, "% YoY",
        "Core goods deflation offsetting shelter stickiness.",
        "Jordan Lee — Economist", "FP&A",
        True, base, "Jordan Lee — Head of Economic Research", 112,
        plan_value_num=2.4,
        forecast_value_num=2.5,
        variance_why_plan="Plan undershot current CPI by 20 bps; shelter component running stickier than locked path.",
        variance_why_forecast="Forecast +10 bps last refresh; latest 2.6% within band.",
        ai_recommended_action="Re-run rate-path sensitivity; align Treasury Fed-path scenario with CPI overshoot.",
    )

    # ────────────────────── Treasury ──────────────────────
    add(
        "Credit Card", "Benchmark interest rate (Fed path)", "Treasury", "FY2026",
        5.25, "%",
        "Terminal rate held; cuts priced second half per desk.",
        "Marcus Chen — Treasury", "Treasury",
        True, base, "Marcus Chen — Head of Treasury", 100,
        plan_value_num=5.00,
        forecast_value_num=5.15,
        variance_why_plan="Plan assumed 25 bps of cuts already in; sticky CPI delayed the cut path by one meeting.",
        variance_why_forecast="Forecast adjusted last close; current 5.25% reflects most recent dot-plot revision.",
        ai_recommended_action="Lock NIM sensitivity to revised path; align ALCO scenario set with current dot plot.",
    )
    add(
        "Credit Card", "Cost of funds (COF)", "Treasury", "May 2026",
        4.92, "%",
        "Wholesale + retail blend; beta elevated on promo CDs.",
        "Marcus Chen — Treasury", "Treasury",
        False, None, None, 98,
        plan_value_num=4.75,
        forecast_value_num=4.85,
        variance_why_plan="Plan assumed flat retail beta; competitor CD repricing pulled blended COF 17 bps higher.",
        variance_why_forecast="Forecast lifted 10 bps last refresh; current 4.92 still 7 bps above forecast.",
        ai_recommended_action="Tighten promo-CD tier eligibility; renegotiate brokered tranche if spread persists 2 weeks.",
    )
    add(
        "Credit Card", "Deposit beta assumptions", "Treasury", "2026 H2",
        0.48, "beta",
        "Retail passthrough lag ~6 weeks vs policy moves.",
        "Marcus Chen — Treasury", "Treasury",
        False, None, None, 96,
        plan_value_num=0.42,
        forecast_value_num=0.45,
        variance_why_plan="Plan beta assumed slower retail passthrough; competitor pressure lifted realized beta 6 bps above plan.",
        variance_why_forecast="Forecast revised mid-cycle; latest read 0.48 still above forecast.",
        ai_recommended_action="Re-segment retail deposit tiers; consider freezing top-tier promo rate for 30 days.",
    )
    add(
        "Credit Card", "Funding mix (wholesale %)", "Treasury", "FY2026",
        22.0, "%",
        "Stable vs prior close; TLAC buffers unchanged.",
        "Marcus Chen — Treasury", "Treasury",
        True, base, "Marcus Chen — Head of Treasury", 94,
        plan_value_num=21.0,
        forecast_value_num=21.5,
        variance_why_plan="Plan assumed slightly tighter wholesale reliance; deposit attrition lifted wholesale mix 1pt.",
        variance_why_forecast="Forecast lifted 50 bps last refresh; current 22.0% directionally aligned.",
        ai_recommended_action="No action — buffer to TLAC floor remains comfortable; revisit at next ALCO.",
    )
    add(
        "Credit Card", "FTP (transfer pricing) — card receivables", "Treasury", "May 2026",
        4.85, "%",
        "Marginal funding curve from ALCO pack.",
        "Marcus Chen — Treasury", "Treasury",
        True, base, "Sam Okonkwo — CFO, Consumer Banking", 92,
        plan_value_num=4.70,
        forecast_value_num=4.80,
        variance_why_plan="Plan set pre-Sep ALCO; market rate path moved 15 bps higher than plan curve.",
        variance_why_forecast="Forecast lifted to 4.80 last close; latest read 4.85 reflects competitor CD reset.",
        ai_recommended_action="Confirm hedge roll plan with ALCO; consider re-pricing tranche 3 deposit promo to claw back 5 bps.",
    )

    # ────────────────────── Portfolio — Product / Product Finance ──────────────────────
    add(
        "Credit Card", "Attrition rate", "Portfolio", "FY2026",
        11.2, "% ann.",
        "Voluntary churn stable; competitor cashback promos nibbling edge.",
        "Priya Shah — Product Finance", "Product",
        False, None, None, 88,
        plan_value_num=10.5,
        forecast_value_num=10.9,
        variance_why_plan="Plan assumed competitor parity; prime cohort showing 70 bps elevated churn vs lock.",
        variance_why_forecast="Forecast lifted 40 bps last refresh; current trending 30 bps above forecast.",
        ai_recommended_action="Trigger retention waves on revolver-medium tier; bench-test loyalty-bonus offer.",
    )
    add(
        "Credit Card", "Utilization rate (% of line used)", "Portfolio", "May 2026",
        31.5, "%",
        "Revolver engagement soft vs summer peak.",
        "Priya Shah — Product Finance", "Product",
        False, None, None, 86,
        plan_value_num=33.0,
        forecast_value_num=32.2,
        variance_why_plan="Plan baked summer peak utilization; H2 deceleration left utilization 150 bps below plan.",
        variance_why_forecast="Forecast revised down 80 bps; current 31.5% in line with revised forecast.",
        ai_recommended_action="Test line-increase program on prime revolvers to recover balance build into Q1.",
    )
    add(
        "Credit Card", "New accounts (portfolio-level)", "Portfolio", "May MTD",
        118_000, "accounts",
        "Acquisition within 2% of plan; digital mix higher.",
        "Priya Shah — Product Finance", "Product",
        False, None, None, 84,
        plan_value_num=115_000,
        forecast_value_num=117_000,
        variance_why_plan="Plan held conservative; digital channel out-performance lifted volume 3k above plan.",
        variance_why_forecast="Forecast bumped last close; current 118k slightly above revised forecast.",
        ai_recommended_action="Reallocate paid-media spend toward digital pre-approved (CPA outperforming plan).",
    )
    add(
        "Credit Card", "Activation rate (new accounts)", "Portfolio", "May MTD",
        87.5, "%",
        "Book-to-active conversion tracking model v3.",
        "Priya Shah — Product Finance", "Product",
        False, None, None, 82,
        plan_value_num=89.0,
        forecast_value_num=88.0,
        variance_why_plan="Plan assumed model v2 conversion; model v3 lift didn't materialize in direct-mail cohort.",
        variance_why_forecast="Forecast trimmed 100 bps last refresh; current 50 bps below forecast.",
        ai_recommended_action="Re-engage 30-day post-book direct-mail cohort with first-purchase bonus.",
    )
    add(
        "Credit Card", "Spend per active account", "Portfolio", "May MTD",
        2_847.0, "USD",
        "Discretionary categories softer YoY.",
        "Priya Shah — Product Finance", "Product",
        False, None, None, 80,
        plan_value_num=2_980.0,
        forecast_value_num=2_900.0,
        variance_why_plan="Plan envisioned holiday push; promo pull-forward in October undermined Nov spend pace.",
        variance_why_forecast="Forecast trimmed last refresh; current run-rate ~$2,847 — 1.8% below forecast.",
        ai_recommended_action="Layer holiday partner offers in revolver-heavy cohorts; reconcile with marketing promo calendar.",
    )
    add(
        "Credit Card", "Balance per active account", "Portfolio", "May MTD",
        3_120.0, "USD",
        "Receivables build lagging spend velocity.",
        "Priya Shah — Product Finance", "Product",
        False, None, None, 78,
        plan_value_num=3_250.0,
        forecast_value_num=3_180.0,
        variance_why_plan="Plan assumed steady revolve mix; payment-rate uptick eroded receivables 4% below plan.",
        variance_why_forecast="Forecast revised down last close; current 60 bps below revised forecast.",
        ai_recommended_action="Design balance-transfer offer for transactor segment to recapture revolve.",
    )
    add(
        "Credit Card", "Interchange rate (effective)", "Portfolio", "May MTD",
        3.21, "% of spend",
        "Premium travel mix supporting yield.",
        "Priya Shah — Product Finance", "Product",
        True, base, "Sam Okonkwo — CFO, Consumer Banking", 76,
        plan_value_num=3.18,
        forecast_value_num=3.20,
        variance_why_plan="Plan held conservative blended rate; premium-travel mix lifted realized rate 3 bps above plan.",
        variance_why_forecast="Forecast aligned to current; minimal drift vs forecast.",
        ai_recommended_action="No action — protect premium-card MCC mix in Q1 marketing plan.",
    )
    add(
        "Credit Card", "Rewards expense (contra revenue)", "Portfolio", "May MTD",
        185_000_000, "USD",
        "Points accrual + partner true-up holiday wave.",
        "Priya Shah — Product Finance", "Product",
        False, None, None, 74,
        plan_value_num=178_000_000,
        forecast_value_num=183_000_000,
        variance_why_plan="Plan held pre-holiday accrual rate; partner true-up + travel redemption pulled accrual $7M above plan.",
        variance_why_forecast="Forecast lifted $5M last close; current $2M above revised forecast.",
        ai_recommended_action="Negotiate accelerated partner true-up cadence; review redemption-mix forecast for Q1.",
    )
    add(
        "Credit Card", "Network fees", "Portfolio", "May MTD",
        42_500_000, "USD",
        "Scheme + processor fees per volume tier.",
        "Priya Shah — Product Finance", "Product",
        False, None, None, 72,
        plan_value_num=40_500_000,
        forecast_value_num=41_800_000,
        variance_why_plan="Plan locked at lower volume tier; spend volume crossed threshold lifting blended rate.",
        variance_why_forecast="Forecast lifted last close; tracking $700K above revised forecast.",
        ai_recommended_action="Review next volume-tier breakpoint; potential opportunity to renegotiate scheme rate.",
    )

    # ────────────────────── Marketing ──────────────────────
    add(
        "Credit Card", "Total new accounts (all channels)", "Marketing", "May MTD",
        124_600, "accounts",
        "Roll-up from channel funnel; see Channel performance for mix.",
        "Priya Nair — Performance Marketing", "Marketing",
        False, None, None, 68,
        plan_value_num=128_000,
        forecast_value_num=125_500,
        variance_why_plan="Plan assumed branch + paid media parity; branch CPA blew through ceiling, throttling intake.",
        variance_why_forecast="Forecast revised down 2k last close; tracking 1k below revised forecast pace.",
        ai_recommended_action="Reallocate 15% of branch dollars into direct mail (currently outperforming CPA plan).",
    )

    # ────────────────────── Loss — Risk ──────────────────────
    add(
        "Credit Card", "Probability of default (PD)", "Loss", "FY2026",
        2.85, "%",
        "Vintage curves flat; youth fraud bucket watched.",
        "Elena Ruiz — Risk", "Risk",
        False, None, None, 64,
        plan_value_num=2.65,
        forecast_value_num=2.78,
        variance_why_plan="Plan baked H1 vintages only; thin-file 2025 cohort migrating faster than plan curve.",
        variance_why_forecast="Forecast +13 bps off last refresh; latest read +7 bps further drift.",
        ai_recommended_action="Tighten line-assignment for thin-file 2025 vintage; rerun CECL with +20 bps PD overlay.",
    )
    add(
        "Credit Card", "Loss given default (LGD)", "Loss", "FY2026",
        88.0, "%",
        "Collateral + recovery process unchanged.",
        "Elena Ruiz — Risk", "Risk",
        False, None, None, 62,
        plan_value_num=87.0,
        forecast_value_num=87.5,
        variance_why_plan="Plan held legacy recovery curve; agency yields softened, lifting LGD 100 bps above plan.",
        variance_why_forecast="Forecast revised up 50 bps last close; current 50 bps above revised forecast.",
        ai_recommended_action="Solicit fresh agency RFP; pilot in-house collections for thin-file cohort.",
    )
    add(
        "Credit Card", "Roll rates (current → 30+ DPD)", "Loss", "May MTD",
        1.35, "%",
        "Early-stage migration within tolerance.",
        "Elena Ruiz — Risk", "Risk",
        False, None, None, 60,
        plan_value_num=1.20,
        forecast_value_num=1.30,
        variance_why_plan="Plan held conservative roll model; early-stage migration in thin-file widened the gap.",
        variance_why_forecast="Forecast +10 bps last refresh; current 1.35% — directionally above forecast.",
        ai_recommended_action="Segment-specific outreach for 30+ buckets; align CECL overlay with vintage migration desk view.",
    )
    add(
        "Credit Card", "Recoveries assumption", "Loss", "FY2026",
        22.0, "% of charged-off",
        "Agency + internal recovery waterfall.",
        "Elena Ruiz — Risk", "Risk",
        False, None, None, 58,
        plan_value_num=24.0,
        forecast_value_num=23.0,
        variance_why_plan="Plan baked higher agency yield; macro softening compressed recovery rate 200 bps below plan.",
        variance_why_forecast="Forecast trimmed 100 bps last close; current 100 bps below forecast.",
        ai_recommended_action="Augment agency mix with judicial recovery channel; bench-test in 60-day pilot.",
    )

    return rows
