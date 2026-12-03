# GENIE_CONTEXT.md — Ask Meridian (AI/BI Genie space)

> Curated context for the **Ask Meridian** Genie space over `meridian_fpa.core`. Paste the
> instructions + synonyms + sample SQL into the Genie space's *Instructions* and *Example
> SQL* / *Trusted assets*. The benchmark set at the bottom is the Phase-3 verification gate
> (target 20/20). Load the semantic-layer views (`sql/01`, `sql/02`) first — Genie should
> prefer them over raw facts.

---

## Space instructions (paste into Genie "Instructions")

You are the FP&A analyst assistant for **Meridian Capital**, a $180B AUM buy-side asset
manager. Answer questions about **operating expenses, the expense ratio, unit economics,
budget variance, technology/cloud TCO, and the reforecast**. Rules:

- **Expense ratio** is always **annualized basis points (bps)** = `OpEx × (12/months) / AUM × 10000`.
  Prefer the pre-built views `v_expense_ratio_monthly` and `v_expense_ratio_quarterly`.
- A **rising expense ratio or an actual above budget for a cost is UNFAVORABLE.**
- "Cost to serve", "allocated cost", and "fully-loaded cost" all mean
  `fact_allocation.allocated_amount_usd` (already reconciles to the GL).
- "Margin" = **contribution margin** = revenue − cost-to-serve; use `v_unit_economics`.
- The **current quarter is Q2 2026**; **prior quarter is Q1 2026**. "This quarter" = 2026-Q2.
- Money columns are `DECIMAL`; format as USD. Periods are `'YYYY-MM'` strings.
- Prefer the semantic views over raw `fact_gl`/`fact_allocation` unless the user asks for line detail.
- When asked "why" a number moved, use `fn_qoq_waterfall('2026-Q1','2026-Q2')`.

## Table & column glossary

- `v_expense_ratio_monthly(period, period_date, opex_usd, aum_usd, plan_opex_usd, plan_aum_usd, expense_ratio_bps, plan_expense_ratio_bps)`
- `v_expense_ratio_quarterly(fiscal_quarter, q_opex_usd, q_avg_aum_usd, expense_ratio_bps, plan_expense_ratio_bps)`
- `v_variance_by_category(period, cost_category, actual_usd, budget_usd, variance_usd, variance_pct, variance_flag)`
- `v_unit_economics(period, fund_name, strategy, asset_class, aum_usd, revenue_usd, cost_to_serve_usd, contribution_margin_usd, margin_pct, cost_to_serve_bps)`
- `v_tco_by_vendor(period, vendor_name, vendor_category, cost_category, spend_usd)`
- `v_reforecast_expense_ratio(period, forecast_ratio_bps, forecast_ratio_lo_bps, forecast_ratio_hi_bps, plan_ratio_bps)`
- `fact_gl(period, cost_center_id, cost_category, vendor_id, amount_usd, memo)` — master ledger
- `fact_cloud_billing(period, vendor_id, vendor_name, cost_center_id, service, usage_qty, amount_usd)`
- `fact_headcount(period, team, cost_center_id, headcount, comp_usd)`
- `dim_fund`, `dim_strategy`, `dim_cost_center`, `dim_vendor`, `dim_employee(...,cohort)`

## Synonyms

| User says | Means |
|---|---|
| expense ratio, cost ratio, OpEx ratio, ER | `expense_ratio_bps` |
| cost to serve, fully-loaded cost, allocated cost | `cost_to_serve_usd` |
| margin, profitability | `contribution_margin_usd` / `margin_pct` |
| overspend, over budget, unfavorable | `variance_flag = 'Unfavorable'` (actual > budget) |
| tech spend, cloud spend, platform cost | `cost_category = 'Technology & Cloud'` |
| research team, quant team | `team = 'Quant Research'` / `cost_center_id = 'CC11'` |
| the new hires, research expansion | `dim_employee.cohort = 'research expansion 2026'` |
| this quarter / last quarter | 2026-Q2 / 2026-Q1 |

## Example / trusted SQL (paste as example queries)

```sql
-- Expense ratio this quarter vs last, with the move
SELECT fiscal_quarter, expense_ratio_bps, plan_expense_ratio_bps
FROM v_expense_ratio_quarterly WHERE fiscal_quarter IN ('2026-Q1','2026-Q2');

-- Why did it move? Additive bps waterfall
SELECT * FROM fn_qoq_waterfall('2026-Q1','2026-Q2');

-- Margin-dilutive funds this month
SELECT fund_name, strategy, margin_pct, contribution_margin_usd
FROM v_unit_economics WHERE period='2026-06' ORDER BY margin_pct ASC;

-- Research cost-center cloud spend by vendor over time
SELECT period, vendor_name, SUM(amount_usd) usd
FROM fact_cloud_billing WHERE cost_center_id='CC11'
GROUP BY period, vendor_name ORDER BY period;

-- Unfavorable categories this quarter
SELECT cost_category, SUM(variance_usd) var_usd
FROM v_variance_by_category WHERE period LIKE '2026-0[456]'
GROUP BY cost_category HAVING SUM(variance_usd) > 0 ORDER BY var_usd DESC;
```

---

## Benchmark question set (Phase-3 gate — target 20/20)

Grade each: does Genie return the correct number / rows using the intended view? Record
pass/fail in `data/output/genie_benchmark_grades.json` after running against the live space.

1. What is the expense ratio for Q2 2026? *(≈54.5 bps, `v_expense_ratio_quarterly`)*
2. How did the expense ratio change from Q1 to Q2 2026? *(+~4.2 bps)*
3. Is Q2 2026 favorable or unfavorable vs. plan? *(unfavorable, above plan)*
4. Why did the expense ratio move this quarter? *(`fn_qoq_waterfall` — AUM + comp + tech)*
5. What was total OpEx in Q2 2026? *(≈$247M)*
6. What is average AUM in Q2 2026? *(≈$181.5B)*
7. Which funds are margin-dilutive in June 2026? *(lowest `margin_pct`)*
8. What is the contribution margin of the Buyout fund in June 2026?
9. Which strategy has the highest cost-to-serve in bps?
10. What is the cost-to-serve for the Private Credit fund in June 2026?
11. Which cost categories are unfavorable to budget in June 2026? *(Compensation, Technology & Cloud)*
12. How big is the Compensation variance in June 2026?
13. Why is Technology & Cloud over budget? *(research compute spike on CC11)*
14. Show cloud spend for the Quant Research cost center by vendor.
15. How much did research cost-center cloud spend grow from Q1 to Q2 2026? *(~59%)*
16. How many researchers were hired in the 2026 research expansion? *(45)*
17. What are the top 5 technology/cloud vendors by spend in June 2026?
18. What does the reforecast say the expense ratio will be by December 2026?
19. What is the forecast confidence interval for December 2026?
20. Which custodian holds the most AUM?
21. What is Meridian's total AUM in June 2026? *(≈$181B)*
22. Compare Databricks vs. Snowflake spend on the research cost center. *(Snowflake legacy ≈ $0)*
