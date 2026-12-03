# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # governance — DDL
# MAGIC GENERATED from `contracts/09_governance.yaml` — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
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
# MAGIC ## `governance.bwra_assessments`  (EVENT · writer: risk_engine)
# MAGIC
# MAGIC Computed firm-wide exposure snapshot (AMLR Art. 10) — an immutable, as-computed rollup of the customer book's champion risk scores by tier/geography/product/channel. Append-only: a re-compute is a NEW row, never an edit (the figure a supervisor was shown must stay reconstructable). This is the MACHINE half of the rule-7 split; the authored publication that ratifies it is bwra_publications. Dedup key (scope, scope_entity_id, computed_at).

# COMMAND ----------

if not selected_tables or 'bwra_assessments' in selected_tables:
    # create bwra_assessments
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.governance.bwra_assessments (
      bwra_assessment_id STRING NOT NULL COMMENT 'ULID',
      scope STRING NOT NULL COMMENT 'entity = one legal entity''s book; group = a consolidated multi-entity group. v1 computes entity; the group rollup bridge lands at P1; one of: entity, group',
      scope_entity_id STRING NOT NULL COMMENT 'Opaque identity of the assessed entity/group (same no-users-table pattern as cdd_records.reviewer); a fixed sentinel e.g. ''GROUP'' for group scope',
      overall_inherent_risk_score DECIMAL(3,2) NOT NULL COMMENT 'Firm-wide inherent risk, 1.00-4.00 (per-customer scale). AMLA RTS step 1 aggregated over the book',
      overall_controls_quality DECIMAL(3,2) NOT NULL COMMENT 'Firm-wide controls quality, 1.00-4.00. AMLA RTS step 2; the §5 seven-category composite under the pinned controls_quality_version once produced, else the book-weighted per-customer controls baseline',
      overall_residual DECIMAL(3,2) NOT NULL COMMENT 'Firm-wide residual, 1.00-4.00. v1 borrows the per-customer RTS step-3 formula (residual = inherent if controls >= inherent, else (inherent+controls)/2) applied to the aggregate — a defensible v1 methodology assumption, not RTS-prescribed for a firm aggregate',
      overall_classification STRING NOT NULL COMMENT 'v1 borrows the PRD §13.4 per-customer four tiers (<1.75 / 1.75-2.49 / 2.50-3.24 / >=3.25) applied to overall_residual — a v1 assumption, not settled BWRA law; one of: low, medium, substantial, high',
      classification_distribution VARIANT NOT NULL COMMENT 'Counts + percent per residual tier across the assessed book — the tier distribution; the export-of-record grain §3 serializes for the supervisor',
      customers_assessed BIGINT NOT NULL COMMENT 'Champion-scored customers folded into this assessment',
      current_customers_without_score BIGINT NOT NULL COMMENT 'Current customers with no champion score — the coverage tail, surfaced not hidden',
      score_completeness DECIMAL(4,3) COMMENT 'Fraction (0-1) of the assessed book that carried a champion score (customers_assessed / (assessed+unscored))',
      channel_decomposable BOOLEAN NOT NULL COMMENT 'false when the aggregated population predates customer_risk_profiles.channel_scored — then exposure_by_channel is an explicit marker, never a fabricated distribution. Flips true once the §2-a scorer backfills channel_scored going forward',
      methodology_homogeneous BOOLEAN NOT NULL COMMENT 'false when the aggregated champion rows span more than one risk_factors_version or risk_category_weights_version at input_as_of — fail-loud honesty on the reproducibility of a heterogeneous aggregate (the single recipe pins below are the compute-time reference, NOT a claim the whole book used one version)',
      exposure_by_customer VARIANT COMMENT 'Exposure rolled up by customer segment + PEP — a FAITHFUL book proxy for the AMLR Art. 10(2) customer category',
      exposure_by_geography VARIANT COMMENT 'Exposure rolled up by residence/creation country tier — a FAITHFUL book proxy for the AMLR Art. 10(2) geography category (the firm''s footprint is where its customers are)',
      exposure_by_product VARIANT COMMENT 'Customer-book-derived product exposure — NOT the firm''s product/service INVENTORY risk (a product no customer holds contributes zero). The inventory-level AMLR Art. 10(2) assessment is the authored bwra_publications.narrative''s job',
      exposure_by_channel VARIANT COMMENT 'Customer-book-derived channel exposure — NOT the firm''s delivery-channel INVENTORY risk (see exposure_by_product). Only populated where channel_decomposable is true; an explicit marker otherwise',
      exposure_by_sanctions_and_proliferation_financing VARIANT COMMENT 'Optional AMLR Art. 10(1) TFS-non-implementation/evasion + proliferation-financing exposure, where book-derivable. Populated where a signal exists, absent otherwise — never fabricated. The authored narrative carries the full AMLR Art. 10(1) assessment',
      input_as_of TIMESTAMP NOT NULL COMMENT 'Max scored_at boundary of the champion rows aggregated (rule 6). Documents the POPULATION, not the figure — the immutable figure is this row''s stored snapshot; a later as-of query against append-only customer_risk_profiles (latest champion per customer where scored_at <= input_as_of) reconstructs it',
      risk_factors_version STRING COMMENT 'Compute-time reference risk-factor version (rule 6) — NOT a claim the aggregated population is homogeneous; methodology_homogeneous flags a mixed aggregate, and the per-row pins on customer_risk_profiles carry the true version mix',
      risk_category_weights_version STRING COMMENT 'Compute-time reference inter-category weight version (rule 6) — same non-homogeneity caveat as risk_factors_version',
      controls_quality_version STRING COMMENT 'A genuinely single, authoritative firm-level pin (rule 6) — controls quality is a firm-wide property set at compute time, one version for the whole aggregate; the §5 seven categories are children of this version',
      trigger_type STRING NOT NULL COMMENT 'What prompted this compute — AMLR Art. 10 expects regular review + update on material book change; one of: scheduled_annual, scheduled_quarterly, material_change, manual',
      computed_by STRING COMMENT 'The job/service principal that computed it — NOT a human sign-off (that is bwra_publications.published_by)',
      rescore_reason STRING COMMENT 'Human-readable reason for this (re)compute',
      computed_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_bwra_assessments PRIMARY KEY (bwra_assessment_id) NOT ENFORCED
    )
    COMMENT 'Computed firm-wide exposure snapshot (AMLR Art. 10) — an immutable, as-computed rollup of the customer book''s champion risk scores by tier/geography/product/channel. Append-only: a re-compute is a NEW row, never an edit (the figure a supervisor was shown must stay reconstructable). This is the MACHINE half of the rule-7 split; the authored publication that ratifies it is bwra_publications. Dedup key (scope, scope_entity_id, computed_at). [EVENT: append-only, never UPDATE. Writer: risk_engine. Readers: reporting, monitoring]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'governance', 'bwra_assessments', [{'name': 'bwra_assessment_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'scope', 'type': 'STRING', 'not_null': True, 'comment': "entity = one legal entity's book; group = a consolidated multi-entity group. v1 computes entity; the group rollup bridge lands at P1; one of: entity, group"}, {'name': 'scope_entity_id', 'type': 'STRING', 'not_null': True, 'comment': "Opaque identity of the assessed entity/group (same no-users-table pattern as cdd_records.reviewer); a fixed sentinel e.g. 'GROUP' for group scope"}, {'name': 'overall_inherent_risk_score', 'type': 'DECIMAL(3,2)', 'not_null': True, 'comment': 'Firm-wide inherent risk, 1.00-4.00 (per-customer scale). AMLA RTS step 1 aggregated over the book'}, {'name': 'overall_controls_quality', 'type': 'DECIMAL(3,2)', 'not_null': True, 'comment': 'Firm-wide controls quality, 1.00-4.00. AMLA RTS step 2; the §5 seven-category composite under the pinned controls_quality_version once produced, else the book-weighted per-customer controls baseline'}, {'name': 'overall_residual', 'type': 'DECIMAL(3,2)', 'not_null': True, 'comment': 'Firm-wide residual, 1.00-4.00. v1 borrows the per-customer RTS step-3 formula (residual = inherent if controls >= inherent, else (inherent+controls)/2) applied to the aggregate — a defensible v1 methodology assumption, not RTS-prescribed for a firm aggregate'}, {'name': 'overall_classification', 'type': 'STRING', 'not_null': True, 'comment': 'v1 borrows the PRD §13.4 per-customer four tiers (<1.75 / 1.75-2.49 / 2.50-3.24 / >=3.25) applied to overall_residual — a v1 assumption, not settled BWRA law; one of: low, medium, substantial, high'}, {'name': 'classification_distribution', 'type': 'VARIANT', 'not_null': True, 'comment': 'Counts + percent per residual tier across the assessed book — the tier distribution; the export-of-record grain §3 serializes for the supervisor'}, {'name': 'customers_assessed', 'type': 'BIGINT', 'not_null': True, 'comment': 'Champion-scored customers folded into this assessment'}, {'name': 'current_customers_without_score', 'type': 'BIGINT', 'not_null': True, 'comment': 'Current customers with no champion score — the coverage tail, surfaced not hidden'}, {'name': 'score_completeness', 'type': 'DECIMAL(4,3)', 'not_null': False, 'comment': 'Fraction (0-1) of the assessed book that carried a champion score (customers_assessed / (assessed+unscored))'}, {'name': 'channel_decomposable', 'type': 'BOOLEAN', 'not_null': True, 'comment': 'false when the aggregated population predates customer_risk_profiles.channel_scored — then exposure_by_channel is an explicit marker, never a fabricated distribution. Flips true once the §2-a scorer backfills channel_scored going forward'}, {'name': 'methodology_homogeneous', 'type': 'BOOLEAN', 'not_null': True, 'comment': 'false when the aggregated champion rows span more than one risk_factors_version or risk_category_weights_version at input_as_of — fail-loud honesty on the reproducibility of a heterogeneous aggregate (the single recipe pins below are the compute-time reference, NOT a claim the whole book used one version)'}, {'name': 'exposure_by_customer', 'type': 'VARIANT', 'not_null': False, 'comment': 'Exposure rolled up by customer segment + PEP — a FAITHFUL book proxy for the AMLR Art. 10(2) customer category'}, {'name': 'exposure_by_geography', 'type': 'VARIANT', 'not_null': False, 'comment': "Exposure rolled up by residence/creation country tier — a FAITHFUL book proxy for the AMLR Art. 10(2) geography category (the firm's footprint is where its customers are)"}, {'name': 'exposure_by_product', 'type': 'VARIANT', 'not_null': False, 'comment': "Customer-book-derived product exposure — NOT the firm's product/service INVENTORY risk (a product no customer holds contributes zero). The inventory-level AMLR Art. 10(2) assessment is the authored bwra_publications.narrative's job"}, {'name': 'exposure_by_channel', 'type': 'VARIANT', 'not_null': False, 'comment': "Customer-book-derived channel exposure — NOT the firm's delivery-channel INVENTORY risk (see exposure_by_product). Only populated where channel_decomposable is true; an explicit marker otherwise"}, {'name': 'exposure_by_sanctions_and_proliferation_financing', 'type': 'VARIANT', 'not_null': False, 'comment': 'Optional AMLR Art. 10(1) TFS-non-implementation/evasion + proliferation-financing exposure, where book-derivable. Populated where a signal exists, absent otherwise — never fabricated. The authored narrative carries the full AMLR Art. 10(1) assessment'}, {'name': 'input_as_of', 'type': 'TIMESTAMP', 'not_null': True, 'comment': "Max scored_at boundary of the champion rows aggregated (rule 6). Documents the POPULATION, not the figure — the immutable figure is this row's stored snapshot; a later as-of query against append-only customer_risk_profiles (latest champion per customer where scored_at <= input_as_of) reconstructs it"}, {'name': 'risk_factors_version', 'type': 'STRING', 'not_null': False, 'comment': 'Compute-time reference risk-factor version (rule 6) — NOT a claim the aggregated population is homogeneous; methodology_homogeneous flags a mixed aggregate, and the per-row pins on customer_risk_profiles carry the true version mix'}, {'name': 'risk_category_weights_version', 'type': 'STRING', 'not_null': False, 'comment': 'Compute-time reference inter-category weight version (rule 6) — same non-homogeneity caveat as risk_factors_version'}, {'name': 'controls_quality_version', 'type': 'STRING', 'not_null': False, 'comment': 'A genuinely single, authoritative firm-level pin (rule 6) — controls quality is a firm-wide property set at compute time, one version for the whole aggregate; the §5 seven categories are children of this version'}, {'name': 'trigger_type', 'type': 'STRING', 'not_null': True, 'comment': 'What prompted this compute — AMLR Art. 10 expects regular review + update on material book change; one of: scheduled_annual, scheduled_quarterly, material_change, manual'}, {'name': 'computed_by', 'type': 'STRING', 'not_null': False, 'comment': 'The job/service principal that computed it — NOT a human sign-off (that is bwra_publications.published_by)'}, {'name': 'rescore_reason', 'type': 'STRING', 'not_null': False, 'comment': 'Human-readable reason for this (re)compute'}, {'name': 'computed_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'governance', 'bwra_assessments', {'chk_bwra_assessments_scope': "scope IN ('entity', 'group')", 'chk_bwra_assessments_overall_classification': "overall_classification IN ('low', 'medium', 'substantial', 'high')", 'chk_bwra_assessments_trigger_type': "trigger_type IN ('scheduled_annual', 'scheduled_quarterly', 'material_change', 'manual')"})
else:
    print('skipped table: bwra_assessments')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `governance.bwra_publications`  (REFERENCE_EFFECTIVE · writer: risk_engine)
# MAGIC
# MAGIC The authored, effective-dated firm-wide risk assessment of record (AMLR Art. 10 / AMLD6 Arts. 7-8) — the HUMAN half of the rule-7 split. Ratifies exactly one bwra_assessments snapshot and adds the MLRO's narrative, the inventory-level + TFS/PF assessment the computed rollup cannot capture, and the Union/National RA inputs. reference_effective: approved-only inserts, superseded as a whole (never a persisted draft — an unapproved row can never go effective, so the gate is structural). Resolved for reads via v_bwra_current.

# COMMAND ----------

if not selected_tables or 'bwra_publications' in selected_tables:
    # create bwra_publications
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.governance.bwra_publications (
      bwra_version STRING NOT NULL COMMENT 'e.g. 2026-annual-v1',
      bwra_assessment_id STRING NOT NULL COMMENT 'Pins the exact computed snapshot this publication ratifies (rule 6; the rule-7-compliant human->machine link)',
      scope STRING NOT NULL COMMENT 'Denormalized from the pinned assessment so the effective window + ''one current per scope'' invariant are self-contained here (the supersede MUST partition by scope/scope_entity_id, or an entity publication corrupts the concurrent group publication''s current row); one of: entity, group',
      scope_entity_id STRING NOT NULL COMMENT 'Denormalized from the pinned assessment (see scope)',
      assessment_date DATE NOT NULL COMMENT 'Date the firm-wide assessment reflects',
      next_review_date DATE NOT NULL COMMENT 'AMLR Art. 10 ''regularly reviewed and updated'' — a supervisor sees whether the assessment is current or OVERDUE (an overdue review is itself a breach); same overdue-marker pattern as cdd_records.next_review_date',
      narrative STRING COMMENT 'The authored methodology narrative. MUST record: (a) per-finding incorporation of the Union/National RA(s); (b) the inventory-level product/service + delivery-channel assessment the computed rollup cannot capture; (c) the AMLR Art. 10(1) TFS-non-implementation/evasion + PF assessment. verify.py cannot check narrative content; the obligation lives here',
      union_ra_reference STRING COMMENT 'The EU-wide (Union) risk assessment taken into account (AMLD6 Art. 7) — advisory rule-6 pin; no RA table modelled in v1',
      union_ra_version STRING COMMENT 'Version of the Union RA taken into account',
      national_ra_reference STRING COMMENT 'The national risk assessment(s) taken into account (AMLD6 Art. 8). A single string in v1; the committed P1 fast-follow is a many-RAs-per-BWRA bridge (bwra_national_ra) — a multi-Member-State group takes multiple national RAs into account',
      national_ra_version STRING COMMENT 'Version of the national RA taken into account',
      methodology_reference STRING COMMENT 'Pointer to the BWRA methodology document in force',
      published_by STRING NOT NULL COMMENT 'The MLRO sign-off — the human-disposition column mandating the rule-7 split (in HUMAN_DISPOSITION_COLUMNS). Opaque identity string',
      effective_from TIMESTAMP NOT NULL,
      effective_to TIMESTAMP COMMENT 'NULL = current; set when superseded by a later publication for the same scope/scope_entity_id',
      CONSTRAINT pk_bwra_publications PRIMARY KEY (bwra_version) NOT ENFORCED
    )
    COMMENT 'The authored, effective-dated firm-wide risk assessment of record (AMLR Art. 10 / AMLD6 Arts. 7-8) — the HUMAN half of the rule-7 split. Ratifies exactly one bwra_assessments snapshot and adds the MLRO''s narrative, the inventory-level + TFS/PF assessment the computed rollup cannot capture, and the Union/National RA inputs. reference_effective: approved-only inserts, superseded as a whole (never a persisted draft — an unapproved row can never go effective, so the gate is structural). Resolved for reads via v_bwra_current. [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: risk_engine. Readers: reporting, kyc, screening, monitoring]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'governance', 'bwra_publications', [{'name': 'bwra_version', 'type': 'STRING', 'not_null': True, 'comment': 'e.g. 2026-annual-v1'}, {'name': 'bwra_assessment_id', 'type': 'STRING', 'not_null': True, 'comment': 'Pins the exact computed snapshot this publication ratifies (rule 6; the rule-7-compliant human->machine link)'}, {'name': 'scope', 'type': 'STRING', 'not_null': True, 'comment': "Denormalized from the pinned assessment so the effective window + 'one current per scope' invariant are self-contained here (the supersede MUST partition by scope/scope_entity_id, or an entity publication corrupts the concurrent group publication's current row); one of: entity, group"}, {'name': 'scope_entity_id', 'type': 'STRING', 'not_null': True, 'comment': 'Denormalized from the pinned assessment (see scope)'}, {'name': 'assessment_date', 'type': 'DATE', 'not_null': True, 'comment': 'Date the firm-wide assessment reflects'}, {'name': 'next_review_date', 'type': 'DATE', 'not_null': True, 'comment': "AMLR Art. 10 'regularly reviewed and updated' — a supervisor sees whether the assessment is current or OVERDUE (an overdue review is itself a breach); same overdue-marker pattern as cdd_records.next_review_date"}, {'name': 'narrative', 'type': 'STRING', 'not_null': False, 'comment': 'The authored methodology narrative. MUST record: (a) per-finding incorporation of the Union/National RA(s); (b) the inventory-level product/service + delivery-channel assessment the computed rollup cannot capture; (c) the AMLR Art. 10(1) TFS-non-implementation/evasion + PF assessment. verify.py cannot check narrative content; the obligation lives here'}, {'name': 'union_ra_reference', 'type': 'STRING', 'not_null': False, 'comment': 'The EU-wide (Union) risk assessment taken into account (AMLD6 Art. 7) — advisory rule-6 pin; no RA table modelled in v1'}, {'name': 'union_ra_version', 'type': 'STRING', 'not_null': False, 'comment': 'Version of the Union RA taken into account'}, {'name': 'national_ra_reference', 'type': 'STRING', 'not_null': False, 'comment': 'The national risk assessment(s) taken into account (AMLD6 Art. 8). A single string in v1; the committed P1 fast-follow is a many-RAs-per-BWRA bridge (bwra_national_ra) — a multi-Member-State group takes multiple national RAs into account'}, {'name': 'national_ra_version', 'type': 'STRING', 'not_null': False, 'comment': 'Version of the national RA taken into account'}, {'name': 'methodology_reference', 'type': 'STRING', 'not_null': False, 'comment': 'Pointer to the BWRA methodology document in force'}, {'name': 'published_by', 'type': 'STRING', 'not_null': True, 'comment': 'The MLRO sign-off — the human-disposition column mandating the rule-7 split (in HUMAN_DISPOSITION_COLUMNS). Opaque identity string'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = current; set when superseded by a later publication for the same scope/scope_entity_id'}])
    reconcile_constraints(spark, catalog, 'governance', 'bwra_publications', {'chk_bwra_publications_scope': "scope IN ('entity', 'group')"})
else:
    print('skipped table: bwra_publications')
