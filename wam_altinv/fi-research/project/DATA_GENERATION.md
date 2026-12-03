# DATA_GENERATION.md — fi-research Fixed Income Research Demo

## Table of Contents

1. [Overview](#1-overview)
2. [Configuration — Single Source of Truth](#2-configuration--single-source-of-truth)
3. [Storage Containers](#3-storage-containers)
4. [Data Sources](#4-data-sources)
5. [External Data Fetchers](#5-external-data-fetchers)
6. [Synthetic Data Generators](#6-synthetic-data-generators)
7. [SQL Pipeline — Build Phases D1–D10](#7-sql-pipeline--build-phases-d1d10)
8. [Schema Reference — All 48 Tables](#8-schema-reference--all-48-tables)
9. [Story-Check Gate](#9-story-check-gate)
10. [End-to-End Regeneration from Scratch](#10-end-to-end-regeneration-from-scratch)
11. [Migrating to a New Workspace](#11-migrating-to-a-new-workspace)
12. [Known Limitations and Deferred Work](#12-known-limitations-and-deferred-work)

---

## 1. Overview

All demo data lives in a single Unity Catalog schema: **`state_street_demo_catalog.fi_demo`** (48 Delta tables as of the last recorded state). The pipeline is entirely **synthetic or publicly sourced** — no proprietary client data is used.

The narrative arc that drives the demo is:

> **Boeing (BA)** fallen-angel story: door-plug incident 2024-Q1 → CreditWatch 2025 → IG→HY downgrade on `DEMO_AS_OF` 2026-06-03. **Microsoft (MSFT)** serves as a stable control issuer.

Data is generated in ordered phases (D1 through D10), each building on the previous. Every phase has a corresponding story-check SQL file (`dN_story_checks.sql`) that must pass before the next phase begins. The full gate is 105/105 assertions green.

All generators are **idempotent** (`CREATE OR REPLACE` / `IF NOT EXISTS`) and safe to re-run.

---

## 2. Configuration — Single Source of Truth

**File:** `data/config.py`

This file is the single configuration source for every script and SQL file in the pipeline. All scripts import from it; all SQL files use placeholder tokens that `run_sql.py` substitutes at execution time.

### Key configuration parameters

| Parameter | Default value | Override env var |
|-----------|--------------|-----------------|
| Catalog | `state_street_demo_catalog` | `FI_CATALOG` |
| Schema | `fi_demo` | `FI_SCHEMA` |
| Warehouse ID | `747ac11320499d14` | `FI_WAREHOUSE_ID` |
| CLI profile | `state-street-demo` | `FI_PROFILE` |
| `DEMO_AS_OF` | `2026-06-03` | `FI_DEMO_AS_OF` |
| `START_DATE` | (set in config.py) | `FI_START_DATE` |

### SQL placeholder tokens

SQL files use the following tokens, which `run_sql.py` substitutes before execution:

| Token | Resolves to |
|-------|------------|
| `{{ns}}` | `<catalog>.<schema>` (e.g., `state_street_demo_catalog.fi_demo`) |
| `{{vol}}` | Volume path (e.g., `/Volumes/state_street_demo_catalog/fi_demo/filings`) |
| `{{demo_as_of}}` | Value of `DEMO_AS_OF` |
| `{{start_date}}` | Value of `START_DATE` |

### Running a single SQL file

```bash
python3 data/run_sql.py data/sql/d1_dim_issuer.sql
```

### Running an inline query

```bash
python3 data/run_sql.py -e "SELECT * FROM {{ns}}.dim_issuer LIMIT 5"
```

---

## 3. Storage Containers

Two Unity Catalog volumes are used as intermediate staging areas before data is loaded into Delta tables:

| Volume | Path | Purpose |
|--------|------|---------|
| `fi_demo.filings` | `/Volumes/state_street_demo_catalog/fi_demo/filings` | EDGAR filings (8-K, 10-K), FOMC minutes, synthetic forward-looking documents |
| `fi_demo.staging` | `/Volumes/state_street_demo_catalog/fi_demo/staging` | CSV/Parquet handoff files from external fetchers before SQL ingestion |

Both volumes must exist before running any fetcher scripts. They are created as part of workspace setup (not automated in the current repo — see [Section 10](#10-end-to-end-regeneration-from-scratch)).

---

## 4. Data Sources

The demo uses three categories of data:

### 4.1 Real public data (fetched from external APIs)

| Source | Fetcher script | Content | Target phase |
|--------|---------------|---------|-------------|
| **FRED** (Federal Reserve Economic Data) | `data/fetch_fred.py` | Credit spreads (IG/HY OAS), Treasury yields, macro indicators | D2 |
| **FOMC minutes** (Federal Reserve website) | `data/fetch_fomc.py` | Full text of FOMC meeting minutes | D2 |
| **SEC EDGAR** | `data/fetch_edgar.py` | 8-K and 10-K filings for 28 issuers across 4 FI sectors | D4 |

### 4.2 Synthetic data (generated in-process)

| Generator | Content | Target phase |
|-----------|---------|-------------|
| `data/gen_synthetic_ba_docs.py` | Forward-looking Boeing documents (synthetic analyst notes, internal memos) that extend beyond the EDGAR filing history | D4 |
| All `data/sql/dN_*.sql` files | All pricing, spread, fundamental, NLP signal, factor model, optimizer, and strategy data | D1–D10 |

### 4.3 Hardcoded narrative fixtures

Certain event windows are fixed literals tied to real history and are **not** parameterized by `DEMO_AS_OF`:

- Boeing door-plug incident: **2024-Q1**
- Boeing CreditWatch placement: **2025**
- Boeing IG→HY downgrade: **`DEMO_AS_OF`** (2026-06-03 in the live workspace)

Moving `DEMO_AS_OF` shifts "today" and the fresh escalation, but does **not** re-anchor the historical arc windows. Full relative re-anchoring is noted as a post-D11 enhancement.

---

## 5. External Data Fetchers

These scripts write raw files to the `filings` or `staging` volumes, after which the corresponding SQL phase loads them into Delta tables.

### 5.1 `data/fetch_fred.py` — FRED macro data

**What it fetches:** Credit spread series (IG OAS, HY OAS) and Treasury yield curve data from the FRED API.

**Output:** CSV files written to the `staging` volume.

**Target tables:** `bronze_macro_daily` (D2)

**To run:**
```bash
python3 data/fetch_fred.py
```

No API key is required for public FRED series (the script uses the public endpoint). If rate-limited, the script may need to be re-run.

### 5.2 `data/fetch_fomc.py` — FOMC minutes

**What it fetches:** Full text of FOMC meeting minutes from the Federal Reserve website.

**Output:** Text files written to the `filings` volume.

**Target tables:** `bronze_fomc` (D2), later consumed by D5 NLP signal extraction.

**To run:**
```bash
python3 data/fetch_fomc.py
```

### 5.3 `data/fetch_edgar.py` — SEC EDGAR filings

**What it fetches:** 8-K and 10-K filings for **28 issuers** across 4 fixed income sectors (Industrials, Financials, Utilities, TMT). Uses `curl` with a declared `User-Agent` header as required by EDGAR's fair-use policy.

**Output:** Raw filing text/HTML files written to the `filings` volume.

**Target tables:** `bronze_documents` (D4)

**Runtime:** Approximately 30 minutes due to EDGAR rate limiting.

**To run:**
```bash
python3 data/fetch_edgar.py
```

> **Note:** The EDGAR fetcher uses `curl` under the hood and requires a declared `User-Agent`. The script handles this internally. Do not run this script in parallel instances — EDGAR will throttle or block the IP.

### 5.4 `data/gen_synthetic_ba_docs.py` — Synthetic Boeing documents

**What it generates:** Forward-looking synthetic documents for Boeing (BA) that extend the narrative arc beyond what real EDGAR filings cover. These are analyst-style notes and internal memo formats, written to simulate the credit deterioration story.

**Output:** Text files written to the `filings` volume alongside the real EDGAR filings.

**Target tables:** `bronze_documents` (D4) — ingested alongside real filings.

**To run:**
```bash
python3 data/gen_synthetic_ba_docs.py
```

---

## 6. Synthetic Data Generators

All market data, pricing, fundamentals, NLP signals, factor model outputs, optimizer results, and strategy data are **fully synthetic**, generated by the SQL scripts in `data/sql/`. The generators use deterministic SQL expressions (seeded random functions, date spine joins, fixed issuer parameters) to produce internally consistent time series.

### Issuer universe

28 issuers across 4 sectors are defined in `d1_dim_issuer.sql`. The two most important for the demo narrative are:

| Ticker | Name | Role |
|--------|------|------|
| `BA` | Boeing | Fallen-angel arc — deteriorating credit |
| `MSFT` | Microsoft | Stable control issuer |

### Synthetic data design principles (as documented in the repo)

- **Idempotent:** All SQL uses `CREATE OR REPLACE TABLE` or `INSERT OVERWRITE`, safe to re-run.
- **Date-spine driven:** A `dim_date` table provides the calendar backbone; all time series join to it.
- **Narrative-consistent:** Boeing spread widening, rating actions, and sentiment scores are engineered to tell a coherent story across all 48 tables. The story-check gate (105 assertions) verifies this consistency.
- **Parameterized by `DEMO_AS_OF`:** The "current date" for the demo is injected via the `{{demo_as_of}}` token, allowing the "fresh escalation" to always appear current.

---

## 7. SQL Pipeline — Build Phases D1–D10

The pipeline is organized into 10 ordered phases. Each phase has one or more generator SQL files and a `dN_story_checks.sql` validation file. **All checks in phase N must pass before running phase N+1.**

### Phase execution tool

```bash
python3 data/run_sql.py data/sql/<filename>.sql
```

### D1 — Dimensions

**Files:** `d1_dim_issuer.sql`, `d1_dim_bond.sql`, `d1_dim_date.sql`, `d1_dim_strategy_benchmark.sql`
**Validation:** `d1_story_checks.sql`

Creates the core dimension tables that all downstream phases reference.

| Table | Description |
|-------|-------------|
| `dim_issuer` | 28 issuers: ticker, name, sector, rating, country |
| `dim_bond` | Bond-level attributes: CUSIP, issuer, coupon, maturity, seniority |
| `dim_date` | Calendar spine from `START_DATE` to beyond `DEMO_AS_OF` |
| `dim_strategy` | Strategy definitions (STRAT_ACTDUR, STRAT_INDEX, etc.) |
| `dim_benchmark` | Benchmark definitions (Bloomberg US Agg, etc.) |

### D2 — Market & Macro

**Files:** `d2_bronze_fomc.sql`, `d2_bronze_macro_daily.sql`
**Validation:** `d2_story_checks.sql`
**Prerequisites:** FRED and FOMC fetchers must have run and written to volumes.

Loads real FRED macro data and FOMC minutes text into bronze Delta tables.

| Table | Description |
|-------|-------------|
| `bronze_macro_daily` | Daily macro indicators: IG OAS, HY OAS, Treasury yields, VIX |
| `bronze_fomc` | FOMC meeting minutes text, one row per meeting |

### D3 — Pricing, Risk, and Rating Arcs

**Files:** `d3_silver_issuer_spread_daily.sql`, `d3_bronze_fundamentals_quarterly.sql`, `d3_rating_actions_case_studies.sql`, `d3_supporting.sql`
**Validation:** `d3_story_checks.sql`

Generates synthetic issuer-level spread time series, fundamentals, and the Boeing rating-action arc. Also generates supporting tables for bond pricing, CDS, equity, curve, and distance-to-default.

| Table | Description |
|-------|-------------|
| `silver_issuer_spread_daily` | Daily OAS per issuer, engineered Boeing widening arc |
| `bronze_fundamentals_quarterly` | Quarterly financials: leverage, coverage, EBITDA margin |
| `bronze_rating_actions` | Rating action history: upgrades, downgrades, watches |
| `bronze_case_studies` | Narrative case study records for the Boeing arc |
| `bronze_bond_pricing_daily` | Daily bond price, yield, duration, convexity |
| `bronze_cds_daily` | Daily CDS spreads per issuer |
| `bronze_equity_daily` | Daily equity price and returns |
| `silver_bond_curve_daily` | Fitted yield curve per issuer per day |
| `silver_distance_to_default_daily` | Merton-model distance-to-default per issuer |

### D4 — Documents

**Files:** `d4_bronze_documents.sql`
**Validation:** `d4_story_checks.sql`