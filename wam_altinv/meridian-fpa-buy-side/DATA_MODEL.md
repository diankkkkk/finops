# DATA_MODEL.md — Meridian Capital FP&A (synthetic)

> Schema `meridian_fpa.core`. Monthly grain, **2024-01 → 2026-06** (30 months).
> **Current quarter = Q2 2026**, prior = Q1 2026. Fully synthetic, no PII, seeded and
> reproducible (`src/generate_data.py`, `SEED = 20260727`).
>
> **Design principle: everything ties out.** The GL is the master ledger; comp, cloud, and
> allocations all reconcile to it *to the cent*; and the QoQ expense-ratio waterfall is
> derived by differencing the same actuals, so it sums exactly. Because the drivers tie out,
> every AI narrative the demo shows is literally true of the data.

---

## 1. Tables

### Dimensions

| Table | Grain | Key columns |
|---|---|---|
| `dim_strategy` | 1 row / strategy (12) | `strategy_id`, `strategy`, `asset_class`, `fee_bps`, `cost_intensity` |
| `dim_fund` | 1 row / fund (12) | `fund_id`, `fund_name`, `strategy`, `strategy_id`, `custodian`, `asset_class`, `fee_bps`, `cost_intensity` |
| `dim_cost_center` | 1 row / cost center (9) | `cost_center_id`, `cost_center`, `function` |
| `dim_vendor` | 1 row / vendor (20) | `vendor_id`, `vendor_name`, `vendor_category`, `cost_category` |
| `dim_employee` | 1 row / employee (825) | `employee_id`, `team`, `cost_center_id`, `annual_comp_usd`, `start_date`, `end_date`, `cohort` |

- **Funds/strategies** mirror the sibling FundOps demo (Harbor/Summit/Meridian families) for
  cross-demo consistency. `cost_intensity` is the relative cost-to-serve weight of a strategy
  (e.g. Buyout 1.60, Investment Grade 0.70) and drives allocations.
- **`dim_employee.cohort`** = `"baseline"` for the standing org, or
  `"research expansion 2026"` for the **45** quant/ML researchers hired Apr→Jun 2026. This is
  the seed of the whole narrative.

### Facts

| Table | Grain | Rows | Measures |
|---|---|---|---|
| `fact_aum` | period × fund | 360 | `aum_usd` |
| `fact_gl` | period × cost_center × category × vendor (line) | ~2,700 | `amount_usd`, `memo` |
| `fact_headcount` | period × team × cost_center | 270 | `headcount`, `comp_usd` |
| `fact_cloud_billing` | period × cloud vendor × cost_center | 600 | `usage_qty`, `amount_usd`, `service` |
| `fact_allocation` | period × category × fund | 2,160 | `basis`, `driver_value`, `allocated_amount_usd` |
| `fact_plan_budget` | period × category | 180 | `budget_amount_usd` |
| `fact_plan_aum` | period | 30 | `plan_aum_usd` |

- **`fact_gl`** is the **master ledger**: every dollar of OpEx is a line here, tagged with
  cost center, cost category, and vendor.
- **`fact_cloud_billing`** is the granular decomposition of the *cloud* portion of the
  `Technology & Cloud` GL lines (AWS, Databricks, Azure; Snowflake shown as legacy = $0 on
  the research cost center to support a "consolidation" agent action).

## 2. Cost categories & cost centers

**Categories:** Compensation, Technology & Cloud, Market Data, Research, Distribution, Operations.

**Cost centers (function):**
- *Investment Management* — CC10 Portfolio Management, CC11 Quant Research, CC12 Trading & Execution
- *Distribution* — CC20 Sales & Distribution, CC21 Marketing & Brand, CC22 Client Service
- *Operations* — CC30 Fund Operations, CC31 Technology & Data, CC32 Finance & Compliance

## 3. The realism spine (the story, encoded in data)

The board narrative — *"the expense ratio moved; here's why"* — is not narration bolted onto
random numbers. It is **built into the generative process**:

1. **Plan assumed calm:** flat ~48–50 bps expense ratio, steady AUM growth to ~$188B, lean
   3%/yr cost inflation, **no research ramp**. (`fact_plan_budget`, `fact_plan_aum`.)
2. **Reality, Q2 2026 — two real, defensible drivers:**
   - **Cost numerator up:** Meridian hired **45 quant/ML researchers** (Apr→Jun). Their
     all-in comp lifts **Compensation**, and their model-training/backtesting workloads drive
     a **compute spike** booked to the **Quant Research cost center (CC11)** on Databricks/AWS.
     Research-CC cloud spend rises **$6.23M → $9.88M (+59%)** Q1→Q2 — traceable to the hires.
   - **AUM denominator down:** fee compression / flows to passive produce **net outflows**;
     average AUM falls **$188.6B → $181.5B**, mechanically lifting the ratio.
3. **Result:** annualized expense ratio moves **50.37 → 54.53 bps (+4.16 bps)**.

## 4. KPI definitions (single source of truth — used by Phase 2 semantic layer)

- **OpEx (period)** = `SUM(fact_gl.amount_usd)` for the period.
- **Expense ratio (bps, annualized)** = `quarterly_opex × 4 / avg_quarterly_AUM × 10,000`.
  (Monthly form: `monthly_opex × 12 / AUM × 10,000`.)
- **Cost-to-serve (fund)** = `SUM(fact_allocation.allocated_amount_usd)` for the fund / period.
- **Revenue (fund, approx)** = `fact_aum.aum_usd × dim_fund.fee_bps / 10,000` (annual), monthly = `/12`.
- **Contribution margin (fund)** = `revenue − cost_to_serve`; **margin %** = `/ revenue`.
- **Variance** = `actual (fact_gl) − budget (fact_plan_budget)`; **unfavorable** when actual > budget for a cost.

## 5. Allocation methodology (`fact_allocation`)

Each `(period, cost_category)` GL total is distributed across the 12 funds by a driver basis,
using **largest-remainder rounding** so the parts sum to the GL total **exactly**:

| Categories | Basis (`basis` column) | Driver (`driver_value`) |
|---|---|---|
| Distribution, Operations, Market Data | `AUM` | fund AUM in the period |
| Compensation, Research, Technology & Cloud | `AUM×cost-intensity` | AUM × strategy `cost_intensity` |

This makes cost-to-serve higher for complex strategies (hedge, PE, private credit) than for
passive-like fixed income at the same AUM — which is what drives the Unit Economics story.

## 6. Reconciliation proofs (verification gate — all pass)

Emitted by the generator to `data/output/reconciliation_report.json`:

| Check | Result |
|---|---|
| Allocations reconcile to GL (per period × category) | **max abs diff $0.00** ✓ |
| Compensation GL == headcount comp (per period) | **max abs diff $0.00** ✓ |
| Cloud billing == cloud portion of Tech & Cloud GL | **max abs diff $0.00** ✓ |
| QoQ expense-ratio waterfall recomposes to actual | 50.37 + 1.95 (AUM) + 2.20 (costs) = **54.53 bps** ✓ |

**Waterfall detail (Q1→Q2 2026, bps):** start **50.37** → AUM denominator **+1.95** →
Compensation **+0.94** → Technology & Cloud **+1.12** → Market Data **+0.08** →
Distribution **+0.06** → Research **+0.02** → Operations **−0.02** → end **54.53**.

## 7. Regenerate / load

```bash
# regenerate parquet + reconciliation report (deterministic)
.venv/bin/python src/generate_data.py

# load into Unity Catalog once a CREATE CATALOG grant is active
.venv/bin/python src/load_to_uc.py --profile <your-profile> --warehouse <your-warehouse-id> \
    --catalog wam_altinv --schema meridian_fpa_buy_side
```

## 8. Notes / decisions

- **Grain = monthly** to give `ai_forecast()` ≥24 points per series while keeping tables small.
- **Money stored as `DECIMAL(20,2)`** in UC to preserve exact reconciliation (no float drift).
- **Snowflake shown as a legacy cloud vendor at $0 on the research CC** on purpose, so the
  agent can propose a credible "consolidate overlapping data/compute vendors" action later.
- All names, funds, and figures are **fictional**; any resemblance to real firms is incidental.
