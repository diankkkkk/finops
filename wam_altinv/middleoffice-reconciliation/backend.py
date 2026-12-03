"""Data access layer for the Middle-Office EOD Reconciliation app.

Reads from the recon engine's serving tables in Unity Catalog via a Databricks
SQL warehouse. All queries are read-only. All data is LIVE (no caching).
"""
import os
import time
import bisect
import threading
from datetime import datetime, timedelta
from concurrent.futures import ThreadPoolExecutor
from databricks.sdk import WorkspaceClient
from databricks.sdk.core import Config
from databricks import sql
import logging

logging.basicConfig(level=logging.DEBUG)
log = logging.getLogger(__name__)

# The bundle sets every one of these; the fallbacks are its generic defaults.
CATALOG = os.getenv("RECON_CATALOG", "")
SCHEMA = os.getenv("RECON_SCHEMA", "mo_recon_ref")
FQ = f"{CATALOG}.{SCHEMA}"


def _opt_env(name):
    """An optional setting. '', 'none', 'auto' and CHANGE_ME placeholders all mean unset.
    The bundle passes a placeholder rather than '' because Apps rejects an env var with
    no value, and the bundle drops empty strings."""
    v = os.getenv(name, "").strip()
    return "" if v.lower() in ("", "none", "auto") or v.upper().startswith("CHANGE") else v

# ---- Reyden / Lakehouse//RT real-time warehouse (live serving) ---------------
# The app reads its data LIVE from the tables produced by the mo-recon-engine
# Lakeflow pipeline, served by the Reyden real-time warehouse. Reyden ONLY accepts
# the Statement Execution API (it rejects the Thrift protocol the databricks-sql
# connector uses), so live reads go through _rt_query() (REST), NOT _rows()/Thrift.
# SERVING_MODE=live routes the data functions to Reyden; =snapshot keeps the old
# in-memory path as a fallback (flip via env, no code change).
SERVING_MODE = os.getenv("SERVING_MODE", "live").lower()
RT_WAREHOUSE_ID = os.getenv("LAKEHOUSE_RT_WAREHOUSE_ID", "")
RT_SCHEMA = os.getenv("RECON_RT_SCHEMA", "mo_recon_live")
RT_FQ = f"{CATALOG}.{RT_SCHEMA}"
# In live mode the recon tables live in the RT schema; workflow (Lakebase) and a
# few streaming/demo tables stay where they are. FQ_READ is what the recon data
# functions query.
FQ_READ = RT_FQ if SERVING_MODE == "live" else FQ
# The streaming recon schema (RECON_RT_SCHEMA) only materializes the
# CORE recon tables (trade_recon_summary, recon_results, kpi_by_domain/root_cause).
# The multi-day/analytical tables — pod_daily_failure, daily_failure_history,
# fact_readiness_check, break_detail — are NOT streaming outputs, so their reads
# stay pinned to the batch RT schema via FQ_HIST. Defaults to RECON_RT_SCHEMA so
# nothing changes until RECON_RT_SCHEMA is repointed at the streaming schema.
HIST_SCHEMA = os.getenv("RECON_HIST_SCHEMA", RT_SCHEMA)
FQ_HIST = f"{CATALOG}.{HIST_SCHEMA}" if SERVING_MODE == "live" else FQ
# When the recon schema is the fully-streaming one, the producer's physical row
# arrival IS the clock — trades appear over wall-time — so the app's as_of slice
# must become a no-op (else it double-filters an already-time-gated table).
STREAMING_RECON = (os.getenv("RECON_STREAMING", "").strip().lower() in ("1", "true", "yes")
                   or "rtstream" in RT_SCHEMA)   # explicit flag; schema-name sniff is legacy

# ── EOD view: a FROZEN end-of-day snapshot the app can show in a separate tab ────
# The "Live" tab reads the streaming schema (trickles in). The "EOD" tab reads an
# immutable dated snapshot of the CLOSED book (complete, stable, instant). Both must
# coexist in ONE running app, so the schema is chosen PER REQUEST via a ContextVar
# set from the endpoint's ?view= param — NOT a deploy-time env (that's process-wide).
# Each async request runs in its own context (anyio copies it per request), so a
# per-request set() never leaks across requests.
import contextvars
EOD_SCHEMA = os.getenv("RECON_EOD_SCHEMA", "mo_recon_eod")
EOD_FQ = f"{CATALOG}.{EOD_SCHEMA}"
# The bundle keeps every table in one schema, so the end-of-day snapshot's tables carry a
# prefix (eod_recon_results, ...) to sit beside the live tables of the same name.
EOD_TABLE_PREFIX = os.getenv("RECON_EOD_TABLE_PREFIX", "")


def eod_tbl(name):
    """An end-of-day snapshot table."""
    return f"{EOD_FQ}.{EOD_TABLE_PREFIX}{name}"
_VIEW = contextvars.ContextVar("recon_view", default="live")


def set_view(v):
    """Select this request's recon view: 'eod' (frozen snapshot) or 'live' (default)."""
    _VIEW.set("eod" if str(v).lower() == "eod" else "live")


def fq_read():
    """Recon-core schema for THIS request. EOD → the frozen snapshot; otherwise the
    live/streaming FQ_READ. (Snapshot mode has no RT schema → falls back to FQ.)"""
    if SERVING_MODE != "live":
        return FQ
    return EOD_FQ if _VIEW.get() == "eod" else FQ_READ


def fq_hist():
    """History/analytical schema for THIS request. The EOD snapshot is self-contained
    (it copied pod_daily_failure/daily_failure_history/fact_readiness_check/break_detail
    too), so EOD reads them from the snapshot; the live view uses FQ_HIST (batch)."""
    if SERVING_MODE != "live":
        return FQ
    return EOD_FQ if _VIEW.get() == "eod" else FQ_HIST


def read_tbl(name):
    """A recon-core table for THIS request: the EOD snapshot's copy, or the live one."""
    if SERVING_MODE != "live":
        return f"{FQ}.{name}"
    return eod_tbl(name) if _VIEW.get() == "eod" else f"{FQ_READ}.{name}"


def hist_tbl(name):
    """A history/analytical table for THIS request: the EOD snapshot's copy, or the live one."""
    if SERVING_MODE != "live":
        return f"{FQ}.{name}"
    return eod_tbl(name) if _VIEW.get() == "eod" else f"{FQ_HIST}.{name}"


def is_streaming():
    """True when as_of must be a NO-OP: the live streaming view (physical arrival is
    the clock) AND the EOD view (a complete closed book — never slice it to a partial
    day). Only the legacy batch-live view honors as_of."""
    return STREAMING_RECON or _VIEW.get() == "eod"


# The per-trade summary the app reads. In the STREAMING LIVE view we read a plain SQL
# VIEW (trade_recon_summary_live = book_seed ⋈ rollup(recon_results)) instead of the
# pipeline's materialized view: an MV batch-recomputes on the trigger interval (~20s
# floor, measured — a 1s trigger can't beat it), which is the "freeze then jump". A
# view is stored SQL with ZERO recompute — evaluated fresh per read — so it inherits
# recon_results' continuous per-microbatch freshness; Reyden does the rollup in <1s.
# EOD (frozen snapshot) and legacy keep the real table (no view there).
SUMMARY_LIVE_VIEW = os.getenv("RECON_SUMMARY_VIEW", "trade_recon_summary_live")


def summary_tbl():
    """FQ name of the per-trade summary source for THIS request."""
    if SERVING_MODE == "live" and STREAMING_RECON and _VIEW.get() != "eod":
        return f"{FQ_READ}.{SUMMARY_LIVE_VIEW}"     # continuous view, streaming schema
    return read_tbl("trade_recon_summary")          # MV/table (EOD snapshot, legacy)


import datetime as _dt0, zoneinfo as _zi
_ET = _zi.ZoneInfo("America/New_York")


def et_today():
    """Today's date in America/New_York (the trading-day the 24/7 stream is on)."""
    return _dt0.datetime.now(_ET).strftime("%Y-%m-%d")


def et_date_clause():
    """WHERE fragment pinning the live streaming view to TODAY's ET trading day, so
    at ET midnight yesterday's rows drop from view (the producer stamps trade_date =
    today ET; the view surfaces it). Only the streaming-live view is date-scoped —
    EOD is a fixed frozen snapshot, legacy/batch is a single static day."""
    if SERVING_MODE == "live" and STREAMING_RECON and _VIEW.get() != "eod":
        return "trade_date = :et_date", {"et_date": et_today()}
    return "", {}
AS_OF = os.getenv("RECON_AS_OF", "2026-09-11")

# ---- Lakebase (managed Postgres) for live break-workflow case state ----
# Lakebase is optional. A deployment opts in with LAKEBASE_ENDPOINT (Lakebase Autoscaling,
# attached as the app's postgres resource, which injects PGHOST/PGUSER/PGDATABASE) or with
# LAKEBASE_INSTANCE (a provisioned instance; bootstrap records its host in app_config).
LAKEBASE_ENDPOINT = _opt_env("LAKEBASE_ENDPOINT")
LAKEBASE_INSTANCE = _opt_env("LAKEBASE_INSTANCE")
LAKEBASE_HOST = _opt_env("LAKEBASE_HOST")
LAKEBASE_DB = os.getenv("LAKEBASE_DB", "middle_office_recon")
LAKEBASE_CONFIGURED = bool(LAKEBASE_ENDPOINT) or bool(os.getenv("PGHOST")) or bool(LAKEBASE_INSTANCE)
WORKFLOW_STATUSES = ["open", "investigating", "actioned", "re-matched", "closed"]

# ---- domain reference (order + labels), mirrors the engine ----
DOMAINS = [
    (1, "internal_frontback", "Internal Front-to-Back"),
    (2, "nyfix_confirmation", "NYFIX Matching / Confirmation"),
    (3, "settlement", "Settlement & Clearing"),
    (4, "position", "Position vs Custodian"),
    (5, "cash_nostro", "Cash / Nostro"),
    (6, "margin_collateral", "Margin & Collateral"),
    (7, "valuation_pnl", "Valuation / P&L"),
    (8, "reg_reporting", "Regulatory Reporting"),
]

# ---- multi-manager "source pod" dimension ----------------------------------
# A multi-manager platform (Millennium/Citadel/Schonfeld scale) tags every trade
# to the originating POD (a PM's book): it drives P&L attribution, per-pod risk
# limits, financing re-attribution, and — most relevant here — break OWNERSHIP /
# routing. Such platforms run ~140 pods, so a per-pod card strip doesn't scale;
# the UI shows the break-rate DISTRIBUTION with the outliers called out instead.
#
# The recon data has 8 `book` codes; we treat each as a STRATEGY FAMILY and fan
# it out into ~18 numbered sub-pods, then assign each trade to one sub-pod
# deterministically by hashing its trade_id. That yields ~140 stable pods that
# still ladder up to the real book/strategy, with NO new warehouse queries.
STRATEGY_BY_BOOK = {
    "LSE": {"family": "Ashworth", "strategy": "Long/Short Equity"},
    "RVF": {"family": "Meridian", "strategy": "Relative Value"},
    "MSM": {"family": "Halden",   "strategy": "Systematic Macro"},
    "EMF": {"family": "Sable",    "strategy": "Emerging Markets"},
    "COF": {"family": "Corvid",   "strategy": "Credit Opportunities"},
    "FIA": {"family": "Keel",     "strategy": "Fixed-Income Arbitrage"},
    "GMF": {"family": "Aster",    "strategy": "Global Macro"},
    "SFF": {"family": "Rincon",   "strategy": "Special Situations"},
}
_STRAT_FALLBACK = {"family": "Unassigned", "strategy": "Unassigned"}
# 8 books × 7 ≈ 56 pods — reads as a real multi-manager platform while keeping
# ~9 trades/pod so per-pod break rates are statistically meaningful (140 pods
# over 520 trades gives 1-4 trades each, which makes break rates degenerate).
PODS_PER_BOOK = 7
POD_MIN_TRADES = 6   # pods below this are ranked but never flagged as outliers


def _pod_for_trade(book, trade_id):
    """Deterministic sub-pod for one trade: family + a stable number in
    1..PODS_PER_BOOK from a hash of the trade_id. Returns
    {source_pod, pod_code, pod_strategy}."""
    b = (book or "").strip().upper()
    fam = STRATEGY_BY_BOOK.get(b, _STRAT_FALLBACK)
    tid = trade_id or ""
    n = (hash((b, tid)) % PODS_PER_BOOK) + 1 if tid else 1
    return {
        "source_pod": f"{fam['family']} {b or 'UNK'}-{n:02d}",
        "pod_code": f"{b or 'UNK'}-{n:02d}",
        "pod_strategy": fam["strategy"],
    }


def _attach_pod(rows):
    """Inject source_pod / pod_code / pod_strategy onto each trade row, derived
    from its book + trade_id. Safe on rows missing either."""
    for r in rows or []:
        meta = _pod_for_trade(r.get("book"), r.get("trade_id"))
        r["source_pod"] = meta["source_pod"]
        r["pod_code"] = meta["pod_code"]
        r["pod_strategy"] = meta["pod_strategy"]
    return rows

_conn = None
_conn_lock = threading.Lock()


def _connection(force_new=False):
    """Lazily create and reuse a single SQL warehouse connection.

    Uses the SDK's Config() + credentials_provider (cfg.authenticate) — the
    correct pattern for a Databricks App, which authenticates via OAuth
    (client-credentials), NOT a static token. The earlier version pulled
    ws.config.token and passed it as the credential; in an App that token is
    EMPTY, so every fresh connection raised "WorkspaceClient missing host … token
    <unset>" and only calls that happened to reuse a cached conn worked. This
    mirrors the working Dash app's backend exactly.

    force_new=True discards the cached connection and builds a fresh one — used
    by _rows() to recover when the cached socket has gone stale (the SERVERLESS
    warehouse auto-stops after 10 min idle, which kills the cached connection;
    the next query must reconnect, which also resumes the warehouse)."""
    global _conn
    with _conn_lock:
        if force_new and _conn is not None:
            try:
                _conn.close()
            except Exception:
                pass
            _conn = None
        if _conn is not None:
            return _conn
        cfg = Config()
        _conn = sql.connect(
            server_hostname=cfg.host,
            http_path=f"/sql/1.0/warehouses/{os.environ['DATABRICKS_WAREHOUSE_ID']}",
            credentials_provider=lambda: cfg.authenticate,
        )
        return _conn


def _new_connection():
    """Create a fresh, independent SQL warehouse connection (for parallel use).

    The databricks-sql connector's connection is not safe to share across
    concurrent cursors, so parallel queries each need their own connection to
    actually run at the same time rather than serializing on one socket."""
    cfg = Config()
    return sql.connect(
        server_hostname=cfg.host,
        http_path=f"/sql/1.0/warehouses/{os.environ['DATABRICKS_WAREHOUSE_ID']}",
        credentials_provider=lambda: cfg.authenticate,
    )


def _run(c, query, params):
    with c.cursor() as cur:
        cur.execute(query, params or {})
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


_shared_conn_lock = threading.RLock()


def _rows(query, params=None, conn=None):
    """Run a query and return list-of-dicts.

    If `conn` is given, use it (caller owns its lifecycle — used for parallel
    calls where each thread has its own connection). Otherwise use the shared
    lazy connection for ordinary serial calls, and RETRY ONCE on a fresh
    connection if the shared one has gone stale.

    Why the retry: the serverless warehouse auto-stops after 10 min idle, which
    silently kills our cached connection. Without recovery, EVERY subsequent
    request 500s ("Error during request to server") until the app is redeployed
    — the whole dashboard shows "No data." Reconnecting on failure resumes the
    warehouse and self-heals; only the first request after an idle stop is slow.
    """
    if conn is not None:
        return _run(conn, query, params)   # caller owns lifecycle — no retry here
    # The shared Thrift connection isn't thread-safe, and endpoints run in worker threads
    # (app.py hands them to asyncio.to_thread), so one thread uses it at a time. Reads
    # through _rt_query (REST) don't take this lock and still run concurrently.
    with _shared_conn_lock:
        try:
            return _run(_connection(), query, params)
        except Exception:
            # cached connection likely stale (warehouse stopped / socket dropped) —
            # rebuild once and retry, which also resumes a stopped serverless WH.
            return _run(_connection(force_new=True), query, params)


# ---- Reyden live reads via the Statement Execution API -----------------------
# Reyden (Lakehouse//RT) does NOT accept the Thrift protocol the databricks-sql
# connector uses, so live reads go through the Statement Execution REST API
# instead. One WorkspaceClient is reused (auth cached); each call submits a
# statement to the RT warehouse and waits inline (RT is fast, so 50s is ample).
_rt_ws = None
_rt_ws_lock = threading.Lock()


def _rt_client():
    global _rt_ws
    if _rt_ws is None:
        with _rt_ws_lock:
            if _rt_ws is None:
                _rt_ws = WorkspaceClient()
    return _rt_ws


def _rt_query(query, params=None):
    """Run a read against the Reyden real-time warehouse and return list-of-dicts
    (same shape as _rows). `params` is a {name: value} dict bound as named
    parameters (`:name` in the SQL) — safe from injection and matches the existing
    _rows(:as_of) call sites."""
    from databricks.sdk.service.sql import (
        StatementParameterListItem, Disposition, Format)
    w = _rt_client()
    sp = None
    if params:
        sp = [StatementParameterListItem(name=k, value=(None if v is None else str(v))) for k, v in params.items()]
    resp = w.statement_execution.execute_statement(
        warehouse_id=RT_WAREHOUSE_ID,
        statement=query,
        parameters=sp,
        wait_timeout="50s",
        catalog=CATALOG,
        # INLINE + JSON_ARRAY so the rows come back in result.data_array (not as an
        # Arrow attachment we'd have to fetch + decode separately).
        disposition=Disposition.INLINE,
        format=Format.JSON_ARRAY,
    )
    st = resp.status.state.value if resp.status and resp.status.state else "?"
    if st != "SUCCEEDED":
        msg = ""
        try:
            msg = resp.status.error.message
        except Exception:
            pass
        raise RuntimeError(f"Reyden statement {st}: {msg}")
    res = resp.result
    man = resp.manifest
    if not man or not man.schema or not man.schema.columns:
        return []
    cols = [c.name for c in man.schema.columns]
    out = []
    data = (res.data_array if res else None) or []
    for row in data:
        out.append({cols[i]: row[i] for i in range(len(cols))})
    return out


# The 60-day daily/pod failure history is static reference data (not the live
# intraday day), so in live mode we read it from Reyden ONCE and cache it for the
# process — same treatment the snapshot gave it. Refreshed by reload_snapshot().
# Keyed by view (live/eod) — an EOD request and a Live request read different
# schemas (even if the copied history tables happen to be identical today).
_live_pod_daily_cache = {}
_live_anomaly_cache = {}
_live_hist_lock = threading.Lock()


def _live_pod_daily():
    vk = _VIEW.get()
    if _live_pod_daily_cache.get(vk) is None:
        with _live_hist_lock:
            if _live_pod_daily_cache.get(vk) is None:
                rows = _rt_query(f"""SELECT trade_date, source_pod, pod_code,
                    settlement_count, failed_settlement_count FROM {hist_tbl('pod_daily_failure')}""")
                for r in rows:
                    r["settlement_count"] = int(r.get("settlement_count") or 0)
                    r["failed_settlement_count"] = int(r.get("failed_settlement_count") or 0)
                    r["trade_date"] = str(r.get("trade_date"))[:10]
                _live_pod_daily_cache[vk] = rows
    return _live_pod_daily_cache[vk]


def _live_anomaly_full():
    """Whole-book 60-day control chart, computed from daily_failure_history with the
    same trailing-40-day 3σ window the old vw_failure_anomaly view used (that view
    isn't materialized in the RT schema, so we compute it here from the base table)."""
    vk = _VIEW.get()
    if _live_anomaly_cache.get(vk) is None:
        with _live_hist_lock:
            if _live_anomaly_cache.get(vk) is None:
                base = _rt_query(f"""SELECT trade_date, observed_failure_rate
                    FROM {hist_tbl('daily_failure_history')} ORDER BY trade_date""")
                days = [str(r["trade_date"])[:10] for r in base]
                rates = [float(r["observed_failure_rate"] or 0) for r in base]
                out = []
                for i, d in enumerate(days):
                    w = rates[max(0, i - 40):i]   # rows 1..40 PRECEDING (exclude current)
                    n = len(w)
                    if n >= 2:
                        mean = sum(w) / n
                        sd = (sum((x - mean) ** 2 for x in w) / (n - 1)) ** 0.5
                        thr = mean + 3 * sd
                    elif n == 1:
                        mean, sd, thr = w[0], None, None
                    else:
                        mean = sd = thr = None
                    r = rates[i]
                    out.append({"trade_date": d, "observed_failure_rate": r,
                        "prior_mean": mean, "prior_stddev": sd, "three_sigma_threshold": thr,
                        "z_score": None,
                        "detected_spike_flag": bool(thr is not None and r > thr),
                        "detection_status_label": None})
                _live_anomaly_cache[vk] = out[-30:]   # chart window
    return _live_anomaly_cache[vk]


# ---- TTL cache removed: all data is LIVE ----
def _cached(key, fn):
    """Pass-through: always call fn, no caching."""
    return fn()


# ============================================================
# In-memory book snapshot — the performance foundation
# ============================================================
# The recon book is a STATIC end-of-day dataset (30k trades, 270k check results,
# 60k readiness rows) that never changes. The dashboard's "as of <sim instant>"
# scoping is just FILTERING that fixed data by trade_ts. There is no reason to
# hit the SQL warehouse on every poll — each query carried a ~0.3-0.8s serverless
# round-trip floor, and at a 1s poll the slowest one (blotter, ~2.3s) gated the
# whole tick, so a "1-second" advance took 2-3 real seconds.
#
# So we load the whole book into process memory ONCE (lazily, on first request),
# pre-attach the derived sub-pod to every row, and pre-sort by trade_ts. An
# as_of slice is then a binary search + list slice (~microseconds). This turns
# every panel's data call from a warehouse query into a local computation, so the
# poll is bounded by JSON serialization, not SQL — and second-precision as_of
# (which busted the warehouse result cache) becomes free.
#
# Live break-workflow case state (assignment/resolution) lives in Lakebase and is
# fetched per-click, NOT from this snapshot, so nothing the user mutates goes
# stale here. The snapshot can be force-refreshed via reload_snapshot() (admin).
_SNAP = None
_SNAP_LOCK = threading.Lock()


def _ts_key(v):
    """Canonical second-precision key 'YYYY-MM-DDTHH:MM:SS' for a trade_ts, whether
    it arrives as a Python datetime (connector default) or a string. Both the
    snapshot index and the incoming as_of are run through this, so lexicographic
    bisect == chronological compare. Sub-second precision is truncated (the sim
    clock is second-granular), so 'trades arrived by second S' is well-defined."""
    if v is None:
        return ""
    if isinstance(v, datetime):
        return v.strftime("%Y-%m-%dT%H:%M:%S")
    s = str(v).replace(" ", "T")
    # drop any fractional seconds / trailing zone so the format is exactly S-precision
    if "." in s:
        s = s.split(".", 1)[0]
    return s[:19]


class _Snapshot:
    """Immutable in-memory copy of the recon book, indexed for as_of slicing."""
    def __init__(self):
        t0 = time.time()
        # --- trades: full per-trade summary, pod attached, sorted by trade_ts ---
        trades = _rows(f"""
            SELECT trade_id, order_id, asset_class, ticker, side, quantity, price, notional,
                   currency, trade_date, trade_ts, settle_date, counterparty_id, account_id,
                   book, trader, custodian_id, venue, overall_status, priority,
                   break_count, high_sev_count, pending_count, pass_count, na_count,
                   breaking_domains, age_days
            FROM {FQ}.trade_recon_summary
        """)
        _attach_pod(trades)
        # coerce Decimals to float once (notional etc.) so downstream math is plain
        for r in trades:
            n = r.get("notional")
            if n is not None:
                r["notional"] = float(n)
        # sort ascending by trade_ts; keep a parallel canonical-key list for bisect.
        # The key is computed inline and NOT stored on the row dict — get_blotter
        # returns these dicts straight to the wire, so a stray "_tsk" field would
        # leak into the JSON. Sort by the key, then derive the parallel list.
        trades.sort(key=lambda r: _ts_key(r.get("trade_ts")))
        self.trades = trades
        self.trade_ts_keys = [_ts_key(r.get("trade_ts")) for r in trades]

        # --- readiness rows: fact_readiness_check joined to book+trade_ts ---
        rc = _rows(f"""
            SELECT f.trade_id, t.book, t.trade_ts, f.resource_type, f.currency,
                   f.required_amount, f.available_amount, f.shortfall_amount,
                   f.committed_support_amount, f.readiness_status, f.owner_queue
            FROM {FQ}.fact_readiness_check f
            JOIN {FQ}.trade_recon_summary t USING (trade_id)
        """)
        _attach_pod(rc)
        for r in rc:
            for k in ("required_amount", "available_amount", "shortfall_amount",
                      "committed_support_amount"):
                v = r.get(k)
                if v is not None:
                    r[k] = float(v)
        rc.sort(key=lambda r: _ts_key(r.get("trade_ts")))
        self.readiness = rc
        self.readiness_ts_keys = [_ts_key(r.get("trade_ts")) for r in rc]

        # --- full-book (no as_of) precomputed readiness rail (whole-book view) ---
        self.readiness_rail_full = _rows(f"""
            SELECT resource_type, currency, total_required_amount, total_available_amount,
                   total_shortfall_amount, total_committed_support,
                   count_shortfall_trades, count_covered_by_support, primary_owner_queue
            FROM {FQ}.vw_readiness_rail
            ORDER BY total_shortfall_amount DESC
        """)

        # --- 60-day daily anomaly series (whole book) — small, load once ---
        self.anomaly_full = _rows(f"""
            SELECT trade_date, observed_failure_rate, prior_mean, prior_stddev,
                   three_sigma_threshold, z_score, detected_spike_flag, detection_status_label
            FROM {FQ}.vw_failure_anomaly
            WHERE trade_date >= date_sub((SELECT max(trade_date) FROM {FQ}.vw_failure_anomaly), 29)
            ORDER BY trade_date
        """)

        # --- per-pod daily failure counts (for the pod-filtered control chart) ---
        # The whole 60-day × 56-pod table (~3,360 rows) loaded once, so a pod-filter
        # click recomputes that pod's control-chart series IN MEMORY instead of a
        # ~1.4s warehouse query. Keyed both by pod_code and source_pod for lookup.
        self.pod_daily = _rows(f"""
            SELECT trade_date, source_pod, pod_code,
                   settlement_count, failed_settlement_count
            FROM {FQ}.pod_daily_failure
        """)
        for r in self.pod_daily:
            r["settlement_count"] = int(r.get("settlement_count") or 0)
            r["failed_settlement_count"] = int(r.get("failed_settlement_count") or 0)
            r["trade_date"] = str(r.get("trade_date"))[:10]

        # --- trade-detail: per-trade checks (recon_results) + break_detail rows ---
        # These drive the row-expand / Trade-Map detail pane. Loading them once and
        # indexing by trade_id turns the detail open from 4 serial warehouse queries
        # (~3-10s) into two dict lookups. FIX messages stay a live query (keyed on a
        # different id, small, and only fetched when a trade actually has FIX data).
        checks = _rows(f"""
            SELECT trade_id, domain_seq, domain, domain_label, status, severity,
                   root_cause, reason_code, break_description, our_value, their_value,
                   suggested_action
            FROM {FQ}.recon_results
        """)
        self.checks_by_trade = {}
        for r in checks:
            self.checks_by_trade.setdefault(r["trade_id"], []).append(r)
        for lst in self.checks_by_trade.values():
            lst.sort(key=lambda r: r.get("domain_seq") or 0)

        bd = _rows(f"""
            SELECT trade_id, domain, field_name, our_value, their_value,
                   tolerance, within_tolerance
            FROM {FQ}.break_detail
        """)
        self.break_detail_by_trade = {}
        for r in bd:
            self.break_detail_by_trade.setdefault(r["trade_id"], []).append(r)

        # trade lookup by id (the summary row, pod already attached, notional float)
        self.trade_by_id = {r["trade_id"]: r for r in self.trades}

        # --- FIX execution reports (NYFIX provenance) — tiny (~1.2k rows / 520
        # orders), so load once and index by order_id → trade-open is fully
        # in-memory, zero warehouse hits. ---
        fix = _rows(f"""
            SELECT order_id, msg_seq_num, exec_id, exec_type, ord_status, symbol, side,
                   order_qty, last_qty, last_px, leaves_qty, cum_qty, avg_px,
                   transact_time, last_mkt, sender_comp_id, target_comp_id
            FROM {FQ}.bronze_fix_execution_reports
        """)
        self.fix_by_order = {}
        for r in fix:
            self.fix_by_order.setdefault(r["order_id"], []).append(r)
        for lst in self.fix_by_order.values():
            lst.sort(key=lambda r: r.get("msg_seq_num") or 0)

        self.loaded_at = time.time()
        self.load_secs = self.loaded_at - t0
        log.info("Snapshot loaded: %d trades, %d readiness, %d check-rows in %.2fs",
                 len(self.trades), len(self.readiness), len(checks), self.load_secs)

    def trades_asof(self, as_of):
        """Trades with trade_ts <= as_of (all trades if as_of falsy). O(log n).
        `as_of` MUST already be a canonical _ts_key (callers use _norm_asof)."""
        if not as_of:
            return self.trades
        # bisect_right on the string key: works because ISO 'YYYY-MM-DDTHH:MM:SS'
        # sorts lexicographically the same as chronologically, and both sides are
        # run through _ts_key so their formats are byte-identical.
        i = bisect.bisect_right(self.trade_ts_keys, as_of)
        return self.trades[:i]

    def readiness_asof(self, as_of):
        if not as_of:
            return self.readiness
        i = bisect.bisect_right(self.readiness_ts_keys, as_of)
        return self.readiness[:i]


def _snapshot():
    """Lazily build (and cache) the in-memory book snapshot."""
    global _SNAP
    if _SNAP is not None:
        return _SNAP
    with _SNAP_LOCK:
        if _SNAP is None:
            _SNAP = _Snapshot()
        return _SNAP


def reload_snapshot():
    """Force a fresh reload from the warehouse (admin). Returns basic stats."""
    global _SNAP
    with _SNAP_LOCK:
        _SNAP = _Snapshot()
        return {"trades": len(_SNAP.trades), "readiness": len(_SNAP.readiness),
                "load_secs": round(_SNAP.load_secs, 2)}


def _norm_asof(as_of):
    """Normalize an as_of to the snapshot's canonical 'YYYY-MM-DDTHH:MM:SS' key
    space (same _ts_key the index uses, so bisect compares like-for-like).
    Accepts 'now' (reads sim clock), an ISO ts (with 'T' or space), or None."""
    as_of = _resolve_as_of(as_of)
    if not as_of:
        return None
    return _ts_key(as_of)


# ---------------- KPIs ----------------
# ---------------- clock scoping ----------------
# The whole dashboard is "as of" a simulated instant. Every panel scopes to the
# trades that have arrived by then (trade_ts <= as_of) over the real 30k book, so
# the view builds up 8am→close and, at close, equals the full end-of-day state.
# (We scope on the 30k trade_recon_summary directly, NOT the 520-row streaming
# demo tables, so the "at close" state matches the true book.)
def _as_of_clause(as_of, col="trade_ts", prefix="AND"):
    """Return (sql, params) fragment scoping `col` to <= as_of, or ('',{}) when
    as_of is falsy/at-or-past close (full book)."""
    if not as_of:
        return "", {}
    return f"{prefix} {col} <= :as_of", {"as_of": as_of}


def _resolve_as_of(as_of):
    """Normalize the as_of arg: an explicit ISO ts passes through; the sentinel
    'now' reads the live sim clock; None/'' means whole book (no scoping).

    STREAMING mode: the recon rows physically ARRIVE over wall-time (the producer
    trickles the book + feeds, the pipeline reconciles continuously), so a row's
    mere presence in the streaming table already means "arrived and reconciled by
    now". Applying `trade_ts <= as_of` on top would double-filter — hiding rows
    that have genuinely materialized just because their (simulated) trade_ts is
    ahead of the app's separate sim clock. So as_of becomes a no-op: show exactly
    what the stream has produced, which grows on its own. Also a no-op for the EOD
    view (a complete closed book — never slice it to a partial day)."""
    if is_streaming():
        return None
    if as_of == "now":
        c = get_sim_clock()
        return c["sim_now_ts"] if c else None
    return as_of or None


# ══════════════════════════════════════════════════════════════════════════════
# LIVE serving — read straight from the Reyden real-time warehouse (no snapshot).
# ══════════════════════════════════════════════════════════════════════════════
# These mirror the snapshot functions' semantics but run SQL against FQ_READ (the
# RT schema) via _rt_query. pod_code / source_pod / pod_strategy are REAL columns
# in the RT tables now (materialized by the pipeline), so filtering is plain SQL.
def _live_filter_sql(as_of, status_filter, asset_filter, search, pod_filter, currency_filter):
    """Build the shared WHERE fragment + params for the trade-scoped panels."""
    where = ["1=1"]
    params = {}
    edc, edp = et_date_clause()      # pin to today's ET trading day (24/7 stream)
    if edc:
        where.append(edc); params.update(edp)
    a = _resolve_as_of(as_of)
    if a:
        where.append("trade_ts <= :as_of"); params["as_of"] = a
    if status_filter and status_filter != "ALL":
        where.append("overall_status = :st"); params["st"] = status_filter
    if asset_filter and asset_filter != "ALL":
        where.append("asset_class = :ac"); params["ac"] = asset_filter
    if currency_filter and currency_filter not in ("ALL", "", None):
        where.append("currency = :cur"); params["cur"] = currency_filter
    if pod_filter and pod_filter != "ALL":
        # match either the code (GMF-07), the full source_pod, or the strategy family
        where.append("(pod_code = :pod OR source_pod = :pod OR pod_strategy = :pod)")
        params["pod"] = str(pod_filter).strip()
    if search:
        where.append("(lower(trade_id) LIKE :s OR lower(ticker) LIKE :s "
                     "OR lower(counterparty_id) LIKE :s OR lower(order_id) LIKE :s)")
        params["s"] = f"%{search.lower().strip()}%"
    return " AND ".join(where), params


def _live_kpis(as_of, status_filter, asset_filter, search, pod_filter, currency_filter):
    wh, params = _live_filter_sql(as_of, status_filter, asset_filter, search, pod_filter, currency_filter)
    r = _rt_query(f"""
        SELECT
          count(*) AS total_trades,
          sum(CASE WHEN overall_status='RECONCILED' THEN 1 ELSE 0 END) AS reconciled,
          sum(CASE WHEN overall_status='BREAK' THEN 1 ELSE 0 END) AS breaks,
          sum(CASE WHEN overall_status='PENDING' THEN 1 ELSE 0 END) AS pending,
          sum(high_sev_count) AS high_sev,
          sum(notional) AS total_notional,
          sum(CASE WHEN overall_status='BREAK' THEN notional ELSE 0 END) AS breaking_notional,
          sum(pass_count) AS pass_checks,
          sum(pass_count + break_count) AS decided_checks
        FROM {summary_tbl()}
        WHERE {wh}
    """, params)
    row = r[0] if r else {}
    def num(k):
        v = row.get(k)
        return float(v) if v is not None else 0.0
    decided = num("decided_checks")
    stp = round(100.0 * num("pass_checks") / decided, 2) if decided else None
    return {
        "total_trades": int(num("total_trades")), "reconciled": int(num("reconciled")),
        "breaks": int(num("breaks")), "pending": int(num("pending")),
        "high_sev": int(num("high_sev")), "total_notional": num("total_notional"),
        "breaking_notional": num("breaking_notional"), "stp_pct": stp,
    }


def get_kpis(as_of=None, status_filter=None, asset_filter=None, search=None,
             pod_filter=None, currency_filter=None):
    """Headline KPIs (the BANs) over the trades arrived by as_of — computed IN
    MEMORY from the book snapshot (was 2 warehouse queries + no cache). STP is
    derived from each trade's own pass/break check counts
    (pass_count / (pass_count+break_count)), which equals the old recon_results
    ratio without a second 270k-row query.

    Accepts the SAME filters as the blotter so every filter drives the headline
    numbers too (status / asset / pod / currency / search), applied over the same
    predicate as get_blotter for consistency."""
    if SERVING_MODE == "live":
        return _live_kpis(as_of, status_filter, asset_filter, search, pod_filter, currency_filter)
    as_of = _norm_asof(as_of)
    trades = _snapshot().trades_asof(as_of)

    # apply the blotter filter predicate (same semantics) so BANs match the table
    st = status_filter if (status_filter and status_filter != "ALL") else None
    ac = asset_filter if (asset_filter and asset_filter != "ALL") else None
    cur = currency_filter if (currency_filter and currency_filter != "ALL") else None
    s = search.lower().strip() if search else None
    pf = str(pod_filter).strip() if (pod_filter and pod_filter != "ALL") else None
    if st or ac or cur or s or pf:
        def keep(r):
            if st and r.get("overall_status") != st:
                return False
            if ac and r.get("asset_class") != ac:
                return False
            if cur and r.get("currency") != cur:
                return False
            if pf and pf not in (r.get("source_pod"), r.get("pod_code"), r.get("pod_strategy")):
                return False
            if s:
                hay = (str(r.get("trade_id") or "") + "\x00" + str(r.get("ticker") or "") + "\x00"
                       + str(r.get("counterparty_id") or "") + "\x00" + str(r.get("order_id") or "")).lower()
                if s not in hay:
                    return False
            return True
        trades = [r for r in trades if keep(r)]

    total = len(trades)
    reconciled = breaks = pending = high_sev = 0
    total_notional = breaking_notional = 0.0
    pass_checks = decided_checks = 0
    for r in trades:
        st = r.get("overall_status")
        if st == "RECONCILED":
            reconciled += 1
        elif st == "BREAK":
            breaks += 1
            breaking_notional += r.get("notional") or 0.0
        elif st == "PENDING":
            pending += 1
        high_sev += int(r.get("high_sev_count") or 0)
        total_notional += r.get("notional") or 0.0
        pc = int(r.get("pass_count") or 0)
        bc = int(r.get("break_count") or 0)
        pass_checks += pc
        decided_checks += pc + bc
    stp_pct = round(100.0 * pass_checks / decided_checks, 2) if decided_checks else None
    return {
        "total_trades": total, "reconciled": reconciled, "breaks": breaks,
        "pending": pending, "high_sev": high_sev,
        "total_notional": total_notional, "breaking_notional": breaking_notional,
        "stp_pct": stp_pct,
    }


# get_kpi_by_domain / get_kpi_by_root_cause were REMOVED (2026-09-29): no endpoint or UI
# read them (the app's per-domain + root-cause KPIs come from get_kpis / _live_kpis over
# the continuous view), and they read the kpi_by_domain / kpi_by_root_cause MVs that have
# now been dropped from the pipeline.


# ---------------- blotter ----------------
def get_blotter(status_filter=None, asset_filter=None, search=None, pod_filter=None,
                currency_filter=None, as_of=None):
    """Blotter rows (newest 1000) matching the filters — computed IN MEMORY from
    the book snapshot (was a warehouse query on every poll, the ~2.3s call that
    gated the whole tick). Pod is a Python-derived sub-pod already attached to
    every snapshot row, so pod filtering is a plain predicate here — no separate
    whole-book scan needed. Snapshot is pre-sorted ASC by trade_ts, so we filter
    then reverse-slice the tail for newest-first."""
    if SERVING_MODE == "live":
        wh, params = _live_filter_sql(as_of, status_filter, asset_filter, search, pod_filter, currency_filter)
        return _rt_query(f"""
            SELECT trade_id, order_id, asset_class, ticker, side, quantity, price, notional,
                   currency, trade_date, trade_ts, settle_date, counterparty_id, account_id,
                   book, trader, custodian_id, venue, overall_status, priority,
                   break_count, high_sev_count, pending_count, pass_count, na_count,
                   breaking_domains, age_days, source_pod, pod_code, pod_strategy,
                   clearing_broker_id, clearing_broker_name
            FROM {summary_tbl()}
            WHERE {wh}
            ORDER BY trade_ts DESC
            LIMIT 1000
        """, params)
    pod_active = bool(pod_filter and pod_filter != "ALL")
    as_of = _norm_asof(as_of)
    trades = _snapshot().trades_asof(as_of)   # already <= as_of, sorted ASC

    st = status_filter if (status_filter and status_filter != "ALL") else None
    ac = asset_filter if (asset_filter and asset_filter != "ALL") else None
    cur = currency_filter if (currency_filter and currency_filter != "ALL") else None
    s = search.lower().strip() if search else None
    pf = str(pod_filter).strip() if pod_active else None

    def keep(r):
        if st and r.get("overall_status") != st:
            return False
        if ac and r.get("asset_class") != ac:
            return False
        if cur and r.get("currency") != cur:
            return False
        if pf and pf not in (r.get("source_pod"), r.get("pod_code"), r.get("pod_strategy")):
            return False
        if s:
            hay = (str(r.get("trade_id") or "") + "\x00" + str(r.get("ticker") or "") + "\x00"
                   + str(r.get("counterparty_id") or "") + "\x00" + str(r.get("order_id") or "")).lower()
            if s not in hay:
                return False
        return True

    # walk newest→oldest, keep the first 1000 matches (matches the old
    # ORDER BY trade_ts DESC LIMIT 1000 exactly, whether or not a pod is active)
    out = []
    for r in reversed(trades):
        if keep(r):
            out.append(r)
            if len(out) >= 1000:
                break
    return out


def get_trade_map(as_of=None):
    """Compact per-trade rows for the Trade Map visualization — ALL trades (no
    limit), only the fields the map needs: id, status, and the group-by
    dimensions (pod/counterparty/currency/asset class). Small payload per row so
    tens of thousands transfer cheaply. Pod is attached in Python. With as_of,
    only trades that have arrived by then (so the map builds up with the clock)."""
    if SERVING_MODE == "live":
        a = _resolve_as_of(as_of)
        scope = "WHERE trade_ts <= :as_of" if a else ""
        params = {"as_of": a} if a else None
        rows = _rt_query(f"""
            SELECT trade_id, overall_status, pod_code, counterparty_id, currency,
                   asset_class, ticker, side, notional, clearing_broker_name
            FROM {summary_tbl()} {scope}
        """, params)
        return [{
            "id": r.get("trade_id"), "st": r.get("overall_status"),
            "pod": r.get("pod_code"), "cp": r.get("counterparty_id"),
            "ccy": r.get("currency"), "ac": r.get("asset_class"),
            "tk": r.get("ticker"), "sd": r.get("side"),
            "nt": float(r["notional"]) if r.get("notional") is not None else None,
            "clr": r.get("clearing_broker_name"),
        } for r in rows]
    as_of = _norm_asof(as_of)
    rows = _snapshot().trades_asof(as_of)   # pod already attached in the snapshot
    # trim to a minimal shape for the wire
    out = []
    for r in rows:
        out.append({
            "id": r.get("trade_id"),
            "st": r.get("overall_status"),          # RECONCILED | PENDING | BREAK
            "pod": r.get("pod_code"),
            "cp": r.get("counterparty_id"),
            "ccy": r.get("currency"),
            "ac": r.get("asset_class"),
            "tk": r.get("ticker"),
            "sd": r.get("side"),
            "nt": r.get("notional"),
        })
    return out


def get_pod_stats(as_of=None):
    """Per-pod break-rate DISTRIBUTION for the ~140-pod outlier view.

    Pulls every trade's (trade_id, book, status, notional, high_sev), assigns each
    to its deterministic sub-pod, and aggregates per pod. Returns:
      {pods:[{pod, pod_code, pod_strategy, trades, breaks, break_rate,
              breaking_notional, high_sev, is_outlier}], mean, stddev, threshold,
       total_pods, total_breaks}
    threshold = mean + 2*stddev of pod break rates (the outlier line the UI draws).
    With as_of, only trades arrived by then (distribution builds up with the clock).
    """
    if SERVING_MODE == "live":
        a = _resolve_as_of(as_of)
        scope = "WHERE trade_ts <= :as_of" if a else ""
        params = {"as_of": a} if a else None
        rows = _rt_query(f"""
            SELECT source_pod, pod_code, pod_strategy,
                   count(*) AS trades,
                   sum(CASE WHEN overall_status='BREAK' THEN 1 ELSE 0 END) AS breaks,
                   sum(CASE WHEN overall_status='BREAK' THEN notional ELSE 0 END) AS breaking_notional,
                   sum(high_sev_count) AS high_sev
            FROM {summary_tbl()} {scope}
            GROUP BY source_pod, pod_code, pod_strategy
        """, params)
        agg = {r["source_pod"]: {
            "pod": r["source_pod"], "pod_code": r["pod_code"], "pod_strategy": r["pod_strategy"],
            "trades": int(r["trades"] or 0), "breaks": int(r["breaks"] or 0),
            "breaking_notional": float(r["breaking_notional"] or 0.0), "high_sev": int(r["high_sev"] or 0),
        } for r in rows}
        return _pod_distribution(agg)
    as_of = _norm_asof(as_of)
    rows = _snapshot().trades_asof(as_of)   # pod already attached, notional already float
    agg = {}
    for r in rows:
        pod = r.get("source_pod")
        a = agg.get(pod)
        if a is None:
            a = agg[pod] = {"pod": pod, "pod_code": r.get("pod_code"),
                            "pod_strategy": r.get("pod_strategy"),
                            "trades": 0, "breaks": 0, "breaking_notional": 0.0, "high_sev": 0}
        a["trades"] += 1
        if r.get("overall_status") == "BREAK":
            a["breaks"] += 1
            a["breaking_notional"] += r.get("notional") or 0.0
        a["high_sev"] += int(r.get("high_sev_count") or 0)

    return _pod_distribution(agg)


def _pod_distribution(agg):
    """Given {pod -> {trades, breaks, breaking_notional, high_sev, pod_code,
    pod_strategy}}, compute break rates + the outlier distribution (mean, stddev,
    +1σ threshold) and return the pod-strip payload. Shared by the EOD and Live
    pod-stats so the stats math can't drift between them."""
    pods = list(agg.values())
    for p in pods:
        p["break_rate"] = (p["breaks"] / p["trades"]) if p["trades"] else 0.0

    # Distribution stats over pods with a meaningful sample only, so a couple of
    # 1-2 trade pods at 100% don't distort the mean/threshold. Tiny pods still
    # appear (with a low_volume flag) but are never flagged as outliers.
    ranked = [p["break_rate"] for p in pods if p["trades"] >= POD_MIN_TRADES] or [0.0]
    n = len(ranked)
    mean = sum(ranked) / n
    var = sum((x - mean) ** 2 for x in ranked) / n
    stddev = var ** 0.5
    # +1σ = "notably above the pack" — the outlier line the UI labels. (2σ is too
    # strict across this many small pods; 1σ surfaces the handful that matter.)
    threshold = mean + stddev
    for p in pods:
        p["low_volume"] = p["trades"] < POD_MIN_TRADES
        p["is_outlier"] = (not p["low_volume"]) and p["break_rate"] > threshold and p["break_rate"] > 0

    pods.sort(key=lambda x: x["break_rate"], reverse=True)
    return {
        "pods": pods,
        "mean": mean, "stddev": stddev, "threshold": threshold,
        "min_trades": POD_MIN_TRADES,
        "total_pods": len(pods),
        "total_breaks": sum(p["breaks"] for p in pods),
    }


# ---------------- per-trade drill-down ----------------
def get_trade(trade_id, conn=None):
    rows = _rows(f"""
        SELECT * FROM {FQ}.trade_recon_summary WHERE trade_id = :tid
    """, {"tid": trade_id}, conn=conn)
    return _attach_pod(rows)[0] if rows else None


def get_trade_checks(trade_id, conn=None):
    """The 8-domain check panel for one trade."""
    return _rows(f"""
        SELECT domain_seq, domain, domain_label, status, severity, root_cause,
               reason_code, break_description, our_value, their_value, suggested_action
        FROM {FQ}.recon_results
        WHERE trade_id = :tid
        ORDER BY domain_seq
    """, {"tid": trade_id}, conn=conn)


# ---- AI next-best-action playbook (static reference: 29 reason codes) ----
# Precomputed once with ai_query (Foundation Model) into break_playbook. It's
# small, static REFERENCE data — not the live trade data — so loading it once
# into memory is appropriate and keeps expands instant.
_playbook = None
_playbook_lock = threading.Lock()


def get_playbook():
    """reason_code -> raw LLM guidance text (## STEPS / ## OWNER / ## SLA / ## EXECUTES_IN)."""
    global _playbook
    with _playbook_lock:
        if _playbook is not None:
            return _playbook
        q = f"SELECT reason_code, guidance FROM {FQ}.break_playbook"
        rows = (_rt_query if SERVING_MODE == "live" else _rows)(q)
        _playbook = {r["reason_code"]: r["guidance"] for r in rows}
        return _playbook


def get_break_detail(trade_id, domain=None, conn=None):
    """Field-level our-value-vs-theirs rows for a trade (optionally one domain)."""
    where = "trade_id = :tid"
    params = {"tid": trade_id}
    if domain:
        where += " AND domain = :dom"
        params["dom"] = domain
    return _rows(f"""
        SELECT domain, field_name, our_value, their_value, tolerance, within_tolerance
        FROM {FQ}.break_detail
        WHERE {where}
        ORDER BY domain, field_name
    """, params, conn=conn)


def _sql_str(s):
    """Escape a python string for safe inline embedding in a SQL string literal.

    Databricks SQL (default, spark.sql.parser.escapedStringLiterals=false) treats
    backslash as an escape char INSIDE string literals, so we must escape BOTH the
    backslash and the quote — and backslash FIRST, or we'd double-escape the ones we
    add. Without this a note/prompt containing '\\' silently corrupts (\\b→backspace,
    \\w→w) and a trailing '\\' before the closing quote escapes it → broken SQL /
    injection. (Prefer bound :params where the API allows; this is for the ai_query
    and INSERT paths that build inline SQL.)"""
    return "'" + str(s).replace("\\", "\\\\").replace("'", "''") + "'"


def _nba_model():
    """The active FM SERVICE name (system.ai.<model>), validated to a safe charset.
    The legacy databricks- pay-per-token endpoints are disabled on this workspace;
    the current path is the Unity Catalog model services under system.ai, so we
    normalize any bare/legacy name to the system.ai.<name> service form."""
    import re
    m = get_ai_model()
    if not m or not re.fullmatch(r'[A-Za-z0-9._-]+', m):
        m = 'system.ai.claude-opus-4-8'
    # normalize: strip a legacy 'databricks-' prefix, ensure 'system.ai.' prefix
    if m.startswith('databricks-'):
        m = m[len('databricks-'):]
    if not m.startswith('system.ai.'):
        m = 'system.ai.' + m
    return m


def _nba_prompt(trade, check, details):
    """Build the hard-constrained NBA prompt from the trade + break facts. Shared
    by the blocking (get_grounded_action) and streaming (stream_grounded_action)
    paths so the wording stays identical."""
    diffs = "; ".join(
        f"{d['field_name']}: ours={d['our_value']} vs theirs={d['their_value']}"
        for d in (details or []) if d.get('their_value') not in (None, d.get('our_value'))
    ) or check.get("break_description", "")
    ac = trade.get("asset_class")
    ac_hint = {
        "SWAP": "This is an OTC derivative. A 'fail' here is a CASH/COLLATERAL settlement or "
                "confirmation/valuation issue, NOT a securities delivery — do NOT mention securities "
                "buy-in, DTC, or CSDR buy-in. Remediation happens with the counterparty and via the "
                "collateral/margin process or the OMS booking.",
        "FX": "This is an FX trade settling via CLS/nostro. A 'fail' is a cash/payment or SSI issue, "
              "NOT a securities buy-in. Do NOT mention securities delivery or CSDR buy-in.",
        "BOND": "Fixed-income security: securities delivery-vs-payment applies; a delivery fail can be "
                "covered by sourcing/borrowing the bond.",
        "EQUITY": "Cash equity: DVP settlement; a delivery fail can be covered by a stock-loan borrow/recall.",
    }.get(ac, "")
    def _num(v):
        try:
            return f"{float(v):,.0f}"
        except (TypeError, ValueError):
            return str(v)
    facts = (
        f"Break: {check.get('reason_code')} ({check.get('domain_label')}). "
        f"Trade: {trade.get('side')} {_num(trade.get('quantity'))} {trade.get('ticker')} "
        f"({ac}), notional {_num(trade.get('notional'))} {trade.get('currency')}, "
        f"counterparty {trade.get('counterparty_id')}, trade date {trade.get('trade_date')}, "
        f"settle date {trade.get('settle_date')}, custodian {trade.get('custodian_id')}. "
        f"Discrepancy: {diffs}."
    )
    return (
        "You are a capital-markets middle-office ops analyst. Write the next-best action for the "
        "SPECIFIC break below, for a colleague who already knows the basics. Rules: "
        "2-3 short imperative sentences. Reference ONLY values that appear in the facts below "
        "(quantity, instrument, counterparty, settle date, the specific field discrepancy). "
        "Name the correct remediation for THIS asset class and the system it happens in. "
        "CRITICAL: do NOT invent any value you were not given — no specific clock times, no dates other "
        "than the settle date shown, no regulation names or deadlines unless clearly implied by the asset "
        "class. If you don't know a specific deadline, say 'before the settlement cutoff' generically. "
        "FORBIDDEN: generic filler ('identify the...', 'investigate the reason', 'collaborate with the team', "
        "'review documentation', 'update the system and notify relevant parties'), and any remediation that "
        "does not fit the asset class. No preamble, no numbered list, no restating the break. Just the concrete actions.\n\n"
        + (ac_hint + "\n\n" if ac_hint else "") + facts
    )


def stream_grounded_action(trade, check, details):
    """Yield the NBA text token-by-token from the FM serving endpoint (stream=true),
    so the UI can render it as it arrives (<1s to first token vs ~4.5s to full text
    on Opus). Uses the OpenAI-compatible SSE the Databricks FM endpoints emit. On
    any failure yields nothing (the caller shows the non-stream fallback)."""
    import json as _j
    import urllib.request
    prompt = _nba_prompt(trade, check, details)
    model = _nba_model()
    cfg = Config()   # same auth the SQL connection uses (OAuth SP in the App)
    host = cfg.host.rstrip("/")
    # cfg.authenticate() returns the request auth headers (e.g. {"Authorization": ...})
    auth_headers = cfg.authenticate()
    headers = {"Content-Type": "application/json"}
    headers.update(auth_headers)
    # NB: no temperature — some FM endpoints (Claude Opus via Bedrock) reject it.
    # Unity Gateway OpenAI-compatible streaming API (system.ai model SERVICES —
    # the current, non-legacy path; the old /serving-endpoints/<name>/invocations
    # route was the legacy pay-per-token path and 404s for system.ai services).
    body = _j.dumps({
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": 220, "stream": True,
    }).encode()
    req = urllib.request.Request(
        f"{host}/ai-gateway/mlflow/v1/chat/completions",
        data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as resp:
        for raw in resp:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            payload = line[5:].strip()
            if payload == "[DONE]":
                break
            try:
                obj = _j.loads(payload)
                delta = obj.get("choices", [{}])[0].get("delta", {}).get("content")
                if delta:
                    yield delta
            except Exception:
                continue


def get_grounded_action(trade, check, details):
    """Generate a TERSE, DATA-GROUNDED next-best action for THIS specific break,
    via a hard-constrained Foundation Model call (ai_query on the standard warehouse).
    The blocking twin of stream_grounded_action, and its fallback: same prompt, built
    by _nba_prompt, which formats the trade's numbers whether they arrive as numbers
    or, from Lakehouse//RT's JSON results, as strings.

    Returns the recommendation string, or None on failure (caller falls back)."""
    prompt = _nba_prompt(trade, check, details)
    try:
        # _nba_model() returns the system.ai.<name> SERVICE form (the legacy databricks-
        # pay-per-token endpoints are disabled). ai_query accepts the qualified name.
        rows = _rows(
            "SELECT ai_query('" + _nba_model() + "', " + _sql_str(prompt) + ") AS a")
        text = (rows[0]["a"] or "").strip() if rows else ""
        return _scrub_filler(text) or None
    except Exception as e:
        log.warning("next-best action (blocking) failed: %s", e)
        return None


def _scrub_filler(text):
    """Belt-and-suspenders: the model sometimes ignores the negative constraints,
    so drop sentences that open with known filler verbs ('Investigate the...',
    'Identify the...', etc.) as long as something concrete remains."""
    import re
    if not text:
        return text
    bad = re.compile(
        r'^\s*(investigate|identify|review|collaborate|determine|analyze|ensure|verify that|'
        r'check whether|confirm that all|notify (all|the) relevant)\b', re.I)
    sents = re.split(r'(?<=[.])\s+', text)
    kept = [s for s in sents if s.strip() and not bad.match(s)]
    return " ".join(kept).strip() if kept else text


# ============================================================
# Remediation round-trip: operator marks a break remediated in the app → we append a
# remediation EVENT to the raw table (via the STANDARD warehouse — Reyden is read-only)
# → the streaming pipeline ingests it into `remediations` → the continuous serving view
# treats that domain as cleared. The app shows "Remediating…" from the click until the
# event has bubbled through the pipeline (a real, visible round-trip), then the domain
# flips to REMEDIATED. Resolution time is captured for MTTR.
STREAM_SCHEMA = os.getenv("RECON_STREAM_SCHEMA", "mo_recon_stream")
REM_RAW = f"{CATALOG}.{STREAM_SCHEMA}.remediation_events_raw"
# resolution kinds the operator can pick (the AI-prefilled note is free text on top)
REMEDIATION_KINDS = ["re-affirmed", "book-amended", "counterparty-confirmed", "manual-match"]


def suggest_remediation_reason(trade_id, domain, order_id=None):
    """AI-prefill for the remediation note: a ONE-LINE, data-grounded resolution the
    operator can accept or edit. Reuses the NBA facts (real economics + field diff)
    but asks for a past/imperative RESOLUTION statement, not investigative advice —
    e.g. 'Re-affirmed price 714.85 with CP14; booking corrected to match confirmation.'
    Returns {reason, kind} (kind = best-guess resolution_kind for the picker)."""
    bundle = get_trade_bundle(trade_id, order_id)
    trade = bundle.get("trade") or {}
    checks = bundle.get("checks") or []
    check = next((c for c in checks if (c.get("domain") or "") == domain), None) or {}
    details = bundle.get("break_detail") or []
    # infer a default kind from the domain (settlement/nostro → re-affirm; qty → amend)
    kind = {"internal_frontback": "book-amended", "position": "book-amended",
            "nyfix_confirmation": "counterparty-confirmed",
            "margin_collateral": "counterparty-confirmed"}.get(domain, "re-affirmed")
    diffs = "; ".join(
        f"{d.get('field_name')}: ours={d.get('our_value')} vs theirs={d.get('their_value')}"
        for d in details if d.get('their_value') not in (None, d.get('our_value'))
    ) or check.get("break_description", "")
    # fall back to the check's own our/their if break_detail is empty
    if not diffs and check.get("our_value"):
        diffs = f"{check.get('field_name')}: ours={check.get('our_value')} vs theirs={check.get('their_value')}"
    facts = (
        f"Break: {check.get('domain_label') or domain}. "
        f"Trade: {trade.get('side')} {trade.get('ticker')} ({trade.get('asset_class')}), "
        f"counterparty {trade.get('counterparty_id')}. Discrepancy: {diffs}."
    )
    prompt = (
        "You are a middle-office ops analyst CLOSING OUT a reconciliation break. Write ONE short "
        "past-tense sentence (max ~18 words) stating how it was resolved, naming the concrete field "
        "value and counterparty from the facts. Example style: 'Re-affirmed price 714.85 with CP14; "
        "amended the book to match the confirmation.' Reference ONLY values in the facts. No preamble, "
        "no advice, no restating the break as a question. Just the resolution.\n\n" + facts
    )
    reason = None
    try:
        rows = _rows("SELECT ai_query('" + _nba_model() + "', " + _sql_str(prompt) + ") AS a")
        reason = (rows[0]["a"] or "").strip() if rows else None
    except Exception as e:
        log.warning("remediation reason suggest failed (non-fatal): %s", e)
    if not reason:   # deterministic fallback so the box is never empty
        fld = check.get("field_name") or "the disputed value"
        cp = trade.get("counterparty_id") or "the counterparty"
        reason = f"Re-affirmed {fld} with {cp}; booking corrected to match."
    return {"reason": reason, "kind": kind}


def remediate_break(trade_id, domain, note=None, kind=None, remediated_by=None):
    """Append a remediation event so the pipeline clears this break. Writes to the raw
    events table via the STANDARD warehouse (Reyden rejects writes). The event carries
    event_ts = now (ET) so it lands on today's trading day and the streaming table
    ingests it immediately. Also records the human case-state in Lakebase (best-effort).
    Returns {ok, event_id, remediated_ts}."""
    import uuid as _uuid4
    if kind and kind not in REMEDIATION_KINDS:
        kind = None
    kind = kind or "re-affirmed"
    note = (note or "").strip() or "Remediated by operator."
    who = (remediated_by or "").strip() or "ops.analyst"
    event_id = str(_uuid4.uuid4())
    # event_ts on today's ET wall-clock so it's on the current trading day the view scopes to
    ts = _dt0.datetime.now(_ET).strftime("%Y-%m-%d %H:%M:%S")
    # BOUND PARAMETERS, not inline _sql_str: `note` is free operator text (apostrophes,
    # backslashes, quotes) — binding sidesteps SQL-literal escaping entirely and is
    # injection-proof by construction. The databricks-sql connector binds :name params.
    _rows(
        f"INSERT INTO {REM_RAW} (event_id, trade_id, domain, resolution_kind, note, remediated_by, event_ts) "
        f"VALUES (:event_id, :trade_id, :domain, :kind, :note, :who, to_timestamp(:ts))",
        {"event_id": event_id, "trade_id": trade_id, "domain": domain,
         "kind": kind, "note": note, "who": who, "ts": ts})
    # mirror into the Lakebase workflow as a closed case (best-effort — never fatal)
    if LAKEBASE_CONFIGURED:
        try:
            update_workflow(trade_id, domain, status="re-matched", owner=who, note=note)
        except Exception as e:
            log.warning("workflow mirror on remediate failed (non-fatal): %s", e)
    return {"ok": True, "event_id": event_id, "remediated_ts": ts, "kind": kind, "note": note}


def get_remediations_for_trade(trade_id):
    """Which of a trade's domains have a remediation that has ALREADY bubbled through
    the pipeline (present in the `remediations` streaming table). The UI uses this to
    render a domain as REMEDIATED ✓ (vs the transient 'Remediating…' it shows locally
    from the click until the event lands). Reads Reyden. Returns {domain: {...}}."""
    if SERVING_MODE != "live" or not STREAMING_RECON:
        return {}
    try:
        # Date-scope to TODAY (ET). trade_ids replay daily over the same fixed book, so
        # an un-scoped read would surface YESTERDAY's remediation for the same trade+
        # domain and render today's fresh break as already-remediated. Mirrors the
        # date scope in trade_recon_summary_live's `rem` CTE.
        rows = _rt_query(
            f"SELECT domain, max(remediated_ts) AS remediated_ts, "
            f"max_by(resolution_kind, remediated_ts) AS resolution_kind, "
            f"max_by(note, remediated_ts) AS note "
            f"FROM {FQ_READ}.remediations "
            f"WHERE trade_id = :tid AND to_date(remediated_ts) = :et_date GROUP BY domain",
            {"tid": trade_id, "et_date": et_today()})
    except Exception as e:
        log.warning("remediations read failed (non-fatal): %s", e)
        return {}
    return {r["domain"]: r for r in rows}


def get_fix_messages(order_id, conn=None):
    """Raw NYFIX FIX ExecutionReports behind a trade (audit / provenance view)."""
    return _rows(f"""
        SELECT msg_seq_num, exec_id, exec_type, ord_status, symbol, side,
               order_qty, last_qty, last_px, leaves_qty, cum_qty, avg_px,
               transact_time, last_mkt, sender_comp_id, target_comp_id
        FROM {FQ}.bronze_fix_execution_reports
        WHERE order_id = :oid
        ORDER BY msg_seq_num
    """, {"oid": order_id}, conn=conn)


def _pad_checks_to_all_domains(checks, trade_id):
    """Ensure the checks list covers all 8 recon domains. recon_results only carries
    checks whose feed has ARRIVED, so a still-reconciling trade has <8 rows. We insert
    a PENDING placeholder for each absent domain (in domain_seq order) so the expanded
    view reads as "8 checks, some awaiting" instead of "some checks mysteriously
    missing". Placeholders carry a description of what feed is still outstanding."""
    present = {(c.get("domain") or "").strip() for c in checks}
    padded = list(checks)
    for seq, dom, label in DOMAINS:
        if dom in present:
            continue
        padded.append({
            "trade_id": trade_id, "domain_seq": seq, "domain": dom, "domain_label": label,
            "status": "PENDING", "severity": "NONE", "root_cause": "", "reason_code": "",
            "break_description": f"Awaiting {label} feed — not yet affirmed",
            "our_value": "", "their_value": "", "suggested_action": "",
        })
    # _rt_query returns domain_seq as a STRING (JSON_ARRAY), padded placeholders use
    # ints — coerce so the sort never compares str vs int.
    def _seq(c):
        try: return int(c.get("domain_seq") or 0)
        except (TypeError, ValueError): return 0
    padded.sort(key=_seq)
    return padded


def get_trade_bundle(trade_id, order_id=None):
    """Everything a row-expand / Trade-Map detail needs: {trade, checks,
    break_detail, fix_messages}.

    In LIVE mode all four parts are read from Reyden (three small point-queries by
    trade_id + one by order_id); in snapshot mode they're dict lookups.
    """
    if SERVING_MODE == "live":
        trade_rows = _rt_query(f"SELECT * FROM {summary_tbl()} WHERE trade_id = :tid", {"tid": trade_id})
        trade = trade_rows[0] if trade_rows else None
        # DATE-SCOPE to the latest trading day in STREAMING mode. recon_results is an
        # append table that accumulates every day (until a cleanup job prunes it), so
        # the same trade_id has one row per domain PER DAY. Without this scope the detail
        # returns 8×N rows (N = days retained), _pad sees every domain "present" from
        # stale days, and the expanded view shows duplicated/jumbled checks with the real
        # break lost among them. Mirrors trade_recon_summary_live's latest_day CTE. EOD
        # is a single-day frozen snapshot, so it needs no scope.
        _day_scope = (f" AND to_date(trade_ts) = (SELECT max(to_date(trade_ts)) FROM {read_tbl('recon_results')})"
                      if is_streaming() and _VIEW.get() != "eod" else "")
        # The frozen EOD snapshot predates the streaming pipeline's numeric/field columns;
        # its field-level detail comes from break_detail instead.
        _num_cols = ("our_num, their_num, field_name" if _VIEW.get() != "eod" else
                     "CAST(NULL AS DOUBLE) AS our_num, CAST(NULL AS DOUBLE) AS their_num, "
                     "CAST(NULL AS STRING) AS field_name")
        checks = _rt_query(f"""SELECT trade_id, domain_seq, domain, domain_label, status, severity,
            root_cause, reason_code, break_description, our_value, their_value, suggested_action,
            {_num_cols}
            FROM {read_tbl('recon_results')} WHERE trade_id = :tid{_day_scope} ORDER BY domain_seq""", {"tid": trade_id})
        # PAD to all 8 domains: recon_results only holds checks that have ARRIVED, so a
        # mid-reconciliation trade returns <8 rows — which reads as "missing/broken"
        # data rather than "in progress". Insert a PENDING placeholder for each domain
        # whose feed hasn't affirmed yet, so the expanded view always shows 8 checks
        # with the un-arrived ones clearly "Awaiting feed".
        checks = _pad_checks_to_all_domains(checks, trade_id)
        bd = _rt_query(f"""SELECT trade_id, domain, field_name, our_value, their_value, tolerance, within_tolerance
            FROM {hist_tbl('break_detail')} WHERE trade_id = :tid""", {"tid": trade_id})
        oid = order_id or (trade.get("order_id") if trade else None)
        # FIX reports aren't in the RT schema (different id space, not pipeline
        # output); best-effort read from the original schema, never fatal.
        fix_msgs = []
        if oid:
            try:
                fix_msgs = _rt_query(f"""SELECT msg_seq_num, exec_id, exec_type, ord_status, symbol, side,
                    order_qty, last_qty, last_px, leaves_qty, cum_qty, avg_px, transact_time,
                    last_mkt, sender_comp_id, target_comp_id
                    FROM {FQ}.bronze_fix_execution_reports WHERE order_id = :oid ORDER BY msg_seq_num""", {"oid": oid})
            except Exception as e:
                log.warning("fix read failed (non-fatal): %s", e)
        return {"trade": trade, "checks": checks, "break_detail": bd, "fix_messages": fix_msgs}

    snap = _snapshot()
    trade = snap.trade_by_id.get(trade_id)
    checks = snap.checks_by_trade.get(trade_id, [])
    bd = snap.break_detail_by_trade.get(trade_id, [])
    oid = order_id or (trade.get("order_id") if trade else None)
    fix_msgs = snap.fix_by_order.get(oid, []) if oid else []
    return {"trade": trade, "checks": checks, "break_detail": bd, "fix_messages": fix_msgs}


# ============================================================
# Lakebase break-workflow (LIVE case state — read/write Postgres)
# ============================================================
# Lakebase auth = a short-lived (1h) OAuth token used as the Postgres password.
# The app is long-running, so we cache a psycopg connection and transparently
# re-mint the token + reconnect when it ages out. All reads/writes are LIVE.
import uuid as _uuid
import json as _json
import datetime as _dt

_pg_conn = None
_pg_born = 0.0
_pg_user = None
_pg_lock = threading.Lock()
_PG_TTL = 45 * 60  # refresh well inside the 1h token life


_lakebase_host_v = {"v": LAKEBASE_HOST}


def _lakebase_host():
    """The instance's Postgres host: LAKEBASE_HOST if set, else what bootstrap recorded."""
    if not _lakebase_host_v["v"]:
        rows = _rt_query(f"SELECT v FROM {CATALOG}.{RT_SCHEMA}.app_config WHERE k = 'lakebase_host'")
        _lakebase_host_v["v"] = rows[0]["v"] if rows and rows[0].get("v") else ""
    if not _lakebase_host_v["v"]:
        raise RuntimeError("Lakebase host unknown; run the bootstrap job")
    return _lakebase_host_v["v"]


_PG_SCHEMA = "mo_recon"   # the app's own schema on a Lakebase Autoscaling database


def _ensure_workflow_table(conn):
    """Create the app's schema and break_workflow table if they're missing. Autoscaling
    only: the app's role has CREATE on the database, so it owns both and needs no grants."""
    ddl = open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                            "scripts", "lakebase_break_workflow.sql")).read()
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {_PG_SCHEMA}")
    conn.execute(ddl)
    conn.commit()


def _pg_connect():
    import psycopg
    # Lakebase Autoscaling, attached as the app's postgres resource: the platform injects
    # PGHOST/PGUSER/PGDATABASE, and the password is a short-lived OAuth token minted for
    # the endpoint.
    if LAKEBASE_ENDPOINT:
        from databricks.sdk import WorkspaceClient
        token = WorkspaceClient().api_client.do(
            "POST", "/api/2.0/postgres/credentials", body={"endpoint": LAKEBASE_ENDPOINT})["token"]
        conn = psycopg.connect(
            host=os.environ["PGHOST"], port=os.getenv("PGPORT", "5432"),
            dbname=os.getenv("PGDATABASE", "databricks_postgres"), user=os.environ["PGUSER"],
            password=token, sslmode="require", connect_timeout=15,
            options=f"-c search_path={_PG_SCHEMA}")
        _ensure_workflow_table(conn)
        return conn
    # Local runs: a static password in PGPASSWORD.
    if os.getenv("PGHOST") and os.getenv("PGPASSWORD"):
        return psycopg.connect(
            host=os.environ["PGHOST"],
            dbname=os.getenv("PGDATABASE", LAKEBASE_DB),
            user=os.environ["PGUSER"],
            password=os.environ["PGPASSWORD"],
            port=os.getenv("PGPORT", "5432"),
            sslmode="require", connect_timeout=15)
    # Fallback (local / not-attached): mint a short-lived OAuth token as password.
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    cred = w.database.generate_database_credential(
        request_id=str(_uuid.uuid4()), instance_names=[LAKEBASE_INSTANCE])
    global _pg_user
    if _pg_user is None:
        try:
            _pg_user = w.current_user.me().user_name
        except Exception:
            _pg_user = os.getenv("DATABRICKS_CLIENT_ID", "")
    return psycopg.connect(
        host=_lakebase_host(), port=5432, dbname=LAKEBASE_DB,
        user=_pg_user, password=cred.token, sslmode="require", connect_timeout=15)


def _pg():
    """Return a live psycopg connection, re-minting the token/conn on TTL or error."""
    global _pg_conn, _pg_born
    with _pg_lock:
        now = time.time()
        if _pg_conn is not None and (now - _pg_born) < _PG_TTL and _pg_conn.closed == 0:
            return _pg_conn
        try:
            if _pg_conn is not None:
                _pg_conn.close()
        except Exception:
            pass
        _pg_conn = _pg_connect()
        _pg_born = now
        return _pg_conn


def _pg_exec(query, params=None, fetch=False):
    """Run one statement with a single retry on a stale/broken connection."""
    global _pg_conn
    if not LAKEBASE_CONFIGURED:
        raise RuntimeError("Lakebase is not configured for this deployment")
    for attempt in (1, 2):
        try:
            conn = _pg()
            with conn.cursor() as cur:
                cur.execute(query, params or ())
                if fetch:
                    cols = [d[0] for d in cur.description]
                    rows = [dict(zip(cols, r)) for r in cur.fetchall()]
                    conn.commit()
                    return rows
                conn.commit()
                return None
        except Exception:
            with _pg_lock:  # force a fresh connection next call
                try:
                    if _pg_conn is not None:
                        _pg_conn.close()
                except Exception:
                    pass
                _pg_conn = None
            if attempt == 2:
                raise


def _workflow_row(trade_id, domain):
    rows = _pg_exec(
        "SELECT trade_id, domain, status, owner, priority, resolution_note, status_history, "
        "updated_at, ((updated_at AT TIME ZONE 'America/New_York')::date)::text AS et_day "
        "FROM break_workflow WHERE trade_id=%s AND domain=%s",
        (trade_id, domain), fetch=True)
    return rows[0] if rows else None


def get_workflow(trade_id, domain):
    """Today's case state for one break, or None. Trade ids replay daily over the same
    book, so a row last touched on an earlier ET day belongs to an earlier copy of the
    trade and reads as no case yet (the UI shows it as open)."""
    r = _workflow_row(trade_id, domain)
    if not r or r.pop("et_day", None) != et_today():
        return None
    return r


def update_workflow(trade_id, domain, status=None, owner=None, note=None):
    """Advance a break's case state LIVE. Appends to today's status_history; a row left
    over from an earlier day starts a fresh case."""
    raw = _workflow_row(trade_id, domain)
    cur = raw if raw and raw.get("et_day") == et_today() else None
    hist = []
    if cur and cur.get("status_history"):
        h = cur["status_history"]
        hist = h if isinstance(h, list) else _json.loads(h)
    entry = {"status": status or (cur["status"] if cur else "open"),
             "ts": _dt.datetime.utcnow().isoformat() + "Z"}
    if owner:
        entry["owner"] = owner
    if note:
        entry["note"] = note
    hist.append(entry)
    if cur:
        _pg_exec(
            "UPDATE break_workflow SET "
            "status=COALESCE(%s,status), owner=COALESCE(%s,owner), "
            "resolution_note=COALESCE(%s,resolution_note), "
            "status_history=%s::jsonb, updated_at=now() "
            "WHERE trade_id=%s AND domain=%s",
            (status, owner, note, _json.dumps(hist), trade_id, domain))
    elif raw:
        _pg_exec(
            "UPDATE break_workflow SET status=COALESCE(%s,'open'), owner=%s, resolution_note=%s, "
            "status_history=%s::jsonb, updated_at=now() WHERE trade_id=%s AND domain=%s",
            (status, owner, note, _json.dumps(hist), trade_id, domain))
    else:
        _pg_exec(
            "INSERT INTO break_workflow (trade_id, domain, status, owner, resolution_note, status_history) "
            "VALUES (%s,%s,COALESCE(%s,'open'),%s,%s,%s::jsonb)",
            (trade_id, domain, status, owner, note, _json.dumps(hist)))
    return get_workflow(trade_id, domain)


def get_workflow_counts():
    """Live count of breaks by workflow status (for a queue summary)."""
    rows = _pg_exec("SELECT status, count(*) n FROM break_workflow GROUP BY status", fetch=True)
    return {r["status"]: r["n"] for r in rows}


# ============================================================
# Operations Intelligence: anomaly detection + readiness
# ============================================================
def get_anomaly_series(pod_filter=None, as_of=None):
    """Daily failure-rate control-chart data (last ~30 sessions) from the 3-sigma
    anomaly view, oldest->newest. With `pod_filter` (a source_pod, pod_code, or
    strategy family), returns that pod's own per-pod daily series from
    vw_pod_failure_anomaly instead of the whole book — so the chart filters by pod.

    With `as_of` (clock-driven), the LAST point (today, 2026-09-11) is overridden
    with the INTRADAY failure rate computed from the trades that have arrived by
    now — so the current day's dot ticks up as the session builds, while the prior
    59 days stay as the historical control chart. (Whole-book path only.)

    In LIVE mode the 60-day history + per-pod series are read from Reyden (small,
    static — cached for the process); the intraday override queries Reyden live."""
    # data sources differ by serving mode; the window math below is identical
    if SERVING_MODE == "live":
        pod_daily = _live_pod_daily()
        anomaly_full = _live_anomaly_full()
        def _intraday_break_rate(as_of_key):
            # STREAMING: the whole summary table already == "trades arrived so far"
            # (the producer trickles them in), so drop the time predicate and rate
            # the full live table — today's dot then ticks up as breaks accrue.
            scope = "" if is_streaming() else "WHERE trade_ts <= :as_of"
            params = {} if is_streaming() else {"as_of": as_of_key}
            r = _rt_query(f"""
                SELECT round(100.0 * count(DISTINCT CASE WHEN overall_status='BREAK' THEN trade_id END)
                       / nullif(count(*),0), 2) AS rate
                FROM {summary_tbl()} {scope}
            """, params)
            return (r[0].get("rate") if r else None)
    else:
        pod_daily = _snapshot().pod_daily
        anomaly_full = _snapshot().anomaly_full
        def _intraday_break_rate(as_of_key):
            trades = _snapshot().trades_asof(as_of_key)
            n = len(trades)
            brk = sum(1 for r in trades if r.get("overall_status") == "BREAK")
            return round(100.0 * brk / n, 2) if n else None

    if pod_filter and pod_filter not in ("ALL", ""):
        # In-memory per-pod control chart (was a ~1.4s warehouse query — the last
        # panel gating a pod-filter click). Replicates the old SQL exactly: aggregate
        # the pod's daily settlement/failure counts, rate = fc/sc*100, then a trailing
        # 40-day window (rows 1..40 PRECEDING, excluding the current day) mean + 3σ.
        pf = str(pod_filter).strip()
        import re as _re
        m = _re.search(r'([A-Z]{2,5}-\d{1,3})\s*$', pf)
        code = m.group(1) if m else pf
        # match pod_code, the raw source_pod, or a family substring (same predicate
        # the SQL used: pod_code=code OR source_pod=code OR source_pod=pf OR LIKE %pf%)
        by_day = {}
        for r in pod_daily:
            sp, pc = r.get("source_pod") or "", r.get("pod_code") or ""
            if pc == code or sp == code or sp == pf or (pf and pf in sp):
                d = r["trade_date"]
                agg = by_day.get(d)
                if agg is None:
                    agg = by_day[d] = [0, 0]   # [sc, fc]
                agg[0] += r["settlement_count"]
                agg[1] += r["failed_settlement_count"]
        if not by_day:
            return []
        days = sorted(by_day)
        rates = []
        for d in days:
            sc, fc = by_day[d]
            rates.append((fc / sc * 100.0) if sc else 0.0)
        # trailing-window mean + sample stddev over the prior 40 points (excl current)
        out = []
        for i, d in enumerate(days):
            window = rates[max(0, i - 40):i]     # rows 1..40 PRECEDING
            n = len(window)
            if n >= 2:
                mean = sum(window) / n
                var = sum((x - mean) ** 2 for x in window) / (n - 1)   # sample (stddev_samp)
                sd = var ** 0.5
                thr = mean + 3 * sd
            elif n == 1:
                mean, sd, thr = window[0], None, None
            else:
                mean = sd = thr = None
            r = rates[i]
            out.append({
                "trade_date": d,
                "observed_failure_rate": r,
                "prior_mean": mean,
                "prior_stddev": sd,
                "three_sigma_threshold": thr,
                "z_score": None,
                "detected_spike_flag": bool(thr is not None and r > thr),
                "detection_status_label": None,
            })
        # last 30 for the chart window
        return out[-30:]
    # whole-book 60-day series (loaded once). Copy so the intraday override never
    # mutates the cached rows.
    as_of_key = _norm_asof(as_of)
    series = [dict(r) for r in anomaly_full]
    # RE-STAMP the series to end TODAY — LIVE streaming view ONLY, never EOD. The static
    # history was generated once (ends 2026-09-11) and never advanced, so the live control
    # chart would carry a 2+ week-stale tail — wrong on a demo that tracks the real ET
    # clock. Shift the whole window forward, contiguous (one day back per point), so it
    # ends today. NOT for EOD: that tab is a frozen end-of-day snapshot dated to its own
    # snapshot day (…_eod_20260911) — its trend must end on the snapshot date, not today.
    # (is_streaming() is true for BOTH live and EOD, so gate explicitly on the view.)
    if STREAMING_RECON and _VIEW.get() != "eod" and series:
        import datetime as _d
        today = _dt0.datetime.now(_ET).date()
        n = len(series)
        for i, pt in enumerate(series):
            pt["trade_date"] = (today - _d.timedelta(days=(n - 1 - i))).strftime("%Y-%m-%d")
    # Override the last (today's) point with the live intraday rate over trades seen so
    # far — LIVE streaming or a legacy as_of slice, NOT the frozen EOD snapshot (whose
    # control chart stays exactly as captured at end-of-day).
    if (as_of_key or (STREAMING_RECON and _VIEW.get() != "eod")) and series:
        rate = _intraday_break_rate(as_of_key)
        if rate is not None:
            rate = float(rate)
            last = series[-1]
            last["observed_failure_rate"] = rate
            thr = last.get("three_sigma_threshold")
            last["detected_spike_flag"] = bool(thr is not None and rate > float(thr))
    return series


def get_anomaly_today():
    """The most-recent day's anomaly stats (for the KPI tiles)."""
    rows = _rows(f"""
        SELECT trade_date, observed_failure_rate, z_score, three_sigma_threshold,
               detected_spike_flag, detection_status_label
        FROM {FQ}.vw_failure_anomaly ORDER BY trade_date DESC LIMIT 1
    """)
    return rows[0] if rows else None


def get_readiness_rail(pod_filter=None, as_of=None):
    """Funding & inventory readiness aggregated by resource_type + currency —
    only cells with a shortfall or a required amount, worst first.

    Fast path (no pod filter, no as_of): the pre-aggregated whole-book view.
    Otherwise RE-SCOPED per-trade: join fact_readiness_check to trade_recon_summary
    (for book + trade_ts), derive each trade's sub-pod, keep the trades that match
    the pod filter and/or have arrived by as_of, and re-aggregate. This is why the
    rail actually CHANGES on a pod filter (every pod trades both USD+EUR, so
    dimming was a no-op) and builds up with the clock."""
    pod_active = bool(pod_filter and pod_filter not in ("ALL", ""))

    if SERVING_MODE == "live":
        a = _resolve_as_of(as_of)
        wh = ["1=1"]; params = {}
        if a:
            wh.append("t.trade_ts <= :as_of"); params["as_of"] = a
        if pod_active:
            wh.append("(t.pod_code = :pod OR t.source_pod = :pod OR t.pod_strategy = :pod)")
            params["pod"] = str(pod_filter).strip()
        # Group by resource_type only → the clean 5-bar rail (the book spans several
        # currencies now, so grouping by resource+currency would give ~27 bars).
        # A representative currency + the currency count are reported per resource.
        rows = _rt_query(f"""
            SELECT f.resource_type,
                   max_by(f.currency, f.required_amount) AS currency,
                   sum(f.required_amount)  AS total_required_amount,
                   sum(f.available_amount) AS total_available_amount,
                   sum(f.shortfall_amount) AS total_shortfall_amount,
                   sum(f.committed_support_amount) AS total_committed_support,
                   sum(CASE WHEN f.readiness_status='SHORTFALL' THEN 1 ELSE 0 END) AS count_shortfall_trades,
                   sum(CASE WHEN f.committed_support_amount>0 THEN 1 ELSE 0 END) AS count_covered_by_support,
                   max(f.owner_queue) AS primary_owner_queue
            FROM {hist_tbl('fact_readiness_check')} f
            JOIN {summary_tbl()} t USING (trade_id)
            WHERE {' AND '.join(wh)}
            GROUP BY f.resource_type
            ORDER BY total_shortfall_amount DESC
        """, params)
        # coerce numeric strings → float for the wire
        for r in rows:
            for k in ("total_required_amount", "total_available_amount", "total_shortfall_amount", "total_committed_support"):
                r[k] = float(r[k]) if r.get(k) is not None else 0.0
            for k in ("count_shortfall_trades", "count_covered_by_support"):
                r[k] = int(r[k]) if r.get(k) is not None else 0
        return rows

    as_of = _norm_asof(as_of)

    # Fast path: whole book, no scoping → the pre-aggregated view, loaded once.
    if not pod_active and not as_of:
        return list(_snapshot().readiness_rail_full)

    # Scoped path: re-aggregate the readiness rows (pod attached, ts-indexed) in
    # memory. readiness_asof() already restricts to trades arrived by as_of.
    rows = _snapshot().readiness_asof(as_of)
    if pod_active:
        pf = str(pod_filter).strip()
        rows = [r for r in rows
                if pf in (r.get("source_pod"), r.get("pod_code"), r.get("pod_strategy"))]
    agg = {}
    for r in rows:
        k = (r.get("resource_type"), r.get("currency"))
        a = agg.get(k)
        if a is None:
            a = agg[k] = {"resource_type": k[0], "currency": k[1],
                          "total_required_amount": 0.0, "total_available_amount": 0.0,
                          "total_shortfall_amount": 0.0, "total_committed_support": 0.0,
                          "count_shortfall_trades": 0, "count_covered_by_support": 0,
                          "primary_owner_queue": r.get("owner_queue")}
        a["total_required_amount"] += r.get("required_amount") or 0.0
        a["total_available_amount"] += r.get("available_amount") or 0.0
        a["total_shortfall_amount"] += r.get("shortfall_amount") or 0.0
        a["total_committed_support"] += r.get("committed_support_amount") or 0.0
        if r.get("readiness_status") == "SHORTFALL":
            a["count_shortfall_trades"] += 1
        if (r.get("committed_support_amount") or 0.0) > 0:
            a["count_covered_by_support"] += 1
    return sorted(agg.values(), key=lambda x: x["total_shortfall_amount"], reverse=True)


def get_trade_readiness(trade_id):
    """Per-trade readiness rollup for the 9th 'Settlement Readiness' check. Live reads go
    through the Lakehouse//RT warehouse like every other read the app makes."""
    q = (f"SELECT trade_id, overall_readiness_status, total_shortfall_amount, "
         f"primary_owner_queue, readiness_label FROM {FQ}.vw_trade_readiness WHERE trade_id = :tid")
    rows = (_rt_query if SERVING_MODE == "live" else _rows)(q, {"tid": trade_id})
    return rows[0] if rows else None


def get_readiness_detail(trade_id):
    """Per-resource readiness rows for a trade (drill-down under the check)."""
    return _rows(f"""
        SELECT resource_type, currency, required_amount, available_amount,
               committed_support_amount, shortfall_amount, readiness_status,
               resource_source, cure_action, owner_queue, met_cutoff_flag
        FROM {FQ}.fact_readiness_check WHERE trade_id = :tid
        ORDER BY resource_type
    """, {"tid": trade_id})


def get_netting_summary():
    """Per-broker netting summary (top by benefit) + overall headline."""
    try:
        rows = _rows(f"""
            SELECT clearing_broker_name, total_member_settlement_count,
                   total_gross_notional_usd, total_net_notional_usd,
                   total_netting_benefit_usd, weighted_netting_efficiency_pct
            FROM {FQ}.vw_netting_summary
            ORDER BY total_netting_benefit_usd DESC LIMIT 6
        """)
        head = _rows(f"""
            SELECT sum(gross_notional_usd) gross, sum(net_notional_usd) net
            FROM {FQ}.vw_netting
        """)
        return {"brokers": rows, "headline": head[0] if head else None}
    except Exception:
        return {"brokers": [], "headline": None}  # netting data may still be building


# ============================================================
# Streaming "Trade Reconciliation": accelerated demo clock
# (ported from the Dash app's stream_demo_clock. Wall-clock-derived, loops over
# the data span.)
# ============================================================
# Loop a SINGLE trading day, 08:00→20:00 (Sep 11 — the fullest day; 412 of its
# 444 trades arrive inside this 12h window). The live views bound arrivals to
# [08:00 of the sim day, sim_now], so the session builds up 8am→8pm and resets.
STREAM_START  = "2026-09-11T09:00:00"   # market open — the day starts at 9am
STREAM_END    = "2026-09-11T20:00:00"   # market close — end of the window
STREAM_DAY_OPEN_HOUR = 9                 # lower bound for "seen so far today" filters
DEFAULT_ACCEL = 10.0                     # sim-sec per real-sec. ~30k trades / 11h ≈ 0.75
                                         # trades/sim-sec, so 10x ≈ ~8 trades/real-sec — an
                                         # individually-watchable trickle. Full 9am→8pm day
                                         # runs ~66 min, but you watch a slice after Restart.


# ---- in-memory clock: seed from the Delta anchor once, extrapolate locally ----
# The clock was a per-second warehouse query. The anchor (anchor_sim_ts, accel,
# paused, sim_end) only changes on an admin WRITE, so we cache it and advance
# sim_now with a LOCAL monotonic delta — no warehouse read on the poll path, and
# no app-vs-warehouse clock skew (we seed the sim instant from the exact SQL
# formula at seed time, then only add local monotonic elapsed). Writes update
# this cache directly, so admin actions take effect instantly.
_CLOCK = None            # {"sim_epoch","mono","accel","paused","start","end"}
_CLOCK_LOCK = threading.Lock()
_EPOCH0 = datetime(1970, 1, 1)


def _p_ts(s):
    """Parse 'YYYY-MM-DD[T ]HH:MM:SS' → naive epoch seconds (TZ-agnostic; only
    ever used in differences, so the absolute zone cancels)."""
    s = str(s).replace(" ", "T")[:19]
    return (datetime.strptime(s, "%Y-%m-%dT%H:%M:%S") - _EPOCH0).total_seconds()


def _f_ts(epoch):
    """Inverse of _p_ts: epoch seconds → 'YYYY-MM-DDTHH:MM:SS'."""
    return (_EPOCH0 + timedelta(seconds=epoch)).strftime("%Y-%m-%dT%H:%M:%S")


def _seed_clock_from_db():
    """Read the anchor row from Delta and compute the current sim instant with the
    SAME formula the SQL used, then cache it with a local monotonic reference."""
    rows = _rows(f"""
        SELECT
          date_format(anchor_real_ts, "yyyy-MM-dd'T'HH:mm:ss") AS anchor_real_ts,
          date_format(anchor_sim_ts,  "yyyy-MM-dd'T'HH:mm:ss") AS anchor_sim_ts,
          acceleration_factor,
          paused,
          date_format(sim_start_ts,   "yyyy-MM-dd'T'HH:mm:ss") AS sim_start_ts,
          date_format(sim_end_ts,     "yyyy-MM-dd'T'HH:mm:ss") AS sim_end_ts,
          date_format(current_timestamp(), "yyyy-MM-dd'T'HH:mm:ss") AS server_now_ts
        FROM {FQ}.stream_demo_clock WHERE clock_id='default'
    """)
    if not rows:
        return None
    r = rows[0]
    accel = float(r["acceleration_factor"] or DEFAULT_ACCEL)
    paused = bool(r["paused"])
    end_e = _p_ts(r["sim_end_ts"])
    anchor_sim_e = _p_ts(r["anchor_sim_ts"])
    if paused:
        sim_e = anchor_sim_e
    else:
        elapsed = _p_ts(r["server_now_ts"]) - _p_ts(r["anchor_real_ts"])
        sim_e = min(end_e, anchor_sim_e + elapsed * accel)
    with _CLOCK_LOCK:
        _set_clock_cache(sim_e, accel, paused, _p_ts(r["sim_start_ts"]), end_e)
    return _CLOCK


def _set_clock_cache(sim_epoch, accel, paused, start_epoch, end_epoch):
    """Store the anchor in memory pegged to time.monotonic() NOW. Caller holds lock."""
    global _CLOCK
    _CLOCK = {"sim_epoch": sim_epoch, "mono": time.monotonic(), "accel": accel,
              "paused": paused, "start": start_epoch, "end": end_epoch}


def _clock_payload():
    """Build the sim-clock response dict from the in-memory anchor, extrapolating
    sim_now by local monotonic elapsed × accel (parks at sim_end)."""
    c = _CLOCK
    if c["paused"]:
        sim_e = c["sim_epoch"]
    else:
        sim_e = min(c["end"], c["sim_epoch"] + (time.monotonic() - c["mono"]) * c["accel"])
    sim_ts = _f_ts(sim_e)
    return {
        "sim_now_ts": sim_ts,
        "acceleration_factor": c["accel"],
        "trading_day_date": sim_ts[:10],
        "paused": c["paused"],
        "sim_start_ts": _f_ts(c["start"]),
        "sim_end_ts": _f_ts(c["end"]),
        "server_now_ts": _f_ts(sim_e),   # vestigial (client no longer uses skew)
        # anchor_* kept for wire-compat; anchor == current sim instant now
        "anchor_real_ts": _f_ts(sim_e),
        "anchor_sim_ts": sim_ts,
    }


# ── Streaming data-clock: the header time = the latest event actually arrived ──
# In streaming mode the wall-clock anchor and the physical data are DIFFERENT clocks
# (the producer is write-bound and lags its own accel). To keep the header honest,
# the "as of" time reads the MAX(event_ts) present in the streaming summary — so the
# displayed time == the data on screen. Cached briefly (the poll is ~1s; this keeps
# it to one cheap MAX() every few seconds, not one per request).
_stream_clock_cache = {"ts": None, "at": 0.0}
_STREAM_CLOCK_TTL = 3.0   # seconds


def _streaming_data_clock():
    now = time.monotonic()
    if _stream_clock_cache["ts"] is not None and (now - _stream_clock_cache["at"]) < _STREAM_CLOCK_TTL:
        return _stream_clock_cache["ts"]
    try:
        r = _rt_query(f"SELECT date_format(max(trade_ts),\"yyyy-MM-dd'T'HH:mm:ss\") AS mx "
                      f"FROM {summary_tbl()}")
        mx = (r[0].get("mx") if r else None)
    except Exception:
        mx = None
    _stream_clock_cache["ts"] = mx
    _stream_clock_cache["at"] = now
    return mx


_data_clock_cache = {}   # view key ('live' | 'eod') -> (max_ts, monotonic_at)


def _data_clock(view_key):
    """max(trade_ts) of THIS view's summary table, cached ~3s PER VIEW (a shared cache
    would hand the EOD tab the live time and vice versa)."""
    now = time.monotonic()
    hit = _data_clock_cache.get(view_key)
    if hit and hit[0] is not None and (now - hit[1]) < _STREAM_CLOCK_TTL:
        return hit[0]
    try:
        r = _rt_query(f"SELECT date_format(max(trade_ts),\"yyyy-MM-dd'T'HH:mm:ss\") AS mx "
                      f"FROM {summary_tbl()}")
        mx = (r[0].get("mx") if r else None)
    except Exception:
        mx = None
    _data_clock_cache[view_key] = (mx, now)
    return mx


def get_sim_clock():
    """Header clock payload (business date + 'as of' time).

    LIVE streaming and EOD serving derive it entirely from the data: as-of is the
    newest trade_ts in the view's summary table, the business day is its date, and the
    day bounds are ET midnight to midnight (the client ticks while as-of < sim_end).
    No anchor table is read, so a fresh deployment needs nothing beyond the pipeline
    output. Returns None until the first trade has reconciled.

    Only the legacy accelerated-replay mode (SERVING_MODE != live or a non-streaming
    schema) still uses the stream_demo_clock anchor."""
    if SERVING_MODE == "live" and (STREAMING_RECON or _VIEW.get() == "eod"):
        is_eod = _VIEW.get() == "eod"
        mx = _data_clock("eod" if is_eod else "live")
        if not mx:
            return None
        day = mx[:10]
        return {
            "sim_now_ts": mx, "trading_day_date": day, "acceleration_factor": 1.0,
            "sim_start_ts": f"{day}T00:00:00", "sim_end_ts": f"{day}T23:59:59",
            "server_now_ts": mx, "anchor_real_ts": mx, "anchor_sim_ts": mx,
            # EOD is a frozen closed book (no live dot, no sweep); live ticks with data
            "paused": is_eod, "streaming_clock": True,
        }
    if _CLOCK is None:
        if _seed_clock_from_db() is None:
            return None
    payload = _clock_payload()
    payload["streaming_clock"] = False   # legacy: client runs its accel sweep
    return payload


def _get_sim_clock_sql():
    """Original SQL clock (kept for reference / fallback). Unused on the hot path."""
    rows = _rows(f"""
        WITH c AS (SELECT * FROM {FQ}.stream_demo_clock WHERE clock_id='default'),
        d AS (
          SELECT *,
            CASE WHEN paused THEN anchor_sim_ts
                 ELSE from_unixtime(
                        least(
                          unix_timestamp(sim_end_ts),
                          unix_timestamp(anchor_sim_ts)
                            + (unix_timestamp(current_timestamp()) - unix_timestamp(anchor_real_ts)) * acceleration_factor
                        )
                      )
            END AS sim_now
          FROM c
        )
        SELECT
          date_format(sim_now, "yyyy-MM-dd'T'HH:mm:ss") AS sim_now_ts,
          acceleration_factor,
          date_format(sim_now, 'yyyy-MM-dd') AS trading_day_date,
          paused,
          date_format(anchor_real_ts, "yyyy-MM-dd'T'HH:mm:ss") AS anchor_real_ts,
          date_format(anchor_sim_ts,  "yyyy-MM-dd'T'HH:mm:ss") AS anchor_sim_ts,
          date_format(sim_start_ts,   "yyyy-MM-dd'T'HH:mm:ss") AS sim_start_ts,
          date_format(sim_end_ts,     "yyyy-MM-dd'T'HH:mm:ss") AS sim_end_ts,
          date_format(current_timestamp(), "yyyy-MM-dd'T'HH:mm:ss") AS server_now_ts
        FROM d
    """)
    return rows[0] if rows else None


def _reanchor(sim_ts, accel=None, paused=False):
    """Re-peg the anchor so sim time = sim_ts at this real instant. Writes Delta
    (durable across restarts) AND updates the in-memory clock cache so the change
    takes effect on the very next poll with no read-back. Returns sim_ts directly.

    The Delta UPDATE still dominates this endpoint's latency, but it's an admin
    action (Restart / Skip / Pause), not a per-poll call, so that's fine."""
    _rows(f"""
        UPDATE {FQ}.stream_demo_clock
        SET anchor_real_ts = current_timestamp(),
            anchor_sim_ts  = to_timestamp(:s),
            acceleration_factor = coalesce(:a, acceleration_factor),
            paused = :p,
            last_updated_at = current_timestamp()
        WHERE clock_id='default'
    """, {"s": sim_ts, "a": accel, "p": paused})
    # reflect the write in the in-memory anchor immediately
    with _CLOCK_LOCK:
        prev = _CLOCK
        use_accel = float(accel) if accel is not None else (prev["accel"] if prev else DEFAULT_ACCEL)
        start_e = prev["start"] if prev else _p_ts(STREAM_START)
        end_e = prev["end"] if prev else _p_ts(STREAM_END)
        _set_clock_cache(_p_ts(sim_ts), use_accel, bool(paused), start_e, end_e)
    return sim_ts


def set_sim_clock(sim_now_ts):
    """Jump the simulated 'now' to an explicit instant and keep playing."""
    return _reanchor(sim_now_ts, paused=False)


def advance_sim_clock(minutes):
    """No-op advance (wall-clock model advances on its own); returns current sim time."""
    c = get_sim_clock()
    return c["sim_now_ts"] if c else None


# set_paused / reset_demo_clock / skip_to_close were REMOVED (2026-09-29) along with
# their admin buttons + /data/sim-clock/* endpoints. They re-anchored the legacy
# stream_demo_clock table for the old fixed-day looped-replay model; the streaming clock
# derives from the data (max trade_ts) and never reads that anchor, so they were no-ops.
# (get_sim_clock / _reanchor / set_sim_clock remain — they back the live header clock.)


# ---- Foundation Model registry for the admin model selector ----
# The workspace disabled the legacy databricks- pay-per-token serving endpoints;
# the current path is Unity Catalog model SERVICES under system.ai, invoked as
# ai_query('system.ai.<name>', …) or streamed via the Unity Gateway. The picker
# stores the bare service name (e.g. 'claude-opus-4-8'); _nba_model() qualifies it
# to 'system.ai.<name>'. This is the VERIFIED set that actually exists in this
# workspace (probed 2026-09-24) — bump it when new services are added.
_AI_SERVICES = [
    ("claude-opus-4-8",   "Claude Opus 4.8"),
    ("claude-sonnet-4-5", "Claude Sonnet 4.5"),
    ("claude-haiku-4-5",  "Claude Haiku 4.5"),
    ("gpt-5",             "GPT-5"),
    ("gpt-5-mini",        "GPT-5 Mini"),
    ("gpt-oss-120b",      "GPT-OSS 120B"),
    ("gpt-oss-20b",       "GPT-OSS 20B"),
    ("llama-4-maverick",  "Llama 4 Maverick"),
    ("gemma-3-12b",       "Gemma 3 12B"),
]
_ai_models_cache = None
_ai_models_lock = threading.Lock()
# Default model for the next-best action: the bundle's ai_model variable (AI_MODEL), else
# Claude Sonnet 4.5. A workspace can rate-limit a model to 0 on Unity Gateway (one demo
# workspace does this to Opus 4.8), which kills the stream; the admin selector still
# switches models live, and a failed stream falls back to the blocking ai_query path.
_ai_model = _opt_env("AI_MODEL") or "claude-sonnet-4-5"
_ai_model_lock = threading.Lock()


# Brand-cased tokens that are neither all-caps acronyms nor simple Capitalize.
_CAMEL_LABELS = {"deepseek": "DeepSeek", "kimi": "Kimi", "openai": "OpenAI", "qwen": "Qwen"}

# Explicit labels for endpoints whose auto-derived name reads poorly (dense
# MoE size suffixes etc.). Takes precedence over _pretty_model_label.
_MODEL_LABEL_OVERRIDE = {
    "databricks-qwen35-122b-a10b": "Qwen 3.5 122B",
    "databricks-qwen3-next-80b-a3b-instruct": "Qwen3-Next 80B",
}


def _pretty_model_label(name):
    """Turn a serving-endpoint name like 'databricks-claude-sonnet-4-5' into a
    readable label 'Claude Sonnet 4.5' (adjacent version digits rejoined with a
    dot, acronyms upper-cased, known brands cased). An explicit override wins."""
    if name in _MODEL_LABEL_OVERRIDE:
        return _MODEL_LABEL_OVERRIDE[name]
    import re
    s = name[len("databricks-"):] if name.startswith("databricks-") else name
    s = s.replace("-instruct", "").strip()
    toks = s.split("-")
    parts, i = [], 0
    while i < len(toks):
        w = toks[i]
        if w.isdigit():
            # gather a run of numeric tokens into a dotted version (4-5 -> 4.5)
            ver = [w]
            while i + 1 < len(toks) and toks[i + 1].isdigit():
                ver.append(toks[i + 1]); i += 1
            parts.append(".".join(ver))
        elif any(c.isdigit() for c in w):     # mixed like v4, 80b, 120b, 3b
            parts.append(w)
        elif w.lower() in ("gpt", "glm", "gte", "bge", "oss", "moe"):
            parts.append(w.upper())
        elif w.lower() in _CAMEL_LABELS:
            parts.append(_CAMEL_LABELS[w.lower()])
        else:
            parts.append(w.capitalize())
        i += 1
    return " ".join(parts) or name


# Curated allowlist: only chat models released ON OR AFTER Claude Opus 4.8
# (2026-05-28, the anchor). Release dates were looked up once via web search
# (2026-09-22) since the endpoint names carry no reliable date signal and version
# numbers aren't comparable across families. This is a one-time static list — bump
# it when a newer model is added to the workspace. Kept dates in comments so the
# cutoff is auditable.
#   ANCHOR  claude-opus-4-8              2026-05-28
#   in ↓    claude-opus-5                2026-07-24
#           claude-sonnet-5              2026-06-30
#           gpt-5-6 (+luna/sol/terra)    2026-07-09
#           gpt-6-astra                  2026-09 (early)
#           gemini-3-7-flash             2026-08-13
#           gemini-3-8-flash             2026-09-02
#           grok-4-6                     2026-08-12
#           glm-5-2                      2026-06-16
#           glm-5-3 (+flash)             2026-08-14
#           deepseek-v4-flash-0731       2026-07-31
#           deepseek-v4-pro-0813         2026-08-13
#           deepseek-v4-1-flash          2026-09-10
#           kimi-k3                      2026-07-16
#           inkling                      2026-07-15
#   out ↑   everything older (Claude ≤4.7 & Haiku 4.5, Sonnet ≤4.6, GPT ≤5.5 &
#           OSS/mini/nano, Gemini ≤3.5, Gemma, Qwen 3.x, Llama, DeepSeek base v4)
_AI_MODELS_ALLOW = {
    "databricks-claude-opus-4-8",
    "databricks-claude-opus-5",
    "databricks-claude-sonnet-5",
    "databricks-gpt-5-6-luna",
    "databricks-gpt-5-6-sol",
    "databricks-gpt-5-6-terra",
    "databricks-gpt-6-astra",
    "databricks-gemini-3-7-flash",
    "databricks-gemini-3-8-flash",
    "databricks-grok-4-6",
    "databricks-glm-5-2",
    "databricks-glm-5-3",
    "databricks-glm-5-3-flash",
    "databricks-deepseek-v4-flash-0731",
    "databricks-deepseek-v4-pro-0813",
    "databricks-deepseek-v4-1-flash",
    "databricks-kimi-k3",
    "databricks-inkling",
    # Qwen (open-weights) — added on request; Qwen 3.5 is the newer/larger MoE,
    # Qwen3-Next the smaller instruct variant.
    "databricks-qwen35-122b-a10b",
    "databricks-qwen3-next-80b-a3b-instruct",
}

# Open-weights families (everything else is treated as proprietary/closed API):
# GLM (Zhipu), DeepSeek, Kimi (Moonshot), plus Databricks' own OSS/Llama/Qwen/
# Gemma endpoints in case the allowlist ever includes them.
_OPEN_WEIGHTS_FAMILIES = ("glm", "deepseek", "kimi", "gpt-oss", "llama", "qwen", "gemma")


def _model_category(name):
    """'open-source' if the service is an open-weights family, else 'proprietary'
    (closed API models: Claude, GPT, Gemini, Grok)."""
    stem = name[len("system.ai."):] if name.startswith("system.ai.") else name
    return "open-source" if any(stem.startswith(f) for f in _OPEN_WEIGHTS_FAMILIES) else "proprietary"


def list_ai_models():
    """The admin selector's model list: the verified system.ai model SERVICES in
    this workspace, as (service_name, label) tuples. Static (services don't change
    within a session); the legacy serving-endpoint discovery is retired since those
    endpoints are disabled."""
    global _ai_models_cache
    with _ai_models_lock:
        if _ai_models_cache is None:
            _ai_models_cache = list(_AI_SERVICES)
        return _ai_models_cache


# Back-compat: some callers read AI_MODELS as an attribute. Expose the live list.
def _get_ai_models():
    return list_ai_models()


class _AIModelsProxy(list):
    """Behaves like the models list but resolves lazily from the live endpoints."""
    def __iter__(self):
        return iter(list_ai_models())
    def __len__(self):
        return len(list_ai_models())
    def __getitem__(self, i):
        return list_ai_models()[i]


AI_MODELS = _AIModelsProxy()


def get_ai_model():
    return _ai_model


def set_ai_model(name):
    """Set the active FM endpoint for next-best-action (admin panel)."""
    global _ai_model
    valid = {m[0] for m in list_ai_models()}
    if name in valid:
        with _ai_model_lock:
            _ai_model = name
    return _ai_model


# ============================================================
# "View source rows" → Databricks SQL editor deep-link
# ============================================================
# Databricks has NO URL param to prefill arbitrary SQL in the editor, so the
# supported path is: create a saved Query object (SQL text + warehouse attached)
# via the Queries API, then deep-link to /sql/editor/<id> — it opens with the SQL
# already there, one click from Run. To avoid littering the workspace with a query
# per click, we REUSE one saved query per domain (cached by id) and just rewrite
# its query_text for the current trade on each call.
#
# Each domain reconciles our booking against ONE source feed; the deep-link query pulls
# both sides for the trade so the analyst lands on the raw rows behind the check. Which
# tables depends on the deployment and the tab (see _source_tables).
_SRC_QUERY_IDS = {}          # (view, domain) -> saved query_id (reused across clicks)
_SRC_QUERY_LOCK = threading.Lock()


def _source_tables(view=None):
    """Where the raw rows behind each check live: {book, recon, feeds: {domain: table},
    readiness, day}. Live streaming reads TODAY's streamed rows (trade ids replay daily, so
    `day` scopes them). EOD reads the frozen snapshot and the seed feeds it was built from.
    A non-streaming (snapshot) deployment reads the batch schema."""
    view = view or _VIEW.get()
    readiness = f"{FQ_HIST}.fact_readiness_check"
    if not STREAMING_RECON:
        b = f"{CATALOG}.{SCHEMA}"
        return {"book": f"{b}.silver_trades", "recon": f"{b}.recon_results", "day": None,
                "readiness": f"{b}.fact_readiness_check",
                "feeds": {d: f"{b}.{src}" for d, (src, _) in _GENIE_FEEDS.items()}}
    if view == "eod":
        return {"book": eod_tbl("trade_recon_summary"), "recon": eod_tbl("recon_results"),
                "day": None, "readiness": eod_tbl("fact_readiness_check"),
                "feeds": {d: f"{FQ_HIST}.{src}" for d, (src, _) in _GENIE_FEEDS.items()}}
    ss = f"{CATALOG}.{STREAM_SCHEMA}"
    return {"book": f"{ss}.stream_book_raw", "recon": f"{CATALOG}.{RT_SCHEMA}.recon_results",
            "day": et_today(), "readiness": readiness,
            "feeds": {d: f"{ss}.{raw}" for d, (_, raw) in _GENIE_FEEDS.items()}}


def get_source_tables():
    """Both tabs' source tables, for the UI's "View source rows" table chip."""
    out = {}
    for v in ("live", "eod"):
        t = _source_tables(v)
        out[v] = {k: t[k] for k in ("book", "recon", "feeds", "readiness")}
    return out


def _source_query_text(trade_id, domain):
    """Build the SQL that pulls the raw rows behind one check for one trade: our booking
    and the domain's source feed, both filtered to the trade, then the pipeline's verdict.
    Falls back to recon_results for domains without a feed table."""
    tid = str(trade_id).replace("'", "")     # defensive: ids are TRD-XXXX, no quotes
    t = _source_tables()
    day = t["day"]
    on_day = f" AND to_date(event_ts) = '{day}'" if day else ""
    recon_day = f" AND to_date(trade_ts) = '{day}'" if day else ""
    when = f" on {day}" if day else ""
    if domain == "settlement_readiness":
        return (f"-- Settlement readiness behind trade {tid}\n"
                f"SELECT * FROM {t['readiness']}\nWHERE trade_id = '{tid}';")
    src = t["feeds"].get(domain)
    if not src:
        return (f"-- Raw reconciliation rows for {tid} · {domain}{when}\n"
                f"SELECT * FROM {t['recon']}\n"
                f"WHERE trade_id = '{tid}'{recon_day}\nORDER BY domain_seq;")
    return (
        f"-- Source rows behind the {domain} check for trade {tid}{when}\n"
        f"-- Our booking vs the {src.split('.')[-1]} feed, side by side.\n\n"
        f"SELECT 'our_booking' AS side, * FROM {t['book']}\n"
        f"WHERE trade_id = '{tid}'{on_day};\n\n"
        f"SELECT 'source_feed' AS side, * FROM {src}\n"
        f"WHERE trade_id = '{tid}'{on_day};\n\n"
        f"-- The pipeline's own verdict for this domain:\n"
        f"SELECT domain, domain_label, status, severity, root_cause,\n"
        f"       our_value, their_value, break_description\n"
        f"FROM {t['recon']}\n"
        f"WHERE trade_id = '{tid}' AND domain = '{domain}'{recon_day};"
    )


def source_query_link(trade_id, domain):
    """Upsert the reusable saved query for this domain with the current trade's SQL
    and return {url} to open it in the SQL editor. One query object per domain.
    Uses the SDK's typed request objects (CreateQueryRequestQuery /
    UpdateQueryRequestQuery) — passing a plain dict raises 'as_dict' errors."""
    from databricks.sdk.service.sql import CreateQueryRequestQuery, UpdateQueryRequestQuery
    w = WorkspaceClient()
    host = w.config.host.rstrip("/")
    wh = os.environ.get("DATABRICKS_WAREHOUSE_ID", "")
    text = _source_query_text(trade_id, domain)
    label = f"MO Recon · source rows · {domain}"
    desc = "Auto-generated source-row deep link from the MO Recon app."

    def _create():
        q = w.queries.create(query=CreateQueryRequestQuery(
            display_name=label, warehouse_id=wh, query_text=text, description=desc))
        qid = getattr(q, "id", None)
        _SRC_QUERY_IDS[key] = qid
        return qid

    key = (_VIEW.get(), domain)
    with _SRC_QUERY_LOCK:
        qid = _SRC_QUERY_IDS.get(key)
        try:
            if qid:
                # rewrite the existing query object's SQL in place (no new object)
                w.queries.update(
                    id=qid, update_mask="query_text,display_name",
                    query=UpdateQueryRequestQuery(query_text=text, display_name=label))
            else:
                qid = _create()
        except Exception:
            # cached id was deleted out from under us (or update failed) → recreate
            qid = _create()
    return {"url": f"{host}/sql/editor/{qid}", "query_id": qid}


# ============================================================
# Genie: natural-language Q&A over the recon data (in-app embed)
# ============================================================
# A real Genie space over the recon serving views. The app proxies the
# Conversation API through the backend so the answer (text + SQL + a small
# result table) renders inline in a slide-in panel — no iframe, no separate tab.
#
# Which space: an explicit GENIE_SPACE_ID env var wins (to use an existing space).
# Otherwise the bundle's bootstrap job has created a space over THIS
# deployment's tables and recorded its id in {rtstream}.app_config. The bundle can't
# declare the space itself: Genie rejects tables that don't exist yet, and they only
# exist once bootstrap has run. A miss retries at most once a minute, so an app that
# started before bootstrap finished picks the space up on its own.
GENIE_SPACE_ID = _opt_env("GENIE_SPACE_ID")
_genie_space = {"id": GENIE_SPACE_ID, "checked": None}
_genie_space_lock = threading.Lock()


def genie_space_id():
    """The Genie space for this deployment, or '' if none is configured yet. Concurrent
    first callers wait on one lookup instead of seeing a false 'not set up'."""
    if _genie_space["id"]:
        return _genie_space["id"]
    with _genie_space_lock:
        if _genie_space["id"]:
            return _genie_space["id"]
        if _genie_space["checked"] is not None and time.monotonic() - _genie_space["checked"] < 60:
            return ""
        try:
            rows = _rt_query(f"SELECT v FROM {CATALOG}.{RT_SCHEMA}.app_config WHERE k = 'genie_space_id'")
            if rows and rows[0].get("v"):
                _genie_space["id"] = rows[0]["v"]
        except Exception as e:
            log.warning("genie space lookup failed (non-fatal): %s", e)
        finally:
            _genie_space["checked"] = time.monotonic()
    return _genie_space["id"]


def _require_genie_space():
    sid = genie_space_id()
    if not sid:
        raise RuntimeError("No Genie space is set up for this deployment yet. "
                           "Run the bootstrap job, or set GENIE_SPACE_ID.")
    return sid


# Tables the UI's "show the source rows" Genie questions and SQL links cite by name. The
# Genie questions must name tables IN the Genie space, which bootstrap builds over the
# streaming layout: the book and feeds as they streamed in, plus live recon_results.
# domain -> (batch source table, streamed feed table)
_GENIE_FEEDS = {
    "internal_frontback": ("src_accounting", "stream_accounting_raw"),
    "nyfix_confirmation": ("src_nyfix_matching", "stream_nyfix_raw"),
    "settlement": ("src_settlement", "stream_settlement_raw"),
    "position": ("src_custodian_positions", "stream_custodian_raw"),
    "cash_nostro": ("src_nostro_cash", "stream_nostro_raw"),
    "margin_collateral": ("src_margin_collateral", "stream_margin_raw"),
    "valuation_pnl": ("src_valuation_pnl", "stream_valuation_raw"),
    "reg_reporting": ("src_reg_reporting", "stream_reg_raw"),
}


def get_genie_tables():
    """Per tab: {book, recon, feeds: {domain: table}, when}, fully qualified, for the UI's
    Genie questions. The EOD questions cite only the snapshot tables, which carry their
    own our_value / their_value; the space doesn't include the seed feeds."""
    ss = f"{CATALOG}.{STREAM_SCHEMA}"
    return {
        "live": {"book": f"{ss}.stream_book_raw", "recon": f"{CATALOG}.{RT_SCHEMA}.recon_results",
                 "when": "today", "feeds": {d: f"{ss}.{raw}" for d, (_, raw) in _GENIE_FEEDS.items()}},
        "eod": {"book": eod_tbl("trade_recon_summary"), "recon": eod_tbl("recon_results"),
                "when": "in the end-of-day snapshot", "feeds": {}},
    }


# ── Pipeline (the "backend" of the demo) deep-link ───────────────────────────
# The admin panel links to the Lakeflow pipeline that produces the recon
# data. BOTH the workspace host and the pipeline id vary per deployment, so NOTHING
# is hardcoded: the host comes from the SDK Config, and the pipeline id is resolved
# in order of (1) the DAB-injected RECON_PIPELINE_ID env var, (2) a lookup by the
# pipeline's name (RECON_PIPELINE_NAME, default mo-recon-streaming) via the SDK. The
# resolved id is cached for the process. If neither resolves, the backend returns no
# URL and the frontend simply hides the pill.
RECON_PIPELINE_ID = os.getenv("RECON_PIPELINE_ID", "")
RECON_PIPELINE_NAME = os.getenv("RECON_PIPELINE_NAME", "mo-recon-streaming")
_pipeline_url_cache = {"v": None, "done": False}


def get_pipeline_url():
    """{workspace}/pipelines/{id} for the recon pipeline, or '' if unresolvable.
    Resolved once per process (the id is stable for a deployment)."""
    if _pipeline_url_cache["done"]:
        return _pipeline_url_cache["v"]
    url = ""
    try:
        cfg = Config()
        host = cfg.host.rstrip("/")
        pid = RECON_PIPELINE_ID
        if not pid:
            # look it up by name via the SDK (exact match on the pipeline name)
            w = _rt_client()
            for p in w.pipelines.list_pipelines(filter=f"name LIKE '{RECON_PIPELINE_NAME}'"):
                if getattr(p, "name", None) == RECON_PIPELINE_NAME:
                    pid = p.pipeline_id
                    break
        if pid:
            url = f"{host}/pipelines/{pid}"
    except Exception as e:
        log.warning("pipeline url resolve failed (non-fatal): %s", e)
    _pipeline_url_cache["v"] = url
    _pipeline_url_cache["done"] = True
    return url


def _genie_message_to_payload(w, msg, sid):
    """Flatten a GenieMessage into {answer_text, sql, sql_desc, columns, rows,
    row_count} the frontend can render. Pulls the result table for the first
    query attachment (capped) so the panel can show a compact grid."""
    answer_text, sql, sql_desc = "", "", ""
    columns, rows, row_count = [], [], 0
    for a in (getattr(msg, "attachments", None) or []):
        txt = getattr(a, "text", None)
        if txt and getattr(txt, "content", None):
            answer_text = (answer_text + "\n\n" + txt.content).strip() if answer_text else txt.content
        q = getattr(a, "query", None)
        if q and not sql:
            sql = getattr(q, "query", "") or ""
            sql_desc = getattr(q, "description", "") or ""
            att_id = getattr(a, "attachment_id", None) or getattr(a, "id", None)
            # fetch the query result for this attachment (best-effort, capped)
            try:
                res = w.genie.get_message_attachment_query_result(
                    space_id=sid,
                    conversation_id=getattr(msg, "conversation_id", None),
                    message_id=getattr(msg, "id", None) or getattr(msg, "message_id", None),
                    attachment_id=att_id,
                )
                sr = getattr(getattr(res, "statement_response", None), "result", None)
                man = getattr(getattr(res, "statement_response", None), "manifest", None)
                if man and getattr(man, "schema", None):
                    columns = [c.name for c in man.schema.columns]
                if sr and getattr(sr, "data_array", None):
                    rows = sr.data_array[:50]      # cap for the inline grid
                    row_count = len(sr.data_array)
            except Exception:
                pass
    return {
        "answer_text": answer_text,
        "sql": sql,
        "sql_desc": sql_desc,
        "columns": columns,
        "rows": rows,
        "row_count": row_count,
        "conversation_id": getattr(msg, "conversation_id", None),
        "message_id": getattr(msg, "id", None) or getattr(msg, "message_id", None),
    }


def genie_start(question, conversation_id=None):
    """Kick off a Genie question WITHOUT blocking. Returns {conversation_id,
    message_id} immediately so the frontend can poll — some questions take 50s+,
    which blows past the browser/ingress request timeout if we wait server-side.
    Starts a new conversation, or continues `conversation_id` for a follow-up."""
    sid = _require_genie_space()
    w = WorkspaceClient()
    if conversation_id:
        wait = w.genie.create_message(
            space_id=sid, conversation_id=conversation_id, content=question)
    else:
        wait = w.genie.start_conversation(space_id=sid, content=question)
    # The Wait object carries the ids without blocking on completion.
    return {
        "conversation_id": getattr(wait, "conversation_id", None),
        "message_id": getattr(wait, "message_id", None) or getattr(wait, "id", None),
    }


# Genie message statuses that mean "still working" vs terminal.
_GENIE_DONE = {"COMPLETED"}
_GENIE_FAIL = {"FAILED", "CANCELLED", "QUERY_RESULT_EXPIRED"}


def genie_poll(conversation_id, message_id):
    """Poll one Genie message. Returns {status: 'pending'|'done'|'error', ...}.
    When done, includes the flattened payload (answer_text, sql, columns, rows).
    Fast (a single get_message), so the frontend can call it every ~2s."""
    sid = _require_genie_space()
    w = WorkspaceClient()
    msg = w.genie.get_message(space_id=sid,
                              conversation_id=conversation_id, message_id=message_id)
    status = getattr(msg, "status", None)
    status = getattr(status, "value", status)   # enum -> str
    if status in _GENIE_FAIL:
        return {"status": "error", "error": f"Genie {status}"}
    if status not in _GENIE_DONE:
        return {"status": "pending", "genie_status": status}
    payload = _genie_message_to_payload(w, msg, sid)
    payload["status"] = "done"
    return payload


# ============================================================
# On-demand live feed. The pipeline and producer cost money for every minute they
# run, so they run only while someone has the app open: each open tab heartbeats,
# a heartbeat starts whichever of the two is stopped, and a reaper thread stops both
# LIVE_IDLE_MINUTES after the last heartbeat. Off when the ids aren't set (local runs).
# ============================================================
PRODUCER_JOB_ID = _opt_env("RECON_PRODUCER_JOB_ID")
LIVE_IDLE_MINUTES = float(os.getenv("LIVE_IDLE_MINUTES", "30"))
LIVE_MANAGED = bool(RECON_PIPELINE_ID and PRODUCER_JOB_ID)
_live = {"beat": time.time(), "checked": 0.0, "status": None}
_live_lock = threading.Lock()        # guards _live
_live_check_lock = threading.Lock()  # one start/stop check against the workspace at a time


def _live_state():
    """(pipeline state, latest update state, active producer run ids)."""
    api = _rt_client().api_client
    p = api.do("GET", f"/api/2.0/pipelines/{RECON_PIPELINE_ID}")
    update = ((p.get("latest_updates") or [{}])[0]).get("state")
    runs = api.do("GET", "/api/2.2/jobs/runs/list",
                  query={"job_id": PRODUCER_JOB_ID, "active_only": "true"}).get("runs") or []
    return p.get("state"), update, [r["run_id"] for r in runs]


def live_heartbeat():
    """Record a heartbeat from an open tab and start whatever is stopped. Checks the
    workspace at most every 10 s; returns {managed, running} for the header."""
    if not LIVE_MANAGED:
        return {"managed": False}
    now = time.time()
    with _live_lock:
        _live["beat"] = now
        if _live["status"] and now - _live["checked"] < 10:
            return _live["status"]
    if not _live_check_lock.acquire(blocking=False):
        return _live["status"] or {"managed": True, "running": False}
    try:
        state, update, runs = _live_state()
        api = _rt_client().api_client
        if state in ("IDLE", "FAILED"):
            api.do("POST", f"/api/2.0/pipelines/{RECON_PIPELINE_ID}/updates", body={})
            log.info("live feed: started the pipeline")
        if not runs:
            api.do("POST", "/api/2.2/jobs/run-now", body={"job_id": int(PRODUCER_JOB_ID)})
            log.info("live feed: started the producer")
        status = {"managed": True, "running": update == "RUNNING" and bool(runs)}
        with _live_lock:
            _live.update(checked=time.time(), status=status)
        return status
    finally:
        _live_check_lock.release()


def _live_reaper():
    """Stop the pipeline and producer once no tab has heartbeated for LIVE_IDLE_MINUTES."""
    while True:
        time.sleep(60)
        with _live_lock:
            idle = time.time() - _live["beat"]
        if idle < LIVE_IDLE_MINUTES * 60:
            continue
        try:
            with _live_check_lock:
                state, _, runs = _live_state()
                api = _rt_client().api_client
                if state not in ("IDLE", "STOPPING", "DELETED"):
                    api.do("POST", f"/api/2.0/pipelines/{RECON_PIPELINE_ID}/stop")
                    log.info("live feed: idle %.0f min, stopped the pipeline", idle / 60)
                for run_id in runs:
                    api.do("POST", "/api/2.2/jobs/runs/cancel", body={"run_id": run_id})
                    log.info("live feed: idle %.0f min, cancelled producer run %s", idle / 60, run_id)
                with _live_lock:
                    _live["status"] = None
        except Exception as e:
            log.warning("live feed reaper: %s", e)


def start_live_reaper():
    if LIVE_MANAGED:
        threading.Thread(target=_live_reaper, daemon=True, name="live-reaper").start()
