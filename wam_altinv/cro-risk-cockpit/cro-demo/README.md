# Global Risk Cockpit

A BarraOne-style institutional portfolio risk management platform built on Databricks. Provides real-time risk analytics, stress testing with Databricks ML-powered Monte Carlo simulation, regulatory compliance monitoring, and executive reporting across multi-fund portfolios.

**Live app:** `https://global-risk-cockpit-7474655815024512.aws.databricksapps.com`

---

## Architecture

```mermaid
graph TB
    subgraph Browser["Browser (React SPA)"]
        UI["React + TypeScript + Recharts"]
        Router["React Router v6"]
        ErrBoundary["Error Boundary"]
        ChatDrawer["Risk Genie ChatDrawer"]
    end

    subgraph DatabricksApp["Databricks App — global-risk-cockpit"]
        FastAPI["FastAPI Server<br/>app.py"]
        Routes["API Routes<br/>/api/*"]
        ChatRoute["chat.py<br/>Genie + LLM fallback"]
        ChatStore["chat_store.py<br/>psycopg2 client"]
        NewsRoute["news.py<br/>yfinance + VADER"]
        MockStore["Mock Store<br/>In-memory fallback"]
        DebugEP["/api/_debug/auth<br/>/api/_debug/chat"]
    end

    subgraph DeltaLake["Unity Catalog — global_risk_cockpit"]
        Positions[("positions<br/>+ dv01, cs01, quantity")]
        FundMetrics[("fund_metrics<br/>11 funds incl. Scotia")]
        VarHistory[("var_history<br/>252-day VaR/ES")]
        RiskLimits[("risk_limits")]
        Breaches[("risk_limit_breaches")]
        NewsSent[("news_sentiment")]
    end

    subgraph Lakebase["Lakebase Postgres — risk-cockpit-db"]
        ChatConv[("risk_cockpit<br/>.chat_conversations")]
        ChatMsg[("risk_cockpit<br/>.chat_messages")]
    end

    subgraph GenAI["Conversational AI"]
        Genie["Genie Space<br/>01f138c1..."]
        Llama["Llama 3.3 70B<br/>formatting model"]
    end

    subgraph MLPlatform["Databricks ML Platform"]
        MLflow["MLflow Experiment<br/>monte_carlo_v1"]
        UCModel["UC Model<br/>monte_carlo_risk_model v1"]
        Endpoint["Serving Endpoint<br/>global-risk-cockpit-mc"]
        RiskUCModel["UC Model<br/>risk_engine v1"]
        RiskEndpoint["Serving Endpoint<br/>global-risk-cockpit-risk-engine"]
    end

    subgraph Auth["Auth"]
        M2M["M2M OAuth<br/>App SP — DATABRICKS_CLIENT_ID"]
        UserOAuth["User OAuth<br/>x-forwarded-access-token<br/>x-forwarded-email"]
        LBCred["Lakebase Credential<br/>identity_type=SERVICE_PRINCIPAL"]
        PAT["PAT Fallback — Local Dev"]
    end

    YahooFinance[("Yahoo Finance<br/>live prices + headlines")]

    %% Browser -> App
    Browser -->|HTTP /api/*| DatabricksApp
    Browser -->|Static assets| DatabricksApp
    ChatDrawer -.->|conv_id, history| ChatRoute

    %% Data plane reads
    Routes -->|SQL Statement API| DeltaLake
    Routes -->|Fallback if SQL fails per-request| MockStore

    %% Chat tier
    ChatRoute -->|natural language Q| Genie
    Genie -->|generates SQL| DeltaLake
    Genie -->|result rows + SQL| ChatRoute
    ChatRoute -->|format response| Llama
    ChatRoute -->|persist user + assistant turns| ChatStore
    ChatStore -->|psycopg2 OAuth login| Lakebase

    %% Stress / risk ML
    Routes -->|POST invocations Monte Carlo| Endpoint
    Endpoint -->|pyfunc predict| UCModel
    UCModel -->|EWMA from| VarHistory
    Routes -->|POST invocations ETF risk| RiskEndpoint
    RiskEndpoint -->|pyfunc predict| RiskUCModel
    RiskUCModel -->|fetches prices| YahooFinance
    MLflow -->|registers| UCModel
    MLflow -->|registers| RiskUCModel

    %% News pipeline
    NewsRoute -->|fetch headlines| YahooFinance
    NewsRoute -->|VADER scoring + write| NewsSent

    %% Auth flows
    DatabricksApp -->|client_credentials| M2M
    Browser -->|browser session OAuth| UserOAuth
    UserOAuth -->|user_email per request| ChatRoute
    M2M -->|mints| LBCred
    LBCred -->|password for SP role| Lakebase
    DatabricksApp -.->|local dev only| PAT
```

---

## Target Users & Personas

| Persona | Primary Pages | Key Need |
|---------|--------------|----------|
| **Portfolio Manager** | Risk Overview, Factor Risk, Attribution, What-If | Fast visibility into active risk, factor bets, and contributor positions before making trades |
| **Risk Manager** | Limit Monitor, VaR Backtesting, Scenarios, Alerts | Independent oversight, stress testing, VaR, limit monitoring, and audit-ready reporting |
| **Head of Market Risk** *(FRTB-aligned)* | Positions, Stress Tests, Risk Alerts, Genie | DV01/CS01 sensitivity views, Expected Shortfall (ES 97.5%), Campisi FI attribution, multi-currency rates and EM credit limit monitoring |
| **CIO / Investment Committee** | IC Dashboard, Risk Overview | Concise portfolio health summaries, manager comparisons, enterprise-level risk aggregation |
| **Treasurer / ALM Officer** | Liquidity, IRRBB, Reg Liquidity Report | LCR/NSFR/HQLA daily monitoring, Basel IRRBB scenario sensitivities (EVE/NII), FR 2052a / OSFI LAR submission lifecycle |
| **Op Risk Officer** | Op Risk | Basel 7 loss-event tracking, KRI dashboard with amber/red thresholds, BIA & SMA capital calculation |
| **CFO / Capital Planner** | Capital, CCAR | CET1/Tier 1/Total Capital ratios, Basel III buffers, 9-quarter CCAR forward stress (Baseline/Adverse/Severely Adverse), capital-actions plan |
| **CRO** | CRO Cockpit | Cross-risk top-of-house view, unified AI signals across Market/Liquidity/IRRBB/Op/Capital/Compliance, AI-generated remediation recommendations with closed-loop What-If integration |

---

## How to Use the App

### 1. Risk Overview `/`

The landing page. Shows the full risk picture for the selected fund in one screen.

- **Fund selector** — top-right dropdown switches between Global Alpha, Macro Opp, and Credit Strat
- **Benchmark selector** — dark navy strip lets you pick from 10 benchmarks (MSCI World, S&P 500, MSCI ACWI, MSCI EM, NASDAQ 100, Russell 2000, Bloomberg Agg, FTSE 100, Euro Stoxx 50, Nikkei 225); Active Risk, Info Ratio, and Beta update dynamically
- **KPI cards** — NAV, Daily P&L, VaR 95%, Active Risk at a glance
- **By Category chart** — click any bar to filter the news feed below and show evidence citations
- **Sentiment Distribution** — click segments to filter; evidence pane shows supporting headlines

---

### 2. Factor Risk `/factor-risk`

Barra-style factor decomposition of portfolio risk.

- Shows factor exposures (Market Beta, Size, Value, Momentum, Quality, Low Volatility, Sector) as bars
- Risk contribution table breaks down each factor's % share of total portfolio VaR
- Select benchmark from the dropdown; Active Risk and Info Ratio update per selection

---

### 3. Attribution `/attribution`

Performance attribution vs. benchmark.

- Toggle between **MTD / QTD / YTD** periods
- **Benchmark Return card** has an inline dropdown to change the benchmark; Active Return recalculates automatically
- Sector attribution waterfall and contribution table

---

### 4. Positions `/positions`

Full position-level view with filtering and sorting.

- Filter by asset class or sector
- Sort by market value, daily P&L, weight %, or VaR contribution
- Color-coded P&L: green positive, red negative

---

### 5. Scenarios (Stress Tests) `/stress-tests`

Monte Carlo stress testing powered by Databricks ML.

**How to run a scenario:**
1. Click any scenario card (2008 Financial Crisis, COVID Crash, Rate Shock, etc.)
2. Wait for simulation — first run may take ~60s to wake the ML endpoint
3. Switch between **Summary** tab and **Monte Carlo** tab

**Summary tab:** Expected NAV impact, P&L by asset class, worst-hit positions table

**Monte Carlo tab:**
- **MLflow provenance panel** — shows whether the result came from the live Databricks Model Serving endpoint or the local fallback
- VaR 95%, VaR 99%, CVaR 95%, Best/Worst case
- Full P&L distribution histogram (10,000 paths)
- Percentile table (p1 through p99)

**ML model details:**
- Registered in Unity Catalog: `serverless_stable_suresh_catalog.global_risk_cockpit.monte_carlo_risk_model v1`
- EWMA-calibrated volatilities (RiskMetrics λ=0.94) from `var_history` Delta table
- Correlated multivariate normal returns across 5 asset classes
- Endpoint: `global-risk-cockpit-mc` (scale-to-zero, CPU, auto-resumes on first call)

---

### 6. What-If Analyzer `/whatif` *(Portfolio Manager)*

Answer "what happens to my risk if I make this trade?" before executing.

**How to use:**
1. Select your fund
2. In the left panel: enter a ticker, select asset class, enter a dollar amount (positive = buy, negative = sell/short)
3. Click **Add** to queue multiple trades
4. Click **Run Analysis**

**Results panel shows:**
- Before vs. After: NAV, VaR 95% ($ and % of NAV), Tracking Error — with directional indicators
- Factor exposure shift: grouped bar chart showing before/after allocation by asset class
- Per-position VaR impact breakdown

---

### 7. Limit Monitor `/limits` *(Risk Manager)*

Live view of all risk limits and their current utilization.

- **Summary cards:** total limits, OK (green), Warning (amber), Breached (red)
- **Limit table:** each limit shows its threshold, current value, and an animated utilization bar
  - Green: < 80% utilization
  - Amber: 80–100% (Warning zone)
  - Red: > 100% (Breach)
- **Breach Log:** timestamped history of all limit events with severity badges, acknowledgement status, and expandable explanations (click the explanation cell to expand)

---

### 8. VaR Backtesting `/backtesting` *(Risk Manager)*

Basel III-compliant backtesting of the VaR model over 250 trading days.

- **Days selector:** 90 / 180 / 250 observation windows
- **Traffic light:** Basel zones based on number of VaR exceptions:
  - 🟢 **Green (0–4 exceptions):** Model acceptable
  - 🟡 **Yellow (5–9 exceptions):** Supervisory review required
  - 🔴 **Red (10+ exceptions):** Escalation required
- **Main chart:** realized daily P&L bars (green/red) overlaid with VaR 95% and VaR 99% lines; exception days are highlighted
- **Exception table:** lists every day VaR was breached with the excess loss amount

---

### 9. Alerts `/risk-alerts`

Active and historical risk alerts across the fund.

- Filter by severity (Critical / Warning) or acknowledgement status
- Click **Acknowledge** to mark an alert as reviewed

---

### 10. Market Intel `/news`

Sentiment-tagged news feed with portfolio impact analysis.

- **Sentiment Distribution** — click a segment (Bullish/Bearish/Neutral) to filter the feed
- **By Category chart** — click a bar to filter by news category (Market/Earnings/Regulatory/Geopolitical); evidence pane shows supporting articles
- News cards show affected tickers and sectors; feeds are dimmed when filters are active

---

### 11. IC Dashboard `/cio` *(CIO / Investment Committee)*

Cross-fund executive view — no fund selector, shows all three funds simultaneously.

- **Summary strip:** Total AUM, Aggregate VaR 95%, Active Alerts, Funds Monitored
- **Health scorecards:** one card per fund with health indicator (🟢/🟡/🔴), all key metrics, and a risk budget utilization bar
- **Comparison table:** side-by-side YTD return, VaR %, Sharpe ratio, Max Drawdown, Active Alerts
- **Risk Budget chart:** horizontal bars showing % of risk budget consumed per fund

---

### 12. Risk Genie (chat) — natural-language risk Q&A

A side-drawer chat (top-right "Genie" button) backed by **Databricks Genie AI/BI** for SQL-grounded answers, with **Llama 3.3 70B** for reply formatting and a multi-fund LLM fallback for comparison questions.

- **Multi-fund context** — Genie is told the user's currently selected fund is the default filter, but the question text is scanned for comparison keywords (`compare`, `vs`, `across`, `both`, `between`, `which fund`); on a hit, the prompt explicitly tells Genie to query across all fund_ids and prefer `GROUP BY fund_id`.
- **AI risk signal lineage** — for questions about named macro signals (Fed hawkish pivot, curve steepener, rate shock, FOMC, JPY swap basis) or "which positions are affected by signal X", the prompt routes Genie to the curated view `risk_signal_lineage_v` (one row per signal × affected ticker, pre-joined to positions and fund metrics), so the answer includes per-position market value, DV01, and uniform-impact estimate rather than a generic position list.
- **Stateful, persistent** — every user/assistant turn is written to **Lakebase Postgres** (`risk-cockpit-db` instance, schema `risk_cockpit`, tables `chat_conversations` + `chat_messages`). On app reload the most recent conversation reloads automatically. Per-user isolation enforced by the SP-bound JOIN on `user_email`.
- **Conversation continuity across fund switches** — switching the fund in the top dropdown no longer resets the chat. The "New conversation" button (circular-arrow icon) explicitly starts a fresh thread; prior threads stay in Lakebase and are listable via `GET /api/chat/conversations`.
- **Audit trail** — every row records `user_email`, `fund_id`, `role`, `content`, `sql_used` (when Genie was used), `source` (`genie+llm` vs `llm-fallback`), `is_error`, `ts`.

**Lakebase auth (non-obvious gotcha):** the app's service principal Postgres role MUST be created via `POST /api/2.0/database/instances/<inst>/roles` with `identity_type: SERVICE_PRINCIPAL`. Raw `CREATE ROLE` SQL produces a `PG_ONLY` role that fails OAuth password auth. The instance also needs `enable_pg_native_login: true`.

---

## Banking-Book & Enterprise Risk Pages

The pages above are **trading-book** (per-fund) views. The pages below are **bank-level** (consolidated treasury / enterprise) views. Header automatically shows a color-coded scope chip — red for trading book, amber for banking book, purple for capital/op risk, blue for executive — and the fund selector hides on bank-level pages.

### 13. Liquidity `/liquidity` *(Treasurer)*

LCR (Liquidity Coverage Ratio), NSFR (Net Stable Funding Ratio), HQLA composition, and daily liquidity monitoring at the bank level.

- **KPI cards** — LCR vs 100% Basel min · NSFR vs 100% min · Total HQLA · Net 30d Outflows
- **HQLA composition donut** — Level 1 (sovereigns + central bank reserves), Level 2A (agency MBS 15% haircut), Level 2B (corp IG 50% haircut)
- **Cash flow ladder** — inflows vs outflows by maturity bucket (Overnight → 5y+)
- **Funding mix table** — by category (Retail Deposits / Operational / Wholesale Unsecured / Secured-Repo / Term-FHLB) with cost-bps and stable-share
- **Intraday peak chart** — last 7 days of peak intraday liquidity gap by hour

---

### 14. IRRBB `/irrbb` *(ALM Officer)*

Interest Rate Risk in the Banking Book — Basel BCBS d368 prescribed scenarios.

- **6 prescribed shocks** — Parallel Up/Down ±200bp, Steepener, Flattener, Short Rate Up/Down
- **ΔEVE bar chart** — Economic Value of Equity sensitivity per scenario, color-coded by Basel 15% outlier threshold breach
- **12-month NII projection** — line chart per scenario showing forward Net Interest Income trajectory
- **Repricing gap** — assets vs liabilities by maturity bucket showing asset-sensitive vs liability-sensitive positioning
- **NMD assumptions table** — Non-Maturity Deposit behavioral assumptions: beta, decay rate, core stable share, effective duration

---

### 15. Reg Liquidity Report `/regulatory` *(Treasurer / Reg Reporting)*

Daily regulatory liquidity report in Fed FR 2052a / OSFI LAR schedule format.

- **Sticky submission banner** — live submission lifecycle for today's report: Data Capture → In Reconciliation → Approved → Filed. Shows deadline countdown, line-item reconciliation progress, validation errors, and 10-day track record (% on-time)
- **HQLA line-item schedule** — Fed-format breakdown: Cash & Balances at Federal Reserve, US Treasury Securities, US Agency Securities, US Agency MBS, Foreign Sovereign 0% RW, Corp IG L2B, Equities L2B
- **30-day outflows breakdown** — by counterparty type per Fed schedule (Retail / SMB / Operational / Non-op Wholesale / Unsecured / Secured)
- **Top counterparty concentrations** — top 10 unsecured funding providers + secured by collateral type
- **Intraday by payment system** — Fedwire / CHIPS / ACH / SWIFT peak net gaps for the latest day

---

### 16. Op Risk `/op-risk` *(Op Risk Officer)*

Operational risk per Basel framework — loss events, KRIs, and BIA/SMA capital.

- **KPI cards** — Net losses YTD, loss event count, KRI status (red / amber count), Op Risk SMA capital
- **Basel 7 event types bar chart** — net losses over 24 months by category (Internal Fraud / External Fraud / Employment / Clients / Damage / BCP / Execution)
- **KRI dashboard** — every tracked KRI with current value, amber/red thresholds, trend, and breach count. Color-coded gauges (red/amber/green)
- **Op Risk Capital chart** — BIA (Basic Indicator Approach) vs SMA (Standardised Measurement Approach) per business line
- **Recent loss events table** — drill into individual events with severity, status, root cause, and reported-to-regulator flag

---

### 17. Capital Adequacy `/capital` *(CFO / Capital Planner)*

Daily capital adequacy stack and Basel III buffer monitoring.

- **5 KPI cards** — CET1 Ratio, Tier 1 Ratio, Total Capital, Leverage Ratio, Buffer Headroom (vs min + CCB + GSIB surcharge + countercyclical buffer)
- **90-day capital ratio trend** — all 4 ratios on one chart with regulatory minimum reference lines
- **RWA decomposition** — stacked bar by business line: Credit / Market / Op / CVA RWA components (Basel III SA / FRTB SA / SMA approaches)
- **Stress capital bridge** — single-shot capital impact under 3 CCAR scenarios (Baseline / Adverse / Severely Adverse) with breach flag if capital action is required

---

### 18. CCAR Capital Plan `/ccar` *(CFO / Capital Planner)*

Fed CCAR / OSFI ICAAP forward stress with 9-quarter capital ratio projections.

- **Trough summary cards** — CET1 trough per scenario with PASS / BUFFER HIT / BREACH badges
- **CET1 trajectory chart** — 9-quarter forward CET1 ratio under all 3 scenarios with Basel reference lines (4.5% min and 7.0% min+CCB)
- **Scenario picker** — drill into Baseline / Adverse / Severely Adverse for PPNR vs losses chart and macro path detail
- **CCAR submission history** — past 5 cycles with result (Pass / Conditional Pass / Objected), CET1 trough, and findings
- **Proposed capital actions table** — quarterly dividends + buybacks + issuances per scenario
- **Re-run CCAR (MLflow-tracked)** — header button kicks off the pyfunc `CCARProjectionModel`. Each run is logged to MLflow Experiments (params, per-scenario trough metrics, 162-cell projection artifact) and the model is registered in UC at `serverless_stable_suresh_catalog.global_risk_cockpit.ccar_projection_model`. The result panel shows the run_id and a one-click link to the MLflow run for SR 11-7 validator drill-down.

---

### 19. CRO Cockpit `/cro` *(CRO)*

**Cross-risk top-of-house view — the consolidating page.** Unified pulse across all 6 risk categories with closed-loop AI recommendations.

- **3 hero cards** — Today's risk picture (active signal count + critical/warning split + net impact), AI recommendations (pre-computed remediation count + high-confidence subset), Regulatory posture (CET1 / LCR / IRRBB / FR 2052a status)
- **Risk category pulse tiles** — 6 clickable tiles for Market / Liquidity / IRRBB / Capital / Op Risk / Compliance with primary KPI, secondary metrics, and active-signal badge. Click any tile to drill to the detailed page
- **Cross-risk signal feed with AI recommendations** — every active signal from any risk category in one prioritized list (Critical → Warning → Info). Click any signal to expand:
  - **2-3 AI-generated remediation recommendations** per signal (Llama 3.3 70B): `reduce` / `hedge` / `rotate` / `hold` / `raise_funding` / `request_capital` types
  - Each recommendation shows title, rationale, confidence score, execution complexity, and estimated impact recovery ($ and % of signal)
  - **"Send to What-If →" button** on market-signal recommendations — pre-loads the trade basket into the What-If Analyzer via sessionStorage; user clicks Analyze and sees full risk impact in <1 second
- **Closed-loop AI workflow**: signal → recommendation → simulation → ready-to-execute trade

---

## Technical Stack

| Layer | Technology |
|-------|-----------|
| Frontend | React 18, TypeScript, Vite, Tailwind CSS, Recharts, React Router v6, Error Boundary |
| Backend | FastAPI, Python 3.11, Uvicorn, psycopg2-binary, databricks-sdk |
| Data | Databricks Delta Lake (Unity Catalog), Statement Execution API |
| Chat persistence | Databricks Lakebase (Postgres 16), OAuth-bound SP role |
| ML | MLflow, Databricks Model Serving, pyfunc, EWMA calibration |
| Conversational AI | Databricks Genie AI/BI + Llama 3.3 70B (formatting) |
| Auth | Databricks M2M OAuth (app runtime), PAT fallback (local dev), Lakebase native OAuth |
| Deployment | Databricks Apps (serverless) |

---

## Data & Funds

Eleven funds are available in the fund selector across four tiers:

**Private funds** — mock risk data (holdings not public)

| Fund ID | Fund Name | Typical NAV |
|---------|-----------|-------------|
| `GLOBAL_ALPHA` | Global Alpha Fund | ~$1.2B |
| `MACRO_OPP` | Macro Opportunities Fund | ~$900M |
| `CREDIT_STRAT` | Credit Strategies Fund | ~$750M |

**ETF funds** — real risk metrics computed by the MLflow Risk Engine endpoint from live Yahoo Finance price data

| Fund ID | Fund Name | Benchmark | Typical NAV |
|---------|-----------|-----------|-------------|
| `GLOBAL_CORE_EQ` | Global Core Equity | MSCI World (EFA) | ~$2.1B |
| `WORLD_QUALITY` | World Quality Factor | MSCI World (EFA) | ~$1.4B |
| `FINANCIALS_TILT` | Financials Tilt | MSCI World (EFA) | ~$850M |
| `MULTI_MANAGER` | Multi-Manager | MSCI ACWI (ACWI) | ~$3.2B |

**Fixed Income funds** — mock risk data; Bloomberg-style factor model (Rates, Credit, Carry, Curve, Convexity)

| Fund ID | Fund Name | Benchmark | Typical NAV | Style |
|---------|-----------|-----------|-------------|-------|
| `US_CORE_AGG` | US Core Aggregate Bond Fund | Bloomberg US Aggregate | ~$521M | IG core: UST + Agency MBS + IG Credit, dur ~6.2Y |
| `GLOBAL_CREDIT_OPP` | Global Credit Opportunities Fund | Bloomberg Global HY | ~$285M | Multi-sector: IG/HY + EM sov/corp + bank loans + AT1, dur ~4.1Y |

**Scotia GBM books** — synthetic books tailored for a Head of Market Risk demo (FRTB-aligned: Expected Shortfall, DV01/CS01 sensitivities, Campisi attribution, OSFI-aware news)

| Fund ID | Fund Name | Benchmark | Typical NAV | Style |
|---------|-----------|-----------|-------------|-------|
| `SCOTIA_GBM_RATES` | GBM Global Rates Book | Bloomberg Global Aggregate Treasuries | ~$680M | Multi-currency rates: CAD/UST/Bund/Gilt/JGB + swap spreads, DV01 ~$572K |
| `SCOTIA_GBM_LATAM` | GBM LatAm Credit Book | JPM EMBI Global Diversified | ~$420M | EM USD sovereigns + EM corp + Canadian bank credit + CDS hedges, CS01 ~$150K |

Fixed Income funds re-render the Factor Risk page with FI-specific groups (Rates / Credit / Curve / Convexity) and style exposures (Duration, Spread Duration, Credit Quality, Carry OAS) instead of equity factors. The Attribution page uses FI sector buckets.

For the **Scotia GBM books** specifically:

- The **Positions** page surfaces `DV01` and `CS01` columns (institutional bond-trader convention: $ P&L per +1bp curve / spread shift) and hides Beta. Quantity is reported in $1K par units.
- The **Stress Tests** page renames `CVaR 95%` → **Expected Shortfall (ES, 97.5%)** — the FRTB IMA regulatory metric — and prefixes the picker with "FRTB-aligned Pre-Canned Scenarios". The Scotia books default-select `2008_gfc` for one-click demo.
- The **Attribution** page swaps the Brinson–Hood–Beebower framing for **Campisi Fixed-Income Attribution**: effects relabel as "Curve / Country / Issue Selection / Cross Effect", with sector buckets like "Canada Govt", "US Treasury", "Argentina Sovereign", "Pemex 10Y", "Canadian Bank Credit", "CDS Hedges".
- The **Factor Risk** page swaps equity factors for FI factors: Rates Level, Curve Shape, Country, Currency, Carry/Roll, Credit Spread, Default Risk.
- The **News** page auto-defaults to the `Regulatory` category and surfaces three quick-filter chips: `Canadian Banks` (RY/TD/BNS/BMO/CM/NA on TSX), `OSFI / FRTB`, `EM Credit` (EMB/EWZ/EWW + LatAm sovereign tickers).

Re-seed FI data with `python seed_fi_funds.py`; re-seed Scotia books with `python seed_scotia_funds.py` (both idempotent — DELETEs then re-INSERTs).

The app uses **live Delta Lake data** when the Databricks SQL warehouse is reachable. If unavailable, it automatically falls back to a deterministic in-memory mock store with 50+ positions across Equity, Fixed Income, FX, Commodity, and Derivatives.

---

## Local Development

```bash
# Backend
cd global-risk-cockpit
pip install -r requirements.txt
export DATABRICKS_HOST=fevm-serverless-stable-suresh.cloud.databricks.com
export DATABRICKS_TOKEN=<your-pat>
python app.py          # runs on :8000

# Frontend (separate terminal)
cd frontend
npm install
npm run dev            # runs on :5173, proxies /api to :8000
```

### Reproducible Delta seeds

All 30+ Delta tables under `serverless_stable_suresh_catalog.global_risk_cockpit`
are seeded by these idempotent Python scripts (CREATE OR REPLACE + INSERT;
re-run any time to reset state):

| Phase | Script | Tables |
|-------|--------|--------|
| Trading-book core (pre-existing) | `seed_delta.py`, `seed_scotia_funds.py`, `seed_fi_funds.py`, `seed_position_var_history.py`, `seed_trades.py`, `seed_yield_curves.py`, `seed_risk_signals.py` | positions, fund_metrics, var_history, risk_limits, risk_limit_breaches, trades, order_book, risk_signals, etc. |
| **Phase 1 · Banking Book** | `seed_banking_book.py` | liquidity_daily, funding_sources, cashflow_ladder, intraday_liquidity_obs, irrbb_scenarios, irrbb_eve_sensitivity, irrbb_nii_projection, repricing_gap, nmd_assumptions |
| **Phase 2 · Reg + Op Risk** | `seed_regulatory_op_risk.py` | regulatory_liquidity_daily, funding_concentrations, regulatory_intraday_supp, regulatory_submission_status, op_loss_events, key_risk_indicators, op_risk_capital |
| **Phase 3 · Capital + CCAR** | `seed_capital_ccar.py` | rwa_components, capital_stack, ccar_scenarios, ccar_projections, capital_actions_plan, ccar_submission_history, stress_capital_impact |
| **Phase 4 · Cross-Risk AI** | `seed_cross_risk_signals.py` | risk_signal_recommendations + ALTER risk_signals (adds risk_category, entity) |

Each script uses the `fevm-suresh` Databricks CLI profile and warehouse
`cf2f0bfeff1b2c61`. Edit the constants at the top of each script to target a
different workspace / warehouse / catalog.

To rebuild the full multi-risk Lakehouse from scratch:

```bash
# Step 1 — Lakehouse base tables
python seed_banking_book.py
python seed_regulatory_op_risk.py
python seed_capital_ccar.py
python seed_cross_risk_signals.py

# Step 2 — Capability-infusion infrastructure
python setup_op_risk_ai.py            # Vector Search endpoint + DELTA_SYNC index on op_loss_events
python setup_liquidity_pipeline.py    # UC volumes + 14 days of sample drops + Lakeflow pipeline
```

| Capability script | What it provisions |
|---|---|
| `setup_op_risk_ai.py` | Enables CDF on `op_loss_events`, creates VS endpoint `grc-vs-endpoint`, creates DELTA_SYNC index `op_loss_events_idx`. Drives the "AI Incident Triage" panel on `/op-risk`. |
| `setup_liquidity_pipeline.py` | Creates UC volumes, generates and uploads 14 days of treasury/funding/intraday source drops, registers and runs the `grc-liquidity-pipeline` Lakeflow Declarative Pipeline. Drives the "Live Lakeflow Pipeline" panel on `/liquidity`. |

### Genie space configuration

The Risk Genie space `01f138c1028b17b2bd4291fab85f7580` is reconfigured by
`setup_genie_space.py` (idempotent):

```bash
python setup_genie_space.py
```

Stages:

1. **Space metadata** — display name, description, 30 registered Delta tables, 13 sample-question starter chips. Set via `PATCH /api/2.0/data-rooms/{id}`.
2. **App SP permission** — grants `CAN_RUN` on the space to the Databricks Apps runtime service principal so chat-route Genie calls succeed.
3. **General Instructions** — the load-bearing `text_instructions` block. The Genie space PATCH for this is schema-strict (sorted `column_configs`, `join_specs`, max-1 `text_instructions`), so the script prints the source file + paste-URL instead of trying to PATCH automatically. **One-time manual paste**:
   - Open the URL shown by the script (`{host}/genie/rooms/{space_id}`)
   - Settings → **General Instructions**
   - Paste the full contents of `docs/genie-space-instructions.md`
   - Save

Re-running `setup_genie_space.py` refreshes layers 1 + 2 deterministically. Layer 3 persists across runs once pasted.

---

## Deploy to Databricks Apps

```bash
# 1. Build frontend
cd frontend && npm run build

# 2. Upload changed files
databricks workspace import /Workspace/Users/<you>/global-risk-cockpit/frontend/dist/index.html \
  --file frontend/dist/index.html --format RAW --overwrite --profile fevm-suresh

# 3. Deploy
databricks apps deploy global-risk-cockpit \
  --source-code-path /Workspace/Users/<you>/global-risk-cockpit \
  --profile fevm-suresh
```

---

## Risk Engine Model (ETF Funds)

The 4 ETF portfolios (GLOBAL_CORE_EQ, WORLD_QUALITY, FINANCIALS_TILT, MULTI_MANAGER) use a **real risk computation engine** registered as an MLflow model in Unity Catalog and deployed as a Databricks serverless Model Serving endpoint.

### Architecture

```
FastAPI (analytics route)
    ↓  POST /serving-endpoints/global-risk-cockpit-risk-engine/invocations
Databricks Model Serving (CPU, scale-to-zero)
    ↓  pyfunc predict()
RiskEngineModel (UC: serverless_stable_suresh_catalog.global_risk_cockpit.risk_engine)
    ↓  yf.download() — top-30 constituents + factor proxies, 252 trading days
Yahoo Finance
    ↓  returns computed risk metrics
{total_risk, active_risk, TE, beta, Sharpe, IR, VaR 95%, factor_groups, style_exposures, MCTR}
```

### What is computed

| Metric | Method |
|---|---|
| Total Risk | Annualised portfolio volatility from 252-day daily returns |
| Active Risk (TE) | Std dev of (portfolio − benchmark) daily return series |
| Beta | `Cov(r_p, r_bm) / Var(r_bm)` |
| Sharpe | `(annualised_return − 5%) / total_risk` |
| Info Ratio | `annualised_active_return / tracking_error` |
| VaR 95% | 5th percentile of historical daily returns |
| Factor groups | OLS betas vs SPY, IWM, QQQ, MTUM, USMV; variance attribution |
| MCTR | `Cov(r_i, r_p) / σ_p` — marginal contribution to risk per position |

### Demo narrative

> *"The risk metrics you're seeing for the ETF portfolios aren't hardcoded — they're computed in real-time by an MLflow model registered in Unity Catalog and served from a Databricks serverless inference endpoint. The same governance, versioning, and lineage that applies to your production ML models applies here. You can see the model in UC Explorer, inspect its input/output schema, roll back to a prior version, or A/B test a new covariance model — without touching the app."*

### Databricks features showcased

| Feature | How it appears |
|---|---|
| MLflow + Unity Catalog | Model at `serverless_stable_suresh_catalog.global_risk_cockpit.risk_engine` |
| Model Serving (serverless) | Real-time inference, CPU, auto-scales to zero |
| UC Lineage | Delta positions → risk engine model → serving endpoint |
| Model versioning | Each risk-logic update = new version; prior versions preserved |
| Governed access | UC permissions control who can invoke the endpoint |

### Re-registration

To update the risk engine logic and publish a new model version:

```bash
# 1. Upload the updated script
databricks workspace import \
  /Workspace/Users/<your-user>/global-risk-cockpit/tools/register_risk_engine.py \
  --file tools/register_risk_engine.py --format RAW --overwrite --profile fevm-suresh

# 2. Create job (first time only)
databricks jobs create --json @tools/register_risk_engine_job.json --profile fevm-suresh

# 3. Run registration
databricks jobs run-now --job-id <id> --profile fevm-suresh

# 4. Update serving endpoint to new version
databricks api put /api/2.0/serving-endpoints/global-risk-cockpit-risk-engine/config \
  --profile fevm-suresh --json '{
    "served_entities": [{
      "entity_name": "serverless_stable_suresh_catalog.global_risk_cockpit.risk_engine",
      "entity_version": "<new_version>",
      "workload_size": "Small",
      "scale_to_zero_enabled": true,
      "workload_type": "CPU"
    }]
  }'
```

The serving endpoint caches results for 24 hours in the FastAPI app layer, so the first call after a cache miss will wake the endpoint (~60–90s cold start from scale-to-zero). Subsequent calls within 24h are instant.

---

## Monte Carlo Model — Re-registration

To recalibrate and re-register the MLflow model with fresh VaR history:

```bash
# Create a Databricks job pointing to:
# /Workspace/Users/.../global-risk-cockpit/tools/register_mc_model.py
# Run on a cluster with DBR 14.x+ (MLflow pre-installed)
databricks jobs run-now --job-id <id> --profile fevm-suresh
```

The notebook queries the last 252 days of `var_history`, applies EWMA (λ=0.94) to back out implied volatilities, scales asset-class vols proportionally, and registers a new model version in Unity Catalog. The serving endpoint picks up the new version automatically when updated.

## CCAR Projection Model — Re-registration

`server/ml_models/ccar_model.py` is a deterministic pyfunc that returns the full 162-cell (3 scenarios × 9 quarters × 6 business lines) CCAR projection. It is registered in UC under `serverless_stable_suresh_catalog.global_risk_cockpit.ccar_projection_model` and is invoked by every `POST /api/ccar/rerun` request — each call lands a fresh MLflow run for SR 11-7 audit.

Re-register (idempotent — creates a new model version, leaves prior versions in place):

```bash
databricks jobs submit --profile fevm-suresh --json '{
  "run_name": "register_ccar_model",
  "tasks": [{"task_key": "register",
             "spark_python_task": {"python_file": "/Workspace/Users/<your-user>/global-risk-cockpit/register_ccar_model.py"},
             "environment_key": "default"}],
  "environments": [{"environment_key": "default",
                    "spec": {"client": "2", "dependencies": ["mlflow", "pandas"]}}]
}'
```

Replay any past CCAR run from a notebook:

```python
import mlflow
m = mlflow.pyfunc.load_model("models:/serverless_stable_suresh_catalog.global_risk_cockpit.ccar_projection_model/1")
projection = m.predict({"initial_cet1_usd": 9.8e9, "total_rwa_usd": 54.8e10, "cycle_year": 2026})
```

## Data collection

To measure this demo's adoption, the app reports a usage event when a page is opened, through [dbdemos-tracker](https://github.com/databricks-field-eng/dbdemos-tracker): the page, the workspace id and, for @databricks.com users only, a SHA-256 hash of the email; nothing else. It shows who uses it by team on its go/buildpad page, and is used for that only, not for marketing. To disable it, set the environment variable `DBDEMOS_TRACKER_DISABLED=1` (in the app's environment).
