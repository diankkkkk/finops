# Genie space knowledge — paste-back recipes

The `create_or_update_genie` MCP tool only handles **tables + sample
questions + description + warehouse_id**. It does NOT handle:

- **Instructions** (free-text knowledge / business context)
- **Joins** (declared inter-table relationships)
- **SQL Expressions** (reusable formulas)
- **Trusted Queries** (NL → SQL few-shot pairs)

When re-deploying to a fresh workspace, the recipe is:

1. Run `create_or_update_genie` for each of the 4 spaces with the blocks
   in **Section A** below — that gets you tables + sample qs + description.
2. Open each space in the Genie UI → paste the **Instructions / Joins /
   SQL Expressions / Trusted Queries** blocks from **Section B** into the
   matching tabs.

This whole document is the source of truth for that paste-back step.

**Every column / category / table reference in Section B was verified
against live schemas in financial_services on 2026-05-28.** If a future
seed pipeline reshapes any of these tables, refresh Section B before
re-deploying — Genie will silently produce wrong answers if Instructions
or Trusted Queries reference columns that no longer exist.

---

## Section A — Programmatic config (MCP payload)

These blocks survive a re-create through `create_or_update_genie`. Run
each as a separate MCP call.

### Bond Risk Insights

```yaml
space_id:        01f153e8d91a1ee09045506180e3dd89  # existing space — replace on fresh workspace
display_name:    Bond Risk Insights
warehouse_id:    75fd8278393d07eb                  # e2-demo-west · Serverless Starter
description: >
  US fixed income — bond ETF performance across Treasury, IG Corporate,
  High Yield, Mortgage-Backed, Municipal, Emerging Markets, TIPS,
  Convertibles, Floating Rate, Aggregate, Agency, Leveraged Loans, and
  Preferred; Treasury yield curves; corporate spread indices (US IG
  Master OAS = BAMLC0A0CM, US HY Master OAS = BAMLH0A0HYM2, plus IG /
  HY by rating). Treasury yields are DGS1MO..DGS30; 2s10s spread is
  T10Y2Y.

table_identifiers:
  - financial_services.helix_data_provider.bond_etf_universe
  - financial_services.helix_data_provider.bond_etf_prices_daily
  - financial_services.helix_data_provider.fred_series

sample_questions:
  - "What's happening in IG credit right now? Walk me through where spreads are, who moved this week, and what I should watch."
  - "If the curve steepens by 50bps over the next quarter, which of my bond ETFs takes the worst hit and why?"
  - "Is the HY-to-IG spread differential telling me anything actionable? Show me where it sits historically and whether we're at an inflection."
  - "I have a long-duration Treasury position. Stress-test it against the worst quarter in the last 5 years and tell me what would have happened."
  - "Build me a quick brief on the Treasury curve right now — shape, what's changed, and what it implies for credit."
  - "Compare HY by rating (BB vs B vs CCC) — where's the most stress relative to history?"
  - "Which bond ETFs have been the most/least correlated to the 10-year yield over the last 6 months, and why does that matter?"
```

### Equity Markets

```yaml
space_id:        01f153e8e3d71d73af81eb15e6f34da4
display_name:    Equity Markets
warehouse_id:    75fd8278393d07eb
description: >
  S&P 500-style equity universe with daily prices, factor exposures
  (Quality / Momentum / Value / Low Vol z-scores), ESG + climate scores,
  carbon intensity, top institutional holders, news events, and the
  earnings calendar. Use equity_universe_enriched for everything
  factor / ESG / holder related; use equity_universe + equity_prices_daily
  for price-only or basic universe queries.

table_identifiers:
  - financial_services.helix_data_provider.equity_universe
  - financial_services.helix_data_provider.equity_universe_enriched
  - financial_services.helix_data_provider.equity_prices_daily
  - financial_services.helix_data_provider.corporate_actions
  - financial_services.helix_data_provider.news_events
  - financial_services.helix_data_provider.earnings_calendar

sample_questions:
  - "Give me a one-paragraph brief on where the S&P 500 sits today — what's leading, what's lagging, what changed this week."
  - "Which sector looks expensive on Quality and cheap on Value right now? Tell me what stocks drive that."
  - "I'm overweight Tech and underweight Financials — what's the risk profile look like, and which names are the biggest exposures?"
  - "Which names had the biggest earnings surprises this quarter and how did the stock react?"
  - "Show me the top ESG laggards (B / CCC) in the universe with their carbon intensity."
  - "Find quality compounders with rising momentum — positive Quality and Momentum z-scores, market cap > $50B."
  - "What does the news flow look like across Financials this week?"
```

### Stress Testing & Capital

```yaml
space_id:        01f153e8ea431d5cb9a38460cf121026
display_name:    Stress Testing & Capital
warehouse_id:    75fd8278393d07eb
description: >
  Top-25 US banks + DFAST-style supervisory macro scenarios. Quarterly
  bank financials are in LONG format (statement / line_item / value),
  not wide. Common metrics are pivots from this long table — see the
  trusted queries for the canonical pattern. Three macro scenarios —
  Baseline (current path), Adverse (modeled on 2007-2010 GFC paths),
  and Severely Adverse (modeled on 1980-1983 Volcker-era paths). The
  scenarios run quarterly across the 7 macro variables: Federal Funds
  Rate, 3-Month / 2-Year / 10-Year Treasury Yields, Unemployment Rate,
  CPI All Urban Consumers, Industrial Production.

table_identifiers:
  - financial_services.helix_data_provider.bank_universe
  - financial_services.helix_data_provider.bank_financials_quarterly
  - financial_services.helix_data_provider.macro_scenarios

sample_questions:
  - "Which GSIB has shown the weakest equity trajectory over the last 7 quarters?"
  - "Compare the three macro scenarios for the 10-Year Treasury — what's the spread between Baseline and Severely Adverse?"
  - "Show me Net Income trends for the GSIBs over the last 8 quarters."
  - "How does Unemployment evolve across the three scenarios? Show me as a chart."
  - "Which Regional banks have the weakest Tangible Book Value growth?"
  - "Build a scenario-vs-baseline comparison for Federal Funds Rate over the next 8 quarters."
```

### Research & Insights

```yaml
space_id:        01f15530ae591e57ba6352435835337c
display_name:    Research & Insights
warehouse_id:    75fd8278393d07eb
description: >
  50 analyst notes (unstructured markdown) with a ticker-mentions bridge
  table that joins notes to the S&P 500 universe and daily prices. The
  point is cross-domain Q&A — "what does the research say AND how has
  the call played out in the market since." Reports are tagged by
  category (Equity, ESG, Climate, Macro, Cross-Asset, Factor, Backtest,
  Methodology) and region (Global, US, EMEA, APAC).

table_identifiers:
  - financial_services.helix_data_provider.analyst_reports
  - financial_services.helix_data_provider.report_ticker_mentions
  - financial_services.helix_data_provider.equity_universe
  - financial_services.helix_data_provider.equity_prices_daily

sample_questions:
  - "Which research notes mention AAPL, and how have they played out since publication?"
  - "What's the analyst consensus on Energy lately? Pull notes from the last 6 months."
  - "Find recent notes on ESG that mention specific tickers, and show me realized returns since."
  - "Which tickers are the most-mentioned across the research corpus?"
  - "Pull notes tagged 'Backtest' — what methodologies do they describe?"
  - "Show me research published since 2025-Q1 in the Macro category."
```

---

## Section B — Manual paste-back (Genie UI)

These blocks DO NOT survive `create_or_update_genie`. After running
Section A, open each Genie space in the workspace UI and paste each
block into the matching tab. Every column / line-item / category value
below was verified against live data on 2026-05-28.

### How the Genie Instructions tab maps to this doc

The Genie UI's "Instructions" panel has FOUR sub-tabs:

| Sub-tab | What it holds | Doc section |
|--|--|--|
| **Text** | Free-text glossary / business context | "Instructions" block |
| **Joins** | Declared inter-table relationships | "Joins" block |
| **SQL Exp...** | Calculated measures + calculated fields | "SQL Expressions" block |
| **SQL Que...** | Trusted-query examples (NL → SQL pairs) | "Trusted Queries" block |

**SQL Expressions** split into two flavors:
- **+ Add calculated measure** — aggregation (uses MAX/SUM/AVG/COUNT)
- **+ Add calculated field** — per-row calc (no aggregate)

Each SQL Expression block in this doc is **explicitly labeled** with
`**TYPE:** MEASURE` or `**TYPE:** FIELD` so you click the right button.

**SQL Queries (Trusted Queries)** dialog has fields:
- **Question** ← the `**Q:** "…"` line from this doc
- **Code** ← the SQL block
- **Parameters** ← only if the SQL has `:param`-style placeholders (most don't)
- **Usage Guidance** ← optional one-liner on when this example applies (paste the `**Usage:**` line where one is given)

### Canonical metric views — already deployed in financial_services.helix_data_provider

Aggregations that need to be consistent across Genie spaces +
dashboards + workbench + MCP consumers are deployed as **UC Metric
Views** rather than per-room SQL Expressions. This means: edit the
metric view once, every consumer updates on the next read.

| Metric view | Measures | Used by |
|--|--|--|
| `metrics.ig_hy_oas_spread` | `ig_oas_bp`, `hy_oas_bp`, `hy_minus_ig_bp` | Bond Risk |
| `metrics.treasury_curve_2s10s` | `dgs10_pct`, `dgs2_pct`, `spread_bp` | Bond Risk |
| `metrics.policy_rate_path` | `effr_pct` | Bond Risk + Stress Testing |
| `metrics.bank_net_income_qoq` | `net_income_usd` (joined to bank_universe — dims include `category`, `bank_name`) | Stress Testing |
| `metrics.sector_ytd_total_return` | `ytd_total_return_pct`, `latest_close` | Equity Markets |
| `metrics.sector_dividend_yield_ttm` | `ttm_dividends_per_share`, `ttm_dividend_yield_pct` | Equity Markets |

These metric views are **already added to the matching Genie spaces'
table_identifiers**. Query their measures with `MEASURE(<measure_name>)`:

```sql
SELECT sector, ROUND(MEASURE(ytd_total_return_pct), 2) AS avg_ytd_pct
FROM financial_services.helix_data_provider.sector_ytd_total_return
GROUP BY sector ORDER BY avg_ytd_pct DESC;
```

**What this means for SQL Expressions paste-back: skip the MEASUREs
that are already in a metric view.** Each space's SQL Expressions
block below only lists what you DO need to add (mostly per-row FIELDs
plus a few table-bound MEASUREs that aren't yet a metric view).

### 1. Bond Risk Insights

#### Instructions
```
This space covers US fixed income. Bond ETFs are tradable proxies for
asset classes; FRED series are the underlying market data.

KEY SERIES (fred_series.series_id):
- BAMLC0A0CM   = US IG Master OAS (bps)
- BAMLH0A0HYM2 = US HY Master OAS (bps)
- BAMLC0A1CAAA, BAMLC0A2CAA, BAMLC0A3CA, BAMLC0A4CBBB = IG OAS by rating (AAA, AA, A, BBB)
- BAMLH0A1HYBB, BAMLH0A2HYB, BAMLH0A3HYC = HY OAS by rating (BB, B, CCC)
- DGS1MO, DGS3MO, DGS1, DGS2, DGS3, DGS5, DGS7, DGS10, DGS20, DGS30 = Treasury yields (%)
- T10Y2Y       = 10-Year minus 2-Year Treasury spread (curve indicator, in %)
- fred_series rows ALSO carry `category` (Corporate Spread / Credit / Macro
  / Treasury Yield) and `sub_category` for grouping in dashboards.

ASSET CLASSES (bond_etf_universe.asset_class — use these EXACT strings):
  Treasury, IG Corporate, High Yield, Mortgage-Backed, Municipal,
  Emerging Markets, TIPS, Convertibles, Floating Rate, Aggregate,
  Agency, Leveraged Loans, Preferred.

CONVENTIONS:
- The column is `asset_class`, NOT `category` or `sector`.
- "Spreads" means OAS unless the user says otherwise.
- "The curve" means DGS1MO..DGS30 plotted by tenor.
- "Historical context" = at least 3 years of FRED history.
- When the user asks "is X actionable?" / "what should I watch?",
  synthesize across spreads + curve + ETF performance. Don't dump rows.
- Round bps to whole bps; round yields to 2 decimal places.
- "My bond ETFs" / "my holdings" with no specific tickers — ask which
  tickers if unstated.
```

#### Joins

Genie's Joins dialog wants Left Table, Right Table, Join Condition,
Relationship Type, and Instructions per join. One join here:

**Join 1**
- **Left Table:** `bond_etf_prices_daily`
- **Right Table:** `bond_etf_universe`
- **Join condition:** `ticker = ticker`
- **Relationship Type:** Many to One
- **Instructions:** Many daily price rows per ETF; one universe row per ETF (asset_class lives there).

No declared join between FRED and ETF tables — they share `date` as the time key but live in separate keyspaces. Add a join here only if a future analytical question needs to combine them directly.

#### SQL Expressions

**Nothing to paste here for Bond Risk.** All the useful aggregations
(`ig_oas_bp`, `hy_oas_bp`, `hy_minus_ig_bp`, `dgs10_pct`, `dgs2_pct`,
`spread_bp`, `effr_pct`) are deployed as UC Metric Views in
`financial_services.helix_data_provider` — Genie sees them via the metric views
already in this space's table_identifiers and can call them with
`MEASURE(<measure_name>)`. YTD return for a bond ETF needs a window
join — covered by a Trusted Query below, not a one-line measure.

Skip the SQL Expressions tab for this space.

#### Trusted Queries

**Q:** *"Show me the IG and HY OAS over the last 6 months"*
```sql
SELECT date,
       ROUND(MEASURE(ig_oas_bp), 2)      AS ig_bp,
       ROUND(MEASURE(hy_oas_bp), 2)      AS hy_bp,
       ROUND(MEASURE(hy_minus_ig_bp), 2) AS hy_minus_ig_bp
FROM financial_services.helix_data_provider.ig_hy_oas_spread
WHERE date >= DATEADD(MONTH, -6, CURRENT_DATE)
GROUP BY date
ORDER BY date;
```
**Usage Guidance:** Uses the governed `ig_hy_oas_spread` metric view — same numbers Genie returns will show up in any AI/BI dashboard or workbench query that calls `MEASURE(ig_oas_bp)`.

**Q:** *"What's the current Treasury curve?"*
```sql
WITH latest AS (
  SELECT MAX(date) AS d FROM financial_services.helix_data_provider.fred_series WHERE series_id = 'DGS10'
)
SELECT series_id, value
FROM financial_services.helix_data_provider.fred_series, latest
WHERE series_id IN ('DGS1MO','DGS3MO','DGS1','DGS2','DGS3','DGS5','DGS7','DGS10','DGS20','DGS30')
  AND date = latest.d;
```

**Q:** *"Which bond ETFs had the strongest correlation with the 10-year Treasury yield over the last 6 months? Show me as a chart."*
```sql
WITH cutoff AS (SELECT DATEADD(MONTH, -6, CURRENT_DATE) AS d),
yields AS (
  SELECT date, value AS dgs10
  FROM financial_services.helix_data_provider.fred_series, cutoff
  WHERE series_id = 'DGS10' AND date >= cutoff.d
),
returns AS (
  SELECT p.ticker, p.date,
         (p.adj_close / LAG(p.adj_close) OVER (PARTITION BY p.ticker ORDER BY p.date) - 1) AS daily_ret
  FROM financial_services.helix_data_provider.bond_etf_prices_daily p, cutoff
  WHERE p.date >= cutoff.d
)
SELECT r.ticker, u.asset_class, CORR(r.daily_ret, y.dgs10) AS corr_with_10y
FROM returns r
JOIN yields y ON y.date = r.date
JOIN financial_services.helix_data_provider.bond_etf_universe u ON u.ticker = r.ticker
WHERE r.daily_ret IS NOT NULL
GROUP BY r.ticker, u.asset_class
ORDER BY corr_with_10y DESC;
```

**Q:** *"What's the YTD return for each bond ETF?"*
```sql
WITH yearstart AS (
  SELECT ticker, MIN(date) AS d0
  FROM financial_services.helix_data_provider.bond_etf_prices_daily
  WHERE date >= DATE_TRUNC('YEAR', CURRENT_DATE)
  GROUP BY ticker
),
prices AS (
  SELECT p.ticker,
         MAX_BY(p.adj_close, p.date) AS px_now,
         MAX_BY(p.adj_close, CASE WHEN p.date = y.d0 THEN p.date END) AS px_yearstart
  FROM financial_services.helix_data_provider.bond_etf_prices_daily p
  JOIN yearstart y ON y.ticker = p.ticker
  GROUP BY p.ticker
)
SELECT p.ticker, u.asset_class,
       ROUND((p.px_now / NULLIF(p.px_yearstart, 0) - 1) * 100, 2) AS ytd_return_pct
FROM prices p
JOIN financial_services.helix_data_provider.bond_etf_universe u ON u.ticker = p.ticker
ORDER BY ytd_return_pct DESC;
```

**Q:** *"Break that down by asset class"*
```sql
WITH cutoff AS (SELECT DATEADD(MONTH, -6, CURRENT_DATE) AS d),
yields AS (
  SELECT date, value AS dgs10
  FROM financial_services.helix_data_provider.fred_series, cutoff
  WHERE series_id = 'DGS10' AND date >= cutoff.d
),
returns AS (
  SELECT p.ticker, p.date,
         (p.adj_close / LAG(p.adj_close) OVER (PARTITION BY p.ticker ORDER BY p.date) - 1) AS daily_ret
  FROM financial_services.helix_data_provider.bond_etf_prices_daily p, cutoff
  WHERE p.date >= cutoff.d
),
per_ticker AS (
  SELECT r.ticker, u.asset_class,
         CORR(r.daily_ret, y.dgs10) AS corr_with_10y
  FROM returns r
  JOIN yields y                                      ON y.date = r.date
  JOIN financial_services.helix_data_provider.bond_etf_universe u ON u.ticker = r.ticker
  WHERE r.daily_ret IS NOT NULL
  GROUP BY r.ticker, u.asset_class
)
SELECT asset_class,
       ROUND(AVG(corr_with_10y), 3) AS avg_corr_with_10y,
       COUNT(*)                     AS n_etfs
FROM per_ticker
GROUP BY asset_class
ORDER BY avg_corr_with_10y DESC;
```

### 2. Equity Markets

#### Instructions
```
This space covers the S&P 500-style equity universe (503 names) — daily
prices, sector/sub-industry, factor exposures, ESG + climate scores,
carbon intensity, top institutional holders, news feed, and earnings.

KEY POINT: factor exposure columns are PREFIXED with `factor_`:
  factor_quality, factor_momentum, factor_value, factor_low_vol
Z-scores roughly in [-2, +2]; positive = favorable on that factor.

ENRICHED COMPANY TABLE (equity_universe_enriched) is the canonical
"everything about a ticker" table. Key columns:
  ticker, name, sector, sub_industry, hq_city, hq_country
  mkt_cap_usd_b      (market cap in BILLIONS — already scaled)
  employees_k, founded
  factor_quality, factor_momentum, factor_value, factor_low_vol
  esg_letter         (AAA / AA / A / BBB / BB / B / CCC)
  esg_score          (numeric, 15-45 range)
  climate_letter     (A / B / C / D)
  carbon_intensity_t_per_m_rev
  top_holder_1, top_holder_1_pct, top_holder_2, top_holder_2_pct,
  top_holder_3, top_holder_3_pct
  last_close, pct_chg_1d, pct_chg_1w, pct_chg_1m, pct_chg_ytd

CONVENTIONS:
- "Quality" / "Momentum" / "Value" / "Low Vol" — ALWAYS prefix with
  `factor_` when writing SQL (e.g., `factor_quality > 0.5`).
- "Large cap" means mkt_cap_usd_b > 50. "Mid cap" means 2-10.
- "Recent news" defaults to last 30 days from news_events.event_date.
- "Earnings surprise" = surprise_pct (positive = beat).
- "ESG laggards" = esg_letter IN ('B', 'CCC'); "ESG leaders" = esg_letter
  IN ('AAA', 'AA', 'A').
- "My watchlist" / "my book" with no specific tickers — ask.
- When asked to "walk me through" a ticker, combine news + earnings +
  factor profile + holders into ONE narrative — not four lists.
- For sector questions, prefer GICS `sector`. `sub_industry` is for
  drilling deeper.
- Round percentages to 1 decimal place.
```

#### Joins

Five joins, all keyed on `ticker`. Paste each into the Joins dialog
with the inputs below.

**Join 1**
- **Left Table:** `equity_prices_daily`
- **Right Table:** `equity_universe`
- **Join condition:** `ticker = ticker`
- **Relationship Type:** Many to One
- **Instructions:** Many daily rows per ticker; one universe row per ticker.

**Join 2**
- **Left Table:** `equity_universe_enriched`
- **Right Table:** `equity_universe`
- **Join condition:** `ticker = ticker`
- **Relationship Type:** One to One
- **Instructions:** One row per ticker on each side — enriched table adds factor/ESG/holder columns to the base universe.

**Join 3**
- **Left Table:** `corporate_actions`
- **Right Table:** `equity_universe`
- **Join condition:** `ticker = ticker`
- **Relationship Type:** Many to One
- **Instructions:** Many dividend/split events per ticker over time; one universe row.

**Join 4**
- **Left Table:** `news_events`
- **Right Table:** `equity_universe`
- **Join condition:** `ticker = ticker`
- **Relationship Type:** Many to One
- **Instructions:** Many news events per ticker; use for "what's the news flow on X" questions.

**Join 5**
- **Left Table:** `earnings_calendar`
- **Right Table:** `equity_universe`
- **Join condition:** `ticker = ticker`
- **Relationship Type:** Many to One
- **Instructions:** Multiple quarterly rows per ticker; one universe row.

#### SQL Expressions

**Paste these three as calculated FIELDs** (per-row, no aggregate) on
`equity_universe_enriched`. The aggregated YTD return and TTM dividend
yield are already in metric views — query those via `MEASURE()` and
skip them here.

---

**TYPE:** FIELD
**Table:** `equity_universe_enriched`
**Name:** `composite_factor_score`
**Code:**
```sql
(equity_universe_enriched.factor_quality
 + equity_universe_enriched.factor_momentum
 + equity_universe_enriched.factor_low_vol) / 3.0
```
**Synonyms:** `composite z, multi-factor score, blended factor`
**Instructions:** Equal-weighted Quality + Momentum + Low Vol composite. Use as the default scoring lens when the user asks for "best blended factor" / "multi-factor leaders."

---

**TYPE:** FIELD
**Table:** `equity_universe_enriched`
**Name:** `mkt_cap_bucket`
**Code:**
```sql
CASE
  WHEN equity_universe_enriched.mkt_cap_usd_b >= 50 THEN 'Large'
  WHEN equity_universe_enriched.mkt_cap_usd_b >= 2  THEN 'Mid'
  ELSE 'Small'
END
```
**Synonyms:** `cap bucket, size bucket, large/mid/small`
**Instructions:** Categorize names by market cap (in $B). "Large" = $50B+, "Mid" = $2-$10B, "Small" = under $2B. Use for size-tilt questions.

---

**TYPE:** FIELD
**Table:** `equity_universe_enriched`
**Name:** `esg_tier`
**Code:**
```sql
CASE
  WHEN equity_universe_enriched.esg_letter IN ('AAA','AA','A')  THEN 'Leaders'
  WHEN equity_universe_enriched.esg_letter IN ('BBB','BB')      THEN 'Mid'
  ELSE 'Laggards'
END
```
**Synonyms:** `ESG bucket, ESG rating tier, ESG leader/laggard`
**Instructions:** Bucket the ESG letter rating. Leaders = AAA/AA/A; Mid = BBB/BB; Laggards = B/CCC.

---

Note: `pct_chg_ytd` is already a column on `equity_universe_enriched` —
no need to declare a calculated field for it.

#### Trusted Queries

**Q:** *"Which sector is leading YTD?"*
```sql
SELECT sector,
       ROUND(MEASURE(ytd_total_return_pct), 2) AS avg_ytd_pct
FROM financial_services.helix_data_provider.sector_ytd_total_return
GROUP BY sector
ORDER BY avg_ytd_pct DESC;
```
**Usage Guidance:** Uses the governed `sector_ytd_total_return` metric view. Same number resolves in Genie, dashboards, MCP, SQL.

**Q:** *"Show me Quality vs Value by sector"*
```sql
SELECT sector,
       ROUND(AVG(factor_quality), 2) AS avg_quality,
       ROUND(AVG(factor_value),   2) AS avg_value,
       COUNT(*) AS n_names
FROM financial_services.helix_data_provider.equity_universe_enriched
GROUP BY sector
ORDER BY avg_quality DESC;
```

**Q:** *"Find quality compounders with rising momentum — large cap"*
```sql
SELECT ticker, name, sector, mkt_cap_usd_b,
       factor_quality, factor_momentum, pct_chg_ytd
FROM financial_services.helix_data_provider.equity_universe_enriched
WHERE mkt_cap_usd_b >= 50
  AND factor_quality > 0.5
  AND factor_momentum > 0
ORDER BY factor_quality + factor_momentum DESC
LIMIT 25;
```

**Q:** *"Top ESG laggards with high carbon intensity"*
```sql
SELECT ticker, name, sector, esg_letter, esg_score, carbon_intensity_t_per_m_rev
FROM financial_services.helix_data_provider.equity_universe_enriched
WHERE esg_letter IN ('B', 'CCC')
ORDER BY carbon_intensity_t_per_m_rev DESC NULLS LAST
LIMIT 25;
```

### 3. Stress Testing & Capital

#### Instructions
```
This space covers the top-25 US banks plus DFAST-style supervisory
macro scenarios.

THREE TABLES:

1. bank_universe (25 rows) — the bank list. Columns:
   - ticker      (the primary key — JOIN ON ticker, NOT bank_id)
   - name        (e.g., "JPMorgan Chase & Co.")
   - category    one of: GSIB, Large, Regional, Custodian, Broker, Specialty

2. bank_financials_quarterly (~9,600 rows, LONG FORMAT). Columns:
   - ticker, period_end (date — quarter-end), statement, line_item, value
   - statement is one of: 'balance_sheet', 'income'
   - line_item is the metric name as a string (e.g., 'Stockholders Equity',
     'Net Income', 'Total Assets', 'Total Revenue', 'Tangible Book
     Value', 'Net Interest Income')
   - 7 quarters of history per bank: 2024-09-30 through 2026-03-31
   - To get a wide-format view, PIVOT in the query (see trusted queries).

3. macro_scenarios — DFAST-style supervisory paths. Columns:
   - scenario             ('Baseline', 'Adverse', 'Severely Adverse')
   - scenario_description (one-line summary)
   - quarter_end_date     (when this projected quarter lands)
   - window_start, window_end (the historical period the scenario is
     modeled on — Adverse uses 2007-2010 GFC paths, Severely Adverse
     uses 1980-1983 Volcker-era paths, Baseline projects forward)
   - quarter_offset       (Q0, Q1, Q2... from scenario start)
   - series_id, variable_name (the variable, e.g., '10-Year Treasury
     Yield (%)' — units in parentheses)
   - value

CONVENTIONS:
- bank_financials_quarterly is LONG — never assume wide columns like
  `cet1_ratio` or `roe`. Pivot using CASE WHEN line_item = '…' THEN
  value END inside an aggregate.
- The dataset does NOT track CET1 ratio directly. Use 'Common Stock
  Equity' or 'Stockholders Equity' as the capital proxy. If the user
  asks for "capital ratio," compute it as Stockholders Equity / Total
  Assets (both available as line_items).
- "DFAST" / "stress test" / "supervisory scenarios" = the three scenarios.
- Quarter format in macro_scenarios is a DATE (quarter_end_date), not a
  string. In bank_financials it's also a DATE (period_end).
- Variable names in macro_scenarios include the unit, e.g., "10-Year
  Treasury Yield (%)" — match the WHOLE string.
- Round dollars to nearest million; ratios to 2 decimal places.
```

#### Joins

**Join 1**
- **Left Table:** `bank_financials_quarterly`
- **Right Table:** `bank_universe`
- **Join condition:** `ticker = ticker`
- **Relationship Type:** Many to One
- **Instructions:** Many long-format rows per bank (quarter × statement × line_item); one universe row per ticker. Use this join to bring in `name` and `category` (GSIB / Large / Regional / etc.) when grouping.

`macro_scenarios` has no FK to banks. Don't declare a join — when projecting bank metrics across a scenario path, match on scenario + quarter_end_date in the query body.

#### SQL Expressions

bank_financials_quarterly is long-format. **Paste these two as MEASUREs**
— they're useful balance-sheet pivots that don't yet have a metric view.
Net Income is already covered by `metrics.bank_net_income_qoq`; skip
that one here.

---

**TYPE:** MEASURE
**Table:** `bank_financials_quarterly`
**Name:** `total_assets_usd`
**Code:**
```sql
MAX(CASE WHEN bank_financials_quarterly.line_item = 'Total Assets'
         THEN bank_financials_quarterly.value END)
```
**Synonyms:** `total assets, assets`
**Instructions:** Total Assets per bank for the latest reporting period available.

---

**TYPE:** MEASURE
**Table:** `bank_financials_quarterly`
**Name:** `stockholders_equity_usd`
**Code:**
```sql
MAX(CASE WHEN bank_financials_quarterly.line_item = 'Stockholders Equity'
         THEN bank_financials_quarterly.value END)
```
**Synonyms:** `book equity, equity, common equity, capital`
**Instructions:** Stockholders Equity per bank. Use as the canonical capital proxy (CET1 isn't tracked in this dataset).

#### Trusted Queries

**Q:** *"Which GSIB has shown the weakest equity trajectory?"*
```sql
WITH equity AS (
  SELECT b.ticker, b.name, f.period_end, f.value AS equity
  FROM financial_services.helix_data_provider.bank_financials_quarterly f
  JOIN financial_services.helix_data_provider.bank_universe b ON b.ticker = f.ticker
  WHERE f.statement = 'balance_sheet'
    AND f.line_item = 'Stockholders Equity'
    AND b.category = 'GSIB'
),
ranked AS (
  SELECT ticker, name, period_end, equity,
         ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY period_end) AS q
  FROM equity
)
SELECT name, REGR_SLOPE(equity, q) AS equity_qoq_slope_usd
FROM ranked
GROUP BY name
ORDER BY equity_qoq_slope_usd ASC
LIMIT 10;
```

**Q:** *"Compare the macro scenarios side by side for the 10-Year Treasury"*
```sql
SELECT scenario, quarter_offset, quarter_end_date, value
FROM financial_services.helix_data_provider.macro_scenarios
WHERE variable_name = '10-Year Treasury Yield (%)'
ORDER BY quarter_offset, scenario;
```

**Q:** *"How does Unemployment evolve across the three scenarios?"*
```sql
SELECT scenario, quarter_offset, value AS unemployment_pct
FROM financial_services.helix_data_provider.macro_scenarios
WHERE variable_name = 'Unemployment Rate (%)'
ORDER BY quarter_offset, scenario;
```

**Q:** *"Show me Net Income trends for the GSIBs over the last 8 quarters"*
```sql
SELECT bank_name, period_end,
       MEASURE(net_income_usd) AS net_income
FROM financial_services.helix_data_provider.bank_net_income_qoq
WHERE category = 'GSIB'
GROUP BY bank_name, period_end
ORDER BY bank_name, period_end;
```
**Usage Guidance:** Uses the `bank_net_income_qoq` metric view (already joined to bank_universe for category/bank_name dims). Same number resolves in any consumer.

**Q:** *"Compute a capital ratio (Stockholders Equity / Total Assets) for each bank in the latest quarter"*
```sql
WITH latest AS (
  SELECT ticker, MAX(period_end) AS pe
  FROM financial_services.helix_data_provider.bank_financials_quarterly
  GROUP BY ticker
),
pivoted AS (
  SELECT f.ticker,
         MAX(CASE WHEN f.line_item = 'Stockholders Equity' THEN f.value END) AS equity,
         MAX(CASE WHEN f.line_item = 'Total Assets'        THEN f.value END) AS total_assets
  FROM financial_services.helix_data_provider.bank_financials_quarterly f
  JOIN latest l ON l.ticker = f.ticker AND l.pe = f.period_end
  WHERE f.statement = 'balance_sheet'
  GROUP BY f.ticker
)
SELECT b.name, b.category,
       ROUND(p.equity / NULLIF(p.total_assets, 0) * 100, 2) AS capital_ratio_pct
FROM pivoted p
JOIN financial_services.helix_data_provider.bank_universe b ON b.ticker = p.ticker
WHERE p.equity IS NOT NULL AND p.total_assets IS NOT NULL
ORDER BY capital_ratio_pct ASC;
```

### 4. Research & Insights

#### Instructions
```
50 analyst notes (unstructured markdown) with a ticker-mentions bridge
that connects notes to the S&P 500 universe + daily prices. The point
is cross-domain Q&A: "what does the research say AND how has it played
out in the market."

KEY TABLES:
- analyst_reports: report_id, title, author, published_at, category,
  region, tags (free-text), summary, body (markdown)
- report_ticker_mentions: report_id ↔ ticker bridge (a note can mention
  many tickers, and a ticker can appear in many notes)
- Joining a note → equity_prices_daily lets you backtest the call: how
  has the mentioned ticker performed since published_at?

CATEGORIES (analyst_reports.category — these EXACT strings):
  Climate, ESG, Equities, Fixed Income, Macro, Methodology, Stress Testing.

REGIONS (analyst_reports.region): Global, US, EMEA, APAC.

CONVENTIONS:
- "Our research" / "the corpus" = analyst_reports.
- "Did the call play out?" = compute return from published_at to today
  for the mentioned tickers (use equity_prices_daily).
- "Most prescient" / "biggest miss" = compare expressed sentiment
  (parse from summary/title) with realized return.
- When summarizing multiple notes, give the thesis in one sentence
  each, then the cross-cutting theme — don't paste 5 paragraphs.
```

#### Joins

Three joins. The bridge table `report_ticker_mentions` connects notes
to tickers, and from there to prices.

**Join 1**
- **Left Table:** `report_ticker_mentions`
- **Right Table:** `analyst_reports`
- **Join condition:** `report_id = report_id`
- **Relationship Type:** Many to One
- **Instructions:** A report can mention many tickers; each mention row points back to one report.

**Join 2**
- **Left Table:** `report_ticker_mentions`
- **Right Table:** `equity_universe`
- **Join condition:** `ticker = ticker`
- **Relationship Type:** Many to One
- **Instructions:** A ticker can be mentioned in many reports; this resolves mentions back to the universe row for sector/name lookups.

**Join 3**
- **Left Table:** `equity_prices_daily`
- **Right Table:** `equity_universe`
- **Join condition:** `ticker = ticker`
- **Relationship Type:** Many to One
- **Instructions:** Many price rows per ticker. Used to compute return-since-publication after joining through mentions.

Note: `equity_universe_enriched` is intentionally **not** a data source
for this space — Research questions are about notes + market reaction,
not factor / ESG enrichment. If you need an ESG-flavored ask, filter on
`analyst_reports.category = 'ESG'` rather than joining enriched in.

#### SQL Expressions

---

**TYPE:** FIELD
**Table:** `analyst_reports`
**Name:** `days_since_published`
**Code:**
```sql
DATEDIFF(DAY, analyst_reports.published_at, CURRENT_DATE)
```
**Synonyms:** `note age, days old, time since publication`
**Instructions:** How many days ago the note was published. Use for "recent research" filters or for return-since-pub windows.

---

**TYPE:** MEASURE
**Table:** `report_ticker_mentions`
**Name:** `note_count_per_ticker`
**Code:**
```sql
COUNT(DISTINCT report_ticker_mentions.report_id)
```
**Synonyms:** `notes per ticker, research coverage count, mention count`
**Instructions:** How many distinct analyst reports mention a given ticker. Use to surface heavily-covered names or to identify under-researched ones.

#### Trusted Queries

**Q:** *"Which research notes mention AAPL and how have they played out?"*
```sql
WITH report_to_prices AS (
  SELECT r.report_id, r.title, r.published_at, r.category, m.ticker,
         (SELECT p.adj_close
          FROM financial_services.helix_data_provider.equity_prices_daily p
          WHERE p.ticker = m.ticker AND p.date >= r.published_at
          ORDER BY p.date ASC LIMIT 1) AS px_then,
         (SELECT p.adj_close
          FROM financial_services.helix_data_provider.equity_prices_daily p
          WHERE p.ticker = m.ticker
          ORDER BY p.date DESC LIMIT 1) AS px_now
  FROM financial_services.helix_data_provider.analyst_reports r
  JOIN financial_services.helix_data_provider.report_ticker_mentions m ON m.report_id = r.report_id
  WHERE m.ticker = 'AAPL'
)
SELECT report_id, title, category, published_at,
       ROUND((px_now / NULLIF(px_then, 0) - 1) * 100, 1) AS return_since_pub_pct
FROM report_to_prices
ORDER BY published_at DESC;
```

**Q:** *"What's the analyst consensus on Energy lately?"*
```sql
SELECT r.report_id, r.title, r.author, r.published_at, r.summary
FROM financial_services.helix_data_provider.analyst_reports r
JOIN financial_services.helix_data_provider.report_ticker_mentions m ON m.report_id = r.report_id
JOIN financial_services.helix_data_provider.equity_universe u ON u.ticker = m.ticker
WHERE u.sector = 'Energy'
  AND r.published_at >= DATEADD(MONTH, -6, CURRENT_DATE)
ORDER BY r.published_at DESC;
```

**Q:** *"Which tickers are the most-mentioned across the research corpus?"*
```sql
SELECT m.ticker, u.name, u.sector, COUNT(DISTINCT m.report_id) AS n_notes
FROM financial_services.helix_data_provider.report_ticker_mentions m
JOIN financial_services.helix_data_provider.equity_universe u ON u.ticker = m.ticker
GROUP BY m.ticker, u.name, u.sector
ORDER BY n_notes DESC
LIMIT 20;
```

**Q:** *"Pull notes published in the Macro category since 2025-Q1"*
```sql
SELECT report_id, title, author, published_at, region, summary
FROM financial_services.helix_data_provider.analyst_reports
WHERE category = 'Macro'
  AND published_at >= DATE '2025-01-01'
ORDER BY published_at DESC;
```

---

## When does this doc need updating?

Edit this file when you:

- Add a new Genie space → add Section A + Section B blocks for it
- Materially change a space's table set → refresh Section A
- Add / remove sample questions → refresh Section A
- Add / remove a column convention or business rule → refresh that
  space's Instructions in Section B
- Add a trusted-query example → drop it into the matching space's
  Section B block
- **Reshape a table's schema** (rename columns, change long↔wide, add a
  domain enum value) → refresh the affected Instructions + Trusted
  Queries. Genie produces silently-wrong answers when its Instructions
  reference columns that no longer exist.

The Section A blocks ARE the source of truth for what gets pushed via
`create_or_update_genie`. The Section B blocks are pasted manually
into the Genie UI — they don't survive a `create_or_update_genie`
round-trip.
