"""Generate realistic mock data for the Global Risk Cockpit."""
import random
import math
from datetime import datetime, timedelta, date, timezone

random.seed(42)

FUNDS = [
    {"fund_id": "GLOBAL_ALPHA",      "fund_name": "Global Alpha Fund"},
    {"fund_id": "MACRO_OPP",         "fund_name": "Macro Opportunities Fund"},
    {"fund_id": "CREDIT_STRAT",      "fund_name": "Credit Strategies Fund"},
    # ETF-based synthetic portfolios
    {"fund_id": "GLOBAL_CORE_EQ",    "fund_name": "Global Core Equity (URTH/SPDW)"},
    {"fund_id": "WORLD_QUALITY",     "fund_name": "World Quality Core (SWDA)"},
    {"fund_id": "FINANCIALS_TILT",   "fund_name": "Financials Tilt Portfolio (URTH/VFH)"},
    {"fund_id": "MULTI_MANAGER",     "fund_name": "Institutional Multi-Manager"},
    # Fixed Income portfolios
    {"fund_id": "US_CORE_AGG",       "fund_name": "US Core Aggregate Bond Fund"},
    {"fund_id": "GLOBAL_CREDIT_OPP", "fund_name": "Global Credit Opportunities Fund"},
    # Scotia GBM books (Head of Market Risk demo)
    {"fund_id": "SCOTIA_GBM_RATES",  "fund_name": "GBM Global Rates Book"},
    {"fund_id": "SCOTIA_GBM_LATAM",  "fund_name": "GBM LatAm Credit Book"},
]

# ETF portfolio position definitions: (ticker, name, asset_class, sector, region, weight_pct, beta)
ETF_PORTFOLIOS = {
    "GLOBAL_CORE_EQ": {
        "nav": 482_350_000, "benchmark": "MSCI World Index",
        "ytd_return_pct": 8.3, "sharpe": 1.42,
        "positions": [
            ("MSFT","Microsoft Corp","Equity","Technology","NA",4.5,1.10),
            ("AAPL","Apple Inc","Equity","Technology","NA",4.2,1.18),
            ("NVDA","NVIDIA Corp","Equity","Technology","NA",3.8,1.52),
            ("AMZN","Amazon.com Inc","Equity","Consumer Discretionary","NA",2.5,1.22),
            ("META","Meta Platforms","Equity","Technology","NA",2.2,1.31),
            ("GOOGL","Alphabet Inc","Equity","Technology","NA",2.0,1.12),
            ("LLY","Eli Lilly & Co","Equity","Healthcare","NA",1.1,0.75),
            ("TSLA","Tesla Inc","Equity","Consumer Discretionary","NA",1.3,1.65),
            ("JPM","JPMorgan Chase","Equity","Financials","NA",1.4,1.08),
            ("UNH","UnitedHealth Group","Equity","Healthcare","NA",1.0,0.68),
            ("JNJ","Johnson & Johnson","Equity","Healthcare","NA",0.9,0.58),
            ("VISA","Visa Inc","Equity","Financials","NA",0.8,0.95),
            ("PG","Procter & Gamble","Equity","Consumer Staples","NA",0.8,0.52),
            ("XOM","Exxon Mobil","Equity","Energy","NA",0.8,0.85),
            ("BAC","Bank of America","Equity","Financials","NA",0.7,1.15),
            ("MRK","Merck & Co","Equity","Healthcare","NA",0.6,0.62),
            ("KO","Coca-Cola Co","Equity","Consumer Staples","NA",0.5,0.48),
            ("ASML.AS","ASML Holding NV","Equity","Technology","EMEA",1.8,1.22),
            ("NESN.SW","Nestle SA","Equity","Consumer Staples","EMEA",1.5,0.52),
            ("NVO","Novo Nordisk A/S","Equity","Healthcare","EMEA",1.4,0.80),
            ("SAP.DE","SAP SE","Equity","Technology","EMEA",1.1,0.92),
            ("AZN.L","AstraZeneca PLC","Equity","Healthcare","EMEA",1.0,0.68),
            ("SHEL.L","Shell PLC","Equity","Energy","EMEA",0.9,0.90),
            ("ROG.SW","Roche Holding AG","Equity","Healthcare","EMEA",0.8,0.62),
            ("MC.PA","LVMH Moet Hennessy","Equity","Consumer Discretionary","EMEA",0.8,0.98),
            ("NOVN.SW","Novartis AG","Equity","Healthcare","EMEA",0.7,0.60),
            ("HSBA.L","HSBC Holdings PLC","Equity","Financials","EMEA",0.7,0.85),
            ("SIE.DE","Siemens AG","Equity","Industrials","EMEA",0.6,1.05),
            ("7203.T","Toyota Motor Corp","Equity","Consumer Discretionary","APAC",1.2,0.82),
            ("005930.KS","Samsung Electronics","Equity","Technology","APAC",1.0,1.10),
            ("BHP.AX","BHP Group Ltd","Equity","Materials","APAC",0.6,0.95),
            ("SPDW_TAIL","SPDW Diversified Tail","Equity","Consumer Staples","EMEA",53.3,0.88),
        ],
    },
    "WORLD_QUALITY": {
        "nav": 318_600_000, "benchmark": "MSCI World Index",
        "ytd_return_pct": 7.9, "sharpe": 1.38,
        "positions": [
            ("MSFT","Microsoft Corp","Equity","Technology","NA",4.8,1.10),
            ("AAPL","Apple Inc","Equity","Technology","NA",4.5,1.18),
            ("NVDA","NVIDIA Corp","Equity","Technology","NA",4.0,1.52),
            ("AMZN","Amazon.com Inc","Equity","Consumer Discretionary","NA",2.6,1.22),
            ("META","Meta Platforms","Equity","Technology","NA",2.3,1.31),
            ("GOOGL","Alphabet Inc","Equity","Technology","NA",2.1,1.12),
            ("LLY","Eli Lilly & Co","Equity","Healthcare","NA",1.2,0.75),
            ("TSLA","Tesla Inc","Equity","Consumer Discretionary","NA",1.2,1.65),
            ("JPM","JPMorgan Chase","Equity","Financials","NA",1.5,1.08),
            ("UNH","UnitedHealth Group","Equity","Healthcare","NA",1.1,0.68),
            ("VISA","Visa Inc","Equity","Financials","NA",0.9,0.95),
            ("PG","Procter & Gamble","Equity","Consumer Staples","NA",0.8,0.52),
            ("JNJ","Johnson & Johnson","Equity","Healthcare","NA",0.8,0.58),
            ("XOM","Exxon Mobil","Equity","Energy","NA",0.7,0.85),
            ("ASML.AS","ASML Holding NV","Equity","Technology","EMEA",1.9,1.22),
            ("NESN.SW","Nestle SA","Equity","Consumer Staples","EMEA",1.6,0.52),
            ("NVO","Novo Nordisk A/S","Equity","Healthcare","EMEA",1.5,0.80),
            ("SAP.DE","SAP SE","Equity","Technology","EMEA",1.2,0.92),
            ("AZN.L","AstraZeneca PLC","Equity","Healthcare","EMEA",1.1,0.68),
            ("ROG.SW","Roche Holding AG","Equity","Healthcare","EMEA",0.9,0.62),
            ("NOVN.SW","Novartis AG","Equity","Healthcare","EMEA",0.8,0.60),
            ("MC.PA","LVMH Moet Hennessy","Equity","Consumer Discretionary","EMEA",0.8,0.98),
            ("SHEL.L","Shell PLC","Equity","Energy","EMEA",0.7,0.90),
            ("7203.T","Toyota Motor Corp","Equity","Consumer Discretionary","APAC",1.0,0.82),
            ("005930.KS","Samsung Electronics","Equity","Technology","APAC",0.9,1.10),
            ("SWDA_TAIL","SWDA Diversified Tail","Equity","Technology","EMEA",59.1,0.90),
        ],
    },
    "FINANCIALS_TILT": {
        "nav": 246_800_000, "benchmark": "MSCI World / Financials OW",
        "ytd_return_pct": 11.2, "sharpe": 1.28,
        "positions": [
            ("MSFT","Microsoft Corp","Equity","Technology","NA",3.6,1.10),
            ("AAPL","Apple Inc","Equity","Technology","NA",3.4,1.18),
            ("NVDA","NVIDIA Corp","Equity","Technology","NA",3.0,1.52),
            ("AMZN","Amazon.com Inc","Equity","Consumer Discretionary","NA",2.0,1.22),
            ("META","Meta Platforms","Equity","Technology","NA",1.8,1.31),
            ("GOOGL","Alphabet Inc","Equity","Technology","NA",1.6,1.12),
            ("JPM","JPMorgan Chase","Equity","Financials","NA",6.8,1.08),
            ("BAC","Bank of America","Equity","Financials","NA",4.2,1.15),
            ("WFC","Wells Fargo & Co","Equity","Financials","NA",3.1,1.20),
            ("GS","Goldman Sachs","Equity","Financials","NA",2.8,1.35),
            ("MS","Morgan Stanley","Equity","Financials","NA",2.5,1.28),
            ("BLK","BlackRock Inc","Equity","Financials","NA",2.2,1.05),
            ("SPGI","S&P Global Inc","Equity","Financials","NA",2.0,1.12),
            ("AXP","American Express","Equity","Financials","NA",1.8,1.15),
            ("C","Citigroup Inc","Equity","Financials","NA",1.5,1.22),
            ("USB","U.S. Bancorp","Equity","Financials","NA",1.2,1.05),
            ("SCHW","Charles Schwab","Equity","Financials","NA",1.1,1.18),
            ("VISA","Visa Inc","Equity","Financials","NA",1.8,0.95),
            ("MA","Mastercard Inc","Equity","Financials","NA",1.6,0.98),
            ("ASML.AS","ASML Holding NV","Equity","Technology","EMEA",1.4,1.22),
            ("HSBA.L","HSBC Holdings PLC","Equity","Financials","EMEA",1.2,0.85),
            ("BNP.PA","BNP Paribas SA","Equity","Financials","EMEA",0.8,1.10),
            ("ING.AS","ING Groep NV","Equity","Financials","EMEA",0.7,1.05),
            ("7203.T","Toyota Motor Corp","Equity","Consumer Discretionary","APAC",0.9,0.82),
            ("VFH_TAIL","VFH/URTH Diversified Tail","Equity","Consumer Staples","NA",42.5,0.92),
        ],
    },
    "MULTI_MANAGER": {
        "nav": 1_385_000_000, "benchmark": "MSCI ACWI",
        "ytd_return_pct": 9.6, "sharpe": 1.55,
        "positions": [
            ("MSFT","Microsoft Corp","Equity","Technology","NA",3.2,1.10),
            ("AAPL","Apple Inc","Equity","Technology","NA",3.0,1.18),
            ("NVDA","NVIDIA Corp","Equity","Technology","NA",2.8,1.52),
            ("AMZN","Amazon.com Inc","Equity","Consumer Discretionary","NA",1.9,1.22),
            ("GOOGL","Alphabet Inc","Equity","Technology","NA",1.5,1.12),
            ("META","Meta Platforms","Equity","Technology","NA",1.4,1.31),
            ("JPM","JPMorgan Chase","Equity","Financials","NA",1.8,1.08),
            ("JNJ","Johnson & Johnson","Equity","Healthcare","NA",1.2,0.58),
            ("PG","Procter & Gamble","Equity","Consumer Staples","NA",1.0,0.52),
            ("XOM","Exxon Mobil","Equity","Energy","NA",0.9,0.85),
            ("KO","Coca-Cola Co","Equity","Consumer Staples","NA",0.8,0.48),
            ("MRK","Merck & Co","Equity","Healthcare","NA",0.8,0.62),
            ("ASML.AS","ASML Holding NV","Equity","Technology","EMEA",2.1,1.22),
            ("NESN.SW","Nestle SA","Equity","Consumer Staples","EMEA",1.8,0.52),
            ("NVO","Novo Nordisk A/S","Equity","Healthcare","EMEA",1.7,0.80),
            ("SAP.DE","SAP SE","Equity","Technology","EMEA",1.3,0.92),
            ("ROG.SW","Roche Holding AG","Equity","Healthcare","EMEA",1.1,0.62),
            ("AZN.L","AstraZeneca PLC","Equity","Healthcare","EMEA",1.0,0.68),
            ("MC.PA","LVMH Moet Hennessy","Equity","Consumer Discretionary","EMEA",0.9,0.98),
            ("SHEL.L","Shell PLC","Equity","Energy","EMEA",0.8,0.90),
            ("7203.T","Toyota Motor Corp","Equity","Consumer Discretionary","APAC",1.5,0.82),
            ("005930.KS","Samsung Electronics","Equity","Technology","APAC",1.3,1.10),
            ("9984.T","SoftBank Group","Equity","Technology","APAC",0.7,1.28),
            ("BHP.AX","BHP Group Ltd","Equity","Materials","APAC",0.8,0.95),
            ("VALE3.SA","Vale SA","Equity","Materials","LATAM",0.6,1.05),
            ("UST10Y","US Treasury 10Y","Fixed Income","Sovereign","NA",4.0,0.10),
            ("BUND10Y","German Bund 10Y","Fixed Income","Sovereign","EMEA",2.0,0.08),
            ("LQD","IG Corporate Bond ETF","Fixed Income","Corporate IG","NA",3.0,0.25),
            ("GC=F","Gold Futures","Commodity","Precious Metals","NA",1.5,0.12),
            ("SPX_PUT","S&P 500 Put Spread","Derivatives","Index Options","NA",0.5,-0.30),
            ("ACWI_TAIL","MSCI ACWI Diversified Tail","Equity","Technology","NA",52.5,0.95),
        ],
    },
}

# Fixed Income portfolio definitions — same predefined-weights shape as ETF_PORTFOLIOS
# Rows: (ticker, name, asset_class, sector, region, weight_pct, beta)
ETF_PORTFOLIOS["US_CORE_AGG"] = {
    "nav": 521_400_000, "benchmark": "Bloomberg US Aggregate",
    "ytd_return_pct": 2.95, "sharpe": 0.92,
    "positions": [
        ("UST2Y",     "US Treasury 2Y",                "Fixed Income", "Sovereign",    "NA",   5.5,  0.02),
        ("UST5Y",     "US Treasury 5Y",                "Fixed Income", "Sovereign",    "NA",   7.0,  0.05),
        ("UST10Y",    "US Treasury 10Y",               "Fixed Income", "Sovereign",    "NA",   8.5,  0.09),
        ("UST30Y",    "US Treasury 30Y",               "Fixed Income", "Sovereign",    "NA",   5.5,  0.15),
        ("TIPS10Y",   "US Treasury TIPS 10Y",          "Fixed Income", "Sovereign",    "NA",   4.0,  0.07),
        ("FNMA30_55", "FNMA MBS 30Y 5.5% 2054",        "Fixed Income", "Agency MBS",   "NA",   9.5,  0.12),
        ("FNMA15_45", "FNMA MBS 15Y 4.5% 2039",        "Fixed Income", "Agency MBS",   "NA",   4.5,  0.08),
        ("GNMA30_60", "GNMA MBS 30Y 6.0% 2054",        "Fixed Income", "Agency MBS",   "NA",   4.0,  0.11),
        ("FHLB5Y",    "FHLB Agency Note 5Y",           "Fixed Income", "Agency",       "NA",   3.0,  0.06),
        ("MSFT33",    "Microsoft Corp 3.90% 2033",     "Fixed Income", "Corporate IG", "NA",   3.2,  0.18),
        ("AAPL31",    "Apple Inc 3.25% 2031",          "Fixed Income", "Corporate IG", "NA",   2.6,  0.17),
        ("JPM34",     "JPMorgan Chase 4.20% 2034",     "Fixed Income", "Corporate IG", "NA",   3.0,  0.22),
        ("BAC29",     "Bank of America 3.85% 2029",    "Fixed Income", "Corporate IG", "NA",   2.8,  0.20),
        ("BRK33",     "Berkshire Hathaway 3.55% 2033", "Fixed Income", "Corporate IG", "NA",   2.4,  0.16),
        ("JNJ30",     "Johnson & Johnson 3.50% 2030",  "Fixed Income", "Corporate IG", "NA",   2.2,  0.14),
        ("VZ32",      "Verizon Comm 4.10% 2032",       "Fixed Income", "Corporate IG", "NA",   2.4,  0.21),
        ("XOM31",     "Exxon Mobil 3.60% 2031",        "Fixed Income", "Corporate IG", "NA",   2.2,  0.18),
        ("WFC30",     "Wells Fargo 3.95% 2030",        "Fixed Income", "Corporate IG", "NA",   2.3,  0.20),
        ("T32",       "AT&T Inc 4.25% 2032",           "Fixed Income", "Corporate IG", "NA",   2.2,  0.23),
        ("CMBS_A",    "CMBS A-Tranche 10Y",            "Fixed Income", "Securitized",  "NA",   4.2,  0.13),
        ("ABS_AUTO",  "Auto ABS AAA 3Y",               "Fixed Income", "Securitized",  "NA",   3.0,  0.08),
        ("UST_BILL3M","US Treasury Bill 3M (cash)",    "Fixed Income", "Cash",         "NA",   3.5,  0.01),
        ("AGG_TAIL",  "Bloomberg Agg Diversified Tail","Fixed Income", "Corporate IG", "NA",  14.5,  0.15),
    ],
}

ETF_PORTFOLIOS["GLOBAL_CREDIT_OPP"] = {
    "nav": 284_700_000, "benchmark": "Bloomberg Global HY",
    "ytd_return_pct": 5.80, "sharpe": 1.24,
    "positions": [
        ("UST5Y",        "US Treasury 5Y (hedge)",          "Fixed Income", "Sovereign",     "NA",     7.5,  0.05),
        ("T32",          "AT&T Inc 4.25% 2032",             "Fixed Income", "Corporate IG",  "NA",     3.8,  0.23),
        ("F30HY",        "Ford Motor 6.95% 2030",           "Fixed Income", "Corporate HY",  "NA",     5.2,  0.42),
        ("CHTR32HY",     "Charter Comm 6.50% 2032",         "Fixed Income", "Corporate HY",  "NA",     4.8,  0.38),
        ("OXY30HY",      "Occidental Petroleum 7.50% 2030", "Fixed Income", "Corporate HY",  "NA",     4.2,  0.45),
        ("DISH28HY",     "DISH DBS 7.75% 2028",             "Fixed Income", "Corporate HY",  "NA",     3.5,  0.52),
        ("CCL30HY",      "Carnival Corp 7.625% 2030",       "Fixed Income", "Corporate HY",  "NA",     3.8,  0.48),
        ("ALLY31HY",     "Ally Financial 6.25% 2031",       "Fixed Income", "Corporate HY",  "NA",     3.2,  0.36),
        ("NFLX30HY",     "Netflix Inc 5.875% 2030",         "Fixed Income", "Corporate HY",  "NA",     4.0,  0.34),
        ("TDG_TLB",      "TransDigm Term Loan B",           "Fixed Income", "Bank Loans",    "NA",     4.2,  0.31),
        ("COT_TLB",      "Cotiviti Term Loan B",            "Fixed Income", "Bank Loans",    "NA",     3.6,  0.33),
        ("ASUR_TLB",     "Asurion Term Loan B",             "Fixed Income", "Bank Loans",    "NA",     3.0,  0.30),
        ("BRAZIL33",     "Brazil Sovereign 4.75% 2033",     "Fixed Income", "EM Sovereign",  "LATAM",  5.5,  0.58),
        ("MEXICO34",     "Mexico Sovereign 4.40% 2034",     "Fixed Income", "EM Sovereign",  "LATAM",  4.2,  0.46),
        ("INDO33",       "Indonesia Sovereign 4.85% 2033",  "Fixed Income", "EM Sovereign",  "APAC",   3.6,  0.52),
        ("PBR32",        "Petrobras 6.50% 2032",            "Fixed Income", "EM Corporate",  "LATAM",  3.6,  0.64),
        ("PEMEX32",      "Pemex 6.875% 2032",               "Fixed Income", "EM Corporate",  "LATAM",  3.0,  0.72),
        ("CDX_HY_SHORT", "CDX.HY Protection Buyer",         "Derivatives",  "Credit",        "NA",    -2.5, -0.85),
        ("JPM_PREF",     "JPMorgan Preferred 5.875%",       "Fixed Income", "Preferred",     "NA",     3.8,  0.28),
        ("DB_AT1",       "Deutsche Bank AT1 CoCo 7.5%",     "Fixed Income", "Preferred",     "EMEA",   5.2,  0.55),
        ("UST_BILL3M",   "US Treasury Bill 3M (cash)",      "Fixed Income", "Cash",          "NA",     3.0,  0.01),
        ("HY_TAIL",      "Global HY Diversified Tail",      "Fixed Income", "Corporate HY",  "NA",    19.3,  0.40),
    ],
}

ETF_FUND_IDS = set(ETF_PORTFOLIOS.keys())

POSITIONS_TEMPLATE = [
    # Equity positions
    {"ticker": "AAPL", "asset_name": "Apple Inc", "asset_class": "Equity", "sector": "Technology", "region": "NA"},
    {"ticker": "MSFT", "asset_name": "Microsoft Corp", "asset_class": "Equity", "sector": "Technology", "region": "NA"},
    {"ticker": "NVDA", "asset_name": "NVIDIA Corp", "asset_class": "Equity", "sector": "Technology", "region": "NA"},
    {"ticker": "GOOGL", "asset_name": "Alphabet Inc", "asset_class": "Equity", "sector": "Technology", "region": "NA"},
    {"ticker": "AMZN", "asset_name": "Amazon.com Inc", "asset_class": "Equity", "sector": "Technology", "region": "NA"},
    {"ticker": "META", "asset_name": "Meta Platforms", "asset_class": "Equity", "sector": "Technology", "region": "NA"},
    {"ticker": "JPM", "asset_name": "JPMorgan Chase", "asset_class": "Equity", "sector": "Financials", "region": "NA"},
    {"ticker": "GS", "asset_name": "Goldman Sachs", "asset_class": "Equity", "sector": "Financials", "region": "NA"},
    {"ticker": "MS", "asset_name": "Morgan Stanley", "asset_class": "Equity", "sector": "Financials", "region": "NA"},
    {"ticker": "BAC", "asset_name": "Bank of America", "asset_class": "Equity", "sector": "Financials", "region": "NA"},
    {"ticker": "JNJ", "asset_name": "Johnson & Johnson", "asset_class": "Equity", "sector": "Healthcare", "region": "NA"},
    {"ticker": "UNH", "asset_name": "UnitedHealth Group", "asset_class": "Equity", "sector": "Healthcare", "region": "NA"},
    {"ticker": "PFE", "asset_name": "Pfizer Inc", "asset_class": "Equity", "sector": "Healthcare", "region": "NA"},
    {"ticker": "XOM", "asset_name": "Exxon Mobil", "asset_class": "Equity", "sector": "Energy", "region": "NA"},
    {"ticker": "CVX", "asset_name": "Chevron Corp", "asset_class": "Equity", "sector": "Energy", "region": "NA"},
    {"ticker": "PG", "asset_name": "Procter & Gamble", "asset_class": "Equity", "sector": "Consumer Staples", "region": "NA"},
    {"ticker": "KO", "asset_name": "Coca-Cola Co", "asset_class": "Equity", "sector": "Consumer Staples", "region": "NA"},
    {"ticker": "TSLA", "asset_name": "Tesla Inc", "asset_class": "Equity", "sector": "Consumer Discretionary", "region": "NA"},
    {"ticker": "HD", "asset_name": "Home Depot", "asset_class": "Equity", "sector": "Consumer Discretionary", "region": "NA"},
    {"ticker": "CAT", "asset_name": "Caterpillar Inc", "asset_class": "Equity", "sector": "Industrials", "region": "NA"},
    {"ticker": "NESN.SW", "asset_name": "Nestle SA", "asset_class": "Equity", "sector": "Consumer Staples", "region": "EMEA"},
    {"ticker": "ASML.AS", "asset_name": "ASML Holding", "asset_class": "Equity", "sector": "Technology", "region": "EMEA"},
    {"ticker": "SAP.DE", "asset_name": "SAP SE", "asset_class": "Equity", "sector": "Technology", "region": "EMEA"},
    {"ticker": "SHEL.L", "asset_name": "Shell PLC", "asset_class": "Equity", "sector": "Energy", "region": "EMEA"},
    {"ticker": "AZN.L", "asset_name": "AstraZeneca", "asset_class": "Equity", "sector": "Healthcare", "region": "EMEA"},
    {"ticker": "7203.T", "asset_name": "Toyota Motor", "asset_class": "Equity", "sector": "Consumer Discretionary", "region": "APAC"},
    {"ticker": "9984.T", "asset_name": "SoftBank Group", "asset_class": "Equity", "sector": "Technology", "region": "APAC"},
    {"ticker": "005930.KS", "asset_name": "Samsung Electronics", "asset_class": "Equity", "sector": "Technology", "region": "APAC"},
    {"ticker": "BABA", "asset_name": "Alibaba Group", "asset_class": "Equity", "sector": "Technology", "region": "APAC"},
    {"ticker": "VALE3.SA", "asset_name": "Vale SA", "asset_class": "Equity", "sector": "Materials", "region": "LATAM"},
    # Fixed Income
    {"ticker": "UST10Y", "asset_name": "US Treasury 10Y", "asset_class": "Fixed Income", "sector": "Sovereign", "region": "NA"},
    {"ticker": "UST2Y", "asset_name": "US Treasury 2Y", "asset_class": "Fixed Income", "sector": "Sovereign", "region": "NA"},
    {"ticker": "UST30Y", "asset_name": "US Treasury 30Y", "asset_class": "Fixed Income", "sector": "Sovereign", "region": "NA"},
    {"ticker": "BUND10Y", "asset_name": "German Bund 10Y", "asset_class": "Fixed Income", "sector": "Sovereign", "region": "EMEA"},
    {"ticker": "JGB10Y", "asset_name": "Japan Govt Bond 10Y", "asset_class": "Fixed Income", "sector": "Sovereign", "region": "APAC"},
    {"ticker": "LQD", "asset_name": "IG Corporate Bond ETF", "asset_class": "Fixed Income", "sector": "Corporate IG", "region": "NA"},
    {"ticker": "HYG", "asset_name": "HY Corporate Bond ETF", "asset_class": "Fixed Income", "sector": "Corporate HY", "region": "NA"},
    {"ticker": "EMB", "asset_name": "EM Bond ETF", "asset_class": "Fixed Income", "sector": "Sovereign", "region": "LATAM"},
    # FX
    {"ticker": "EURUSD", "asset_name": "EUR/USD", "asset_class": "FX", "sector": "G10", "region": "EMEA"},
    {"ticker": "GBPUSD", "asset_name": "GBP/USD", "asset_class": "FX", "sector": "G10", "region": "EMEA"},
    {"ticker": "USDJPY", "asset_name": "USD/JPY", "asset_class": "FX", "sector": "G10", "region": "APAC"},
    {"ticker": "USDCNY", "asset_name": "USD/CNY", "asset_class": "FX", "sector": "EM", "region": "APAC"},
    {"ticker": "USDBRL", "asset_name": "USD/BRL", "asset_class": "FX", "sector": "EM", "region": "LATAM"},
    # Commodity
    {"ticker": "GC=F", "asset_name": "Gold Futures", "asset_class": "Commodity", "sector": "Precious Metals", "region": "NA"},
    {"ticker": "CL=F", "asset_name": "Crude Oil WTI", "asset_class": "Commodity", "sector": "Energy", "region": "NA"},
    {"ticker": "SI=F", "asset_name": "Silver Futures", "asset_class": "Commodity", "sector": "Precious Metals", "region": "NA"},
    {"ticker": "NG=F", "asset_name": "Natural Gas", "asset_class": "Commodity", "sector": "Energy", "region": "NA"},
    {"ticker": "HG=F", "asset_name": "Copper Futures", "asset_class": "Commodity", "sector": "Industrial Metals", "region": "NA"},
    # Derivatives
    {"ticker": "SPX_PUT", "asset_name": "S&P 500 Put Option", "asset_class": "Derivatives", "sector": "Index Options", "region": "NA"},
    {"ticker": "VIX_CALL", "asset_name": "VIX Call Option", "asset_class": "Derivatives", "sector": "Volatility", "region": "NA"},
    {"ticker": "IRS_5Y", "asset_name": "Interest Rate Swap 5Y", "asset_class": "Derivatives", "sector": "Rates", "region": "NA"},
    {"ticker": "CDS_IG", "asset_name": "CDX IG Index", "asset_class": "Derivatives", "sector": "Credit", "region": "NA"},
]


def _rand_price(asset_class):
    if asset_class == "Equity":
        return random.uniform(30, 500)
    elif asset_class == "Fixed Income":
        return random.uniform(90, 110)
    elif asset_class == "FX":
        return random.uniform(0.6, 160)
    elif asset_class == "Commodity":
        return random.uniform(2, 2500)
    elif asset_class == "Derivatives":
        return random.uniform(1, 50)
    return 100


def generate_positions():
    """Generate positions across all funds (legacy active + ETF-based)."""
    positions = []
    for fund in FUNDS:
        if fund["fund_id"] in ETF_FUND_IDS:
            # ETF-based portfolio: use predefined weights
            etf = ETF_PORTFOLIOS[fund["fund_id"]]
            nav = etf["nav"]
            for (ticker, name, ac, sector, region, wt_pct, beta) in etf["positions"]:
                mv          = nav * wt_pct / 100.0
                daily_pnl   = mv * random.gauss(0, 0.008)
                unrealized  = mv * random.uniform(-0.08, 0.12)
                var_contrib = abs(mv * random.uniform(0.008, 0.025))
                positions.append({
                    "fund_id": fund["fund_id"],
                    "ticker": ticker,
                    "asset_name": name,
                    "asset_class": ac,
                    "sector": sector,
                    "region": region,
                    "quantity": round(mv / max(_rand_price(ac), 1), 2),
                    "avg_cost": round(_rand_price(ac), 4),
                    "latest_price": round(_rand_price(ac), 4),
                    "market_value": round(mv, 2),
                    "weight_pct": round(wt_pct, 2),
                    "daily_pnl": round(daily_pnl, 2),
                    "unrealized_pnl": round(unrealized, 2),
                    "var_contribution": round(var_contrib, 2),
                    "beta": round(beta, 3),
                })
            continue

        # Legacy active fund — random sampling
        n = random.randint(60, 70)
        selected = random.sample(POSITIONS_TEMPLATE, min(n, len(POSITIONS_TEMPLATE)))
        fund_total = 0
        fund_positions = []

        for tmpl in selected:
            price = _rand_price(tmpl["asset_class"])
            qty = random.randint(100, 50000) if tmpl["asset_class"] in ("Equity",) else random.randint(10, 5000)
            avg_cost = price * random.uniform(0.85, 1.15)
            mv = qty * price
            daily_ret = random.gauss(0, 0.015)
            daily_pnl = mv * daily_ret
            unrealized = (price - avg_cost) * qty
            var_contrib = abs(mv * random.uniform(0.01, 0.05))
            beta = random.uniform(0.3, 1.8) if tmpl["asset_class"] == "Equity" else random.uniform(-0.5, 0.5)

            fund_total += mv
            fund_positions.append({
                "fund_id": fund["fund_id"],
                "ticker": tmpl["ticker"],
                "asset_name": tmpl["asset_name"],
                "asset_class": tmpl["asset_class"],
                "sector": tmpl["sector"],
                "region": tmpl["region"],
                "quantity": round(qty, 2),
                "avg_cost": round(avg_cost, 4),
                "latest_price": round(price, 4),
                "market_value": round(mv, 2),
                "weight_pct": 0,
                "daily_pnl": round(daily_pnl, 2),
                "unrealized_pnl": round(unrealized, 2),
                "var_contribution": round(var_contrib, 2),
                "beta": round(beta, 3),
            })

        for p in fund_positions:
            p["weight_pct"] = round(p["market_value"] / fund_total * 100, 2) if fund_total else 0

        positions.extend(fund_positions)
    return positions


def generate_fund_summaries(positions):
    """Generate fund summary rows from positions."""
    summaries = []
    for fund in FUNDS:
        fps = [p for p in positions if p["fund_id"] == fund["fund_id"]]

        if fund["fund_id"] in ETF_FUND_IDS:
            etf = ETF_PORTFOLIOS[fund["fund_id"]]
            total_nav = etf["nav"]
            daily_pnl = total_nav * random.gauss(0, 0.006)
            summaries.append({
                "fund_id": fund["fund_id"],
                "fund_name": fund["fund_name"],
                "total_nav": round(total_nav, 2),
                "daily_pnl": round(daily_pnl, 2),
                "daily_pnl_pct": round(daily_pnl / total_nav * 100, 4),
                "mtd_pnl": round(daily_pnl * random.uniform(2, 5), 2),
                "ytd_pnl": round(total_nav * etf["ytd_return_pct"] / 100, 2),
                "var_95_1d": round(total_nav * random.uniform(0.006, 0.010), 2),
                "var_99_1d": round(total_nav * random.uniform(0.010, 0.016), 2),
                "sharpe_ratio": round(etf["sharpe"], 2),
                "max_drawdown": round(random.uniform(-0.08, -0.02), 4),
                "gross_exposure": round(total_nav, 2),
                "net_exposure": round(total_nav, 2),
                "long_short_ratio": 1.0,
                "benchmark": etf["benchmark"],
            })
            continue

        total_nav = sum(p["market_value"] for p in fps)
        daily_pnl = sum(p["daily_pnl"] for p in fps)
        long_exp = sum(p["market_value"] for p in fps if p["market_value"] > 0)
        short_exp = abs(sum(p["market_value"] for p in fps if p["market_value"] < 0))

        summaries.append({
            "fund_id": fund["fund_id"],
            "fund_name": fund["fund_name"],
            "total_nav": round(total_nav, 2),
            "daily_pnl": round(daily_pnl, 2),
            "daily_pnl_pct": round(daily_pnl / total_nav * 100, 4) if total_nav else 0,
            "mtd_pnl": round(daily_pnl * random.uniform(3, 8), 2),
            "ytd_pnl": round(total_nav * random.uniform(-0.05, 0.12), 2),
            "var_95_1d": round(total_nav * random.uniform(0.008, 0.015), 2),
            "var_99_1d": round(total_nav * random.uniform(0.015, 0.025), 2),
            "sharpe_ratio": round(random.uniform(0.5, 2.5), 2),
            "max_drawdown": round(random.uniform(-0.15, -0.03), 4),
            "gross_exposure": round(long_exp + short_exp, 2),
            "net_exposure": round(long_exp - short_exp, 2),
            "long_short_ratio": round(long_exp / short_exp, 2) if short_exp > 0 else round(long_exp / 1, 2),
            "benchmark": "MSCI ACWI",
        })
    return summaries


def generate_risk_limits():
    """Generate 15 risk limits (5 per fund)."""
    limits = []
    limit_defs = [
        ("VaR", "Portfolio VaR 99% 1-Day", 0.025),
        ("Concentration", "Single Name Concentration", 0.10),
        ("Sector", "Sector Exposure Limit", 0.30),
        ("Leverage", "Gross Leverage Limit", 2.0),
        ("Duration", "Portfolio Duration Limit", 8.0),
    ]
    for fund in FUNDS:
        for lt, ln, lv in limit_defs:
            util = random.uniform(0.4, 1.15)
            current = lv * util
            status = "Normal" if util < 0.8 else ("Warning" if util < 1.0 else "Breach")
            limits.append({
                "fund_id": fund["fund_id"],
                "limit_type": lt,
                "limit_name": ln,
                "limit_value": round(lv, 4),
                "current_value": round(current, 4),
                "utilization_pct": round(util, 4),
                "status": status,
            })
    return limits


def generate_breaches(limits):
    """Generate 10-15 breach events from limits that are Warning or Breach."""
    breaches = []
    now = datetime.now(timezone.utc)
    explanations = {
        "VaR": "Portfolio VaR exceeded limit driven by elevated volatility in {sector} positions. Key contributor: {ticker} representing {pct}% of total VaR.",
        "Concentration": "Single-name exposure in {ticker} exceeded {limit}% threshold at {current}% of NAV. Driven by recent price appreciation.",
        "Sector": "{sector} sector allocation at {current}% exceeds {limit}% limit. Top holdings: {ticker} contributing {pct}% of sector weight.",
        "Leverage": "Gross leverage ratio at {current}x exceeds {limit}x limit. Increased derivative notional in {sector} driving leverage higher.",
        "Duration": "Portfolio duration at {current}Y exceeds {limit}Y limit. Long-dated {sector} bonds extending duration beyond tolerance.",
    }
    tickers = ["NVDA", "AAPL", "TSLA", "GS", "JPM", "XOM", "UST30Y", "HYG"]
    sectors = ["Technology", "Financials", "Energy", "Healthcare"]

    for limit in limits:
        if limit["status"] in ("Warning", "Breach"):
            n_events = random.randint(1, 3)
            for i in range(n_events):
                severity = "Critical" if limit["status"] == "Breach" else "Warning"
                ts = now - timedelta(hours=random.randint(1, 72))
                ack = random.random() < 0.3
                ticker = random.choice(tickers)
                sector = random.choice(sectors)

                explanation = explanations.get(limit["limit_type"], "Limit breach detected.").format(
                    sector=sector, ticker=ticker,
                    pct=round(random.uniform(5, 25), 1),
                    limit=round(limit["limit_value"] * 100, 1),
                    current=round(limit["current_value"] * 100, 1) if limit["limit_value"] < 1 else round(limit["current_value"], 2),
                )

                breaches.append({
                    "fund_id": limit["fund_id"],
                    "limit_type": limit["limit_type"],
                    "limit_name": limit["limit_name"],
                    "breach_value": limit["current_value"],
                    "limit_value": limit["limit_value"],
                    "excess_amount": round(limit["current_value"] - limit["limit_value"], 4),
                    "severity": severity,
                    "explanation": explanation,
                    "acknowledged": ack,
                    "acknowledged_by": "Risk Manager" if ack else None,
                    "acknowledged_at": (ts + timedelta(minutes=random.randint(10, 120))) if ack else None,
                    "breach_ts": ts,
                })
    return breaches


def generate_var_history():
    """Generate 252 days of VaR history per fund."""
    history = []
    today = date.today()
    for fund in FUNDS:
        base_nav = random.uniform(800_000_000, 2_000_000_000)
        base_var95 = base_nav * random.uniform(0.008, 0.012)
        base_var99 = base_var95 * 1.6

        for day_offset in range(252):
            d = today - timedelta(days=252 - day_offset)
            # Random walk for portfolio value
            base_nav *= (1 + random.gauss(0.0003, 0.008))
            # VaR fluctuates with volatility regime
            vol_regime = 1 + 0.3 * math.sin(day_offset / 30)  # cycles
            var95 = base_var95 * vol_regime * random.uniform(0.9, 1.1)
            var99 = var95 * random.uniform(1.4, 1.7)
            cvar95 = var95 * random.uniform(1.2, 1.5)

            history.append({
                "fund_id": fund["fund_id"],
                "calc_date": d,
                "var_95_1d": round(var95, 2),
                "var_99_1d": round(var99, 2),
                "cvar_95": round(cvar95, 2),
                "portfolio_value": round(base_nav, 2),
            })
    return history


def generate_news_sentiment():
    """Generate 100 news items with sentiment."""
    now = datetime.now(timezone.utc)
    headlines = [
        ("Fed Signals Pause in Rate Hikes, Markets Rally", "Reuters", "Bullish", 0.7, "Market", ["SPX_PUT", "UST10Y"], ["Rates", "Macro"]),
        ("NVIDIA Beats Earnings Expectations, AI Demand Surges", "Bloomberg", "Bullish", 0.85, "Earnings", ["NVDA"], ["Technology"]),
        ("China GDP Growth Slows to 4.2%, Below Forecasts", "CNBC", "Bearish", -0.6, "Geopolitical", ["BABA", "USDCNY"], ["Technology", "FX"]),
        ("Oil Prices Spike on OPEC+ Production Cuts", "WSJ", "Bearish", -0.4, "Market", ["CL=F", "XOM", "CVX"], ["Energy"]),
        ("European Banks Face New Regulatory Capital Requirements", "FT", "Bearish", -0.5, "Regulatory", ["GS", "MS", "JPM"], ["Financials"]),
        ("Gold Hits New All-Time High Amid Geopolitical Tensions", "Reuters", "Bullish", 0.55, "Market", ["GC=F", "SI=F"], ["Precious Metals"]),
        ("US Job Market Remains Strong, Unemployment at 3.6%", "Bloomberg", "Bullish", 0.45, "Market", ["SPX_PUT"], ["Macro"]),
        ("Tesla Recalls 2M Vehicles Over Autopilot Concerns", "CNBC", "Bearish", -0.7, "Earnings", ["TSLA"], ["Consumer Discretionary"]),
        ("JPMorgan Upgrades Healthcare Sector to Overweight", "Bloomberg", "Bullish", 0.5, "Market", ["JNJ", "UNH", "PFE"], ["Healthcare"]),
        ("Emerging Market Currencies Plunge on Dollar Strength", "FT", "Bearish", -0.65, "Market", ["USDBRL", "USDCNY", "EMB"], ["FX", "EM"]),
        ("Apple Announces New AI-Powered Product Line", "WSJ", "Bullish", 0.6, "Earnings", ["AAPL"], ["Technology"]),
        ("Credit Spreads Widen as Default Risk Increases", "Bloomberg", "Bearish", -0.55, "Market", ["HYG", "CDS_IG"], ["Credit"]),
        ("Global Supply Chain Disruptions Ease, Shipping Costs Drop", "Reuters", "Bullish", 0.4, "Market", ["CAT", "HD"], ["Industrials"]),
        ("Bank of Japan Signals End to Negative Interest Rate Policy", "Bloomberg", "Neutral", 0.1, "Regulatory", ["USDJPY", "JGB10Y"], ["Rates"]),
        ("Microsoft Azure Revenue Grows 29% Year-Over-Year", "CNBC", "Bullish", 0.75, "Earnings", ["MSFT"], ["Technology"]),
        ("German Industrial Output Falls for Third Consecutive Month", "FT", "Bearish", -0.45, "Market", ["SAP.DE", "BUND10Y"], ["Industrials"]),
        ("Copper Prices Surge on Electric Vehicle Demand Outlook", "Reuters", "Bullish", 0.5, "Market", ["HG=F", "VALE3.SA"], ["Industrial Metals"]),
        ("Meta Faces $1.3B EU Privacy Fine", "Bloomberg", "Bearish", -0.5, "Regulatory", ["META"], ["Technology"]),
        ("Natural Gas Prices Collapse 15% on Mild Winter Forecast", "WSJ", "Bearish", -0.6, "Market", ["NG=F"], ["Energy"]),
        ("Samsung Reports Record Chip Revenue on AI Server Demand", "Reuters", "Bullish", 0.65, "Earnings", ["005930.KS"], ["Technology"]),
    ]

    items = []
    for i in range(100):
        tmpl = headlines[i % len(headlines)]
        # Add slight variation
        hours_ago = random.randint(1, 168)  # up to 7 days ago
        score = tmpl[3] + random.uniform(-0.15, 0.15)
        score = max(-1.0, min(1.0, score))
        label = "Bullish" if score > 0.15 else ("Bearish" if score < -0.15 else "Neutral")

        items.append({
            "headline": tmpl[0] if i < 20 else f"{tmpl[0]} (Update {i // 20})",
            "source": tmpl[1],
            "published_at": now - timedelta(hours=hours_ago),
            "sentiment_score": round(score, 3),
            "sentiment_label": label,
            "magnitude": round(abs(score), 3),
            "affected_tickers": tmpl[5],
            "affected_sectors": tmpl[6],
            "summary": f"Analysis suggests {label.lower()} impact on related instruments.",
            "category": tmpl[4],
        })
    return items


def generate_all():
    """Generate all mock datasets."""
    positions = generate_positions()
    return {
        "positions": positions,
        "fund_summaries": generate_fund_summaries(positions),
        "risk_limits": generate_risk_limits(),
        "breaches": generate_breaches(generate_risk_limits()),
        "var_history": generate_var_history(),
        "news_sentiment": generate_news_sentiment(),
    }
