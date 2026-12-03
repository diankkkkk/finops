# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # reference — DDL
# MAGIC GENERATED from `contracts/06_reference.yaml` — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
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
# MAGIC ## `reference.typologies`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC
# MAGIC Money-laundering / terrorist-financing typology definitions (smurfing, layering, round-tripping, trade-based laundering…). Effective-dated — detection rules and indicators are tuned over time, and an alert must be explainable against the definition in force when it fired. Suite ships defaults; the operating bank's compliance function calibrates them.

# COMMAND ----------

if not selected_tables or 'typologies' in selected_tables:
    # create typologies
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reference.typologies (
      typology_version_id STRING NOT NULL COMMENT 'ULID. Version row key',
      typology_id STRING NOT NULL COMMENT 'Stable business key for the typology across versions; alerts pin the exact version via alerts.typology_version_id',
      typology_name STRING NOT NULL,
      typology_description STRING,
      typology_category STRING NOT NULL COMMENT 'ml = money laundering; tf = terrorist financing; one of: ml, tf, sanctions, fraud',
      risk_indicators STRING COMMENT 'Observable behaviours suggesting this typology (e.g. many sub-threshold cash deposits)',
      detection_rules STRING COMMENT 'Detection hints for Module 3 — rule sketch or model features',
      effective_from TIMESTAMP NOT NULL,
      effective_to TIMESTAMP COMMENT 'NULL = current version',
      CONSTRAINT pk_typologies PRIMARY KEY (typology_version_id) NOT ENFORCED
    )
    COMMENT 'Money-laundering / terrorist-financing typology definitions (smurfing, layering, round-tripping, trade-based laundering…). Effective-dated — detection rules and indicators are tuned over time, and an alert must be explainable against the definition in force when it fired. Suite ships defaults; the operating bank''s compliance function calibrates them. [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: platform. Readers: monitoring, investigations]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reference', 'typologies', [{'name': 'typology_version_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID. Version row key'}, {'name': 'typology_id', 'type': 'STRING', 'not_null': True, 'comment': 'Stable business key for the typology across versions; alerts pin the exact version via alerts.typology_version_id'}, {'name': 'typology_name', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'typology_description', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'typology_category', 'type': 'STRING', 'not_null': True, 'comment': 'ml = money laundering; tf = terrorist financing; one of: ml, tf, sanctions, fraud'}, {'name': 'risk_indicators', 'type': 'STRING', 'not_null': False, 'comment': 'Observable behaviours suggesting this typology (e.g. many sub-threshold cash deposits)'}, {'name': 'detection_rules', 'type': 'STRING', 'not_null': False, 'comment': 'Detection hints for Module 3 — rule sketch or model features'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = current version'}])
    reconcile_constraints(spark, catalog, 'reference', 'typologies', {'chk_typologies_typology_category': "typology_category IN ('ml', 'tf', 'sanctions', 'fraud')"})
else:
    print('skipped table: typologies')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.risk_factor_versions`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC
# MAGIC Risk-factor configuration versions as first-class rows — a config set is published, takes effect, and is superseded AS A WHOLE. Every risk score pins the version it used (customer_risk_profiles.risk_factors_version FK). Suite ships default weights; the bank's compliance function calibrates and publishes new versions.

# COMMAND ----------

if not selected_tables or 'risk_factor_versions' in selected_tables:
    # create risk_factor_versions
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reference.risk_factor_versions (
      risk_factors_version STRING NOT NULL COMMENT 'e.g. 2026.07-v1',
      change_description STRING COMMENT 'What changed in this configuration set',
      published_by STRING COMMENT 'Opaque identity string',
      effective_from TIMESTAMP NOT NULL,
      effective_to TIMESTAMP COMMENT 'NULL = current version',
      CONSTRAINT pk_risk_factor_versions PRIMARY KEY (risk_factors_version) NOT ENFORCED
    )
    COMMENT 'Risk-factor configuration versions as first-class rows — a config set is published, takes effect, and is superseded AS A WHOLE. Every risk score pins the version it used (customer_risk_profiles.risk_factors_version FK). Suite ships default weights; the bank''s compliance function calibrates and publishes new versions. [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: platform. Readers: risk_engine]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reference', 'risk_factor_versions', [{'name': 'risk_factors_version', 'type': 'STRING', 'not_null': True, 'comment': 'e.g. 2026.07-v1'}, {'name': 'change_description', 'type': 'STRING', 'not_null': False, 'comment': 'What changed in this configuration set'}, {'name': 'published_by', 'type': 'STRING', 'not_null': False, 'comment': 'Opaque identity string'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = current version'}])
else:
    print('skipped table: risk_factor_versions')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.risk_factors`  (REFERENCE · writer: platform)
# MAGIC
# MAGIC Configurable risk-factor weights (AMLA RTS Annex I) — one row per factor PER VERSION PER SEGMENT; validity is inherited from the version header (a set is in force as a whole, individual factors cannot have divergent windows). Segment-aware per KYC-010 — a factor may weigh differently by lane (e.g. ownership opacity weighs more for corporate than retail). Dedup key (risk_factors_version, segment, factor_name).

# COMMAND ----------

if not selected_tables or 'risk_factors' in selected_tables:
    # create risk_factors
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reference.risk_factors (
      risk_factor_id STRING NOT NULL COMMENT 'ULID. Row key',
      risk_factors_version STRING NOT NULL COMMENT 'The configuration set this factor row belongs to',
      segment STRING NOT NULL COMMENT 'The onboarding lane these weights apply to (KYC-010 segment-aware scoring); the scorer selects the row set for the customer''s segment; one of: retail_sme, wealth, corporate',
      factor_category STRING NOT NULL COMMENT 'one of: customer, product, channel, geography',
      factor_name STRING NOT NULL COMMENT 'e.g. pep_status, cash_intensity, non_face_to_face, correspondent_banking',
      factor_weight DECIMAL(5,4) NOT NULL COMMENT 'Relative contribution of this factor within its category, for this segment',
      scoring_logic STRING COMMENT 'Human-readable spec of how the factor value is derived from customer data',
      CONSTRAINT pk_risk_factors PRIMARY KEY (risk_factor_id) NOT ENFORCED
    )
    COMMENT 'Configurable risk-factor weights (AMLA RTS Annex I) — one row per factor PER VERSION PER SEGMENT; validity is inherited from the version header (a set is in force as a whole, individual factors cannot have divergent windows). Segment-aware per KYC-010 — a factor may weigh differently by lane (e.g. ownership opacity weighs more for corporate than retail). Dedup key (risk_factors_version, segment, factor_name). [REFERENCE: static reference data. Writer: platform. Readers: risk_engine]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reference', 'risk_factors', [{'name': 'risk_factor_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID. Row key'}, {'name': 'risk_factors_version', 'type': 'STRING', 'not_null': True, 'comment': 'The configuration set this factor row belongs to'}, {'name': 'segment', 'type': 'STRING', 'not_null': True, 'comment': "The onboarding lane these weights apply to (KYC-010 segment-aware scoring); the scorer selects the row set for the customer's segment; one of: retail_sme, wealth, corporate"}, {'name': 'factor_category', 'type': 'STRING', 'not_null': True, 'comment': 'one of: customer, product, channel, geography'}, {'name': 'factor_name', 'type': 'STRING', 'not_null': True, 'comment': 'e.g. pep_status, cash_intensity, non_face_to_face, correspondent_banking'}, {'name': 'factor_weight', 'type': 'DECIMAL(5,4)', 'not_null': True, 'comment': 'Relative contribution of this factor within its category, for this segment'}, {'name': 'scoring_logic', 'type': 'STRING', 'not_null': False, 'comment': 'Human-readable spec of how the factor value is derived from customer data'}])
    reconcile_constraints(spark, catalog, 'reference', 'risk_factors', {'chk_risk_factors_segment': "segment IN ('retail_sme', 'wealth', 'corporate')", 'chk_risk_factors_factor_category': "factor_category IN ('customer', 'product', 'channel', 'geography')"})
else:
    print('skipped table: risk_factors')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.risk_category_weights`  (REFERENCE · writer: platform)
# MAGIC
# MAGIC Inter-category weights (AMLA RTS step 1) — how the four inherent-risk categories (customer, product, channel, geography) combine into the composite inherent score. One row per category PER VERSION PER SEGMENT; validity inherited from the risk_factor_versions header (the whole risk methodology — factor weights AND category weights — is published and pinned as one version, so a score reproduces exactly). Segment-aware per KYC-010 — each lane weights the categories differently (e.g. geography dominant for retail, customer for wealth, product for corporate). Keeping this in config, not code, means the compliance function owns the WHOLE scoring tree, not just the within-category weights. Dedup key (risk_factors_version, segment, factor_category).

# COMMAND ----------

if not selected_tables or 'risk_category_weights' in selected_tables:
    # create risk_category_weights
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reference.risk_category_weights (
      risk_category_weights_version STRING NOT NULL COMMENT 'ULID. Row key',
      risk_factors_version STRING NOT NULL COMMENT 'The methodology version this category weight belongs to — same header as the factor weights, so factor + category weights version together',
      segment STRING NOT NULL COMMENT 'The onboarding lane these category weights apply to (KYC-010 segment-aware scoring); one of: retail_sme, wealth, corporate',
      factor_category STRING NOT NULL COMMENT 'Which of the four AMLA RTS inherent categories; one of: customer, product, channel, geography',
      category_weight DECIMAL(5,4) NOT NULL COMMENT 'Relative contribution of this category to the composite inherent score, for this segment; the four are renormalized over the categories actually OBSERVED for a customer, so a missing category redistributes its weight rather than scoring as zero-risk',
      CONSTRAINT pk_risk_category_weights PRIMARY KEY (risk_category_weights_version) NOT ENFORCED
    )
    COMMENT 'Inter-category weights (AMLA RTS step 1) — how the four inherent-risk categories (customer, product, channel, geography) combine into the composite inherent score. One row per category PER VERSION PER SEGMENT; validity inherited from the risk_factor_versions header (the whole risk methodology — factor weights AND category weights — is published and pinned as one version, so a score reproduces exactly). Segment-aware per KYC-010 — each lane weights the categories differently (e.g. geography dominant for retail, customer for wealth, product for corporate). Keeping this in config, not code, means the compliance function owns the WHOLE scoring tree, not just the within-category weights. Dedup key (risk_factors_version, segment, factor_category). [REFERENCE: static reference data. Writer: platform. Readers: risk_engine]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reference', 'risk_category_weights', [{'name': 'risk_category_weights_version', 'type': 'STRING', 'not_null': True, 'comment': 'ULID. Row key'}, {'name': 'risk_factors_version', 'type': 'STRING', 'not_null': True, 'comment': 'The methodology version this category weight belongs to — same header as the factor weights, so factor + category weights version together'}, {'name': 'segment', 'type': 'STRING', 'not_null': True, 'comment': 'The onboarding lane these category weights apply to (KYC-010 segment-aware scoring); one of: retail_sme, wealth, corporate'}, {'name': 'factor_category', 'type': 'STRING', 'not_null': True, 'comment': 'Which of the four AMLA RTS inherent categories; one of: customer, product, channel, geography'}, {'name': 'category_weight', 'type': 'DECIMAL(5,4)', 'not_null': True, 'comment': 'Relative contribution of this category to the composite inherent score, for this segment; the four are renormalized over the categories actually OBSERVED for a customer, so a missing category redistributes its weight rather than scoring as zero-risk'}])
    reconcile_constraints(spark, catalog, 'reference', 'risk_category_weights', {'chk_risk_category_weights_segment': "segment IN ('retail_sme', 'wealth', 'corporate')", 'chk_risk_category_weights_factor_category': "factor_category IN ('customer', 'product', 'channel', 'geography')"})
else:
    print('skipped table: risk_category_weights')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.controls_quality`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC
# MAGIC AMLA RTS step-2 controls-quality composite (1.00-4.00, lower means more effective controls), calculated from the seven governed component rows for this version. Effective-dated so every past residual score is reconstructable against the controls assessment in force when it was made (rules 6+8). The Risk Engine verifies the stored composite against its components and pins this exact version. One current row (effective_to IS NULL); resolved for reads via v_controls_quality_current.

# COMMAND ----------

if not selected_tables or 'controls_quality' in selected_tables:
    # create controls_quality
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reference.controls_quality (
      controls_quality_version STRING NOT NULL COMMENT 'e.g. 2026.07-v1 — the version a residual score pins',
      controls_quality_score DECIMAL(3,2) NOT NULL COMMENT 'Weighted composite of the seven controls-quality components, 1.00-4.00 (lower = more effective controls)',
      change_description STRING COMMENT 'What changed in this controls-quality baseline',
      published_by STRING COMMENT 'Opaque identity string',
      effective_from TIMESTAMP NOT NULL,
      effective_to TIMESTAMP COMMENT 'NULL = current version',
      CONSTRAINT pk_controls_quality PRIMARY KEY (controls_quality_version) NOT ENFORCED
    )
    COMMENT 'AMLA RTS step-2 controls-quality composite (1.00-4.00, lower means more effective controls), calculated from the seven governed component rows for this version. Effective-dated so every past residual score is reconstructable against the controls assessment in force when it was made (rules 6+8). The Risk Engine verifies the stored composite against its components and pins this exact version. One current row (effective_to IS NULL); resolved for reads via v_controls_quality_current. [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: platform. Readers: risk_engine]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reference', 'controls_quality', [{'name': 'controls_quality_version', 'type': 'STRING', 'not_null': True, 'comment': 'e.g. 2026.07-v1 — the version a residual score pins'}, {'name': 'controls_quality_score', 'type': 'DECIMAL(3,2)', 'not_null': True, 'comment': 'Weighted composite of the seven controls-quality components, 1.00-4.00 (lower = more effective controls)'}, {'name': 'change_description', 'type': 'STRING', 'not_null': False, 'comment': 'What changed in this controls-quality baseline'}, {'name': 'published_by', 'type': 'STRING', 'not_null': False, 'comment': 'Opaque identity string'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = current version'}])
else:
    print('skipped table: controls_quality')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.controls_quality_components`  (REFERENCE · writer: platform)
# MAGIC
# MAGIC Governed AMLA RTS step-2 control-domain assessment underlying a controls-quality version. Exactly seven rows per version; weights sum to 1.0000 and the weighted scores reproduce controls_quality.controls_quality_score. Dedup key (controls_quality_version, control_domain).

# COMMAND ----------

if not selected_tables or 'controls_quality_components' in selected_tables:
    # create controls_quality_components
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reference.controls_quality_components (
      controls_quality_component_id STRING NOT NULL COMMENT 'ULID. Immutable component row key',
      controls_quality_version STRING NOT NULL COMMENT 'The effective-dated controls assessment this component belongs to',
      control_domain STRING NOT NULL COMMENT 'AMLA RTS step-2 control domain; one of: governance, cdd_policies, transaction_monitoring, suspicious_activity_reporting, record_keeping, staff_training, internal_audit',
      control_domain_score DECIMAL(3,2) NOT NULL COMMENT 'Assessed domain quality, 1.00-4.00 (lower = more effective controls)',
      control_domain_weight DECIMAL(5,4) NOT NULL COMMENT 'Domain weight in the controls-quality composite; seven rows sum to 1.0000',
      CONSTRAINT pk_controls_quality_components PRIMARY KEY (controls_quality_component_id) NOT ENFORCED
    )
    COMMENT 'Governed AMLA RTS step-2 control-domain assessment underlying a controls-quality version. Exactly seven rows per version; weights sum to 1.0000 and the weighted scores reproduce controls_quality.controls_quality_score. Dedup key (controls_quality_version, control_domain). [REFERENCE: static reference data. Writer: platform. Readers: risk_engine]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reference', 'controls_quality_components', [{'name': 'controls_quality_component_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID. Immutable component row key'}, {'name': 'controls_quality_version', 'type': 'STRING', 'not_null': True, 'comment': 'The effective-dated controls assessment this component belongs to'}, {'name': 'control_domain', 'type': 'STRING', 'not_null': True, 'comment': 'AMLA RTS step-2 control domain; one of: governance, cdd_policies, transaction_monitoring, suspicious_activity_reporting, record_keeping, staff_training, internal_audit'}, {'name': 'control_domain_score', 'type': 'DECIMAL(3,2)', 'not_null': True, 'comment': 'Assessed domain quality, 1.00-4.00 (lower = more effective controls)'}, {'name': 'control_domain_weight', 'type': 'DECIMAL(5,4)', 'not_null': True, 'comment': 'Domain weight in the controls-quality composite; seven rows sum to 1.0000'}])
    reconcile_constraints(spark, catalog, 'reference', 'controls_quality_components', {'chk_controls_quality_components_control_domain': "control_domain IN ('governance', 'cdd_policies', 'transaction_monitoring', 'suspicious_activity_reporting', 'record_keeping', 'staff_training', 'internal_audit')"})
else:
    print('skipped table: controls_quality_components')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.country_designations`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC
# MAGIC EU high-risk third-country (AMLR Art. 29) and FATF grey/black list membership per country. Universal published facts, identical for every bank and slow-moving (revised a few times a year) — so the accelerator ships them as defaults and the bank maintains them, same lifecycle as the other reference methodology (writer=platform, filled by the config setup step, NOT the synthetic seed). Distinct from country_risk, which is the bank's risk-TIER judgement built on these facts. Effective-dated — "was this country FATF-listed when we screened?" must stay answerable. EXHAUSTIVE by contract — one current row per ISO 3166 country (validation asserts completeness); a missing country would silently drop a screening input (fail-open), so lookups here must always hit.

# COMMAND ----------

if not selected_tables or 'country_designations' in selected_tables:
    # create country_designations
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reference.country_designations (
      country_designation_id STRING NOT NULL COMMENT 'ULID (country_code alone is not unique across versions)',
      country_code STRING NOT NULL COMMENT 'ISO 3166-1 alpha-2',
      sanctions_status STRING COMMENT 'comprehensive = country-wide embargo; partial = sectoral/targeted measures; one of: none, partial, comprehensive',
      eu_high_risk_listed BOOLEAN NOT NULL COMMENT 'On the EU high-risk third-country list (AMLR Art. 29) — membership mandates enhanced due diligence, so a listed country cannot be rated low in country_risk (eu_listed_not_low invariant, enforced cross-table at runtime)',
      on_fatf_grey_list BOOLEAN NOT NULL COMMENT 'On the FATF increased-monitoring (grey) list',
      on_fatf_black_list BOOLEAN NOT NULL COMMENT 'On the FATF call-for-action (black) list',
      designation_date DATE COMMENT 'When the Commission/FATF designated the country (vs effective_from = when this row took effect)',
      effective_from TIMESTAMP NOT NULL,
      effective_to TIMESTAMP COMMENT 'NULL = current',
      CONSTRAINT pk_country_designations PRIMARY KEY (country_designation_id) NOT ENFORCED
    )
    COMMENT 'EU high-risk third-country (AMLR Art. 29) and FATF grey/black list membership per country. Universal published facts, identical for every bank and slow-moving (revised a few times a year) — so the accelerator ships them as defaults and the bank maintains them, same lifecycle as the other reference methodology (writer=platform, filled by the config setup step, NOT the synthetic seed). Distinct from country_risk, which is the bank''s risk-TIER judgement built on these facts. Effective-dated — "was this country FATF-listed when we screened?" must stay answerable. EXHAUSTIVE by contract — one current row per ISO 3166 country (validation asserts completeness); a missing country would silently drop a screening input (fail-open), so lookups here must always hit. [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: platform. Readers: screening, risk_engine, kyc]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reference', 'country_designations', [{'name': 'country_designation_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID (country_code alone is not unique across versions)'}, {'name': 'country_code', 'type': 'STRING', 'not_null': True, 'comment': 'ISO 3166-1 alpha-2'}, {'name': 'sanctions_status', 'type': 'STRING', 'not_null': False, 'comment': 'comprehensive = country-wide embargo; partial = sectoral/targeted measures; one of: none, partial, comprehensive'}, {'name': 'eu_high_risk_listed', 'type': 'BOOLEAN', 'not_null': True, 'comment': 'On the EU high-risk third-country list (AMLR Art. 29) — membership mandates enhanced due diligence, so a listed country cannot be rated low in country_risk (eu_listed_not_low invariant, enforced cross-table at runtime)'}, {'name': 'on_fatf_grey_list', 'type': 'BOOLEAN', 'not_null': True, 'comment': 'On the FATF increased-monitoring (grey) list'}, {'name': 'on_fatf_black_list', 'type': 'BOOLEAN', 'not_null': True, 'comment': 'On the FATF call-for-action (black) list'}, {'name': 'designation_date', 'type': 'DATE', 'not_null': False, 'comment': 'When the Commission/FATF designated the country (vs effective_from = when this row took effect)'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = current'}])
    reconcile_constraints(spark, catalog, 'reference', 'country_designations', {'chk_country_designations_sanctions_status': "sanctions_status IS NULL OR sanctions_status IN ('none', 'partial', 'comprehensive')"})
else:
    print('skipped table: country_designations')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.country_risk`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC
# MAGIC Country risk TIER (AMLR Arts. 29-31 low/medium/high/prohibited) — the bank compliance function's own judgement, constrained by the published facts in country_designations. Suite ships defaults via the config setup step; the bank calibrates by publishing new versions. Effective-dated — "what was Iraq's tier when we scored?" must be answerable. The eu_listed_not_low invariant (an EU-listed country cannot be rated low) spans this table and country_designations, so it is enforced at runtime, not as a single-table CHECK.

# COMMAND ----------

if not selected_tables or 'country_risk' in selected_tables:
    # create country_risk
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reference.country_risk (
      country_risk_id STRING NOT NULL COMMENT 'ULID (country_code alone is not unique across versions)',
      country_code STRING NOT NULL COMMENT 'ISO 3166-1 alpha-2 — joins to country_designations for the published facts behind the tier',
      risk_level STRING NOT NULL COMMENT 'AMLR Arts. 29-31 tiers: high triggers EDD; prohibited = countermeasures up to relationship prohibition; one of: low, medium, high, prohibited',
      effective_from TIMESTAMP NOT NULL,
      effective_to TIMESTAMP COMMENT 'NULL = current',
      CONSTRAINT pk_country_risk PRIMARY KEY (country_risk_id) NOT ENFORCED
    )
    COMMENT 'Country risk TIER (AMLR Arts. 29-31 low/medium/high/prohibited) — the bank compliance function''s own judgement, constrained by the published facts in country_designations. Suite ships defaults via the config setup step; the bank calibrates by publishing new versions. Effective-dated — "what was Iraq''s tier when we scored?" must be answerable. The eu_listed_not_low invariant (an EU-listed country cannot be rated low) spans this table and country_designations, so it is enforced at runtime, not as a single-table CHECK. [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: platform. Readers: screening, risk_engine, kyc]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reference', 'country_risk', [{'name': 'country_risk_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID (country_code alone is not unique across versions)'}, {'name': 'country_code', 'type': 'STRING', 'not_null': True, 'comment': 'ISO 3166-1 alpha-2 — joins to country_designations for the published facts behind the tier'}, {'name': 'risk_level', 'type': 'STRING', 'not_null': True, 'comment': 'AMLR Arts. 29-31 tiers: high triggers EDD; prohibited = countermeasures up to relationship prohibition; one of: low, medium, high, prohibited'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = current'}])
    reconcile_constraints(spark, catalog, 'reference', 'country_risk', {'chk_country_risk_risk_level': "risk_level IN ('low', 'medium', 'high', 'prohibited')"})
else:
    print('skipped table: country_risk')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.financial_institutions`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC
# MAGIC Correspondent financial institutions and their shell-institution determination (AMLR Art. 39, SCR-008) — screening joins the payment agent BICs (payment_messages.debtor_agent_bic / creditor_agent_bic / intermediary_agent_bic) against this registry to block relationships with institutions lacking BOTH physical presence AND affiliation with a regulated group. The shell determination is a compliance judgement the bank calibrates (the physical-presence / independent-management / regulated-affiliate facts underlying it are not a single downloadable dataset), so it is platform-shipped and versioned, same lifecycle as country_risk. Effective-dated — "was this institution assessed a shell when we screened?" must stay answerable (rules 6+8).

# COMMAND ----------

if not selected_tables or 'financial_institutions' in selected_tables:
    # create financial_institutions
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reference.financial_institutions (
      financial_institution_id STRING NOT NULL COMMENT 'ULID (bic alone is not unique across versions)',
      bic STRING NOT NULL COMMENT 'SWIFT/BIC code — the join key to payment_messages.*_agent_bic',
      institution_name STRING NOT NULL COMMENT 'Legal name of the financial institution',
      country_code STRING COMMENT 'ISO 3166-1 alpha-2 of the institution''s stated domicile',
      has_physical_presence BOOLEAN COMMENT 'Meaningful mind-and-management physical presence in its domicile (Art. 39) — a shell lacks this',
      has_independent_management BOOLEAN COMMENT 'Subject to independent management, not merely administered by another entity (Art. 39)',
      is_regulated_affiliate BOOLEAN COMMENT 'Part of a regulated financial group subject to consolidated supervision — an affiliation that exempts it from the shell prohibition even without standalone presence',
      shell_determination STRING NOT NULL COMMENT 'The compliance determination: shell = no physical presence AND no regulated affiliation (Art. 39 prohibited); unknown = not yet assessed (screening fails closed to review, never clears); one of: not_shell, shell, unknown',
      determination_reason STRING COMMENT 'Why this determination was reached — the audit rationale',
      effective_from TIMESTAMP NOT NULL,
      effective_to TIMESTAMP COMMENT 'NULL = current',
      CONSTRAINT pk_financial_institutions PRIMARY KEY (financial_institution_id) NOT ENFORCED
    )
    COMMENT 'Correspondent financial institutions and their shell-institution determination (AMLR Art. 39, SCR-008) — screening joins the payment agent BICs (payment_messages.debtor_agent_bic / creditor_agent_bic / intermediary_agent_bic) against this registry to block relationships with institutions lacking BOTH physical presence AND affiliation with a regulated group. The shell determination is a compliance judgement the bank calibrates (the physical-presence / independent-management / regulated-affiliate facts underlying it are not a single downloadable dataset), so it is platform-shipped and versioned, same lifecycle as country_risk. Effective-dated — "was this institution assessed a shell when we screened?" must stay answerable (rules 6+8). [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: platform. Readers: screening]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reference', 'financial_institutions', [{'name': 'financial_institution_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID (bic alone is not unique across versions)'}, {'name': 'bic', 'type': 'STRING', 'not_null': True, 'comment': 'SWIFT/BIC code — the join key to payment_messages.*_agent_bic'}, {'name': 'institution_name', 'type': 'STRING', 'not_null': True, 'comment': 'Legal name of the financial institution'}, {'name': 'country_code', 'type': 'STRING', 'not_null': False, 'comment': "ISO 3166-1 alpha-2 of the institution's stated domicile"}, {'name': 'has_physical_presence', 'type': 'BOOLEAN', 'not_null': False, 'comment': 'Meaningful mind-and-management physical presence in its domicile (Art. 39) — a shell lacks this'}, {'name': 'has_independent_management', 'type': 'BOOLEAN', 'not_null': False, 'comment': 'Subject to independent management, not merely administered by another entity (Art. 39)'}, {'name': 'is_regulated_affiliate', 'type': 'BOOLEAN', 'not_null': False, 'comment': 'Part of a regulated financial group subject to consolidated supervision — an affiliation that exempts it from the shell prohibition even without standalone presence'}, {'name': 'shell_determination', 'type': 'STRING', 'not_null': True, 'comment': 'The compliance determination: shell = no physical presence AND no regulated affiliation (Art. 39 prohibited); unknown = not yet assessed (screening fails closed to review, never clears); one of: not_shell, shell, unknown'}, {'name': 'determination_reason', 'type': 'STRING', 'not_null': False, 'comment': 'Why this determination was reached — the audit rationale'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = current'}])
    reconcile_constraints(spark, catalog, 'reference', 'financial_institutions', {'chk_financial_institutions_shell_determination': "shell_determination IN ('not_shell', 'shell', 'unknown')"})
else:
    print('skipped table: financial_institutions')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.policies`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC
# MAGIC Compliance-checker policy versions, mirrored from the MLflow Prompt Registry. Business key (policy_type, policy_version); compliance_checks pins the exact policy_id row it enforced.

# COMMAND ----------

if not selected_tables or 'policies' in selected_tables:
    # create policies
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.reference.policies (
      policy_id STRING NOT NULL COMMENT 'ULID. Version row key',
      policy_type STRING NOT NULL COMMENT 'one of: compliance_checker, screening_thresholds, approval_rules',
      policy_version STRING NOT NULL,
      policy_text STRING,
      published_by STRING COMMENT 'Opaque identity string',
      effective_from TIMESTAMP NOT NULL,
      effective_to TIMESTAMP COMMENT 'NULL = current version',
      CONSTRAINT pk_policies PRIMARY KEY (policy_id) NOT ENFORCED
    )
    COMMENT 'Compliance-checker policy versions, mirrored from the MLflow Prompt Registry. Business key (policy_type, policy_version); compliance_checks pins the exact policy_id row it enforced. [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: platform. Readers: investigations, reporting, agent_ledger]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'reference', 'policies', [{'name': 'policy_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID. Version row key'}, {'name': 'policy_type', 'type': 'STRING', 'not_null': True, 'comment': 'one of: compliance_checker, screening_thresholds, approval_rules'}, {'name': 'policy_version', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'policy_text', 'type': 'STRING', 'not_null': False, 'comment': ''}, {'name': 'published_by', 'type': 'STRING', 'not_null': False, 'comment': 'Opaque identity string'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = current version'}])
    reconcile_constraints(spark, catalog, 'reference', 'policies', {'chk_policies_policy_type': "policy_type IN ('compliance_checker', 'screening_thresholds', 'approval_rules')"})
else:
    print('skipped table: policies')
