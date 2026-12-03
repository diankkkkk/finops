"""
Helix synthetic data seed.

Generates SQL for 5 demo tables under `dataprovider_demo` that the app-side
embedded AI agents (/companies, /markets, /assets) need to feel rich:

  1. equity_markets.equity_universe_enriched
       Top ~40 S&P 500 tickers with mkt cap, employees, hq, factor exposures
       (quality/momentum/value/low-vol z-scores), ESG letter + score, climate
       letter + carbon intensity, top 3 holders, last-close price + %chg.

  2. research.report_ticker_mentions
       Many-to-many mapping of RPT-NNN analyst notes -> tickers. Drives the
       "Research Link" agent that connects /companies/AAPL to RPT-001.

  3. equity_markets.news_events
       3-5 synthetic news items per top ticker. Drives the "Movers" agent.

  4. equity_markets.earnings_calendar
       Last 4 quarters + next 2 quarters per ticker. EPS estimate vs actual.
       Drives earnings-aware tiles.

  5. governance.persona_watchlists
       Per-persona watchlist + recent-view feed. Drives "Continue where you
       left off" + persona-aware ranking in app pages.

Deterministic by design — random.seed(42) so re-running produces identical
data. The DAB job runs this same script on a fresh workspace.

Output:
  - Writes a single combined SQL file to bundle/seed/out/seed.sql
  - Idempotent: every table is DROP IF EXISTS + CREATE + INSERT
  - Designed to run against any SQL warehouse on a workspace that already
    has the dataprovider_demo catalog + relevant schemas
"""

from __future__ import annotations

import json
import os
import random
from datetime import date, timedelta
from pathlib import Path
from textwrap import dedent

RANDOM_SEED = 42
OUT = Path(__file__).parent / "out" / "seed.sql"
# Flattened layout: all objects live in a single schema (UC is 3-level, so the
# old per-topic schemas — equity_markets / research / governance / … — collapse
# into one). e2-demo-west target: catalog `financial_services`, schema
# `helix_data_provider`. Override via env to retarget without code edits.
CATALOG = os.environ.get("HELIX_SEED_CATALOG", "financial_services")
SCHEMA = os.environ.get("HELIX_SEED_SCHEMA", "helix_data_provider")

# ── Curated tickers ─────────────────────────────────────────────────
# Each entry: (ticker, name, sector, sub_industry, hq_city, hq_country,
#              mkt_cap_b, employees_k, founded)
# Hand-picked for sector breadth + name recognition.
TICKERS: list[tuple[str, str, str, str, str, str, float, float, int]] = [
    # Information Technology
    ("AAPL",  "Apple Inc.",              "Information Technology", "Technology Hardware, Storage & Peripherals", "Cupertino, CA",       "US", 3450, 161.0, 1976),
    ("MSFT",  "Microsoft Corporation",   "Information Technology", "Systems Software",                            "Redmond, WA",         "US", 3120, 228.0, 1975),
    ("NVDA",  "NVIDIA Corporation",      "Information Technology", "Semiconductors",                              "Santa Clara, CA",     "US", 2980,  29.6, 1993),
    ("AVGO",  "Broadcom Inc.",           "Information Technology", "Semiconductors",                              "Palo Alto, CA",       "US",  820,  20.0, 1991),
    ("ORCL",  "Oracle Corporation",      "Information Technology", "Systems Software",                            "Austin, TX",          "US",  390, 159.0, 1977),
    ("CRM",   "Salesforce, Inc.",        "Information Technology", "Application Software",                        "San Francisco, CA",   "US",  260,  75.0, 1999),
    ("ADBE",  "Adobe Inc.",              "Information Technology", "Application Software",                        "San Jose, CA",        "US",  240,  29.0, 1982),
    # Communication Services
    ("GOOGL", "Alphabet Inc.",           "Communication Services", "Interactive Media & Services",                "Mountain View, CA",   "US", 2280, 182.5, 1998),
    ("META",  "Meta Platforms, Inc.",    "Communication Services", "Interactive Media & Services",                "Menlo Park, CA",      "US", 1390,  74.0, 2004),
    ("NFLX",  "Netflix, Inc.",           "Communication Services", "Movies & Entertainment",                      "Los Gatos, CA",       "US",  300,  14.0, 1997),
    # Consumer Discretionary
    ("AMZN",  "Amazon.com, Inc.",        "Consumer Discretionary", "Broadline Retail",                            "Seattle, WA",         "US", 2030, 1540.0, 1994),
    ("TSLA",  "Tesla, Inc.",             "Consumer Discretionary", "Automobile Manufacturers",                    "Austin, TX",          "US",  740, 140.5, 2003),
    ("HD",    "The Home Depot, Inc.",    "Consumer Discretionary", "Home Improvement Retail",                     "Atlanta, GA",         "US",  410, 465.0, 1978),
    ("NKE",   "NIKE, Inc.",              "Consumer Discretionary", "Footwear",                                    "Beaverton, OR",       "US",  120,  79.4, 1964),
    ("MCD",   "McDonald's Corporation",  "Consumer Discretionary", "Restaurants",                                 "Chicago, IL",         "US",  210, 150.0, 1940),
    # Consumer Staples
    ("WMT",   "Walmart Inc.",            "Consumer Staples",       "Consumer Staples Merchandise Retail",         "Bentonville, AR",     "US",  680, 2100.0, 1962),
    ("PG",    "The Procter & Gamble Co.","Consumer Staples",       "Household Products",                          "Cincinnati, OH",      "US",  410, 108.0, 1837),
    ("KO",    "The Coca-Cola Company",   "Consumer Staples",       "Soft Drinks & Non-alcoholic Beverages",       "Atlanta, GA",         "US",  280,  79.0, 1892),
    ("PEP",   "PepsiCo, Inc.",           "Consumer Staples",       "Soft Drinks & Non-alcoholic Beverages",       "Purchase, NY",        "US",  230, 318.0, 1898),
    ("COST",  "Costco Wholesale Corp.",  "Consumer Staples",       "Consumer Staples Merchandise Retail",         "Issaquah, WA",        "US",  420, 333.0, 1976),
    # Financials
    ("JPM",   "JPMorgan Chase & Co.",    "Financials",             "Diversified Banks",                           "New York, NY",        "US",  690, 309.9, 1799),
    ("BAC",   "Bank of America Corp.",   "Financials",             "Diversified Banks",                           "Charlotte, NC",       "US",  340, 213.0, 1904),
    ("WFC",   "Wells Fargo & Company",   "Financials",             "Diversified Banks",                           "San Francisco, CA",   "US",  240, 226.0, 1852),
    ("GS",    "The Goldman Sachs Group", "Financials",             "Investment Banking & Brokerage",              "New York, NY",        "US",  170,  46.5, 1869),
    ("MS",    "Morgan Stanley",          "Financials",             "Investment Banking & Brokerage",              "New York, NY",        "US",  185,  80.0, 1935),
    ("BLK",   "BlackRock, Inc.",         "Financials",             "Asset Management & Custody Banks",            "New York, NY",        "US",  150,  20.1, 1988),
    ("AXP",   "American Express Company","Financials",             "Consumer Finance",                            "New York, NY",        "US",  220,  77.0, 1850),
    # Health Care
    ("UNH",   "UnitedHealth Group Inc.", "Health Care",            "Managed Health Care",                         "Minnetonka, MN",      "US",  420, 440.0, 1977),
    ("JNJ",   "Johnson & Johnson",       "Health Care",            "Pharmaceuticals",                             "New Brunswick, NJ",   "US",  390, 132.2, 1886),
    ("LLY",   "Eli Lilly and Company",   "Health Care",            "Pharmaceuticals",                             "Indianapolis, IN",    "US",  790,  43.0, 1876),
    ("PFE",   "Pfizer Inc.",             "Health Care",            "Pharmaceuticals",                             "New York, NY",        "US",  170,  88.0, 1849),
    ("ABBV",  "AbbVie Inc.",             "Health Care",            "Biotechnology",                               "North Chicago, IL",   "US",  310,  50.0, 2013),
    ("MRK",   "Merck & Co., Inc.",       "Health Care",            "Pharmaceuticals",                             "Rahway, NJ",          "US",  260,  68.0, 1891),
    # Energy
    ("XOM",   "Exxon Mobil Corporation", "Energy",                 "Integrated Oil & Gas",                        "Spring, TX",          "US",  490,  62.0, 1999),
    ("CVX",   "Chevron Corporation",     "Energy",                 "Integrated Oil & Gas",                        "Houston, TX",         "US",  290,  45.6, 1879),
    ("COP",   "ConocoPhillips",          "Energy",                 "Oil & Gas Exploration & Production",          "Houston, TX",         "US",  140,  10.1, 1875),
    # Industrials
    ("HON",   "Honeywell International", "Industrials",            "Industrial Conglomerates",                    "Charlotte, NC",       "US",  140,  97.0, 1906),
    ("CAT",   "Caterpillar Inc.",        "Industrials",            "Construction Machinery & Heavy Trucks",       "Irving, TX",          "US",  185, 113.2, 1925),
    ("BA",    "The Boeing Company",      "Industrials",            "Aerospace & Defense",                         "Arlington, VA",       "US",  120, 171.0, 1916),
    ("LMT",   "Lockheed Martin Corp.",   "Industrials",            "Aerospace & Defense",                         "Bethesda, MD",        "US",  120, 122.0, 1995),
]

INSTITUTIONAL_HOLDERS = [
    "Vanguard Group",
    "BlackRock",
    "State Street",
    "Fidelity Management",
    "Geode Capital",
    "T. Rowe Price",
    "Capital Research",
    "Northern Trust",
    "Wellington Management",
    "Bank of America",
]

ESG_LETTERS = ["AAA", "AA", "A", "BBB", "BB", "B", "CCC"]
CLIMATE_LETTERS = ["A", "B", "C", "D", "F"]

# Tendencies per sector — used as a prior for ESG / climate / carbon. Within
# each sector we then add a deterministic ticker-level jitter.
SECTOR_ESG_BIAS = {
    "Information Technology": 1,   # leans positive
    "Communication Services":  1,
    "Health Care":             0,
    "Financials":              0,
    "Consumer Discretionary":  0,
    "Consumer Staples":        0,
    "Industrials":            -1,
    "Energy":                 -2,   # weakest ESG
}
SECTOR_CLIMATE_BIAS = {
    "Information Technology":  1,
    "Communication Services":  1,
    "Health Care":             0,
    "Financials":              1,
    "Consumer Discretionary":  0,
    "Consumer Staples":        0,
    "Industrials":            -1,
    "Energy":                 -3,
}
SECTOR_CARBON_BIAS_T_PER_M = {  # tCO2e per $M revenue, sector-typical floor
    "Information Technology":   8,
    "Communication Services":  11,
    "Health Care":             14,
    "Financials":               4,
    "Consumer Discretionary":  22,
    "Consumer Staples":        38,
    "Industrials":            115,
    "Energy":                 480,
}


def deterministic_random(ticker: str) -> random.Random:
    """Stable per-ticker RNG so re-running produces identical synthetic data."""
    return random.Random(f"helix-{RANDOM_SEED}-{ticker}")


def _bounded_letter(letters: list[str], bias: int, jitter: int) -> str:
    """Pick a letter from a list given a bias (positive → earlier letters)."""
    idx = max(0, min(len(letters) - 1, (len(letters) // 2) - bias + jitter))
    return letters[idx]


def gen_equity_universe_enriched() -> list[dict]:
    rows: list[dict] = []
    for ticker, name, sector, sub_industry, hq_city, hq_country, mkt_cap, employees, founded in TICKERS:
        r = deterministic_random(ticker)
        esg_jitter = r.randint(-1, 1)
        climate_jitter = r.randint(-1, 1)
        carbon_floor = SECTOR_CARBON_BIAS_T_PER_M[sector]
        carbon_intensity = round(carbon_floor * r.uniform(0.7, 1.4), 1)

        # Factor exposures — independent z-scores around 0, slight sector tilt
        sector_quality = {"Information Technology": 0.3, "Health Care": 0.2, "Energy": -0.3}.get(sector, 0)
        sector_momentum = {"Information Technology": 0.4, "Energy": -0.2}.get(sector, 0)
        sector_value = {"Energy": 0.5, "Financials": 0.3, "Information Technology": -0.3}.get(sector, 0)
        sector_low_vol = {"Consumer Staples": 0.4, "Health Care": 0.2, "Energy": -0.4}.get(sector, 0)

        factor_quality = round(r.normalvariate(sector_quality, 0.6), 2)
        factor_momentum = round(r.normalvariate(sector_momentum, 0.6), 2)
        factor_value = round(r.normalvariate(sector_value, 0.6), 2)
        factor_low_vol = round(r.normalvariate(sector_low_vol, 0.6), 2)

        esg_letter = _bounded_letter(ESG_LETTERS, SECTOR_ESG_BIAS[sector], esg_jitter)
        esg_score = max(20, min(95, 50 + (ESG_LETTERS.index(esg_letter) * -7) + r.randint(-5, 5)))
        climate_letter = _bounded_letter(CLIMATE_LETTERS, SECTOR_CLIMATE_BIAS[sector], climate_jitter)

        # Top 3 holders — deterministic shuffle
        holders = INSTITUTIONAL_HOLDERS[:]
        r.shuffle(holders)
        top_holders = holders[:3]
        # Top-3 % held: large-cap names have higher % held by index funds
        pct_held = [round(r.uniform(7.5, 9.2), 2), round(r.uniform(5.0, 7.0), 2), round(r.uniform(3.0, 4.8), 2)]

        # Last close + multi-horizon returns
        last_close = round(r.uniform(40, 900), 2)
        pct_chg_1d = round(r.normalvariate(0.0, 1.4), 2)
        pct_chg_1w = round(r.normalvariate(0.3, 3.2), 2)
        pct_chg_1m = round(r.normalvariate(0.8, 6.5), 2)
        pct_chg_ytd = round(r.normalvariate(8.0, 18.0), 2)

        rows.append({
            "ticker": ticker,
            "name": name,
            "sector": sector,
            "sub_industry": sub_industry,
            "hq_city": hq_city,
            "hq_country": hq_country,
            "mkt_cap_usd_b": mkt_cap,
            "employees_k": employees,
            "founded": founded,
            "factor_quality": factor_quality,
            "factor_momentum": factor_momentum,
            "factor_value": factor_value,
            "factor_low_vol": factor_low_vol,
            "esg_letter": esg_letter,
            "esg_score": esg_score,
            "climate_letter": climate_letter,
            "carbon_intensity_t_per_m_rev": carbon_intensity,
            "top_holder_1": top_holders[0],
            "top_holder_1_pct": pct_held[0],
            "top_holder_2": top_holders[1],
            "top_holder_2_pct": pct_held[1],
            "top_holder_3": top_holders[2],
            "top_holder_3_pct": pct_held[2],
            "last_close": last_close,
            "pct_chg_1d": pct_chg_1d,
            "pct_chg_1w": pct_chg_1w,
            "pct_chg_1m": pct_chg_1m,
            "pct_chg_ytd": pct_chg_ytd,
        })
    return rows


# Research → ticker mapping. Hand-curated based on the actual RPT-NNN titles
# in dataprovider_demo.research.analyst_reports. Each RPT touches 2-6 tickers
# that appear in our enriched universe.
REPORT_TICKER_MAP: dict[str, list[str]] = {
    "RPT-001": ["AAPL", "MSFT", "GOOGL", "NVDA", "META", "AMZN"],  # AI capex
    "RPT-002": ["TSLA"],                                            # Renewable
    "RPT-003": ["BA", "LMT"],                                       # Defense
    "RPT-004": ["LLY", "PFE", "ABBV", "MRK", "JNJ"],                # Biotech
    "RPT-005": [],                                                  # Climate VaR methodology
    "RPT-006": [],                                                  # Biodiversity framework
    "RPT-007": ["XOM", "CVX", "COP"],                               # Carbon scope 3
    "RPT-008": [],                                                  # Sovereign ESG (no tickers)
    "RPT-009": ["JPM", "BAC", "WFC", "GS"],                         # IG vs HY credit
    "RPT-010": ["JPM", "BAC", "BLK"],                               # Treasury curve
    "RPT-011": ["AVGO", "ORCL", "ADBE", "CRM"],                     # Software margins
    "RPT-012": ["WMT", "COST", "HD", "MCD"],                        # Consumer discretionary
    "RPT-013": [],                                                  # Fed policy outlook
    "RPT-014": ["XOM", "CVX"],                                      # Energy transition
    "RPT-015": ["UNH", "JNJ"],                                      # Health care
    "RPT-016": ["JPM", "BAC", "WFC", "MS", "GS"],                   # Bank capital
    "RPT-017": ["BLK", "AXP"],                                      # Asset mgmt + consumer finance
    "RPT-018": ["NVDA", "AVGO"],                                    # Semis
    "RPT-019": ["AAPL", "MSFT"],                                    # Quality factor
    "RPT-020": ["TSLA", "NFLX"],                                    # Momentum decelerating
    "RPT-021": ["XOM", "CVX", "COP"],                               # Energy + ESG screens
    "RPT-022": ["JPM", "BAC", "WFC"],                               # Bank NIM
    "RPT-023": [],                                                  # Bond convexity
    "RPT-024": ["JPM", "BLK"],                                      # Sovereign credit
    "RPT-025": ["HON", "CAT", "GE" if False else "BA", "LMT"],       # Aerospace + industrials
    "RPT-026": ["LLY", "PFE", "ABBV", "MRK"],                       # Pharma earnings
    "RPT-027": ["AAPL", "MSFT", "GOOGL", "NVDA", "META"],           # Tech valuations
    "RPT-028": ["XOM", "CVX"],                                      # Oil prices
    "RPT-029": [],                                                  # Climate scenario
    "RPT-030": ["NKE", "MCD", "HD"],                                # Consumer brands
    "RPT-031": [],                                                  # EM sovereign debt
    "RPT-032": [],                                                  # Agency MBS
    "RPT-033": [],                                                  # Leveraged loans
    "RPT-034": ["JPM", "BAC", "GS"],                                # Counterparty credit
    "RPT-035": [],                                                  # Climate stress testing
    "RPT-036": ["TSLA", "XOM"],                                     # Just transition
    "RPT-037": ["PG", "KO", "PEP"],                                 # Plastic pollution
    "RPT-038": [],                                                  # European equities
    "RPT-039": [],                                                  # Japan equity reform
    "RPT-040": [],                                                  # India equity
    "RPT-041": ["AAPL", "MSFT", "GOOGL"],                           # AI in investment research
    "RPT-042": [],                                                  # Backtesting
    "RPT-043": ["AAPL", "MSFT", "JPM"],                             # Volatility regime
    "RPT-044": ["BLK", "AXP"],                                      # Private credit
    "RPT-045": ["AAPL", "MSFT", "JPM", "JNJ"],                      # TAA
    "RPT-046": ["XOM", "CVX"],                                      # Physical climate risk
    "RPT-047": ["JPM", "BAC", "BLK"],                               # Transition finance
    "RPT-048": ["HON"],                                             # Energy efficiency
    "RPT-049": ["AAPL", "MSFT", "NVDA"],                            # Concentration risk
    "RPT-050": [],                                                  # Multi-asset systematic
}


def gen_report_ticker_mentions() -> list[dict]:
    rows = []
    for rid, tickers in REPORT_TICKER_MAP.items():
        for t in tickers:
            rows.append({"report_id": rid, "ticker": t})
    return rows


# News events — templated headlines per category. Each ticker gets 3-5.
NEWS_TEMPLATES = [
    # category, headline_template, sentiment, body_template
    ("Earnings",   "{name} reports Q{q} earnings, beats estimates by {bps}bps",                "positive",
        "{name} reported Q{q} earnings with EPS of ${eps:.2f} versus consensus of ${cons:.2f}, beating estimates by {bps}bps. Revenue grew {rev_g}% YoY."),
    ("Earnings",   "{name} Q{q} earnings miss; guidance trimmed",                              "negative",
        "{name} missed Q{q} consensus by ${miss:.2f} per share. Management cited softer demand and elevated input costs. FY guidance lowered by {pct}%."),
    ("Strategy",   "{name} announces ${b}bn buyback program",                                  "positive",
        "Board approved a ${b}bn share repurchase program, executable over {years} years. Roughly equivalent to {pct}% of current market cap."),
    ("Analyst",    "{name} upgraded to Outperform at top-tier broker",                         "positive",
        "Sell-side broker upgraded {name} to Outperform with a price target raised to ${pt:.0f}. Cites {reason}."),
    ("Regulatory", "{name} faces regulatory inquiry over {topic}",                             "negative",
        "Regulators opened a formal inquiry into {name}'s {topic} practices. The company stated it will cooperate fully and does not expect material financial impact."),
    ("ESG",        "{name} publishes {year} sustainability report",                            "neutral",
        "Company released its {year} sustainability report, highlighting a {pct}% reduction in Scope 1+2 emissions and updated 2030 net-zero milestones."),
    ("Product",    "{name} launches {product_kind} platform",                                  "positive",
        "{name} announced a new {product_kind} platform targeting {segment}. Management expects revenue contribution starting Q{q} of next year."),
    ("Macro",      "{name} cited as beneficiary of {tailwind}",                                "positive",
        "Sell-side research highlights {name} as a primary beneficiary of {tailwind}, citing differentiated positioning vs peers."),
]

PRODUCT_KINDS = ["AI", "cloud", "enterprise", "consumer", "developer", "fintech", "healthcare"]
SEGMENTS = ["enterprise customers", "consumer market", "institutional clients", "SMB segment", "international markets"]
TAILWINDS = ["AI infrastructure spend", "rate-cut cycle", "reshoring momentum", "data-center demand", "consumer normalization", "fiscal stimulus"]
REGULATORY_TOPICS = ["antitrust", "data privacy", "labor practices", "tax", "AI safety", "marketing claims"]


def gen_news_events() -> list[dict]:
    rows = []
    today = date(2026, 5, 22)
    for ticker_row in gen_equity_universe_enriched():
        ticker, name = ticker_row["ticker"], ticker_row["name"]
        r = deterministic_random(f"news-{ticker}")
        n_events = r.randint(3, 5)
        chosen = r.sample(NEWS_TEMPLATES, k=n_events)
        for i, (cat, headline_t, sentiment, body_t) in enumerate(chosen):
            days_back = r.randint(2, 90)
            event_date = today - timedelta(days=days_back)
            q = ((event_date.month - 1) // 3) + 1
            year = event_date.year
            ctx = dict(
                name=name, q=q, year=year,
                bps=r.choice([30, 50, 80, 120, 240]),
                eps=r.uniform(0.8, 4.6),
                cons=r.uniform(0.7, 4.4),
                miss=r.uniform(0.05, 0.40),
                rev_g=r.choice([3, 5, 8, 12, 18]),
                pct=r.choice([4, 6, 8, 12]),
                b=r.choice([5, 10, 20, 50, 100]),
                years=r.choice([2, 3, 4]),
                pt=ticker_row["last_close"] * r.uniform(1.05, 1.30),
                reason=r.choice(["margin expansion", "AI tailwinds", "operating leverage", "share gains"]),
                topic=r.choice(REGULATORY_TOPICS),
                product_kind=r.choice(PRODUCT_KINDS),
                segment=r.choice(SEGMENTS),
                tailwind=r.choice(TAILWINDS),
            )
            try:
                headline = headline_t.format(**ctx)
                body = body_t.format(**ctx)
            except KeyError:
                continue
            rows.append({
                "event_date": event_date.isoformat(),
                "ticker": ticker,
                "category": cat,
                "sentiment": sentiment,
                "headline": headline,
                "body": body,
            })
    return rows


def gen_earnings_calendar() -> list[dict]:
    """Quarterly earnings — last 4 + next 2 quarters per ticker."""
    rows = []
    base_quarters = [
        # (quarter label, reporting_date, is_future)
        ("Q2 2025", date(2025, 7, 25), False),
        ("Q3 2025", date(2025, 10, 28), False),
        ("Q4 2025", date(2026, 1, 27), False),
        ("Q1 2026", date(2026, 4, 24), False),
        ("Q2 2026", date(2026, 7, 24), True),
        ("Q3 2026", date(2026, 10, 23), True),
    ]
    for ticker_row in gen_equity_universe_enriched():
        ticker = ticker_row["ticker"]
        r = deterministic_random(f"earn-{ticker}")
        base_eps = round(r.uniform(0.8, 4.8), 2)
        for q_label, rpt_date, is_future in base_quarters:
            estimate = round(base_eps * r.uniform(0.95, 1.05), 2)
            actual = None if is_future else round(estimate * r.uniform(0.94, 1.08), 2)
            surprise = None if actual is None else round(((actual - estimate) / estimate) * 100, 2)
            rows.append({
                "ticker": ticker,
                "quarter": q_label,
                "reporting_date": rpt_date.isoformat(),
                "is_future": is_future,
                "eps_estimate": estimate,
                "eps_actual": actual,
                "surprise_pct": surprise,
            })
    return rows


# Holdings (per-persona portfolios) — hand-curated to give each persona a
# realistic portfolio they could actually own given their focus areas and
# entitlements. Weights sum to ~100%. Drives /assets.
PERSONA_PORTFOLIOS: dict[str, dict] = {
    "alice-acme": {
        "portfolio_name": "Acme · Strategic Factor + ESG",
        "holdings": [
            ("AAPL", 0.14), ("MSFT", 0.13), ("GOOGL", 0.09), ("NVDA", 0.08),
            ("JPM",  0.10), ("BLK",  0.07), ("JNJ",  0.08), ("MRK",  0.06),
            ("COST", 0.07), ("PG",   0.06), ("MCD",  0.05), ("CVX",  0.04),
            ("HD",   0.03),
        ],
    },
    "priya-acme": {
        "portfolio_name": "Acme · Quant Backtest Set",
        "holdings": [
            ("AAPL", 0.22), ("MSFT", 0.20), ("NVDA", 0.16), ("GOOGL", 0.14),
            ("AVGO", 0.10), ("META", 0.10), ("ORCL", 0.08),
        ],
    },
    "marcus-helios": {
        "portfolio_name": "Helios · Cross-Asset Tactical",
        "holdings": [
            ("NVDA", 0.16), ("META", 0.12), ("TSLA", 0.10), ("AAPL", 0.10),
            ("JPM",  0.10), ("GS",   0.08), ("MS",   0.06), ("XOM",  0.08),
            ("BLK",  0.08), ("NFLX", 0.06), ("AVGO", 0.06),
        ],
    },
    "sarah-beacon": {
        "portfolio_name": "Beacon Hill · 60/40 Strategic",
        "holdings": [
            ("AAPL", 0.09), ("MSFT", 0.09), ("JNJ",  0.10), ("PG",   0.08),
            ("KO",   0.07), ("WMT",  0.09), ("BLK",  0.07), ("JPM",  0.08),
            ("LLY",  0.07), ("ABBV", 0.06), ("MCD",  0.06), ("PEP",  0.06),
            ("HON",  0.04), ("LMT",  0.04),
        ],
    },
    "diana-compass": {
        "portfolio_name": "Compass · Trial Sample",
        "holdings": [
            ("AAPL", 0.34), ("MSFT", 0.34), ("GOOGL", 0.32),
        ],
    },
}


def gen_persona_portfolios() -> list[dict]:
    """One row per (persona, ticker). Synthetic shares_held + avg_cost_basis
    chosen so the portfolio total notional is roughly $1M-$50M (varies by
    persona tier). avg_cost_basis < or > current price gives realistic
    unrealized P&L."""
    enriched = {row["ticker"]: row for row in gen_equity_universe_enriched()}
    rows = []
    base = date(2026, 4, 15)
    notional_target_by_persona = {
        "alice-acme":    50_000_000,
        "priya-acme":     5_000_000,
        "marcus-helios": 100_000_000,
        "sarah-beacon":   2_000_000_000,
        "diana-compass":     250_000,
    }
    for persona_id, spec in PERSONA_PORTFOLIOS.items():
        r = deterministic_random(f"port-{persona_id}")
        notional_target = notional_target_by_persona.get(persona_id, 5_000_000)
        for i, (ticker, weight) in enumerate(spec["holdings"]):
            current = enriched.get(ticker)
            if not current:
                continue
            price = current["last_close"]
            target_notional = notional_target * weight
            shares = round(target_notional / price, 2) if price else 0
            # Cost basis: ±15% off current price so unrealized P&L isn't 0.
            cost_basis = round(price * r.uniform(0.85, 1.15), 2)
            days_held = r.randint(15, 540)
            added_at = base - timedelta(days=days_held)
            rows.append({
                "persona_id": persona_id,
                "portfolio_name": spec["portfolio_name"],
                "ticker": ticker,
                "target_weight": round(weight, 4),
                "shares_held": shares,
                "avg_cost_basis": cost_basis,
                "added_at": added_at.isoformat(),
            })
    return rows


# Watchlists per persona — hand-curated to match each persona's focus areas.
PERSONA_WATCHLISTS: dict[str, list[str]] = {
    "alice-acme":    ["AAPL", "MSFT", "NVDA", "JPM", "JNJ", "XOM", "BLK", "TSLA"],
    "priya-acme":    ["AAPL", "MSFT", "NVDA", "JPM"],   # smaller — working set
    "marcus-helios": ["NVDA", "TSLA", "AAPL", "JPM", "XOM", "META", "BLK", "GS"],
    "sarah-beacon":  ["AAPL", "JNJ", "MSFT", "WMT", "BLK", "PG", "JPM"],
    "diana-compass": ["AAPL", "MSFT", "GOOGL"],         # smallest — Trial
}


def gen_persona_watchlists() -> list[dict]:
    rows = []
    base = date(2026, 5, 1)
    for persona_id, tickers in PERSONA_WATCHLISTS.items():
        r = deterministic_random(f"wl-{persona_id}")
        for i, t in enumerate(tickers):
            days_ago = r.randint(1, 60)
            added_at = base - timedelta(days=days_ago)
            rows.append({
                "persona_id": persona_id,
                "ticker": t,
                "added_at": added_at.isoformat(),
                "rank": i + 1,
            })
    return rows


# ── SQL emission ────────────────────────────────────────────────────


def sql_str(v) -> str:
    if v is None:
        return "NULL"
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v).replace("'", "''")
    return f"'{s}'"


def emit_insert(table: str, rows: list[dict]) -> str:
    if not rows:
        return f"-- {table}: no rows\n"
    cols = list(rows[0].keys())
    out = [f"INSERT INTO {table} ({', '.join(cols)}) VALUES"]
    values = []
    for row in rows:
        values.append("  (" + ", ".join(sql_str(row[c]) for c in cols) + ")")
    out.append(",\n".join(values) + ";")
    return "\n".join(out) + "\n"


DDL = {
    f"{CATALOG}.{SCHEMA}.equity_universe_enriched": dedent("""
        CREATE OR REPLACE TABLE {tbl} (
            ticker                          STRING NOT NULL,
            name                            STRING NOT NULL,
            sector                          STRING,
            sub_industry                    STRING,
            hq_city                         STRING,
            hq_country                      STRING,
            mkt_cap_usd_b                   DOUBLE,
            employees_k                     DOUBLE,
            founded                         INT,
            factor_quality                  DOUBLE,
            factor_momentum                 DOUBLE,
            factor_value                    DOUBLE,
            factor_low_vol                  DOUBLE,
            esg_letter                      STRING,
            esg_score                       INT,
            climate_letter                  STRING,
            carbon_intensity_t_per_m_rev    DOUBLE,
            top_holder_1                    STRING,
            top_holder_1_pct                DOUBLE,
            top_holder_2                    STRING,
            top_holder_2_pct                DOUBLE,
            top_holder_3                    STRING,
            top_holder_3_pct                DOUBLE,
            last_close                      DOUBLE,
            pct_chg_1d                      DOUBLE,
            pct_chg_1w                      DOUBLE,
            pct_chg_1m                      DOUBLE,
            pct_chg_ytd                     DOUBLE
        )
        COMMENT 'Top ~40 S&P 500 tickers enriched with synthetic factor exposures, ESG/climate scores, holders, and current price action. Drives the Helix /companies app surface and the embedded AI agents (Profiler, Factor Lens, ESG Lens, Holdings).';
    """),
    f"{CATALOG}.{SCHEMA}.report_ticker_mentions": dedent("""
        CREATE OR REPLACE TABLE {tbl} (
            report_id    STRING NOT NULL,
            ticker       STRING NOT NULL
        )
        COMMENT 'Many-to-many mapping of analyst_reports.report_id → equity_universe.ticker. Curated based on report titles + tags. Drives the Research Link agent that connects /companies/<ticker> to Helix analyst notes.';
    """),
    f"{CATALOG}.{SCHEMA}.news_events": dedent("""
        CREATE OR REPLACE TABLE {tbl} (
            event_date   DATE NOT NULL,
            ticker       STRING NOT NULL,
            category     STRING,
            sentiment    STRING,
            headline     STRING,
            body         STRING
        )
        COMMENT 'Synthetic news + corporate events per ticker (3-5 items each). Categories: Earnings, Strategy, Analyst, Regulatory, ESG, Product, Macro. Drives the Movers agent.';
    """),
    f"{CATALOG}.{SCHEMA}.earnings_calendar": dedent("""
        CREATE OR REPLACE TABLE {tbl} (
            ticker             STRING NOT NULL,
            quarter            STRING NOT NULL,
            reporting_date     DATE NOT NULL,
            is_future          BOOLEAN,
            eps_estimate       DOUBLE,
            eps_actual         DOUBLE,
            surprise_pct       DOUBLE
        )
        COMMENT 'Synthetic earnings calendar — last 4 quarters + next 2 per ticker. EPS estimate vs actual + surprise %. Drives earnings-aware agent tiles.';
    """),
    f"{CATALOG}.{SCHEMA}.persona_watchlists": dedent("""
        CREATE OR REPLACE TABLE {tbl} (
            persona_id     STRING NOT NULL,
            ticker         STRING NOT NULL,
            added_at       DATE,
            rank           INT
        )
        COMMENT 'Per-persona watchlist + recent-view feed. Drives the Continue-where-you-left-off rails and persona-aware ordering across /companies.';
    """),
    f"{CATALOG}.{SCHEMA}.persona_portfolios": dedent("""
        CREATE OR REPLACE TABLE {tbl} (
            persona_id        STRING NOT NULL,
            portfolio_name    STRING NOT NULL,
            ticker            STRING NOT NULL,
            target_weight     DOUBLE,
            shares_held       DOUBLE,
            avg_cost_basis    DOUBLE,
            added_at          DATE
        )
        COMMENT 'Per-persona portfolio holdings. Joins with equity_universe_enriched to compute current value, unrealized P&L, factor/ESG profile. Drives the /assets page + Risk Reviewer agent.';
    """),
}


def main():
    OUT.parent.mkdir(parents=True, exist_ok=True)
    random.seed(RANDOM_SEED)

    blocks = ["-- Helix synthetic data seed — generated by bundle/seed/synthetic_data.py", ""]

    datasets = [
        (f"{CATALOG}.{SCHEMA}.equity_universe_enriched", gen_equity_universe_enriched()),
        (f"{CATALOG}.{SCHEMA}.report_ticker_mentions",         gen_report_ticker_mentions()),
        (f"{CATALOG}.{SCHEMA}.news_events",              gen_news_events()),
        (f"{CATALOG}.{SCHEMA}.earnings_calendar",        gen_earnings_calendar()),
        (f"{CATALOG}.{SCHEMA}.persona_watchlists",           gen_persona_watchlists()),
        (f"{CATALOG}.{SCHEMA}.persona_portfolios",           gen_persona_portfolios()),
    ]

    for tbl, rows in datasets:
        blocks.append(f"-- ── {tbl} ({len(rows)} rows) ──")
        blocks.append(DDL[tbl].strip().format(tbl=tbl))
        blocks.append(emit_insert(tbl, rows))
        blocks.append("")

    OUT.write_text("\n".join(blocks))
    print(f"Wrote {OUT}")
    for tbl, rows in datasets:
        print(f"  {tbl}: {len(rows)} rows")


if __name__ == "__main__":
    main()
