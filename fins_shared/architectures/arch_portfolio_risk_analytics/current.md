# Reference Architecture — Portfolio Risk Analytics Platform (CURRENT)

> **Version:** `v2026.06` (live, just authored).
> **Earlier versions:** none yet (this is the first version).
> **Maintained by:** TBD.

![Portfolio Risk Analytics Platform reference architecture](./diagram.png)

## Pattern

A buyside (asset manager / hedge fund / pension / sovereign wealth) **portfolio risk analytics platform** — the system that computes and serves risk metrics (VaR / expected shortfall, factor and sensitivity exposures, scenario and stress P&L, concentration, liquidity, ex-ante tracking error) across positions and market data for PMs, risk committees, and client reporting. The incumbent is typically a packaged vendor risk system (BlackRock Aladdin, MSCI RiskMetrics/BarraOne, Bloomberg PORT, Qontigo/Axioma) and/or an in-house grid (Python/Scala or SAS on a fixed compute cluster, sometimes a kdb+ tick store) sitting on top of a separate data warehouse that lands market-data vendor feeds and IBOR/OMS positions.

The architectural physics: portfolio risk is an embarrassingly-parallel compute problem (Monte Carlo paths, scenario shocks, per-position factor decomposition) bolted onto a data-integration problem (reconciling multi-vendor market data with the firm's positions as of a consistent point in time). A fixed-size grid serializes the overnight risk run and cannot burst for ad-hoc or intraday what-if; a vendor black-box constrains the factor model to the vendor's taxonomy and bills per seat/asset; and the position/market data lives in a warehouse separate from the compute, forcing nightly extracts that make intraday risk impossible. The lakehouse collapses this: vendor feeds and IBOR positions land in Delta under Unity Catalog (one governed copy, point-in-time correct), the risk engine runs distributed on Spark and bursts elastically for scenario fan-out, MLflow versions the factor/pricing models, and results serve straight back to PMs via SQL/AI-BI, Genie, and a low-latency serving tier — replacing per-seat vendor lock-in with an owned, customizable, compute-elastic platform on governed data.

## Current Reference Stack

| Layer | Component |
|---|---|
| Source — market data | Vendor feeds (Bloomberg, LSEG/Refinitiv, ICE, MSCI/Barra, S&P) — prices, curves, vol surfaces, factor returns, reference/security master |
| Source — positions | IBOR / OMS / accounting book positions and transactions (as-of, point-in-time) |
| Incumbent being displaced/augmented | Vendor risk system (Aladdin, MSCI RiskMetrics/BarraOne, Bloomberg PORT, Axioma) and/or in-house grid (SAS, Python/Scala on fixed cluster, kdb+ tick store) + separate DW |
| Batch + incremental ingest | Lakeflow Declarative Pipelines / Auto Loader — vendor feeds + position snapshots into UC-governed Delta, with point-in-time conformance |
| Risk engine | Spark distributed compute — VaR / expected shortfall (historical, parametric, Monte Carlo), factor & sensitivity (Greeks) decomposition, scenario/stress P&L, ex-ante tracking error; bursts elastically for fan-out |
| Model lifecycle | MLflow — versioned pricing/factor models registered as PyFunc; experiment tracking for model-risk validation and backtesting |
| Scenario & aggregation | Spark fan-out across N scenarios/shocks; risk results aggregated to portfolio / sleeve / firm hierarchies, written to scenario-keyed Delta tables |
| Storage | Delta Lake medallion under Unity Catalog (raw vendor feeds → conformed risk factors + point-in-time positions → risk results), partitioned by as-of date + scenario |
| Governance | Unity Catalog — fine-grained access per book/strategy (Chinese-wall separation), full lineage market-data→factor→risk number, audit-grade logging, data-quality expectations on vendor feeds |
| Consumption — risk reporting | AI/BI Dashboards — exposures, VaR, factor attribution, limit monitoring for risk committee and PMs |
| Consumption — analyst Q&A | Genie — natural-language risk queries ("which factors drove the drawdown in the EM sleeve last week?") |
| Consumption — intraday / app | Lakebase + Model Serving — low-latency risk and what-if for PM-facing apps and pre-trade checks |
| Consumption — client/regulatory | Client risk reporting + regulatory feeds (UCITS/AIFMD risk, Form PF) via governed extracts |

## When to use

**Customer signals indicating fit:**

- Buyside firm running portfolio/market risk on a packaged vendor system (Aladdin, MSCI, Axioma, Bloomberg PORT) and feeling per-seat/per-asset cost, factor-taxonomy lock-in, or inability to customize models
- In-house risk grid (SAS, Python/Scala on a fixed cluster, or kdb+) that serializes the overnight run and cannot burst for ad-hoc or intraday what-if
- Market-data vendor feeds and IBOR/OMS positions living in a separate warehouse, forcing nightly extracts and blocking intraday risk
- Demand for distributed Monte Carlo / large scenario fan-out that the incumbent grid cannot scale to in the risk window
- Need for Chinese-wall separation across books/strategies with auditable, governed access to the same risk data
- Model-risk validation / backtesting requirement that needs versioned models and reproducible historical re-runs
- Appetite to own and customize the factor/pricing model rather than accept a vendor black box

**Outcome Map cells primarily served:**

- Buyside / Protect the Firm / Risk Management / **Portfolio Risk Analytics** (primary)
- Buyside / Protect the Firm / Risk Management / **Market & Credit Risk**
- Buyside / Protect the Firm / Risk Management / **Liquidity & Concentration Risk**
- Buyside / Drive Growth / Portfolio Construction / **Factor & Risk Models** (when the same factor library feeds construction/optimization)

## When NOT to use

- Regulatory stress-testing program (CCAR / DFAST / FRTB / ICAAP) with a SAS Grid model-execution chain and submission deadline — use [`arch_regulatory_stress_testing`](../arch_regulatory_stress_testing/current.md)
- Pure data-warehouse migration with no risk-compute layer — use [`arch_edw_modernization`](../arch_edw_modernization/current.md)
- Real-time CDC from a transactional system of record — use [`arch_streaming_cdc_to_lakehouse`](../arch_streaming_cdc_to_lakehouse/current.md)
- Document/unstructured research synthesis — use [`arch_multi_agent_research_assistant`](../arch_multi_agent_research_assistant/current.md)
- Pure tick-store / market-data-capture replacement with no portfolio-level risk aggregation — that is a market-data platform pattern, not portfolio risk analytics

## Common Variations

| Variation | When applied |
|---|---|
| Augment-not-replace the vendor system | When Aladdin/MSCI stays the book of record but the lakehouse takes ad-hoc, custom-factor, and large-scenario compute the vendor can't scale to |
| kdb+ / tick-store displacement for the market-data tier | When an expensive kdb+ estate feeds the risk engine and the customer wants the market-data lake on Delta (often paired with a curve/vol-surface build) |
| In-house factor model on MLflow vs vendor factor library | When the customer wants to own and version the factor/pricing model rather than consume a vendor taxonomy |
| Intraday / pre-trade risk via Lakebase + Model Serving | When PMs need low-latency what-if and pre-trade limit checks, not just overnight batch |
| Chinese-wall access topology via Unity Catalog | When information-barrier rules require strict per-book/strategy separation on shared risk data |
| Distributed Monte Carlo with Spark UDFs / pandas UDFs | When the VaR/ES methodology is simulation-heavy and the incumbent grid serializes the paths |
| Delta Sharing to clients / OCIO model | When risk output is delivered to external clients or an outsourced-CIO platform without copying data |

## Reference Diagrams

See the diagram at the top of this page (`diagram.png`).

- **Canonical "after" diagram (v2026.06):** Market-data vendor feeds + IBOR positions → Lakeflow ingest → Spark risk engine (VaR/Monte Carlo/factor) + MLflow model lifecycle + scenario fan-out → Delta Lake medallion under Unity Catalog → AI/BI risk dashboards + Genie risk Q&A + Lakebase/Model Serving intraday app.
- **Style:** see [`architectures/DIAGRAM_STYLE.md`](../DIAGRAM_STYLE.md). Regenerate via `tool/velocitykit/render/diagram.py`.
- **Before-state diagrams are customer-specific** — each incumbent (Aladdin vs MSCI vs in-house grid vs kdb+) differs. Each referencing kit captures its customer's specific before-state.

## Reference Kits

- [`velocity-kits/kits/unvalidated/portfolio-risk-analytics/capital-group/`](../../velocity-kits/kits/unvalidated/portfolio-risk-analytics/) — Capital Group "Tyche" risk analytics platform (UNVALIDATED draft pending account-team validation).

## Version policy

- Date-stamped (`v2026.06`).
- Bumped when a current-stack component is materially replaced.
- Minor edits (new variations, OM cells covered) → in-place edit of current.md + changelog entry. No new snapshot file.
- Major bumps: copy current.md → new `vYYYY.MM.md` snapshot, then update current.md.
- Historical version files are frozen — never edited after a new version supersedes them.
