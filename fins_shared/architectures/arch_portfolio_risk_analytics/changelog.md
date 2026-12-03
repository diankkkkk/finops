# Changelog — arch_portfolio_risk_analytics

## v2026.06 (2026-06-23) — initial

- First authored. Created because the arch matcher scored all 4 prior catalog entries below 35 against Capital Group "Tyche" (UCO `aAvVp000000OXkPKAW`) — a buyside portfolio risk analytics platform, a pattern the catalog did not cover.
- Pattern: multi-vendor market data + IBOR/OMS positions → Lakeflow ingest → Spark risk engine (VaR/ES, Monte Carlo, factor & scenario fan-out) + MLflow model lifecycle → Delta medallion under Unity Catalog → AI/BI risk dashboards + Genie risk Q&A + Lakebase/Model Serving intraday app.
- Distinct from `arch_regulatory_stress_testing` (sellside CCAR/DFAST/SAS-Grid + submission deadline): this is buyside, vendor-risk-system (Aladdin/MSCI/Axioma) or in-house-grid displacement, with intraday/ad-hoc and own-the-factor-model drivers.
- Outcome Map cells served (primary): Buyside › Risk Management › Portfolio Risk Analytics; also Market & Credit Risk, Liquidity & Concentration Risk, and Drive Growth › Portfolio Construction › Factor & Risk Models.
- Seed reference kit: Capital Group Tyche (UNVALIDATED draft).
