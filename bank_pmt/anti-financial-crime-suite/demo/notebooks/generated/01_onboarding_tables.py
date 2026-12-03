# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # AFC Demo onboarding subset — DDL
# MAGIC GENERATED from `contracts/../../demo/conf/onboarding_contract_subset.yaml` — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
# MAGIC 
# MAGIC One CREATE TABLE per cell (with column/table comments, PK, CHECK constraints), then a reconcile call that ALTERs an EXISTING table up to the contract (adds new nullable columns; fails loud on breaking drift) — so re-deploying over a live catalog picks up additive contract changes instead of silently ignoring them. Foreign keys are added by the `98_constraints` notebook after all tables exist.

# COMMAND ----------

dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
catalog = dbutils.widgets.get("catalog")
# --- single-schema physical layout adapter ---------------------------------------------------
# Some workspaces grant the demo ONE writable schema and no permission to create more.
# schema_mode=single folds every core schema into demo_schema, turning the logical schema into a
# table-name prefix (silver.transactions -> demo_schema.silver_transactions). Installed as a
# spark.sql wrapper so every statement in this notebook — CREATE, ALTER, DESCRIBE, and the inlined
# reconcile helpers — is rewritten uniformly. Mirrors agent_framework.schema.remap_sql (tested in
# libs/tests/test_schema_resolver.py). No-op in the default multi mode; fails loud, never silent.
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
# The catalog is a deploy prerequisite the institution provisions (+ grants the deploy identity
# MANAGE); the suite owns only what is INSIDE it. We do NOT CREATE CATALOG (fails opaquely on a
# default-storage metastore) — CREATE SCHEMA below fails loud if the catalog is absent. See README.
if schema_mode == "single":
    # the single physical schema is provisioned by the workspace owner; this deploy cannot create schemas
    if not any(r[0] == demo_schema for r in spark.sql(f"SHOW SCHEMAS IN `{catalog}`").collect()):
        raise ValueError(f"single mode: schema `{catalog}`.`{demo_schema}` must exist (this deploy cannot create it)")
else:
    for s in _CORE_SCHEMAS:
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{s}`")
print("catalog:", catalog, "| schema_mode:", schema_mode, "| demo_schema:", demo_schema or "(n/a)")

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
# MAGIC ## `silver.customers`  (STATE · writer: integration)
# MAGIC 
# MAGIC Customer SUPERTYPE — shared lifecycle only; person attributes live in customers_individuals, entity attributes in customers_legal_entities (1:1 subtype satellites, AMLR Art. 22(1)(a) vs 22(1)(b)). Integration point — the deploying institution's customer master feeds this table as current state. Decision-time attribute values are snapshotted on customer_risk_profiles, so past scores stay reproducible and perpetual-KYC change detection works without requiring versioned history from the source system.

# COMMAND ----------

# create customers
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.silver.customers (
  customer_id STRING NOT NULL COMMENT 'Stable customer identifier — all FKs elsewhere reference this',
  customer_type STRING NOT NULL COMMENT 'Determines which subtype satellite holds the attributes; one of: individual, legal_entity',
  segment STRING NOT NULL COMMENT 'Business segment lane — drives prompts, required evidence, and approval routing; one of: retail_sme, wealth, corporate',
  customer_status STRING NOT NULL COMMENT 'prospect = onboarding in progress; refused = CDD could not be completed (AMLR Art. 21); exited = relationship ended, starts the AMLR Art. 77 retention clock; one of: prospect, active, refused, exited',
  onboarding_date DATE COMMENT 'When the business relationship was established — identity verification must complete BEFORE this (AMLR Art. 23)',
  offboarding_date DATE COMMENT 'When the business relationship ended (customer_status = exited/refused) — the AMLR Art. 77 five-year retention clock and GDPR deletion run from this date; NULL while the relationship is active',
  tax_id STRING COMMENT 'AMLR Art. 22, ''where available'' — applies to both persons and entities; PII',
  created_at TIMESTAMP NOT NULL COMMENT 'When this row was first loaded into the suite by the institution''s ETL',
  updated_at TIMESTAMP COMMENT 'When the ETL last wrote this row — the freshness signal for a mutable master-fed state row (perpetual-KYC change detection reads it); load-time, not source-change-time. NULL = never changed since loaded',
  CONSTRAINT pk_customers PRIMARY KEY (customer_id) NOT ENFORCED
)
COMMENT 'Customer SUPERTYPE — shared lifecycle only; person attributes live in customers_individuals, entity attributes in customers_legal_entities (1:1 subtype satellites, AMLR Art. 22(1)(a) vs 22(1)(b)). Integration point — the deploying institution''s customer master feeds this table as current state. Decision-time attribute values are snapshotted on customer_risk_profiles, so past scores stay reproducible and perpetual-KYC change detection works without requiring versioned history from the source system. [STATE: mutable, single writer. Writer: integration. Readers: kyc, screening, investigations, risk_engine, reporting]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name', 'delta.enableChangeDataFeed' = 'true')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'silver', 'customers', [{'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': 'Stable customer identifier — all FKs elsewhere reference this'}, {'name': 'customer_type', 'type': 'STRING', 'not_null': True, 'comment': 'Determines which subtype satellite holds the attributes; one of: individual, legal_entity'}, {'name': 'segment', 'type': 'STRING', 'not_null': True, 'comment': 'Business segment lane — drives prompts, required evidence, and approval routing; one of: retail_sme, wealth, corporate'}, {'name': 'customer_status', 'type': 'STRING', 'not_null': True, 'comment': 'prospect = onboarding in progress; refused = CDD could not be completed (AMLR Art. 21); exited = relationship ended, starts the AMLR Art. 77 retention clock; one of: prospect, active, refused, exited'}, {'name': 'onboarding_date', 'type': 'DATE', 'not_null': False, 'comment': 'When the business relationship was established — identity verification must complete BEFORE this (AMLR Art. 23)'}, {'name': 'offboarding_date', 'type': 'DATE', 'not_null': False, 'comment': 'When the business relationship ended (customer_status = exited/refused) — the AMLR Art. 77 five-year retention clock and GDPR deletion run from this date; NULL while the relationship is active'}, {'name': 'tax_id', 'type': 'STRING', 'not_null': False, 'comment': "AMLR Art. 22, 'where available' — applies to both persons and entities; PII"}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': "When this row was first loaded into the suite by the institution's ETL"}, {'name': 'updated_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When the ETL last wrote this row — the freshness signal for a mutable master-fed state row (perpetual-KYC change detection reads it); load-time, not source-change-time. NULL = never changed since loaded'}])
reconcile_constraints(spark, catalog, 'silver', 'customers', {'chk_customers_customer_type': "customer_type IN ('individual', 'legal_entity')", 'chk_customers_segment': "segment IN ('retail_sme', 'wealth', 'corporate')", 'chk_customers_customer_status': "customer_status IN ('prospect', 'active', 'refused', 'exited')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.customers_individuals`  (STATE · writer: integration)
# MAGIC 
# MAGIC Natural-person subtype satellite (1:1 with customers where customer_type='individual') — the AMLR Art. 22(1)(a) identification dataset. Integration point; current state fed by the source system. Exclusivity is asserted by validation — a customer has exactly one satellite, of the matching type; any wrong-type satellite row fails loud.

# COMMAND ----------

# create customers_individuals
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.silver.customers_individuals (
  customer_id STRING NOT NULL COMMENT '1:1 with the customer supertype',
  full_name STRING NOT NULL COMMENT 'All names and surnames (AMLR Art. 22(1)(a)(i)); screening input; PII',
  place_of_birth STRING COMMENT 'At minimum the country name (AMLR Art. 22(2)); PII',
  date_of_birth DATE COMMENT 'PII',
  nationalities ARRAY<STRING> COMMENT 'ALL nationalities, ISO 3166-1 alpha-2 (AMLR Art. 22(1)(a)(iii) — plural is deliberate); PII',
  special_status STRING COMMENT 'Where applicable, instead of/alongside nationality (AMLR Art. 22(1)(a)); one of: stateless, refugee, subsidiary_protection',
  national_id_number STRING COMMENT 'National identification number (AMLR Art. 22(1)(a)); PII',
  residence_address STRING COMMENT 'Usual place of residence; display-only (country_of_residence is the risk input); PII',
  country_of_residence STRING COMMENT 'ISO 3166-1 alpha-2 code. THE geographic risk input for persons; resolved to a risk tier via v_country_risk_current (country_risk is version-keyed, so this is a code, not a physical FK)',
  created_at TIMESTAMP NOT NULL COMMENT 'When this row was first loaded into the suite by the institution''s ETL',
  updated_at TIMESTAMP COMMENT 'When the ETL last wrote this row — the freshness signal for a mutable master-fed state row (perpetual-KYC change detection reads it); load-time, not source-change-time. NULL = never changed since loaded',
  CONSTRAINT pk_customers_individuals PRIMARY KEY (customer_id) NOT ENFORCED
)
COMMENT 'Natural-person subtype satellite (1:1 with customers where customer_type=''individual'') — the AMLR Art. 22(1)(a) identification dataset. Integration point; current state fed by the source system. Exclusivity is asserted by validation — a customer has exactly one satellite, of the matching type; any wrong-type satellite row fails loud. [STATE: mutable, single writer. Writer: integration. Readers: kyc, screening, investigations, risk_engine, reporting]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name', 'delta.enableChangeDataFeed' = 'true')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'silver', 'customers_individuals', [{'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': '1:1 with the customer supertype'}, {'name': 'full_name', 'type': 'STRING', 'not_null': True, 'comment': 'All names and surnames (AMLR Art. 22(1)(a)(i)); screening input; PII'}, {'name': 'place_of_birth', 'type': 'STRING', 'not_null': False, 'comment': 'At minimum the country name (AMLR Art. 22(2)); PII'}, {'name': 'date_of_birth', 'type': 'DATE', 'not_null': False, 'comment': 'PII'}, {'name': 'nationalities', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'ALL nationalities, ISO 3166-1 alpha-2 (AMLR Art. 22(1)(a)(iii) — plural is deliberate); PII'}, {'name': 'special_status', 'type': 'STRING', 'not_null': False, 'comment': 'Where applicable, instead of/alongside nationality (AMLR Art. 22(1)(a)); one of: stateless, refugee, subsidiary_protection'}, {'name': 'national_id_number', 'type': 'STRING', 'not_null': False, 'comment': 'National identification number (AMLR Art. 22(1)(a)); PII'}, {'name': 'residence_address', 'type': 'STRING', 'not_null': False, 'comment': 'Usual place of residence; display-only (country_of_residence is the risk input); PII'}, {'name': 'country_of_residence', 'type': 'STRING', 'not_null': False, 'comment': 'ISO 3166-1 alpha-2 code. THE geographic risk input for persons; resolved to a risk tier via v_country_risk_current (country_risk is version-keyed, so this is a code, not a physical FK)'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': "When this row was first loaded into the suite by the institution's ETL"}, {'name': 'updated_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When the ETL last wrote this row — the freshness signal for a mutable master-fed state row (perpetual-KYC change detection reads it); load-time, not source-change-time. NULL = never changed since loaded'}])
reconcile_constraints(spark, catalog, 'silver', 'customers_individuals', {'chk_customers_individuals_special_status': "special_status IS NULL OR special_status IN ('stateless', 'refugee', 'subsidiary_protection')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.customers_legal_entities`  (STATE · writer: integration)
# MAGIC 
# MAGIC Legal-entity subtype satellite (1:1 with customers where customer_type='legal_entity') — the AMLR Art. 22(1)(b) identification dataset. Integration point; current state fed by the source system. Exclusivity is asserted by validation — a customer has exactly one satellite, of the matching type; any wrong-type satellite row fails loud.

# COMMAND ----------

# create customers_legal_entities
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.silver.customers_legal_entities (
  customer_id STRING NOT NULL COMMENT '1:1 with the customer supertype',
  legal_name STRING NOT NULL COMMENT 'Screening input',
  legal_form STRING COMMENT 'e.g. BV, NV, GmbH, Ltd (AMLR Art. 22(1)(b))',
  registered_office_address STRING COMMENT 'Display-only',
  principal_place_of_business STRING COMMENT 'Where different from registered office (AMLR Art. 22(1)(b))',
  country_of_creation STRING COMMENT 'ISO 3166-1 alpha-2 code. THE geographic risk input for entities; resolved via v_country_risk_current (country_risk is version-keyed, so this is a code, not a physical FK)',
  registration_number STRING COMMENT 'Where available (AMLR Art. 22(1)(b)) — e.g. KVK number',
  lei STRING COMMENT 'Legal Entity Identifier, where available (AMLR Art. 22(1)(b))',
  legal_representatives ARRAY<STRING> COMMENT 'Names of legal representatives (AMLR Art. 22(1)(b)); screened via screen_all_parties; PII',
  nominee_shareholders ARRAY<STRING> COMMENT 'Names of nominee shareholders where any — a stand-in holding shares for a hidden principal (AMLR Art. 22(1)(b)); a nominee-ownership red flag for the UBO resolver; PII',
  nominee_directors ARRAY<STRING> COMMENT 'Names of nominee directors where any — a stand-in sitting on the board for a hidden principal (AMLR Art. 22(1)(b)); PII',
  ownership_graph VARIANT COMMENT 'The ownership graph the UBO resolver walks to the natural persons (AMLR Arts. 51-53) — a JSON array of edges, each edge carrying owner_name, owner_type (individual or legal_entity), owner_ref, owns_ref, pct, and control_via_other_means. owner_ref and owns_ref are source-registry ids; owns_ref of a top-level edge is this entity. Integration-supplied by the source system; NULL where the source carries no structure, and resolution then falls back to legal_representatives; PII',
  created_at TIMESTAMP NOT NULL COMMENT 'When this row was first loaded into the suite by the institution''s ETL',
  updated_at TIMESTAMP COMMENT 'When the ETL last wrote this row — the freshness signal for a mutable master-fed state row (perpetual-KYC change detection reads it); load-time, not source-change-time. NULL = never changed since loaded',
  CONSTRAINT pk_customers_legal_entities PRIMARY KEY (customer_id) NOT ENFORCED
)
COMMENT 'Legal-entity subtype satellite (1:1 with customers where customer_type=''legal_entity'') — the AMLR Art. 22(1)(b) identification dataset. Integration point; current state fed by the source system. Exclusivity is asserted by validation — a customer has exactly one satellite, of the matching type; any wrong-type satellite row fails loud. [STATE: mutable, single writer. Writer: integration. Readers: kyc, screening, investigations, risk_engine, reporting]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name', 'delta.enableChangeDataFeed' = 'true')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'silver', 'customers_legal_entities', [{'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': '1:1 with the customer supertype'}, {'name': 'legal_name', 'type': 'STRING', 'not_null': True, 'comment': 'Screening input'}, {'name': 'legal_form', 'type': 'STRING', 'not_null': False, 'comment': 'e.g. BV, NV, GmbH, Ltd (AMLR Art. 22(1)(b))'}, {'name': 'registered_office_address', 'type': 'STRING', 'not_null': False, 'comment': 'Display-only'}, {'name': 'principal_place_of_business', 'type': 'STRING', 'not_null': False, 'comment': 'Where different from registered office (AMLR Art. 22(1)(b))'}, {'name': 'country_of_creation', 'type': 'STRING', 'not_null': False, 'comment': 'ISO 3166-1 alpha-2 code. THE geographic risk input for entities; resolved via v_country_risk_current (country_risk is version-keyed, so this is a code, not a physical FK)'}, {'name': 'registration_number', 'type': 'STRING', 'not_null': False, 'comment': 'Where available (AMLR Art. 22(1)(b)) — e.g. KVK number'}, {'name': 'lei', 'type': 'STRING', 'not_null': False, 'comment': 'Legal Entity Identifier, where available (AMLR Art. 22(1)(b))'}, {'name': 'legal_representatives', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'Names of legal representatives (AMLR Art. 22(1)(b)); screened via screen_all_parties; PII'}, {'name': 'nominee_shareholders', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'Names of nominee shareholders where any — a stand-in holding shares for a hidden principal (AMLR Art. 22(1)(b)); a nominee-ownership red flag for the UBO resolver; PII'}, {'name': 'nominee_directors', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'Names of nominee directors where any — a stand-in sitting on the board for a hidden principal (AMLR Art. 22(1)(b)); PII'}, {'name': 'ownership_graph', 'type': 'VARIANT', 'not_null': False, 'comment': 'The ownership graph the UBO resolver walks to the natural persons (AMLR Arts. 51-53) — a JSON array of edges, each edge carrying owner_name, owner_type (individual or legal_entity), owner_ref, owns_ref, pct, and control_via_other_means. owner_ref and owns_ref are source-registry ids; owns_ref of a top-level edge is this entity. Integration-supplied by the source system; NULL where the source carries no structure, and resolution then falls back to legal_representatives; PII'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': "When this row was first loaded into the suite by the institution's ETL"}, {'name': 'updated_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When the ETL last wrote this row — the freshness signal for a mutable master-fed state row (perpetual-KYC change detection reads it); load-time, not source-change-time. NULL = never changed since loaded'}])

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.ownership_structures`  (EVENT · writer: kyc)
# MAGIC 
# MAGIC Ownership-chain edges — APPEND-ONLY evidence snapshots ("what the registry said at resolution time"), party facts inlined per edge. Each ultimate-beneficial-owner (UBO) resolution run appends its full edge set under one resolution_id; the latest resolution per customer is the current chain, historical resolutions stay queryable. Party ids are source-registry identifiers, NOT foreign keys. Dedup key (resolution_id, parent_party_id, child_party_id).

# COMMAND ----------

# create ownership_structures
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.gold.ownership_structures (
  structure_id STRING NOT NULL COMMENT 'ULID',
  resolution_id STRING NOT NULL COMMENT 'Groups all edges of one ultimate-beneficial-owner resolution run',
  legal_entity_customer_id STRING NOT NULL COMMENT 'The customer whose ownership was being resolved — the case-file label on every edge of the run, not a participant in the edge',
  parent_party_id STRING NOT NULL COMMENT 'Owning party''s SOURCE-REGISTRY identifier (e.g. KVK number); stable within the source, not an FK',
  parent_party_name STRING NOT NULL COMMENT 'Owning party''s name as the registry stated it at resolution time; PII',
  parent_party_type STRING NOT NULL COMMENT 'one of: individual, legal_entity',
  child_party_id STRING NOT NULL COMMENT 'Owned party''s source-registry identifier; for level-1 edges this is the customer itself',
  child_party_name STRING NOT NULL COMMENT 'Owned party''s name as the registry stated it at resolution time; PII',
  child_party_type STRING NOT NULL COMMENT 'Owned side is normally a legal entity; individuals cannot own via themselves; one of: individual, legal_entity',
  ownership_percentage DECIMAL(5,2) COMMENT 'Percentage the parent party owns of the child party on this edge',
  control_via_other_means BOOLEAN COMMENT 'AMLR Art. 53 — the parent party controls the child by other means (voting or veto rights, a directorship) rather than by a stake. An edge carrying control with no percentage still qualifies its party as a beneficial owner, so an edge stored without this flag resolves to nobody: the chain reads back as a nil stake and no control, and the entity is reported unresolved',
  is_nominee BOOLEAN COMMENT 'AMLR Art. 22(1)(b) — the parent party is a nominee holding for an undisclosed principal. A nominee with nothing disclosed behind it makes the chain a HARD blocker (the beneficial owner is obscured), so an edge stored without this flag is indistinguishable from a genuine owner',
  chain_depth INT NOT NULL COMMENT 'Depth of this edge from the resolved customer: 1 = a direct owner of the customer, 2 = an owner of a direct owner, and so on up the chain. Always set — every resolved edge has a known depth',
  resolved_at TIMESTAMP NOT NULL,
  CONSTRAINT pk_ownership_structures PRIMARY KEY (structure_id) NOT ENFORCED
)
COMMENT 'Ownership-chain edges — APPEND-ONLY evidence snapshots ("what the registry said at resolution time"), party facts inlined per edge. Each ultimate-beneficial-owner (UBO) resolution run appends its full edge set under one resolution_id; the latest resolution per customer is the current chain, historical resolutions stay queryable. Party ids are source-registry identifiers, NOT foreign keys. Dedup key (resolution_id, parent_party_id, child_party_id). [EVENT: append-only, never UPDATE. Writer: kyc. Readers: investigations]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'gold', 'ownership_structures', [{'name': 'structure_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'resolution_id', 'type': 'STRING', 'not_null': True, 'comment': 'Groups all edges of one ultimate-beneficial-owner resolution run'}, {'name': 'legal_entity_customer_id', 'type': 'STRING', 'not_null': True, 'comment': 'The customer whose ownership was being resolved — the case-file label on every edge of the run, not a participant in the edge'}, {'name': 'parent_party_id', 'type': 'STRING', 'not_null': True, 'comment': "Owning party's SOURCE-REGISTRY identifier (e.g. KVK number); stable within the source, not an FK"}, {'name': 'parent_party_name', 'type': 'STRING', 'not_null': True, 'comment': "Owning party's name as the registry stated it at resolution time; PII"}, {'name': 'parent_party_type', 'type': 'STRING', 'not_null': True, 'comment': 'one of: individual, legal_entity'}, {'name': 'child_party_id', 'type': 'STRING', 'not_null': True, 'comment': "Owned party's source-registry identifier; for level-1 edges this is the customer itself"}, {'name': 'child_party_name', 'type': 'STRING', 'not_null': True, 'comment': "Owned party's name as the registry stated it at resolution time; PII"}, {'name': 'child_party_type', 'type': 'STRING', 'not_null': True, 'comment': 'Owned side is normally a legal entity; individuals cannot own via themselves; one of: individual, legal_entity'}, {'name': 'ownership_percentage', 'type': 'DECIMAL(5,2)', 'not_null': False, 'comment': 'Percentage the parent party owns of the child party on this edge'}, {'name': 'control_via_other_means', 'type': 'BOOLEAN', 'not_null': False, 'comment': 'AMLR Art. 53 — the parent party controls the child by other means (voting or veto rights, a directorship) rather than by a stake. An edge carrying control with no percentage still qualifies its party as a beneficial owner, so an edge stored without this flag resolves to nobody: the chain reads back as a nil stake and no control, and the entity is reported unresolved'}, {'name': 'is_nominee', 'type': 'BOOLEAN', 'not_null': False, 'comment': 'AMLR Art. 22(1)(b) — the parent party is a nominee holding for an undisclosed principal. A nominee with nothing disclosed behind it makes the chain a HARD blocker (the beneficial owner is obscured), so an edge stored without this flag is indistinguishable from a genuine owner'}, {'name': 'chain_depth', 'type': 'INT', 'not_null': True, 'comment': 'Depth of this edge from the resolved customer: 1 = a direct owner of the customer, 2 = an owner of a direct owner, and so on up the chain. Always set — every resolved edge has a known depth'}, {'name': 'resolved_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
reconcile_constraints(spark, catalog, 'gold', 'ownership_structures', {'chk_ownership_structures_parent_party_type': "parent_party_type IN ('individual', 'legal_entity')", 'chk_ownership_structures_child_party_type': "child_party_type IN ('individual', 'legal_entity')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.cdd_records`  (STATE · writer: kyc)
# MAGIC 
# MAGIC CDD/EDD actions and outcomes (AMLR Arts. 19-26) — one row per due-diligence action; the monotonic timestamps (created_at = started, completed_at) ARE the lifecycle history ("was EDD still in progress when the account opened?" = completed_at check). next_review_date is the perpetual-KYC hook.

# COMMAND ----------

# create cdd_records
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.gold.cdd_records (
  cdd_id STRING NOT NULL COMMENT 'ULID',
  customer_id STRING NOT NULL,
  cdd_type STRING NOT NULL COMMENT 'sdd = simplified due diligence (AMLR Art. 33, proven low risk); cdd = standard (AMLR Art. 20); edd = enhanced (AMLR Arts. 34-41, high risk); one of: sdd, cdd, edd',
  cdd_trigger_type STRING NOT NULL COMMENT 'What prompted this due-diligence action. abandoned_intake = the applicant''s conversation stopped without ever reaching a conclusion and the case was recorded so they are not lost — the row exists BECAUSE the diligence is incomplete, which is why it carries no screening and belongs to a human rather than to a completed review; one of: onboarding, periodic_review, event_driven, screening_hit, alert, manual, abandoned_intake',
  trigger_screening_id STRING COMMENT 'The exact screening hit, when cdd_trigger_type = screening_hit',
  trigger_alert_id STRING COMMENT 'The exact alert, when cdd_trigger_type = alert',
  trigger_risk_profile_id STRING COMMENT 'The exact risk-profile row this decision was SCORED AGAINST (pins the version used) — populated on every batch/periodic/event-driven row from the id score_customer/rescore_customer return. Also the causal link when cdd_trigger_type=event_driven from a tier change. NULL only on the LIVE path until a live score is persisted',
  cdd_status STRING NOT NULL COMMENT 'Lifecycle state of the due-diligence WORK (not the verdict — that is cdd_decision): in_progress = under way / awaiting human sign-off; complete = the DD finished and a decision was recorded; abandoned = the DD could not be completed because the customer would not supply required evidence (AMLR Art. 21 inability-to-complete → block the relationship + trigger an STR assessment); superseded = the DD was overtaken by new facts before it finished and a fresh review replaced it, so it is history rather than work anybody owes (today: a confirmed designation landing on a party already under review — the reviewer must assess the designation, not the file as it stood without it). A fail verdict on completed DD is cdd_decision=fail with cdd_status=complete; abandoned is the distinct case where the DD itself never finished; one of: in_progress, complete, abandoned, superseded',
  cdd_decision STRING COMMENT 'The CDD check VERDICT — lifecycle-agnostic: the same words mean the same thing at onboarding OR at a periodic/event-driven review of an existing customer. clear = checks passed, relationship acceptable; review = needs human judgement (routed to sign-off); fail = a hard block (confirmed active sanctions match). NULL while cdd_status = in_progress. The human-facing LIFECYCLE ACTION is DERIVED from (verdict x cdd_trigger_type), never stored: at onboarding clear=onboard / review=escalate / fail=reject; at review clear=retain / review=escalate / fail=exit(offboard); one of: clear, review, fail',
  decision_confidence DECIMAL(4,3) COMMENT 'Agent confidence in cdd_decision, 0.000-1.000; below the segment threshold forces a review verdict. NULL for a purely human decision',
  completed_at TIMESTAMP COMMENT 'NULL while in progress',
  next_review_date DATE COMMENT 'Risk-calibrated periodic review cycle: completed_at + REVIEW_MONTHS_BY_TIER[tier] on an onboard/complete row; NULL while in_progress. The periodic-review job selects rows whose next_review_date <= today',
  decision_rationale STRING COMMENT 'Machine decision reasoning — why the gate blocked, or the basis it passed on, plus the review''s own evidence summary. The ''why'' behind cdd_decision, distinct from the human rationale on cdd_dispositions; both required for an AMLR/AMLD6 audit; PII',
  agent_recommendation STRING COMMENT 'What the review itself concluded, in the onboarding vocabulary — the input the gate acted on. On a straight-through case this IS the decision that stood (KYC-011 zero manual touch); elsewhere it is a recommendation to the human. NULL where the path supplied no conclusion; one of: onboard, escalate, reject',
  blocked_by_gate BOOLEAN COMMENT 'TRUE when the gate refused what the review concluded, so cdd_decision is more conservative than agent_recommendation. Only ever marks refused optimism — a review that escalated or rejected is never pulled back to straight-through. Feeds the control-rate metric and is how prompt drift or a mis-specified rule is caught. NULL where no conclusion was supplied',
  reviewer STRING COMMENT 'MACHINE routing metadata only (the gate''s routed_to — which escalation queue a case was sent to); NOT the human sign-off. The human disposition of this verdict lives exclusively on cdd_dispositions.reviewed_by (rule 7 machine/human split)',
  segment_reviewed STRING COMMENT 'The business segment lane this due diligence was CONDUCTED under — snapshot, same pattern as customer_risk_profiles.segment_scored. The lane decides required evidence and whether straight-through is permitted at all (wealth/corporate never onboard without a human), so the rule can only be audited where the lane is recorded beside the verdict. Cannot be read from customers.segment: a first onboarding decides an applicant who is not in the customer master yet, so for those rows that join finds nothing and any lane-scoped check silently passes; one of: retail_sme, wealth, corporate',
  customer_type_reviewed STRING COMMENT 'Whether this due diligence treated the subject as a natural person or a legal entity — snapshot, for the same reason as segment_reviewed. Entity cases carry ownership obligations (AMLR Arts. 51-68) that person cases do not, so an ownership invariant needs the type recorded on the decision rather than joined from the customer master; one of: individual, legal_entity',
  created_at TIMESTAMP NOT NULL COMMENT 'When the due-diligence action started',
  updated_at TIMESTAMP COMMENT 'When any field of this row was last changed (e.g. off-stage edit — reviewer reassignment, correction); NULL = unchanged since created. The named stage timestamps (created_at=started, completed_at) remain the lifecycle history',
  CONSTRAINT pk_cdd_records PRIMARY KEY (cdd_id) NOT ENFORCED
)
COMMENT 'CDD/EDD actions and outcomes (AMLR Arts. 19-26) — one row per due-diligence action; the monotonic timestamps (created_at = started, completed_at) ARE the lifecycle history ("was EDD still in progress when the account opened?" = completed_at check). next_review_date is the perpetual-KYC hook. [STATE: mutable, single writer. Writer: kyc. Readers: investigations, risk_engine, reporting]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'gold', 'cdd_records', [{'name': 'cdd_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'cdd_type', 'type': 'STRING', 'not_null': True, 'comment': 'sdd = simplified due diligence (AMLR Art. 33, proven low risk); cdd = standard (AMLR Art. 20); edd = enhanced (AMLR Arts. 34-41, high risk); one of: sdd, cdd, edd'}, {'name': 'cdd_trigger_type', 'type': 'STRING', 'not_null': True, 'comment': "What prompted this due-diligence action. abandoned_intake = the applicant's conversation stopped without ever reaching a conclusion and the case was recorded so they are not lost — the row exists BECAUSE the diligence is incomplete, which is why it carries no screening and belongs to a human rather than to a completed review; one of: onboarding, periodic_review, event_driven, screening_hit, alert, manual, abandoned_intake"}, {'name': 'trigger_screening_id', 'type': 'STRING', 'not_null': False, 'comment': 'The exact screening hit, when cdd_trigger_type = screening_hit'}, {'name': 'trigger_alert_id', 'type': 'STRING', 'not_null': False, 'comment': 'The exact alert, when cdd_trigger_type = alert'}, {'name': 'trigger_risk_profile_id', 'type': 'STRING', 'not_null': False, 'comment': 'The exact risk-profile row this decision was SCORED AGAINST (pins the version used) — populated on every batch/periodic/event-driven row from the id score_customer/rescore_customer return. Also the causal link when cdd_trigger_type=event_driven from a tier change. NULL only on the LIVE path until a live score is persisted'}, {'name': 'cdd_status', 'type': 'STRING', 'not_null': True, 'comment': 'Lifecycle state of the due-diligence WORK (not the verdict — that is cdd_decision): in_progress = under way / awaiting human sign-off; complete = the DD finished and a decision was recorded; abandoned = the DD could not be completed because the customer would not supply required evidence (AMLR Art. 21 inability-to-complete → block the relationship + trigger an STR assessment); superseded = the DD was overtaken by new facts before it finished and a fresh review replaced it, so it is history rather than work anybody owes (today: a confirmed designation landing on a party already under review — the reviewer must assess the designation, not the file as it stood without it). A fail verdict on completed DD is cdd_decision=fail with cdd_status=complete; abandoned is the distinct case where the DD itself never finished; one of: in_progress, complete, abandoned, superseded'}, {'name': 'cdd_decision', 'type': 'STRING', 'not_null': False, 'comment': 'The CDD check VERDICT — lifecycle-agnostic: the same words mean the same thing at onboarding OR at a periodic/event-driven review of an existing customer. clear = checks passed, relationship acceptable; review = needs human judgement (routed to sign-off); fail = a hard block (confirmed active sanctions match). NULL while cdd_status = in_progress. The human-facing LIFECYCLE ACTION is DERIVED from (verdict x cdd_trigger_type), never stored: at onboarding clear=onboard / review=escalate / fail=reject; at review clear=retain / review=escalate / fail=exit(offboard); one of: clear, review, fail'}, {'name': 'decision_confidence', 'type': 'DECIMAL(4,3)', 'not_null': False, 'comment': 'Agent confidence in cdd_decision, 0.000-1.000; below the segment threshold forces a review verdict. NULL for a purely human decision'}, {'name': 'completed_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL while in progress'}, {'name': 'next_review_date', 'type': 'DATE', 'not_null': False, 'comment': 'Risk-calibrated periodic review cycle: completed_at + REVIEW_MONTHS_BY_TIER[tier] on an onboard/complete row; NULL while in_progress. The periodic-review job selects rows whose next_review_date <= today'}, {'name': 'decision_rationale', 'type': 'STRING', 'not_null': False, 'comment': "Machine decision reasoning — why the gate blocked, or the basis it passed on, plus the review's own evidence summary. The 'why' behind cdd_decision, distinct from the human rationale on cdd_dispositions; both required for an AMLR/AMLD6 audit; PII"}, {'name': 'agent_recommendation', 'type': 'STRING', 'not_null': False, 'comment': 'What the review itself concluded, in the onboarding vocabulary — the input the gate acted on. On a straight-through case this IS the decision that stood (KYC-011 zero manual touch); elsewhere it is a recommendation to the human. NULL where the path supplied no conclusion; one of: onboard, escalate, reject'}, {'name': 'blocked_by_gate', 'type': 'BOOLEAN', 'not_null': False, 'comment': 'TRUE when the gate refused what the review concluded, so cdd_decision is more conservative than agent_recommendation. Only ever marks refused optimism — a review that escalated or rejected is never pulled back to straight-through. Feeds the control-rate metric and is how prompt drift or a mis-specified rule is caught. NULL where no conclusion was supplied'}, {'name': 'reviewer', 'type': 'STRING', 'not_null': False, 'comment': "MACHINE routing metadata only (the gate's routed_to — which escalation queue a case was sent to); NOT the human sign-off. The human disposition of this verdict lives exclusively on cdd_dispositions.reviewed_by (rule 7 machine/human split)"}, {'name': 'segment_reviewed', 'type': 'STRING', 'not_null': False, 'comment': 'The business segment lane this due diligence was CONDUCTED under — snapshot, same pattern as customer_risk_profiles.segment_scored. The lane decides required evidence and whether straight-through is permitted at all (wealth/corporate never onboard without a human), so the rule can only be audited where the lane is recorded beside the verdict. Cannot be read from customers.segment: a first onboarding decides an applicant who is not in the customer master yet, so for those rows that join finds nothing and any lane-scoped check silently passes; one of: retail_sme, wealth, corporate'}, {'name': 'customer_type_reviewed', 'type': 'STRING', 'not_null': False, 'comment': 'Whether this due diligence treated the subject as a natural person or a legal entity — snapshot, for the same reason as segment_reviewed. Entity cases carry ownership obligations (AMLR Arts. 51-68) that person cases do not, so an ownership invariant needs the type recorded on the decision rather than joined from the customer master; one of: individual, legal_entity'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': 'When the due-diligence action started'}, {'name': 'updated_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When any field of this row was last changed (e.g. off-stage edit — reviewer reassignment, correction); NULL = unchanged since created. The named stage timestamps (created_at=started, completed_at) remain the lifecycle history'}])
reconcile_constraints(spark, catalog, 'gold', 'cdd_records', {'chk_cdd_records_cdd_type': "cdd_type IN ('sdd', 'cdd', 'edd')", 'chk_cdd_records_cdd_trigger_type': "cdd_trigger_type IN ('onboarding', 'periodic_review', 'event_driven', 'screening_hit', 'alert', 'manual', 'abandoned_intake')", 'chk_cdd_records_cdd_status': "cdd_status IN ('in_progress', 'complete', 'abandoned', 'superseded')", 'chk_cdd_records_cdd_decision': "cdd_decision IS NULL OR cdd_decision IN ('clear', 'review', 'fail')", 'chk_cdd_records_agent_recommendation': "agent_recommendation IS NULL OR agent_recommendation IN ('onboard', 'escalate', 'reject')", 'chk_cdd_records_segment_reviewed': "segment_reviewed IS NULL OR segment_reviewed IN ('retail_sme', 'wealth', 'corporate')", 'chk_cdd_records_customer_type_reviewed': "customer_type_reviewed IS NULL OR customer_type_reviewed IN ('individual', 'legal_entity')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.cdd_evidence_plans`  (EVENT · writer: kyc)
# MAGIC 
# MAGIC What the agent's review established for each CDD verdict (AMLR Arts. 20/33/34-41 risk-based diligence) — append-only, one row per case per run, FK'd to the verdict it produced. Whether the review judged the file sufficient, which checks it ran and why, what remained unanswered, the confidence measured from that evidence, and whether the review ran at all. Without this row a reviewer sees the verdict but not the reasoning behind it, and an auditor cannot tell a thin file from a deliberately deep one. A fallback row (fallback_used) records that the review could not be performed — never silent. Dedup key (cdd_id). DELIBERATE OVERLAP WITH THE AGENT LEDGER. The Agent Ledger (agent_steps / agent_summary) holds the same review in far more detail: per-step, with span-level provenance and verbatim quotes. This table exists anyway because it is DECISION-ADJACENT and must not depend on the ledger: (a) it is the only join from a governed verdict to its reasoning — the ledger keys on session_id, in another schema, populated by a SEPARATE job that may not have run or may have failed; (b) it records facts no trace contains, because they are about the review rather than in it — the measured confidence that lands on cdd_records, whether the compliance gate was evaluated, and whether the review happened at all (a review that never ran leaves no trace to read). Where the two disagree on what ran, the LEDGER is the finer record; this row is the one that always exists beside the verdict. Read mlflow_session_id to get from here to the full trace.

# COMMAND ----------

# create cdd_evidence_plans
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.gold.cdd_evidence_plans (
  plan_id STRING NOT NULL COMMENT 'ULID',
  cdd_id STRING NOT NULL COMMENT 'The CDD verdict this reasoning produced',
  customer_id STRING NOT NULL,
  cdd_trigger_type STRING NOT NULL COMMENT 'Which kind of review this reasoning belongs to — the agent judges a re-review against what is CURRENT, an onboarding against the original capture; one of: onboarding, periodic_review, event_driven, screening_hit, alert, manual',
  iterations INT NOT NULL COMMENT 'How many model turns the review took. Bounded by a step ceiling; 0 means the review could not run at all (see fallback_reason)',
  sufficiency STRING COMMENT 'The agent''s final judgement of the file: sufficient = the segment''s requirements are answered; need_more = a named check would fill a stated gap; ambiguous = the evidence is actively contradictory, a human decides; one of: sufficient, need_more, ambiguous',
  requested_tools ARRAY<STRING> COMMENT 'Every check the review invoked, in order, read back from the agent''s own tool calls — the mandatory AMLR Art. 20 battery plus whatever enhancement the file called for. Records what was ATTEMPTED; a screen''s result is in screening_checks. Empty means the review established nothing (see fallback_reason)',
  evidence_gaps ARRAY<STRING> COMMENT 'Requirements still unanswered after the last iteration — what a reviewer must obtain',
  plan_rationale STRING COMMENT 'Why the agent judged the file as it did, referencing the specific evidence or unmet requirement',
  nba_recommendation STRING COMMENT 'Next-best-action hand-off note for the human who picks the case up — guidance, never a verdict (the verdict is cdd_records.cdd_decision)',
  measured_confidence DECIMAL(4,3) COMMENT 'Confidence measured from what the evidence establishes, 0.000-1.000 — the value that lands on cdd_records.decision_confidence',
  gate_evaluated BOOLEAN NOT NULL COMMENT 'Whether the compliance gate actually ran. FALSE means the case was failed CLOSED and escalated for a human rather than passed on an unevaluated gate',
  model_name STRING COMMENT 'The serving endpoint that performed the review — pins the recipe for the audit',
  fallback_used BOOLEAN NOT NULL COMMENT 'TRUE when the review could not be performed at all — the case escalates having established nothing, which is an operational failure rather than a diligence finding',
  fallback_reason STRING COMMENT 'Why the fallback happened — never NULL when fallback_used is TRUE, so a degraded case is never silent',
  mlflow_session_id STRING COMMENT 'The MLflow trace session this reasoning was traced under — the join to the full span tree in the Agent Ledger',
  created_at TIMESTAMP NOT NULL COMMENT 'When the agent finished reasoning about this case',
  CONSTRAINT pk_cdd_evidence_plans PRIMARY KEY (plan_id) NOT ENFORCED
)
COMMENT 'What the agent''s review established for each CDD verdict (AMLR Arts. 20/33/34-41 risk-based diligence) — append-only, one row per case per run, FK''d to the verdict it produced. Whether the review judged the file sufficient, which checks it ran and why, what remained unanswered, the confidence measured from that evidence, and whether the review ran at all. Without this row a reviewer sees the verdict but not the reasoning behind it, and an auditor cannot tell a thin file from a deliberately deep one. A fallback row (fallback_used) records that the review could not be performed — never silent. Dedup key (cdd_id). DELIBERATE OVERLAP WITH THE AGENT LEDGER. The Agent Ledger (agent_steps / agent_summary) holds the same review in far more detail: per-step, with span-level provenance and verbatim quotes. This table exists anyway because it is DECISION-ADJACENT and must not depend on the ledger: (a) it is the only join from a governed verdict to its reasoning — the ledger keys on session_id, in another schema, populated by a SEPARATE job that may not have run or may have failed; (b) it records facts no trace contains, because they are about the review rather than in it — the measured confidence that lands on cdd_records, whether the compliance gate was evaluated, and whether the review happened at all (a review that never ran leaves no trace to read). Where the two disagree on what ran, the LEDGER is the finer record; this row is the one that always exists beside the verdict. Read mlflow_session_id to get from here to the full trace. [EVENT: append-only, never UPDATE. Writer: kyc. Readers: investigations, reporting]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'gold', 'cdd_evidence_plans', [{'name': 'plan_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'cdd_id', 'type': 'STRING', 'not_null': True, 'comment': 'The CDD verdict this reasoning produced'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'cdd_trigger_type', 'type': 'STRING', 'not_null': True, 'comment': 'Which kind of review this reasoning belongs to — the agent judges a re-review against what is CURRENT, an onboarding against the original capture; one of: onboarding, periodic_review, event_driven, screening_hit, alert, manual'}, {'name': 'iterations', 'type': 'INT', 'not_null': True, 'comment': 'How many model turns the review took. Bounded by a step ceiling; 0 means the review could not run at all (see fallback_reason)'}, {'name': 'sufficiency', 'type': 'STRING', 'not_null': False, 'comment': "The agent's final judgement of the file: sufficient = the segment's requirements are answered; need_more = a named check would fill a stated gap; ambiguous = the evidence is actively contradictory, a human decides; one of: sufficient, need_more, ambiguous"}, {'name': 'requested_tools', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': "Every check the review invoked, in order, read back from the agent's own tool calls — the mandatory AMLR Art. 20 battery plus whatever enhancement the file called for. Records what was ATTEMPTED; a screen's result is in screening_checks. Empty means the review established nothing (see fallback_reason)"}, {'name': 'evidence_gaps', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'Requirements still unanswered after the last iteration — what a reviewer must obtain'}, {'name': 'plan_rationale', 'type': 'STRING', 'not_null': False, 'comment': 'Why the agent judged the file as it did, referencing the specific evidence or unmet requirement'}, {'name': 'nba_recommendation', 'type': 'STRING', 'not_null': False, 'comment': 'Next-best-action hand-off note for the human who picks the case up — guidance, never a verdict (the verdict is cdd_records.cdd_decision)'}, {'name': 'measured_confidence', 'type': 'DECIMAL(4,3)', 'not_null': False, 'comment': 'Confidence measured from what the evidence establishes, 0.000-1.000 — the value that lands on cdd_records.decision_confidence'}, {'name': 'gate_evaluated', 'type': 'BOOLEAN', 'not_null': True, 'comment': 'Whether the compliance gate actually ran. FALSE means the case was failed CLOSED and escalated for a human rather than passed on an unevaluated gate'}, {'name': 'model_name', 'type': 'STRING', 'not_null': False, 'comment': 'The serving endpoint that performed the review — pins the recipe for the audit'}, {'name': 'fallback_used', 'type': 'BOOLEAN', 'not_null': True, 'comment': 'TRUE when the review could not be performed at all — the case escalates having established nothing, which is an operational failure rather than a diligence finding'}, {'name': 'fallback_reason', 'type': 'STRING', 'not_null': False, 'comment': 'Why the fallback happened — never NULL when fallback_used is TRUE, so a degraded case is never silent'}, {'name': 'mlflow_session_id', 'type': 'STRING', 'not_null': False, 'comment': 'The MLflow trace session this reasoning was traced under — the join to the full span tree in the Agent Ledger'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': 'When the agent finished reasoning about this case'}])
reconcile_constraints(spark, catalog, 'gold', 'cdd_evidence_plans', {'chk_cdd_evidence_plans_cdd_trigger_type': "cdd_trigger_type IN ('onboarding', 'periodic_review', 'event_driven', 'screening_hit', 'alert', 'manual')", 'chk_cdd_evidence_plans_sufficiency': "sufficiency IS NULL OR sufficiency IN ('sufficient', 'need_more', 'ambiguous')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.cdd_dispositions`  (EVENT · writer: kyc)
# MAGIC 
# MAGIC Reviewer dispositions of CDD/EDD decisions (AMLR/AMLD6) — a human's judgement of a machine verdict; append-only events, the latest disposition per cdd_record is its current human outcome. The machine verdict on cdd_records stays immutable (rule 7 machine/human split): the verdict is one event by the agent, the disposition a separate event by a person. Mirrors screening_dispositions, plus two decision-provenance columns (system_decision/human_decision). Dedup key (cdd_id, reviewed_at).

# COMMAND ----------

# create cdd_dispositions
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.gold.cdd_dispositions (
  disposition_id STRING NOT NULL COMMENT 'ULID',
  cdd_id STRING NOT NULL COMMENT 'The machine CDD verdict this human is disposing of',
  disposition_outcome STRING NOT NULL COMMENT 'concur = agree with the machine verdict; override = replace it (human_decision differs); reroute = send to another queue; request_info = send the case back to the agent for more diligence, because the evidence is not yet enough to decide on — distinct from reroute, which changes WHO decides on the evidence in hand; senior_approval = SMO sign-off (AMLR Art. 42, Item 4 PEP/EDD). Only concur/override/senior_approval conclude the review; the other two leave the case still owed a decision; one of: concur, override, reroute, request_info, senior_approval',
  system_decision STRING COMMENT 'The machine verdict as-found at disposition time (cdd_records.cdd_decision) — provenance',
  human_decision STRING COMMENT 'The human''s resulting verdict — provenance; equals system_decision on a concur, differs on an override',
  rationale STRING NOT NULL COMMENT 'Mandatory human rationale — a disposition is never recorded without a reason (AMLR/AMLD6); PII',
  reviewed_by STRING NOT NULL COMMENT 'The human sign-off — opaque identity string (no users table in the accelerator). The human disposition lives HERE, only here (rule 7)',
  reviewed_at TIMESTAMP NOT NULL,
  CONSTRAINT pk_cdd_dispositions PRIMARY KEY (disposition_id) NOT ENFORCED
)
COMMENT 'Reviewer dispositions of CDD/EDD decisions (AMLR/AMLD6) — a human''s judgement of a machine verdict; append-only events, the latest disposition per cdd_record is its current human outcome. The machine verdict on cdd_records stays immutable (rule 7 machine/human split): the verdict is one event by the agent, the disposition a separate event by a person. Mirrors screening_dispositions, plus two decision-provenance columns (system_decision/human_decision). Dedup key (cdd_id, reviewed_at). [EVENT: append-only, never UPDATE. Writer: kyc. Readers: investigations, reporting]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'gold', 'cdd_dispositions', [{'name': 'disposition_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'cdd_id', 'type': 'STRING', 'not_null': True, 'comment': 'The machine CDD verdict this human is disposing of'}, {'name': 'disposition_outcome', 'type': 'STRING', 'not_null': True, 'comment': 'concur = agree with the machine verdict; override = replace it (human_decision differs); reroute = send to another queue; request_info = send the case back to the agent for more diligence, because the evidence is not yet enough to decide on — distinct from reroute, which changes WHO decides on the evidence in hand; senior_approval = SMO sign-off (AMLR Art. 42, Item 4 PEP/EDD). Only concur/override/senior_approval conclude the review; the other two leave the case still owed a decision; one of: concur, override, reroute, request_info, senior_approval'}, {'name': 'system_decision', 'type': 'STRING', 'not_null': False, 'comment': 'The machine verdict as-found at disposition time (cdd_records.cdd_decision) — provenance'}, {'name': 'human_decision', 'type': 'STRING', 'not_null': False, 'comment': "The human's resulting verdict — provenance; equals system_decision on a concur, differs on an override"}, {'name': 'rationale', 'type': 'STRING', 'not_null': True, 'comment': 'Mandatory human rationale — a disposition is never recorded without a reason (AMLR/AMLD6); PII'}, {'name': 'reviewed_by', 'type': 'STRING', 'not_null': True, 'comment': 'The human sign-off — opaque identity string (no users table in the accelerator). The human disposition lives HERE, only here (rule 7)'}, {'name': 'reviewed_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
reconcile_constraints(spark, catalog, 'gold', 'cdd_dispositions', {'chk_cdd_dispositions_disposition_outcome': "disposition_outcome IN ('concur', 'override', 'reroute', 'request_info', 'senior_approval')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.customer_risk_profiles`  (EVENT · writer: risk_engine)
# MAGIC 
# MAGIC APPEND-ONLY score history. Sole writer is the Risk Engine — modules invoke it, never insert here. Each row pins the score recipe (scoring model + risk-factor configuration + country-risk version) AND snapshots the current-state inputs it scored (segment, nationalities, residence country, product risk, PEP status) — so the score is fully reproducible and perpetual-KYC diffs current customer state against this baseline; the accelerator never reconstructs customer or product attributes by timestamp. Dedup key (customer_id, scored_at).

# COMMAND ----------

# create customer_risk_profiles
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.gold.customer_risk_profiles (
  risk_profile_id STRING NOT NULL COMMENT 'ULID',
  customer_id STRING NOT NULL,
  risk_score DECIMAL(3,2) NOT NULL COMMENT 'Residual risk, 1.00-4.00',
  risk_classification STRING NOT NULL COMMENT 'AMLA RTS four tiers: <1.75 low, 1.75-2.49 medium, 2.50-3.24 substantial, >=3.25 high (drives SDD/CDD/EDD intensity); one of: low, medium, substantial, high',
  inherent_risk DECIMAL(3,2) NOT NULL COMMENT 'Risk before controls — AMLA RTS step 1, composite over customer/product/channel/geography',
  controls_quality DECIMAL(3,2) NOT NULL COMMENT 'Effectiveness of AML/CFT controls applied at score time — AMLA RTS step 2; the value from the pinned controls_quality_version (a single calibrated baseline in v1, seven-category composite later)',
  residual_risk DECIMAL(3,2) NOT NULL COMMENT 'AMLA RTS step 3: if controls >= inherent then inherent, else (inherent + controls) / 2',
  scoring_model_version STRING NOT NULL COMMENT 'ML scoring model version — part of the score recipe, like risk_factors_version',
  scoring_role STRING NOT NULL COMMENT 'champion = the official score consumers act on (v_customers_current reads champion only); challenger = a shadow score written for A/B comparison against the champion on the same customer, never acted on until promoted; one of: champion, challenger',
  risk_factors_version STRING NOT NULL COMMENT 'The exact risk-factor configuration version the engine loaded — pinned fact, not derived from timestamps',
  risk_category_weights_version STRING NOT NULL COMMENT 'The exact inter-category weight set applied (how customer/product/channel/geography combine into the composite) — versioned config the compliance function owns, pinned like the factor weights',
  controls_quality_version STRING NOT NULL COMMENT 'The exact controls-quality version applied — pins step-2 so the residual stays reproducible after the baseline is re-tuned',
  country_risk_id STRING COMMENT 'The exact country-risk classification version applied — pins the country tier, reproducible after re-tuning',
  score_completeness DECIMAL(4,3) COMMENT 'Fraction (0-1) of the inherent-risk model''s category weight that was actually OBSERVED for this customer at score time — a data-coverage signal so downstream CDD can treat a thin-file score (e.g. a prospect with only geography) differently from a fully-observed one. 1.000 = every category had at least one factor with data',
  segment_scored STRING COMMENT 'Segment at score time — snapshot of the collapsed customers input; one of: retail_sme, wealth, corporate',
  nationalities_scored ARRAY<STRING> COMMENT 'Nationalities at score time — geography input and a perpetual-KYC change-detection baseline; PII',
  country_of_residence_scored STRING COMMENT 'Residence (persons) or creation (entities) country at score time — the geographic risk input applied',
  product_risk_scored DECIMAL(3,2) COMMENT 'Inherent product risk applied at score time, from the onboarding application (requested product); no products reference table — the value is snapshotted here, not joined',
  pep_status_scored STRING COMMENT 'PEP exposure at score time — a top inherent-risk driver and a perpetual-KYC re-trigger; one of: none, pep, family_member, close_associate',
  channel_scored STRING COMMENT 'Delivery channel at score time — the AMLR Art. 10(2) channel input applied. Nullable + added after the five sibling snapshots: rows scored before this column existed carry NULL, which is why a BWRA aggregated over a pre-backfill population sets channel_decomposable=false rather than fabricating a channel distribution (see governance.bwra_assessments)',
  score_trigger_type STRING NOT NULL COMMENT 'What prompted this (re)score; one of: onboarding, screening_hit, alert, case_outcome, periodic_review, manual',
  trigger_screening_id STRING COMMENT 'The exact screening hit, when score_trigger_type = screening_hit',
  trigger_alert_id STRING COMMENT 'The exact alert, when score_trigger_type = alert',
  trigger_case_id STRING COMMENT 'The exact case, when score_trigger_type = case_outcome',
  rescore_reason STRING COMMENT 'Human-readable reason for the (re)score',
  previous_risk_profile_id STRING COMMENT 'Linkage to prior score',
  scored_at TIMESTAMP NOT NULL,
  CONSTRAINT pk_customer_risk_profiles PRIMARY KEY (risk_profile_id) NOT ENFORCED
)
COMMENT 'APPEND-ONLY score history. Sole writer is the Risk Engine — modules invoke it, never insert here. Each row pins the score recipe (scoring model + risk-factor configuration + country-risk version) AND snapshots the current-state inputs it scored (segment, nationalities, residence country, product risk, PEP status) — so the score is fully reproducible and perpetual-KYC diffs current customer state against this baseline; the accelerator never reconstructs customer or product attributes by timestamp. Dedup key (customer_id, scored_at). [EVENT: append-only, never UPDATE. Writer: risk_engine. Readers: kyc, screening, monitoring, investigations]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'gold', 'customer_risk_profiles', [{'name': 'risk_profile_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'risk_score', 'type': 'DECIMAL(3,2)', 'not_null': True, 'comment': 'Residual risk, 1.00-4.00'}, {'name': 'risk_classification', 'type': 'STRING', 'not_null': True, 'comment': 'AMLA RTS four tiers: <1.75 low, 1.75-2.49 medium, 2.50-3.24 substantial, >=3.25 high (drives SDD/CDD/EDD intensity); one of: low, medium, substantial, high'}, {'name': 'inherent_risk', 'type': 'DECIMAL(3,2)', 'not_null': True, 'comment': 'Risk before controls — AMLA RTS step 1, composite over customer/product/channel/geography'}, {'name': 'controls_quality', 'type': 'DECIMAL(3,2)', 'not_null': True, 'comment': 'Effectiveness of AML/CFT controls applied at score time — AMLA RTS step 2; the value from the pinned controls_quality_version (a single calibrated baseline in v1, seven-category composite later)'}, {'name': 'residual_risk', 'type': 'DECIMAL(3,2)', 'not_null': True, 'comment': 'AMLA RTS step 3: if controls >= inherent then inherent, else (inherent + controls) / 2'}, {'name': 'scoring_model_version', 'type': 'STRING', 'not_null': True, 'comment': 'ML scoring model version — part of the score recipe, like risk_factors_version'}, {'name': 'scoring_role', 'type': 'STRING', 'not_null': True, 'comment': 'champion = the official score consumers act on (v_customers_current reads champion only); challenger = a shadow score written for A/B comparison against the champion on the same customer, never acted on until promoted; one of: champion, challenger'}, {'name': 'risk_factors_version', 'type': 'STRING', 'not_null': True, 'comment': 'The exact risk-factor configuration version the engine loaded — pinned fact, not derived from timestamps'}, {'name': 'risk_category_weights_version', 'type': 'STRING', 'not_null': True, 'comment': 'The exact inter-category weight set applied (how customer/product/channel/geography combine into the composite) — versioned config the compliance function owns, pinned like the factor weights'}, {'name': 'controls_quality_version', 'type': 'STRING', 'not_null': True, 'comment': 'The exact controls-quality version applied — pins step-2 so the residual stays reproducible after the baseline is re-tuned'}, {'name': 'country_risk_id', 'type': 'STRING', 'not_null': False, 'comment': 'The exact country-risk classification version applied — pins the country tier, reproducible after re-tuning'}, {'name': 'score_completeness', 'type': 'DECIMAL(4,3)', 'not_null': False, 'comment': "Fraction (0-1) of the inherent-risk model's category weight that was actually OBSERVED for this customer at score time — a data-coverage signal so downstream CDD can treat a thin-file score (e.g. a prospect with only geography) differently from a fully-observed one. 1.000 = every category had at least one factor with data"}, {'name': 'segment_scored', 'type': 'STRING', 'not_null': False, 'comment': 'Segment at score time — snapshot of the collapsed customers input; one of: retail_sme, wealth, corporate'}, {'name': 'nationalities_scored', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'Nationalities at score time — geography input and a perpetual-KYC change-detection baseline; PII'}, {'name': 'country_of_residence_scored', 'type': 'STRING', 'not_null': False, 'comment': 'Residence (persons) or creation (entities) country at score time — the geographic risk input applied'}, {'name': 'product_risk_scored', 'type': 'DECIMAL(3,2)', 'not_null': False, 'comment': 'Inherent product risk applied at score time, from the onboarding application (requested product); no products reference table — the value is snapshotted here, not joined'}, {'name': 'pep_status_scored', 'type': 'STRING', 'not_null': False, 'comment': 'PEP exposure at score time — a top inherent-risk driver and a perpetual-KYC re-trigger; one of: none, pep, family_member, close_associate'}, {'name': 'channel_scored', 'type': 'STRING', 'not_null': False, 'comment': 'Delivery channel at score time — the AMLR Art. 10(2) channel input applied. Nullable + added after the five sibling snapshots: rows scored before this column existed carry NULL, which is why a BWRA aggregated over a pre-backfill population sets channel_decomposable=false rather than fabricating a channel distribution (see governance.bwra_assessments)'}, {'name': 'score_trigger_type', 'type': 'STRING', 'not_null': True, 'comment': 'What prompted this (re)score; one of: onboarding, screening_hit, alert, case_outcome, periodic_review, manual'}, {'name': 'trigger_screening_id', 'type': 'STRING', 'not_null': False, 'comment': 'The exact screening hit, when score_trigger_type = screening_hit'}, {'name': 'trigger_alert_id', 'type': 'STRING', 'not_null': False, 'comment': 'The exact alert, when score_trigger_type = alert'}, {'name': 'trigger_case_id', 'type': 'STRING', 'not_null': False, 'comment': 'The exact case, when score_trigger_type = case_outcome'}, {'name': 'rescore_reason', 'type': 'STRING', 'not_null': False, 'comment': 'Human-readable reason for the (re)score'}, {'name': 'previous_risk_profile_id', 'type': 'STRING', 'not_null': False, 'comment': 'Linkage to prior score'}, {'name': 'scored_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
reconcile_constraints(spark, catalog, 'gold', 'customer_risk_profiles', {'chk_customer_risk_profiles_risk_classification': "risk_classification IN ('low', 'medium', 'substantial', 'high')", 'chk_customer_risk_profiles_scoring_role': "scoring_role IN ('champion', 'challenger')", 'chk_customer_risk_profiles_segment_scored': "segment_scored IS NULL OR segment_scored IN ('retail_sme', 'wealth', 'corporate')", 'chk_customer_risk_profiles_pep_status_scored': "pep_status_scored IS NULL OR pep_status_scored IN ('none', 'pep', 'family_member', 'close_associate')", 'chk_customer_risk_profiles_score_trigger_type': "score_trigger_type IN ('onboarding', 'screening_hit', 'alert', 'case_outcome', 'periodic_review', 'manual')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.sanctions_list_versions`  (REFERENCE_EFFECTIVE · writer: integration)
# MAGIC 
# MAGIC Sanctions-list publications as first-class rows (header/lines split, same pattern as risk_factor_versions) — a list version is published and activated AS A WHOLE. published_at→activated_at computes the targeted-financial-sanctions (TFS) implementation-speed metric in hours.

# COMMAND ----------

# create sanctions_list_versions
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.silver.sanctions_list_versions (
  list_version STRING NOT NULL COMMENT 'Globally unique, source-prefixed — e.g. eu-2026-07-15',
  list_source STRING NOT NULL COMMENT 'one of: eu, un, ofac',
  published_at TIMESTAMP NOT NULL COMMENT 'When the authority published this version',
  activated_at TIMESTAMP COMMENT 'When screening went live on it — TFS-speed = activated_at - published_at',
  effective_from TIMESTAMP NOT NULL,
  effective_to TIMESTAMP COMMENT 'NULL = current version of this source''s list',
  CONSTRAINT pk_sanctions_list_versions PRIMARY KEY (list_version) NOT ENFORCED
)
COMMENT 'Sanctions-list publications as first-class rows (header/lines split, same pattern as risk_factor_versions) — a list version is published and activated AS A WHOLE. published_at→activated_at computes the targeted-financial-sanctions (TFS) implementation-speed metric in hours. [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: integration. Readers: screening]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'silver', 'sanctions_list_versions', [{'name': 'list_version', 'type': 'STRING', 'not_null': True, 'comment': 'Globally unique, source-prefixed — e.g. eu-2026-07-15'}, {'name': 'list_source', 'type': 'STRING', 'not_null': True, 'comment': 'one of: eu, un, ofac'}, {'name': 'published_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': 'When the authority published this version'}, {'name': 'activated_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When screening went live on it — TFS-speed = activated_at - published_at'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': "NULL = current version of this source's list"}])
reconcile_constraints(spark, catalog, 'silver', 'sanctions_list_versions', {'chk_sanctions_list_versions_list_source': "list_source IN ('eu', 'un', 'ofac')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.sanctions_lists`  (REFERENCE · writer: integration)
# MAGIC 
# MAGIC Consolidated sanctions entries (EU, UN, OFAC) — one row per designated party PER LIST VERSION; publication metadata lives on the version header. Dedup key (list_version, designated_name).

# COMMAND ----------

# create sanctions_lists
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.silver.sanctions_lists (
  entry_id STRING NOT NULL COMMENT 'ULID',
  list_version STRING NOT NULL COMMENT 'The publication this entry belongs to',
  entity_type STRING NOT NULL COMMENT 'Whether the designated party is a natural person or an organisation — disambiguates name matching (a person-vs-org name collision is not a hit) and selects which identity fields apply (SCR-003); one of: person, organisation',
  designated_name STRING NOT NULL COMMENT 'Name of the sanctioned person or organisation as designated on the list; PII',
  aliases ARRAY<STRING> COMMENT 'Known aliases as designated on the list; PII',
  date_of_birth DATE COMMENT 'Date of birth for person entries (NULL for organisations) — a secondary matching key that separates a true hit from a common-name false positive (SCR-003/004); PII',
  nationalities ARRAY<STRING> COMMENT 'ISO 3166-1 alpha-2 codes designated on the list — secondary matching key; plural because a designated party may hold several; PII',
  sanctions_program STRING COMMENT 'The sanctions regime/programme the designation falls under (e.g. the EU regulation number, UN resolution, OFAC programme code) — the structured provenance behind designation_reason',
  designation_date DATE COMMENT 'When the authority designated the party (not when we ingested it)',
  designation_reason STRING COMMENT 'Authority''s stated ground for the designation',
  CONSTRAINT pk_sanctions_lists PRIMARY KEY (entry_id) NOT ENFORCED
)
COMMENT 'Consolidated sanctions entries (EU, UN, OFAC) — one row per designated party PER LIST VERSION; publication metadata lives on the version header. Dedup key (list_version, designated_name). [REFERENCE: static reference data. Writer: integration. Readers: screening]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'silver', 'sanctions_lists', [{'name': 'entry_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'list_version', 'type': 'STRING', 'not_null': True, 'comment': 'The publication this entry belongs to'}, {'name': 'entity_type', 'type': 'STRING', 'not_null': True, 'comment': 'Whether the designated party is a natural person or an organisation — disambiguates name matching (a person-vs-org name collision is not a hit) and selects which identity fields apply (SCR-003); one of: person, organisation'}, {'name': 'designated_name', 'type': 'STRING', 'not_null': True, 'comment': 'Name of the sanctioned person or organisation as designated on the list; PII'}, {'name': 'aliases', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'Known aliases as designated on the list; PII'}, {'name': 'date_of_birth', 'type': 'DATE', 'not_null': False, 'comment': 'Date of birth for person entries (NULL for organisations) — a secondary matching key that separates a true hit from a common-name false positive (SCR-003/004); PII'}, {'name': 'nationalities', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'ISO 3166-1 alpha-2 codes designated on the list — secondary matching key; plural because a designated party may hold several; PII'}, {'name': 'sanctions_program', 'type': 'STRING', 'not_null': False, 'comment': 'The sanctions regime/programme the designation falls under (e.g. the EU regulation number, UN resolution, OFAC programme code) — the structured provenance behind designation_reason'}, {'name': 'designation_date', 'type': 'DATE', 'not_null': False, 'comment': 'When the authority designated the party (not when we ingested it)'}, {'name': 'designation_reason', 'type': 'STRING', 'not_null': False, 'comment': "Authority's stated ground for the designation"}])
reconcile_constraints(spark, catalog, 'silver', 'sanctions_lists', {'chk_sanctions_lists_entity_type': "entity_type IN ('person', 'organisation')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.pep_lists`  (REFERENCE_EFFECTIVE · writer: integration)
# MAGIC 
# MAGIC PEP entries incl. family members and close associates (AMLR Art. 46). pep_entry_id is the stable business key for a person across versions (a PEP going current→former is a new version of the SAME entry); relative linkage uses the business key so it survives re-versioning of either side.
# MAGIC 
# MAGIC **Business-key references:** business-key reference: pep_lists.linked_pep_entry_id -> silver.pep_lists.pep_entry_id (join via the _current view)

# COMMAND ----------

# create pep_lists
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.silver.pep_lists (
  pep_entry_version_id STRING NOT NULL COMMENT 'Unique version-row key (prefixed UUID, e.g. PEPV-OS-<hex> for OpenSanctions entries, PEPV-<hex> for seed/commercial feeds)',
  pep_entry_id STRING NOT NULL COMMENT 'Stable business key for the person; unique among effective_to IS NULL rows',
  entry_name STRING NOT NULL COMMENT 'Name of the PEP, family member, or close associate; PII',
  aliases ARRAY<STRING> COMMENT 'Known aliases / alternative spellings — alias matching parity with sanctions_lists (SCR-003); PII',
  date_of_birth DATE COMMENT 'Date of birth where available — secondary matching key to separate a true PEP hit from a common-name false positive (SCR-003/004); PII',
  public_function STRING COMMENT 'Prominent public function held (AMLR Art. 2(1)(34)) — e.g. head of state, minister, MP, supreme-court judge, central-bank board member',
  jurisdiction STRING COMMENT 'Country of the public function held',
  public_function_start_date DATE COMMENT 'When the person took the public office',
  public_function_end_date DATE COMMENT 'Former-PEP decay period runs from here (AMLR Art. 45, min 12 months)',
  pep_status STRING NOT NULL COMMENT 'Whether the public function is currently held or former; one of: current, former',
  entry_type STRING NOT NULL COMMENT 'family_member and close_associate must be screened like the PEP themselves (AMLR Art. 46); one of: pep, family_member, close_associate',
  linked_pep_entry_id STRING COMMENT 'For family/associates: business key of the PEP they relate to',
  effective_from TIMESTAMP NOT NULL,
  effective_to TIMESTAMP COMMENT 'NULL = current version',
  CONSTRAINT pk_pep_lists PRIMARY KEY (pep_entry_version_id) NOT ENFORCED
)
COMMENT 'PEP entries incl. family members and close associates (AMLR Art. 46). pep_entry_id is the stable business key for a person across versions (a PEP going current→former is a new version of the SAME entry); relative linkage uses the business key so it survives re-versioning of either side. [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: integration. Readers: screening]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'silver', 'pep_lists', [{'name': 'pep_entry_version_id', 'type': 'STRING', 'not_null': True, 'comment': 'Unique version-row key (prefixed UUID, e.g. PEPV-OS-<hex> for OpenSanctions entries, PEPV-<hex> for seed/commercial feeds)'}, {'name': 'pep_entry_id', 'type': 'STRING', 'not_null': True, 'comment': 'Stable business key for the person; unique among effective_to IS NULL rows'}, {'name': 'entry_name', 'type': 'STRING', 'not_null': True, 'comment': 'Name of the PEP, family member, or close associate; PII'}, {'name': 'aliases', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'Known aliases / alternative spellings — alias matching parity with sanctions_lists (SCR-003); PII'}, {'name': 'date_of_birth', 'type': 'DATE', 'not_null': False, 'comment': 'Date of birth where available — secondary matching key to separate a true PEP hit from a common-name false positive (SCR-003/004); PII'}, {'name': 'public_function', 'type': 'STRING', 'not_null': False, 'comment': 'Prominent public function held (AMLR Art. 2(1)(34)) — e.g. head of state, minister, MP, supreme-court judge, central-bank board member'}, {'name': 'jurisdiction', 'type': 'STRING', 'not_null': False, 'comment': 'Country of the public function held'}, {'name': 'public_function_start_date', 'type': 'DATE', 'not_null': False, 'comment': 'When the person took the public office'}, {'name': 'public_function_end_date', 'type': 'DATE', 'not_null': False, 'comment': 'Former-PEP decay period runs from here (AMLR Art. 45, min 12 months)'}, {'name': 'pep_status', 'type': 'STRING', 'not_null': True, 'comment': 'Whether the public function is currently held or former; one of: current, former'}, {'name': 'entry_type', 'type': 'STRING', 'not_null': True, 'comment': 'family_member and close_associate must be screened like the PEP themselves (AMLR Art. 46); one of: pep, family_member, close_associate'}, {'name': 'linked_pep_entry_id', 'type': 'STRING', 'not_null': False, 'comment': 'For family/associates: business key of the PEP they relate to'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = current version'}])
reconcile_constraints(spark, catalog, 'silver', 'pep_lists', {'chk_pep_lists_pep_status': "pep_status IN ('current', 'former')", 'chk_pep_lists_entry_type': "entry_type IN ('pep', 'family_member', 'close_associate')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.watchlists`  (REFERENCE_EFFECTIVE · writer: integration)
# MAGIC 
# MAGIC Watchlist entries — internal and external — supplied by the bank as a list feed, same as sanctions_lists and pep_lists; the internal/external flag records provenance within the supplied feed, not a second writer. Effective-dated — additions and removals are audit-relevant facts (an entry removed from the watchlist is history, not a deleted row).

# COMMAND ----------

# create watchlists
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.silver.watchlists (
  watchlist_entry_version_id STRING NOT NULL COMMENT 'ULID. Version row key',
  watchlist_entry_id STRING NOT NULL COMMENT 'Stable business key for the watched party; unique among effective_to IS NULL rows',
  entry_name STRING NOT NULL COMMENT 'Name of the watched person or organisation; PII',
  aliases ARRAY<STRING> COMMENT 'Known aliases / alternative spellings — alias matching parity with sanctions_lists (SCR-003); PII',
  entry_type STRING COMMENT 'one of: internal, external',
  watch_reason STRING NOT NULL COMMENT 'Why the party is watched (or why the entry changed)',
  added_by STRING COMMENT 'Opaque identity string',
  effective_from TIMESTAMP NOT NULL,
  effective_to TIMESTAMP COMMENT 'NULL = currently watched (a removal closes the version without a successor)',
  CONSTRAINT pk_watchlists PRIMARY KEY (watchlist_entry_version_id) NOT ENFORCED
)
COMMENT 'Watchlist entries — internal and external — supplied by the bank as a list feed, same as sanctions_lists and pep_lists; the internal/external flag records provenance within the supplied feed, not a second writer. Effective-dated — additions and removals are audit-relevant facts (an entry removed from the watchlist is history, not a deleted row). [REFERENCE_EFFECTIVE: append-only versions, effective_from/to. Writer: integration. Readers: screening]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'silver', 'watchlists', [{'name': 'watchlist_entry_version_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID. Version row key'}, {'name': 'watchlist_entry_id', 'type': 'STRING', 'not_null': True, 'comment': 'Stable business key for the watched party; unique among effective_to IS NULL rows'}, {'name': 'entry_name', 'type': 'STRING', 'not_null': True, 'comment': 'Name of the watched person or organisation; PII'}, {'name': 'aliases', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'Known aliases / alternative spellings — alias matching parity with sanctions_lists (SCR-003); PII'}, {'name': 'entry_type', 'type': 'STRING', 'not_null': False, 'comment': 'one of: internal, external'}, {'name': 'watch_reason', 'type': 'STRING', 'not_null': True, 'comment': 'Why the party is watched (or why the entry changed)'}, {'name': 'added_by', 'type': 'STRING', 'not_null': False, 'comment': 'Opaque identity string'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = currently watched (a removal closes the version without a successor)'}])
reconcile_constraints(spark, catalog, 'silver', 'watchlists', {'chk_watchlists_entry_type': "entry_type IS NULL OR entry_type IN ('internal', 'external')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.adverse_media`  (EVENT · writer: integration)
# MAGIC 
# MAGIC Adverse-media articles about persons and organisations — the negative-news screening source. Dedup key (subject_name, url).

# COMMAND ----------

# create adverse_media
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.silver.adverse_media (
  article_id STRING NOT NULL COMMENT 'ULID',
  subject_name STRING NOT NULL COMMENT 'The person or organisation the article is about — the screening match target; PII',
  headline STRING NOT NULL COMMENT 'PII',
  publisher STRING COMMENT 'Publisher/outlet',
  published_date DATE,
  risk_category STRING COMMENT 'one of: fraud, money_laundering, corruption, sanctions_evasion, terrorism_financing, other',
  url STRING,
  CONSTRAINT pk_adverse_media PRIMARY KEY (article_id) NOT ENFORCED
)
COMMENT 'Adverse-media articles about persons and organisations — the negative-news screening source. Dedup key (subject_name, url). [EVENT: append-only, never UPDATE. Writer: integration. Readers: screening]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'silver', 'adverse_media', [{'name': 'article_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'subject_name', 'type': 'STRING', 'not_null': True, 'comment': 'The person or organisation the article is about — the screening match target; PII'}, {'name': 'headline', 'type': 'STRING', 'not_null': True, 'comment': 'PII'}, {'name': 'publisher', 'type': 'STRING', 'not_null': False, 'comment': 'Publisher/outlet'}, {'name': 'published_date', 'type': 'DATE', 'not_null': False, 'comment': ''}, {'name': 'risk_category', 'type': 'STRING', 'not_null': False, 'comment': 'one of: fraud, money_laundering, corruption, sanctions_evasion, terrorism_financing, other'}, {'name': 'url', 'type': 'STRING', 'not_null': False, 'comment': ''}])
reconcile_constraints(spark, catalog, 'silver', 'adverse_media', {'chk_adverse_media_risk_category': "risk_category IS NULL OR risk_category IN ('fraud', 'money_laundering', 'corruption', 'sanctions_evasion', 'terrorism_financing', 'other')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.screening_checks`  (EVENT · writer: screening, kyc)
# MAGIC 
# MAGIC Every screen, pass or hit — append-only; reviewer dispositions of hits are separate events in screening_dispositions. Dedup key (transaction_id|customer_id, list_type, screened_against_version, screened_at).

# COMMAND ----------

# create screening_checks
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.gold.screening_checks (
  screening_id STRING NOT NULL COMMENT 'ULID',
  customer_id STRING COMMENT 'NULL only on transaction screens where the party is not a customer',
  transaction_id STRING COMMENT 'NULL on onboarding/batch customer screens',
  list_type STRING NOT NULL COMMENT 'Which screening check produced this result; one of: sanctions, pep, watchlist, adverse_media, country, shell_institution, fraud',
  screened_against_version STRING COMMENT 'What produced the verdict, per list_type: sanctions = sanctions_list_versions.list_version; fraud = fraud-model version; NULL for pep/watchlist/adverse_media/country/shell_institution where matched_entry_id pins the exact version row',
  matched_entry_id STRING COMMENT 'The exact entry the hit matched, per list_type: sanctions_lists.entry_id / pep_lists.pep_entry_version_id / watchlists.watchlist_entry_version_id / adverse_media.article_id / country = country_risk.country_risk_id / shell_institution = financial_institutions.financial_institution_id (the correspondent institution that matched); NULL for no_match and for fraud checks',
  match_score DECIMAL(5,4) COMMENT '0-1 fuzzy-match confidence',
  match_status STRING NOT NULL COMMENT 'A reviewer''s disposition of a hit (cleared/whitelisted) is a later event in screening_dispositions; one of: no_match, hit',
  screening_verdict STRING COMMENT 'The suite''s recommendation to the bank for transaction screens: pass = execute, hold = do not execute pending review (AMLR Art. 71); NULL on customer screens. Execution and holds are the bank''s own systems of record; one of: pass, hold',
  screened_at TIMESTAMP NOT NULL,
  CONSTRAINT pk_screening_checks PRIMARY KEY (screening_id) NOT ENFORCED
)
CLUSTER BY (screened_at, customer_id)
COMMENT 'Every screen, pass or hit — append-only; reviewer dispositions of hits are separate events in screening_dispositions. Dedup key (transaction_id|customer_id, list_type, screened_against_version, screened_at). [EVENT: append-only, never UPDATE. Writer: screening, kyc. Readers: investigations, risk_engine, reporting]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'gold', 'screening_checks', [{'name': 'screening_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': False, 'comment': 'NULL only on transaction screens where the party is not a customer'}, {'name': 'transaction_id', 'type': 'STRING', 'not_null': False, 'comment': 'NULL on onboarding/batch customer screens'}, {'name': 'list_type', 'type': 'STRING', 'not_null': True, 'comment': 'Which screening check produced this result; one of: sanctions, pep, watchlist, adverse_media, country, shell_institution, fraud'}, {'name': 'screened_against_version', 'type': 'STRING', 'not_null': False, 'comment': 'What produced the verdict, per list_type: sanctions = sanctions_list_versions.list_version; fraud = fraud-model version; NULL for pep/watchlist/adverse_media/country/shell_institution where matched_entry_id pins the exact version row'}, {'name': 'matched_entry_id', 'type': 'STRING', 'not_null': False, 'comment': 'The exact entry the hit matched, per list_type: sanctions_lists.entry_id / pep_lists.pep_entry_version_id / watchlists.watchlist_entry_version_id / adverse_media.article_id / country = country_risk.country_risk_id / shell_institution = financial_institutions.financial_institution_id (the correspondent institution that matched); NULL for no_match and for fraud checks'}, {'name': 'match_score', 'type': 'DECIMAL(5,4)', 'not_null': False, 'comment': '0-1 fuzzy-match confidence'}, {'name': 'match_status', 'type': 'STRING', 'not_null': True, 'comment': "A reviewer's disposition of a hit (cleared/whitelisted) is a later event in screening_dispositions; one of: no_match, hit"}, {'name': 'screening_verdict', 'type': 'STRING', 'not_null': False, 'comment': "The suite's recommendation to the bank for transaction screens: pass = execute, hold = do not execute pending review (AMLR Art. 71); NULL on customer screens. Execution and holds are the bank's own systems of record; one of: pass, hold"}, {'name': 'screened_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
reconcile_constraints(spark, catalog, 'gold', 'screening_checks', {'chk_screening_checks_list_type': "list_type IN ('sanctions', 'pep', 'watchlist', 'adverse_media', 'country', 'shell_institution', 'fraud')", 'chk_screening_checks_match_status': "match_status IN ('no_match', 'hit')", 'chk_screening_checks_screening_verdict': "screening_verdict IS NULL OR screening_verdict IN ('pass', 'hold')", 'chk_screening_checks_subject_present': 'customer_id IS NOT NULL OR transaction_id IS NOT NULL'})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.transactions`  (EVENT · writer: integration)
# MAGIC 
# MAGIC Transaction events as booked and delivered by the bank — append-only, never updated (this table is the screening pipeline's streaming source; no state column may ever be added to it). The suite's verdict per screen lives in screening_checks.screening_verdict; execution and holds are the bank's own systems. Dedup key transaction_id (source-assigned).

# COMMAND ----------

# create transactions
spark.sql("""
CREATE TABLE IF NOT EXISTS {catalog}.silver.transactions (
  transaction_id STRING NOT NULL COMMENT 'ULID',
  customer_id STRING NOT NULL COMMENT 'The customer this transaction belongs to — screening resolves transaction → customer directly',
  transaction_type STRING NOT NULL COMMENT 'one of: sepa, swift, domestic, card, crypto, cash',
  amount DECIMAL(18,2) NOT NULL COMMENT 'DECIMAL, never FLOAT — threshold logic breaks under binary float',
  currency STRING NOT NULL COMMENT 'ISO 4217',
  originator_name STRING COMMENT 'Originator party name — Transfer of Funds Regulation (TFR) AMLR Arts. 4-5; maps to ISO 20022 Dbtr; PII',
  beneficiary_name STRING COMMENT 'Beneficiary party name (TFR AMLR Arts. 4-5); maps to ISO 20022 Cdtr; PII',
  originator_country STRING COMMENT 'ISO 3166-1 alpha-2',
  beneficiary_country STRING COMMENT 'ISO 3166-1 alpha-2',
  transaction_channel STRING COMMENT 'one of: online, branch, atm, api',
  event_ts TIMESTAMP NOT NULL,
  CONSTRAINT pk_transactions PRIMARY KEY (transaction_id) NOT ENFORCED
)
CLUSTER BY (event_ts, customer_id)
COMMENT 'Transaction events as booked and delivered by the bank — append-only, never updated (this table is the screening pipeline''s streaming source; no state column may ever be added to it). The suite''s verdict per screen lives in screening_checks.screening_verdict; execution and holds are the bank''s own systems. Dedup key transaction_id (source-assigned). [EVENT: append-only, never UPDATE. Writer: integration. Readers: screening, monitoring, investigations]'
TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
""".replace("{catalog}", catalog))
reconcile_table(spark, catalog, 'silver', 'transactions', [{'name': 'transaction_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': 'The customer this transaction belongs to — screening resolves transaction → customer directly'}, {'name': 'transaction_type', 'type': 'STRING', 'not_null': True, 'comment': 'one of: sepa, swift, domestic, card, crypto, cash'}, {'name': 'amount', 'type': 'DECIMAL(18,2)', 'not_null': True, 'comment': 'DECIMAL, never FLOAT — threshold logic breaks under binary float'}, {'name': 'currency', 'type': 'STRING', 'not_null': True, 'comment': 'ISO 4217'}, {'name': 'originator_name', 'type': 'STRING', 'not_null': False, 'comment': 'Originator party name — Transfer of Funds Regulation (TFR) AMLR Arts. 4-5; maps to ISO 20022 Dbtr; PII'}, {'name': 'beneficiary_name', 'type': 'STRING', 'not_null': False, 'comment': 'Beneficiary party name (TFR AMLR Arts. 4-5); maps to ISO 20022 Cdtr; PII'}, {'name': 'originator_country', 'type': 'STRING', 'not_null': False, 'comment': 'ISO 3166-1 alpha-2'}, {'name': 'beneficiary_country', 'type': 'STRING', 'not_null': False, 'comment': 'ISO 3166-1 alpha-2'}, {'name': 'transaction_channel', 'type': 'STRING', 'not_null': False, 'comment': 'one of: online, branch, atm, api'}, {'name': 'event_ts', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
reconcile_constraints(spark, catalog, 'silver', 'transactions', {'chk_transactions_transaction_type': "transaction_type IN ('sepa', 'swift', 'domestic', 'card', 'crypto', 'cash')", 'chk_transactions_transaction_channel': "transaction_channel IS NULL OR transaction_channel IN ('online', 'branch', 'atm', 'api')"})

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.alerts`  (STATE · writer: screening, monitoring, kyc)
# MAGIC 
# MAGIC System-generated alerts. Three writers by alert_type — all inserting through ONE shared create-alert routine (single code path, never per-module inserters); alert_status has a single writer (the alert's creator, for triage); case_id is cases-owned. The monotonic timestamps (created_at/triaged_at/closed_at) are the one-way lifecycle history.

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.cases`  (STATE · writer: investigations)
# MAGIC 
# MAGIC Investigation cases — case_status is the O(1) current value; every transition is a case_actions row carrying new_case_status. Alert membership is read from alerts.case_id.

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.typologies`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC 
# MAGIC Money-laundering / terrorist-financing typology definitions (smurfing, layering, round-tripping, trade-based laundering…). Effective-dated — detection rules and indicators are tuned over time, and an alert must be explainable against the definition in force when it fired. Suite ships defaults; the operating bank's compliance function calibrates them.

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.risk_factor_versions`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC 
# MAGIC Risk-factor configuration versions as first-class rows — a config set is published, takes effect, and is superseded AS A WHOLE. Every risk score pins the version it used (customer_risk_profiles.risk_factors_version FK). Suite ships default weights; the bank's compliance function calibrates and publishes new versions.

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.risk_factors`  (REFERENCE · writer: platform)
# MAGIC 
# MAGIC Configurable risk-factor weights (AMLA RTS Annex I) — one row per factor PER VERSION PER SEGMENT; validity is inherited from the version header (a set is in force as a whole, individual factors cannot have divergent windows). Segment-aware per KYC-010 — a factor may weigh differently by lane (e.g. ownership opacity weighs more for corporate than retail). Dedup key (risk_factors_version, segment, factor_name).

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.risk_category_weights`  (REFERENCE · writer: platform)
# MAGIC 
# MAGIC Inter-category weights (AMLA RTS step 1) — how the four inherent-risk categories (customer, product, channel, geography) combine into the composite inherent score. One row per category PER VERSION PER SEGMENT; validity inherited from the risk_factor_versions header (the whole risk methodology — factor weights AND category weights — is published and pinned as one version, so a score reproduces exactly). Segment-aware per KYC-010 — each lane weights the categories differently (e.g. geography dominant for retail, customer for wealth, product for corporate). Keeping this in config, not code, means the compliance function owns the WHOLE scoring tree, not just the within-category weights. Dedup key (risk_factors_version, segment, factor_category).

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.controls_quality`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC 
# MAGIC AMLA RTS step-2 controls-quality composite (1.00-4.00, lower means more effective controls), calculated from the seven governed component rows for this version. Effective-dated so every past residual score is reconstructable against the controls assessment in force when it was made (rules 6+8). The Risk Engine verifies the stored composite against its components and pins this exact version. One current row (effective_to IS NULL); resolved for reads via v_controls_quality_current.

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.controls_quality_components`  (REFERENCE · writer: platform)
# MAGIC 
# MAGIC Governed AMLA RTS step-2 control-domain assessment underlying a controls-quality version. Exactly seven rows per version; weights sum to 1.0000 and the weighted scores reproduce controls_quality.controls_quality_score. Dedup key (controls_quality_version, control_domain).

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.country_designations`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC 
# MAGIC EU high-risk third-country (AMLR Art. 29) and FATF grey/black list membership per country. Universal published facts, identical for every bank and slow-moving (revised a few times a year) — so the accelerator ships them as defaults and the bank maintains them, same lifecycle as the other reference methodology (writer=platform, filled by the config setup step, NOT the synthetic seed). Distinct from country_risk, which is the bank's risk-TIER judgement built on these facts. Effective-dated — "was this country FATF-listed when we screened?" must stay answerable. EXHAUSTIVE by contract — one current row per ISO 3166 country (validation asserts completeness); a missing country would silently drop a screening input (fail-open), so lookups here must always hit.

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.country_risk`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC 
# MAGIC Country risk TIER (AMLR Arts. 29-31 low/medium/high/prohibited) — the bank compliance function's own judgement, constrained by the published facts in country_designations. Suite ships defaults via the config setup step; the bank calibrates by publishing new versions. Effective-dated — "what was Iraq's tier when we scored?" must be answerable. The eu_listed_not_low invariant (an EU-listed country cannot be rated low) spans this table and country_designations, so it is enforced at runtime, not as a single-table CHECK.

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `reference.policies`  (REFERENCE_EFFECTIVE · writer: platform)
# MAGIC 
# MAGIC Compliance-checker policy versions, mirrored from the MLflow Prompt Registry. Business key (policy_type, policy_version); compliance_checks pins the exact policy_id row it enforced.

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `agent_ledger.agent_steps`  (EVENT · writer: agent_ledger)
# MAGIC 
# MAGIC Conceptual agentic steps extracted from MLflow trace spans via ai_query. Append-only; the extraction job inserts steps only for sessions not already processed (anti-join on session_id). One row per step per session.

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `agent_ledger.agent_summary`  (STATE · writer: agent_ledger)
# MAGIC 
# MAGIC One-paragraph use-case summary per agent trace for Vector Search embedding (the agent_summary_idx index is built on this table). MUTABLE — the extraction job UPDATEs status/retry_count as an IN_PROGRESS session is re-evaluated across runs. One row per session.

# COMMAND ----------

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

# COMMAND ----------

# MAGIC %md
# MAGIC ## `agent_ledger.agent_decisions`  (EVENT · writer: agent_ledger)
# MAGIC 
# MAGIC Deterministic decision events promoted from decision.* span attributes (no LLM). One row per decision event per session (agent recommendation = event_seq 1, human/QA overrides = 2+). Immutable — the extraction job MERGEs on (session_id, event_seq) and inserts only unmatched events, never updates. Dedup key (session_id, event_seq).

# COMMAND ----------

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
