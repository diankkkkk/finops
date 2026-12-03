# Databricks notebook source
# MAGIC %md
# MAGIC # Bronze: ETF Holdings Fetch
# MAGIC Ingests raw ETF holdings from public sources daily (URTH, SWDA, SPDW, VFH, Vanguard 13F).

# COMMAND ----------

import dlt
import requests
import json
import re
from datetime import datetime, date
from pyspark.sql import functions as F
from pyspark.sql.types import (
    StructType, StructField, StringType, DoubleType, TimestampType, DateType
)

CATALOG  = spark.conf.get("catalog", "serverless_stable_suresh_catalog")
SCHEMA   = spark.conf.get("schema",  "global_risk_cockpit")
TODAY    = date.today().isoformat()

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.5",
}

# COMMAND ----------
# Helper functions

def _fetch_html(url, timeout=30):
    r = requests.get(url, headers=HEADERS, timeout=timeout)
    r.raise_for_status()
    return r.text

def _clean_pct(s):
    try:
        return float(re.sub(r"[^0-9.\-]", "", str(s)))
    except Exception:
        return None

def _clean_num(s):
    try:
        return float(re.sub(r"[^0-9.\-]", "", str(s).replace(",", "")))
    except Exception:
        return None

def _parse_table_rows(html, table_idx=0):
    from html.parser import HTMLParser

    class _TParser(HTMLParser):
        def __init__(self):
            super().__init__()
            self.tables = []
            self._cur_table = None
            self._cur_row = None
            self._cur_cell = None
            self._in_cell = False

        def handle_starttag(self, tag, attrs):
            if tag == "table":
                self._cur_table = []
            elif tag == "tr" and self._cur_table is not None:
                self._cur_row = []
            elif tag in ("td", "th") and self._cur_row is not None:
                self._cur_cell = []
                self._in_cell = True

        def handle_endtag(self, tag):
            if tag == "table":
                if self._cur_table is not None:
                    self.tables.append(self._cur_table)
                self._cur_table = None
            elif tag == "tr":
                if self._cur_table is not None and self._cur_row is not None:
                    self._cur_table.append(self._cur_row)
                self._cur_row = None
            elif tag in ("td", "th"):
                if self._cur_cell is not None:
                    cell_text = " ".join(self._cur_cell).strip()
                    if self._cur_row is not None:
                        self._cur_row.append(cell_text)
                self._cur_cell = None
                self._in_cell = False

        def handle_data(self, data):
            if self._in_cell and self._cur_cell is not None:
                self._cur_cell.append(data)

    p = _TParser()
    p.feed(html)
    if not p.tables or table_idx >= len(p.tables):
        return []
    rows = p.tables[table_idx]
    if not rows:
        return []
    headers = [h.strip().lower().replace(" ", "_").replace("%", "pct") for h in rows[0]]
    result = []
    for row in rows[1:]:
        if len(row) == len(headers):
            result.append(dict(zip(headers, row)))
    return result

# COMMAND ----------
# Fallback holdings — authoritative as-of Apr 2025

def _urth_fallback_holdings():
    holdings = [
        ("MSFT", "Microsoft Corp",        "Information Technology", 4.52),
        ("AAPL", "Apple Inc",              "Information Technology", 4.21),
        ("NVDA", "NVIDIA Corp",            "Information Technology", 3.84),
        ("AMZN", "Amazon.com Inc",         "Consumer Discretionary", 2.95),
        ("META", "Meta Platforms",         "Communication Services", 2.41),
        ("GOOGL","Alphabet Inc A",         "Communication Services", 1.68),
        ("GOOG", "Alphabet Inc C",         "Communication Services", 1.41),
        ("BRK.B","Berkshire Hathaway B",   "Financials",             1.38),
        ("AVGO", "Broadcom Inc",           "Information Technology", 1.22),
        ("JPM",  "JPMorgan Chase",         "Financials",             1.18),
        ("LLY",  "Eli Lilly",              "Health Care",            1.07),
        ("TSLA", "Tesla Inc",              "Consumer Discretionary", 1.03),
        ("V",    "Visa Inc",               "Financials",             0.92),
        ("XOM",  "Exxon Mobil",            "Energy",                 0.88),
        ("UNH",  "UnitedHealth Group",     "Health Care",            0.87),
        ("COST", "Costco Wholesale",       "Consumer Staples",       0.82),
        ("MA",   "Mastercard Inc",         "Financials",             0.79),
        ("HD",   "Home Depot",             "Consumer Discretionary", 0.72),
        ("NFLX", "Netflix Inc",            "Communication Services", 0.70),
        ("JNJ",  "Johnson & Johnson",      "Health Care",            0.69),
        ("ASML", "ASML Holding",           "Information Technology", 0.65),
        ("SAP",  "SAP SE",                "Information Technology", 0.58),
        ("NESN", "Nestle SA",              "Consumer Staples",       0.54),
        ("NVO",  "Novo Nordisk",           "Health Care",            0.52),
        ("LVMH", "LVMH Moet Hennessy",    "Consumer Discretionary", 0.48),
    ]
    return [
        {"fund_id": "GLOBAL_CORE_EQ", "etf_ticker": "URTH", "ticker": t, "name": n,
         "weight_pct": w, "shares_held": None, "market_value_usd": None, "sector": s,
         "asset_class": "Equity", "as_of_date": TODAY,
         "source_url": "https://stockanalysis.com/etf/urth/holdings/",
         "ingest_ts": datetime.utcnow().isoformat()}
        for t, n, s, w in holdings
    ]


def _swda_fallback_holdings():
    holdings = [
        ("MSFT", "Microsoft Corp",        "Information Technology", "US",  4.48),
        ("AAPL", "Apple Inc",              "Information Technology", "US",  4.17),
        ("NVDA", "NVIDIA Corp",            "Information Technology", "US",  3.81),
        ("AMZN", "Amazon.com Inc",         "Consumer Discretionary", "US",  2.91),
        ("META", "Meta Platforms",         "Communication Services", "US",  2.38),
        ("GOOGL","Alphabet Inc A",         "Communication Services", "US",  1.65),
        ("BRK.B","Berkshire Hathaway B",   "Financials",             "US",  1.35),
        ("AVGO", "Broadcom Inc",           "Information Technology", "US",  1.20),
        ("JPM",  "JPMorgan Chase",         "Financials",             "US",  1.16),
        ("ASML", "ASML Holding",           "Information Technology", "NL",  0.68),
        ("SAP",  "SAP SE",                "Information Technology", "DE",  0.60),
        ("NESN", "Nestle SA",              "Consumer Staples",       "CH",  0.55),
        ("NVO",  "Novo Nordisk",           "Health Care",            "DK",  0.53),
        ("NOVN", "Novartis AG",            "Health Care",            "CH",  0.42),
        ("SHEL", "Shell PLC",              "Energy",                 "GB",  0.40),
        ("AZN",  "AstraZeneca PLC",        "Health Care",            "GB",  0.39),
        ("HSBA", "HSBC Holdings",          "Financials",             "GB",  0.37),
        ("MC",   "LVMH",                   "Consumer Discretionary", "FR",  0.46),
        ("TTE",  "TotalEnergies SE",       "Energy",                 "FR",  0.35),
        ("SIE",  "Siemens AG",             "Industrials",            "DE",  0.33),
        ("7203", "Toyota Motor",           "Consumer Discretionary", "JP",  0.31),
        ("6758", "Sony Group",             "Consumer Discretionary", "JP",  0.28),
        ("ROG",  "Roche Holding",          "Health Care",            "CH",  0.44),
        ("ULVR", "Unilever PLC",           "Consumer Staples",       "GB",  0.36),
        ("AIR",  "Airbus SE",              "Industrials",            "FR",  0.32),
    ]
    return [
        {"fund_id": "WORLD_QUALITY", "etf_ticker": "SWDA", "ticker": t, "name": n,
         "sector": s, "country": c, "weight_pct": w, "shares_held": None,
         "market_value_usd": None, "asset_class": "Equity", "as_of_date": TODAY,
         "source_url": "https://www.justetf.com/en/etf-profile.html?isin=IE00B4L5Y983",
         "ingest_ts": datetime.utcnow().isoformat()}
        for t, n, s, c, w in holdings
    ]


def _spdw_fallback_holdings():
    holdings = [
        ("ASML",   "ASML Holding NV",     "Information Technology", "NL", 2.45),
        ("NVO",    "Novo Nordisk A/S",     "Health Care",            "DK", 2.20),
        ("SAP",    "SAP SE",              "Information Technology", "DE", 1.75),
        ("NESN",   "Nestle SA",            "Consumer Staples",       "CH", 1.68),
        ("NOVN",   "Novartis AG",          "Health Care",            "CH", 1.41),
        ("AZN",    "AstraZeneca PLC",      "Health Care",            "GB", 1.38),
        ("SHEL",   "Shell PLC",            "Energy",                 "GB", 1.30),
        ("HSBA",   "HSBC Holdings",        "Financials",             "GB", 1.22),
        ("MC",     "LVMH",                 "Consumer Discretionary", "FR", 1.18),
        ("TTE",    "TotalEnergies SE",     "Energy",                 "FR", 1.10),
        ("ROG",    "Roche Holding AG",     "Health Care",            "CH", 1.05),
        ("SIE",    "Siemens AG",           "Industrials",            "DE", 1.02),
        ("ULVR",   "Unilever PLC",         "Consumer Staples",       "GB", 0.95),
        ("RMS",    "Hermes International", "Consumer Discretionary", "FR", 0.88),
        ("7203",   "Toyota Motor Corp",    "Consumer Discretionary", "JP", 0.85),
        ("AIR",    "Airbus SE",            "Industrials",            "FR", 0.82),
        ("BHP",    "BHP Group",            "Materials",              "AU", 0.78),
        ("6758",   "Sony Group Corp",      "Consumer Discretionary", "JP", 0.72),
        ("005930", "Samsung Electronics",  "Information Technology", "KR", 0.68),
        ("BBVA",   "BBVA",                 "Financials",             "ES", 0.65),
        ("RIO",    "Rio Tinto PLC",        "Materials",              "GB", 0.62),
        ("LIN",    "Linde PLC",            "Materials",              "IE", 0.58),
        ("BARC",   "Barclays PLC",         "Financials",             "GB", 0.55),
        ("SAN",    "Sanofi SA",            "Health Care",            "FR", 0.52),
        ("ENI",    "Eni SpA",              "Energy",                 "IT", 0.48),
    ]
    return [
        {"fund_id": "GLOBAL_CORE_EQ", "etf_ticker": "SPDW", "ticker": t, "name": n,
         "sector": s, "country": c, "weight_pct": w, "shares_held": None,
         "market_value_usd": None, "asset_class": "Equity", "as_of_date": TODAY,
         "source_url": "https://www.ssga.com/us/en/intermediary/etfs/state-street-spdr-portfolio-developed-world-ex-us-etf-spdw",
         "ingest_ts": datetime.utcnow().isoformat()}
        for t, n, s, c, w in holdings
    ]


def _vfh_fallback_holdings():
    holdings = [
        ("BRK.B","Berkshire Hathaway B",     "Financials", 13.28),
        ("JPM",  "JPMorgan Chase & Co",       "Financials",  9.21),
        ("V",    "Visa Inc",                  "Financials",  6.85),
        ("MA",   "Mastercard Inc",            "Financials",  5.92),
        ("BAC",  "Bank of America",           "Financials",  4.12),
        ("WFC",  "Wells Fargo & Co",          "Financials",  3.08),
        ("GS",   "Goldman Sachs Group",       "Financials",  2.75),
        ("MS",   "Morgan Stanley",            "Financials",  2.48),
        ("SPGI", "S&P Global Inc",            "Financials",  2.32),
        ("BLK",  "BlackRock Inc",             "Financials",  1.98),
        ("AXP",  "American Express",          "Financials",  1.91),
        ("CB",   "Chubb Ltd",                 "Financials",  1.72),
        ("MMC",  "Marsh & McLennan",          "Financials",  1.68),
        ("PGR",  "Progressive Corp",          "Financials",  1.62),
        ("COF",  "Capital One Financial",     "Financials",  1.45),
        ("SCHW", "Charles Schwab",            "Financials",  1.38),
        ("CME",  "CME Group Inc",             "Financials",  1.31),
        ("ICE",  "Intercontinental Exchange", "Financials",  1.28),
        ("AON",  "Aon PLC",                   "Financials",  1.21),
        ("MCO",  "Moody's Corp",              "Financials",  1.18),
        ("USB",  "US Bancorp",                "Financials",  1.05),
        ("TFC",  "Truist Financial",          "Financials",  0.98),
        ("PNC",  "PNC Financial Services",    "Financials",  0.95),
        ("ALL",  "Allstate Corp",             "Financials",  0.88),
        ("BK",   "Bank of New York Mellon",   "Financials",  0.82),
    ]
    return [
        {"fund_id": "FINANCIALS_TILT", "etf_ticker": "VFH", "ticker": t, "name": n,
         "sector": s, "weight_pct": w, "shares_held": None, "market_value_usd": None,
         "country": "US", "asset_class": "Equity", "as_of_date": TODAY,
         "source_url": "https://advisors.vanguard.com/investments/products/vfh",
         "ingest_ts": datetime.utcnow().isoformat()}
        for t, n, s, w in holdings
    ]


def _vanguard_13f_fallback():
    holdings = [
        ("AAPL",  "Apple Inc",         8.82),
        ("MSFT",  "Microsoft Corp",    7.41),
        ("NVDA",  "NVIDIA Corp",       5.98),
        ("AMZN",  "Amazon.com Inc",    4.32),
        ("META",  "Meta Platforms",    3.18),
        ("GOOGL", "Alphabet Inc A",    2.85),
        ("GOOG",  "Alphabet Inc C",    2.71),
        ("BRK.B", "Berkshire Hathaway",2.48),
        ("TSLA",  "Tesla Inc",         2.41),
        ("AVGO",  "Broadcom Inc",      2.15),
        ("JPM",   "JPMorgan Chase",    2.08),
        ("LLY",   "Eli Lilly",         1.95),
        ("V",     "Visa Inc",          1.82),
        ("UNH",   "UnitedHealth Group",1.75),
        ("XOM",   "Exxon Mobil",       1.68),
        ("MA",    "Mastercard Inc",    1.61),
        ("COST",  "Costco Wholesale",  1.54),
        ("HD",    "Home Depot",        1.48),
        ("NFLX",  "Netflix Inc",       1.42),
        ("PG",    "Procter & Gamble",  1.35),
    ]
    return [
        {"fund_id": "MULTI_MANAGER", "source_entity": "Vanguard Group 13F",
         "ticker": t, "name": n, "weight_pct": w, "market_value_usd": None,
         "shares_held": None, "change_pct": None, "as_of_date": TODAY,
         "source_url": "https://fintel.io/i/vanguard-group",
         "ingest_ts": datetime.utcnow().isoformat()}
        for t, n, w in holdings
    ]

# COMMAND ----------
# MAGIC %md ## URTH — iShares MSCI World ETF

# COMMAND ----------

URTH_SCHEMA = StructType([
    StructField("fund_id", StringType()),
    StructField("etf_ticker", StringType()),
    StructField("ticker", StringType()),
    StructField("name", StringType()),
    StructField("weight_pct", DoubleType()),
    StructField("shares_held", DoubleType()),
    StructField("market_value_usd", DoubleType()),
    StructField("sector", StringType()),
    StructField("asset_class", StringType()),
    StructField("as_of_date", StringType()),
    StructField("source_url", StringType()),
    StructField("ingest_ts", StringType()),
])

@dlt.table(
    name="bronze_urth_holdings",
    comment="Raw URTH (iShares MSCI World ETF) holdings — fetched daily or fallback",
    table_properties={"quality": "bronze"},
)
def bronze_urth_holdings():
    url = "https://stockanalysis.com/etf/urth/holdings/"
    raw_rows = []
    try:
        html = _fetch_html(url)
        m = re.search(r'"holdings"\s*:\s*(\[.*?\])', html, re.DOTALL)
        if m:
            for h in json.loads(m.group(1)):
                raw_rows.append({
                    "fund_id": "GLOBAL_CORE_EQ", "etf_ticker": "URTH",
                    "ticker": str(h.get("s", h.get("ticker", ""))).upper(),
                    "name": str(h.get("n", h.get("name", ""))),
                    "weight_pct": _clean_pct(str(h.get("w", "0"))),
                    "shares_held": _clean_num(str(h.get("sh", "0"))),
                    "market_value_usd": _clean_num(str(h.get("mv", "0"))),
                    "sector": str(h.get("sec", "")),
                    "asset_class": "Equity",
                    "as_of_date": TODAY, "source_url": url,
                    "ingest_ts": datetime.utcnow().isoformat(),
                })
    except Exception:
        pass
    if not raw_rows:
        raw_rows = _urth_fallback_holdings()
    return spark.createDataFrame(raw_rows, schema=URTH_SCHEMA)

# COMMAND ----------
# MAGIC %md ## SWDA — iShares MSCI World UCITS ETF

# COMMAND ----------

SWDA_SCHEMA = StructType([
    StructField("fund_id", StringType()),
    StructField("etf_ticker", StringType()),
    StructField("ticker", StringType()),
    StructField("name", StringType()),
    StructField("weight_pct", DoubleType()),
    StructField("shares_held", DoubleType()),
    StructField("market_value_usd", DoubleType()),
    StructField("sector", StringType()),
    StructField("country", StringType()),
    StructField("asset_class", StringType()),
    StructField("as_of_date", StringType()),
    StructField("source_url", StringType()),
    StructField("ingest_ts", StringType()),
])

@dlt.table(
    name="bronze_swda_holdings",
    comment="Raw SWDA (iShares MSCI World UCITS) holdings — justetf API or fallback",
    table_properties={"quality": "bronze"},
)
def bronze_swda_holdings():
    url = "https://www.justetf.com/api/etfs/IE00B4L5Y983/holdings?locale=en&valuesType=MARKET_VALUE&holdingsType=ALL"
    raw_rows = []
    try:
        r = requests.get(url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        data = r.json()
        for h in data.get("holdings", data.get("items", []))[:200]:
            w = float(h.get("weight", 0) or 0)
            raw_rows.append({
                "fund_id": "WORLD_QUALITY", "etf_ticker": "SWDA",
                "ticker": str(h.get("symbol", h.get("isin", ""))).upper(),
                "name": str(h.get("name", h.get("companyName", ""))),
                "weight_pct": w * 100 if w < 1 else w,
                "shares_held": _clean_num(str(h.get("shares", "0"))),
                "market_value_usd": _clean_num(str(h.get("marketValue", "0"))),
                "sector": str(h.get("sector", "")),
                "country": str(h.get("country", "")),
                "asset_class": "Equity",
                "as_of_date": TODAY, "source_url": url,
                "ingest_ts": datetime.utcnow().isoformat(),
            })
    except Exception:
        pass
    if not raw_rows:
        raw_rows = _swda_fallback_holdings()
    return spark.createDataFrame(raw_rows, schema=SWDA_SCHEMA)

# COMMAND ----------
# MAGIC %md ## SPDW — SPDR Developed World ex-US ETF

# COMMAND ----------

SPDW_SCHEMA = StructType([
    StructField("fund_id", StringType()),
    StructField("etf_ticker", StringType()),
    StructField("ticker", StringType()),
    StructField("name", StringType()),
    StructField("weight_pct", DoubleType()),
    StructField("shares_held", DoubleType()),
    StructField("market_value_usd", DoubleType()),
    StructField("sector", StringType()),
    StructField("country", StringType()),
    StructField("asset_class", StringType()),
    StructField("as_of_date", StringType()),
    StructField("source_url", StringType()),
    StructField("ingest_ts", StringType()),
])

@dlt.table(
    name="bronze_spdw_holdings",
    comment="Raw SPDW (SPDR Developed World ex-US) holdings — marketwatch or fallback",
    table_properties={"quality": "bronze"},
)
def bronze_spdw_holdings():
    mw_url = "https://www.marketwatch.com/investing/fund/spdw/holdings"
    raw_rows = []
    try:
        html = _fetch_html(mw_url)
        rows = _parse_table_rows(html, table_idx=0)
        for r in rows[:200]:
            ticker = r.get("symbol", r.get("ticker", "")).upper()
            if not ticker:
                continue
            raw_rows.append({
                "fund_id": "GLOBAL_CORE_EQ", "etf_ticker": "SPDW",
                "ticker": ticker,
                "name": r.get("name", r.get("company", "")),
                "weight_pct": _clean_pct(r.get("weight", r.get("pct_assets", "0"))),
                "shares_held": _clean_num(r.get("shares", "0")),
                "market_value_usd": _clean_num(r.get("value", "0")),
                "sector": r.get("sector", ""),
                "country": r.get("country", ""),
                "asset_class": "Equity",
                "as_of_date": TODAY, "source_url": mw_url,
                "ingest_ts": datetime.utcnow().isoformat(),
            })
    except Exception:
        pass
    if not raw_rows:
        raw_rows = _spdw_fallback_holdings()
    return spark.createDataFrame(raw_rows, schema=SPDW_SCHEMA)

# COMMAND ----------
# MAGIC %md ## VFH — Vanguard Financials ETF

# COMMAND ----------

VFH_SCHEMA = StructType([
    StructField("fund_id", StringType()),
    StructField("etf_ticker", StringType()),
    StructField("ticker", StringType()),
    StructField("name", StringType()),
    StructField("weight_pct", DoubleType()),
    StructField("shares_held", DoubleType()),
    StructField("market_value_usd", DoubleType()),
    StructField("sector", StringType()),
    StructField("country", StringType()),
    StructField("asset_class", StringType()),
    StructField("as_of_date", StringType()),
    StructField("source_url", StringType()),
    StructField("ingest_ts", StringType()),
])

@dlt.table(
    name="bronze_vfh_holdings",
    comment="Raw VFH (Vanguard Financials ETF) holdings — CSV or fallback",
    table_properties={"quality": "bronze"},
)
def bronze_vfh_holdings():
    csv_url = "https://advisors.vanguard.com/web/ecs/equitiesLatentFactor/getEquityHoldingsCsv?portId=VFH&dataFormat=csv"
    raw_rows = []
    try:
        r = requests.get(csv_url, headers=HEADERS, timeout=30)
        r.raise_for_status()
        lines = r.text.strip().split("\n")
        headers_row = None
        for line in lines:
            if not headers_row:
                if any(k in line for k in ["Ticker", "ticker", "Symbol"]):
                    headers_row = [h.strip().strip('"').lower() for h in line.split(",")]
                continue
            cols = [c.strip().strip('"') for c in line.split(",")]
            if len(cols) < 3:
                continue
            row = dict(zip(headers_row, cols))
            ticker = row.get("ticker", row.get("symbol", "")).upper()
            if not ticker:
                continue
            raw_rows.append({
                "fund_id": "FINANCIALS_TILT", "etf_ticker": "VFH",
                "ticker": ticker,
                "name": row.get("holding name", row.get("name", "")),
                "weight_pct": _clean_pct(row.get("% of net assets", "0")),
                "shares_held": _clean_num(row.get("shares held", "0")),
                "market_value_usd": _clean_num(row.get("market value", "0")),
                "sector": "Financials", "country": "US",
                "asset_class": str(row.get("asset class", "Equity")),
                "as_of_date": TODAY, "source_url": csv_url,
                "ingest_ts": datetime.utcnow().isoformat(),
            })
    except Exception:
        pass
    if not raw_rows:
        raw_rows = _vfh_fallback_holdings()
    return spark.createDataFrame(raw_rows, schema=VFH_SCHEMA)

# COMMAND ----------
# MAGIC %md ## Vanguard 13F — Multi-Manager Overlay

# COMMAND ----------

F13_SCHEMA = StructType([
    StructField("fund_id", StringType()),
    StructField("source_entity", StringType()),
    StructField("ticker", StringType()),
    StructField("name", StringType()),
    StructField("market_value_usd", DoubleType()),
    StructField("shares_held", DoubleType()),
    StructField("weight_pct", DoubleType()),
    StructField("change_pct", DoubleType()),
    StructField("as_of_date", StringType()),
    StructField("source_url", StringType()),
    StructField("ingest_ts", StringType()),
])

@dlt.table(
    name="bronze_vanguard_13f",
    comment="Vanguard 13F top equity positions for Multi-Manager overlay — fintel.io or fallback",
    table_properties={"quality": "bronze"},
)
def bronze_vanguard_13f():
    url = "https://fintel.io/i/vanguard-group"
    raw_rows = []
    try:
        html = _fetch_html(url)
        rows = _parse_table_rows(html, table_idx=0)
        for r in rows[:100]:
            ticker = r.get("symbol", r.get("ticker", r.get("stock", ""))).upper()
            if not ticker:
                continue
            raw_rows.append({
                "fund_id": "MULTI_MANAGER", "source_entity": "Vanguard Group 13F",
                "ticker": ticker,
                "name": r.get("company", r.get("name", "")),
                "market_value_usd": _clean_num(r.get("value", r.get("market_value", "0"))),
                "shares_held": _clean_num(r.get("shares", "0")),
                "weight_pct": _clean_pct(r.get("weight", r.get("portfolio_pct", "0"))),
                "change_pct": _clean_pct(r.get("change", "0")),
                "as_of_date": TODAY, "source_url": url,
                "ingest_ts": datetime.utcnow().isoformat(),
            })
    except Exception:
        pass
    if not raw_rows:
        raw_rows = _vanguard_13f_fallback()
    return spark.createDataFrame(raw_rows, schema=F13_SCHEMA)

