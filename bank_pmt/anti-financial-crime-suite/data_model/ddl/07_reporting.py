# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # reporting — DDL
# MAGIC GENERATED from `contracts/07_reporting.yaml` — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
# MAGIC
# MAGIC One CREATE TABLE per cell (with column/table comments, PK, CHECK constraints), then a reconcile call that ALTERs an EXISTING table up to the contract (adds new nullable columns; fails loud on breaking drift) — so re-deploying over a live catalog picks up additive contract changes instead of silently ignoring them. Foreign keys are added by the `98_constraints` notebook after all tables exist.

# COMMAND ----------

dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.text("table_names", "", "Comma-separated tables; empty means all")
catalog = dbutils.widgets.get("catalog")
selected_tables = {name.strip() for name in dbutils.widgets.get("table_names").split(",") if name.strip()}
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
schema_mode = dbutils.widgets.get("schema_mode").strip() or "multi"
demo_schema = dbutils.widgets.get("demo_schema").strip()
_CORE_SCHEMAS = ('agent_ledger', 'audit', 'gold', 'governance', 'reference', 'reporting', 'silver')
if schema_mode == "single":
    import re as _re
    if not demo_schema:
        raise ValueError("schema_mode=single requires demo_schema")
    _remap_pat = _re.compile(
        r"`?" + _re.escape(catalog) + r"`?\.`?(" + "|".join(_CORE_SCHEMAS) + r")`?\.`?(\w+)`?")
    _orig_spark_sql = spark.sql
    spark.sql = lambda q, *a, **k: _orig_spark_sql(
        _remap_pat.sub(lambda m: f"`{catalog}`.`{demo_schema}`.`{m.group(1)}_{m.group(2)}`", q), *a, **k)
if schema_mode == "single":
    if not any(r[0] == demo_schema for r in spark.sql(f"SHOW SCHEMAS IN `{catalog}`").collect()):
        raise ValueError(f"single mode: schema `{catalog}`.`{demo_schema}` must exist (this deploy cannot create it)")
else:
    for s in _CORE_SCHEMAS:
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{s}`")
print("catalog:", catalog, "| schema_mode:", schema_mode)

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
# MAGIC ## `reporting.sar_reports`  (STATE · writer: reporting)
# MAGIC
# MAGIC Suspicious transaction/activity reports (STR/SAR, AMLR Art. 69) — sar_status is the O(1) current value; the monotonic timestamps (created_at = draft, review_started_at, filed_at, acknowledged_at / rejected_at) are the transition history of this most regulator-sensitive artifact.

# COMMAND ----------

if not selected_tables or 'sar_reports' in selected_tables:
    # create sar_reports
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reporting.sar_reports (
      sar_id STRING NOT NULL COMMENT 'ULID',
      case_id STRING NOT NULL,
      disposition_id STRING NOT NULL COMMENT 'The exact case decision (four-eyes approved) that mandated this filing — dispositions are amendable, so the case alone does not identify it',
      customer_id STRING NOT NULL,
      sar_status STRING NOT NULL COMMENT 'rejected = the financial intelligence unit (FIU) refused the filing — re-filing starts a new report row; one of: draft, review, filed, acknowledged, rejected',
      suspicion_identified_at TIMESTAMP COMMENT 'When suspicion was first identified — the AMLR Art. 69 prompt-filing clock and the RPT-006 metric numerator (filed_at minus this)',
      review_started_at TIMESTAMP COMMENT 'When the draft moved to compliance review',
      filed_at TIMESTAMP COMMENT 'When the report was filed with the FIU — TIMESTAMP so the AMLR Art. 69 prompt-filing SLA (filed_at minus suspicion_identified_at, RPT-006) keeps time-of-day granularity',
      acknowledged_at TIMESTAMP COMMENT 'When the financial intelligence unit (FIU) acknowledged the filing',
      rejected_at TIMESTAMP COMMENT 'When the FIU rejected the filing — re-filing starts a new report row',
      fiu_country STRING COMMENT 'Which country''s financial intelligence unit (FIU) receives the filing — channels are jurisdiction-specific (RPT-004)',
      fiu_reference STRING COMMENT 'FIU-assigned reference, set on acknowledgement',
      reviewer STRING COMMENT 'Compliance officer (RPT-003)',
      approver STRING COMMENT 'Money laundering reporting officer (MLRO) for high-risk filings',
      created_at TIMESTAMP NOT NULL,
      updated_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_sar_reports PRIMARY KEY (sar_id) NOT ENFORCED
    )
    COMMENT 'Suspicious transaction/activity reports (STR/SAR, AMLR Art. 69) — sar_status is the O(1) current value; the monotonic timestamps (created_at = draft, review_started_at, filed_at, acknowledged_at / rejected_at) are the transition history of this most regulator-sensitive artifact. [STATE: mutable, single writer. Writer: reporting. Readers: investigations, agent_ledger]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reporting', 'sar_reports', [{'name': 'sar_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'case_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'disposition_id', 'type': 'STRING', 'not_null': True, 'comment': 'The exact case decision (four-eyes approved) that mandated this filing — dispositions are amendable, so the case alone does not identify it'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'sar_status', 'type': 'STRING', 'not_null': True, 'comment': 'rejected = the financial intelligence unit (FIU) refused the filing — re-filing starts a new report row; one of: draft, review, filed, acknowledged, rejected'}, {'name': 'suspicion_identified_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When suspicion was first identified — the AMLR Art. 69 prompt-filing clock and the RPT-006 metric numerator (filed_at minus this)'}, {'name': 'review_started_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When the draft moved to compliance review'}, {'name': 'filed_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When the report was filed with the FIU — TIMESTAMP so the AMLR Art. 69 prompt-filing SLA (filed_at minus suspicion_identified_at, RPT-006) keeps time-of-day granularity'}, {'name': 'acknowledged_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When the financial intelligence unit (FIU) acknowledged the filing'}, {'name': 'rejected_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When the FIU rejected the filing — re-filing starts a new report row'}, {'name': 'fiu_country', 'type': 'STRING', 'not_null': False, 'comment': "Which country's financial intelligence unit (FIU) receives the filing — channels are jurisdiction-specific (RPT-004)"}, {'name': 'fiu_reference', 'type': 'STRING', 'not_null': False, 'comment': 'FIU-assigned reference, set on acknowledgement'}, {'name': 'reviewer', 'type': 'STRING', 'not_null': False, 'comment': 'Compliance officer (RPT-003)'}, {'name': 'approver', 'type': 'STRING', 'not_null': False, 'comment': 'Money laundering reporting officer (MLRO) for high-risk filings'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'updated_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'reporting', 'sar_reports', {'chk_sar_reports_sar_status': "sar_status IN ('draft', 'review', 'filed', 'acknowledged', 'rejected')"})
else:
    print('skipped table: sar_reports')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reporting.regulatory_submissions`  (STATE · writer: reporting)
# MAGIC
# MAGIC All regulatory submissions (SAR filings, supervisory exports, beneficial-ownership register discrepancy reports).

# COMMAND ----------

if not selected_tables or 'regulatory_submissions' in selected_tables:
    # create regulatory_submissions
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reporting.regulatory_submissions (
      submission_id STRING NOT NULL COMMENT 'ULID',
      submission_type STRING NOT NULL COMMENT 'threshold_report = AMLR Art. 74 high-value goods / cash threshold reporting; beneficial_ownership_discrepancy per AMLR Art. 24; one of: sar_filing, supervisory_export, beneficial_ownership_discrepancy, threshold_report',
      regulator STRING NOT NULL COMMENT 'fiu = financial intelligence unit; amla = the EU Anti-Money Laundering Authority; one of: national_supervisor, fiu, amla, law_enforcement',
      sar_id STRING COMMENT 'Set for sar_filing submissions',
      customer_id STRING COMMENT 'The customer the submission concerns, where applicable',
      verification_id STRING COMMENT 'For beneficial_ownership_discrepancy: the verification event that found the discrepancy (AMLR Art. 24)',
      submitted_at TIMESTAMP COMMENT 'When the submission was sent to the FIU — TIMESTAMP (not DATE) because the AMLR Art. 69 prompt-filing SLA is intraday',
      content_reference STRING COMMENT 'Pointer to the submitted artifact (volume path / share), not the content itself',
      submission_status STRING NOT NULL COMMENT 'one of: pending, submitted, acknowledged',
      acknowledged_at TIMESTAMP COMMENT 'Monotonic lifecycle timestamps (created_at = pending, submitted_at, acknowledged_at) are the transition history',
      created_at TIMESTAMP NOT NULL,
      updated_at TIMESTAMP COMMENT 'When any field of this row was last changed (e.g. off-stage edit/correction); NULL = unchanged since created. The named stage timestamps (created_at=pending, submitted_at, acknowledged_at) remain the transition history',
      CONSTRAINT pk_regulatory_submissions PRIMARY KEY (submission_id) NOT ENFORCED
    )
    COMMENT 'All regulatory submissions (SAR filings, supervisory exports, beneficial-ownership register discrepancy reports). [STATE: mutable, single writer. Writer: reporting. Readers: reporting]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reporting', 'regulatory_submissions', [{'name': 'submission_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'submission_type', 'type': 'STRING', 'not_null': True, 'comment': 'threshold_report = AMLR Art. 74 high-value goods / cash threshold reporting; beneficial_ownership_discrepancy per AMLR Art. 24; one of: sar_filing, supervisory_export, beneficial_ownership_discrepancy, threshold_report'}, {'name': 'regulator', 'type': 'STRING', 'not_null': True, 'comment': 'fiu = financial intelligence unit; amla = the EU Anti-Money Laundering Authority; one of: national_supervisor, fiu, amla, law_enforcement'}, {'name': 'sar_id', 'type': 'STRING', 'not_null': False, 'comment': 'Set for sar_filing submissions'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': False, 'comment': 'The customer the submission concerns, where applicable'}, {'name': 'verification_id', 'type': 'STRING', 'not_null': False, 'comment': 'For beneficial_ownership_discrepancy: the verification event that found the discrepancy (AMLR Art. 24)'}, {'name': 'submitted_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When the submission was sent to the FIU — TIMESTAMP (not DATE) because the AMLR Art. 69 prompt-filing SLA is intraday'}, {'name': 'content_reference', 'type': 'STRING', 'not_null': False, 'comment': 'Pointer to the submitted artifact (volume path / share), not the content itself'}, {'name': 'submission_status', 'type': 'STRING', 'not_null': True, 'comment': 'one of: pending, submitted, acknowledged'}, {'name': 'acknowledged_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'Monotonic lifecycle timestamps (created_at = pending, submitted_at, acknowledged_at) are the transition history'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'updated_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When any field of this row was last changed (e.g. off-stage edit/correction); NULL = unchanged since created. The named stage timestamps (created_at=pending, submitted_at, acknowledged_at) remain the transition history'}])
    reconcile_constraints(spark, catalog, 'reporting', 'regulatory_submissions', {'chk_regulatory_submissions_submission_type': "submission_type IN ('sar_filing', 'supervisory_export', 'beneficial_ownership_discrepancy', 'threshold_report')", 'chk_regulatory_submissions_regulator': "regulator IN ('national_supervisor', 'fiu', 'amla', 'law_enforcement')", 'chk_regulatory_submissions_submission_status': "submission_status IN ('pending', 'submitted', 'acknowledged')"})
else:
    print('skipped table: regulatory_submissions')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reporting.insights_metrics`  (EVENT · writer: reporting)
# MAGIC
# MAGIC Immutable dimensional snapshots serving management, money-laundering-reporting-officer, and audit oversight dashboards; each publication is independently reproducible by snapshot_version. Dedup key (insight_metric_id).

# COMMAND ----------

if not selected_tables or 'insights_metrics' in selected_tables:
    # create insights_metrics
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reporting.insights_metrics (
      insight_metric_id STRING NOT NULL COMMENT 'Deterministic identifier within the published snapshot',
      snapshot_version STRING NOT NULL COMMENT 'Pinned publication version consumed by the dashboard',
      snapshot_at TIMESTAMP NOT NULL,
      organisation STRING NOT NULL,
      region STRING NOT NULL,
      line_of_business STRING NOT NULL,
      regulatory_scope STRING NOT NULL,
      time_window STRING NOT NULL,
      product_channel STRING NOT NULL,
      customer_risk_tier STRING NOT NULL,
      typology STRING NOT NULL,
      case_stage STRING NOT NULL,
      open_items BIGINT NOT NULL,
      new_items BIGINT NOT NULL,
      closed_items BIGINT NOT NULL,
      service_level_risk_items BIGINT NOT NULL,
      alerts BIGINT NOT NULL,
      escalated_cases BIGINT NOT NULL,
      suspicious_activity_reports_filed BIGINT NOT NULL,
      quality_assurance_pass_rate DECIMAL(5,2) NOT NULL,
      alerts_aged_over_30_days BIGINT NOT NULL,
      overdue_kyc_reviews BIGINT NOT NULL,
      CONSTRAINT pk_insights_metrics PRIMARY KEY (insight_metric_id) NOT ENFORCED
    )
    COMMENT 'Immutable dimensional snapshots serving management, money-laundering-reporting-officer, and audit oversight dashboards; each publication is independently reproducible by snapshot_version. Dedup key (insight_metric_id). [EVENT: append-only, never UPDATE. Writer: reporting. Readers: reporting]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reporting', 'insights_metrics', [{'name': 'insight_metric_id', 'type': 'STRING', 'not_null': True, 'comment': 'Deterministic identifier within the published snapshot'}, {'name': 'snapshot_version', 'type': 'STRING', 'not_null': True, 'comment': 'Pinned publication version consumed by the dashboard'}, {'name': 'snapshot_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'organisation', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'region', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'line_of_business', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'regulatory_scope', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'time_window', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'product_channel', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'customer_risk_tier', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'typology', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'case_stage', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'open_items', 'type': 'BIGINT', 'not_null': True, 'comment': ''}, {'name': 'new_items', 'type': 'BIGINT', 'not_null': True, 'comment': ''}, {'name': 'closed_items', 'type': 'BIGINT', 'not_null': True, 'comment': ''}, {'name': 'service_level_risk_items', 'type': 'BIGINT', 'not_null': True, 'comment': ''}, {'name': 'alerts', 'type': 'BIGINT', 'not_null': True, 'comment': ''}, {'name': 'escalated_cases', 'type': 'BIGINT', 'not_null': True, 'comment': ''}, {'name': 'suspicious_activity_reports_filed', 'type': 'BIGINT', 'not_null': True, 'comment': ''}, {'name': 'quality_assurance_pass_rate', 'type': 'DECIMAL(5,2)', 'not_null': True, 'comment': ''}, {'name': 'alerts_aged_over_30_days', 'type': 'BIGINT', 'not_null': True, 'comment': ''}, {'name': 'overdue_kyc_reviews', 'type': 'BIGINT', 'not_null': True, 'comment': ''}])
else:
    print('skipped table: insights_metrics')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reporting.insights_detail_metrics`  (EVENT · writer: reporting)
# MAGIC
# MAGIC Immutable ordered detail rows for management dashboard tables and control summaries, pinned to the same publication as the dimensional metric snapshot. Dedup key (insight_detail_metric_id).

# COMMAND ----------

if not selected_tables or 'insights_detail_metrics' in selected_tables:
    # create insights_detail_metrics
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reporting.insights_detail_metrics (
      insight_detail_metric_id STRING NOT NULL,
      snapshot_version STRING NOT NULL,
      snapshot_at TIMESTAMP NOT NULL,
      dashboard_page STRING NOT NULL COMMENT 'one of: operations, mlro, audit',
      dashboard_section STRING NOT NULL,
      display_order INT NOT NULL,
      metric_label STRING NOT NULL,
      metric_value STRING NOT NULL,
      comparison_value STRING,
      secondary_value STRING,
      status_value STRING,
      owner STRING,
      CONSTRAINT pk_insights_detail_metrics PRIMARY KEY (insight_detail_metric_id) NOT ENFORCED
    )
    COMMENT 'Immutable ordered detail rows for management dashboard tables and control summaries, pinned to the same publication as the dimensional metric snapshot. Dedup key (insight_detail_metric_id). [EVENT: append-only, never UPDATE. Writer: reporting. Readers: reporting]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reporting', 'insights_detail_metrics', [{'name': 'insight_detail_metric_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'snapshot_version', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'snapshot_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'dashboard_page', 'type': 'STRING', 'not_null': True, 'comment': 'one of: operations, mlro, audit'}, {'name': 'dashboard_section', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'display_order', 'type': 'INT', 'not_null': True, 'comment': ''}, {'name': 'metric_label', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'metric_value', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'comparison_value', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'secondary_value', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'status_value', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'owner', 'type': 'STRING', 'not_null': False, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'reporting', 'insights_detail_metrics', {'chk_insights_detail_metrics_dashboard_page': "dashboard_page IN ('operations', 'mlro', 'audit')"})
else:
    print('skipped table: insights_detail_metrics')
