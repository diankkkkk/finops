# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # audit — DDL
# MAGIC GENERATED from `contracts/05_audit.yaml` — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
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
# MAGIC ## `audit.compliance_checks`  (EVENT · writer: kyc)
# MAGIC
# MAGIC Compliance-checker guardrail results — before account creation, case approval, SAR filing. Written by the module running the gate (KYC today; a second module generalises the writer then). Dedup key (check_id).

# COMMAND ----------

if not selected_tables or 'compliance_checks' in selected_tables:
    # create compliance_checks
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.audit.compliance_checks (
      check_id STRING NOT NULL COMMENT 'ULID',
      case_id STRING,
      customer_id STRING,
      policy_id STRING COMMENT 'The exact policy version row enforced. NULL while reference.policies holds a SUMMARY of the compliance policy rather than the text the gate judges against (GOV-007) — pinning a version that names the wrong string is worse than pinning none, because an auditor would then reconstruct the case against a policy it was never judged under. Becomes NOT NULL once the registry mirrors the enforced text',
      check_type STRING NOT NULL COMMENT 'one of: account_creation, case_approval, sar_filing, output_gate',
      check_result STRING NOT NULL COMMENT 'one of: pass, block',
      block_reason STRING,
      checked_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_compliance_checks PRIMARY KEY (check_id) NOT ENFORCED
    )
    COMMENT 'Compliance-checker guardrail results — before account creation, case approval, SAR filing. Written by the module running the gate (KYC today; a second module generalises the writer then). Dedup key (check_id). [EVENT: append-only, never UPDATE. Writer: kyc. Readers: reporting, investigations, agent_ledger]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'audit', 'compliance_checks', [{'name': 'check_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'case_id', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'customer_id', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'policy_id', 'type': 'STRING', 'not_null': False, 'comment': 'The exact policy version row enforced. NULL while reference.policies holds a SUMMARY of the compliance policy rather than the text the gate judges against (GOV-007) — pinning a version that names the wrong string is worse than pinning none, because an auditor would then reconstruct the case against a policy it was never judged under. Becomes NOT NULL once the registry mirrors the enforced text'}, {'name': 'check_type', 'type': 'STRING', 'not_null': True, 'comment': 'one of: account_creation, case_approval, sar_filing, output_gate'}, {'name': 'check_result', 'type': 'STRING', 'not_null': True, 'comment': 'one of: pass, block'}, {'name': 'block_reason', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'checked_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'audit', 'compliance_checks', {'chk_compliance_checks_check_type': "check_type IN ('account_creation', 'case_approval', 'sar_filing', 'output_gate')", 'chk_compliance_checks_check_result': "check_result IN ('pass', 'block')"})
else:
    print('skipped table: compliance_checks')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `audit.override_records`  (EVENT · writer: kyc)
# MAGIC
# MAGIC Human overrides with full attribution. The human disposition of a machine result — a separate append-only event from the compliance_checks row it overrides, linked by check_id. Dedup key (check_id, event_ts). Every override is anchored — at least one of case_id, check_id, customer_id is set (enforced by CHECK).

# COMMAND ----------

if not selected_tables or 'override_records' in selected_tables:
    # create override_records
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.audit.override_records (
      override_id STRING NOT NULL COMMENT 'ULID',
      customer_id STRING COMMENT 'The customer the overridden decision concerns',
      case_id STRING,
      check_id STRING COMMENT 'Set when overriding a guardrail block',
      original_decision STRING NOT NULL COMMENT 'The agent/system recommendation being overridden',
      overridden_to STRING NOT NULL COMMENT 'The human''s replacement decision',
      overridden_by STRING NOT NULL COMMENT 'Opaque identity string',
      override_justification STRING NOT NULL COMMENT 'PII',
      event_ts TIMESTAMP NOT NULL,
      CONSTRAINT pk_override_records PRIMARY KEY (override_id) NOT ENFORCED
    )
    COMMENT 'Human overrides with full attribution. The human disposition of a machine result — a separate append-only event from the compliance_checks row it overrides, linked by check_id. Dedup key (check_id, event_ts). Every override is anchored — at least one of case_id, check_id, customer_id is set (enforced by CHECK). [EVENT: append-only, never UPDATE. Writer: kyc. Readers: reporting, investigations, agent_ledger]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'audit', 'override_records', [{'name': 'override_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': False, 'comment': 'The customer the overridden decision concerns'}, {'name': 'case_id', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'check_id', 'type': 'STRING', 'not_null': False, 'comment': 'Set when overriding a guardrail block'}, {'name': 'original_decision', 'type': 'STRING', 'not_null': True, 'comment': 'The agent/system recommendation being overridden'}, {'name': 'overridden_to', 'type': 'STRING', 'not_null': True, 'comment': "The human's replacement decision"}, {'name': 'overridden_by', 'type': 'STRING', 'not_null': True, 'comment': 'Opaque identity string'}, {'name': 'override_justification', 'type': 'STRING', 'not_null': True, 'comment': 'PII'}, {'name': 'event_ts', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'audit', 'override_records', {'chk_override_records_anchored': 'case_id IS NOT NULL OR check_id IS NOT NULL OR customer_id IS NOT NULL'})
else:
    print('skipped table: override_records')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `audit.bwra_narrative_drafts`  (EVENT · writer: risk_engine)
# MAGIC
# MAGIC Agent-drafted BWRA narrative traces — the MACHINE draft an LLM (ai_query) assembles from one governance.bwra_assessments snapshot, BEFORE any human ratifies it. Append-only: every draft run is a new row (what the agent produced is the model-governance record, kept distinct from what the MLRO ultimately published in governance.bwra_publications). This is NOT a publication and never goes effective — it is the raw agent output the human reviews. The agent grounds only what the snapshot supports; the sections it CANNOT ground from book data (Union/National RA incorporation, inventory-level product/channel risk, AMLR Art. 10(1) TFS/PF) are surfaced in flagged_gaps, never fabricated (fail-loud honesty). Dedup key (draft_id).

# COMMAND ----------

if not selected_tables or 'bwra_narrative_drafts' in selected_tables:
    # create bwra_narrative_drafts
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.audit.bwra_narrative_drafts (
      draft_id STRING NOT NULL COMMENT 'ULID',
      bwra_assessment_id STRING NOT NULL COMMENT 'The computed snapshot this draft narrates',
      scope STRING NOT NULL COMMENT 'Denormalized from the assessment, so a reviewer sees what was assessed without a join; one of: entity, group',
      scope_entity_id STRING NOT NULL,
      narrative STRING COMMENT 'The agent-assembled draft narrative — the groundable exposure story from the snapshot. The MLRO edits/extends this into bwra_publications.narrative; it is NOT authoritative until published',
      flagged_gaps VARIANT COMMENT 'The sections the agent could NOT ground from book data (e.g. union_national_ra, inventory_product_channel, tfs_pf) — an explicit list the MLRO must complete at ratify, never fabricated by the model',
      model_endpoint STRING NOT NULL COMMENT 'The ai_query serving endpoint that produced the draft — the drafting model is reconstructable',
      drafted_by STRING COMMENT 'The job/service principal that ran the draft — NOT a human sign-off (that is bwra_publications.published_by)',
      drafted_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_bwra_narrative_drafts PRIMARY KEY (draft_id) NOT ENFORCED
    )
    COMMENT 'Agent-drafted BWRA narrative traces — the MACHINE draft an LLM (ai_query) assembles from one governance.bwra_assessments snapshot, BEFORE any human ratifies it. Append-only: every draft run is a new row (what the agent produced is the model-governance record, kept distinct from what the MLRO ultimately published in governance.bwra_publications). This is NOT a publication and never goes effective — it is the raw agent output the human reviews. The agent grounds only what the snapshot supports; the sections it CANNOT ground from book data (Union/National RA incorporation, inventory-level product/channel risk, AMLR Art. 10(1) TFS/PF) are surfaced in flagged_gaps, never fabricated (fail-loud honesty). Dedup key (draft_id). [EVENT: append-only, never UPDATE. Writer: risk_engine. Readers: reporting, monitoring]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'audit', 'bwra_narrative_drafts', [{'name': 'draft_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'bwra_assessment_id', 'type': 'STRING', 'not_null': True, 'comment': 'The computed snapshot this draft narrates'}, {'name': 'scope', 'type': 'STRING', 'not_null': True, 'comment': 'Denormalized from the assessment, so a reviewer sees what was assessed without a join; one of: entity, group'}, {'name': 'scope_entity_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'narrative', 'type': 'STRING', 'not_null': False, 'comment': 'The agent-assembled draft narrative — the groundable exposure story from the snapshot. The MLRO edits/extends this into bwra_publications.narrative; it is NOT authoritative until published'}, {'name': 'flagged_gaps', 'type': 'VARIANT', 'not_null': False, 'comment': 'The sections the agent could NOT ground from book data (e.g. union_national_ra, inventory_product_channel, tfs_pf) — an explicit list the MLRO must complete at ratify, never fabricated by the model'}, {'name': 'model_endpoint', 'type': 'STRING', 'not_null': True, 'comment': 'The ai_query serving endpoint that produced the draft — the drafting model is reconstructable'}, {'name': 'drafted_by', 'type': 'STRING', 'not_null': False, 'comment': 'The job/service principal that ran the draft — NOT a human sign-off (that is bwra_publications.published_by)'}, {'name': 'drafted_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'audit', 'bwra_narrative_drafts', {'chk_bwra_narrative_drafts_scope': "scope IN ('entity', 'group')"})
else:
    print('skipped table: bwra_narrative_drafts')
