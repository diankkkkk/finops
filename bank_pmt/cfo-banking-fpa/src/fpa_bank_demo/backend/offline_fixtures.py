"""Static analytics fixtures when Unity Catalog is disabled — mirrors infra/fpa_demo/05_seed_data.sql."""

from __future__ import annotations

from datetime import date

from .models import (
    ChannelAlertOut,
    ChannelFunnelOut,
    ForecastKpiOut,
    KeyAssumptionBridgeOut,
    MonthlyTrendPoint,
    PnlLineOut,
)


# Last 6 months ending May 2026 — used to render the sparkline column on the
# vs Key Assumptions table. Order is oldest → newest.
_TREND_MONTHS = ["Dec", "Jan", "Feb", "Mar", "Apr", "May"]


def _trend_points(assumed: float, actual: float, metric_seed: str) -> list[MonthlyTrendPoint]:
    """Generate a 6-point monthly actual trajectory.

    The latest point is the current `actual` value. The first point starts close to
    the locked `assumed` value, and the trajectory drifts toward `actual` with small
    deterministic noise per metric. Demo-grade — illustrative, not modeled.
    """
    delta = actual - assumed
    seed = sum(ord(c) for c in metric_seed) % 23
    points: list[MonthlyTrendPoint] = []
    for i, month in enumerate(_TREND_MONTHS):
        progress = i / (len(_TREND_MONTHS) - 1)  # 0 → 1
        # Deterministic noise: ~ ±2.5% of |assumed| around the linear path
        noise_factor = ((seed + i * 5) % 11 - 5) / 100.0  # roughly -5% .. +5%
        magnitude = abs(assumed) if abs(assumed) > 1 else 1.0
        noise = noise_factor * 0.025 * magnitude
        value = assumed + delta * progress + noise
        # Force the final point to be the exact actual (story integrity)
        if i == len(_TREND_MONTHS) - 1:
            value = actual
        points.append(MonthlyTrendPoint(month_label=month, actual_value=round(value, 4)))
    return points


def forecast_kpis() -> list[ForecastKpiOut]:
    d = date(2026, 5, 15)
    return [
        ForecastKpiOut(
            kpi_name="Active accounts",
            display_order=1,
            value_usd=38_200_000,
            forecast_usd=38_050_000,
            plan_usd=37_800_000,
            delta_pct=1.06,
            as_of_date=str(d),
            variance_why="Ahead of plan: digital book-to-active conversion held +95 bps vs. model.",
        ),
        ForecastKpiOut(
            kpi_name="Balances / receivables ($)",
            display_order=2,
            value_usd=92_100_000_000,
            forecast_usd=91_700_000_000,
            plan_usd=91_500_000_000,
            delta_pct=0.66,
            as_of_date=str(d),
            variance_why="Receivables build lagging spend — revolver engagement softer post-promo.",
        ),
        ForecastKpiOut(
            kpi_name="Purchase volume ($)",
            display_order=3,
            value_usd=4_120_000_000,
            forecast_usd=4_180_000_000,
            plan_usd=4_280_000_000,
            delta_pct=-3.74,
            as_of_date=str(d),
            variance_why="Volume miss driven by discretionary categories, not interchange mechanics.",
        ),
        ForecastKpiOut(
            kpi_name="Interest income ($)",
            display_order=4,
            value_usd=905_000_000,
            forecast_usd=903_000_000,
            plan_usd=900_000_000,
            delta_pct=0.56,
            as_of_date=str(d),
            variance_why="Yield on receivables ahead; volume partially offsets FTP drift.",
        ),
        ForecastKpiOut(
            kpi_name="Interchange income ($)",
            display_order=5,
            value_usd=312_000_000,
            forecast_usd=315_000_000,
            plan_usd=318_000_000,
            delta_pct=-1.89,
            as_of_date=str(d),
            variance_why="Mix still premium-heavy — gap is dollars not basis points on rate card.",
        ),
        ForecastKpiOut(
            kpi_name="Rewards expense ($)",
            display_order=6,
            value_usd=-181_000_000,
            forecast_usd=-179_000_000,
            plan_usd=-175_000_000,
            delta_pct=-3.43,
            as_of_date=str(d),
            variance_why="Accrual pace above plan due to holiday partner true-up timing.",
        ),
        ForecastKpiOut(
            kpi_name="Other fee income ($)",
            display_order=7,
            value_usd=107_000_000,
            forecast_usd=106_000_000,
            plan_usd=105_000_000,
            delta_pct=1.90,
            as_of_date=str(d),
            variance_why="FX and late fees tracking elevated travel activity.",
        ),
        ForecastKpiOut(
            kpi_name="Interest expense / COF ($)",
            display_order=8,
            value_usd=-406_000_000,
            forecast_usd=-404_000_000,
            plan_usd=-400_000_000,
            delta_pct=-1.50,
            as_of_date=str(d),
            variance_why="Beta shock from competitor CD promos — funding cost not operational slippage.",
        ),
        ForecastKpiOut(
            kpi_name="Losses / NCO ($)",
            display_order=9,
            value_usd=-138_000_000,
            forecast_usd=-136_000_000,
            plan_usd=-135_000_000,
            delta_pct=-2.22,
            as_of_date=str(d),
            variance_why="Vintage migration slightly worse in thin-file cohorts.",
        ),
        ForecastKpiOut(
            kpi_name="Net income ($)",
            display_order=10,
            value_usd=111_000_000,
            forecast_usd=112_500_000,
            plan_usd=117_000_000,
            delta_pct=-5.13,
            as_of_date=str(d),
            variance_why="Net Income = Net Revenue $623M + OpEx -$270M + Risk -$242M = $111M MTD. Miss vs plan driven by rewards/COF; CECL release helps.",
        ),
        ForecastKpiOut(
            kpi_name="NIM %",
            display_order=11,
            # Stored as raw percent (e.g. 4.85 => 4.85%); UI knows this row is a %.
            value_usd=4.85,
            forecast_usd=4.90,
            plan_usd=4.95,
            delta_pct=-2.0,
            as_of_date=str(d),
            variance_why="Mix shift to lower-APR balance transfers compressing NIM by ~10 bps.",
        ),
        ForecastKpiOut(
            kpi_name="Provision ($)",
            display_order=12,
            value_usd=295_000_000,
            forecast_usd=290_000_000,
            plan_usd=275_000_000,
            delta_pct=7.27,
            as_of_date=str(d),
            variance_why="CECL update reflects late-vintage roll rate uptick; reserves +$20M vs plan.",
        ),
    ]


# --------------------------------------------------------------------------- #
# Scenario sensitivity matrix (DEMO-GRADE APPROXIMATION).
# Maps assumption metric_name -> KPI -> percent change in KPI value per 1 unit
# (1 percentage point for % units, or 1.0 unit otherwise) move from baseline.
# Numbers are illustrative for the demo, not derived from a model. Linear scaling
# is applied: kpi_new = kpi_baseline * (1 + sensitivity * delta_units).
# --------------------------------------------------------------------------- #
SENSITIVITY_MATRIX: dict[str, dict[str, float]] = {
    # Macro
    "Unemployment rate": {
        "Net income ($)": -0.05,
        "Losses / NCO ($)": -0.10,  # negative number gets *more* negative
        "Provision ($)": 0.08,
        "Balances / receivables ($)": -0.01,
    },
    "GDP growth": {
        "Net income ($)": 0.03,
        "Purchase volume ($)": 0.02,
        "Interchange income ($)": 0.015,
    },
    "CPI (inflation)": {
        "Interest expense / COF ($)": -0.02,
        "Net income ($)": -0.015,
    },
    "Disposable personal income (DPI)": {
        "Purchase volume ($)": 0.025,
        "Interchange income ($)": 0.02,
        "Net income ($)": 0.015,
    },
    "House price index (HPI)": {
        "Losses / NCO ($)": 0.02,
        "Net income ($)": 0.005,
    },
    # Treasury
    "Benchmark interest rate (Fed path)": {
        "Interest income ($)": 0.04,
        "Interest expense / COF ($)": -0.06,
        "NIM %": -0.01,
        "Net income ($)": -0.02,
    },
    "Cost of funds (COF)": {
        "Interest expense / COF ($)": -0.05,
        "NIM %": -0.015,
        "Net income ($)": -0.025,
    },
    "Deposit beta assumptions": {
        "Interest expense / COF ($)": -0.04,
        "NIM %": -0.012,
        "Net income ($)": -0.02,
    },
    "Funding mix (wholesale %)": {
        "Interest expense / COF ($)": -0.01,
        "NIM %": -0.005,
    },
    "FTP (transfer pricing) — card receivables": {
        "Interest income ($)": 0.02,
        "NIM %": 0.008,
        "Net income ($)": 0.012,
    },
    # Portfolio
    "Attrition rate": {
        "Active accounts": -0.012,
        "Balances / receivables ($)": -0.008,
        "Net income ($)": -0.01,
    },
    "Utilization rate (% of line used)": {
        "Balances / receivables ($)": 0.02,
        "Interest income ($)": 0.018,
        "Net income ($)": 0.012,
    },
    "New accounts (portfolio-level)": {
        "Active accounts": 0.0001,
        "Purchase volume ($)": 0.00008,
    },
    "Activation rate (new accounts)": {
        "Active accounts": 0.008,
        "Purchase volume ($)": 0.006,
    },
    "Spend per active account": {
        "Purchase volume ($)": 0.0003,
        "Interchange income ($)": 0.00025,
        "Net income ($)": 0.00015,
    },
    "Balance per active account": {
        "Balances / receivables ($)": 0.0002,
        "Interest income ($)": 0.00018,
    },
    "Interchange rate (effective)": {
        "Interchange income ($)": 0.25,
        "Net income ($)": 0.05,
    },
    "Rewards expense (contra revenue)": {
        "Rewards expense ($)": -0.000000005,  # tiny — already in $; demo only
        "Net income ($)": -0.000000003,
    },
    "Network fees": {
        "Net income ($)": -0.00000001,
    },
    # Marketing
    "Total new accounts (all channels)": {
        "Active accounts": 0.000005,
        "Purchase volume ($)": 0.0000035,
    },
    # Loss
    "Probability of default (PD)": {
        "Losses / NCO ($)": -0.18,
        "Provision ($)": 0.20,
        "Net income ($)": -0.08,
    },
    "Loss given default (LGD)": {
        "Losses / NCO ($)": -0.05,
        "Provision ($)": 0.05,
        "Net income ($)": -0.02,
    },
    "Roll rates (current → 30+ DPD)": {
        "Losses / NCO ($)": -0.12,
        "Provision ($)": 0.14,
        "Net income ($)": -0.06,
    },
    "Recoveries assumption": {
        "Losses / NCO ($)": 0.03,
        "Provision ($)": -0.025,
        "Net income ($)": 0.012,
    },
}


def apply_assumption_overrides(
    baseline: list[ForecastKpiOut],
    overrides: dict[str, float],
    assumption_lookup: dict[str, dict],
) -> list[ForecastKpiOut]:
    """Apply slider-driven overrides to a baseline KPI list (DEMO-GRADE LINEAR APPROXIMATION).

    `assumption_lookup` is a map of assumption_id -> {"metric_name": str, "value_num": float}.
    For each override:
      delta_units = new_value - baseline_value
      For each affected KPI in SENSITIVITY_MATRIX[metric_name]:
        kpi_new_value = kpi_value * (1 + sensitivity * delta_units)
    Forecast and plan are left as-is; only `value_usd` (current/actual) and `delta_pct` shift.
    """
    by_kpi: dict[str, ForecastKpiOut] = {k.kpi_name: k.model_copy() for k in baseline}
    # Multiplicative factors per KPI so multiple overrides compose.
    factor: dict[str, float] = {name: 1.0 for name in by_kpi}
    for aid, new_val in overrides.items():
        info = assumption_lookup.get(aid)
        if not info:
            continue
        metric = str(info.get("metric_name") or "")
        base_val = float(info.get("value_num") or 0.0)
        sens = SENSITIVITY_MATRIX.get(metric)
        if not sens:
            continue
        delta = float(new_val) - base_val
        for kpi_name, coef in sens.items():
            if kpi_name not in factor:
                continue
            factor[kpi_name] *= 1.0 + coef * delta
    for name, kpi in by_kpi.items():
        f = factor.get(name, 1.0)
        kpi.value_usd = kpi.value_usd * f
        # Recompute delta vs plan as a percent.
        if kpi.plan_usd != 0:
            kpi.delta_pct = (kpi.value_usd - kpi.plan_usd) / abs(kpi.plan_usd) * 100.0
    return list(by_kpi.values())


def pnl_lines(lob: str | None) -> list[PnlLineOut]:
    """Credit-card P&L structure (Round 1): plan = annual budget; forecast = monthly FP&A refresh.

    Includes section_header / subtotal rows so the UI can render grouped layout
    (Revenue / Contra-Revenue / = Net Revenue / Operating Expenses / Risk Provision / = Net Income).
    `plan_annual_usd` is the annual budget held fixed across the month/annual toggle.

    INTEGRITY: line items roll up to the Net Revenue and Net Income subtotals shown at the
    bottom. The KPI tile and forecast_output_kpis Net Income row use the same numbers.
    """
    # ===== Revenue (actual / plan MTD / forecast MTD) =====
    interest_a, interest_p, interest_f = 905_000_000, 900_000_000, 903_000_000
    intchg_a,   intchg_p,   intchg_f   = 198_000_000, 195_000_000, 196_000_000
    fee_a,      fee_p,      fee_f      = 107_000_000, 105_000_000, 106_000_000
    # ===== Contra-revenue (stored negative) =====
    rewards_a,  rewards_p,  rewards_f  = -181_000_000, -175_000_000, -179_000_000
    cof_a,      cof_p,      cof_f      = -406_000_000, -400_000_000, -404_000_000
    # ===== Operating expenses =====
    mktg_a,     mktg_p,     mktg_f     = -178_000_000, -175_000_000, -177_000_000
    ops_a,      ops_p,      ops_f      = -92_000_000,  -92_000_000,  -92_000_000
    # ===== Risk provision =====
    fraud_a,    fraud_p,    fraud_f    = -25_000_000,  -24_000_000,  -24_500_000
    nco_a,      nco_p,      nco_f      = -138_000_000, -135_000_000, -136_000_000
    prov_a,     prov_p,     prov_f     = -79_000_000,  -82_000_000,  -80_000_000

    # Net Revenue = Interest + Interchange + Fee + Rewards + COF (contra lines already negative).
    nr_actual    = interest_a + intchg_a + fee_a + rewards_a + cof_a    # = 623M
    nr_plan_mtd  = interest_p + intchg_p + fee_p + rewards_p + cof_p    # = 625M
    nr_forecast  = interest_f + intchg_f + fee_f + rewards_f + cof_f    # = 622M
    nr_plan_annual = (
        10_950_000_000  # Interest income annual
        + 2_360_000_000  # Interchange annual
        + 1_280_000_000  # Fee income annual
        + (-2_120_000_000)  # Rewards annual
        + (-4_900_000_000)  # COF annual
    )
    nr_var_pct = ((nr_actual - nr_plan_mtd) / abs(nr_plan_mtd)) * 100.0 if nr_plan_mtd else 0.0

    # Operating expenses subtotal
    opex_actual   = mktg_a + ops_a       # = -270M
    opex_plan_mtd = mktg_p + ops_p       # = -267M
    opex_forecast = mktg_f + ops_f       # = -269M

    # Risk provision subtotal
    risk_actual   = fraud_a + nco_a + prov_a   # = -242M
    risk_plan_mtd = fraud_p + nco_p + prov_p   # = -241M
    risk_forecast = fraud_f + nco_f + prov_f   # = -240.5M

    # Net Income = Net Revenue + OpEx + Risk (OpEx/Risk already negative)
    ni_actual   = nr_actual + opex_actual + risk_actual       # = 111M
    ni_plan_mtd = nr_plan_mtd + opex_plan_mtd + risk_plan_mtd # = 117M
    ni_forecast = nr_forecast + opex_forecast + risk_forecast # = 112.5M
    ni_plan_annual = ni_plan_mtd * 12                          # = 1.404B
    ni_var_pct = ((ni_actual - ni_plan_mtd) / abs(ni_plan_mtd)) * 100.0 if ni_plan_mtd else 0.0

    rows: list[PnlLineOut] = [
        # ============================== REVENUE ==============================
        PnlLineOut(
            lob="Credit Card",
            line_item="Revenue",
            period_label="May MTD",
            actual_usd=0.0,
            plan_usd=0.0,
            forecast_usd=0.0,
            variance_pct=0.0,
            display_order=5,
            kind="section_header",
        ),
        PnlLineOut(
            lob="Credit Card",
            line_item="Interest income",
            period_label="May MTD",
            actual_usd=interest_a,
            plan_usd=interest_p,
            plan_annual_usd=10_950_000_000,
            forecast_usd=interest_f,
            variance_pct=round((interest_a - interest_p) / interest_p * 100, 2),
            display_order=10,
            ai_insight_why="Revolver mix skewed to lower APR buckets after October promos — yield lift is rate-path, not balance growth.",
        ),
        PnlLineOut(
            lob="Credit Card",
            line_item="Interchange fees",
            period_label="May MTD",
            actual_usd=intchg_a,
            plan_usd=intchg_p,
            plan_annual_usd=2_360_000_000,
            forecast_usd=intchg_f,
            variance_pct=round((intchg_a - intchg_p) / intchg_p * 100, 2),
            display_order=20,
            ai_insight_why="Merchant mix tilting to travel MCCs; bps per dollar stable vs. plan.",
        ),
        PnlLineOut(
            lob="Credit Card",
            line_item="Fee income",
            period_label="May MTD",
            actual_usd=fee_a,
            plan_usd=fee_p,
            plan_annual_usd=1_280_000_000,
            forecast_usd=fee_f,
            variance_pct=round((fee_a - fee_p) / fee_p * 100, 2),
            display_order=30,
            ai_insight_why="Late and FX fees tracking stronger international ticket — not a pricing change.",
        ),
        # =========================== CONTRA-REVENUE ==========================
        PnlLineOut(
            lob="Credit Card",
            line_item="Contra-Revenue",
            period_label="May MTD",
            actual_usd=0.0,
            plan_usd=0.0,
            forecast_usd=0.0,
            variance_pct=0.0,
            display_order=33,
            kind="section_header",
        ),
        PnlLineOut(
            lob="Credit Card",
            line_item="Rewards & loyalty (contra)",
            period_label="May MTD",
            actual_usd=rewards_a,
            plan_usd=rewards_p,
            plan_annual_usd=-2_120_000_000,
            forecast_usd=rewards_f,
            variance_pct=round((rewards_a - rewards_p) / abs(rewards_p) * 100, 2),
            display_order=35,
            ai_insight_why="Points accrual run-rate above plan — partner true-up concentrated in holiday window.",
        ),
        PnlLineOut(
            lob="Credit Card",
            line_item="Interest expense (COF)",
            period_label="May MTD",
            actual_usd=cof_a,
            plan_usd=cof_p,
            plan_annual_usd=-4_900_000_000,
            forecast_usd=cof_f,
            variance_pct=round((cof_a - cof_p) / abs(cof_p) * 100, 2),
            display_order=40,
            ai_insight_why="FTP pool repriced faster than deposit beta model — market beta shock, not hedge gap.",
        ),
        # ============================ NET REVENUE ============================
        PnlLineOut(
            lob="Credit Card",
            line_item="= Net Revenue",
            period_label="May MTD",
            actual_usd=nr_actual,
            plan_usd=nr_plan_mtd,
            plan_annual_usd=nr_plan_annual,
            forecast_usd=nr_forecast,
            variance_pct=nr_var_pct,
            display_order=43,
            kind="subtotal",
            ai_insight_why="Net Revenue = Interest + Interchange + Fee − Rewards − COF.",
        ),
        # ========================== OPERATING EXPENSES ========================
        PnlLineOut(
            lob="Credit Card",
            line_item="Operating Expenses",
            period_label="May MTD",
            actual_usd=0.0,
            plan_usd=0.0,
            forecast_usd=0.0,
            variance_pct=0.0,
            display_order=45,
            kind="section_header",
        ),
        PnlLineOut(
            lob="Credit Card",
            line_item="Marketing & acquisition",
            period_label="May MTD",
            actual_usd=mktg_a,
            plan_usd=mktg_p,
            plan_annual_usd=-2_120_000_000,
            forecast_usd=mktg_f,
            variance_pct=round((mktg_a - mktg_p) / abs(mktg_p) * 100, 2),
            display_order=50,
            ai_insight_why="Digital CPA drift from premium SKU bids — efficiency issue isolated to SEM cohort.",
        ),
        PnlLineOut(
            lob="Credit Card",
            line_item="Operations / servicing",
            period_label="May MTD",
            actual_usd=ops_a,
            plan_usd=ops_p,
            plan_annual_usd=-1_115_000_000,
            forecast_usd=ops_f,
            variance_pct=round((ops_a - ops_p) / abs(ops_p) * 100, 2),
            display_order=55,
            ai_insight_why="Contact-center volume from fraud disputes — operational, not structural cost run-rate.",
        ),
        # ============================== RISK ==============================
        PnlLineOut(
            lob="Credit Card",
            line_item="Risk Provision",
            period_label="May MTD",
            actual_usd=0.0,
            plan_usd=0.0,
            forecast_usd=0.0,
            variance_pct=0.0,
            display_order=57,
            kind="section_header",
        ),
        PnlLineOut(
            lob="Credit Card",
            line_item="Fraud expense",
            period_label="May MTD",
            actual_usd=fraud_a,
            plan_usd=fraud_p,
            plan_annual_usd=-300_000_000,
            forecast_usd=fraud_f,
            variance_pct=round((fraud_a - fraud_p) / abs(fraud_p) * 100, 2),
            display_order=58,
            ai_insight_why="Step-up in first-party scams in two metros — containment playbook already deployed.",
        ),
        PnlLineOut(
            lob="Credit Card",
            line_item="Net charge-offs (NCO)",
            period_label="May MTD",
            actual_usd=nco_a,
            plan_usd=nco_p,
            plan_annual_usd=-1_640_000_000,
            forecast_usd=nco_f,
            variance_pct=round((nco_a - nco_p) / abs(nco_p) * 100, 2),
            display_order=60,
            ai_insight_why="Vintage curve kink in thin-file — roll rates not yet systemic across book.",
        ),
        PnlLineOut(
            lob="Credit Card",
            line_item="Loan loss provision",
            period_label="May MTD",
            actual_usd=prov_a,
            plan_usd=prov_p,
            plan_annual_usd=-985_000_000,
            forecast_usd=prov_f,
            variance_pct=round((prov_a - prov_p) / abs(prov_p) * 100, 2),
            display_order=65,
            ai_insight_why="CECL overlay easing — late-vintage roll rates within tolerance after Q3 macro overlay refresh.",
        ),
        # ============================ NET INCOME ============================
        PnlLineOut(
            lob="Credit Card",
            line_item="Net income",
            period_label="May MTD",
            actual_usd=ni_actual,
            plan_usd=ni_plan_mtd,
            plan_annual_usd=ni_plan_annual,
            forecast_usd=ni_forecast,
            variance_pct=round(ni_var_pct, 2),
            display_order=70,
            kind="subtotal",
            ai_insight_why="Net Income = Net Revenue + OpEx + Risk — Provision release offsets rewards/COF pressure; miss vs plan narrows to single-digits.",
        ),
    ]
    if lob:
        ll = lob.lower()
        rows = [x for x in rows if x.lob.lower() == ll]
    return rows


def key_assumption_bridge(lob: str | None) -> list[KeyAssumptionBridgeOut]:
    """Locked assumption vs current performance for every assumption on the workspace.

    Demo intent (per Round-2 reviewer feedback): drill into 'why is interchange off / why are
    new accounts off / why is spend per active off' — by lining each workspace assumption up
    next to its actual. One row per assumption, grouped by category in the UI.
    """
    rows = [
        # ------------- Macro (Economist) -------------
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Macro",
            metric_name="Unemployment rate",
            assumed_value=4.10,
            actual_value=4.35,
            unit="%",
            variance_pct=6.10,
            ni_impact_usd=-12_400_000,
            period_label="May 2026",
            variance_comment="Long-duration unemployment picked up vs. BLS baseline locked in October.",
            recommended_action="Refresh PD overlay; tighten origination criteria on sub-680 segment.",
            ai_recommendation="Why: macro deterioration is the driver — loss model already responding via vintage roll, not an FP&A error.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Macro",
            metric_name="GDP growth",
            assumed_value=2.10,
            actual_value=1.85,
            unit="% YoY",
            variance_pct=-11.90,
            ni_impact_usd=-4_200_000,
            period_label="FY2026",
            variance_comment="Soft-landing narrative weakening; consumption decelerating into H2.",
            recommended_action="Re-run NIM sensitivity with a 25-bps lower spend ramp.",
            ai_recommendation="Why: macro softness flows through purchase volume + yield — consistent with payment rate +30 bps.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Macro",
            metric_name="Disposable personal income (DPI)",
            assumed_value=3.40,
            actual_value=3.10,
            unit="% YoY",
            variance_pct=-8.82,
            ni_impact_usd=-3_100_000,
            period_label="May 2026",
            variance_comment="Real DPI compressed by sticky shelter inflation; transfer income flat.",
            recommended_action="Reweight cohort spend ramp curve toward affluent segment.",
            ai_recommendation="Why: directly explains spend-per-active softness — not a behavioral surprise.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Macro",
            metric_name="House price index (HPI)",
            assumed_value=2.80,
            actual_value=2.30,
            unit="% YoY",
            variance_pct=-17.86,
            ni_impact_usd=-1_800_000,
            period_label="May 2026",
            variance_comment="Sun Belt cooling more than expected; collateral LTV eroding at margin.",
            recommended_action="Watch balance-build assumption in HELOC-adjacent customer overlay.",
            ai_recommendation="Why: weak cross-impact on card book — flag for board appendix consistency only.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Macro",
            metric_name="CPI (inflation)",
            assumed_value=2.60,
            actual_value=2.95,
            unit="% YoY",
            variance_pct=13.46,
            ni_impact_usd=-2_700_000,
            period_label="May 2026",
            variance_comment="Shelter stickiness offsets goods deflation more than locked case.",
            recommended_action="Update Fed path sensitivity in ALCO pack; nudge deposit-beta watch.",
            ai_recommendation="Why: feeds into terminal-rate revision; this is the same signal the desk priced.",
        ),

        # ------------- Treasury -------------
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Treasury",
            metric_name="Benchmark interest rate (Fed path)",
            assumed_value=5.25,
            actual_value=5.50,
            unit="%",
            variance_pct=4.76,
            ni_impact_usd=-7_800_000,
            period_label="FY2026",
            variance_comment="Desk moved terminal +25 bps vs lock — ALCO updated NII sensitivity.",
            recommended_action="Refresh sensitivity tables for board appendix; align ALM on revised path.",
            ai_recommendation="Why: path revision on inflation prints — not a model implementation issue.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Treasury",
            metric_name="Cost of funds (COF)",
            assumed_value=4.92,
            actual_value=5.04,
            unit="%",
            variance_pct=2.44,
            ni_impact_usd=-14_300_000,
            period_label="May 2026",
            variance_comment="Wholesale + retail blend pushed higher by promo-CD repricing.",
            recommended_action="ALCO session: confirm hedge roll cadence + deposit promo tier response.",
            ai_recommendation="Why: competitor CD reference rate moved market beta — passthrough confirmed in retail data.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Treasury",
            metric_name="Deposit beta assumptions",
            assumed_value=0.48,
            actual_value=0.54,
            unit="beta",
            variance_pct=12.50,
            ni_impact_usd=-9_600_000,
            period_label="2026 H2",
            variance_comment="Retail passthrough ran 6 weeks ahead of locked-case lag.",
            recommended_action="Re-survey deposit promo book; recalibrate rate-tier ladder.",
            ai_recommendation="Why: structural — competitor pricing pressure, not a model spec issue.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Treasury",
            metric_name="Funding mix (wholesale %)",
            assumed_value=22.00,
            actual_value=21.50,
            unit="%",
            variance_pct=-2.27,
            ni_impact_usd=400_000,
            period_label="May 2026",
            variance_comment="Slight retail-deposit win in Q4 reduces wholesale reliance.",
            recommended_action="Hold; reassess after January reset.",
            ai_recommendation="Why: small positive — TLAC buffer remains comfortably above the floor.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Treasury",
            metric_name="FTP (transfer pricing) — card receivables",
            assumed_value=4.85,
            actual_value=4.92,
            unit="%",
            variance_pct=1.44,
            ni_impact_usd=-9_200_000,
            period_label="May 2026",
            variance_comment="Marginal funding curve steepened; retail beta above locked case.",
            recommended_action="ALCO session: confirm hedge roll + deposit promo tier response.",
            ai_recommendation="Why: competitor CD reference rate moved market beta — not a transfer-pricing error.",
        ),

        # ------------- Portfolio (Product / Product Finance) -------------
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Portfolio",
            metric_name="Attrition rate",
            assumed_value=11.20,
            actual_value=11.85,
            unit="% ann.",
            variance_pct=5.80,
            ni_impact_usd=-6_400_000,
            period_label="May 2026",
            variance_comment="Voluntary churn ticked up; competitor cashback promos taking edge.",
            recommended_action="Activate retention waves on revolver-medium tier; defer new acquisition by 2 weeks.",
            ai_recommendation="Why: competitive churn — Marketing levers (retention) faster than acquisition reset.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Portfolio",
            metric_name="Utilization rate (% of line used)",
            assumed_value=31.50,
            actual_value=29.80,
            unit="%",
            variance_pct=-5.40,
            ni_impact_usd=-7_900_000,
            period_label="May 2026",
            variance_comment="Revolver engagement softer than summer peak; payment rate +30 bps.",
            recommended_action="Test targeted line-increase program on near-prime engaged segment.",
            ai_recommendation="Why: ties back to DPI softness — consumers paying down, not borrowing.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Portfolio",
            metric_name="New accounts (portfolio-level)",
            assumed_value=118000,
            actual_value=124600,
            unit="accounts",
            variance_pct=5.59,
            ni_impact_usd=2_800_000,
            period_label="May MTD",
            variance_comment="Acquisition above plan; digital channel mix higher than assumption.",
            recommended_action="Hold acquisition spend flat; reweight to digital pre-approved.",
            ai_recommendation="Why: digital channel CPA tracking $13 below plan — efficient growth, not a quality issue.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Portfolio",
            metric_name="Activation rate (new accounts)",
            assumed_value=87.50,
            actual_value=85.20,
            unit="%",
            variance_pct=-2.63,
            ni_impact_usd=-3_400_000,
            period_label="May MTD",
            variance_comment="Book-to-active conversion lagging model v3 — direct mail cohort underperforming.",
            recommended_action="Run targeted activation campaign on direct-mail booked-but-not-active segment.",
            ai_recommendation="Why: direct mail booking quality issue, not a product-onboarding problem.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Portfolio",
            metric_name="Spend per active account",
            assumed_value=2847.0,
            actual_value=2710.0,
            unit="USD",
            variance_pct=-4.81,
            ni_impact_usd=-18_500_000,
            period_label="May MTD",
            variance_comment="Discretionary spend pulled forward in October promos; BNPL leakage in youth segment.",
            recommended_action="Reconcile Marketing promo calendar vs. cohort actuals; hold FTP sensitivity 2 reads.",
            ai_recommendation="Why: behavioral softness, not interchange schedule — premium travel still holding yield.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Portfolio",
            metric_name="Balance per active account",
            assumed_value=3120.0,
            actual_value=2985.0,
            unit="USD",
            variance_pct=-4.33,
            ni_impact_usd=-11_200_000,
            period_label="May MTD",
            variance_comment="Receivables build lagging spend velocity; payment rate elevated.",
            recommended_action="Test balance-transfer promo into Q1 to recapture revolver mix.",
            ai_recommendation="Why: ties to higher payment rate — same cohort signaling lower revolve appetite.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Portfolio",
            metric_name="Interchange rate (effective)",
            assumed_value=3.21,
            actual_value=3.18,
            unit="% of spend",
            variance_pct=-0.93,
            ni_impact_usd=-2_100_000,
            period_label="May MTD",
            variance_comment="Premium travel mix slightly lower; merchant category mix shifted toward grocery.",
            recommended_action="Hold; monitor December travel pickup.",
            ai_recommendation="Why: seasonal mix — not an interchange schedule renegotiation issue.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Portfolio",
            metric_name="Rewards expense (contra revenue)",
            assumed_value=185_000_000,
            actual_value=192_000_000,
            unit="USD",
            variance_pct=3.78,
            ni_impact_usd=-7_000_000,
            period_label="May MTD",
            variance_comment="Points accrual higher on partner true-up holiday wave.",
            recommended_action="Validate partner accrual rate vs. forecast; trim Q1 promo spend if needed.",
            ai_recommendation="Why: timing — accrual catches up; not a structural redemption acceleration.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Portfolio",
            metric_name="Network fees",
            assumed_value=42_500_000,
            actual_value=43_100_000,
            unit="USD",
            variance_pct=1.41,
            ni_impact_usd=-600_000,
            period_label="May MTD",
            variance_comment="Volume-tier moved fee rate up modestly; in line with scheme schedule.",
            recommended_action="Hold; renegotiate at next scheme review.",
            ai_recommendation="Why: pure volume-tier effect, not a rate change.",
        ),

        # ------------- Marketing (Product / Marketing) -------------
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Marketing",
            metric_name="Total new accounts (all channels)",
            assumed_value=124600,
            actual_value=126200,
            unit="accounts",
            variance_pct=1.28,
            ni_impact_usd=900_000,
            period_label="May MTD",
            variance_comment="Roll-up tracking +1.3% to plan; digital cohort outperforming.",
            recommended_action="Hold acquisition envelope; reweight Direct Mail toward digital next cycle.",
            ai_recommendation="Why: efficient mix — quality holding (activation rate the open question).",
        ),

        # ------------- Loss (Risk) -------------
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Loss",
            metric_name="Probability of default (PD)",
            assumed_value=2.85,
            actual_value=3.05,
            unit="%",
            variance_pct=7.02,
            ni_impact_usd=-15_800_000,
            period_label="May 2026",
            variance_comment="Vintage curves flat overall; thin-file youth fraud bucket lifting PD.",
            recommended_action="Risk workshop: segment PD overlay by vintage + score band.",
            ai_recommendation="Why: cohort-specific — broad book roll rates still within guardrails.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Loss",
            metric_name="Loss given default (LGD)",
            assumed_value=88.00,
            actual_value=87.40,
            unit="%",
            variance_pct=-0.68,
            ni_impact_usd=600_000,
            period_label="May 2026",
            variance_comment="Recovery process steady; modest improvement on early-bucket recoveries.",
            recommended_action="Hold; revisit after Q1 agency contract refresh.",
            ai_recommendation="Why: collections execution holding; no structural change in recovery curve.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Loss",
            metric_name="Roll rates (current → 30+ DPD)",
            assumed_value=1.35,
            actual_value=1.42,
            unit="%",
            variance_pct=5.19,
            ni_impact_usd=-8_400_000,
            period_label="May MTD",
            variance_comment="Early-stage migration ticked up in 2024 vintage @ 12 MOB; +30 bps vs model.",
            recommended_action="Tighten origination criteria for sub-680 segment; accelerate collections contact.",
            ai_recommendation="Why: vintage-specific signal — early-vintage loss performance is the strongest lifetime predictor; act now.",
        ),
        KeyAssumptionBridgeOut(
            lob="Credit Card",
            category="Loss",
            metric_name="Recoveries assumption",
            assumed_value=22.00,
            actual_value=20.80,
            unit="% of charged-off",
            variance_pct=-5.45,
            ni_impact_usd=-3_900_000,
            period_label="FY2026",
            variance_comment="Agency waterfall + internal recoveries softer than locked case.",
            recommended_action="Run agency RFP refresh; pilot internal-collect timeline shortening.",
            ai_recommendation="Why: macro tailwind into Q1 expected; if not recovering by March, revisit agency mix.",
        ),
    ]

    if lob:
        ll = lob.lower()
        rows = [x for x in rows if x.lob.lower() == ll]

    # Attach the 6-month sparkline trend for every row. Last point == current actual.
    for r in rows:
        r.monthly_trend = _trend_points(r.assumed_value, r.actual_value, r.metric_name)

    return rows


def channel_funnel() -> list[ChannelFunnelOut]:
    ws = date(2026, 5, 4)
    return [
        ChannelFunnelOut(
            week_start=str(ws),
            channel="Digital (Search/Social)",
            applications=125_000,
            booked_accounts=41_000,
            active_accounts=38_200,
            new_account_spend_usd=182_000_000,
            cpa_plan_usd=105,
            cpa_actual_usd=118,
            app_to_book_pct=32.8,
            book_to_active_pct=93.17,
        ),
        ChannelFunnelOut(
            week_start=str(ws),
            channel="Direct Mail",
            applications=89_000,
            booked_accounts=28_000,
            active_accounts=26_500,
            new_account_spend_usd=121_000_000,
            cpa_plan_usd=155,
            cpa_actual_usd=142,
            app_to_book_pct=31.46,
            book_to_active_pct=94.64,
        ),
        ChannelFunnelOut(
            week_start=str(ws),
            channel="Branch",
            applications=12_000,
            booked_accounts=3_100,
            active_accounts=2_900,
            new_account_spend_usd=8_800_000,
            cpa_plan_usd=155,
            cpa_actual_usd=312,
            app_to_book_pct=25.83,
            book_to_active_pct=93.55,
        ),
        ChannelFunnelOut(
            week_start=str(ws),
            channel="Paid Media",
            applications=62_000,
            booked_accounts=18_000,
            active_accounts=17_200,
            new_account_spend_usd=77_000_000,
            cpa_plan_usd=128,
            cpa_actual_usd=135,
            app_to_book_pct=29.03,
            book_to_active_pct=95.56,
        ),
        ChannelFunnelOut(
            week_start=str(ws),
            channel="Affiliate",
            applications=34_000,
            booked_accounts=9_100,
            active_accounts=8_600,
            new_account_spend_usd=41_000_000,
            cpa_plan_usd=88,
            cpa_actual_usd=92,
            app_to_book_pct=26.76,
            book_to_active_pct=94.51,
        ),
    ]


def channel_alerts() -> list[ChannelAlertOut]:
    """Mirrors the Lakeflow pipeline output (infra/lakeflow/channel_alerts_pipeline.py)."""
    return [
        ChannelAlertOut(
            severity="critical",
            title="Paid search conversion −12% WoW",
            body="Digital funnel leakage concentrated in premium travel card SKU. App→Book conversion 32.8% vs plan 36.1%.",
            recommended_action="Shift 15% SEM budget to retargeting cohorts; approve landing page test.",
            sort_order=1,
            channel="Digital (Search/Social)",
            rule_id="conv_wow_lt_neg10",
            rule_threshold="conversion_wow_pct < -10%",
        ),
        ChannelAlertOut(
            severity="warning",
            title="Branch CPA $312 vs $155 plan",
            body="Branch-origin accounts below productivity threshold in 4 metros. CPA 2.0× plan.",
            recommended_action="Pause branch kiosk pilots; redeploy to micro-market affiliates.",
            sort_order=2,
            channel="Branch",
            rule_id="cpa_ratio_gt_2x",
            rule_threshold="cpa_actual_usd / cpa_plan_usd > 2.0",
        ),
        ChannelAlertOut(
            severity="watch",
            title="Direct mail outperforming CPA plan",
            body="Mail cohort showing higher early-stage spend vs model. CPA $142 vs plan $155 — 8.4% favorable.",
            recommended_action="Increase mail volume +8% for December wave.",
            sort_order=3,
            channel="Direct Mail",
            rule_id="cpa_ratio_lt_95pct",
            rule_threshold="cpa_actual_usd / cpa_plan_usd < 0.95",
        ),
    ]
