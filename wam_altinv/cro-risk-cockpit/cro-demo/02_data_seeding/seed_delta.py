"""
Seed script — runs inside Databricks to populate cro_demo Delta tables.
Execute via: databricks runs submit --inline with this file as a notebook task.
"""
import random, math
from datetime import datetime, timedelta, date, timezone

random.seed(42)
CATALOG = "serverless_stable_suresh_catalog"
SCHEMA  = "cro_demo"

FUNDS = [
    {"fund_id": "GLOBAL_ALPHA",  "fund_name": "Global Alpha Fund"},
    {"fund_id": "MACRO_OPP",     "fund_name": "Macro Opportunities Fund"},
    {"fund_id": "CREDIT_STRAT",  "fund_name": "Credit Strategies Fund"},
    # ETF-based synthetic portfolios
    {"fund_id": "GLOBAL_CORE_EQ",  "fund_name": "Global Core Equity (URTH/SPDW)"},
    {"fund_id": "WORLD_QUALITY",   "fund_name": "World Quality Core (SWDA)"},
    {"fund_id": "FINANCIALS_TILT", "fund_name": "Financials Tilt Portfolio (URTH/VFH)"},
    {"fund_id": "MULTI_MANAGER",   "fund_name": "Institutional Multi-Manager"},
]

# ── ETF Portfolio definitions: (ticker, name, asset_class, sector, region, weight_pct, beta) ──
# Weights reflect actual ETF compositions; sum to 100.0 per portfolio
ETF_PORTFOLIOS = {
    # 70% URTH (iShares MSCI World) + 30% SPDW (SPDR Developed ex-US)
    "GLOBAL_CORE_EQ": {
        "nav": 482_350_000,
        "benchmark": "MSCI World Index",
        "ytd_return_pct": 8.3,
        "sharpe": 1.42,
        "positions": [
            ("MSFT",       "Microsoft Corp",          "Equity", "Technology",             "NA",    4.5, 1.10),
            ("AAPL",       "Apple Inc",               "Equity", "Technology",             "NA",    4.2, 1.18),
            ("NVDA",       "NVIDIA Corp",             "Equity", "Technology",             "NA",    3.8, 1.52),
            ("AMZN",       "Amazon.com Inc",          "Equity", "Consumer Discretionary", "NA",    2.5, 1.22),
            ("META",       "Meta Platforms",          "Equity", "Technology",             "NA",    2.2, 1.31),
            ("GOOGL",      "Alphabet Inc",            "Equity", "Technology",             "NA",    2.0, 1.12),
            ("LLY",        "Eli Lilly & Co",          "Equity", "Healthcare",             "NA",    1.1, 0.75),
            ("TSLA",       "Tesla Inc",               "Equity", "Consumer Discretionary", "NA",    1.3, 1.65),
            ("JPM",        "JPMorgan Chase",          "Equity", "Financials",             "NA",    1.4, 1.08),
            ("UNH",        "UnitedHealth Group",      "Equity", "Healthcare",             "NA",    1.0, 0.68),
            ("JNJ",        "Johnson & Johnson",       "Equity", "Healthcare",             "NA",    0.9, 0.58),
            ("VISA",       "Visa Inc",                "Equity", "Financials",             "NA",    0.8, 0.95),
            ("PG",         "Procter & Gamble",        "Equity", "Consumer Staples",       "NA",    0.8, 0.52),
            ("XOM",        "Exxon Mobil",             "Equity", "Energy",                 "NA",    0.8, 0.85),
            ("BAC",        "Bank of America",         "Equity", "Financials",             "NA",    0.7, 1.15),
            ("MRK",        "Merck & Co",              "Equity", "Healthcare",             "NA",    0.6, 0.62),
            ("KO",         "Coca-Cola Co",            "Equity", "Consumer Staples",       "NA",    0.5, 0.48),
            # SPDW sleeve — developed ex-US
            ("ASML.AS",    "ASML Holding NV",         "Equity", "Technology",             "EMEA",  1.8, 1.22),
            ("NESN.SW",    "Nestle SA",               "Equity", "Consumer Staples",       "EMEA",  1.5, 0.52),
            ("NVO",        "Novo Nordisk A/S",        "Equity", "Healthcare",             "EMEA",  1.4, 0.80),
            ("SAP.DE",     "SAP SE",                  "Equity", "Technology",             "EMEA",  1.1, 0.92),
            ("AZN.L",      "AstraZeneca PLC",         "Equity", "Healthcare",             "EMEA",  1.0, 0.68),
            ("SHEL.L",     "Shell PLC",               "Equity", "Energy",                 "EMEA",  0.9, 0.90),
            ("ROG.SW",     "Roche Holding AG",        "Equity", "Healthcare",             "EMEA",  0.8, 0.62),
            ("MC.PA",      "LVMH Moet Hennessy",      "Equity", "Consumer Discretionary", "EMEA",  0.8, 0.98),
            ("NOVN.SW",    "Novartis AG",             "Equity", "Healthcare",             "EMEA",  0.7, 0.60),
            ("HSBA.L",     "HSBC Holdings PLC",       "Equity", "Financials",             "EMEA",  0.7, 0.85),
            ("SIE.DE",     "Siemens AG",              "Equity", "Industrials",            "EMEA",  0.6, 1.05),
            ("7203.T",     "Toyota Motor Corp",       "Equity", "Consumer Discretionary", "APAC",  1.2, 0.82),
            ("005930.KS",  "Samsung Electronics",     "Equity", "Technology",             "APAC",  1.0, 1.10),
            ("BHP.AX",     "BHP Group Ltd",           "Equity", "Materials",              "APAC",  0.6, 0.95),
            ("SPDW_TAIL",  "SPDW Diversified Tail",   "Equity", "Consumer Staples",       "EMEA", 53.3, 0.88),
        ],
    },
    # 100% SWDA (iShares Core MSCI World UCITS ETF) — MSCI World benchmarked
    "WORLD_QUALITY": {
        "nav": 318_600_000,
        "benchmark": "MSCI World Index",
        "ytd_return_pct": 7.9,
        "sharpe": 1.38,
        "positions": [
            ("MSFT",       "Microsoft Corp",          "Equity", "Technology",             "NA",    4.8, 1.10),
            ("AAPL",       "Apple Inc",               "Equity", "Technology",             "NA",    4.5, 1.18),
            ("NVDA",       "NVIDIA Corp",             "Equity", "Technology",             "NA",    4.0, 1.52),
            ("AMZN",       "Amazon.com Inc",          "Equity", "Consumer Discretionary", "NA",    2.6, 1.22),
            ("META",       "Meta Platforms",          "Equity", "Technology",             "NA",    2.3, 1.31),
            ("GOOGL",      "Alphabet Inc",            "Equity", "Technology",             "NA",    2.1, 1.12),
            ("LLY",        "Eli Lilly & Co",          "Equity", "Healthcare",             "NA",    1.2, 0.75),
            ("TSLA",       "Tesla Inc",               "Equity", "Consumer Discretionary", "NA",    1.2, 1.65),
            ("JPM",        "JPMorgan Chase",          "Equity", "Financials",             "NA",    1.5, 1.08),
            ("UNH",        "UnitedHealth Group",      "Equity", "Healthcare",             "NA",    1.1, 0.68),
            ("VISA",       "Visa Inc",                "Equity", "Financials",             "NA",    0.9, 0.95),
            ("PG",         "Procter & Gamble",        "Equity", "Consumer Staples",       "NA",    0.8, 0.52),
            ("JNJ",        "Johnson & Johnson",       "Equity", "Healthcare",             "NA",    0.8, 0.58),
            ("XOM",        "Exxon Mobil",             "Equity", "Energy",                 "NA",    0.7, 0.85),
            ("ASML.AS",    "ASML Holding NV",         "Equity", "Technology",             "EMEA",  1.9, 1.22),
            ("NESN.SW",    "Nestle SA",               "Equity", "Consumer Staples",       "EMEA",  1.6, 0.52),
            ("NVO",        "Novo Nordisk A/S",        "Equity", "Healthcare",             "EMEA",  1.5, 0.80),
            ("SAP.DE",     "SAP SE",                  "Equity", "Technology",             "EMEA",  1.2, 0.92),
            ("AZN.L",      "AstraZeneca PLC",         "Equity", "Healthcare",             "EMEA",  1.1, 0.68),
            ("ROG.SW",     "Roche Holding AG",        "Equity", "Healthcare",             "EMEA",  0.9, 0.62),
            ("NOVN.SW",    "Novartis AG",             "Equity", "Healthcare",             "EMEA",  0.8, 0.60),
            ("MC.PA",      "LVMH Moet Hennessy",      "Equity", "Consumer Discretionary", "EMEA",  0.8, 0.98),
            ("SHEL.L",     "Shell PLC",               "Equity", "Energy",                 "EMEA",  0.7, 0.90),
            ("7203.T",     "Toyota Motor Corp",       "Equity", "Consumer Discretionary", "APAC",  1.0, 0.82),
            ("005930.KS",  "Samsung Electronics",     "Equity", "Technology",             "APAC",  0.9, 1.10),
            ("SWDA_TAIL",  "SWDA Diversified Tail",   "Equity", "Technology",             "EMEA", 59.1, 0.90),
        ],
    },
    # 80% URTH + 20% VFH (Vanguard Financials ETF) — sector-overweight active sim
    "FINANCIALS_TILT": {
        "nav": 246_800_000,
        "benchmark": "MSCI World / Financials OW",
        "ytd_return_pct": 11.2,
        "sharpe": 1.28,
        "positions": [
            ("MSFT",       "Microsoft Corp",          "Equity", "Technology",             "NA",    3.6, 1.10),
            ("AAPL",       "Apple Inc",               "Equity", "Technology",             "NA",    3.4, 1.18),
            ("NVDA",       "NVIDIA Corp",             "Equity", "Technology",             "NA",    3.0, 1.52),
            ("AMZN",       "Amazon.com Inc",          "Equity", "Consumer Discretionary", "NA",    2.0, 1.22),
            ("META",       "Meta Platforms",          "Equity", "Technology",             "NA",    1.8, 1.31),
            ("GOOGL",      "Alphabet Inc",            "Equity", "Technology",             "NA",    1.6, 1.12),
            # VFH sleeve — heavy Financials
            ("JPM",        "JPMorgan Chase",          "Equity", "Financials",             "NA",    6.8, 1.08),
            ("BAC",        "Bank of America",         "Equity", "Financials",             "NA",    4.2, 1.15),
            ("WFC",        "Wells Fargo & Co",        "Equity", "Financials",             "NA",    3.1, 1.20),
            ("GS",         "Goldman Sachs",           "Equity", "Financials",             "NA",    2.8, 1.35),
            ("MS",         "Morgan Stanley",          "Equity", "Financials",             "NA",    2.5, 1.28),
            ("BLK",        "BlackRock Inc",           "Equity", "Financials",             "NA",    2.2, 1.05),
            ("SPGI",       "S&P Global Inc",          "Equity", "Financials",             "NA",    2.0, 1.12),
            ("AXP",        "American Express",        "Equity", "Financials",             "NA",    1.8, 1.15),
            ("C",          "Citigroup Inc",           "Equity", "Financials",             "NA",    1.5, 1.22),
            ("USB",        "U.S. Bancorp",            "Equity", "Financials",             "NA",    1.2, 1.05),
            ("SCHW",       "Charles Schwab",          "Equity", "Financials",             "NA",    1.1, 1.18),
            ("VISA",       "Visa Inc",                "Equity", "Financials",             "NA",    1.8, 0.95),
            ("MA",         "Mastercard Inc",          "Equity", "Financials",             "NA",    1.6, 0.98),
            # Intl developed (URTH sleeve)
            ("ASML.AS",    "ASML Holding NV",         "Equity", "Technology",             "EMEA",  1.4, 1.22),
            ("HSBA.L",     "HSBC Holdings PLC",       "Equity", "Financials",             "EMEA",  1.2, 0.85),
            ("BNP.PA",     "BNP Paribas SA",          "Equity", "Financials",             "EMEA",  0.8, 1.10),
            ("ING.AS",     "ING Groep NV",            "Equity", "Financials",             "EMEA",  0.7, 1.05),
            ("7203.T",     "Toyota Motor Corp",       "Equity", "Consumer Discretionary", "APAC",  0.9, 0.82),
            ("VFH_TAIL",   "VFH/URTH Diversified Tail","Equity","Consumer Staples",       "NA",   42.5, 0.92),
        ],
    },
    # Multi-manager: ETF sleeves + 13F-style aggregate
    "MULTI_MANAGER": {
        "nav": 1_385_000_000,
        "benchmark": "MSCI ACWI",
        "ytd_return_pct": 9.6,
        "sharpe": 1.55,
        "positions": [
            # Manager A sleeve — US Growth (URTH-like)
            ("MSFT",       "Microsoft Corp",          "Equity", "Technology",             "NA",    3.2, 1.10),
            ("AAPL",       "Apple Inc",               "Equity", "Technology",             "NA",    3.0, 1.18),
            ("NVDA",       "NVIDIA Corp",             "Equity", "Technology",             "NA",    2.8, 1.52),
            ("AMZN",       "Amazon.com Inc",          "Equity", "Consumer Discretionary", "NA",    1.9, 1.22),
            ("GOOGL",      "Alphabet Inc",            "Equity", "Technology",             "NA",    1.5, 1.12),
            ("META",       "Meta Platforms",          "Equity", "Technology",             "NA",    1.4, 1.31),
            # Manager B sleeve — Global Dividend / Value
            ("JPM",        "JPMorgan Chase",          "Equity", "Financials",             "NA",    1.8, 1.08),
            ("JNJ",        "Johnson & Johnson",       "Equity", "Healthcare",             "NA",    1.2, 0.58),
            ("PG",         "Procter & Gamble",        "Equity", "Consumer Staples",       "NA",    1.0, 0.52),
            ("XOM",        "Exxon Mobil",             "Equity", "Energy",                 "NA",    0.9, 0.85),
            ("KO",         "Coca-Cola Co",            "Equity", "Consumer Staples",       "NA",    0.8, 0.48),
            ("MRK",        "Merck & Co",              "Equity", "Healthcare",             "NA",    0.8, 0.62),
            # Manager C sleeve — International Developed (SPDW-like)
            ("ASML.AS",    "ASML Holding NV",         "Equity", "Technology",             "EMEA",  2.1, 1.22),
            ("NESN.SW",    "Nestle SA",               "Equity", "Consumer Staples",       "EMEA",  1.8, 0.52),
            ("NVO",        "Novo Nordisk A/S",        "Equity", "Healthcare",             "EMEA",  1.7, 0.80),
            ("SAP.DE",     "SAP SE",                  "Equity", "Technology",             "EMEA",  1.3, 0.92),
            ("ROG.SW",     "Roche Holding AG",        "Equity", "Healthcare",             "EMEA",  1.1, 0.62),
            ("AZN.L",      "AstraZeneca PLC",         "Equity", "Healthcare",             "EMEA",  1.0, 0.68),
            ("MC.PA",      "LVMH Moet Hennessy",      "Equity", "Consumer Discretionary", "EMEA",  0.9, 0.98),
            ("SHEL.L",     "Shell PLC",               "Equity", "Energy",                 "EMEA",  0.8, 0.90),
            # Manager D sleeve — APAC
            ("7203.T",     "Toyota Motor Corp",       "Equity", "Consumer Discretionary", "APAC",  1.5, 0.82),
            ("005930.KS",  "Samsung Electronics",     "Equity", "Technology",             "APAC",  1.3, 1.10),
            ("9984.T",     "SoftBank Group",          "Equity", "Technology",             "APAC",  0.7, 1.28),
            ("BHP.AX",     "BHP Group Ltd",           "Equity", "Materials",              "APAC",  0.8, 0.95),
            ("VALE3.SA",   "Vale SA",                 "Equity", "Materials",              "LATAM", 0.6, 1.05),
            # Fixed income overlay
            ("UST10Y",     "US Treasury 10Y",         "Fixed Income", "Sovereign",        "NA",    4.0, 0.10),
            ("BUND10Y",    "German Bund 10Y",         "Fixed Income", "Sovereign",        "EMEA",  2.0, 0.08),
            ("LQD",        "IG Corporate Bond ETF",   "Fixed Income", "Corporate IG",     "NA",    3.0, 0.25),
            # Alternatives / hedging
            ("GC=F",       "Gold Futures",            "Commodity",    "Precious Metals",  "NA",    1.5, 0.12),
            ("SPX_PUT",    "S&P 500 Put Spread",      "Derivatives",  "Index Options",    "NA",    0.5, -0.30),
            ("ACWI_TAIL",  "MSCI ACWI Diversified Tail","Equity",    "Technology",       "NA",   52.5, 0.95),
        ],
    },
}

POSITIONS_TEMPLATE = [
    ("AAPL",      "Apple Inc",                  "Equity",       "Technology",           "NA"),
    ("MSFT",      "Microsoft Corp",              "Equity",       "Technology",           "NA"),
    ("NVDA",      "NVIDIA Corp",                 "Equity",       "Technology",           "NA"),
    ("GOOGL",     "Alphabet Inc",                "Equity",       "Technology",           "NA"),
    ("AMZN",      "Amazon.com Inc",              "Equity",       "Technology",           "NA"),
    ("META",      "Meta Platforms",              "Equity",       "Technology",           "NA"),
    ("JPM",       "JPMorgan Chase",              "Equity",       "Financials",           "NA"),
    ("GS",        "Goldman Sachs",               "Equity",       "Financials",           "NA"),
    ("MS",        "Morgan Stanley",              "Equity",       "Financials",           "NA"),
    ("BAC",       "Bank of America",             "Equity",       "Financials",           "NA"),
    ("JNJ",       "Johnson & Johnson",           "Equity",       "Healthcare",           "NA"),
    ("UNH",       "UnitedHealth Group",          "Equity",       "Healthcare",           "NA"),
    ("PFE",       "Pfizer Inc",                  "Equity",       "Healthcare",           "NA"),
    ("XOM",       "Exxon Mobil",                 "Equity",       "Energy",               "NA"),
    ("CVX",       "Chevron Corp",                "Equity",       "Energy",               "NA"),
    ("PG",        "Procter & Gamble",            "Equity",       "Consumer Staples",     "NA"),
    ("KO",        "Coca-Cola Co",                "Equity",       "Consumer Staples",     "NA"),
    ("TSLA",      "Tesla Inc",                   "Equity",       "Consumer Discretionary","NA"),
    ("HD",        "Home Depot",                  "Equity",       "Consumer Discretionary","NA"),
    ("CAT",       "Caterpillar Inc",             "Equity",       "Industrials",          "NA"),
    ("NESN",      "Nestle SA",                   "Equity",       "Consumer Staples",     "EMEA"),
    ("ASML",      "ASML Holding",                "Equity",       "Technology",           "EMEA"),
    ("SAP",       "SAP SE",                      "Equity",       "Technology",           "EMEA"),
    ("SHEL",      "Shell PLC",                   "Equity",       "Energy",               "EMEA"),
    ("AZN",       "AstraZeneca",                 "Equity",       "Healthcare",           "EMEA"),
    ("TOYOTA",    "Toyota Motor",                "Equity",       "Consumer Discretionary","APAC"),
    ("SOFTBANK",  "SoftBank Group",              "Equity",       "Technology",           "APAC"),
    ("SAMSUNG",   "Samsung Electronics",         "Equity",       "Technology",           "APAC"),
    ("BABA",      "Alibaba Group",               "Equity",       "Technology",           "APAC"),
    ("VALE",      "Vale SA",                     "Equity",       "Materials",            "LATAM"),
    ("UST10Y",    "US Treasury 10Y",             "Fixed Income", "Sovereign",            "NA"),
    ("UST2Y",     "US Treasury 2Y",              "Fixed Income", "Sovereign",            "NA"),
    ("UST30Y",    "US Treasury 30Y",             "Fixed Income", "Sovereign",            "NA"),
    ("BUND10Y",   "German Bund 10Y",             "Fixed Income", "Sovereign",            "EMEA"),
    ("JGB10Y",    "Japan Govt Bond 10Y",         "Fixed Income", "Sovereign",            "APAC"),
    ("LQD",       "IG Corporate Bond ETF",       "Fixed Income", "Corporate IG",         "NA"),
    ("HYG",       "HY Corporate Bond ETF",       "Fixed Income", "Corporate HY",         "NA"),
    ("EMB",       "EM Bond ETF",                 "Fixed Income", "Sovereign",            "LATAM"),
    ("EURUSD",    "EUR/USD",                     "FX",           "G10",                  "EMEA"),
    ("GBPUSD",    "GBP/USD",                     "FX",           "G10",                  "EMEA"),
    ("USDJPY",    "USD/JPY",                     "FX",           "G10",                  "APAC"),
    ("USDCNY",    "USD/CNY",                     "FX",           "EM",                   "APAC"),
    ("USDBRL",    "USD/BRL",                     "FX",           "EM",                   "LATAM"),
    ("GOLD",      "Gold Futures",                "Commodity",    "Precious Metals",       "NA"),
    ("WTI",       "Crude Oil WTI",               "Commodity",    "Energy",               "NA"),
    ("SILVER",    "Silver Futures",              "Commodity",    "Precious Metals",       "NA"),
    ("NATGAS",    "Natural Gas",                 "Commodity",    "Energy",               "NA"),
    ("COPPER",    "Copper Futures",              "Commodity",    "Industrial Metals",     "NA"),
    ("SPX_PUT",   "S&P 500 Put Option",          "Derivatives",  "Index Options",         "NA"),
    ("VIX_CALL",  "VIX Call Option",             "Derivatives",  "Volatility",            "NA"),
    ("IRS_5Y",    "Interest Rate Swap 5Y",       "Derivatives",  "Rates",                 "NA"),
    ("CDS_IG",    "CDX IG Index",                "Derivatives",  "Credit",                "NA"),
]

def _price(ac):
    if ac == "Equity":        return random.uniform(30, 500)
    if ac == "Fixed Income":  return random.uniform(90, 110)
    if ac == "FX":            return random.uniform(0.6, 160)
    if ac == "Commodity":     return random.uniform(2, 2500)
    if ac == "Derivatives":   return random.uniform(1, 50)
    return 100

# ── Generate positions ──────────────────────────────────────────────────────
position_rows = []
today = date.today()
now   = datetime.now(timezone.utc)

# Legacy active funds — random sampling from template
LEGACY_FUND_IDS = {"GLOBAL_ALPHA", "MACRO_OPP", "CREDIT_STRAT"}

for fund in FUNDS:
    if fund["fund_id"] in ETF_PORTFOLIOS:
        # ETF-based portfolio: use predefined weights from NAV
        etf = ETF_PORTFOLIOS[fund["fund_id"]]
        nav = etf["nav"]
        for (ticker, name, ac, sector, region, wt_pct, beta) in etf["positions"]:
            mv    = nav * wt_pct / 100.0
            dp    = mv * random.gauss(0, 0.008)   # ETFs have lower daily vol
            up    = mv * random.uniform(-0.08, 0.12)
            var_c = abs(mv * random.uniform(0.008, 0.025))
            position_rows.append((
                fund["fund_id"], ticker, name, ac, sector, region,
                round(mv, 2), round(wt_pct, 2), round(dp, 2),
                round(up, 2), round(var_c, 2), round(beta, 3),
                None, None,
                today, now
            ))
        continue

    # Legacy active fund — random sampling
    n        = random.randint(44, 50)
    selected = random.sample(POSITIONS_TEMPLATE, n)
    raw      = []
    total_mv = 0
    for t in selected:
        ticker, name, ac, sector, region = t
        price   = _price(ac)
        qty     = random.randint(100, 50000)
        mv      = qty * price
        dp      = mv * random.gauss(0, 0.015)
        up      = (price - price * random.uniform(0.85, 1.15)) * qty
        var_c   = abs(mv * random.uniform(0.01, 0.05))
        beta    = random.uniform(0.3, 1.8) if ac == "Equity" else random.uniform(-0.5, 0.5)
        total_mv += mv
        raw.append((fund["fund_id"], ticker, name, ac, sector, region, mv, dp, up, var_c, beta))

    for r in raw:
        wt = r[6] / total_mv * 100 if total_mv else 0
        position_rows.append((r[0], r[1], r[2], r[3], r[4], r[5],
                               round(r[6], 2), round(wt, 2), round(r[7], 2),
                               round(r[8], 2), round(r[9], 2), round(r[10], 3),
                               None, None,
                               today, now))

# ── Generate fund_metrics ───────────────────────────────────────────────────
fund_metric_rows = []
for fund in FUNDS:
    fps = [r for r in position_rows if r[0] == fund["fund_id"]]
    nav = sum(r[6] for r in fps)
    dp  = sum(r[8] for r in fps)

    if fund["fund_id"] in ETF_PORTFOLIOS:
        etf   = ETF_PORTFOLIOS[fund["fund_id"]]
        nav   = etf["nav"]   # use canonical NAV
        dp    = nav * random.gauss(0, 0.006)
        var95 = nav * random.uniform(0.006, 0.010)   # ETFs have tighter VaR
        ytd   = etf["ytd_return_pct"]
        sharpe= etf["sharpe"]
        bench = etf["benchmark"]
        active_risk = round(random.uniform(0.8, 1.8), 2)  # low tracking error
        drawdown    = round(random.uniform(-0.08, -0.02), 4)
    else:
        var95 = nav * random.uniform(0.008, 0.015)
        ytd   = round(random.uniform(-5.0, 12.0), 4)
        sharpe= round(random.uniform(0.5, 2.5), 2)
        bench = "MSCI ACWI"
        active_risk = round(random.uniform(1.5, 3.5), 2)
        drawdown    = round(random.uniform(-0.15, -0.03), 4)

    fund_metric_rows.append((
        fund["fund_id"], fund["fund_name"],
        round(nav, 2), round(dp, 2),
        round(dp / nav * 100, 4) if nav else 0,
        round(ytd, 4),
        round(sharpe, 2),
        drawdown,
        round(var95, 2),
        active_risk,
        bench,
        today, now
    ))

# ── Generate risk_limits ────────────────────────────────────────────────────
limit_defs = [
    ("VaR",          "Portfolio VaR 99% 1-Day",      0.025),
    ("Concentration","Single Name Concentration",     0.10),
    ("Sector",       "Sector Exposure Limit",          0.30),
    ("Leverage",     "Gross Leverage Limit",           2.0),
    ("Duration",     "Portfolio Duration Limit",       8.0),
]
limit_rows = []
breach_source = []
for fund in FUNDS:
    for lt, ln, lv in limit_defs:
        util    = random.uniform(0.4, 1.15)
        current = lv * util
        status  = "Normal" if util < 0.8 else ("Warning" if util < 1.0 else "Breach")
        limit_rows.append((fund["fund_id"], ln, lt, round(lv, 4), round(current, 4),
                           round(util, 4), status, today, now))
        if status in ("Warning", "Breach"):
            breach_source.append((fund["fund_id"], ln, lt, round(current, 4),
                                  round(lv, 4), status))

# ── Generate risk_limit_breaches ────────────────────────────────────────────
tickers  = ["NVDA", "AAPL", "TSLA", "GS", "JPM", "XOM", "UST30Y", "HYG"]
sectors  = ["Technology", "Financials", "Energy", "Healthcare"]
breach_rows = []
for bfund, bln, blt, bcurr, blv, bstatus in breach_source:
    for _ in range(random.randint(1, 3)):
        sev    = "Critical" if bstatus == "Breach" else "Warning"
        ts     = now - timedelta(hours=random.randint(1, 72))
        ack    = random.random() < 0.3
        ticker = random.choice(tickers)
        excess = round(bcurr - blv, 4)
        expl   = f"{blt} limit breach: current {bcurr:.4f} vs limit {blv:.4f}. Key driver: {ticker} in {random.choice(sectors)} sector."
        breach_rows.append((bfund, bln, blt, bcurr, blv, excess, sev, expl,
                            ack, "Risk Manager" if ack else None,
                            (ts + timedelta(minutes=30)) if ack else None,
                            ts))

# ── Generate var_history ────────────────────────────────────────────────────
var_rows = []
for fund in FUNDS:
    base_nav  = random.uniform(800_000_000, 2_000_000_000)
    base_v95  = base_nav * random.uniform(0.008, 0.012)
    for day in range(252):
        d          = today - timedelta(days=252 - day)
        base_nav  *= (1 + random.gauss(0.0003, 0.008))
        vol        = 1 + 0.3 * math.sin(day / 30)
        v95        = base_v95 * vol * random.uniform(0.9, 1.1)
        v99        = v95 * random.uniform(1.4, 1.7)
        cv95       = v95 * random.uniform(1.2, 1.5)
        cv99       = cv95 * random.uniform(1.1, 1.3)
        var_rows.append((fund["fund_id"], d, round(v95, 2), round(v99, 2),
                         round(cv95, 2), round(cv99, 2), round(base_nav, 2), "Historical"))

# ── Write to Delta via Spark ─────────────────────────────────────────────────
from pyspark.sql import SparkSession
from pyspark.sql.types import *

spark = SparkSession.builder.getOrCreate()
spark.sql(f"USE CATALOG {CATALOG}")
# Create the demo schema from scratch (idempotent) — setup needs no manual pre-steps.
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
spark.sql(f"USE SCHEMA {SCHEMA}")

# positions
pos_schema = StructType([
    StructField("fund_id",          StringType()),
    StructField("ticker",           StringType()),
    StructField("asset_name",       StringType()),
    StructField("asset_class",      StringType()),
    StructField("sector",           StringType()),
    StructField("region",           StringType()),
    StructField("market_value",     DoubleType()),
    StructField("weight_pct",       DoubleType()),
    StructField("daily_pnl",        DoubleType()),
    StructField("unrealized_pnl",   DoubleType()),
    StructField("var_contribution", DoubleType()),
    StructField("beta",             DoubleType()),
    StructField("dv01",             DoubleType(), True),
    StructField("cs01",             DoubleType(), True),
    StructField("as_of_date",       DateType()),
    StructField("updated_at",       TimestampType()),
])
spark.createDataFrame(position_rows, pos_schema).write.mode("overwrite").saveAsTable("positions")
print(f"positions: {len(position_rows)} rows")

# fund_metrics
fm_schema = StructType([
    StructField("fund_id",       StringType()),
    StructField("fund_name",     StringType()),
    StructField("nav",           DoubleType()),
    StructField("daily_pnl",     DoubleType()),
    StructField("daily_return",  DoubleType()),
    StructField("ytd_return",    DoubleType()),
    StructField("sharpe_ratio",  DoubleType()),
    StructField("max_drawdown",  DoubleType()),
    StructField("var_95",        DoubleType()),
    StructField("active_risk",   DoubleType()),
    StructField("benchmark",     StringType()),
    StructField("as_of_date",    DateType()),
    StructField("updated_at",    TimestampType()),
])
spark.createDataFrame(fund_metric_rows, fm_schema).write.mode("overwrite").saveAsTable("fund_metrics")
print(f"fund_metrics: {len(fund_metric_rows)} rows")

# risk_limits
rl_schema = StructType([
    StructField("fund_id",         StringType()),
    StructField("limit_name",      StringType()),
    StructField("limit_type",      StringType()),
    StructField("limit_value",     DoubleType()),
    StructField("current_value",   DoubleType()),
    StructField("utilization_pct", DoubleType()),
    StructField("status",          StringType()),
    StructField("effective_date",  DateType()),
    StructField("updated_at",      TimestampType()),
])
spark.createDataFrame(limit_rows, rl_schema).write.mode("overwrite").saveAsTable("risk_limits")
print(f"risk_limits: {len(limit_rows)} rows")

# risk_limit_breaches
rb_schema = StructType([
    StructField("fund_id",          StringType()),
    StructField("limit_name",       StringType()),
    StructField("limit_type",       StringType()),
    StructField("breach_value",     DoubleType()),
    StructField("limit_value",      DoubleType()),
    StructField("excess_amount",    DoubleType()),
    StructField("severity",         StringType()),
    StructField("explanation",      StringType()),
    StructField("acknowledged",     BooleanType()),
    StructField("acknowledged_by",  StringType()),
    StructField("acknowledged_at",  TimestampType()),
    StructField("breach_ts",        TimestampType()),
])
spark.createDataFrame(breach_rows, rb_schema).write.mode("overwrite").saveAsTable("risk_limit_breaches")
print(f"risk_limit_breaches: {len(breach_rows)} rows")

# var_history
vh_schema = StructType([
    StructField("fund_id",          StringType()),
    StructField("calc_date",        DateType()),
    StructField("var_95",           DoubleType()),
    StructField("var_99",           DoubleType()),
    StructField("cvar_95",          DoubleType()),
    StructField("cvar_99",          DoubleType()),
    StructField("portfolio_value",  DoubleType()),
    StructField("method",           StringType()),
])
spark.createDataFrame(var_rows, vh_schema).write.mode("overwrite").saveAsTable("var_history")
print(f"var_history: {len(var_rows)} rows")

# news_sentiment (placeholder — will be populated by yfinance fetcher)
print("news_sentiment: will be populated by live yfinance fetcher")
print("All tables seeded successfully.")
