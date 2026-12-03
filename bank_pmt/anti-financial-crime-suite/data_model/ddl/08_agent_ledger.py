# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # agent_ledger — DDL
# MAGIC GENERATED from `contracts/08_agent_ledger.yaml` — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
# MAGIC
# MAGIC One CREATE TABLE per cell (with column/table comments, PK, CHECK constraints), then a reconcile call that ALTERs an EXISTING table up to the contract (adds new nullable columns; fails loud on breaking drift) — so re-deploying over a live catalog picks up additive contract changes instead of silently ignoring them. Foreign keys are added by the `98_constraints` notebook after all tables exist.

# COMMAND ----------

dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.text("table_names", "", "Comma-separated tables; empty means all")
catalog = dbutils.widgets.get("catalog")
selected_tables = {name.strip() for name in dbutils.widgets.get("table_names").split(",") if name.strip()}
# The catalog is a deploy prerequisite the institution provisions (+ grants the deploy identity
# MANAGE); the suite owns only what is INSIDE it. We do NOT CREATE CATALOG (fails opaquely on a
# default-storage metastore) — CREATE SCHEMA below fails loud if the catalog is absent. See README.
for s in ('agent_ledger', 'audit', 'gold', 'governance', 'reference', 'reporting', 'silver'):
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{s}`")
print("catalog:", catalog)

# COMMAND ----------

import re

def schema_diff(expected: list[dict], actual: dict) -> tuple[list[dict], list[str], list[tuple]]:
    """Pure diff of a contract's expected columns against a live table's actual columns.

    `expected`: list of {name, type, not_null, comment}. `actual`: {col_name: data_type} as read
    from DESCRIBE. Returns (added, dropped, retyped):
      added   — expected columns absent from the live table (safe to ADD if nullable / empty table)
      dropped — live columns the contract no longer declares (BREAKING: rename/drop)
      retyped — columns whose type changed (BREAKING)
    Types are normalized (lowercased, spaces stripped) so DECIMAL(3,2) == decimal(3,2). No I/O —
    unit-tested directly; the reconcile step below wraps it with the Spark calls.
    """
    def norm(t):
        # Canonicalize to the form DESCRIBE TABLE returns, so an alias in the contract never reads as
        # drift against the live table. Spark stores several type ALIASES under one canonical name:
        # LONG→bigint, INTEGER→int, NUMERIC→decimal, REAL→float. Without this, a contract column typed
        # `LONG` (valid SQL) diffs against the stored `bigint` and the reconcile wrongly refuses the
        # deploy as BREAKING. Substring-safe: no canonical Spark type name contains these as a
        # substring, and it also rewrites nested types (e.g. array<long> → array<bigint>).
        t = t.lower().replace(" ", "")
        for alias, canon in (("long", "bigint"), ("integer", "int"), ("numeric", "decimal"), ("real", "float")):
            t = t.replace(alias, canon)
        return t
    actual_n = {k.lower(): norm(v) for k, v in actual.items()}
    exp_types = {c["name"].lower(): norm(c["type"]) for c in expected}
    added = [c for c in expected if c["name"].lower() not in actual_n]
    dropped = [a for a in actual_n if a not in exp_types]
    retyped = [(n, actual_n[n], exp_types[n]) for n in exp_types
               if n in actual_n and actual_n[n] != exp_types[n]]
    return added, dropped, retyped


def reconcile_table(spark, catalog: str, schema: str, table: str, expected: list[dict]) -> dict:
    """Reconcile a live table to its contract — additive changes applied, breaking changes refused.

    Runs AFTER `CREATE TABLE IF NOT EXISTS` (which builds a fresh table but silently ignores an
    existing one — the drift trap). On a fresh table this is a no-op; on an existing table it applies
    the difference:
      * new NULLABLE column          -> ALTER ADD COLUMN (invisible to existing readers; safe)
      * new NOT NULL column, empty    -> ADD COLUMN then SET NOT NULL (no rows to violate)
      * new NOT NULL column, populated-> FAIL LOUD (Delta cannot backfill; needs a reviewed migration)
      * dropped / renamed / retyped   -> FAIL LOUD (breaking; use expand->migrate->contract, never a
                                         routine deploy — see docs/decisions/2026-07-22-schema-evolution.md)
    Column-mapping mode 'name' (set on every table) is what makes the additive ALTERs metadata-only.
    Fail-closed by design: it refuses a destructive change rather than guessing.

    CHECK constraints are reconciled the same way, by :func:`reconcile_constraints`.
    """
    fqn = f"`{catalog}`.`{schema}`.`{table}`"
    actual = {}
    for r in spark.sql(f"DESCRIBE TABLE {fqn}").collect():
        cn = (r["col_name"] or "").strip()
        if cn == "" or cn.startswith("#"):
            break  # DESCRIBE appends a partition/detail section after a blank line
        actual[cn] = r["data_type"]
    added, dropped, retyped = schema_diff(expected, actual)
    if dropped or retyped:
        raise Exception(
            f"BREAKING schema drift on {fqn}: dropped/renamed={dropped}; retyped={retyped}. "
            f"Additive reconcile refuses destructive changes — if intended, use the explicit "
            f"expand->migrate->contract path (docs/decisions/2026-07-22-schema-evolution.md), never a routine deploy.")
    if not added:
        return {"table": f"{schema}.{table}", "added": []}
    nonempty = len(spark.sql(f"SELECT 1 FROM {fqn} LIMIT 1").take(1)) > 0
    for c in added:
        nn = bool(c.get("not_null"))
        if nn and nonempty:
            raise Exception(
                f"BREAKING: contract adds NOT NULL column '{c['name']}' to non-empty {fqn} — Delta "
                f"cannot backfill a value. Add it nullable, backfill, then enforce NOT NULL as a "
                f"reviewed migration (docs/decisions/2026-07-22-schema-evolution.md).")
        comment = (" COMMENT '" + c["comment"].replace("'", "''") + "'") if c.get("comment") else ""
        spark.sql(f"ALTER TABLE {fqn} ADD COLUMNS ({c['name']} {c['type']}{comment})")
        if nn:  # empty table -> safe to enforce immediately
            spark.sql(f"ALTER TABLE {fqn} ALTER COLUMN {c['name']} SET NOT NULL")
    names = [c["name"] for c in added]
    print(f"  reconciled {schema}.{table}: added {names}")
    return {"table": f"{schema}.{table}", "added": names}


def _live_check_constraints(spark, fqn: str) -> dict[str, str]:
    """The CHECK constraints the live table actually enforces: ``{name: expression}``.

    Delta exposes each one as a table property named ``delta.constraints.<name>``, so what is enforced can
    be compared with the contract rather than assumed.
    """
    prefix = "delta.constraints."
    return {r["key"][len(prefix):]: (r["value"] or "").strip()
            for r in spark.sql(f"SHOW TBLPROPERTIES {fqn}").collect()
            if (r["key"] or "").startswith(prefix)}


def _normalise_check(expr: str) -> str:
    """A CHECK expression reduced to what it MEANS, for comparison.

    Delta echoes an expression back with its own spacing and casing, so a literal compare would report a
    difference on every constraint and every deploy would rewrite all of them. Collapsing whitespace and
    case leaves a form in which a difference is a real difference — the only kind worth acting on.
    """
    return re.sub(r"\s+", " ", (expr or "")).strip().lower()


def reconcile_constraints(spark, catalog: str, schema: str, table: str,
                          expected: dict[str, str]) -> dict:
    """Reconcile the live CHECK constraints to the contract. Returns what changed.

    ``expected`` is ``{constraint_name: expression}`` from the contract. A constraint is rewritten only where
    the enforced expression differs, and the result is READ BACK to confirm the change took.

    ``ADD CONSTRAINT`` fails when the constraint already exists, so DDL that merely tolerates that failure
    freezes the FIRST version ever applied: widening an enum then does nothing, and the table goes on
    rejecting values the contract accepts, citing a rule the contract no longer contains. Comparing against
    what is live — in the one place that already reconciles columns — removes the guess. The contract states
    what a table enforces and the table is made to match it, or the deploy fails naming the constraint it
    could not move. A constraint absent from the contract is DROPPED, because the contract is the whole
    statement of what a table enforces.
    """
    fqn = f"`{catalog}`.`{schema}`.`{table}`"
    live = _live_check_constraints(spark, fqn)
    changed, added, removed = [], [], []
    for name, expr in expected.items():
        if name in live and _normalise_check(live[name]) == _normalise_check(expr):
            continue                                    # already enforcing exactly this
        if name in live:
            spark.sql(f"ALTER TABLE {fqn} DROP CONSTRAINT {name}")
            changed.append(name)
        else:
            added.append(name)
        spark.sql(f"ALTER TABLE {fqn} ADD CONSTRAINT {name} CHECK ({expr})")
    for name in live:
        if name not in expected:
            spark.sql(f"ALTER TABLE {fqn} DROP CONSTRAINT {name}")
            removed.append(name)
    # An ALTER that reported success but left the old rule enforced is precisely the failure this exists to
    # catch, so the outcome is confirmed rather than assumed.
    if changed or added or removed:
        now = _live_check_constraints(spark, fqn)
        stale = [n for n, e in expected.items()
                 if n not in now or _normalise_check(now[n]) != _normalise_check(e)]
        lingering = [n for n in removed if n in now]
        if stale or lingering:
            raise Exception(
                f"CONSTRAINT drift on {fqn}: {stale + lingering} do not match the contract after "
                f"reconciling. The table enforces rules the contract does not describe, so writes will be "
                f"rejected for reasons no contract explains.")
        print(f"  constraints {schema}.{table}: changed={changed} added={added} removed={removed}")
    return {"table": f"{schema}.{table}", "changed": changed, "added": added, "removed": removed}


# COMMAND ----------

# MAGIC %md
# MAGIC ## `agent_ledger.agent_steps`  (EVENT · writer: agent_ledger)
# MAGIC
# MAGIC Conceptual agentic steps extracted from MLflow trace spans via ai_query. Append-only; the extraction job inserts steps only for sessions not already processed (anti-join on session_id). One row per step per session.

# COMMAND ----------

if not selected_tables or 'agent_steps' in selected_tables:
    # create agent_steps
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.agent_ledger.agent_steps (
      session_id STRING NOT NULL COMMENT 'Logical workflow ID — derived from mlflow.trace.session (or trace_id when no session)',
      trace_ids ARRAY<STRING> COMMENT 'All trace_ids belonging to this session',
      step_id STRING NOT NULL,
      step_number INT NOT NULL,
      step_name STRING NOT NULL,
      step_type STRING COMMENT 'One of: trigger, reasoning, tool, guardrail, human_review, decision',
      inputs_summary STRING,
      key_facts ARRAY<STRING>,
      output_summary STRING,
      reasoning STRING,
      parent_steps ARRAY<STRING>,
      source_span_ids ARRAY<STRING> COMMENT 'FK to clean_spans.span_id — the raw OTEL spans that compose this step',
      data_sources ARRAY<STRING> COMMENT 'Tables, APIs, or UC Functions referenced during this step (AI-extracted)',
      evidence_quotes STRING COMMENT 'JSON array of evidence quotes with span_id, trace_id, span_name, text, field per entry',
      model_name STRING COMMENT 'LLM model used in this step (derived from linked spans)',
      step_run_timestamp TIMESTAMP,
      extracted_at TIMESTAMP DEFAULT current_timestamp()
    )
    COMMENT 'Conceptual agentic steps extracted from MLflow trace spans via ai_query. Append-only; the extraction job inserts steps only for sessions not already processed (anti-join on session_id). One row per step per session. [EVENT: append-only, never UPDATE. Writer: agent_ledger. Readers: reporting, investigations]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name', 'delta.enableChangeDataFeed' = 'true', 'delta.feature.allowColumnDefaults' = 'supported')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'agent_ledger', 'agent_steps', [{'name': 'session_id', 'type': 'STRING', 'not_null': True, 'comment': 'Logical workflow ID — derived from mlflow.trace.session (or trace_id when no session)'}, {'name': 'trace_ids', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'All trace_ids belonging to this session'}, {'name': 'step_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'step_number', 'type': 'INT', 'not_null': True, 'comment': ''}, {'name': 'step_name', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'step_type', 'type': 'STRING', 'not_null': False, 'comment': 'One of: trigger, reasoning, tool, guardrail, human_review, decision'}, {'name': 'inputs_summary', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'key_facts', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': ''}, {'name': 'output_summary', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'reasoning', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'parent_steps', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': ''}, {'name': 'source_span_ids', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'FK to clean_spans.span_id — the raw OTEL spans that compose this step'}, {'name': 'data_sources', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'Tables, APIs, or UC Functions referenced during this step (AI-extracted)'}, {'name': 'evidence_quotes', 'type': 'STRING', 'not_null': False, 'comment': 'JSON array of evidence quotes with span_id, trace_id, span_name, text, field per entry'}, {'name': 'model_name', 'type': 'STRING', 'not_null': False, 'comment': 'LLM model used in this step (derived from linked spans)'}, {'name': 'step_run_timestamp', 'type': 'TIMESTAMP', 'not_null': False, 'comment': ''}, {'name': 'extracted_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': ''}])
else:
    print('skipped table: agent_steps')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `agent_ledger.agent_summary`  (STATE · writer: agent_ledger)
# MAGIC
# MAGIC One-paragraph use-case summary per agent trace for Vector Search embedding (the agent_summary_idx index is built on this table). MUTABLE — the extraction job UPDATEs status/retry_count as an IN_PROGRESS session is re-evaluated across runs. One row per session.

# COMMAND ----------

if not selected_tables or 'agent_summary' in selected_tables:
    # create agent_summary
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.agent_ledger.agent_summary (
      session_id STRING NOT NULL COMMENT 'Logical workflow ID — derived from mlflow.trace.session (or trace_id when no session)',
      parent_run_id STRING COMMENT 'Parent application run that correlates related agent sessions — copied from the afc.parent_run_id trace tag when present',
      trace_ids ARRAY<STRING> COMMENT 'All trace_ids belonging to this session',
      use_case_name STRING,
      agent_run_timestamp TIMESTAMP,
      summary STRING,
      app_link STRING COMMENT 'Deep link to the trace detail page in the Agent Ledger app',
      model_name STRING COMMENT 'Primary LLM model used in this session',
      total_input_tokens LONG COMMENT 'Sum of input tokens across all LLM calls',
      total_output_tokens LONG COMMENT 'Sum of output tokens across all LLM calls',
      total_tokens LONG COMMENT 'Sum of total tokens across all LLM calls',
      llm_call_count INT COMMENT 'Number of LLM calls in this session',
      total_duration_ms LONG COMMENT 'End-to-end pipeline duration in milliseconds',
      created_at TIMESTAMP DEFAULT current_timestamp(),
      status STRING COMMENT 'COMPLETED | IN_PROGRESS | QUARANTINED | PENDING_DELETE',
      retry_count INT COMMENT 'Number of extraction runs that evaluated this session'
    )
    COMMENT 'One-paragraph use-case summary per agent trace for Vector Search embedding (the agent_summary_idx index is built on this table). MUTABLE — the extraction job UPDATEs status/retry_count as an IN_PROGRESS session is re-evaluated across runs. One row per session. [STATE: mutable, single writer. Writer: agent_ledger. Readers: reporting, investigations]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name', 'delta.enableChangeDataFeed' = 'true', 'delta.feature.allowColumnDefaults' = 'supported')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'agent_ledger', 'agent_summary', [{'name': 'session_id', 'type': 'STRING', 'not_null': True, 'comment': 'Logical workflow ID — derived from mlflow.trace.session (or trace_id when no session)'}, {'name': 'parent_run_id', 'type': 'STRING', 'not_null': False, 'comment': 'Parent application run that correlates related agent sessions — copied from the afc.parent_run_id trace tag when present'}, {'name': 'trace_ids', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'All trace_ids belonging to this session'}, {'name': 'use_case_name', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'agent_run_timestamp', 'type': 'TIMESTAMP', 'not_null': False, 'comment': ''}, {'name': 'summary', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'app_link', 'type': 'STRING', 'not_null': False, 'comment': 'Deep link to the trace detail page in the Agent Ledger app'}, {'name': 'model_name', 'type': 'STRING', 'not_null': False, 'comment': 'Primary LLM model used in this session'}, {'name': 'total_input_tokens', 'type': 'LONG', 'not_null': False, 'comment': 'Sum of input tokens across all LLM calls'}, {'name': 'total_output_tokens', 'type': 'LONG', 'not_null': False, 'comment': 'Sum of output tokens across all LLM calls'}, {'name': 'total_tokens', 'type': 'LONG', 'not_null': False, 'comment': 'Sum of total tokens across all LLM calls'}, {'name': 'llm_call_count', 'type': 'INT', 'not_null': False, 'comment': 'Number of LLM calls in this session'}, {'name': 'total_duration_ms', 'type': 'LONG', 'not_null': False, 'comment': 'End-to-end pipeline duration in milliseconds'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': ''}, {'name': 'status', 'type': 'STRING', 'not_null': False, 'comment': 'COMPLETED | IN_PROGRESS | QUARANTINED | PENDING_DELETE'}, {'name': 'retry_count', 'type': 'INT', 'not_null': False, 'comment': 'Number of extraction runs that evaluated this session'}])
else:
    print('skipped table: agent_summary')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `agent_ledger.agent_decisions`  (EVENT · writer: agent_ledger)
# MAGIC
# MAGIC Deterministic decision events promoted from decision.* span attributes (no LLM). One row per decision event per session (agent recommendation = event_seq 1, human/QA overrides = 2+). Immutable — the extraction job MERGEs on (session_id, event_seq) and inserts only unmatched events, never updates. Dedup key (session_id, event_seq).

# COMMAND ----------

if not selected_tables or 'agent_decisions' in selected_tables:
    # create agent_decisions
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.agent_ledger.agent_decisions (
      session_id STRING NOT NULL COMMENT 'Case key — derived from mlflow.trace.session; joins agent_summary',
      event_seq INT COMMENT '1 = agent recommendation, 2+ = human/QA events',
      actor STRING COMMENT 'agent | human | qa',
      outcome STRING COMMENT 'onboard | escalate | reject (generic enum)',
      confidence DOUBLE,
      supersedes INT COMMENT 'event_seq this overrides (NULL = original)',
      attributes MAP<STRING, STRING> COMMENT 'domain dimensions: line, screening_pep, risk_rating, policy_ref…',
      decided_at TIMESTAMP,
      extracted_at TIMESTAMP DEFAULT current_timestamp()
    )
    COMMENT 'Deterministic decision events promoted from decision.* span attributes (no LLM). One row per decision event per session (agent recommendation = event_seq 1, human/QA overrides = 2+). Immutable — the extraction job MERGEs on (session_id, event_seq) and inserts only unmatched events, never updates. Dedup key (session_id, event_seq). [EVENT: append-only, never UPDATE. Writer: agent_ledger. Readers: reporting, investigations]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name', 'delta.enableChangeDataFeed' = 'true', 'delta.feature.allowColumnDefaults' = 'supported')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'agent_ledger', 'agent_decisions', [{'name': 'session_id', 'type': 'STRING', 'not_null': True, 'comment': 'Case key — derived from mlflow.trace.session; joins agent_summary'}, {'name': 'event_seq', 'type': 'INT', 'not_null': False, 'comment': '1 = agent recommendation, 2+ = human/QA events'}, {'name': 'actor', 'type': 'STRING', 'not_null': False, 'comment': 'agent | human | qa'}, {'name': 'outcome', 'type': 'STRING', 'not_null': False, 'comment': 'onboard | escalate | reject (generic enum)'}, {'name': 'confidence', 'type': 'DOUBLE', 'not_null': False, 'comment': ''}, {'name': 'supersedes', 'type': 'INT', 'not_null': False, 'comment': 'event_seq this overrides (NULL = original)'}, {'name': 'attributes', 'type': 'MAP<STRING, STRING>', 'not_null': False, 'comment': 'domain dimensions: line, screening_pep, risk_rating, policy_ref…'}, {'name': 'decided_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': ''}, {'name': 'extracted_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': ''}])
else:
    print('skipped table: agent_decisions')
