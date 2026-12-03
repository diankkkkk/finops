"""
Market context data from Databricks Marketplace.
Queries the Federal Reserve H.15 Selected Interest Rates dataset
(Treasury yield curve) installed from Databricks Marketplace.

Catalog: fs_frb_h15_interest_rates
Schema:  fs_federalreserveboard
Table:   frb_h15

Columns:
  time_period     DATE     - observation date
  riflgfcm01_n_b  FLOAT   - 1-month Treasury constant maturity rate
  riflgfcm03_n_b  FLOAT   - 3-month
  riflgfcm06_n_b  FLOAT   - 6-month
  riflgfcy01_n_b  FLOAT   - 1-year
  riflgfcy02_n_b  FLOAT   - 2-year
  riflgfcy03_n_b  FLOAT   - 3-year
  riflgfcy05_n_b  FLOAT   - 5-year
  riflgfcy07_n_b  FLOAT   - 7-year
  riflgfcy10_n_b  FLOAT   - 10-year
  riflgfcy20_n_b  FLOAT   - 20-year
  riflgfcy30_n_b  FLOAT   - 30-year
"""
from __future__ import annotations

import logging
import os
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

TABLE = "fs_frb_h15_interest_rates.fs_federalreserveboard.frb_h15"

# Column -> human-readable maturity label
RATE_COLUMNS = [
    ("riflgfcm01_n_b", "1M"),
    ("riflgfcm03_n_b", "3M"),
    ("riflgfcm06_n_b", "6M"),
    ("riflgfcy01_n_b", "1Y"),
    ("riflgfcy02_n_b", "2Y"),
    ("riflgfcy03_n_b", "3Y"),
    ("riflgfcy05_n_b", "5Y"),
    ("riflgfcy07_n_b", "7Y"),
    ("riflgfcy10_n_b", "10Y"),
    ("riflgfcy20_n_b", "20Y"),
    ("riflgfcy30_n_b", "30Y"),
]

# Key maturities for the summary cards
KEY_MATURITIES = ["1M", "2Y", "10Y", "30Y"]


def _classify_curve(rates: Dict[str, Optional[float]]) -> str:
    """Classify yield curve shape based on 2Y vs 10Y spread."""
    r2y = rates.get("2Y")
    r10y = rates.get("10Y")
    if r2y is None or r10y is None:
        return "N/A"
    spread = r10y - r2y
    if spread > 0.25:
        return "Normal"
    if spread < -0.10:
        return "Inverted"
    return "Flat"


def _exec_sql(warehouse_id: str, sql: str, access_token: Optional[str] = None) -> List[List]:
    """Execute SQL via Databricks Statement API and return rows."""
    try:
        from databricks.sdk import WorkspaceClient
        from databricks.sdk.core import Config
    except ImportError:
        log.warning("databricks-sdk not available for market data")
        return []

    try:
        if access_token and access_token.strip():
            host = os.getenv("DATABRICKS_HOST") or getattr(Config(), "host", None)
            cfg = Config(host=host, token=access_token.strip())
            w = WorkspaceClient(config=cfg)
        else:
            w = WorkspaceClient(config=Config())

        response = w.statement_execution.execute_statement(
            warehouse_id=warehouse_id,
            statement=sql,
            wait_timeout="30s",
        )
        if response.status and response.status.state and response.status.state.value == "SUCCEEDED":
            result = response.result
            if result and result.data_array:
                return result.data_array
        else:
            err = response.status.error if response.status else None
            log.warning("Market data query failed: %s", err)
    except Exception as e:
        log.warning("Market data query error: %s", e)
    return []


def get_market_context(
    warehouse_id: str,
    access_token: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Fetch market context data from the Marketplace H.15 dataset.
    Returns yield curve, key rates, rate changes, and curve shape.
    """
    col_names = ", ".join(c for c, _ in RATE_COLUMNS)

    # Latest available date with data
    sql_latest = f"""
    SELECT time_period, {col_names}
    FROM {TABLE}
    WHERE riflgfcy10_n_b IS NOT NULL
    ORDER BY time_period DESC
    LIMIT 1
    """

    # Previous day for change calculation
    sql_prev = f"""
    SELECT time_period, {col_names}
    FROM {TABLE}
    WHERE riflgfcy10_n_b IS NOT NULL
    ORDER BY time_period DESC
    LIMIT 1 OFFSET 1
    """

    # 30-day history for trend (key rates only)
    sql_trend = f"""
    SELECT time_period, riflgfcm01_n_b, riflgfcy02_n_b, riflgfcy10_n_b, riflgfcy30_n_b
    FROM {TABLE}
    WHERE riflgfcy10_n_b IS NOT NULL
    ORDER BY time_period DESC
    LIMIT 30
    """

    latest_rows = _exec_sql(warehouse_id, sql_latest, access_token)
    prev_rows = _exec_sql(warehouse_id, sql_prev, access_token)
    trend_rows = _exec_sql(warehouse_id, sql_trend, access_token)

    if not latest_rows:
        return _mock_market_context()

    # Parse latest rates
    latest = latest_rows[0]
    as_of_date = str(latest[0])
    current_rates: Dict[str, Optional[float]] = {}
    for i, (_, label) in enumerate(RATE_COLUMNS):
        val = latest[i + 1]
        current_rates[label] = float(val) if val is not None else None

    # Parse previous day rates for changes
    prev_rates: Dict[str, Optional[float]] = {}
    if prev_rows:
        prev = prev_rows[0]
        for i, (_, label) in enumerate(RATE_COLUMNS):
            val = prev[i + 1]
            prev_rates[label] = float(val) if val is not None else None

    # Build yield curve (for chart)
    yield_curve = []
    for _, label in RATE_COLUMNS:
        rate = current_rates.get(label)
        if rate is not None:
            yield_curve.append({"maturity": label, "yield": rate})

    # Key rates with changes
    key_rates = []
    for mat in KEY_MATURITIES:
        cur = current_rates.get(mat)
        prv = prev_rates.get(mat)
        change = round(cur - prv, 2) if cur is not None and prv is not None else None
        change_bps = round(change * 100) if change is not None else None
        key_rates.append({
            "maturity": mat,
            "rate": cur,
            "change": change,
            "change_bps": change_bps,
        })

    # 2Y-10Y spread
    spread_2_10 = None
    if current_rates.get("10Y") is not None and current_rates.get("2Y") is not None:
        spread_2_10 = round(current_rates["10Y"] - current_rates["2Y"], 2)

    # Curve shape
    curve_shape = _classify_curve(current_rates)

    # 30-day trend for key rates
    rate_trends = []
    for row in reversed(trend_rows):  # oldest first
        entry = {"date": str(row[0])}
        for idx, mat in enumerate(["1M", "2Y", "10Y", "30Y"]):
            val = row[idx + 1]
            entry[mat] = float(val) if val is not None else None
        rate_trends.append(entry)

    return {
        "source": "Databricks Marketplace - Federal Reserve H.15",
        "as_of_date": as_of_date,
        "yield_curve": yield_curve,
        "key_rates": key_rates,
        "spread_2y_10y": spread_2_10,
        "curve_shape": curve_shape,
        "rate_trends": rate_trends,
    }


def _mock_market_context() -> Dict[str, Any]:
    """Return mock market context data for local development."""
    return {
        "source": "Databricks Marketplace - Federal Reserve H.15 (Mock)",
        "as_of_date": "2024-05-31",
        "yield_curve": [
            {"maturity": "1M", "yield": 5.48},
            {"maturity": "3M", "yield": 5.46},
            {"maturity": "6M", "yield": 5.42},
            {"maturity": "1Y", "yield": 5.18},
            {"maturity": "2Y", "yield": 4.89},
            {"maturity": "3Y", "yield": 4.69},
            {"maturity": "5Y", "yield": 4.52},
            {"maturity": "7Y", "yield": 4.52},
            {"maturity": "10Y", "yield": 4.51},
            {"maturity": "20Y", "yield": 4.73},
            {"maturity": "30Y", "yield": 4.65},
        ],
        "key_rates": [
            {"maturity": "1M", "rate": 5.48, "change": 0.0, "change_bps": 0},
            {"maturity": "2Y", "rate": 4.89, "change": -0.03, "change_bps": -3},
            {"maturity": "10Y", "rate": 4.51, "change": -0.04, "change_bps": -4},
            {"maturity": "30Y", "rate": 4.65, "change": -0.04, "change_bps": -4},
        ],
        "spread_2y_10y": -0.38,
        "curve_shape": "Inverted",
        "rate_trends": [
            {"date": "2024-05-01", "1M": 5.52, "2Y": 4.97, "10Y": 4.68, "30Y": 4.78},
            {"date": "2024-05-03", "1M": 5.53, "2Y": 4.88, "10Y": 4.58, "30Y": 4.69},
            {"date": "2024-05-07", "1M": 5.52, "2Y": 4.83, "10Y": 4.49, "30Y": 4.61},
            {"date": "2024-05-09", "1M": 5.52, "2Y": 4.85, "10Y": 4.49, "30Y": 4.61},
            {"date": "2024-05-13", "1M": 5.51, "2Y": 4.83, "10Y": 4.50, "30Y": 4.63},
            {"date": "2024-05-15", "1M": 5.50, "2Y": 4.75, "10Y": 4.37, "30Y": 4.52},
            {"date": "2024-05-17", "1M": 5.50, "2Y": 4.83, "10Y": 4.42, "30Y": 4.56},
            {"date": "2024-05-20", "1M": 5.50, "2Y": 4.82, "10Y": 4.44, "30Y": 4.58},
            {"date": "2024-05-22", "1M": 5.49, "2Y": 4.86, "10Y": 4.43, "30Y": 4.55},
            {"date": "2024-05-24", "1M": 5.56, "2Y": 4.93, "10Y": 4.46, "30Y": 4.57},
            {"date": "2024-05-28", "1M": 5.50, "2Y": 4.94, "10Y": 4.54, "30Y": 4.66},
            {"date": "2024-05-30", "1M": 5.48, "2Y": 4.92, "10Y": 4.55, "30Y": 4.69},
            {"date": "2024-05-31", "1M": 5.48, "2Y": 4.89, "10Y": 4.51, "30Y": 4.65},
        ],
    }
