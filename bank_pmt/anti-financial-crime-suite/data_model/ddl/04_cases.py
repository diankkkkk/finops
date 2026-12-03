# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # cases — DDL
# MAGIC GENERATED from `contracts/04_cases.yaml` — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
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
# MAGIC ## `gold.alerts`  (STATE · writer: screening, monitoring, kyc)
# MAGIC
# MAGIC System-generated alerts. Three writers by alert_type — all inserting through ONE shared create-alert routine (single code path, never per-module inserters); alert_status has a single writer (the alert's creator, for triage); case_id is cases-owned. The monotonic timestamps (created_at/triaged_at/closed_at) are the one-way lifecycle history.

# COMMAND ----------

if not selected_tables or 'alerts' in selected_tables:
    # create alerts
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.alerts (
      alert_id STRING NOT NULL COMMENT 'ULID',
      alert_type STRING NOT NULL COMMENT 'Which module raised it; kyc = CDD-refusal suspicious-transaction-report (STR) assessment trigger; one of: screening, monitoring, kyc',
      customer_id STRING COMMENT 'NULL when the alert concerns a non-customer transaction party; transaction_id is then mandatory',
      transaction_id STRING COMMENT 'NULL for kyc/behavioural alerts',
      screening_id STRING COMMENT 'The screening hit that raised this alert; populated when alert_type = screening — keeps the evidence chain walkable from case to list entry',
      alert_score DECIMAL(5,4) COMMENT 'ML prioritisation score',
      typology_version_id STRING COMMENT 'The exact typology version the alert fired against — pins the definition so the alert stays explainable after re-tuning',
      model_version STRING COMMENT 'Model version tracking',
      alert_status STRING NOT NULL COMMENT 'Triage lifecycle only; promotion is derived from case_id; one of: open, triaged, closed',
      case_id STRING COMMENT 'Cases-owned column (write exception #1). NOT NULL = promoted',
      created_at TIMESTAMP NOT NULL,
      triaged_at TIMESTAMP COMMENT 'Monotonic lifecycle timestamps — alert processing speed is an AMLA RTS metric',
      closed_at TIMESTAMP,
      updated_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_alerts PRIMARY KEY (alert_id) NOT ENFORCED
    )
    CLUSTER BY (created_at, customer_id)
    COMMENT 'System-generated alerts. Three writers by alert_type — all inserting through ONE shared create-alert routine (single code path, never per-module inserters); alert_status has a single writer (the alert''s creator, for triage); case_id is cases-owned. The monotonic timestamps (created_at/triaged_at/closed_at) are the one-way lifecycle history. [STATE: mutable, single writer. Writer: screening, monitoring, kyc. Readers: investigations]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name', 'delta.enableChangeDataFeed' = 'true')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'alerts', [{'name': 'alert_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'alert_type', 'type': 'STRING', 'not_null': True, 'comment': 'Which module raised it; kyc = CDD-refusal suspicious-transaction-report (STR) assessment trigger; one of: screening, monitoring, kyc'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': False, 'comment': 'NULL when the alert concerns a non-customer transaction party; transaction_id is then mandatory'}, {'name': 'transaction_id', 'type': 'STRING', 'not_null': False, 'comment': 'NULL for kyc/behavioural alerts'}, {'name': 'screening_id', 'type': 'STRING', 'not_null': False, 'comment': 'The screening hit that raised this alert; populated when alert_type = screening — keeps the evidence chain walkable from case to list entry'}, {'name': 'alert_score', 'type': 'DECIMAL(5,4)', 'not_null': False, 'comment': 'ML prioritisation score'}, {'name': 'typology_version_id', 'type': 'STRING', 'not_null': False, 'comment': 'The exact typology version the alert fired against — pins the definition so the alert stays explainable after re-tuning'}, {'name': 'model_version', 'type': 'STRING', 'not_null': False, 'comment': 'Model version tracking'}, {'name': 'alert_status', 'type': 'STRING', 'not_null': True, 'comment': 'Triage lifecycle only; promotion is derived from case_id; one of: open, triaged, closed'}, {'name': 'case_id', 'type': 'STRING', 'not_null': False, 'comment': 'Cases-owned column (write exception #1). NOT NULL = promoted'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'triaged_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'Monotonic lifecycle timestamps — alert processing speed is an AMLA RTS metric'}, {'name': 'closed_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': ''}, {'name': 'updated_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'gold', 'alerts', {'chk_alerts_alert_type': "alert_type IN ('screening', 'monitoring', 'kyc')", 'chk_alerts_alert_status': "alert_status IN ('open', 'triaged', 'closed')", 'chk_alerts_subject_present': 'customer_id IS NOT NULL OR transaction_id IS NOT NULL'})
else:
    print('skipped table: alerts')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.monitoring_detections`  (EVENT · writer: monitoring)
# MAGIC
# MAGIC Immutable relationship-level monitoring model output linked to the operational alert. Stores the exact observation window, feature snapshot, model version, peer cohort and explanation used when the alert was raised. Dedup key alert_id.

# COMMAND ----------

if not selected_tables or 'monitoring_detections' in selected_tables:
    # create monitoring_detections
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.monitoring_detections (
      monitoring_detection_id STRING NOT NULL COMMENT 'ULID',
      alert_id STRING NOT NULL,
      subject_customer_ids ARRAY<STRING> NOT NULL COMMENT 'Customers included in the relationship graph evaluated by the model',
      observation_started_at TIMESTAMP NOT NULL,
      observation_ended_at TIMESTAMP NOT NULL,
      feature_snapshot_id STRING NOT NULL,
      model_version STRING NOT NULL,
      peer_group STRING NOT NULL,
      feature_values STRING NOT NULL COMMENT 'Canonical JSON object of named model inputs',
      feature_attributions STRING NOT NULL COMMENT 'Canonical JSON object of SHAP attributions; absolute displayed contributions sum to one',
      detected_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_monitoring_detections PRIMARY KEY (monitoring_detection_id) NOT ENFORCED
    )
    COMMENT 'Immutable relationship-level monitoring model output linked to the operational alert. Stores the exact observation window, feature snapshot, model version, peer cohort and explanation used when the alert was raised. Dedup key alert_id. [EVENT: append-only, never UPDATE. Writer: monitoring. Readers: investigations]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'monitoring_detections', [{'name': 'monitoring_detection_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'alert_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'subject_customer_ids', 'type': 'ARRAY<STRING>', 'not_null': True, 'comment': 'Customers included in the relationship graph evaluated by the model'}, {'name': 'observation_started_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'observation_ended_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'feature_snapshot_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'model_version', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'peer_group', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'feature_values', 'type': 'STRING', 'not_null': True, 'comment': 'Canonical JSON object of named model inputs'}, {'name': 'feature_attributions', 'type': 'STRING', 'not_null': True, 'comment': 'Canonical JSON object of SHAP attributions; absolute displayed contributions sum to one'}, {'name': 'detected_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
else:
    print('skipped table: monitoring_detections')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.monitoring_alert_dispositions`  (EVENT · writer: monitoring)
# MAGIC
# MAGIC Human monitoring analyst judgement of a machine-generated alert. Append-only and separate from monitoring_detections; an amended judgement is a new row. Dedup key (alert_id, decided_at).

# COMMAND ----------

if not selected_tables or 'monitoring_alert_dispositions' in selected_tables:
    # create monitoring_alert_dispositions
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.monitoring_alert_dispositions (
      monitoring_disposition_id STRING NOT NULL COMMENT 'ULID',
      alert_id STRING NOT NULL,
      disposition_decision STRING NOT NULL COMMENT 'one of: false_positive, escalate',
      disposition_rationale STRING NOT NULL COMMENT 'PII',
      policy_id STRING NOT NULL COMMENT 'Exact monitoring disposition policy version applied',
      decided_by STRING NOT NULL COMMENT 'Opaque analyst identity',
      decided_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_monitoring_alert_dispositions PRIMARY KEY (monitoring_disposition_id) NOT ENFORCED
    )
    COMMENT 'Human monitoring analyst judgement of a machine-generated alert. Append-only and separate from monitoring_detections; an amended judgement is a new row. Dedup key (alert_id, decided_at). [EVENT: append-only, never UPDATE. Writer: monitoring. Readers: investigations]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'monitoring_alert_dispositions', [{'name': 'monitoring_disposition_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'alert_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'disposition_decision', 'type': 'STRING', 'not_null': True, 'comment': 'one of: false_positive, escalate'}, {'name': 'disposition_rationale', 'type': 'STRING', 'not_null': True, 'comment': 'PII'}, {'name': 'policy_id', 'type': 'STRING', 'not_null': True, 'comment': 'Exact monitoring disposition policy version applied'}, {'name': 'decided_by', 'type': 'STRING', 'not_null': True, 'comment': 'Opaque analyst identity'}, {'name': 'decided_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'gold', 'monitoring_alert_dispositions', {'chk_monitoring_alert_dispositions_disposition_decision': "disposition_decision IN ('false_positive', 'escalate')"})
else:
    print('skipped table: monitoring_alert_dispositions')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.cases`  (STATE · writer: investigations)
# MAGIC
# MAGIC Investigation cases — case_status is the O(1) current value; every transition is a case_actions row carrying new_case_status. Alert membership is read from alerts.case_id.

# COMMAND ----------

if not selected_tables or 'cases' in selected_tables:
    # create cases
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.cases (
      case_id STRING NOT NULL COMMENT 'ULID',
      case_type STRING NOT NULL COMMENT 'one of: screening_hit, monitoring_pattern, kyc_refusal, manual',
      customer_id STRING COMMENT 'NULL only for counterparty investigations (suspicious party is not a customer); such a case must contain at least one promoted alert carrying transaction_id — asserted by validation',
      case_priority STRING COMMENT 'one of: low, medium, high, critical',
      case_status STRING NOT NULL COMMENT 'Written in the same transaction as the case_actions row carrying new_case_status; validation asserts it equals the latest such action; one of: open, assigned, investigating, under_review, disposed',
      assigned_to STRING COMMENT 'Opaque identity string',
      created_at TIMESTAMP NOT NULL,
      updated_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_cases PRIMARY KEY (case_id) NOT ENFORCED
    )
    COMMENT 'Investigation cases — case_status is the O(1) current value; every transition is a case_actions row carrying new_case_status. Alert membership is read from alerts.case_id. [STATE: mutable, single writer. Writer: investigations. Readers: reporting, risk_engine]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name', 'delta.enableChangeDataFeed' = 'true')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'cases', [{'name': 'case_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'case_type', 'type': 'STRING', 'not_null': True, 'comment': 'one of: screening_hit, monitoring_pattern, kyc_refusal, manual'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': False, 'comment': 'NULL only for counterparty investigations (suspicious party is not a customer); such a case must contain at least one promoted alert carrying transaction_id — asserted by validation'}, {'name': 'case_priority', 'type': 'STRING', 'not_null': False, 'comment': 'one of: low, medium, high, critical'}, {'name': 'case_status', 'type': 'STRING', 'not_null': True, 'comment': 'Written in the same transaction as the case_actions row carrying new_case_status; validation asserts it equals the latest such action; one of: open, assigned, investigating, under_review, disposed'}, {'name': 'assigned_to', 'type': 'STRING', 'not_null': False, 'comment': 'Opaque identity string'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'updated_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'gold', 'cases', {'chk_cases_case_type': "case_type IN ('screening_hit', 'monitoring_pattern', 'kyc_refusal', 'manual')", 'chk_cases_case_priority': "case_priority IS NULL OR case_priority IN ('low', 'medium', 'high', 'critical')", 'chk_cases_case_status': "case_status IN ('open', 'assigned', 'investigating', 'under_review', 'disposed')"})
else:
    print('skipped table: cases')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.case_evidence`  (EVENT · writer: investigations)
# MAGIC
# MAGIC Evidence items with provenance (chain of custody). Immutable. Dedup key (case_id, content_reference).

# COMMAND ----------

if not selected_tables or 'case_evidence' in selected_tables:
    # create case_evidence
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.case_evidence (
      evidence_id STRING NOT NULL COMMENT 'ULID',
      case_id STRING NOT NULL,
      evidence_type STRING NOT NULL COMMENT 'one of: document, data_extract, screening_result, agent_finding, external_source',
      evidence_source STRING COMMENT 'Provenance of the evidence item; one of: internal_system, external_provider, agent_tool, human_input',
      content_reference STRING COMMENT 'Pointer (document_id, screening_id, volume path…), not the content itself',
      collected_by STRING NOT NULL COMMENT 'one of: agent, human',
      collected_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_case_evidence PRIMARY KEY (evidence_id) NOT ENFORCED
    )
    COMMENT 'Evidence items with provenance (chain of custody). Immutable. Dedup key (case_id, content_reference). [EVENT: append-only, never UPDATE. Writer: investigations. Readers: reporting]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'case_evidence', [{'name': 'evidence_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'case_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'evidence_type', 'type': 'STRING', 'not_null': True, 'comment': 'one of: document, data_extract, screening_result, agent_finding, external_source'}, {'name': 'evidence_source', 'type': 'STRING', 'not_null': False, 'comment': 'Provenance of the evidence item; one of: internal_system, external_provider, agent_tool, human_input'}, {'name': 'content_reference', 'type': 'STRING', 'not_null': False, 'comment': 'Pointer (document_id, screening_id, volume path…), not the content itself'}, {'name': 'collected_by', 'type': 'STRING', 'not_null': True, 'comment': 'one of: agent, human'}, {'name': 'collected_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'gold', 'case_evidence', {'chk_case_evidence_evidence_type': "evidence_type IN ('document', 'data_extract', 'screening_result', 'agent_finding', 'external_source')", 'chk_case_evidence_evidence_source': "evidence_source IS NULL OR evidence_source IN ('internal_system', 'external_provider', 'agent_tool', 'human_input')", 'chk_case_evidence_collected_by': "collected_by IN ('agent', 'human')"})
else:
    print('skipped table: case_evidence')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.case_actions`  (EVENT · writer: investigations)
# MAGIC
# MAGIC Case audit trail — every action, decision, override. Immutable; a status transition is an action row carrying new_case_status. Dedup key (case_id, performed_at, action_type).

# COMMAND ----------

if not selected_tables or 'case_actions' in selected_tables:
    # create case_actions
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.case_actions (
      action_id STRING NOT NULL COMMENT 'ULID',
      case_id STRING NOT NULL,
      action_type STRING NOT NULL COMMENT 'Open vocabulary by design (audit trail must accept new action kinds without a schema change) — e.g. assigned, evidence_added, escalated, disposition_proposed, status_change',
      new_case_status STRING COMMENT 'Set when this action changed the case status — the status the case transitioned TO; the rows where this is set are the case lifecycle history; one of: open, assigned, investigating, under_review, disposed',
      performed_by STRING NOT NULL COMMENT 'Opaque identity string',
      performed_at TIMESTAMP NOT NULL,
      action_details STRING COMMENT 'PII',
      override_justification STRING COMMENT 'Set when the action overrides an agent recommendation; PII',
      CONSTRAINT pk_case_actions PRIMARY KEY (action_id) NOT ENFORCED
    )
    COMMENT 'Case audit trail — every action, decision, override. Immutable; a status transition is an action row carrying new_case_status. Dedup key (case_id, performed_at, action_type). [EVENT: append-only, never UPDATE. Writer: investigations. Readers: reporting]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'case_actions', [{'name': 'action_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'case_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'action_type', 'type': 'STRING', 'not_null': True, 'comment': 'Open vocabulary by design (audit trail must accept new action kinds without a schema change) — e.g. assigned, evidence_added, escalated, disposition_proposed, status_change'}, {'name': 'new_case_status', 'type': 'STRING', 'not_null': False, 'comment': 'Set when this action changed the case status — the status the case transitioned TO; the rows where this is set are the case lifecycle history; one of: open, assigned, investigating, under_review, disposed'}, {'name': 'performed_by', 'type': 'STRING', 'not_null': True, 'comment': 'Opaque identity string'}, {'name': 'performed_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'action_details', 'type': 'STRING', 'not_null': False, 'comment': 'PII'}, {'name': 'override_justification', 'type': 'STRING', 'not_null': False, 'comment': 'Set when the action overrides an agent recommendation; PII'}])
    reconcile_constraints(spark, catalog, 'gold', 'case_actions', {'chk_case_actions_new_case_status': "new_case_status IS NULL OR new_case_status IN ('open', 'assigned', 'investigating', 'under_review', 'disposed')"})
else:
    print('skipped table: case_actions')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.case_dispositions`  (EVENT · writer: investigations)
# MAGIC
# MAGIC Case outcomes, four-eyes reviewed — APPEND-ONLY; a row is written only when the disposition is approved (reviews complete), and an amended disposition is a new row superseding the prior (latest approved_at wins). Proposals in flight live in case_actions. Dedup key (case_id, approved_at).

# COMMAND ----------

if not selected_tables or 'case_dispositions' in selected_tables:
    # create case_dispositions
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.case_dispositions (
      disposition_id STRING NOT NULL COMMENT 'ULID',
      case_id STRING NOT NULL,
      disposition_outcome STRING NOT NULL COMMENT 'file_sar hands off to Module 5 reporting; exit_relationship starts off-boarding; one of: no_action, monitor, file_sar, exit_relationship',
      policy_id STRING NOT NULL COMMENT 'The approval-rules policy version row in force when this disposition was approved — pinned fact, never derived from timestamps',
      rationale STRING NOT NULL COMMENT 'PII',
      reviewer_1 STRING NOT NULL COMMENT 'First reviewer; four-eyes: reviewer_2 is mandatory for SAR-candidate and high-risk dispositions',
      reviewer_2 STRING COMMENT 'Mandatory for SAR-candidate and high-risk dispositions (four-eyes)',
      approved_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_case_dispositions PRIMARY KEY (disposition_id) NOT ENFORCED
    )
    COMMENT 'Case outcomes, four-eyes reviewed — APPEND-ONLY; a row is written only when the disposition is approved (reviews complete), and an amended disposition is a new row superseding the prior (latest approved_at wins). Proposals in flight live in case_actions. Dedup key (case_id, approved_at). [EVENT: append-only, never UPDATE. Writer: investigations. Readers: reporting, risk_engine]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'case_dispositions', [{'name': 'disposition_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'case_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'disposition_outcome', 'type': 'STRING', 'not_null': True, 'comment': 'file_sar hands off to Module 5 reporting; exit_relationship starts off-boarding; one of: no_action, monitor, file_sar, exit_relationship'}, {'name': 'policy_id', 'type': 'STRING', 'not_null': True, 'comment': 'The approval-rules policy version row in force when this disposition was approved — pinned fact, never derived from timestamps'}, {'name': 'rationale', 'type': 'STRING', 'not_null': True, 'comment': 'PII'}, {'name': 'reviewer_1', 'type': 'STRING', 'not_null': True, 'comment': 'First reviewer; four-eyes: reviewer_2 is mandatory for SAR-candidate and high-risk dispositions'}, {'name': 'reviewer_2', 'type': 'STRING', 'not_null': False, 'comment': 'Mandatory for SAR-candidate and high-risk dispositions (four-eyes)'}, {'name': 'approved_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'gold', 'case_dispositions', {'chk_case_dispositions_disposition_outcome': "disposition_outcome IN ('no_action', 'monitor', 'file_sar', 'exit_relationship')"})
else:
    print('skipped table: case_dispositions')
