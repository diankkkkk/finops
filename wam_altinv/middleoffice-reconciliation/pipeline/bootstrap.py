# Databricks notebook source
# MAGIC %pip install --quiet "psycopg[binary]==3.2.3"

# COMMAND ----------

"""Bootstrap: converge a deployed bundle to a working demo.

`databricks bundle deploy` runs this once (job_runs.bootstrap_run in resources/genie.yml);
rerun it any time with `databricks bundle run bootstrap`.

Safe to re-run, and safe on a deployment that is already live: every step creates what
is missing and leaves what exists alone.
  0. Confirm rt_warehouse_id is a Lakehouse//RT (Real-Time) warehouse, or stop.
  1. Create the schema if it's missing (the bundle uses one schema for every table).
  2. Load any seed table that doesn't exist yet from seed/ (the synthetic book, the 8
     source feeds, history, readiness, the break playbook, FIX messages and the frozen
     End-of-Day snapshot). reload_seed=true reloads them all.
  3. Create the remediation event table (empty, append-only) and the readiness view.
  4. Make sure the producer is running, and wait for its nine raw
     stream tables.
  5. Full-refresh the pipeline only if it has produced nothing yet (a fresh deploy).
     refresh_pipeline=true forces it.
  6. Create the serving view the app reads (trade_recon_summary_live).
  7. Grant the app's service principal read on the schemas and write on the
     remediation event table.
  8. If a Lakebase instance is configured: a Postgres role for the app, the
     break_workflow table, and grants.
  9. Document every table it created with a Unity Catalog comment (the pipeline's
     own tables carry theirs in the pipeline code).
The Genie space is a bundle resource the deploy creates right after this run, because
Genie rejects tables that don't exist yet.
"""
import os, shutil, time
from pyspark.sql import SparkSession
from databricks.sdk import WorkspaceClient

spark = SparkSession.builder.getOrCreate()
w = WorkspaceClient()


def _param(name, default=""):
    try:
        v = dbutils.widgets.get(name)  # noqa: F821
        return v if v not in (None, "") else default
    except Exception:
        return default


CATALOG = _param("catalog")
if not CATALOG:
    raise ValueError("catalog is required (the bundle passes it from --var catalog)")
STREAM = _param("stream_schema", "mo_recon_stream")
RTSTREAM = _param("rtstream_schema", "mo_recon_live")
RT = _param("rt_schema", "mo_recon_history")
RECON = _param("recon_schema", "mo_recon_ref")
EOD = _param("eod_schema", "mo_recon_eod")
SEED_DIR = _param("seed_dir")
APP_NAME = _param("app_name", "trade-recon")
PIPELINE_ID = _param("pipeline_id")
PRODUCER_JOB_ID = _param("producer_job_id")
APP_SP = _param("app_sp")
RT_WAREHOUSE_ID = _param("rt_warehouse_id")
RELOAD_SEED = _param("reload_seed", "false").lower() == "true"
REFRESH_PIPELINE = _param("refresh_pipeline", "false").lower() == "true"
LAKEBASE_INSTANCE = _param("lakebase_instance")
LAKEBASE_DB = _param("lakebase_db", "middle_office_recon")
if LAKEBASE_INSTANCE.lower() in ("none", "auto") or LAKEBASE_INSTANCE.upper().startswith("CHANGE"):
    LAKEBASE_INSTANCE = ""

FQ = {"stream": f"{CATALOG}.{STREAM}", "rtstream": f"{CATALOG}.{RTSTREAM}",
      "rt": f"{CATALOG}.{RT}", "recon": f"{CATALOG}.{RECON}", "eod": f"{CATALOG}.{EOD}"}
FEED_RAW = ["book", "nyfix", "accounting", "settlement", "custodian",
            "nostro", "margin", "valuation", "reg"]


def log(msg):
    print(f"[bootstrap] {msg}", flush=True)


def exists(fq):
    try:
        spark.sql(f"DESCRIBE TABLE {fq}")
        return True
    except Exception:
        return False


def wait_until(pred, what, timeout_s=1500, poll_s=20):
    t0 = time.time()
    while not pred():
        if time.time() - t0 > timeout_s:
            raise TimeoutError(f"timed out after {timeout_s}s waiting for {what}")
        log(f"waiting for {what} ...")
        time.sleep(poll_s)
    log(f"ready: {what}")


# ── 0. the app's reads must go through Lakehouse//RT ──────────────────────────
# Fail fast, before touching anything, if rt_warehouse_id isn't a Real-Time warehouse.
_rt = w.api_client.do("GET", f"/api/2.0/sql/warehouses/{RT_WAREHOUSE_ID}") if RT_WAREHOUSE_ID else {}
if str(_rt.get("warehouse_type", "")).upper() not in ("REALTIME", "REYDEN"):
    raise ValueError(
        f"rt_warehouse_id={RT_WAREHOUSE_ID!r} is not a Lakehouse//RT (Real-Time) warehouse "
        f"(warehouse_type={_rt.get('warehouse_type')!r}). Create one and pass its id; "
        "see 'Lakehouse//RT setup' in README-DAB.md.")
log(f"Lakehouse//RT warehouse {_rt.get('name')!r} ({RT_WAREHOUSE_ID}) confirmed")

# ── 1. schemas ────────────────────────────────────────────────────────────────
# The bundle passes one schema for every role. Create it only if it's missing: a schema
# provisioned for the demo may sit in a catalog where we can't create schemas.
def _schema_exists(fq):
    try:
        spark.sql(f"DESCRIBE SCHEMA {fq}")
        return True
    except Exception:
        return False

SCHEMAS = sorted(set(FQ.values()))
for fq in SCHEMAS:
    if not _schema_exists(fq):
        spark.sql(f"CREATE SCHEMA {fq}")
log(f"schemas ready: {', '.join(SCHEMAS)}")

# ── 2. seed tables ────────────────────────────────────────────────────────────
# seed/<schemakey>__<table>.parquet → <schema>.<table>
if not SEED_DIR or not os.path.isdir(SEED_DIR):
    raise FileNotFoundError(f"seed_dir not found: {SEED_DIR!r} (pass the bundle's ${{workspace.file_path}}/seed)")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {FQ['stream']}.seed")
vol = f"/Volumes/{CATALOG}/{STREAM}/seed"
kept = 0
for fn in sorted(os.listdir(SEED_DIR)):
    if not fn.endswith(".parquet") or "__" not in fn:
        continue
    key, table = fn[:-len(".parquet")].split("__", 1)
    if key not in FQ:
        continue
    # the end-of-day snapshot shares the schema with the live tables, so it gets a prefix
    target = f"{FQ[key]}.{'eod_' if key == 'eod' else ''}{table}"
    if exists(target) and not RELOAD_SEED:
        kept += 1
        continue
    shutil.copyfile(os.path.join(SEED_DIR, fn), f"{vol}/{fn}")
    (spark.read.parquet(f"{vol}/{fn}")
         .write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(target))
    log(f"seeded {target} ({spark.table(target).count():,} rows)")
if kept:
    log(f"kept {kept} existing seed tables (reload_seed=true reloads them)")

# ── 3. remediation event table + readiness view ───────────────────────────────
# Append-only streaming source for the pipeline: create once, never overwrite or DELETE.
spark.sql(f"""CREATE TABLE IF NOT EXISTS {FQ['stream']}.remediation_events_raw (
    event_id STRING, trade_id STRING, domain STRING, resolution_kind STRING,
    note STRING, remediated_by STRING, event_ts TIMESTAMP) USING DELTA""")
spark.sql(f"""CREATE OR REPLACE VIEW {FQ['recon']}.vw_trade_readiness
COMMENT 'Settlement readiness per trade, rolled up from fact_readiness_check: SHORTFALL, CURED or READY, with the total shortfall and the owner queue.'
AS
SELECT frc.trade_id,
  CASE WHEN SUM(CASE WHEN frc.readiness_status = 'SHORTFALL' THEN 1 ELSE 0 END) > 0 THEN 'SHORTFALL'
       WHEN SUM(CASE WHEN frc.readiness_status = 'CURED' THEN 1 ELSE 0 END) > 0 THEN 'CURED'
       ELSE 'READY' END AS overall_readiness_status,
  SUM(frc.shortfall_amount) AS total_shortfall_amount,
  FIRST(frc.owner_queue) AS primary_owner_queue,
  CASE WHEN SUM(CASE WHEN frc.readiness_status = 'SHORTFALL' THEN 1 ELSE 0 END) > 0 THEN 'SHORTFALL - Action Required'
       WHEN SUM(CASE WHEN frc.readiness_status = 'CURED' THEN 1 ELSE 0 END) > 0 THEN 'CURED - Monitor'
       ELSE 'READY - On Track' END AS readiness_label
FROM {FQ['rt']}.fact_readiness_check frc GROUP BY frc.trade_id""")
log("remediation_events_raw + vw_trade_readiness ready")

# ── 4. producer ───────────────────────────────────────────────────────────────
# Continuous job: the deploy already started it and it has been waiting for the seed.
# If no run is active (e.g. it was paused), start one.
if PRODUCER_JOB_ID:
    active = list(w.jobs.list_runs(job_id=int(PRODUCER_JOB_ID), active_only=True))
    if not active:
        try:
            w.jobs.run_now(job_id=int(PRODUCER_JOB_ID))
            log("producer started")
        except Exception as e:
            log(f"producer start skipped ({e}); the app starts it when someone opens it")
    else:
        log("producer already running")
wait_until(lambda: all(exists(f"{FQ['stream']}.stream_{n}_raw") for n in FEED_RAW),
           "the producer's 9 raw stream tables")

# ── 5. pipeline ───────────────────────────────────────────────────────────────
# A fresh deploy starts the continuous pipeline before its sources exist, so it needs
# one full refresh. A pipeline that is already reconciling is left running: a full
# refresh empties its tables for minutes.
def _has_rows(fq):
    try:
        return spark.sql(f"SELECT 1 FROM {fq} LIMIT 1").count() > 0
    except Exception:
        return False

if PIPELINE_ID:
    st = str(w.pipelines.get(PIPELINE_ID).state)
    if REFRESH_PIPELINE or not _has_rows(f"{FQ['rtstream']}.recon_results"):
        if st.endswith(("RUNNING", "DEPLOYING")):
            w.pipelines.stop(PIPELINE_ID)
            wait_until(lambda: not str(w.pipelines.get(PIPELINE_ID).state).endswith(("RUNNING", "STOPPING", "DEPLOYING")),
                       "pipeline to stop", timeout_s=600, poll_s=10)
        w.pipelines.start_update(PIPELINE_ID, full_refresh=True)
        log("pipeline full refresh started")
    elif not st.endswith(("RUNNING", "DEPLOYING")):
        w.pipelines.start_update(PIPELINE_ID)
        log(f"pipeline was {st.split('.')[-1]}; started it")
    else:
        log("pipeline already reconciling; left running")
wait_until(lambda: exists(f"{FQ['rtstream']}.recon_results") and exists(f"{FQ['rtstream']}.remediations"),
           "recon_results + remediations")

# ── 6. serving view ───────────────────────────────────────────────────────────
RS, ST = FQ["rtstream"], FQ["stream"]
spark.sql(f"""
CREATE OR REPLACE VIEW {RS}.trade_recon_summary_live
COMMENT 'One row per trade booked today with its live reconciliation rollup: open, remediated and high-severity breaks across the eight checks. The app reads it through the Real-Time warehouse.'
AS
WITH latest_day AS (SELECT max(to_date(trade_ts)) AS d FROM {RS}.recon_results),
rr AS (
  SELECT trade_id, domain,
         max(CASE WHEN status='BREAK' THEN 1 ELSE 0 END) AS is_break,
         max(CASE WHEN status='PASS'  THEN 1 ELSE 0 END) AS is_pass,
         max(CASE WHEN status='BREAK' AND severity='HIGH' THEN 1 ELSE 0 END) AS is_high,
         max(trade_ts) AS rt_trade_ts
  FROM {RS}.recon_results
  WHERE to_date(trade_ts) = (SELECT d FROM latest_day)
  GROUP BY trade_id, domain),
rem AS (
  SELECT trade_id, domain, max(remediated_ts) AS remediated_ts,
         max_by(resolution_kind, remediated_ts) AS resolution_kind
  FROM {RS}.remediations
  WHERE to_date(remediated_ts) = (SELECT d FROM latest_day)
  GROUP BY trade_id, domain),
dom AS (
  SELECT rr.trade_id, rr.domain, rr.is_break, rr.is_pass, rr.is_high, rr.rt_trade_ts,
         CASE WHEN rem.remediated_ts IS NOT NULL THEN 1 ELSE 0 END AS is_remediated, rem.remediated_ts
  FROM rr LEFT JOIN rem ON rr.trade_id = rem.trade_id AND rr.domain = rem.domain),
agg AS (
  SELECT trade_id,
         CAST(sum(is_pass) AS bigint) AS pass_count,
         CAST(sum(CASE WHEN is_break=1 AND is_remediated=0 THEN 1 ELSE 0 END) AS bigint) AS break_count,
         CAST(sum(CASE WHEN is_break=1 AND is_remediated=1 THEN 1 ELSE 0 END) AS bigint) AS remediated_count,
         CAST(sum(is_break) AS bigint) AS detected_break_count,
         CAST(0 AS bigint) AS pending_count, CAST(0 AS bigint) AS na_count,
         CAST(sum(CASE WHEN is_break=1 AND is_remediated=0 AND is_high=1 THEN 1 ELSE 0 END) AS bigint) AS high_sev_count,
         concat_ws(',', sort_array(collect_set(CASE WHEN is_break=1 AND is_remediated=0 THEN domain END))) AS breaking_domains,
         CAST(count(*) AS bigint) AS _checks_seen,
         max(rt_trade_ts) AS rt_trade_ts, max(remediated_ts) AS last_remediated_ts
  FROM dom GROUP BY trade_id)
SELECT b.trade_id, b.tradehub_id, b.order_id, b.book, b.cl_ord_id, b.security_id,
       b.asset_class, b.ticker, b.isin, b.cusip, b.currency, b.side, b.quantity,
       b.price, b.gross_amount, b.net_amount, b.commission, b.fees,
       CAST(a.rt_trade_ts AS date) AS trade_date,
       -- book_seed carries the seed day's dates; trade_date is re-dated to the streamed day, so
       -- settle on the same cycle (T+1 equities, T+2 the rest) in business days after it.
       CASE WHEN datediff(b.settle_date, b.trade_date) >= 1 THEN element_at(filter(
         sequence(date_add(CAST(a.rt_trade_ts AS date), 1),
                  date_add(CAST(a.rt_trade_ts AS date), datediff(b.settle_date, b.trade_date) + 4)),
         x -> dayofweek(x) NOT IN (1, 7)), datediff(b.settle_date, b.trade_date))
       ELSE CAST(a.rt_trade_ts AS date) END AS settle_date,
       b.counterparty_id, b.counterparty_lei, b.account_id,
       b.legal_entity, b.custodian_id, b.ssi_id, b.trader, b.venue, b.order_status,
       b.fix_msg_count, b.notional, a.rt_trade_ts AS trade_ts,
       a.break_count, a.high_sev_count, a.pending_count, a.pass_count, a.na_count,
       a.remediated_count, a.detected_break_count, a.last_remediated_ts,
       CASE WHEN a.break_count>0 THEN 'BREAK' WHEN a._checks_seen<8 THEN 'PENDING' ELSE 'RECONCILED' END AS overall_status,
       CASE WHEN a.high_sev_count>0 THEN 'HIGH' WHEN a.break_count>0 THEN 'MEDIUM' ELSE 'LOW' END AS priority,
       CAST(0 AS int) AS age_days,
       a.breaking_domains, b.source_pod, b.pod_code, b.pod_strategy,
       b.clearing_broker_id, b.clearing_broker_name
FROM {ST}.book_seed b JOIN agg a ON b.trade_id = a.trade_id""")
log("serving view trade_recon_summary_live ready")

# ── 7. grants for the app's service principal ─────────────────────────────────
app = w.apps.get(APP_NAME)
sp = APP_SP or app.service_principal_client_id
grants = [f"GRANT USE CATALOG ON CATALOG {CATALOG} TO `{sp}`"]
for fq in SCHEMAS:
    grants += [f"GRANT USE SCHEMA ON SCHEMA {fq} TO `{sp}`", f"GRANT SELECT ON SCHEMA {fq} TO `{sp}`"]
grants.append(f"GRANT SELECT, MODIFY ON TABLE {FQ['stream']}.remediation_events_raw TO `{sp}`")
for g in grants:
    try:
        spark.sql(g)
    except Exception as e:
        log(f"grant failed (needs an owner/admin to run): {g} :: {str(e)[:160]}")
log(f"app service principal {sp} granted")


# app_config holds what the app learns at runtime: the Genie space id (written by the
# deploy's register_genie run) and the Lakebase host (step 8).
CFG = f"{FQ['rtstream']}.app_config"
spark.sql(f"CREATE TABLE IF NOT EXISTS {CFG} (k STRING, v STRING)")
spark.sql(f"GRANT SELECT ON TABLE {CFG} TO `{sp}`")


# ── 8. Lakebase case-workflow store (optional) ────────────────────────────────
# The app reads and writes public.break_workflow as its own service principal, which
# needs a Postgres role on the instance (OAuth login) plus grants on the table.
if LAKEBASE_INSTANCE:
    import uuid as _uuid2
    import psycopg
    try:
        w.api_client.do("POST", f"/api/2.0/database/instances/{LAKEBASE_INSTANCE}/roles",
                        body={"name": sp, "identity_type": "SERVICE_PRINCIPAL"})
        log("Lakebase role created for the app")
    except Exception as e:
        if "exist" not in str(e).lower():
            raise
        log("Lakebase role for the app already exists")
    inst = w.api_client.do("GET", f"/api/2.0/database/instances/{LAKEBASE_INSTANCE}")
    token = w.api_client.do("POST", "/api/2.0/database/credentials",
                            body={"instance_names": [LAKEBASE_INSTANCE], "request_id": str(_uuid2.uuid4())})["token"]
    me = w.current_user.me().user_name
    pg = dict(host=inst["read_write_dns"], port=5432, user=me, password=token, sslmode="require", connect_timeout=30)
    try:
        conn = psycopg.connect(dbname=LAKEBASE_DB, **pg)
    except psycopg.OperationalError as e:
        if "does not exist" not in str(e):
            raise
        with psycopg.connect(dbname="databricks_postgres", autocommit=True, **pg) as admin:
            admin.execute(f'CREATE DATABASE "{LAKEBASE_DB}"')
        log(f"Lakebase database {LAKEBASE_DB} created")
        conn = psycopg.connect(dbname=LAKEBASE_DB, **pg)
    ddl = open(os.path.join(os.path.dirname(SEED_DIR.rstrip("/")), "scripts", "lakebase_break_workflow.sql")).read()
    with conn:
        conn.execute(ddl)
        conn.execute(f'GRANT USAGE ON SCHEMA public TO "{sp}"')
        conn.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON public.break_workflow TO "{sp}"')
    spark.sql(f"MERGE INTO {CFG} t USING (SELECT 'lakebase_host' AS k, '{inst['read_write_dns']}' AS v) s "
              "ON t.k = s.k WHEN MATCHED THEN UPDATE SET v = s.v WHEN NOT MATCHED THEN INSERT *")
    log(f"Lakebase {LAKEBASE_INSTANCE}/{LAKEBASE_DB}: break_workflow ready and granted to the app")

# ── 9. document the tables in Unity Catalog ──────────────────────────────────
# One comment per table this job creates, so Catalog Explorer, search, lineage and Genie
# all describe them the same way. The pipeline's tables carry theirs in the pipeline code.
FEEDS = {  # feed -> what it is, and the book field it is reconciled against
    "nyfix": ("NYFIX matching and confirmation feed", "price"),
    "accounting": ("internal accounting (back-office) feed", "quantity"),
    "settlement": ("settlement agent feed", "net settlement amount"),
    "custodian": ("custodian positions feed", "signed position change"),
    "nostro": ("nostro cash statement feed", "net cash amount"),
    "margin": ("counterparty margin and collateral feed", "required collateral"),
    "valuation": ("independent price verification (valuation and P&L) feed", "mark"),
    "reg": ("regulatory reporting (trade repository) feed", "notional"),
}
SRC = {"nyfix": "src_nyfix_matching", "accounting": "src_accounting", "settlement": "src_settlement",
       "custodian": "src_custodian_positions", "nostro": "src_nostro_cash", "margin": "src_margin_collateral",
       "valuation": "src_valuation_pnl", "reg": "src_reg_reporting"}
SEED_DAY = "the seed trading day (2026-09-11)"
COMMENTS = {
    f"{FQ['stream']}.book_seed": f"Synthetic book of record: 30,000 trades from {SEED_DAY} that the producer replays onto every day. Generated data, no customer or market data.",
    f"{FQ['stream']}.stream_book_raw": "Our booked trades as they stream in, append-only. The producer appends each trade at its time of day (event_ts, ET); the reconciliation pipeline reads it as a stream.",
    f"{FQ['stream']}.remediation_events_raw": "Append-only log of operator remediations from the app's Mark remediated action. The pipeline reads it as a stream: never update or delete rows.",
    f"{FQ['rt']}.break_detail": "Field-level detail behind each seeded break: field, our value, their value, tolerance.",
    f"{FQ['rt']}.daily_failure_history": f"Daily settlement failure rate across the book: synthetic multi-day history ending on {SEED_DAY}.",
    f"{FQ['rt']}.pod_daily_failure": f"Daily settlement failure rate per pod: synthetic multi-day history ending on {SEED_DAY}.",
    f"{FQ['rt']}.fact_readiness_check": "Settlement readiness per trade and resource (cash, securities, margin, FX, stock borrow): required and available amounts, shortfall, cure action, owner queue.",
    f"{FQ['recon']}.break_playbook": "Remediation guidance per root-cause reason code.",
    f"{FQ['recon']}.bronze_fix_execution_reports": "Raw FIX execution reports behind each order: exec type, order status, fills.",
    CFG: "Settings the app reads at runtime: the Genie space id and the Lakebase host.",
}
for feed, (what, field) in FEEDS.items():
    COMMENTS[f"{FQ['stream']}.stream_{feed}_raw"] = (
        f"The {what} as it streams in, append-only, at the feed's affirmation lag after booking. "
        f"Reconciled against the book's {field}.")
    COMMENTS[f"{FQ['rt']}.{SRC[feed]}"] = (
        f"Seed copy of the {what} for {SEED_DAY}; the producer replays it into stream_{feed}_raw.")
for t in ("trade_recon_summary", "recon_results", "break_detail", "daily_failure_history",
          "fact_readiness_check", "pod_daily_failure"):
    COMMENTS[f"{FQ['eod']}.eod_{t}"] = f"Frozen end-of-day snapshot of {SEED_DAY}: {t.replace('_', ' ')}. Static, for the End of Day tab."
documented = 0
for fq, text in COMMENTS.items():
    if not exists(fq):
        continue
    try:
        spark.sql(f"COMMENT ON TABLE {fq} IS '" + text.replace("\\", "\\\\").replace("'", "\\'") + "'")
        documented += 1
    except Exception as e:
        log(f"comment skipped on {fq} (needs MODIFY or ownership): {str(e)[:120]}")
log(f"documented {documented} tables in Unity Catalog")

log(f"done. Open the app: {app.url}")
