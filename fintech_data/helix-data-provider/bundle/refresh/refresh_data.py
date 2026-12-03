# /// script
# requires-python = ">=3.10"
# dependencies = [
#   "databricks-sdk==0.146.0",
#   "yfinance==0.2.66",
#   "pandas==2.2.3",
#   "pyarrow==21.0.0",
#   "lxml==6.0.2",
#   "requests==2.32.5",
# ]
# ///
"""
Bring Helix's data up to yesterday before a demo.

Real market tables are topped up with REAL data for the missing days:
  equity_prices_daily, bond_etf_prices_daily, corporate_actions  <- Yahoo Finance
  fred_series                                                    <- FRED (fredgraph CSV, no key)
  bank_financials_quarterly                                      <- Yahoo quarterly statements
  earnings_calendar (the 40 curated names)                       <- Yahoo earnings dates
  equity_universe_enriched (the 40 curated names)                <- recomputed from the new prices

Synthetic tables (news, audit events, research publish dates, persona lists) are moved
forward in whole weeks so they end near yesterday. Their content is fictional anyway.

Runs on a laptop (Databricks serverless can't reach Yahoo/FRED): fetch -> parquet ->
UC volume -> one atomic MERGE per table on the SQL warehouse. Safe to re-run: real tables
only fetch what's missing, and the shift amount is derived from the data itself
(bundle/seed/data/snapshot_dates.json), so a second run the same day changes nothing.

Yahoo rewrites history (dividends rescale adj_close, splits rescale everything), so each
run rescales older rows per ticker to Yahoo's current basis in the same MERGE that adds
the new rows. If Yahoo or FRED is unreachable, those tables are left as they are (never
date-shifted: real data stays real) and the run says so.

Usage:
    uv run bundle/refresh/refresh_data.py --profile <cli-profile> --warehouse <id> \
        [--catalog fintech_data] [--schema helix_data_provider] [--dry-run]
"""

from __future__ import annotations

import argparse
import datetime as dt
import io
import json
import math
import os
import re
import sys
import time
import uuid
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import requests
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.sql import Disposition, Format, StatementState

SNAPSHOT_DATES = Path(__file__).resolve().parents[1] / "seed" / "data" / "snapshot_dates.json"
OVERLAP_DAYS = 10        # re-pull this many calendar days before the current end (catches Yahoo revisions)
FRED_LOOKBACK_DAYS = 450  # FRED revises monthly/quarterly series; re-pull ~15 months
SPLIT_TOLERANCE = 0.01   # close ratio beyond this at the seam = a split happened
YF_CHUNK = 100

# yfinance logs every missing ticker at ERROR; the script reports those itself, once, as warnings.
import logging
logging.getLogger("yfinance").setLevel(logging.CRITICAL)

WARNINGS: list[str] = []
SUMMARY: list[tuple[str, str]] = []


def warn(msg: str) -> None:
    WARNINGS.append(msg)
    print(f"  ! {msg}")


# ── SQL + volume helpers ─────────────────────────────────────────────────────

class Sql:
    def __init__(self, w: WorkspaceClient, warehouse: str, dry_run: bool):
        self.w, self.warehouse, self.dry_run = w, warehouse, dry_run

    def query(self, stmt: str) -> list[list]:
        r = self.w.statement_execution.execute_statement(
            warehouse_id=self.warehouse, statement=stmt, wait_timeout="50s",
            disposition=Disposition.INLINE, format=Format.JSON_ARRAY,
        )
        while r.status and r.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(1)
            r = self.w.statement_execution.get_statement(r.statement_id)
        if not r.status or r.status.state != StatementState.SUCCEEDED:
            err = r.status.error.message if r.status and r.status.error else "unknown"
            raise RuntimeError(f"SQL failed: {err}\n  stmt: {stmt[:300]}")
        rows = list(r.result.data_array or []) if r.result else []
        chunk = r.result.next_chunk_index if r.result else None
        while chunk is not None:
            c = self.w.statement_execution.get_statement_result_chunk_n(r.statement_id, chunk)
            rows.extend(c.data_array or [])
            chunk = c.next_chunk_index
        return rows

    def write(self, stmt: str) -> dict:
        """Run a data-changing statement; returns MERGE/UPDATE counts. No-op in dry run."""
        if self.dry_run:
            return {}
        r = self.w.statement_execution.execute_statement(
            warehouse_id=self.warehouse, statement=stmt, wait_timeout="50s",
        )
        while r.status and r.status.state in (StatementState.PENDING, StatementState.RUNNING):
            time.sleep(1)
            r = self.w.statement_execution.get_statement(r.statement_id)
        if not r.status or r.status.state != StatementState.SUCCEEDED:
            err = r.status.error.message if r.status and r.status.error else "unknown"
            raise RuntimeError(f"SQL failed: {err}\n  stmt: {stmt[:300]}")
        cols = [c.name for c in (r.manifest.schema.columns or [])] if r.manifest and r.manifest.schema else []
        vals = (r.result.data_array or [[]])[0] if r.result and r.result.data_array else []
        return {k: int(v) for k, v in zip(cols, vals) if v is not None and str(v).lstrip("-").isdigit()}


DRY_RUN = False


def upload_parquet(w: WorkspaceClient, vol_dir: str, name: str, df: pd.DataFrame) -> str:
    path = f"{vol_dir}/{name}.parquet"
    if DRY_RUN:  # nothing is merged in a dry run, so don't stage files either
        return path
    buf = io.BytesIO()
    df.to_parquet(buf, index=False)
    buf.seek(0)
    w.files.upload(path, buf, overwrite=True)
    return path


def src(path: str) -> str:
    return f"(SELECT * FROM read_files('{path}', format => 'parquet'))"


def counts(r: dict) -> str:
    if not r:
        return "dry run"
    if set(r) == {"num_affected_rows"}:  # plain UPDATE reports only this
        return f"updated={r['num_affected_rows']}"
    return ", ".join(f"{k.replace('num_', '').replace('_rows', '')}={v}" for k, v in r.items()
                     if k != "num_affected_rows")


# ── Yahoo prices (equities + bond ETFs) ──────────────────────────────────────

def yf_download(tickers: list[str], start: dt.date, end: dt.date) -> pd.DataFrame:
    """Long frame: date, ticker, open, high, low, close, adj_close, volume, dividends, stock_splits.
    `end` is exclusive, so passing today keeps only completed sessions."""
    import yfinance as yf
    frames = []
    for i in range(0, len(tickers), YF_CHUNK):
        chunk = tickers[i:i + YF_CHUNK]
        raw = yf.download(chunk, start=start.isoformat(), end=end.isoformat(), auto_adjust=False,
                          actions=True, group_by="ticker", threads=True, progress=False)
        if raw is None or raw.empty:
            continue
        for t in chunk:
            if t not in raw.columns.get_level_values(0):
                continue
            d = raw[t].dropna(subset=["Close"]).reset_index()
            if d.empty:
                continue
            d = d.rename(columns={"Date": "date", "Open": "open", "High": "high", "Low": "low",
                                  "Close": "close", "Adj Close": "adj_close", "Volume": "volume",
                                  "Dividends": "dividends", "Stock Splits": "stock_splits"})
            d["ticker"] = t
            frames.append(d)
    if not frames:
        return pd.DataFrame()
    out = pd.concat(frames, ignore_index=True)
    out["date"] = pd.to_datetime(out["date"]).dt.date
    out = out[out["date"] < end]
    for c in ("dividends", "stock_splits"):
        if c not in out:
            out[c] = 0.0
    return out


def seam_factors(sql: Sql, table: str, y: pd.DataFrame, cutoff: dt.date) -> tuple[pd.DataFrame, list[str]]:
    """Per ticker: Yahoo-today / stored ratio at the latest overlapping date. close_ratio != 1 means a
    split (rescale OHLC + volume); adj_ratio != 1 means dividends since (rescale adj_close)."""
    db = pd.DataFrame(sql.query(
        f"SELECT ticker, CAST(date AS STRING), close, adj_close FROM {table} WHERE date >= '{cutoff}'"),
        columns=["ticker", "date", "db_close", "db_adj"])
    db["date"] = pd.to_datetime(db["date"]).dt.date
    db[["db_close", "db_adj"]] = db[["db_close", "db_adj"]].astype(float)
    j = db.merge(y[["ticker", "date", "close", "adj_close"]], on=["ticker", "date"])
    j = j.sort_values("date").groupby("ticker").tail(1)
    j["close_ratio"] = j["close"] / j["db_close"]
    j["adj_ratio"] = j["adj_close"] / j["db_adj"]
    j.loc[(j["close_ratio"] - 1).abs() <= SPLIT_TOLERANCE, "close_ratio"] = 1.0
    j.loc[(j["adj_ratio"] - 1).abs() <= 1e-9, "adj_ratio"] = 1.0
    unmatched = sorted(set(y["ticker"]) - set(j["ticker"]))
    return j[["ticker", "close_ratio", "adj_ratio"]], unmatched


def split_tickers(tickers, since: dt.date) -> set[str]:
    """Which of these tickers Yahoo records a split (incl. spin-off adjustments) for after `since`.
    Asked per ticker from the full split history, so it doesn't depend on the fetch window."""
    import yfinance as yf
    out = set()
    for t in tickers:
        try:
            sp = yf.Ticker(t).splits
            if sp is not None and len(sp) and (pd.to_datetime(sp.index).tz_localize(None).date > since).any():
                out.add(t)
        except Exception as e:  # noqa: BLE001 - treat as no split; prices still rescale
            warn(f"{t}: could not read split history ({e}); volume left unscaled")
    return out


def topup_prices(sql: Sql, w, vol: str, fq: str, name: str, as_of: dt.date,
                 actions_fq: str | None) -> pd.DataFrame | None:
    print(f"\n[{name}] Yahoo top-up")
    tickers = [r[0] for r in sql.query(f"SELECT DISTINCT ticker FROM {fq} ORDER BY 1")]
    end_before = dt.date.fromisoformat(sql.query(f"SELECT CAST(MAX(date) AS STRING) FROM {fq}")[0][0])
    cutoff = end_before - dt.timedelta(days=OVERLAP_DAYS)
    print(f"  {len(tickers)} tickers, stored through {end_before}, fetching {cutoff} -> {as_of - dt.timedelta(days=1)}")
    y = yf_download(tickers, cutoff, as_of)
    if y.empty:
        warn(f"{name}: Yahoo returned nothing (unreachable or rate-limited). Left unchanged at {end_before}.")
        SUMMARY.append((name, f"NOT refreshed, still ends {end_before}"))
        return None
    missing = sorted(set(tickers) - set(y["ticker"]))
    if missing:
        warn(f"{name}: Yahoo had no data for {len(missing)} ticker(s), kept as-is: {', '.join(missing[:15])}"
             + (" ..." if len(missing) > 15 else ""))
    factors, unmatched = seam_factors(sql, fq, y, cutoff)
    if unmatched:
        warn(f"{name}: no overlapping day to align {len(unmatched)} ticker(s), skipped: {', '.join(unmatched[:15])}")
        y = y[~y["ticker"].isin(unmatched)]
    # A close-ratio jump is either a real split (Yahoo also reports a split event in the window:
    # volume and per-share dividends rescale too) or a spin-off/special adjustment (prices only).
    split_events = split_tickers(factors.loc[factors["close_ratio"] != 1.0, "ticker"], cutoff)
    factors["vol_ratio"] = [r.close_ratio if r.ticker in split_events else 1.0 for r in factors.itertuples()]
    jumps = factors[factors["close_ratio"] != 1.0]
    splits = jumps[jumps["ticker"].isin(split_events)]
    if not jumps.empty:
        print("  history rescaled to Yahoo's current basis: " + ", ".join(
            f"{r.ticker} x{1 / r.close_ratio:.4g} ({'split' if r.ticker in split_events else 'spin-off/adjustment'})"
            for r in jumps.itertuples()))
    changed = factors[(factors["close_ratio"] != 1.0) | (factors["adj_ratio"] != 1.0)]

    rows = y[["date", "ticker", "open", "high", "low", "close", "adj_close", "volume"]].copy()
    rows["volume"] = rows["volume"].fillna(0).round().astype("int64")
    rows["kind"] = "row"
    fac = changed.assign(kind="factor", cutoff=cutoff)
    stage = pd.concat([rows, fac], ignore_index=True)
    # Same date on every row (only factor rows read it) so the column is always a parquet DATE,
    # even when nothing needs rescaling.
    stage["cutoff"] = cutoff
    for c in ("close_ratio", "adj_ratio", "vol_ratio"):
        stage[c] = stage[c].astype("float64")
    path = upload_parquet(w, vol, f"{name}_{uuid.uuid4().hex[:8]}", stage)

    # One atomic MERGE: rescale rows older than the overlap (factor rows) AND upsert the fetched
    # rows. A crash can't leave history half-rescaled, and a re-run computes ratios of exactly 1.
    diff = " OR ".join(f"abs(t.{c} - s.{c}) > 1e-6" for c in ("open", "high", "low", "close", "adj_close"))
    r = sql.write(f"""
        MERGE INTO {fq} t USING {src(path)} s
        ON t.ticker = s.ticker AND ((s.kind = 'row' AND t.date = s.date)
                                 OR (s.kind = 'factor' AND t.date < s.cutoff))
        WHEN MATCHED AND s.kind = 'factor' THEN UPDATE SET
            open = t.open * s.close_ratio, high = t.high * s.close_ratio, low = t.low * s.close_ratio,
            close = t.close * s.close_ratio, adj_close = t.adj_close * s.adj_ratio,
            volume = CAST(ROUND(t.volume / s.vol_ratio) AS BIGINT)
        WHEN MATCHED AND s.kind = 'row' AND ({diff} OR t.volume <> s.volume) THEN UPDATE SET
            open = s.open, high = s.high, low = s.low, close = s.close,
            adj_close = s.adj_close, volume = s.volume
        WHEN NOT MATCHED AND s.kind = 'row' THEN INSERT (date, ticker, open, high, low, close, adj_close, volume)
            VALUES (s.date, s.ticker, s.open, s.high, s.low, s.close, s.adj_close, s.volume)""")
    end_after = rows["date"].max()
    print(f"  merged: {counts(r)}  (tickers rescaled for dividends/splits: {len(changed)})")
    SUMMARY.append((name, f"{end_before} -> {end_after}  [{counts(r)}]"))

    if actions_fq:
        topup_actions(sql, w, vol, actions_fq, y, cutoff, splits)
    return y


def topup_actions(sql: Sql, w, vol: str, fq: str, y: pd.DataFrame, cutoff: dt.date, splits: pd.DataFrame):
    print("\n[corporate_actions] dividends + splits from the same Yahoo pull")
    known = {r[0] for r in sql.query(f"SELECT DISTINCT ticker FROM {fq}")}
    a = y[(y["dividends"].fillna(0) > 0) | (y["stock_splits"].fillna(0) > 0)]
    a = a[a["ticker"].isin(known)][["date", "ticker", "dividends", "stock_splits"]].copy()
    a[["dividends", "stock_splits"]] = a[["dividends", "stock_splits"]].fillna(0.0).astype("float64")
    a["kind"] = "row"
    # Yahoo's dividend history is split-adjusted, so older dividends scale with the split too.
    fac = splits[splits["ticker"].isin(known)][["ticker", "close_ratio"]].assign(kind="factor", cutoff=cutoff)
    stage = pd.concat([a, fac], ignore_index=True)
    stage["cutoff"] = cutoff
    stage["close_ratio"] = stage.get("close_ratio", pd.Series(dtype="float64")).astype("float64")
    path = upload_parquet(w, vol, f"corporate_actions_{uuid.uuid4().hex[:8]}", stage)
    r = sql.write(f"""
        MERGE INTO {fq} t USING {src(path)} s
        ON t.ticker = s.ticker AND ((s.kind = 'row' AND t.date = s.date)
                                 OR (s.kind = 'factor' AND t.date < s.cutoff))
        WHEN MATCHED AND s.kind = 'factor' THEN UPDATE SET dividends = t.dividends * s.close_ratio
        WHEN MATCHED AND s.kind = 'row' AND (NOT (t.dividends <=> s.dividends)
                                          OR NOT (t.stock_splits <=> s.stock_splits)) THEN UPDATE SET
            dividends = s.dividends, stock_splits = s.stock_splits
        WHEN NOT MATCHED AND s.kind = 'row' THEN INSERT (date, ticker, dividends, stock_splits)
            VALUES (s.date, s.ticker, s.dividends, s.stock_splits)""")
    print(f"  merged: {counts(r)}  ({len(a)} action rows fetched)")
    SUMMARY.append(("corporate_actions", f"through {a['date'].max() if len(a) else 'n/a'}  [{counts(r)}]"))


# ── FRED ─────────────────────────────────────────────────────────────────────

FRED_URL = "https://fred.stlouisfed.org/graph/fredgraph.csv"


def _fred_get(params: dict) -> bytes:
    """fredgraph drops bursts of connections, so retry with real backoff."""
    last = None
    for wait in (0, 5, 15, 30):
        time.sleep(wait)
        try:
            # Keep requests' default User-Agent: fredgraph stalls custom and browser-like ones.
            r = requests.get(FRED_URL, params=params, timeout=30)
            r.raise_for_status()
            return r.content
        except Exception as e:  # noqa: BLE001 - retry any transport failure
            last = e
    raise RuntimeError(f"FRED unreachable: {last}")


def _fred_frames(content: bytes) -> list[pd.DataFrame]:
    """One CSV for a single series; a zip of per-frequency CSVs for several."""
    if content[:2] == b"PK":
        import zipfile
        z = zipfile.ZipFile(io.BytesIO(content))
        return [pd.read_csv(z.open(n)) for n in z.namelist() if n.endswith(".csv")]
    return [pd.read_csv(io.BytesIO(content))]


FRED_BATCH = 10  # fredgraph silently returns only the first 12 series of a multi-id request


def fred_fetch(series_ids: list[str], start: dt.date) -> pd.DataFrame:
    """Long frame (series_id, date, value). Batched multi-series requests; per-series fallback."""
    frames = []
    for i in range(0, len(series_ids), FRED_BATCH):
        batch = series_ids[i:i + FRED_BATCH]
        try:
            frames += _fred_frames(_fred_get({"id": ",".join(batch), "cosd": start.isoformat()}))
        except RuntimeError as e:
            print(f"  ! batch request failed ({e}); fetching these one by one")
            for sid in batch:
                try:
                    frames += _fred_frames(_fred_get({"id": sid, "cosd": start.isoformat()}))
                except RuntimeError as e2:
                    print(f"  ! {sid}: {e2}")
                time.sleep(1)
    out = []
    for f in frames:
        f = f.rename(columns={f.columns[0]: "date"})
        long = f.melt(id_vars="date", var_name="series_id", value_name="value")
        long["value"] = pd.to_numeric(long["value"], errors="coerce")
        out.append(long.dropna(subset=["value"]))
    if not out:
        return pd.DataFrame(columns=["series_id", "date", "value"])
    d = pd.concat(out, ignore_index=True)
    d["date"] = pd.to_datetime(d["date"]).dt.date
    # Multi-id requests ignore cosd, so trim to the lookback window here.
    d = d[d["series_id"].isin(series_ids) & (d["date"] >= start)]
    return d.drop_duplicates(["series_id", "date"])


def topup_fred(sql: Sql, w, vol: str, fq: str, as_of: dt.date):
    print("\n[fred_series] FRED top-up")
    meta = sql.query(f"""SELECT series_id, any_value(series_name), any_value(category),
                                any_value(sub_category), CAST(MAX(date) AS STRING)
                         FROM {fq} GROUP BY series_id ORDER BY series_id""")
    ids = [m[0] for m in meta]
    start = min(dt.date.fromisoformat(m[4]) for m in meta) - dt.timedelta(days=FRED_LOOKBACK_DAYS)
    d = fred_fetch(ids, start)
    d = d[d["date"] < as_of]
    got = set(d["series_id"])
    failed = [i for i in ids if i not in got]
    if failed:
        warn(f"fred_series: {len(failed)} series not refreshed: {', '.join(failed)}")
    if d.empty:
        SUMMARY.append(("fred_series", "NOT refreshed"))
        return
    info = pd.DataFrame(meta, columns=["series_id", "series_name", "category", "sub_category", "last"])
    stage = d.merge(info.drop(columns="last"), on="series_id")[
        ["date", "series_id", "series_name", "category", "sub_category", "value"]]
    path = upload_parquet(w, vol, f"fred_{uuid.uuid4().hex[:8]}", stage)
    r = sql.write(f"""
        MERGE INTO {fq} t USING {src(path)} s
        ON t.series_id = s.series_id AND t.date = s.date
        WHEN MATCHED AND abs(t.value - s.value) > 1e-9 THEN UPDATE SET value = s.value
        WHEN NOT MATCHED THEN INSERT (date, series_id, series_name, category, sub_category, value)
            VALUES (s.date, s.series_id, s.series_name, s.category, s.sub_category, s.value)""")
    last = dict(zip(info["series_id"], info["last"]))
    for sid in ("DGS10", "FEDFUNDS", "UNRATE", "GDP"):
        if sid in got:
            print(f"  {sid}: {last[sid]} -> {d.loc[d['series_id'] == sid, 'date'].max()}")
    print(f"  merged: {counts(r)}")
    SUMMARY.append(("fred_series", f"{len(got)}/{len(ids)} series  [{counts(r)}]"))


# ── Bank financials ──────────────────────────────────────────────────────────

def topup_banks(sql: Sql, w, vol: str, fq: str, universe_fq: str, as_of: dt.date):
    import yfinance as yf
    print("\n[bank_financials_quarterly] Yahoo quarterly statements")
    tickers = [r[0] for r in sql.query(f"SELECT ticker FROM {universe_fq} ORDER BY 1")]
    frames, failed = [], []
    for t in tickers:
        try:
            tk = yf.Ticker(t)
            for stmt, df in (("balance_sheet", tk.quarterly_balance_sheet), ("income", tk.quarterly_income_stmt)):
                if df is None or df.empty:
                    continue
                m = df.reset_index().melt(id_vars=df.index.name or "index", var_name="period_end", value_name="value")
                m = m.rename(columns={df.index.name or "index": "line_item"}).dropna(subset=["value"])
                m["period_end"] = pd.to_datetime(m["period_end"]).dt.date
                m["ticker"], m["statement"] = t, stmt
                frames.append(m[m["period_end"] < as_of])
        except Exception as e:  # noqa: BLE001
            failed.append(t)
            print(f"  ! {t}: {e}")
    got = {f["ticker"].iloc[0] for f in frames if len(f)}
    failed = sorted(set(failed) | (set(tickers) - got))
    if failed:
        warn(f"bank_financials_quarterly: {len(failed)} bank(s) not refreshed: {', '.join(failed)}")
    if not frames:
        SUMMARY.append(("bank_financials_quarterly", "NOT refreshed"))
        return
    stage = pd.concat(frames, ignore_index=True)[["ticker", "period_end", "statement", "line_item", "value"]]
    stage["value"] = stage["value"].astype("float64")
    stage = stage.drop_duplicates(["ticker", "period_end", "statement", "line_item"], keep="last")
    path = upload_parquet(w, vol, f"banks_{uuid.uuid4().hex[:8]}", stage)
    before = sql.query(f"SELECT CAST(MAX(period_end) AS STRING) FROM {fq}")[0][0]
    r = sql.write(f"""
        MERGE INTO {fq} t USING {src(path)} s
        ON t.ticker = s.ticker AND t.period_end = s.period_end
           AND t.statement = s.statement AND t.line_item = s.line_item
        WHEN MATCHED AND abs(t.value - s.value) > 1e-6 THEN UPDATE SET value = s.value
        WHEN NOT MATCHED THEN INSERT (ticker, period_end, statement, line_item, value)
            VALUES (s.ticker, s.period_end, s.statement, s.line_item, s.value)""")
    print(f"  latest quarter {before} -> {stage['period_end'].max()}  merged: {counts(r)}")
    SUMMARY.append(("bank_financials_quarterly", f"{before} -> {stage['period_end'].max()}  [{counts(r)}]"))


# ── Earnings (curated names) ─────────────────────────────────────────────────

def quarter_label(report_date: dt.date) -> str:
    """Results reported in a calendar quarter cover the previous one (July report -> 'Q2 2026')."""
    q = (report_date.month - 1) // 3  # 0..3 for the report's own quarter
    year = report_date.year if q > 0 else report_date.year - 1
    return f"Q{q if q > 0 else 4} {year}"


def topup_earnings(sql: Sql, w, vol: str, fq: str, curated: list[str], as_of: dt.date):
    import yfinance as yf
    print("\n[earnings_calendar] real EPS for the curated names")
    rows, failed = [], []
    for t in curated:
        try:
            ed = yf.Ticker(t).get_earnings_dates(limit=12)
            if ed is None or ed.empty:
                failed.append(t)
                continue
            ed = ed.reset_index()
            ed["reporting_date"] = pd.to_datetime(ed.iloc[:, 0]).dt.tz_localize(None).dt.date
            ed = ed.drop_duplicates("reporting_date")
            past = ed[ed["Reported EPS"].notna() & (ed["reporting_date"] < as_of)].sort_values("reporting_date").tail(4)
            fut = ed[ed["Reported EPS"].isna() & (ed["reporting_date"] >= as_of)].sort_values("reporting_date").head(2)
            for _, x in pd.concat([past, fut]).iterrows():
                est, act, sur = x["EPS Estimate"], x["Reported EPS"], x["Surprise(%)"]
                rows.append({"ticker": t, "quarter": quarter_label(x["reporting_date"]),
                             "reporting_date": x["reporting_date"], "is_future": bool(pd.isna(act)),
                             "eps_estimate": None if pd.isna(est) else float(est),
                             "eps_actual": None if pd.isna(act) else float(act),
                             "surprise_pct": None if pd.isna(sur) else round(float(sur), 2)})
        except Exception as e:  # noqa: BLE001
            failed.append(t)
            print(f"  ! {t}: {e}")
    if failed:
        warn(f"earnings_calendar: {len(failed)} name(s) kept as before: {', '.join(failed)}")
    if not rows:
        SUMMARY.append(("earnings_calendar", "NOT refreshed"))
        return
    stage = pd.DataFrame(rows)
    done = sorted(set(stage["ticker"]))
    in_list = ", ".join(f"'{t}'" for t in done)
    path = upload_parquet(w, vol, f"earnings_{uuid.uuid4().hex[:8]}", stage)
    r = sql.write(f"""
        MERGE INTO {fq} t USING {src(path)} s
        ON t.ticker = s.ticker AND t.reporting_date = s.reporting_date
        WHEN MATCHED AND (t.quarter <> s.quarter OR t.is_future <> s.is_future
                          OR NOT (t.eps_estimate <=> s.eps_estimate) OR NOT (t.eps_actual <=> s.eps_actual)
                          OR NOT (t.surprise_pct <=> s.surprise_pct)) THEN UPDATE SET
            quarter = s.quarter, is_future = s.is_future, eps_estimate = s.eps_estimate,
            eps_actual = s.eps_actual, surprise_pct = s.surprise_pct
        WHEN NOT MATCHED THEN INSERT (ticker, quarter, reporting_date, is_future, eps_estimate, eps_actual, surprise_pct)
            VALUES (s.ticker, s.quarter, s.reporting_date, s.is_future, s.eps_estimate, s.eps_actual, s.surprise_pct)
        WHEN NOT MATCHED BY SOURCE AND t.ticker IN ({in_list}) THEN DELETE""")
    print(f"  {len(done)} names, {len(stage)} rows  merged: {counts(r)}")
    SUMMARY.append(("earnings_calendar", f"{len(done)} names real  [{counts(r)}]"))


# ── Enriched last close / % change (curated names) ───────────────────────────

def refresh_enriched(sql: Sql, prices_fq: str, fq: str, snap: dict):
    print("\n[equity_universe_enriched] last close + % changes for the curated names, from prices")
    curated = snap["curated_tickers"]
    in_list = ", ".join(f"'{t}'" for t in curated)
    # Market cap = snapshot cap x price return since the snapshot date, both on today's split-adjusted
    # basis. Computed from the snapshot every run, so it never compounds rounding or breaks on a split.
    caps = ", ".join(f"('{t}', {float(c)})" for t, c in snap["curated_mkt_cap_usd_b"].items())
    snap_date = snap["price_snapshot_date"]
    r = sql.write(f"""
        MERGE INTO {fq} t USING (
          WITH p AS (SELECT ticker, date, close,
                            ROW_NUMBER() OVER (PARTITION BY ticker ORDER BY date DESC) AS rn
                     FROM {prices_fq} WHERE ticker IN ({in_list})),
          l AS (SELECT ticker, date AS d, close AS c FROM p WHERE rn = 1),
          calc AS (
            SELECT l.ticker, l.c,
              MAX(CASE WHEN p.rn = 2 THEN p.close END) AS c1d,
              MAX(CASE WHEN p.rn = 6 THEN p.close END) AS c1w,
              MAX_BY(CASE WHEN p.date <= add_months(l.d, -1) THEN p.close END,
                     CASE WHEN p.date <= add_months(l.d, -1) THEN p.date END) AS c1m,
              MAX_BY(CASE WHEN p.date < make_date(year(l.d), 1, 1) THEN p.close END,
                     CASE WHEN p.date < make_date(year(l.d), 1, 1) THEN p.date END) AS cytd
            FROM l JOIN p ON p.ticker = l.ticker GROUP BY l.ticker, l.c)
          SELECT calc.ticker, ROUND(c, 2) AS last_close,
                 ROUND(caps.cap * c / base.close, 1) AS mkt_cap_usd_b,
                 ROUND((c / c1d - 1) * 100, 2) AS pct_chg_1d, ROUND((c / c1w - 1) * 100, 2) AS pct_chg_1w,
                 ROUND((c / c1m - 1) * 100, 2) AS pct_chg_1m, ROUND((c / cytd - 1) * 100, 2) AS pct_chg_ytd
          FROM calc
          JOIN (SELECT * FROM VALUES {caps} AS v(ticker, cap)) caps ON caps.ticker = calc.ticker
          JOIN {prices_fq} base ON base.ticker = calc.ticker AND base.date = '{snap_date}') s
        ON t.ticker = s.ticker
        WHEN MATCHED AND (abs(t.last_close - s.last_close) > 0.001 OR NOT (t.mkt_cap_usd_b <=> s.mkt_cap_usd_b)
                          OR NOT (t.pct_chg_1d <=> s.pct_chg_1d)
                          OR NOT (t.pct_chg_1w <=> s.pct_chg_1w) OR NOT (t.pct_chg_1m <=> s.pct_chg_1m)
                          OR NOT (t.pct_chg_ytd <=> s.pct_chg_ytd)) THEN UPDATE SET
            mkt_cap_usd_b = s.mkt_cap_usd_b,
            last_close = s.last_close, pct_chg_1d = s.pct_chg_1d, pct_chg_1w = s.pct_chg_1w,
            pct_chg_1m = s.pct_chg_1m, pct_chg_ytd = s.pct_chg_ytd""")
    print(f"  merged: {counts(r)}")
    SUMMARY.append(("equity_universe_enriched", f"{len(curated)} curated names  [{counts(r)}]"))


# ── Synthetic tables: whole-week shift ───────────────────────────────────────

def shift_synthetic(sql: Sql, cat: str, sch: str, snap: dict, as_of: dt.date):
    print("\n[synthetic] moving news / audit / research / persona dates forward in whole weeks")
    yesterday = as_of - dt.timedelta(days=1)
    tables = snap["shifted_tables"]
    anchor = tables[snap["anchor_table"]]
    target = 7 * math.floor((yesterday - dt.date.fromisoformat(anchor["max"])).days / 7)
    target = max(target, 0)
    for name, spec in tables.items():
        fq, col = f"{cat}.{sch}.{name}", spec["column"]
        cur_min = dt.date.fromisoformat(sql.query(f"SELECT CAST(CAST(MIN({col}) AS DATE) AS STRING) FROM {fq}")[0][0])
        applied = (cur_min - dt.date.fromisoformat(spec["min"])).days
        delta = target - applied
        if applied % 7:
            warn(f"{name}: current shift {applied}d is not whole weeks; table may have been edited by hand")
        if delta:
            is_ts = sql.query(f"SELECT typeof(MIN({col})) FROM {fq}")[0][0].startswith("timestamp")
            expr = f"{col} + INTERVAL {delta} DAYS" if is_ts else f"date_add({col}, {delta})"
            r = sql.write(f"UPDATE {fq} SET {col} = {expr}")
            print(f"  {name}: shifted {delta:+d}d (total {target}d)  [{counts(r)}]")
        else:
            print(f"  {name}: already at {target}d, unchanged")
        new_max = dt.date.fromisoformat(spec["max"]) + dt.timedelta(days=target)
        SUMMARY.append((name, f"shift {target}d, ends {new_max}"))


def refresh_search_corpus(sql: Sql, cat: str, sch: str):
    fq = f"{cat}.{sch}.search_corpus"
    if not sql.query(f"SHOW TABLES IN {cat}.{sch} LIKE 'search_corpus'"):
        return
    r = sql.write(f"""
        MERGE INTO {fq} c USING (
          SELECT concat('research:', report_id) AS id,
                 concat(report_id, ' · ', category, ' · ', CAST(published_at AS STRING)) AS subtitle
          FROM {cat}.{sch}.analyst_reports) s
        ON c.id = s.id
        WHEN MATCHED AND c.subtitle <> s.subtitle THEN UPDATE SET subtitle = s.subtitle""")
    print(f"  search_corpus research dates: {counts(r)}")


def sync_indexes(w: WorkspaceClient, cat: str, sch: str, dry_run: bool):
    print("\n[vector search] re-sync")
    for idx in ("analyst_reports_idx", "search_corpus_idx"):
        name = f"{cat}.{sch}.{idx}"
        if dry_run:
            print(f"  {name}: would sync")
            continue
        try:
            w.vector_search_indexes.sync_index(index_name=name)
            print(f"  {name}: sync started")
        except Exception as e:  # noqa: BLE001 - index absent in scratch copies
            print(f"  {name}: skipped ({str(e).splitlines()[0][:100]})")


HELIX_CONFIG = Path(os.environ.get("HELIX_CONFIG", Path(__file__).resolve().parents[2] / "helix.config.env"))


def refresh_dashboards(w: WorkspaceClient, warehouse: str, dry_run: bool):
    """Published AI/BI dashboards serve cached results until refreshed (re-publishing doesn't clear
    it). A one-time job run with a dashboard task per dashboard refreshes them all in ~20s."""
    from databricks.sdk.service import jobs
    print("\n[dashboards] refresh cached results")
    text = HELIX_CONFIG.read_text() if HELIX_CONFIG.exists() else ""
    ids = sorted(set(re.findall(r"^HELIX_DASHBOARD_[A-Z_]+=([0-9a-f]{32})\s*$", text, re.M)))
    if not ids:
        warn(f"dashboards: no HELIX_DASHBOARD_* ids in {HELIX_CONFIG}; open each dashboard and click Refresh")
        return
    if dry_run:
        print(f"  would refresh {len(ids)} dashboards")
        return
    try:
        run = w.jobs.submit(run_name="helix-refresh-dashboards", tasks=[
            jobs.SubmitTask(task_key=f"d{i}", dashboard_task=jobs.DashboardTask(dashboard_id=d, warehouse_id=warehouse))
            for i, d in enumerate(ids)]).result(timeout=dt.timedelta(minutes=10))
        state = run.state.result_state.value if run.state and run.state.result_state else "unknown"
        print(f"  {len(ids)} dashboards: {state}")
        if state != "SUCCESS":
            warn(f"dashboards: refresh run ended {state}; open each dashboard and click Refresh")
    except Exception as e:  # noqa: BLE001 - never fail the data refresh over a dashboard cache
        warn(f"dashboards: refresh failed ({str(e).splitlines()[0][:120]}); open each dashboard and click Refresh")


# ── main ─────────────────────────────────────────────────────────────────────

def main() -> int:
    p = argparse.ArgumentParser(description="Bring Helix data up to yesterday (real top-up + synthetic shift).")
    p.add_argument("--profile", required=True, help="Databricks CLI profile")
    p.add_argument("--warehouse", default=os.environ.get("HELIX_WAREHOUSE_ID"), help="SQL warehouse id")
    p.add_argument("--catalog", default=os.environ.get("HELIX_SEED_CATALOG", "fintech_data"))
    p.add_argument("--schema", default=os.environ.get("HELIX_SEED_SCHEMA", "helix_data_provider"))
    p.add_argument("--as-of", help="Pretend today is this date (YYYY-MM-DD); data ends the day before")
    p.add_argument("--skip-fetch", action="store_true", help="Only shift synthetic tables; no Yahoo/FRED calls")
    p.add_argument("--no-index-sync", action="store_true", help="Skip Vector Search + dashboard refresh (scratch copies)")
    p.add_argument("--dry-run", action="store_true", help="Fetch and compare, write nothing")
    a = p.parse_args()
    if not a.warehouse:
        p.error("--warehouse (or HELIX_WAREHOUSE_ID) is required")

    as_of = dt.date.fromisoformat(a.as_of) if a.as_of else dt.datetime.now(ZoneInfo("America/New_York")).date()
    cat, sch = a.catalog, a.schema
    # Identifiers can't be bound as SQL parameters, so only allow plain UC names.
    for ident in (cat, sch):
        if not re.fullmatch(r"[A-Za-z0-9_]+", ident):
            p.error(f"invalid catalog/schema name: {ident!r}")
    snap = json.loads(SNAPSHOT_DATES.read_text())
    w = WorkspaceClient(profile=a.profile)
    sql = Sql(w, a.warehouse, a.dry_run)
    global DRY_RUN
    DRY_RUN = a.dry_run
    vol = f"/Volumes/{cat}/{sch}/seed/refresh"
    t0 = time.time()
    print(f"Helix data refresh -> {cat}.{sch}  (data through {as_of - dt.timedelta(days=1)}"
          f"{', DRY RUN' if a.dry_run else ''})")
    sql.query("SELECT 1")  # wake the warehouse before the long fetches
    if not a.dry_run:
        sql.write(f"CREATE VOLUME IF NOT EXISTS {cat}.{sch}.seed")

    fq = lambda t: f"{cat}.{sch}.{t}"  # noqa: E731
    if not a.skip_fetch:
        y = topup_prices(sql, w, vol, fq("equity_prices_daily"), "equity_prices_daily", as_of,
                         actions_fq=fq("corporate_actions"))
        topup_prices(sql, w, vol, fq("bond_etf_prices_daily"), "bond_etf_prices_daily", as_of, actions_fq=None)
        topup_fred(sql, w, vol, fq("fred_series"), as_of)
        topup_banks(sql, w, vol, fq("bank_financials_quarterly"), fq("bank_universe"), as_of)
        topup_earnings(sql, w, vol, fq("earnings_calendar"), snap["curated_tickers"], as_of)
        if y is not None:
            refresh_enriched(sql, fq("equity_prices_daily"), fq("equity_universe_enriched"), snap)
    shift_synthetic(sql, cat, sch, snap, as_of)
    refresh_search_corpus(sql, cat, sch)
    if not a.no_index_sync:
        sync_indexes(w, cat, sch, a.dry_run)
        refresh_dashboards(w, a.warehouse, a.dry_run)

    print(f"\n== Summary ({time.time() - t0:.0f}s) ==")
    for k, v in SUMMARY:
        print(f"  {k:28} {v}")
    if WARNINGS:
        print(f"\n{len(WARNINGS)} warning(s):")
        for m in WARNINGS:
            print(f"  - {m}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
