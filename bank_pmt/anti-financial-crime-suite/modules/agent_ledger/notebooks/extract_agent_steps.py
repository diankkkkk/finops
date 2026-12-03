# Databricks notebook source
# MAGIC %md
# MAGIC # Agent Ledger -- Extract Agentic Steps (Incremental Batch)
# MAGIC
# MAGIC Single scheduled notebook that incrementally processes new MLflow OTEL traces:
# MAGIC 1. Anti-join source spans against already-processed session_ids (COMPLETED/QUARANTINED); re-process IN_PROGRESS sessions
# MAGIC 2. **Persist** raw spans to `raw_spans` (append)
# MAGIC 3. Extract fields from OTEL spans and deep-clean I/O → **persist** to `clean_spans` (idempotent per session: replace-then-append, unique on session_id+span_id)
# MAGIC 4. Filter redundant framework spans and combine per session → **persist** to `combined_spans` (append)
# MAGIC 5. Three materialized `ai_query` calls per session (temp tables, dropped after use):
# MAGIC    - **Steps + summary extraction**: agentic steps with reasoning, evidence quotes, and a three-section use-case summary — one call, one schema
# MAGIC    - **Dependency resolution**: parent step relationships for the dependency graph
# MAGIC    - **Completion classification**: a session that reached a `decision` step is COMPLETED as a structural fact; the LLM decides only the sessions that did not
# MAGIC 6. Generate step_id UUIDs, resolve parent step numbers to step_ids, enrich with span-level model/token data
# MAGIC 7. Append to `agent_steps` and `agent_summary`; update status (COMPLETED / IN_PROGRESS / QUARANTINED after MAX_RETRIES)
# MAGIC 8. Trigger Lakebase synced-table pipelines (reverse ETL)

# COMMAND ----------

# MAGIC %pip install "databricks-sdk>=0.81" pyyaml "psycopg[binary]>=3.0" -q

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration

# COMMAND ----------

import json
import os
import yaml
from databricks.sdk import WorkspaceClient as _WC
from pyspark.sql import functions as F

# Stable run timestamp: every write stamps `extracted_at` with this value and
# every read filters by it, avoiding races with concurrent runs.
_this_run_ts = spark.sql("SELECT current_timestamp() AS ts").collect()[0]["ts"]
_THIS_RUN_TS_LIT = f"TIMESTAMP '{_this_run_ts.strftime('%Y-%m-%d %H:%M:%S.%f')}'"
print(f"This run timestamp: {_this_run_ts} (literal: {_THIS_RUN_TS_LIT})")

dbutils.widgets.text("catalog", "michael_uryukin", "Unity Catalog name")
dbutils.widgets.text("app_name", "agent-ledger", "Databricks App name (for deep links)")
dbutils.widgets.text("use_case_name", "", "Filter to a specific use case (leave empty for all)")
dbutils.widgets.text(
    "parent_run_id", "", "Filter to one producer run ID (leave empty for all)"
)
# 0 = no cap. A positive value extracts at most that many sessions — for testing a change in minutes rather
# than discovering on the full backlog that the first call was impossible.
dbutils.widgets.text("max_sessions", "0", "Cap sessions per run (0 = all; for testing)")
dbutils.widgets.dropdown(
    "allow_partial_extraction", "false", ["false", "true"],
    "Continue when individual sessions fail AI extraction",
)


catalog = dbutils.widgets.get("catalog")
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
_single = (dbutils.widgets.get("schema_mode").strip() or "multi") == "single"
_demo_schema = dbutils.widgets.get("demo_schema").strip()
import os as _os
_os.environ["SCHEMA_MODE"] = dbutils.widgets.get("schema_mode").strip() or "multi"
_os.environ["DEMO_SCHEMA"] = _demo_schema
if _single and not _demo_schema:
    raise ValueError("schema_mode=single requires demo_schema")
_PREFIX = {"silver": "silver_", "gold": "gold_", "reference": "reference_", "audit": "audit_",
           "reporting": "reporting_", "governance": "governance_", "agent_ledger": "agent_ledger_",
           "agent_ledger_pg": "pg_", "investigations_demo": "inv_", "reporting_demo": "rep_"}
def _fq3(cat, schema, table):
    """Single-mode-aware fully-qualified name for an arbitrary catalog (mirrors agent_framework.schema.fq)."""
    if _single:
        return f"{cat}.{_demo_schema}.{_PREFIX[schema]}{table}"
    return f"{cat}.{schema}.{table}"
def _fq(schema, table):
    return _fq3(catalog, schema, table)

app_name = dbutils.widgets.get("app_name")
ALLOW_PARTIAL_EXTRACTION = dbutils.widgets.get("allow_partial_extraction").strip().lower() == "true"
PARENT_RUN_ID = dbutils.widgets.get("parent_run_id").strip()
if not catalog:
    raise ValueError("catalog widget must be set")
if not app_name:
    raise ValueError("app_name widget must be set")

SCHEMA = "agent_ledger"
FQN = f"{catalog}.{SCHEMA}"
_SYNCED_SCHEMA = "agent_ledger_pg"
FQN_PG = f"{catalog}.{_SYNCED_SCHEMA}"

_nb_path = dbutils.notebook.entry_point.getDbutils().notebook().getContext().notebookPath().get()
_bundle_root = os.path.dirname(os.path.dirname(_nb_path))

with open(f"/Workspace{_bundle_root}/configs/agent_ledger.yaml") as _f:
    _cfg = yaml.safe_load(_f)

MODEL_ENDPOINT = _cfg["model_endpoint"]
GRAPH_MODEL_ENDPOINT = _cfg.get("graph_model_endpoint") or MODEL_ENDPOINT


# Endpoints that accept no modelParameters. Matched on a substring of the endpoint name because the family is
# the property that decides it, not one version: opus-4-8 refuses temperature and so will its successors.
_NO_MODEL_PARAMETER_MARKERS = ("opus-4-8", "opus-5")


def _preflight_ai_query(endpoint: str, response_format: str, model_parameters: str) -> None:
    """Prove ONE ai_query call works before spending a full pass discovering it does not.

    Every argument here is identical for every trace — the endpoint, the response schema, the model
    parameters — so a call the model refuses is refused for all of them. But ``failOnError => false`` turns
    that refusal into a NULL row rather than an error, and the only guard fires after every trace has been
    attempted: a rejected parameter cost a two-hour run to report what call #1 already knew.

    So one throwaway call runs first, on a fixed prompt, and its ``errorMessage`` is raised. Fail-fast on the
    cause rather than fail-slow on the symptom.
    """
    probe = f"""
        SELECT ai_query('{endpoint}',
            'Extraction preflight. Return one step named preflight with any summary.',
            responseFormat => '{response_format}',
            {model_parameters}
            failOnError => false) AS _resp
    """
    row = spark.sql(probe).collect()[0]
    resp = row["_resp"]
    err = None
    if resp is None:
        err = "the call returned nothing at all"
    else:
        # The response is a JSON string carrying result + errorMessage; a refusal populates the latter.
        try:
            parsed = json.loads(resp) if isinstance(resp, str) else dict(resp.asDict())
        except (TypeError, ValueError):
            parsed = {}
        if parsed.get("result") is None:
            err = parsed.get("errorMessage") or "the model returned no result and stated no reason"
    if err:
        raise RuntimeError(
            f"ai_query preflight failed on {endpoint!r}: {err}. Every trace would fail the same way, so the "
            f"run is stopped here rather than after attempting all of them. Fix the endpoint or the "
            f"parameters in configs/agent_ledger.yaml.")
    print(f"ai_query preflight OK on {endpoint}")


def _model_parameters(endpoint: str, temperature: float) -> str:
    """The ``modelParameters`` argument for ``ai_query``, or '' where this model takes none.

    Temperature is pinned low because an extraction that varies between runs makes the ledger's account of a
    session unreproducible — two readers comparing the same case would see different steps. But not every
    endpoint accepts it: a reasoning model rejects the parameter outright ("The model does not support the
    parameter(s): temperature"), and because ``failOnError => false`` turns that into a NULL response, every
    trace came back empty and the run only failed after attempting all of them — two hours to learn that
    call #1 was impossible.

    So the parameter is omitted for models that refuse it rather than passed and lost. Determinism drops for
    those endpoints, which is a real cost, and the alternative is not extracting at all.
    """
    if any(marker in endpoint for marker in _NO_MODEL_PARAMETER_MARKERS):
        return ""
    max_tokens = int(_cfg.get("max_output_tokens", 16000))
    return (
        "modelParameters => named_struct("
        f"'temperature', {temperature}, 'max_tokens', {max_tokens}),"
    )

# How many extraction runs an IN_PROGRESS session gets before it's quarantined for review.
MAX_RETRIES = 5

_wc = _WC()

# Read the registered use cases. In multi mode they are visible through the UC foreign table over the
# Lakebase Postgres table. In single mode that foreign table cannot exist (a UC foreign table's Postgres
# destination mirrors its UC name, and no UC name maps to the agent_ledger_pg Postgres schema), so read
# the Postgres table directly — the same table the app and register_use_case job read/write.
_ruc_columns = ("name", "source_catalog", "source_schema", "source_table",
                "verbosity", "prompt_guide", "trace_tag_key", "trace_tag_value")
if _single:
    import psycopg
    import uuid as _uuid_ruc
    _ruc_instance = dbutils.widgets.get("lakebase_instance_name").strip()
    _ruc_inst = _wc.database.get_database_instance(name=_ruc_instance)
    _ruc_cred = _wc.database.generate_database_credential(
        request_id=str(_uuid_ruc.uuid4()), instance_names=[_ruc_instance])
    with psycopg.connect(host=_ruc_inst.read_write_dns, dbname="databricks_postgres",
                         user=_wc.current_user.me().user_name, password=_ruc_cred.token,
                         sslmode="require", autocommit=True) as _ruc_conn:
        _rows = [
            dict(zip(_ruc_columns, _row))
            for _row in _ruc_conn.execute(
                f"SELECT {', '.join(_ruc_columns)} FROM agent_ledger_pg.registered_use_cases"
            ).fetchall()
        ]
else:
    _rows = [
        r.asDict()
        for r in spark.sql(f"""
            SELECT {', '.join(_ruc_columns)}
            FROM {_fq('agent_ledger_pg', 'registered_use_cases')}
        """).collect()
    ]

if not _rows:
    raise RuntimeError("No use cases registered. Register at least one via the app UI.")

_filter_uc = dbutils.widgets.get("use_case_name").strip()
if _filter_uc:
    _rows = [r for r in _rows if r["name"] == _filter_uc]
    if not _rows:
        raise ValueError(f"Use case '{_filter_uc}' not found in registered_use_cases")
    print(f"Filtering to use case: {_filter_uc}")

USE_CASES = [
    {
        "name": r["name"],
        "source_table": _fq3(r['source_catalog'], r['source_schema'], r['source_table']),
        "source_catalog": r["source_catalog"],
        "source_schema": r["source_schema"],
        "verbosity": float(r["verbosity"]),
        "prompt_guide": r["prompt_guide"] or "",
        "trace_tag_key": r["trace_tag_key"] or "",
        "trace_tag_value": r["trace_tag_value"] or "",
    }
    for r in _rows
]


def _verbosity_instruction(v):
    if v <= 0.2:
        return "Be extremely concise. Use 1-2 words for summaries, minimal key_facts."
    if v <= 0.4:
        return "Be moderately detailed. Use 1-2 sentences for summaries, include 2-4 key_facts with specific values."
    if v <= 0.6:
        return "Be detailed. Use 2-3 sentences for summaries, include 3-6 key_facts with specific values."
    if v <= 0.8:
        return "Be comprehensive. Use 3-5 sentences for summaries, include 4-7 key_facts with specific values."
    return "Be exhaustive. Use 5-10 sentences for summaries, include 5-8 key_facts with specific values."


RAW_SPANS_TABLE = f"{_fq('agent_ledger', 'raw_spans')}"
CLEAN_TABLE = f"{_fq('agent_ledger', 'clean_spans')}"
COMBINED_TABLE = f"{_fq('agent_ledger', 'combined_spans')}"
STEPS_TABLE = f"{_fq('agent_ledger', 'agent_steps')}"
SUMMARY_TABLE = f"{_fq('agent_ledger', 'agent_summary')}"
# Sentinel table for sessions deliberately skipped (e.g., oversized traces).
# Included in the anti-join so they are not reprocessed on every run.
SKIPPED_TABLE = f"{_fq('agent_ledger', '_skipped_sessions')}"
EXTRACTION_FAILURES_TABLE = f"{_fq('agent_ledger', '_extraction_failures')}"

_app_info = _wc.apps.get(name=app_name)
if not _app_info.url:
    raise RuntimeError(f"App '{app_name}' has no URL — is it deployed?")
APP_BASE_URL = _app_info.url.rstrip("/")
if not APP_BASE_URL.startswith(("http://", "https://")):
    raise RuntimeError(f"APP_BASE_URL missing scheme: '{APP_BASE_URL}'")


for uc in USE_CASES:
    print(f"Use case: {uc['name']} (source: {uc['source_table']}, verbosity: {uc['verbosity']})")
print(f"Model: {MODEL_ENDPOINT} | Graph: {GRAPH_MODEL_ENDPOINT}")
print(f"App base URL: {APP_BASE_URL}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Incremental Read -- Only New Trace Spans

# COMMAND ----------

from functools import reduce

source_dfs = [
    spark.table(uc["source_table"])
        .withColumn("use_case_name", F.lit(uc["name"]))
        .withColumn("attributes", F.to_json(F.col("attributes")))
        .withColumn("events", F.to_json(F.col("events")))
        .withColumn("links", F.to_json(F.col("links")))
        .withColumn("status", F.to_json(F.col("status")))
        .withColumn("resource", F.to_json(F.col("resource")))
        .withColumn("instrumentation_scope", F.to_json(F.col("instrumentation_scope")))
    for uc in USE_CASES
]
source = reduce(lambda a, b: a.unionByName(b, allowMissingColumns=True), source_dfs)

# --- Enrich with session_id from mlflow_experiment_trace_metadata ---
# A single logical workflow may produce multiple trace_ids when split by
# human review (LangGraph interrupt).  The mlflow.trace.session tag links
# them.  We derive session_id = COALESCE(session_tag, trace_id) so that
# all downstream grouping operates on complete workflows.
_metadata_dfs = []
for _uc in USE_CASES:
    # source_table is already the fully-qualified PHYSICAL name; the trace metadata table is its sibling
    # (same catalog.schema, _otel_spans -> _trace_metadata). Swap the suffix on the resolved name — do
    # NOT re-run it through _fq3, which would apply the single-mode prefix a second time.
    _meta_table = _uc["source_table"].replace("_otel_spans", "_trace_metadata")
    if spark.catalog.tableExists(_meta_table):
        # `trace_metadata` is a MAP/STRUCT in older MLflow trace schemas but a
        # VARIANT in newer ones (e.g. MLflow 3 UC tracing — as produced by the
        # customer-onboarding experiment). Pick the right accessor per table so
        # extraction works across both schemas (getItem() can't read VARIANT).
        _meta_df = spark.table(_meta_table)
        _md_type = dict(_meta_df.dtypes).get("trace_metadata", "")
        if _md_type.startswith("variant"):
            _session_col = F.expr(
                "try_variant_get(trace_metadata, '$[\"mlflow.trace.session\"]', 'string')"
            )
        else:
            _session_col = F.col("trace_metadata").getItem("mlflow.trace.session")
        # Application correlation belongs to trace tags, while
        # mlflow.trace.session belongs to trace_metadata. Preserve the exact
        # producer-supplied run ID; never infer it from timestamps or IDs.
        _tags_type = dict(_meta_df.dtypes).get("tags", "")

        def _tag_value(key: str):
            if _tags_type.startswith("variant"):
                escaped_key = key.replace('"', '\\"')
                return F.expr(
                    f"try_variant_get(tags, '$[\"{escaped_key}\"]', 'string')"
                )
            return F.col("tags").getItem(key)

        _parent_run_col = _tag_value("afc.parent_run_id")
        _tag_matches = F.lit(True)
        if _uc["trace_tag_key"]:
            _tag_matches = _tag_value(_uc["trace_tag_key"]) == F.lit(
                _uc["trace_tag_value"]
            )
        # Tag with use_case_name so two use cases sharing a trace_id resolve
        # to the correct session independently.
        _metadata_dfs.append(
            _meta_df.where(_tag_matches).select(
                "trace_id",
                _session_col.alias("_session_id"),
                _parent_run_col.alias("parent_run_id"),
                F.lit(True).alias("_trace_tag_matched"),
            ).withColumn("use_case_name", F.lit(_uc["name"]))
        )

if _metadata_dfs:
    # Dedupe and join on (trace_id, use_case_name) composite key.
    _all_meta = reduce(lambda a, b: a.unionByName(b), _metadata_dfs) \
        .dropDuplicates(["trace_id", "use_case_name"])
    source = source.join(
        F.broadcast(_all_meta), on=["trace_id", "use_case_name"], how="left"
    )
    _requires_tag = [uc["name"] for uc in USE_CASES if uc["trace_tag_key"]]
    if _requires_tag:
        source = source.where(
            (~F.col("use_case_name").isin(_requires_tag))
            | F.coalesce(F.col("_trace_tag_matched"), F.lit(False))
        )
    source = source.withColumn(
        "session_id", F.coalesce(F.col("_session_id"), F.col("trace_id"))
    ).drop("_session_id", "_trace_tag_matched")
else:
    if any(uc["trace_tag_key"] for uc in USE_CASES):
        raise RuntimeError(
            "A registered use case requires trace-tag selection, but no trace metadata table exists"
        )
    source = source.withColumn("session_id", F.col("trace_id")).withColumn(
        "parent_run_id", F.lit(None).cast("string")
    )

# Optional operational scope for a repeatable, targeted backfill.  The value is
# producer-supplied trace metadata, not a KYC convention; any registered agent
# can correlate a group of sessions this way.  Apply it before incremental-state
# and growth calculations so every subsequent table is confined to the run.
if PARENT_RUN_ID:
    source = source.where(F.col("parent_run_id") == F.lit(PARENT_RUN_ID))
    print(f"Filtering to producer parent run: {PARENT_RUN_ID}")

# Drop decision-marker stub traces from the summary/steps/clean_spans pipeline.
# The producing agent stamps a standalone 'agent_decision' span as its own
# 1-span trace (no mlflow.trace.session tag), which would otherwise surface as
# an orphan IN_PROGRESS session — re-extracted (ai_query) every run until it
# quarantines, and piling up one junk row per decision at scale. We exclude only
# traces composed ENTIRELY of marker spans, so real work (e.g. the human-review
# resume, whose 'human_review_decision' span wraps actual pipeline spans and
# groups under the case via thread_id) is untouched. The decision-promotion step
# reads these markers' attributes directly from the raw source table, so dropping
# them here does not affect agent_decisions.
_MARKER_SPANS = ("agent_decision", "human_review_decision")
_marker_only_traces = (
    source.groupBy("trace_id")
    .agg(F.min(F.when(F.col("name").isin(*_MARKER_SPANS), F.lit(1)).otherwise(F.lit(0))).alias("_all_marker"))
    .where(F.col("_all_marker") == 1)
    .select("trace_id")
)
source = source.join(F.broadcast(_marker_only_traces), on="trace_id", how="left_anti")

print(f"Distinct sessions in source: {source.select('session_id').distinct().count()}")

# Anti-join: skip COMPLETED/QUARANTINED sessions that are DONE GROWING. Also skip sessions in
# SKIPPED_TABLE. IN_PROGRESS sessions are NOT skipped — they are re-processed every run
# so they can be promoted to COMPLETED if they now have a final outcome.
spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {SKIPPED_TABLE} (
        session_id STRING,
        reason STRING,
        skipped_at TIMESTAMP
    ) USING DELTA
""")
spark.sql(f"""
    CREATE TABLE IF NOT EXISTS {EXTRACTION_FAILURES_TABLE} (
        session_id STRING,
        reason STRING,
        failed_at TIMESTAMP
    ) USING DELTA
""")

# Sessions the source has MORE of than the ledger holds: a trace belonging to the session that no previous
# extract recorded. Those are re-processed however their status reads, because a session does not stop
# producing spans when it first reaches a conclusion — a human-in-the-loop journey traces the reviewer's
# decision, and any pass they send the case back for, under the same session id hours or days later.
#
# Read from the trace ids the summary already records, so this needs no knowledge of what a use case does
# after a decision: "the span set grew" is a fact about the spans. Cheap enough to compute every run — one
# distinct pair per (session, trace) on each side.
_GROWING_TEMP = f"{_fq('agent_ledger', '_tmp_growing_')}{_this_run_ts.strftime('%Y%m%d%H%M%S')}"
if spark.catalog.tableExists(SUMMARY_TABLE):
    source.select("session_id", "trace_id").distinct().createOrReplaceTempView("_src_session_traces")
    spark.sql(f"""
        CREATE TABLE {_GROWING_TEMP} USING DELTA AS
        WITH known AS (
            SELECT session_id, EXPLODE(trace_ids) AS trace_id FROM {SUMMARY_TABLE}
        ),
        -- a (session, trace) pair the source has and no previous extract recorded
        unseen AS (
            SELECT src.session_id, src.trace_id
              FROM _src_session_traces src
              LEFT ANTI JOIN known k
                ON k.session_id = src.session_id AND k.trace_id = src.trace_id
        )
        -- scoped to sessions the ledger already holds: an entirely new session is not "growing", it is new,
        -- and the status anti-join never excluded it in the first place
        SELECT DISTINCT u.session_id
          FROM unseen u
          JOIN (SELECT DISTINCT session_id FROM known) k ON k.session_id = u.session_id
    """)
else:
    spark.sql(f"CREATE TABLE {_GROWING_TEMP} (session_id STRING) USING DELTA")
_growing_count = spark.table(_GROWING_TEMP).count()
if _growing_count:
    print(f"{_growing_count} already-extracted session(s) have grown since — re-processing so the steps "
          f"added after their conclusion (a reviewer's decision, a re-review pass) reach the ledger")

# Collect existing IN_PROGRESS retry counts so we can increment them.
_prev_retry_counts: dict[str, int] = {}
if spark.catalog.tableExists(SUMMARY_TABLE):
    _in_progress_rows = spark.sql(f"""
        SELECT session_id, COALESCE(retry_count, 0) AS retry_count
        FROM {SUMMARY_TABLE}
        WHERE status IS NULL OR status = 'IN_PROGRESS'
    """).collect()
    _prev_retry_counts = {r["session_id"]: r["retry_count"] for r in _in_progress_rows}

    # Every session about to be re-extracted: the IN_PROGRESS ones, and the concluded ones whose span set has
    # grown since. Both are re-processed WHOLE — a session is extracted as one journey, so its steps are
    # rewritten rather than added to — and both must therefore be cleared first, or the run appends a second
    # copy and the session renders with every step twice.
    _reextract = sorted(set(_prev_retry_counts) | {r["session_id"] for r in spark.table(_GROWING_TEMP)
                                                   .select("session_id").collect()})
    if _reextract:
        print(f"Re-extracting {len(_reextract)} session(s): {len(_prev_retry_counts)} IN_PROGRESS, "
              f"{_growing_count} grown since their last extract")
        _ip_ids_sql = "('" + "','".join(_reextract) + "')"
        spark.sql(f"DELETE FROM {STEPS_TABLE}   WHERE session_id IN {_ip_ids_sql}")
        spark.sql(f"DELETE FROM {SUMMARY_TABLE} WHERE session_id IN {_ip_ids_sql}")
        print("  Cleared their old steps + summary (re-extracted whole below)")

# Steps belonging to no summary at all, cleared before anything is written. The clean-slate above is keyed on
# a session HAVING a summary row, so a run whose steps landed and whose summary did not leaves steps nothing
# will ever delete — and the next successful run appends a SECOND full set. The session then renders with
# every step twice, in two interleaved copies of one journey, which reads as an agent that did all its work
# again. Keyed on the orphaning rather than on any one cause, so it repairs whatever produced it.
if spark.catalog.tableExists(STEPS_TABLE) and spark.catalog.tableExists(SUMMARY_TABLE):
    _orphans = spark.sql(f"""
        SELECT DISTINCT st.session_id
        FROM {STEPS_TABLE} st
        LEFT ANTI JOIN {SUMMARY_TABLE} s ON s.session_id = st.session_id
    """).collect()
    if _orphans:
        _orphan_ids = [r["session_id"] for r in _orphans]
        print(f"WARNING: {len(_orphan_ids)} session(s) have steps with no summary — a previous run wrote "
              f"steps and failed before its summary. Clearing so they re-extract once: {_orphan_ids}")
        _orphan_sql = "('" + "','".join(_orphan_ids) + "')"
        spark.sql(f"DELETE FROM {STEPS_TABLE} WHERE session_id IN {_orphan_sql}")

_existing_session_ids = None
_existing_count = 0
_processed_parts = []
if spark.catalog.tableExists(SUMMARY_TABLE):
    # Only skip sessions that are fully done (COMPLETED or QUARANTINED) AND whose span set has stopped
    # growing. A session keeps producing spans after it first reaches a conclusion: a human-in-the-loop
    # journey traces the reviewer's decision — and any pass they send the case back for — under the SAME
    # session, hours or days later. Skipping on status alone freezes such a session at whatever the extract
    # happened to catch, and the human half never enters the ledger at all: the anti-join runs before the raw
    # spans are saved, so nothing downstream can recover it.
    #
    # "Stopped growing" is read from the trace ids, which the summary already records — a session whose
    # source spans carry a trace this summary has never seen has more journey than the ledger holds. That is
    # a property of the SPANS, so it needs no knowledge of what any use case does after a decision.
    _processed_parts.append(
        f"SELECT DISTINCT s.session_id FROM {SUMMARY_TABLE} s "
        f"WHERE s.status IN ('COMPLETED', 'QUARANTINED', 'PENDING_DELETE') "
        f"  AND s.session_id NOT IN (SELECT session_id FROM {_GROWING_TEMP})"
    )
if spark.catalog.tableExists(SKIPPED_TABLE):
    _processed_parts.append(f"SELECT DISTINCT session_id FROM {SKIPPED_TABLE}")
if spark.catalog.tableExists(EXTRACTION_FAILURES_TABLE):
    _processed_parts.append(
        f"SELECT session_id FROM {EXTRACTION_FAILURES_TABLE} "
        f"GROUP BY session_id HAVING COUNT(*) >= {MAX_RETRIES}"
    )

if _processed_parts:
    _existing_session_ids = spark.sql(" UNION ".join(_processed_parts))
    _existing_count = _existing_session_ids.count()
    print(f"Already processed or skipped sessions (excluded from this run): {_existing_count}")
else:
    print("No existing output/skipped tables yet -- processing all sessions")

if _existing_session_ids is not None and _existing_count > 0:
    source = source.join(
        F.broadcast(_existing_session_ids), on="session_id", how="left_anti"
    )

_new_span_count = source.count()
print(f"New spans to process: {_new_span_count}")

if _new_span_count == 0:
    print("No new traces to process. Exiting.")
    dbutils.notebook.exit(json.dumps({"status": "no_new_traces", "new_traces": 0}))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Save Raw Spans

# COMMAND ----------

_source_to_write = source.withColumn("extracted_at", F.lit(_this_run_ts).cast("timestamp"))
if spark.catalog.tableExists(RAW_SPANS_TABLE):
    _existing_spans = spark.table(RAW_SPANS_TABLE).select("session_id", "span_id").distinct()
    _source_to_write = _source_to_write.join(
        F.broadcast(_existing_spans), on=["session_id", "span_id"], how="left_anti"
    )
_raw_new_count = _source_to_write.count()
_source_to_write.write.mode("append").option("mergeSchema", "true").saveAsTable(RAW_SPANS_TABLE)
_raw_total = spark.table(RAW_SPANS_TABLE).count()
print(f"Raw spans appended to {RAW_SPANS_TABLE}: {_raw_new_count} new (deduplicated), {_raw_total} total")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Extract Fields (span I/O kept verbatim; redundancy removed losslessly at combine)

# COMMAND ----------

from pyspark.sql.types import StringType

# ---------------------------------------------------------------------------
# G1 — generic, framework-portable prompt projection for ai_query.
#
# A history-accumulating agent re-sends the full message list (and the system
# prompt) to the model on every turn, and MLflow records the *full input of every
# span* — an O(turns^2) pile of BYTE-IDENTICAL copies that dominates combined_spans
# (~85% of it) and pushes large sessions past the model context window (38% of live
# sessions overflowed a 200k window before this change). G1 collapses those copies:
# within ONE session, the first occurrence of a content block is kept verbatim and
# every later byte-identical copy is replaced with a tiny pointer. It keys on
# repeated CONTENT, not on span types, so it is framework-agnostic and degrades
# safely — a producer that does not re-send history has no repeats and nothing is
# removed. The projection also replaces opaque binary payloads (for example an
# uploaded image represented as base64) with content metadata. The complete bytes
# remain in raw_spans/MLflow; sending them to a language model adds no semantic
# evidence and can exhaust the model context before extraction starts. Parsed text
# and every non-binary field remain available to the extractor.
#
# NOTE: the previous per-span `deep_clean` denylist was removed. It was not
# load-bearing (~0 accuracy effect, measured) and was the only lossy / fail-open
# stage — a hardcoded key denylist that was deleting real `additional_kwargs`
# tool-call content (e.g. function arguments). Span I/O is now kept verbatim; this
# content-aware prompt projection below is the only consumer-side reduction.
import base64
import hashlib
import re

_G1_MIN_BLOCK = 80  # only dedup reasonably large blocks; tiny scalars are left alone
_BINARY_MIN_CHARS = 4096
_DATA_URI = re.compile(
    r"^data:(?P<media_type>[^;,]+)?(?P<parameters>(?:;[^,]*)*);base64,(?P<data>.*)$",
    re.DOTALL | re.IGNORECASE,
)
_BASE64 = re.compile(r"^[A-Za-z0-9+/\-_\s]+={0,2}$")


def _g1_hash(s):
    return hashlib.md5(s.encode("utf-8")).hexdigest()[:8]


def _g1_is_message(d):
    return isinstance(d, dict) and ("role" in d or "content" in d)


def _binary_reference(value):
    """Return audit-safe metadata for an opaque binary string, else None.

    Detection is content-based rather than tied to KYC, documents, or a producer's
    field names. A high minimum length avoids classifying ordinary short identifiers
    as base64. Validation must succeed before anything is removed from the prompt.
    """
    if not isinstance(value, str) or len(value) < _BINARY_MIN_CHARS:
        return None

    match = _DATA_URI.match(value)
    media_type = None
    encoded = value
    if match:
        media_type = match.group("media_type") or "application/octet-stream"
        encoded = match.group("data")
    elif not _BASE64.fullmatch(value):
        return None

    compact = re.sub(r"\s+", "", encoded)
    if len(compact) < _BINARY_MIN_CHARS:
        return None
    try:
        decoded = base64.b64decode(compact, altchars=b"-_", validate=True)
    except (ValueError, base64.binascii.Error):
        return None
    if not decoded:
        return None
    return {
        "_binary_payload_omitted": True,
        "media_type": media_type or "application/octet-stream",
        "byte_size": len(decoded),
        "sha256": hashlib.sha256(decoded).hexdigest(),
    }


def _g1_walk(node, seen):
    if isinstance(node, dict):
        if _g1_is_message(node):
            blob = json.dumps(node, sort_keys=True, ensure_ascii=False)
            if len(blob) >= _G1_MIN_BLOCK:
                h = _g1_hash(blob)
                if h in seen:
                    return {"_repeat": h}
                seen.add(h)
        return {k: _g1_walk(v, seen) for k, v in node.items()}
    if isinstance(node, list):
        return [_g1_walk(x, seen) for x in node]
    if isinstance(node, str) and len(node) >= _G1_MIN_BLOCK:
        binary = _binary_reference(node)
        if binary is not None:
            return binary
        h = _g1_hash(node)
        if h in seen:
            return f"[repeat:{h}]"
        seen.add(h)
        return node
    return node


def _g1_dedup_combined(combined_spans):
    """Build the bounded semantic projection sent to the extraction model.

    Takes and returns the combined_spans JSON-array string. Preserves array order
    and length (so the parallel span_id_map stays valid). Repeated content becomes
    a pointer and validated binary content becomes an audit reference. Fails safe:
    unparseable input is returned unchanged.
    """
    if not combined_spans:
        return combined_spans
    try:
        spans = json.loads(combined_spans)
    except (json.JSONDecodeError, TypeError):
        return combined_spans
    seen = set()
    for sp in spans:
        if not isinstance(sp, dict):
            continue
        if sp.get("inputs") is not None:
            sp["inputs"] = _g1_walk(sp["inputs"], seen)
        if sp.get("outputs") is not None:
            sp["outputs"] = _g1_walk(sp["outputs"], seen)
    return json.dumps(spans, ensure_ascii=False, separators=(",", ":"))


# Registered for use inside the Phase-7 combine SQL (wraps the combined_spans array).
spark.udf.register("agent_ledger_g1_dedup", _g1_dedup_combined, StringType())


def _attr_fallback(attrs_col, substring):
    """Return the first value from a map<string,string> whose key contains `substring`."""
    matching_keys = F.filter(F.map_keys(attrs_col), lambda k: k.contains(substring))
    return F.when(F.size(matching_keys) > 0, attrs_col[F.element_at(matching_keys, 1)])


source = source.withColumn("attributes", F.from_json(F.col("attributes"), "MAP<STRING, STRING>"))
_attrs = F.col("attributes")

# Token usage. output_tokens and total_tokens from the provider/MLflow tokenUsage
# are sound, but the reported *input_tokens* is not trustworthy: observed traces
# carry input_tokens > total_tokens within the *same* tokenUsage object (e.g.
# {"input_tokens":229500,"output_tokens":154,"total_tokens":13654}), inflating
# super-linearly with prompt size. So we derive input as (total - output) whenever
# both are present — that identity holds for every well-formed usage record and
# repairs the malformed ones — and only fall back to the reported input_tokens
# when total/output are unavailable.
_raw_input_tokens = F.coalesce(
    F.get_json_object(_attrs["mlflow.chat.tokenUsage"], "$.input_tokens"),
    _attrs["llm.input_tokens"],
    _attrs["total_input_tokens"],
    _attrs["gen_ai.usage.input_tokens"],
    _attr_fallback(_attrs, "input_token"),
).cast("long")
_output_tokens = F.coalesce(
    F.get_json_object(_attrs["mlflow.chat.tokenUsage"], "$.output_tokens"),
    _attrs["llm.output_tokens"],
    _attrs["total_output_tokens"],
    _attrs["gen_ai.usage.output_tokens"],
    _attr_fallback(_attrs, "output_token"),
).cast("long")
_total_tokens = F.coalesce(
    F.get_json_object(_attrs["mlflow.chat.tokenUsage"], "$.total_tokens"),
    _attrs["llm.total_tokens"],
    _attrs["gen_ai.usage.total_tokens"],
    _attr_fallback(_attrs, "total_token"),
).cast("long")
_input_tokens = F.when(
    _total_tokens.isNotNull() & _output_tokens.isNotNull(),
    _total_tokens - _output_tokens,
).otherwise(_raw_input_tokens)

clean_df = (
    source
    .select(
        "trace_id", "session_id", "parent_run_id", "use_case_name", "span_id", "parent_span_id", "name", "kind",
        "start_time_unix_nano", "end_time_unix_nano",
        F.when(
            _attrs["mlflow.spanType"].startswith("["),
            F.get_json_object(_attrs["mlflow.spanType"], "$[0]")
        ).otherwise(
            _attrs["mlflow.spanType"]
        ).alias("span_type"),
        _attrs["mlflow.spanFunctionName"].alias("function_name"),
        F.coalesce(
            _attrs["mlflow.spanInputs"],
            _attrs["input.value"],
            _attrs["traceloop.entity.input"],
            _attrs["gen_ai.input.messages"],
        ).alias("inputs"),
        F.coalesce(
            _attrs["mlflow.spanOutputs"],
            _attrs["output.value"],
            _attrs["traceloop.entity.output"],
            _attrs["gen_ai.output.messages"],
        ).alias("outputs"),
        F.coalesce(
            _attrs["mlflow.llm.model"],
            _attrs["llm.model"],
            _attrs["model"],
            _attrs["gen_ai.request.model"],
            _attrs["gen_ai.response.model"],
            _attr_fallback(_attrs, "model"),
        ).alias("model_name"),
        _input_tokens.alias("input_tokens"),
        _output_tokens.alias("output_tokens"),
        _total_tokens.alias("total_tokens"),
    )
)

clean_df = clean_df.withColumn("extracted_at", F.lit(_this_run_ts).cast("timestamp"))
# A span is unique within a session; the Lakebase synced table enforces
# (session_id, span_id) as its primary key. Guarantee that invariant at the source.
clean_df = clean_df.dropDuplicates(["session_id", "span_id"])
# Idempotent per-session write: reprocessing a session (retry / quarantine re-run) must
# REPLACE its spans, not append. A blind append stacked duplicate (session_id, span_id)
# rows across runs (~49k accumulated), which later broke the synced-table PK sync.
# Delete this run's sessions first, then append — mirrors the rollback delete idiom below.
# AFC fold-in: the standalone ledger ran on a classic cluster and cache()'d clean_df here to avoid
# recomputing it for the distinct-collect + write. AFC jobs are SERVERLESS, where PERSIST/cache is
# not supported ([NOT_SUPPORTED_WITH_SERVERLESS]), so we drop the cache — the lazy plan is recomputed
# twice, which is negligible at the per-run span volume and keeps the write correct.
_clean_sessions = [r.session_id for r in clean_df.select("session_id").distinct().collect()]
if _clean_sessions and spark.catalog.tableExists(CLEAN_TABLE):
    _clean_ids_sql = "('" + "','".join(_clean_sessions) + "')"
    spark.sql(f"DELETE FROM {CLEAN_TABLE} WHERE session_id IN {_clean_ids_sql}")
clean_df.write.mode("append").option("mergeSchema", "true").saveAsTable(CLEAN_TABLE)
del clean_df, source
_clean_count = spark.table(CLEAN_TABLE).count()
print(f"Clean spans written to {CLEAN_TABLE} (idempotent per session): {_clean_count} total")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Filter Redundant Spans + Combine Per Trace

# COMMAND ----------

_vi_parts = []
_pg_parts = []
for _uc in USE_CASES:
    _n = _uc["name"].replace("'", "''")
    _vi = _verbosity_instruction(_uc["verbosity"]).replace("'", "''")
    _vi_parts.append(f"WHEN '{_n}' THEN '{_vi}'")
    if _uc["prompt_guide"]:
        _pg = _uc["prompt_guide"].replace("'", "''")
        _pg_parts.append(f"WHEN '{_n}' THEN 'Additional context for this use case: {_pg} '")
    else:
        _pg_parts.append(f"WHEN '{_n}' THEN ''")

_vi_default = _verbosity_instruction(0.5).replace("'", "''")
_VI_CASE = f"CASE use_case_name {' '.join(_vi_parts)} ELSE '{_vi_default}' END"
_PG_CASE = f"CASE use_case_name {' '.join(_pg_parts)} ELSE '' END"

_COMBINED_TEMP = f"{_fq('agent_ledger', '_combined_temp')}"

# --- Phase 1: filter to this run's spans ---
spark.sql(f"""
    CREATE OR REPLACE TEMP VIEW _this_run_spans AS
    SELECT * FROM {CLEAN_TABLE} WHERE extracted_at = {_THIS_RUN_TS_LIT}
""")

# --- Phase 2: count children per parent (single-child detection for structural wrappers) ---
spark.sql("""
    CREATE OR REPLACE TEMP VIEW _child_counts AS
    SELECT parent_span_id, session_id, COUNT(*) AS child_count
    FROM _this_run_spans
    WHERE parent_span_id IS NOT NULL AND parent_span_id != ''
    GROUP BY parent_span_id, session_id
""")

# --- Phase 3: flag redundant spans ---
# Rule 1: CHAIN/AGENT with exactly one child sharing the same inputs or outputs hash
#          (structural pass-through wrappers — e.g. RunnableSequence, call_model).
# Rule 2: empty CHAIN/AGENT with no inputs or outputs payload.
# Rule 3: implementation-detail span types that are never a decision step.
spark.sql("""
    CREATE OR REPLACE TEMP VIEW _classified_spans AS
    WITH structural_wrapper_ids AS (
        SELECT p.span_id
        FROM _this_run_spans p
        JOIN _child_counts cc
            ON p.span_id = cc.parent_span_id AND p.session_id = cc.session_id AND cc.child_count = 1
        JOIN _this_run_spans c
            ON c.parent_span_id = p.span_id AND c.session_id = p.session_id
        WHERE p.span_type IN ('CHAIN', 'AGENT')
          AND (
               MD5(COALESCE(p.inputs,  '')) = MD5(COALESCE(c.inputs,  ''))
            OR MD5(COALESCE(p.outputs, '')) = MD5(COALESCE(c.outputs, ''))
          )
    )
    SELECT *,
        CASE
            WHEN span_id IN (SELECT span_id FROM structural_wrapper_ids) THEN TRUE
            WHEN span_type IN ('CHAIN', 'AGENT')
             AND (inputs  IS NULL OR inputs  = '')
             AND (outputs IS NULL OR outputs = '') THEN TRUE
            WHEN span_type IN ('RERANKER', 'EMBEDDING') THEN TRUE
            ELSE FALSE
        END AS is_redundant
    FROM _this_run_spans
""")

# --- Phase 4: true session time bounds from ALL spans (wrappers are often outermost) ---
spark.sql("""
    CREATE OR REPLACE TEMP VIEW _session_bounds AS
    SELECT
        session_id,
        MIN(CAST(start_time_unix_nano AS BIGINT)) AS trace_start_time,
        MAX(CAST(end_time_unix_nano   AS BIGINT)) AS trace_end_time
    FROM _classified_spans
    GROUP BY session_id
""")

# --- Phase 5: assign stable span_index; deduplicate repeated inputs/outputs within session ---
spark.sql("""
    CREATE OR REPLACE TEMP VIEW _deduped_spans AS
    WITH ordered AS (
        SELECT *,
            ROW_NUMBER() OVER (
                PARTITION BY session_id ORDER BY start_time_unix_nano, span_id
            ) - 1 AS span_index
        FROM _classified_spans
        WHERE is_redundant = FALSE
    )
    SELECT *,
        MD5(COALESCE(inputs,  '')) AS inputs_hash,
        MD5(COALESCE(outputs, '')) AS outputs_hash,
        ROW_NUMBER() OVER (
            PARTITION BY session_id, MD5(COALESCE(inputs,  ''))
            ORDER BY start_time_unix_nano, span_id
        ) AS inputs_occurrence,
        ROW_NUMBER() OVER (
            PARTITION BY session_id, MD5(COALESCE(outputs, ''))
            ORDER BY start_time_unix_nano, span_id
        ) AS outputs_occurrence
    FROM ordered
""")

# --- Phase 6: serialize each span to JSON for the LLM prompt ---
# Scalar fields go through TO_JSON(NAMED_STRUCT(...)) for safe escaping.
# Already-JSON payloads (starting with '{' or '[') are embedded as-is so the LLM
# sees structured data rather than stringified JSON.
# Duplicate payloads are replaced with a placeholder citing the first occurrence's hash.
spark.sql("""
    CREATE OR REPLACE TEMP VIEW _span_jsons AS
    SELECT
        trace_id,
        session_id,
        parent_run_id,
        use_case_name,
        CAST(start_time_unix_nano AS BIGINT) AS ts,
        CAST(end_time_unix_nano   AS BIGINT) AS te,
        span_id,
        span_index,
        CONCAT(
            -- Strip the trailing '}' off the scalar prefix so we can splice
            -- in inputs/outputs fields before re-closing the object.
            LEFT(
                TO_JSON(NAMED_STRUCT(
                    'span_index',    span_index,
                    'name',          COALESCE(name, ''),
                    'span_type',     COALESCE(span_type, ''),
                    'function_name', COALESCE(function_name, ''),
                    'model',         COALESCE(model_name, '')
                )),
                LENGTH(TO_JSON(NAMED_STRUCT(
                    'span_index',    span_index,
                    'name',          COALESCE(name, ''),
                    'span_type',     COALESCE(span_type, ''),
                    'function_name', COALESCE(function_name, ''),
                    'model',         COALESCE(model_name, '')
                ))) - 1
            ),
            -- TO_JSON requires struct/array/map, not STRING. Wrap plain strings
            -- in ARRAY(...) and strip the surrounding [ ] to get a properly-escaped
            -- JSON string literal.
            ',"inputs":',
            CASE
                WHEN inputs_occurrence > 1
                    THEN SUBSTRING(
                        TO_JSON(ARRAY(CONCAT('[duplicate of span seen earlier, hash=', inputs_hash, ']'))),
                        2, LENGTH(TO_JSON(ARRAY(CONCAT('[duplicate of span seen earlier, hash=', inputs_hash, ']')))) - 2
                    )
                WHEN inputs IS NULL OR inputs = '' THEN 'null'
                WHEN LEFT(inputs, 1) IN ('{', '[') THEN inputs
                ELSE SUBSTRING(TO_JSON(ARRAY(inputs)), 2, LENGTH(TO_JSON(ARRAY(inputs))) - 2)
            END,
            ',"outputs":',
            CASE
                WHEN outputs_occurrence > 1
                    THEN SUBSTRING(
                        TO_JSON(ARRAY(CONCAT('[duplicate of span seen earlier, hash=', outputs_hash, ']'))),
                        2, LENGTH(TO_JSON(ARRAY(CONCAT('[duplicate of span seen earlier, hash=', outputs_hash, ']')))) - 2
                    )
                WHEN outputs IS NULL OR outputs = '' THEN 'null'
                WHEN LEFT(outputs, 1) IN ('{', '[') THEN outputs
                ELSE SUBSTRING(TO_JSON(ARRAY(outputs)), 2, LENGTH(TO_JSON(ARRAY(outputs))) - 2)
            END,
            '}'
        ) AS span_json
    FROM _deduped_spans
""")

# --- Phase 7: aggregate spans per session → combined_spans JSON array + span_id_map ---
# combined_spans: ordered JSON array passed to the steps extraction LLM.
# span_id_map: parallel ordered array of span_ids for resolving source_span_indices back to IDs.
spark.sql(f"""
    CREATE OR REPLACE TABLE {_COMBINED_TEMP} AS
    SELECT
        sj.session_id,
        ANY_VALUE(sj.parent_run_id) AS parent_run_id,
        COLLECT_SET(sj.trace_id) AS trace_ids,
        sj.use_case_name,
        {_VI_CASE} AS _verbosity_instruction,
        {_PG_CASE} AS _prompt_guide,
        COUNT(*) AS trace_span_count,
        ANY_VALUE(sb.trace_start_time) AS trace_start_time,
        ANY_VALUE(sb.trace_end_time)   AS trace_end_time,
        -- G1 prompt projection: collapse byte-identical repeated content and replace
        -- validated opaque binary values with metadata. Raw spans remain unchanged.
        -- Array order/length is preserved, so span_id_map below stays aligned.
        agent_ledger_g1_dedup(CONCAT('[', ARRAY_JOIN(
            TRANSFORM(
                ARRAY_SORT(
                    COLLECT_LIST(NAMED_STRUCT('idx', sj.span_index, 'sid', sj.span_id, 'j', sj.span_json)),
                    (l, r) -> CASE WHEN l.idx < r.idx THEN -1 WHEN l.idx > r.idx THEN 1 ELSE 0 END
                ),
                s -> s.j
            ), ','
        ), ']')) AS combined_spans,
        CONCAT('[', ARRAY_JOIN(
            TRANSFORM(
                ARRAY_SORT(
                    COLLECT_LIST(NAMED_STRUCT('idx', sj.span_index, 'sid', sj.span_id)),
                    (l, r) -> CASE WHEN l.idx < r.idx THEN -1 WHEN l.idx > r.idx THEN 1 ELSE 0 END
                ),
                -- sid is STRING; wrap in ARRAY and strip [ ] to get a JSON string literal.
                s -> SUBSTRING(TO_JSON(ARRAY(s.sid)), 2, LENGTH(TO_JSON(ARRAY(s.sid))) - 2)
            ), ','
        ), ']') AS span_id_map,
        {_THIS_RUN_TS_LIT} AS extracted_at
    FROM _span_jsons sj
    JOIN _session_bounds sb USING (session_id)
    GROUP BY sj.session_id, sj.use_case_name
""")

# A bounded run, for testing a change without paying for the whole backlog. Every ai_query argument is
# identical across sessions, so a handful of them exercises the same code path as a hundred — and a change that
# breaks the call breaks it on the first one. Zero (the default) means no cap: production runs everything.
# Applied HERE because this is the last point at which the session set is still a table: capping earlier would
# also cap the growing/re-extract sets that decide WHICH sessions are due, and a session dropped from those
# reads as already extracted.
_max_sessions = int((dbutils.widgets.get("max_sessions") or "0").strip() or 0)
if _max_sessions > 0:
    _uncapped = spark.table(_COMBINED_TEMP).count()
    if _uncapped > _max_sessions:
        spark.sql(f"""
            CREATE OR REPLACE TABLE {_COMBINED_TEMP} AS
            SELECT * FROM {_COMBINED_TEMP}
            ORDER BY trace_start_time DESC, session_id
            LIMIT {_max_sessions}
        """)
        print(f"CAPPED to {_max_sessions} of {_uncapped} sessions (max_sessions) — a TEST run, not a full "
              f"extract; the remaining sessions stay unextracted and due")

_new_count = spark.table(_COMBINED_TEMP).count()
print(f"New sessions to process: {_new_count}")

if _new_count == 0:
    # spark.sql(f"DROP TABLE IF EXISTS {_COMBINED_TEMP}")  # debug: keep temp tables
    print("No new sessions after combining. Exiting.")
    dbutils.notebook.exit(json.dumps({"status": "no_new_sessions", "new_sessions": 0}))

# One row per session, so a re-extracted session REPLACES its row rather than adding a second. A session is
# re-extracted whenever its span set grew after it was first concluded — the reviewer's decision arriving days
# later — and two combined rows for one session would feed the steps extraction twice.
spark.sql(f"""
    DELETE FROM {COMBINED_TABLE}
     WHERE session_id IN (SELECT session_id FROM {_COMBINED_TEMP})
""")
spark.sql(f"""
    INSERT INTO {COMBINED_TABLE}
        (session_id, parent_run_id, trace_ids, use_case_name,
         _verbosity_instruction, _prompt_guide, trace_span_count,
         trace_start_time, trace_end_time, combined_spans, span_id_map, extracted_at)
    SELECT session_id, parent_run_id, trace_ids, use_case_name,
           _verbosity_instruction, _prompt_guide, trace_span_count,
           trace_start_time, trace_end_time, combined_spans, span_id_map, extracted_at
    FROM {_COMBINED_TEMP}
""")
_combined_total = spark.table(COMBINED_TABLE).count()
print(f"Combined sessions written to {COMBINED_TABLE} (one row per session): {_new_count} this run, "
      f"{_combined_total} total")

# COMMAND ----------

# MAGIC %md
# MAGIC ## ai_query: Extract Steps (Materialize)
# MAGIC
# MAGIC Calls `ai_query` once per trace to extract agentic steps with reasoning
# MAGIC and parent dependencies. Materialized to a temp table to prevent
# MAGIC Spark CTE re-evaluation.

# COMMAND ----------

MAX_COMBINED_CHARS = _cfg.get("max_trace_chars") or None

STEPS_PROMPT_INTRO = """\
You are analyzing an agent execution trace from a GenAI application. \
Below is a JSON array of non-redundant spans ordered chronologically. \
Framework wrapper spans have already been filtered out. Each span has a \
span_index (0-based position), name, span_type, function_name, model \
(the LLM model used, if any), inputs, and outputs.

Identify the **CONCEPTUAL** AGENTIC STEPS the agent took. Group related \
spans into meaningful high-level steps.

--- EXAMPLE ---
GOOD: trigger → reasoning:"", key_facts:["Entity: X", "Request: onboarding"]
GOOD: tool → reasoning:"", key_facts:["Records found: 3", "Status: active"]
GOOD: reasoning → reasoning:"Score of 38% fell below the 50% threshold (Step 2), so all matches classified as false positives."
GOOD: decision → reasoning:"Step 2 found no matches, Step 3 cleared all checks, Step 4 resolved ownership — combined, these meet approval criteria."
BAD:  trigger/tool with reasoning filled in (should be empty)
BAD:  reasoning that narrates ("The agent checked...") instead of explaining WHY
BAD:  decision without referencing prior steps
--- END EXAMPLE ---

"""

STEPS_PROMPT_FORMAT = """\
For each step, classify its step_type as one of:
- "trigger": the initial request or event that started the agent
- "reasoning": analysis, evaluation, comparison, scoring, OR intermediate routing decisions
- "tool": external data retrieval, API call, database query, or tool invocation
- "guardrail": validation against an external or internal rule, policy, or requirement
- "human_review": human-in-the-loop (HITL) — a person reviews, approves, overrides, \
or resumes after an interrupt; not automated routing or LLM reasoning
- "decision": the FINAL conclusion or recommendation ONLY — must be the last step. \
If HITL occurs, human_review comes before decision; mid-flow routing stays "reasoning"

REASONING RULES PER STEP TYPE:
- "trigger": reasoning MUST be empty string "". Capture context in key_facts instead.
- "tool": reasoning MUST be empty string "". Capture results in key_facts instead. \
Analysis of tool results belongs in the "reasoning" step that follows.
- "reasoning": this is where analysis lives. Explain WHY the agent reached its \
conclusion given the inputs. Never narrate what happened — explain the causal logic. \
Reference specific findings from prior steps by step number.
- "decision": synthesize the causal chain from earlier steps that led to this \
conclusion. Reference what prior steps found and why that evidence supports the \
final outcome. Do not just restate the decision span's content.
- "guardrail": state what was validated and whether it passed or failed.
- "human_review": state what the human decided and any justification they provided.

Quality expectations:
- step_name: concise action description (3-8 words)
- inputs_summary: what information the agent had at this step
- key_facts: "label: value" pairs — substantive domain facts only. \
Each entry must be a concrete datum, not a sentence. \
Never include operational metadata (token counts, tool call counts, \
node visits, iteration counts, latency, model names). \
Good: "Score: 720", "Match count: 0", "Status: approved", "UBO identified: false". \
Bad: "Total tokens: 12227", "Total tool calls: 8", "Research iterations: 2", \
"Iteration: 1 of 2", "Initial confidence score: 0.0".
- output_summary: what the agent decided or produced
- reasoning: see REASONING RULES PER STEP TYPE above. Empty string for trigger \
and tool steps. Analytical depth only for reasoning and decision steps.
- source_span_indices: span_index values contributing to this step; \
every span should belong to exactly one step
- data_sources: fully qualified references as they appear in the trace, \
each followed by type in parentheses: "catalog.schema.table (Table)", \
"https://api.example.com/v2 (API)", "get_score (Function)", \
"/Volumes/cat/sch/vol/file.pdf (File)". Empty array if none.
- evidence_quotes: ONLY for "reasoning" and "decision" steps. Extract verbatim \
sentence(s) from span outputs that justify the step's reasoning or conclusion. \
Each quote: span_index (int), text (string — verbatim 1-2 sentences, copied exactly \
as they appear in the span including original punctuation), field ("inputs" or "outputs"). \
Skip single-word routing labels, CSV headers, internal IDs, and framework artifacts. \
Empty array for trigger, tool, and guardrail steps. \
For human_review steps: include evidence_quotes ONLY if the span contains \
an explicit justification or comment from the reviewer explaining their \
reasoning. If the span only contains an action (approve/reject/escalate) \
without explanatory text, return an empty array. \
SCOPING: for "reasoning" and "human_review" steps, every evidence quote's span_index \
MUST be one of the step's own source_span_indices — never cite a span that belongs to \
a different step. For "decision" steps, which synthesize the whole session, span_index \
is not restricted to the step's own source_span_indices; quote from the most relevant \
spans across the session that collectively justify the final conclusion, as many as the \
evidence genuinely supports. \
VERBATIM ONLY: text must be copied character-for-character from the span — never \
paraphrase and never synthesize a sentence from structured data fields. If a span's \
relevant field contains only structured JSON with no prose (e.g. \
{"approved": false, "recommendation": "reject"} or a routing label), skip it entirely \
and do not construct a descriptive sentence from its fields.

Rules:
- Focus on WHAT the agent did conceptually, not framework internals
- Preserve every span whose span_type is "TOOL" in source_span_indices, but group related TOOL spans
  into one conceptual tool step when they form one workflow stage (for example, party screening or
  document extraction). The grouped step must summarize the distinct inputs and results and list every
  function in data_sources. Do not turn repeated invocations inside one stage into a graph fan-out.
  Keep unrelated stages separate. This keeps provenance lossless in the step detail while making the
  decision graph describe the business workflow rather than execution mechanics.
- Group related non-TOOL spans into meaningful steps. Do not infer or invent a tool invocation when the
  trace contains no TOOL span for it.
- The number of steps is driven by the trace; do not compress it to an arbitrary target.

Each step has: step_number (int), step_name, step_type, inputs_summary, \
key_facts (array of strings), output_summary, reasoning, \
source_span_indices (array of ints), data_sources (array of strings), \
evidence_quotes (array of objects with span_index, text, field).

Additionally, produce a **summary** object with these three string fields:
- context: What use case or task the agent was working on, \
the business context, and the scope of the work.
- key_actions: What specific actions the agent took, what \
data it gathered, what tools it used, and what analysis it performed.
- outcome: What the final result or decision was, including \
specific numbers, recommendations, or conclusions.
Focus on the business context, not technical framework details.

CONVERSATIONAL AGENTS:
If you detect 3 or more cycles where the agent emits a text message to a human and \
then receives a human reply (back-and-forth information gathering), this trace is from \
a conversational agent. A single human input that resumes a paused workflow — such as \
an approval, rejection, or review decision — is NOT conversational; do not apply the \
rules below in that case. All rules above still apply; these additional rules override \
where there is a conflict:
- TRIGGER: only the first human message that starts the session. All subsequent \
  human turns are NOT triggers — they are context/inputs to what follows.
- Distinguish two kinds of agent messages: \
  (A) POST-TOOL: agent speaks immediately after receiving tool results — this IS a \
      reasoning step. The agent is synthesizing findings and deciding what to do next. \
      Create a [reasoning] step. Capture the analysis (WHY those findings matter), not \
      the follow-up question it asks. \
  (B) PURE Q&A: agent asks a question, human answers, with no tool results in between — \
      this is NOT a step. Absorb the human's answer into inputs_summary of the NEXT \
      meaningful action (tool call, routing decision, or final decision). \
  BAD:  any step whose output_summary is only a restatement of the human's reply \
          and whose action was solely asking a question (pure Q&A, no preceding tools) \
  GOOD: no step — the human's reply becomes inputs_summary of the NEXT action step
- Step names: describe what the agent verified or decided, not what it asked.
- Routing decisions (which path to take, whether to escalate) are reasoning steps.
- EVIDENCE QUOTES (separate from step creation — reasoning steps still exist): \
  evidence must be internal analytical reasoning, never communication to a human. \
  A span is a COMMUNICATION span (forbidden as evidence) if it: addresses a person by \
  name or role, opens with "Thank you" / "I understand" / "Based on what you've told me" \
  or similar acknowledgement, or ends with a question to the user. \
  For such spans set evidence_quotes = []. The reasoning field captures the analysis \
  instead — the reasoning step itself is still required and valid, just without a quote.

Trace spans:
"""

_steps_intro_sql = STEPS_PROMPT_INTRO.replace("'", "''")
_steps_format_sql = STEPS_PROMPT_FORMAT.replace("'", "''")



STEPS_SCHEMA_DDL = (
    "STRUCT<extraction: STRUCT<steps: ARRAY<STRUCT<"
    "step_number: INT, step_name: STRING, step_type: STRING, "
    "inputs_summary: STRING, key_facts: ARRAY<STRING>, output_summary: STRING, "
    "reasoning: STRING, "
    "source_span_indices: ARRAY<INT>, data_sources: ARRAY<STRING>, "
    "evidence_quotes: ARRAY<STRUCT<span_index: INT, text: STRING, field: STRING>>>>, "
    "summary: STRUCT<context: STRING, key_actions: STRING, outcome: STRING>>>"
)
_COMBINED_PARSE_DDL = (
    "STRUCT<steps: ARRAY<STRUCT<"
    "step_number: INT, step_name: STRING, step_type: STRING, "
    "inputs_summary: STRING, key_facts: ARRAY<STRING>, output_summary: STRING, "
    "reasoning: STRING, "
    "source_span_indices: ARRAY<INT>, data_sources: ARRAY<STRING>, "
    "evidence_quotes: ARRAY<STRUCT<span_index: INT, text: STRING, field: STRING>>>>, "
    "summary: STRUCT<context: STRING, key_actions: STRING, outcome: STRING>>"
)

RAW_STEPS_TABLE = f"{_fq('agent_ledger', '_ai_steps_responses')}"

_size_filter = f"LENGTH(combined_spans) <= {MAX_COMBINED_CHARS}" if MAX_COMBINED_CHARS else "TRUE"

_steps_query_sql = f"""
    SELECT session_id, use_case_name, trace_start_time,
        ai_query(
            '{MODEL_ENDPOINT}',
            CONCAT(
                '{_steps_intro_sql}',
                'Detail level: ', _verbosity_instruction, CHR(10), CHR(10),
                '{_steps_format_sql}',
                _prompt_guide,
                'IMPORTANT REMINDER: For each step reasoning field, explain the causal WHY -- do not narrate what happened. ',
                CHR(10), CHR(10),
                combined_spans
            ),
            responseFormat => '{STEPS_SCHEMA_DDL}',
            {_model_parameters(MODEL_ENDPOINT, 0.1)}
            failOnError => false
        ) AS _resp
    FROM {_COMBINED_TEMP}
    WHERE {_size_filter}
"""

# Persist oversized sessions to SKIPPED_TABLE so they are excluded by the
# anti-join on subsequent runs.
_skipped_df = spark.sql(
    f"SELECT session_id FROM {_COMBINED_TEMP} WHERE NOT ({_size_filter})"
)
_skipped = _skipped_df.count()
if _skipped > 0:
    print(f"Skipping {_skipped} traces exceeding {MAX_COMBINED_CHARS} chars")
    (
        _skipped_df
        .withColumn("reason", F.lit(f"exceeds_max_combined_chars={MAX_COMBINED_CHARS}"))
        .withColumn("skipped_at", F.lit(_this_run_ts).cast("timestamp"))
        .write.mode("append")
        .saveAsTable(SKIPPED_TABLE)
    )

_expected_steps_count = _new_count - _skipped
# One call first, with the same endpoint/schema/parameters the pass will use. A refusal is identical for every
# trace, so learning it here costs seconds instead of the whole run.
if _expected_steps_count > 0:
    _preflight_ai_query(MODEL_ENDPOINT, STEPS_SCHEMA_DDL, _model_parameters(MODEL_ENDPOINT, 0.1))
print(f"Calling ai_query (steps) for {_expected_steps_count} traces...\n{_steps_query_sql}")
spark.sql(f"CREATE OR REPLACE TABLE {RAW_STEPS_TABLE} AS {_steps_query_sql}")
_resp_count = spark.table(RAW_STEPS_TABLE).count()
_steps_failed = spark.sql(
    f"SELECT COUNT(*) AS cnt FROM {RAW_STEPS_TABLE} WHERE _resp.result IS NULL"
).collect()[0]["cnt"]
if _steps_failed > 0:
    print(f"WARNING: ai_query (steps) returned NULL for {_steps_failed}/{_resp_count} traces")
if _steps_failed > 0 and not ALLOW_PARTIAL_EXTRACTION:
    raise RuntimeError(
        f"ai_query (steps) failed for {_steps_failed}/{_resp_count} traces -- "
        "check model endpoint availability and input data"
    )
if _steps_failed > 0:
    print(
        "Partial extraction is enabled: continuing with "
        f"{_resp_count - _steps_failed}/{_resp_count} successful traces; failed traces remain retryable"
    )
print(f"Steps responses materialized: {_resp_count} ({_resp_count - _steps_failed} succeeded)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Explode Steps, Generate step_id

# COMMAND ----------

_EXPLODED_TABLE = f"{_fq('agent_ledger', '_exploded_steps')}"

spark.sql(f"""
    CREATE OR REPLACE TABLE {_EXPLODED_TABLE} AS
    WITH with_maps AS (
        SELECT
            s.session_id,
            s.trace_start_time,
            FROM_JSON(s._resp.result, '{_COMBINED_PARSE_DDL}').steps AS steps,
            c.trace_ids,
            FROM_JSON(c.span_id_map, 'ARRAY<STRING>') AS _span_id_map
        FROM {RAW_STEPS_TABLE} s
        JOIN {_COMBINED_TEMP} c ON s.session_id = c.session_id
        WHERE s._resp.result IS NOT NULL
    ),
    exploded AS (
        SELECT
            session_id,
            trace_ids,
            step.step_number,
            step.step_name,
            step.step_type,
            step.inputs_summary,
            step.key_facts,
            step.output_summary,
            step.reasoning,
            ARRAY_DISTINCT(FILTER(
                TRANSFORM(
                    COALESCE(step.source_span_indices, ARRAY()),
                    idx -> get(_span_id_map, idx)
                ),
                x -> x IS NOT NULL
            )) AS source_span_ids,
            COALESCE(step.data_sources, ARRAY()) AS data_sources,
            -- Model-produced citation indexes are untrusted. get() returns NULL for
            -- negative or out-of-bounds indexes under ANSI mode; the FILTER drops them.
            FILTER(
                TRANSFORM(
                    COALESCE(step.evidence_quotes, ARRAY()),
                    q -> NAMED_STRUCT(
                        'span_id',   get(_span_id_map, q.span_index),
                        'text',      q.text,
                        'field',     q.field
                    )
                ),
                q -> q.span_id IS NOT NULL
            ) AS evidence_quotes,
            TIMESTAMP_MICROS(CAST(trace_start_time / 1000 AS BIGINT)) AS step_run_timestamp,
            -- Dedup duplicate step_numbers per session (keep first occurrence).
            ROW_NUMBER() OVER (
                PARTITION BY session_id, step.step_number ORDER BY step.step_number
            ) AS _rn
        FROM with_maps
        LATERAL VIEW EXPLODE(steps) AS step
    )
    SELECT
        session_id,
        trace_ids,
        UUID() AS step_id,
        step_number,
        step_name,
        step_type,
        inputs_summary,
        key_facts,
        output_summary,
        reasoning,
        source_span_ids,
        data_sources,
        -- Decision steps may cite spans outside their own source_span_ids (session-wide
        -- synthesis). All other step types are scoped to their own source_span_ids.
        CASE
            WHEN step_type = 'decision' THEN evidence_quotes
            ELSE FILTER(evidence_quotes, q -> ARRAY_CONTAINS(source_span_ids, q.span_id))
        END AS evidence_quotes,
        step_run_timestamp
    FROM exploded
    WHERE _rn = 1
""")

_exploded_count = spark.table(_EXPLODED_TABLE).count()
print(f"Exploded steps (with step_ids): {_exploded_count}")
_sessions_with_steps = spark.table(_EXPLODED_TABLE).select("session_id").distinct().count()
if _sessions_with_steps != _expected_steps_count:
    # A structurally valid ai_query response can still contain no steps (for example ``{}``). That
    # session has no defensible Ledger representation: never invent steps, but also do not prevent
    # unrelated valid sessions in the same incremental batch from being committed. Record the failed
    # extraction explicitly as a failure event. It remains retryable; only the bounded failure count
    # above quarantines it after MAX_RETRIES, so a model/config correction can recover the session.
    _empty_steps = spark.sql(f"""
        SELECT r.session_id
        FROM {RAW_STEPS_TABLE} r
        LEFT ANTI JOIN (SELECT DISTINCT session_id FROM {_EXPLODED_TABLE}) e
          ON r.session_id = e.session_id
    """)
    _empty_step_ids = [r["session_id"] for r in _empty_steps.collect()]
    print(
        f"WARNING: step extraction returned no steps for "
        f"{len(_empty_step_ids)}/{_expected_steps_count} sessions: {_empty_step_ids}"
    )
    (
        _empty_steps
        .withColumn("reason", F.lit("ai_query_returned_no_steps"))
        .withColumn("failed_at", F.lit(_this_run_ts).cast("timestamp"))
        .write.mode("append")
        .saveAsTable(EXTRACTION_FAILURES_TABLE)
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ## Pass 2: Resolve Dependencies (separate LLM call)

# COMMAND ----------

DEPS_PROMPT = """\
You are given a list of agentic steps extracted from a GenAI agent trace. \
For each step, determine which earlier steps it directly depends on.

Produce the MINIMAL dependency graph. An edge from A to B means B \
receives its input DIRECTLY from A with no intermediate step in between. \
If A's output reaches C through B (A→B→C), do NOT add A→C.

Preserve the causal dependencies evidenced by the supplied steps. When two possible \
dependency graphs are equally supported, prefer the one that follows chronological \
adjacency and has fewer crossing edges. Do not infer parallelism merely because several \
steps are tools or share a broad business objective.

Rules:
- Step 1 (trigger) never has dependencies
- A step can depend on multiple earlier steps (fan-in), but ONLY its \
immediate predecessors in the data flow — never skip an intermediate step
- Represent genuine parallel work as a symmetric fork and join: sibling branches \
share the same immediate predecessor, have no edges between siblings, and converge \
on the same immediate downstream step. Never produce overlapping or asymmetric branches
- Decision steps depend on ALL their immediate predecessors \
(typically guardrails and/or human_review — not steps further back)
- Only the final decision step should normally have no outbound edges. If a supplied \
step is genuinely disconnected, preserve that fact rather than inventing an edge
- If a step truly has no dependency on any prior step, return an empty array

Each element has: step_number (int) and parent_step_numbers (array of ints).

Steps:
"""

_deps_prompt_sql = DEPS_PROMPT.replace("'", "''")

DEPS_SCHEMA_DDL = (
    "STRUCT<extraction: STRUCT<dependencies: ARRAY<STRUCT<"
    "step_number: INT, parent_step_numbers: ARRAY<INT>>>>>"
)
_DEPS_PARSE_DDL = (
    "STRUCT<dependencies: ARRAY<STRUCT<"
    "step_number: INT, parent_step_numbers: ARRAY<INT>>>>"
)

RAW_DEPS_TABLE = f"{_fq('agent_ledger', '_ai_deps_responses')}"

_deps_query_sql = f"""
    SELECT session_id,
        ai_query(
            '{GRAPH_MODEL_ENDPOINT}',
            CONCAT(
                '{_deps_prompt_sql}',
                ARRAY_JOIN(
                    TRANSFORM(
                        ARRAY_SORT(COLLECT_LIST(
                            NAMED_STRUCT(
                                'step_number', step_number,
                                'step_name', step_name,
                                'step_type', step_type,
                                'output_summary', output_summary
                            )
                        )),
                        s -> CONCAT(
                            'Step ', s.step_number, ' [', s.step_type, ']: ',
                            s.step_name, ' — ', s.output_summary
                        )
                    ),
                    CHR(10)
                )
            ),
            responseFormat => '{DEPS_SCHEMA_DDL}',
            {_model_parameters(GRAPH_MODEL_ENDPOINT, 0.0)}
            failOnError => false
        ) AS _resp
    FROM {_EXPLODED_TABLE}
    GROUP BY session_id
"""

print(f"Calling ai_query (deps) with {GRAPH_MODEL_ENDPOINT}...\n{_deps_query_sql}")
spark.sql(f"CREATE OR REPLACE TABLE {RAW_DEPS_TABLE} AS {_deps_query_sql}")

_deps_count = spark.table(RAW_DEPS_TABLE).count()
print(f"Dependency responses: {_deps_count}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Merge steps + dependencies, insert into agent_steps

# COMMAND ----------

spark.sql(f"""
    INSERT INTO {STEPS_TABLE}
        (session_id, trace_ids, step_id, step_number, step_name, step_type, inputs_summary,
         key_facts, output_summary, reasoning, parent_steps,
         source_span_ids, data_sources, evidence_quotes, model_name, step_run_timestamp)
    WITH dep_entries AS (
        SELECT d.session_id, dep.step_number, dep.parent_step_numbers
        FROM {RAW_DEPS_TABLE} d
        LATERAL VIEW EXPLODE(
            FROM_JSON(d._resp.result, '{_DEPS_PARSE_DDL}').dependencies
        ) AS dep
        WHERE d._resp.result IS NOT NULL
    ),
    exploded_parents AS (
        SELECT session_id, step_number, parent_num
        FROM dep_entries
        LATERAL VIEW EXPLODE(
            COALESCE(FILTER(parent_step_numbers, pn -> pn IS NOT NULL), ARRAY())
        ) t AS parent_num
    ),
    parent_lookup AS (
        SELECT ep.session_id, ep.step_number, p.step_id AS parent_step_id
        FROM exploded_parents ep
        JOIN {_EXPLODED_TABLE} p
            ON p.session_id = ep.session_id AND p.step_number = ep.parent_num
    ),
    resolved AS (
        -- Dedupe parent_step_ids to avoid duplicate edges.
        SELECT session_id, step_number,
               ARRAY_DISTINCT(COLLECT_LIST(parent_step_id)) AS parent_steps
        FROM parent_lookup
        GROUP BY session_id, step_number
    ),
    exploded_spans AS (
        SELECT session_id, step_id, sid
        FROM {_EXPLODED_TABLE}
        LATERAL VIEW EXPLODE(source_span_ids) t AS sid
    ),
    step_models AS (
        -- Scope to this run's clean_spans rows to avoid cross-run fan-out.
        SELECT
            es.session_id,
            es.step_id,
            MAX(cs.model_name) AS model_name
        FROM exploded_spans es
        JOIN {CLEAN_TABLE} cs
            ON cs.session_id = es.session_id AND cs.span_id = es.sid
        WHERE cs.model_name IS NOT NULL AND cs.model_name != ''
          AND cs.extracted_at = {_THIS_RUN_TS_LIT}
        GROUP BY es.session_id, es.step_id
    ),
    tool_provenance AS (
        -- Tool provenance comes from the cited trace spans, never from inferred step text.
        SELECT
            es.session_id,
            es.step_id,
            ARRAY_DISTINCT(COLLECT_LIST(CONCAT(
                COALESCE(NULLIF(cs.function_name, ''), cs.name),
                ' (Function)'
            ))) AS tool_sources
        FROM exploded_spans es
        JOIN {CLEAN_TABLE} cs
            ON cs.session_id = es.session_id AND cs.span_id = es.sid
        WHERE cs.span_type = 'TOOL'
          AND COALESCE(NULLIF(cs.function_name, ''), cs.name) IS NOT NULL
          AND cs.extracted_at = {_THIS_RUN_TS_LIT}
        GROUP BY es.session_id, es.step_id
    ),
    flat_quotes AS (
        SELECT DISTINCT
            e.session_id,
            e.step_id,
            q.span_id,
            q.text,
            q.field
        FROM {_EXPLODED_TABLE} e
        LATERAL VIEW OUTER INLINE(e.evidence_quotes) q AS span_id, text, field
        WHERE q.span_id IS NOT NULL
    ),
    span_lookup AS (
        -- Scope to this run's clean_spans rows.
        SELECT session_id, span_id,
               MAX(trace_id) AS trace_id,
               MAX(name) AS name
        FROM {CLEAN_TABLE}
        WHERE extracted_at = {_THIS_RUN_TS_LIT}
        GROUP BY session_id, span_id
    ),
    enriched_quotes AS (
        SELECT
            fq.session_id,
            fq.step_id,
            COLLECT_LIST(
                NAMED_STRUCT(
                    'span_id',   fq.span_id,
                    'trace_id',  COALESCE(sl.trace_id, ''),
                    'span_name', COALESCE(sl.name, ''),
                    'text',      fq.text,
                    'field',     fq.field
                )
            ) AS evidence_quotes_arr
        FROM flat_quotes fq
        LEFT JOIN span_lookup sl
            ON sl.session_id = fq.session_id AND sl.span_id = fq.span_id
        GROUP BY fq.session_id, fq.step_id
    )
    SELECT
        e.session_id,
        e.trace_ids,
        e.step_id,
        e.step_number,
        e.step_name,
        e.step_type,
        e.inputs_summary,
        e.key_facts,
        e.output_summary,
        e.reasoning,
        COALESCE(r.parent_steps, ARRAY()) AS parent_steps,
        e.source_span_ids,
        ARRAY_UNION(
            FILTER(
                e.data_sources,
                source -> NOT EXISTS(
                    COALESCE(tp.tool_sources, ARRAY()),
                    tool -> REGEXP_REPLACE(source, ' \\([^)]*\\)$', '') =
                            REGEXP_REPLACE(tool, ' \\([^)]*\\)$', '')
                )
            ),
            COALESCE(tp.tool_sources, ARRAY())
        ) AS data_sources,
        TO_JSON(COALESCE(eq.evidence_quotes_arr, ARRAY())) AS evidence_quotes,
        m.model_name,
        e.step_run_timestamp
    FROM {_EXPLODED_TABLE} e
    LEFT JOIN resolved r
        ON e.session_id = r.session_id AND e.step_number = r.step_number
    LEFT JOIN step_models m
        ON e.session_id = m.session_id AND e.step_id = m.step_id
    LEFT JOIN tool_provenance tp
        ON e.session_id = tp.session_id AND e.step_id = tp.step_id
    LEFT JOIN enriched_quotes eq
        ON e.session_id = eq.session_id AND e.step_id = eq.step_id
""")

_total_steps = spark.table(STEPS_TABLE).count()
print(f"Extraction complete. Total steps in {STEPS_TABLE}: {_total_steps}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Insert into agent_summary

# COMMAND ----------

_summary_diag = spark.sql(f"""
    WITH parsed AS (
        SELECT
            s.session_id,
            s._resp.result IS NULL AS _resp_null,
            FROM_JSON(s._resp.result, '{_COMBINED_PARSE_DDL}') AS _parsed
        FROM {RAW_STEPS_TABLE} s
    )
    SELECT
        SUM(CASE WHEN _resp_null THEN 1 ELSE 0 END) AS resp_null_cnt,
        SUM(CASE WHEN NOT _resp_null AND _parsed IS NULL THEN 1 ELSE 0 END) AS malformed_json_cnt,
        SUM(CASE WHEN NOT _resp_null AND _parsed IS NOT NULL
                  AND (_parsed.summary IS NULL
                       OR (COALESCE(_parsed.summary.context, '') = ''
                           AND COALESCE(_parsed.summary.key_actions, '') = ''
                           AND COALESCE(_parsed.summary.outcome, '') = ''))
                 THEN 1 ELSE 0 END) AS empty_summary_cnt,
        COUNT(*) AS total_cnt
    FROM parsed
""").collect()[0]
if _summary_diag["malformed_json_cnt"]:
    print(f"WARNING: {_summary_diag['malformed_json_cnt']}/{_summary_diag['total_cnt']} "
          "ai_query responses were non-NULL but FROM_JSON failed to parse (malformed JSON)")
if _summary_diag["empty_summary_cnt"]:
    print(f"WARNING: {_summary_diag['empty_summary_cnt']}/{_summary_diag['total_cnt']} "
          "ai_query responses parsed but had an empty summary; skipping insert")

spark.sql(f"""
    INSERT INTO {SUMMARY_TABLE}
        (session_id, parent_run_id, trace_ids, use_case_name, agent_run_timestamp, summary, app_link,
         model_name, total_input_tokens, total_output_tokens, total_tokens,
         llm_call_count, total_duration_ms)
    WITH parsed AS (
        SELECT
            s.session_id,
            s.use_case_name,
            s.trace_start_time,
            FROM_JSON(s._resp.result, '{_COMBINED_PARSE_DDL}').summary AS _summary
        FROM {RAW_STEPS_TABLE} s
        WHERE s._resp.result IS NOT NULL
          -- Skip malformed JSON (FROM_JSON → NULL) and empty summaries.
          AND FROM_JSON(s._resp.result, '{_COMBINED_PARSE_DDL}').summary IS NOT NULL
          AND (
                COALESCE(FROM_JSON(s._resp.result, '{_COMBINED_PARSE_DDL}').summary.context, '') <> ''
             OR COALESCE(FROM_JSON(s._resp.result, '{_COMBINED_PARSE_DDL}').summary.key_actions, '') <> ''
             OR COALESCE(FROM_JSON(s._resp.result, '{_COMBINED_PARSE_DDL}').summary.outcome, '') <> ''
          )
    )
    SELECT
        p.session_id,
        c.parent_run_id,
        c.trace_ids,
        p.use_case_name,
        TIMESTAMP_MICROS(CAST(p.trace_start_time / 1000 AS BIGINT)) AS agent_run_timestamp,
        CONCAT(
            COALESCE(p._summary.context, ''),
            CHR(10), '---', CHR(10),
            COALESCE(p._summary.key_actions, ''),
            CHR(10), '---', CHR(10),
            COALESCE(p._summary.outcome, '')
        ) AS summary,
        CONCAT('{APP_BASE_URL}/case-types/trace/cases/', p.session_id) AS app_link,
        t.model_name,
        t.total_input_tokens,
        t.total_output_tokens,
        t.total_tokens,
        t.llm_call_count,
        CAST((c.trace_end_time - c.trace_start_time) / 1000000 AS BIGINT) AS total_duration_ms
    FROM parsed p
    LEFT JOIN (
        SELECT session_id,
            MAX(model_name) AS model_name,
            SUM(input_tokens)  AS total_input_tokens,
            SUM(output_tokens) AS total_output_tokens,
            SUM(total_tokens)  AS total_tokens,
            COUNT(input_tokens) AS llm_call_count
        FROM {CLEAN_TABLE}
        WHERE extracted_at = {_THIS_RUN_TS_LIT}
          AND input_tokens IS NOT NULL
          -- Exclude wrapper span types to prevent double-counting tokens.
          AND span_type NOT IN ('AGENT', 'CHAIN', 'TOOL')
        GROUP BY session_id
    ) t ON p.session_id = t.session_id
    LEFT JOIN {_COMBINED_TEMP} c ON p.session_id = c.session_id
""")

_total_summaries = spark.table(SUMMARY_TABLE).count()
print(f"Summaries inserted. Total in {SUMMARY_TABLE}: {_total_summaries}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Promote decision.* trace tags → agent_decisions (deterministic, no LLM)
# MAGIC
# MAGIC The producing agent stamps a dedicated `agent_decision` span whose
# MAGIC attributes carry control-grade facts (`decision.outcome`, `decision.confidence`,
# MAGIC `decision.risk_rating`, `decision.line`, `decision.session`) at its finalize
# MAGIC chokepoint; a human override stamps a `human_review_decision` span
# MAGIC (`decision.actor=human, event_seq=2, supersedes=1`). We promote those span
# MAGIC attributes **verbatim** into `agent_decisions`. No ai_query: control metrics
# MAGIC must not be re-derived by LLM. One row per decision event; idempotent on
# MAGIC `(session_id, event_seq)`.

# COMMAND ----------

DECISIONS_TABLE = f"{_fq('agent_ledger', 'agent_decisions')}"

def _attr(key):
    """Read a single span attribute (VARIANT) as string."""
    return F.expr(f"try_variant_get(attributes, '$[\"{key}\"]', 'string')")

# Keys promoted to typed columns. Everything ELSE under `decision.*` flows
# GENERICALLY into the open `attributes` map (prefix stripped) — so a use case
# can stamp decision.jurisdiction / decision.channel / decision.screening_pep
# and it lands in agent_decisions.attributes with ZERO change to this notebook.
# That genericity is the whole point of the map; do not hardcode dimension keys.
_PROMOTED_KEYS = [
    "decision.session", "decision.actor", "decision.event_seq", "decision.outcome",
    "decision.confidence", "decision.supersedes",
]
_promoted_sql = ", ".join(f"'{k}'" for k in _PROMOTED_KEYS)
# {dim: value} for every decision.<dim> that is NOT a promoted column.
# substring(key, 10) strips the 9-char "decision." prefix.
_open_attrs_expr = (
    "map_from_entries(transform(filter(map_entries("
    "from_json(to_json(attributes), 'MAP<STRING, STRING>')), "
    f"e -> e.key LIKE 'decision.%' AND NOT array_contains(array({_promoted_sql}), e.key)), "
    "e -> named_struct('key', substring(e.key, 10), 'value', e.value)))"
)

_decision_dfs = []
for _uc in USE_CASES:
    if not spark.catalog.tableExists(_uc["source_table"]):
        continue
    # The producing agent stamps a dedicated span (name 'agent_decision' /
    # 'human_review_decision') whose attributes carry the decision facts and the
    # case key (decision.session). Filter to those spans, then read verbatim.
    _spans = spark.table(_uc["source_table"]).where(_attr("decision.actor").isNotNull())
    _decision_dfs.append(
        _spans.select(
            _attr("decision.session").alias("session_id"),
            _attr("decision.actor").alias("actor"),
            _attr("decision.event_seq").alias("_event_seq"),
            _attr("decision.outcome").alias("outcome"),
            _attr("decision.confidence").alias("_confidence"),
            _attr("decision.supersedes").alias("_supersedes"),
            F.expr(_open_attrs_expr).alias("attributes"),
            # When the decision was actually made = the decision span's start
            # time (nanos → micros). NOT extraction time — this is the time axis
            # the drift/trend panels read.
            F.col("start_time_unix_nano").alias("_start_nanos"),
        ).withColumn("use_case_name", F.lit(_uc["name"]))
    )

if _decision_dfs:
    _dec = reduce(lambda a, b: a.unionByName(b, allowMissingColumns=True), _decision_dfs)
    _dec = (
        # A source trace table can contain many historical sessions.  This run
        # owns only the sessions selected into _COMBINED_TEMP; promoting every
        # decision in the source would create decision rows with no matching
        # summary and makes a capped extraction exceed its requested scope.
        _dec.join(
            spark.table(_COMBINED_TEMP).select("session_id").distinct(),
            on="session_id",
            how="left_semi",
        )
        .where(F.col("actor").isNotNull())
        .withColumn("event_seq", F.coalesce(F.col("_event_seq").cast("int"), F.lit(1)))
        .withColumn("confidence", F.col("_confidence").cast("double"))
        .withColumn("supersedes", F.col("_supersedes").cast("int"))
        .withColumn("decided_at", F.expr("timestamp_micros(cast(_start_nanos / 1000 as bigint))"))
        # Same (session_id, event_seq) can appear once per trace; keep one.
        .dropDuplicates(["session_id", "event_seq"])
        .select("session_id", "event_seq", "actor", "outcome", "confidence",
                "supersedes", "attributes", "decided_at")
    )
    _dec.createOrReplaceTempView("_decisions_src")
    # Decisions are immutable — insert new events only, never update.
    spark.sql(f"""
        MERGE INTO {DECISIONS_TABLE} t
        USING _decisions_src s
          ON t.session_id = s.session_id AND t.event_seq = s.event_seq
        WHEN NOT MATCHED THEN INSERT
            (session_id, event_seq, actor, outcome, confidence,
             supersedes, attributes, decided_at)
            VALUES (s.session_id, s.event_seq, s.actor, s.outcome, s.confidence,
                    s.supersedes, s.attributes, s.decided_at)
    """)
    _total_decisions = spark.table(DECISIONS_TABLE).count()
    print(f"Decision events promoted. Total in {DECISIONS_TABLE}: {_total_decisions}")
else:
    print("No source span tables found — skipping agent_decisions promotion")

# COMMAND ----------

# MAGIC %md
# MAGIC ## LLM Classification: Complete vs In-Progress

# COMMAND ----------

# For each newly-inserted session, ask the LLM whether the workflow reached completion.
# Structured output: {"is_complete": true/false, "reason": "..."}
# is_complete=true  → status=COMPLETED
# is_complete=false → status=IN_PROGRESS (retry) or QUARANTINED (retry_count >= MAX_RETRIES)

# Build a temp view of newly-processed sessions with their steps and summary collapsed.
_CLASSIFICATION_INPUT_TABLE = f"{_fq('agent_ledger', '_tmp_classification_input_')}{_this_run_ts.strftime('%Y%m%d%H%M%S')}"

spark.sql(f"""
    CREATE TABLE {_CLASSIFICATION_INPUT_TABLE}
    USING DELTA
    AS
    SELECT
        s.session_id,
        ARRAY_JOIN(
            TRANSFORM(
                ARRAY_SORT(
                    COLLECT_LIST(NAMED_STRUCT(
                        'n', st.step_number,
                        't', CONCAT(st.step_name, ' (', COALESCE(st.step_type, ''), ')',
                                    ' inputs: ', COALESCE(st.inputs_summary, 'none'),
                                    ' → output: ', COALESCE(st.output_summary, 'none'))
                    )),
                    (l, r) -> CASE WHEN l.n < r.n THEN -1 WHEN l.n > r.n THEN 1 ELSE 0 END
                ),
                s -> s.t
            ),
            ' | '
        ) AS steps_text,
        -- Pass only the outcome section (after the second '---') — it has the clearest completeness signal.
        TRIM(ELEMENT_AT(SPLIT(MAX(s.summary), '---'), 3)) AS summary_text,
        -- Whether the session REACHED a 'decision' step at all. The step taxonomy defines that type as the
        -- final conclusion, so its presence is the structural fact "this workflow concluded" — nothing left
        -- to judge. Presence rather than POSITION, because a human-in-the-loop session continues past its
        -- decision: the reviewer's step, and any pass they send back, come after it. Requiring the decision
        -- to be last therefore read every reviewed case as unfinished — the cases with the most work in them.
        MAX(CASE WHEN st.step_type = 'decision' THEN 1 ELSE 0 END) = 1 AS concluded
    FROM {SUMMARY_TABLE} s
    JOIN {STEPS_TABLE} st ON s.session_id = st.session_id
    WHERE s.session_id IN (SELECT session_id FROM {_COMBINED_TEMP})
    GROUP BY s.session_id
""")

_CLASSIFICATION_RESULT_TABLE = f"{_fq('agent_ledger', '_tmp_classification_result_')}{_this_run_ts.strftime('%Y%m%d%H%M%S')}"

CLASSIFICATION_INSTRUCTIONS = (
    "Classify whether an agentic workflow session reached a BUSINESS resolution. "
    "Focus on the LAST STEP and the OUTCOME — they carry the strongest signal. "
    "COMPLETED: the agent produced a definitive outcome that fully addresses the original goal — "
    "a final decision made, a case closed, a report delivered. "
    "IN_PROGRESS: the business objective was not achieved — the outcome states the workflow is "
    "incomplete, paused, or pending; or the last step shows the agent asking a question or "
    "waiting for input. "
    "When in doubt, prefer IN_PROGRESS. "
    "EXAMPLES: "
    "-- COMPLETED -- "
    "Steps: Request received (trigger) → output: workflow started | "
    "Run credit checks (tool) → output: score 720, no derogatory marks | "
    "Final decision (decision) → output: approved for full amount at standard rate. "
    "Outcome: Application approved. Loan issued for the requested amount at 6.5% over 20 years. "
    "→ COMPLETED: a final decision was made that closes the workflow. "
    "-- IN_PROGRESS -- "
    "Steps: Customer initiates onboarding (trigger) → output: workflow started | "
    "Run initial screening (tool) → output: no sanctions matches, no adverse media found | "
    "Assess screening results (reasoning) → output: initial checks passed, "
    "asked customer for jurisdiction and ownership details before proceeding. "
    "Outcome: Incomplete. Initial screening clear but agent is waiting for customer to provide "
    "jurisdiction and ownership details before compliance checks can proceed. "
    "→ IN_PROGRESS: passing intermediate checks is not a resolution. "
    "-- IN_PROGRESS -- "
    "Steps: Task initiated (trigger) → output: workflow started | "
    "Phase 1 research (tool) → output: initial data gathered | "
    "Route to next phase (reasoning) → output: insufficient data, continuing research. "
    "Outcome: Research completed through phase 1 of 3. No recommendation produced yet. "
    "→ IN_PROGRESS: partial completion of a multi-step workflow is not a resolution."
)

_classification_instructions_sql = CLASSIFICATION_INSTRUCTIONS.replace("'", "''")

# A session that reached a 'decision' step is COMPLETED without asking anybody: the extraction taxonomy
# defines that type as the final conclusion, so its presence is the structural fact "this workflow
# concluded". Only a session with no decision in it is genuinely ambiguous, and that is where the classifier
# earns its call.
#
# Reading the outcome PROSE instead is how a resolved case became invisible: a compliance review concluding
# "escalate to a specialist pending a registry extract" is a decision the agent made and stands by, but the
# sentence names something still outstanding, so a classifier reads unfinished work. The UI shows only
# COMPLETED sessions, so the misreading hid a case that was fully decided and signed off — the opposite of
# what a ledger is for. Facts first, judgement only where there is no fact.
spark.sql(f"""
    CREATE TABLE {_CLASSIFICATION_RESULT_TABLE}
    USING DELTA
    AS
    SELECT
        session_id,
        CASE WHEN concluded THEN 'COMPLETED'
             ELSE ai_classify(
                 CONCAT(
                     '{_classification_instructions_sql} ',
                     'SESSION TO CLASSIFY: ',
                     'Steps (in order, last step is last): ', COALESCE(steps_text, '(none)'), ' ',
                     'Outcome: ', COALESCE(summary_text, '(none)')
                 ),
                 ARRAY('COMPLETED', 'IN_PROGRESS')
             )
        END AS status
    FROM {_CLASSIFICATION_INPUT_TABLE}
""")

_classification_rows = spark.sql(f"""
    SELECT session_id, status
    FROM {_CLASSIFICATION_RESULT_TABLE}
""").collect()

print(f"Classification results ({len(_classification_rows)} sessions):")
for _cr in _classification_rows:
    _is_complete = _cr["status"] == "COMPLETED"
    _prev_rc = _prev_retry_counts.get(_cr["session_id"], 0)
    _new_rc = _prev_rc + 1 if not _is_complete else 0
    _new_status = (
        "COMPLETED" if _is_complete
        else ("QUARANTINED" if _new_rc >= MAX_RETRIES else "IN_PROGRESS")
    )
    print(f"  {_cr['session_id'][:16]}… → {_new_status} (retry={_new_rc})")
    spark.sql(f"""
        UPDATE {SUMMARY_TABLE}
        SET status = '{_new_status}', retry_count = {_new_rc}
        WHERE session_id = '{_cr["session_id"]}'
    """)

_completed_count = sum(1 for r in _classification_rows if r["status"] == "COMPLETED")
_in_progress_count = len(_classification_rows) - _completed_count
print(f"Classification summary: {_completed_count} COMPLETED, {_in_progress_count} IN_PROGRESS/QUARANTINED")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Rollback Failed Sessions

# COMMAND ----------

# Sessions that were attempted (in _COMBINED_TEMP) but not committed to agent_summary
# had their spans written to clean_spans and combined_spans before ai_query failed.
# Delete them so the next run picks them up cleanly without duplicate rows.
#
# agent_steps is rolled back with them, because a session can fail BETWEEN the two writes: steps are
# appended first, so a failure before the summary lands leaves steps that no later run removes. The
# re-extract clean-slate is keyed on a session having a summary row, so it never sees them — and the next
# successful run appends a second full set, rendering the session as two interleaved copies of one journey.
_committed = spark.sql(f"""
    SELECT session_id FROM {SUMMARY_TABLE}
    WHERE session_id IN (SELECT session_id FROM {_COMBINED_TEMP})
""")
_attempted = spark.table(_COMBINED_TEMP).select("session_id")
_failed_sessions = _attempted.subtract(_committed)
_failed_count = _failed_sessions.count()

if _failed_count > 0:
    _failed_ids = [r.session_id for r in _failed_sessions.collect()]
    _ids_sql = "('" + "','".join(_failed_ids) + "')"
    print(f"WARNING: ai_query failed for {_failed_count} session(s): {_failed_ids}")
    print(f"Rolling back agent_steps, clean_spans and combined_spans for these sessions...")
    spark.sql(f"DELETE FROM {STEPS_TABLE}    WHERE session_id IN {_ids_sql}")
    spark.sql(f"DELETE FROM {CLEAN_TABLE}    WHERE session_id IN {_ids_sql}")
    spark.sql(f"DELETE FROM {COMBINED_TABLE} WHERE session_id IN {_ids_sql}")
    print("Rollback complete. Sessions will be retried on the next run.")
else:
    print("All sessions committed successfully — no rollback needed.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Cleanup Temp Tables

# COMMAND ----------

spark.sql(f"DROP TABLE IF EXISTS {_GROWING_TEMP}")
spark.sql(f"DROP TABLE IF EXISTS {_COMBINED_TEMP}")
spark.sql(f"DROP TABLE IF EXISTS {RAW_STEPS_TABLE}")
spark.sql(f"DROP TABLE IF EXISTS {RAW_DEPS_TABLE}")
spark.sql(f"DROP TABLE IF EXISTS {_EXPLODED_TABLE}")
spark.sql(f"DROP TABLE IF EXISTS {_CLASSIFICATION_INPUT_TABLE}")
spark.sql(f"DROP TABLE IF EXISTS {_CLASSIFICATION_RESULT_TABLE}")
print("Temp tables cleaned up.")
print(f"Persisted: {RAW_SPANS_TABLE}, {CLEAN_TABLE}, {COMBINED_TABLE}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Trigger Lakebase Synced Table Pipelines

# COMMAND ----------

import time

_SYNC_POLL_INTERVAL = 10
_SYNC_TIMEOUT = 300

if _new_count > 0:
    # Synced-table UC names — single-mode-aware (in single mode they fold into the demo schema as
    # pg_<name>, so use _fq rather than the multi-mode catalog.agent_ledger_pg.<name>).
    _synced_table_names = [
        _fq("agent_ledger_pg", "agent_steps"),
        _fq("agent_ledger_pg", "agent_summary"),
        _fq("agent_ledger_pg", "clean_spans"),
        _fq("agent_ledger_pg", "agent_decisions"),
    ]
    from databricks.sdk.errors import ResourceConflict

    _triggered = []
    for _st_name in _synced_table_names:
        _st = _wc.database.get_synced_database_table(name=_st_name)
        _pipeline_id = _st.data_synchronization_status.pipeline_id
        try:
            _wc.pipelines.start_update(pipeline_id=_pipeline_id)
            print(f"Triggered sync pipeline for {_st_name} (pipeline: {_pipeline_id})")
        except ResourceConflict:
            print(f"Pipeline {_pipeline_id} already has an active update — waiting for it ({_st_name})")
        _triggered.append((_st_name, _pipeline_id))

    for _st_name, _pipeline_id in _triggered:
        _elapsed = 0
        while _elapsed < _SYNC_TIMEOUT:
            _update = _wc.pipelines.get(pipeline_id=_pipeline_id)
            _state = _update.latest_updates[0].state.value if _update.latest_updates else "UNKNOWN"
            if _state in ("COMPLETED", "IDLE"):
                print(f"Sync completed for {_st_name} ({_elapsed}s)")
                break
            if _state in ("FAILED", "CANCELED"):
                raise RuntimeError(f"Sync FAILED for {_st_name} (pipeline: {_pipeline_id}, state: {_state})")
            time.sleep(_SYNC_POLL_INTERVAL)
            _elapsed += _SYNC_POLL_INTERVAL
        else:
            raise RuntimeError(f"Sync TIMED OUT for {_st_name} after {_SYNC_TIMEOUT}s (pipeline: {_pipeline_id})")
else:
    print("No new sessions extracted — skipping sync trigger")

# COMMAND ----------

dbutils.notebook.exit(json.dumps({
    "status": "success",
    "new_traces": int(_new_count),
    "total_steps": int(_total_steps),
    "total_summaries": int(_total_summaries),
}))
