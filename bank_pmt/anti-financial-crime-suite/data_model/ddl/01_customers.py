# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # customers — DDL
# MAGIC GENERATED from `contracts/01_customers.yaml` — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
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
# MAGIC ## `silver.customers`  (STATE · writer: integration)
# MAGIC
# MAGIC Customer SUPERTYPE — shared lifecycle only; person attributes live in customers_individuals, entity attributes in customers_legal_entities (1:1 subtype satellites, AMLR Art. 22(1)(a) vs 22(1)(b)). Integration point — the deploying institution's customer master feeds this table as current state. Decision-time attribute values are snapshotted on customer_risk_profiles, so past scores stay reproducible and perpetual-KYC change detection works without requiring versioned history from the source system.

# COMMAND ----------

if not selected_tables or 'customers' in selected_tables:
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
else:
    print('skipped table: customers')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.customers_individuals`  (STATE · writer: integration)
# MAGIC
# MAGIC Natural-person subtype satellite (1:1 with customers where customer_type='individual') — the AMLR Art. 22(1)(a) identification dataset. Integration point; current state fed by the source system. Exclusivity is asserted by validation — a customer has exactly one satellite, of the matching type; any wrong-type satellite row fails loud.

# COMMAND ----------

if not selected_tables or 'customers_individuals' in selected_tables:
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
else:
    print('skipped table: customers_individuals')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.customers_legal_entities`  (STATE · writer: integration)
# MAGIC
# MAGIC Legal-entity subtype satellite (1:1 with customers where customer_type='legal_entity') — the AMLR Art. 22(1)(b) identification dataset. Integration point; current state fed by the source system. Exclusivity is asserted by validation — a customer has exactly one satellite, of the matching type; any wrong-type satellite row fails loud.

# COMMAND ----------

if not selected_tables or 'customers_legal_entities' in selected_tables:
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
else:
    print('skipped table: customers_legal_entities')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.customer_identity_verifications`  (EVENT · writer: kyc)
# MAGIC
# MAGIC Identity verification attempts, one row per attempt (append-only; the latest attempt per document is the current outcome — same event pattern as beneficial_owner_verifications). Collected and verified per AMLR Arts. 20/22; retained per AMLR Art. 77. A customer with no rows is unverified. Dedup key (customer_id, document_id, verified_at).

# COMMAND ----------

if not selected_tables or 'customer_identity_verifications' in selected_tables:
    # create customer_identity_verifications
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.customer_identity_verifications (
      verification_id STRING NOT NULL COMMENT 'ULID',
      customer_id STRING NOT NULL,
      document_id STRING COMMENT 'The stored document copy this verification was performed against (AMLR Art. 77 requires retaining the copy); NULL for eIDAS electronic verification (AMLR Art. 22(6)(b)) where no document artifact exists',
      document_type STRING NOT NULL COMMENT 'one of: passport, national_id, residence_permit, corporate_registry',
      document_number STRING COMMENT 'PII',
      issuing_country STRING COMMENT 'ISO 3166-1 alpha-2',
      expiry_date DATE COMMENT 'Document expiry — an expired identity document is a perpetual-KYC refresh trigger',
      verification_outcome STRING NOT NULL COMMENT 'failed blocks onboarding progression (AMLR Art. 23: no relationship before verification); an unverified customer has no row (there is no pending value); one of: verified, failed',
      verification_source STRING COMMENT 'eidas = electronic identification per AMLR Art. 22(6)(b); one of: eidas, document_ai, manual',
      verification_model_version STRING COMMENT 'Identity-verification model that produced verification_score; NULL for manual/eidas',
      verification_score DECIMAL(5,4) COMMENT 'Liveness/face-match confidence from identity verification',
      verified_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_customer_identity_verifications PRIMARY KEY (verification_id) NOT ENFORCED
    )
    COMMENT 'Identity verification attempts, one row per attempt (append-only; the latest attempt per document is the current outcome — same event pattern as beneficial_owner_verifications). Collected and verified per AMLR Arts. 20/22; retained per AMLR Art. 77. A customer with no rows is unverified. Dedup key (customer_id, document_id, verified_at). [EVENT: append-only, never UPDATE. Writer: kyc. Readers: investigations, reporting]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'customer_identity_verifications', [{'name': 'verification_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'document_id', 'type': 'STRING', 'not_null': False, 'comment': 'The stored document copy this verification was performed against (AMLR Art. 77 requires retaining the copy); NULL for eIDAS electronic verification (AMLR Art. 22(6)(b)) where no document artifact exists'}, {'name': 'document_type', 'type': 'STRING', 'not_null': True, 'comment': 'one of: passport, national_id, residence_permit, corporate_registry'}, {'name': 'document_number', 'type': 'STRING', 'not_null': False, 'comment': 'PII'}, {'name': 'issuing_country', 'type': 'STRING', 'not_null': False, 'comment': 'ISO 3166-1 alpha-2'}, {'name': 'expiry_date', 'type': 'DATE', 'not_null': False, 'comment': 'Document expiry — an expired identity document is a perpetual-KYC refresh trigger'}, {'name': 'verification_outcome', 'type': 'STRING', 'not_null': True, 'comment': 'failed blocks onboarding progression (AMLR Art. 23: no relationship before verification); an unverified customer has no row (there is no pending value); one of: verified, failed'}, {'name': 'verification_source', 'type': 'STRING', 'not_null': False, 'comment': 'eidas = electronic identification per AMLR Art. 22(6)(b); one of: eidas, document_ai, manual'}, {'name': 'verification_model_version', 'type': 'STRING', 'not_null': False, 'comment': 'Identity-verification model that produced verification_score; NULL for manual/eidas'}, {'name': 'verification_score', 'type': 'DECIMAL(5,4)', 'not_null': False, 'comment': 'Liveness/face-match confidence from identity verification'}, {'name': 'verified_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'gold', 'customer_identity_verifications', {'chk_customer_identity_verifications_document_type': "document_type IN ('passport', 'national_id', 'residence_permit', 'corporate_registry')", 'chk_customer_identity_verifications_verification_outcome': "verification_outcome IN ('verified', 'failed')", 'chk_customer_identity_verifications_verification_source': "verification_source IS NULL OR verification_source IN ('eidas', 'document_ai', 'manual')"})
else:
    print('skipped table: customer_identity_verifications')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.customer_profiles`  (EVENT · writer: kyc)
# MAGIC
# MAGIC Purpose-and-nature declarations (AMLR Art. 25). Append-only — re-declarations are new rows; latest declared_at wins; dedup key (customer_id, declared_at). Module 3 behavioural-deviation baseline.

# COMMAND ----------

if not selected_tables or 'customer_profiles' in selected_tables:
    # create customer_profiles
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.customer_profiles (
      profile_id STRING NOT NULL COMMENT 'ULID',
      customer_id STRING NOT NULL,
      intended_purpose STRING NOT NULL COMMENT 'Why the customer wants the relationship (AMLR Art. 25) — e.g. salary account, business payments, savings',
      expected_transaction_pattern STRING COMMENT 'Free-text pattern description',
      expected_monthly_volume DECIMAL(18,2) COMMENT 'As declared by the customer, in declared_currency; EUR-normalize at comparison time (AMLR thresholds are EUR)',
      declared_currency STRING COMMENT 'ISO 4217 currency of the declared volume; required when expected_monthly_volume is set',
      source_of_funds_declared STRING COMMENT 'Customer-declared origin of the funds (e.g. salary, business income, inheritance) — verified separately in wealth/EDD lanes',
      declared_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_customer_profiles PRIMARY KEY (profile_id) NOT ENFORCED
    )
    COMMENT 'Purpose-and-nature declarations (AMLR Art. 25). Append-only — re-declarations are new rows; latest declared_at wins; dedup key (customer_id, declared_at). Module 3 behavioural-deviation baseline. [EVENT: append-only, never UPDATE. Writer: kyc. Readers: monitoring, risk_engine, investigations]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'customer_profiles', [{'name': 'profile_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'intended_purpose', 'type': 'STRING', 'not_null': True, 'comment': 'Why the customer wants the relationship (AMLR Art. 25) — e.g. salary account, business payments, savings'}, {'name': 'expected_transaction_pattern', 'type': 'STRING', 'not_null': False, 'comment': 'Free-text pattern description'}, {'name': 'expected_monthly_volume', 'type': 'DECIMAL(18,2)', 'not_null': False, 'comment': 'As declared by the customer, in declared_currency; EUR-normalize at comparison time (AMLR thresholds are EUR)'}, {'name': 'declared_currency', 'type': 'STRING', 'not_null': False, 'comment': 'ISO 4217 currency of the declared volume; required when expected_monthly_volume is set'}, {'name': 'source_of_funds_declared', 'type': 'STRING', 'not_null': False, 'comment': 'Customer-declared origin of the funds (e.g. salary, business income, inheritance) — verified separately in wealth/EDD lanes'}, {'name': 'declared_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
else:
    print('skipped table: customer_profiles')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.beneficial_owners`  (SCD2 · writer: kyc)
# MAGIC
# MAGIC Beneficial-owner records (AMLR Arts. 51-68), SCD2 — the ownership RELATIONSHIP and party attributes the accelerator determines during CDD; verification outcomes live in beneficial_owner_verifications (data-vs-verification split, same pattern as customer_identity_verifications). SCD2 because ownership attributes evolve in place (stake percentage, control type) and that history lives nowhere else. Register-discrepancy history (AMLR Art. 24) and perpetual-KYC change detection read the versions. Party attributes inline — non-customer beneficial owners are the normal case.

# COMMAND ----------

if not selected_tables or 'beneficial_owners' in selected_tables:
    # create beneficial_owners
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.beneficial_owners (
      beneficial_owner_version_id STRING NOT NULL COMMENT 'ULID. Version row key',
      beneficial_owner_id STRING NOT NULL COMMENT 'Stable business key for the beneficial-owner relationship',
      legal_entity_customer_id STRING NOT NULL COMMENT 'The legal-entity customer being owned',
      beneficial_owner_customer_id STRING COMMENT 'Set ONLY when the beneficial owner is also a customer',
      full_name STRING NOT NULL COMMENT 'PII',
      date_of_birth DATE COMMENT 'PII',
      nationalities ARRAY<STRING> COMMENT 'ALL nationalities, ISO 3166-1 alpha-2 — beneficial owners are natural persons, same AMLR Art. 22 logic as customers_individuals; PII',
      ownership_percentage DECIMAL(5,2) COMMENT '0-100; 25.00 default threshold, configurable to 15.00',
      control_type STRING NOT NULL COMMENT 'direct = own shareholding; indirect = held through intermediate entities, computed by multiplying stakes along the ownership chain (AMLR Arts. 51-68); one of: direct, indirect',
      control_via_other_means BOOLEAN COMMENT 'AMLR Art. 53 control limb — this UBO qualifies by control by other means (e.g. voting/veto rights), not by a stake >= threshold. When true, ownership_percentage may be below threshold or absent',
      is_senior_managing_official BOOLEAN COMMENT 'AMLR Art. 22(2) fallback — identified as the senior managing official BECAUSE no natural person met the ownership (AMLR Art. 52) or control (AMLR Art. 53) limbs. Exactly one basis is truthful per resolved row: stake >= threshold, OR control_via_other_means, OR is_senior_managing_official',
      relationship_source STRING COMMENT 'Where the ownership relationship was learned — same universe as beneficial_owner_verifications.verification_method; one of: customer_declaration, public_register, central_register, reliable_source',
      effective_from TIMESTAMP NOT NULL,
      effective_to TIMESTAMP COMMENT 'NULL = current version',
      CONSTRAINT pk_beneficial_owners PRIMARY KEY (beneficial_owner_version_id) NOT ENFORCED
    )
    COMMENT 'Beneficial-owner records (AMLR Arts. 51-68), SCD2 — the ownership RELATIONSHIP and party attributes the accelerator determines during CDD; verification outcomes live in beneficial_owner_verifications (data-vs-verification split, same pattern as customer_identity_verifications). SCD2 because ownership attributes evolve in place (stake percentage, control type) and that history lives nowhere else. Register-discrepancy history (AMLR Art. 24) and perpetual-KYC change detection read the versions. Party attributes inline — non-customer beneficial owners are the normal case. [SCD2: versioned history; every change closes the version and inserts a new one; join via the _current view. Writer: kyc. Readers: screening, investigations, risk_engine]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'beneficial_owners', [{'name': 'beneficial_owner_version_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID. Version row key'}, {'name': 'beneficial_owner_id', 'type': 'STRING', 'not_null': True, 'comment': 'Stable business key for the beneficial-owner relationship'}, {'name': 'legal_entity_customer_id', 'type': 'STRING', 'not_null': True, 'comment': 'The legal-entity customer being owned'}, {'name': 'beneficial_owner_customer_id', 'type': 'STRING', 'not_null': False, 'comment': 'Set ONLY when the beneficial owner is also a customer'}, {'name': 'full_name', 'type': 'STRING', 'not_null': True, 'comment': 'PII'}, {'name': 'date_of_birth', 'type': 'DATE', 'not_null': False, 'comment': 'PII'}, {'name': 'nationalities', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'ALL nationalities, ISO 3166-1 alpha-2 — beneficial owners are natural persons, same AMLR Art. 22 logic as customers_individuals; PII'}, {'name': 'ownership_percentage', 'type': 'DECIMAL(5,2)', 'not_null': False, 'comment': '0-100; 25.00 default threshold, configurable to 15.00'}, {'name': 'control_type', 'type': 'STRING', 'not_null': True, 'comment': 'direct = own shareholding; indirect = held through intermediate entities, computed by multiplying stakes along the ownership chain (AMLR Arts. 51-68); one of: direct, indirect'}, {'name': 'control_via_other_means', 'type': 'BOOLEAN', 'not_null': False, 'comment': 'AMLR Art. 53 control limb — this UBO qualifies by control by other means (e.g. voting/veto rights), not by a stake >= threshold. When true, ownership_percentage may be below threshold or absent'}, {'name': 'is_senior_managing_official', 'type': 'BOOLEAN', 'not_null': False, 'comment': 'AMLR Art. 22(2) fallback — identified as the senior managing official BECAUSE no natural person met the ownership (AMLR Art. 52) or control (AMLR Art. 53) limbs. Exactly one basis is truthful per resolved row: stake >= threshold, OR control_via_other_means, OR is_senior_managing_official'}, {'name': 'relationship_source', 'type': 'STRING', 'not_null': False, 'comment': 'Where the ownership relationship was learned — same universe as beneficial_owner_verifications.verification_method; one of: customer_declaration, public_register, central_register, reliable_source'}, {'name': 'effective_from', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}, {'name': 'effective_to', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'NULL = current version'}])
    reconcile_constraints(spark, catalog, 'gold', 'beneficial_owners', {'chk_beneficial_owners_control_type': "control_type IN ('direct', 'indirect')", 'chk_beneficial_owners_relationship_source': "relationship_source IS NULL OR relationship_source IN ('customer_declaration', 'public_register', 'central_register', 'reliable_source')"})
else:
    print('skipped table: beneficial_owners')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.beneficial_owner_verifications`  (EVENT · writer: kyc)
# MAGIC
# MAGIC Verification attempts for beneficial owners (AMLR Art. 22(7) — reasonable measures via customer information, reliable sources, public registers, plus central-register consultation). Append-only; the current verification state of a beneficial owner is the latest event. Register mismatches recorded here feed AMLR Art. 24 discrepancy reporting. Dedup key (beneficial_owner_id, verified_at).
# MAGIC
# MAGIC **Business-key references:** business-key reference: beneficial_owner_verifications.beneficial_owner_id -> gold.beneficial_owners.beneficial_owner_id (join via the _current view)

# COMMAND ----------

if not selected_tables or 'beneficial_owner_verifications' in selected_tables:
    # create beneficial_owner_verifications
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.beneficial_owner_verifications (
      verification_id STRING NOT NULL COMMENT 'ULID',
      beneficial_owner_id STRING NOT NULL COMMENT 'Business key of the beneficial-owner relationship',
      verification_method STRING NOT NULL COMMENT 'AMLR Art. 22(7) method used; one of: customer_declaration, public_register, central_register, reliable_source',
      register_used STRING COMMENT 'Which register (e.g. KVK, central beneficial-ownership register) when method is register-based',
      verification_outcome STRING NOT NULL COMMENT 'discrepancy_found triggers AMLR Art. 24 register discrepancy reporting; one of: verified, failed, discrepancy_found',
      discrepancy_details STRING COMMENT 'Required when outcome is discrepancy_found; PII',
      verified_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_beneficial_owner_verifications PRIMARY KEY (verification_id) NOT ENFORCED
    )
    COMMENT 'Verification attempts for beneficial owners (AMLR Art. 22(7) — reasonable measures via customer information, reliable sources, public registers, plus central-register consultation). Append-only; the current verification state of a beneficial owner is the latest event. Register mismatches recorded here feed AMLR Art. 24 discrepancy reporting. Dedup key (beneficial_owner_id, verified_at). [EVENT: append-only, never UPDATE. Writer: kyc. Readers: investigations, reporting]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'beneficial_owner_verifications', [{'name': 'verification_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'beneficial_owner_id', 'type': 'STRING', 'not_null': True, 'comment': 'Business key of the beneficial-owner relationship'}, {'name': 'verification_method', 'type': 'STRING', 'not_null': True, 'comment': 'AMLR Art. 22(7) method used; one of: customer_declaration, public_register, central_register, reliable_source'}, {'name': 'register_used', 'type': 'STRING', 'not_null': False, 'comment': 'Which register (e.g. KVK, central beneficial-ownership register) when method is register-based'}, {'name': 'verification_outcome', 'type': 'STRING', 'not_null': True, 'comment': 'discrepancy_found triggers AMLR Art. 24 register discrepancy reporting; one of: verified, failed, discrepancy_found'}, {'name': 'discrepancy_details', 'type': 'STRING', 'not_null': False, 'comment': 'Required when outcome is discrepancy_found; PII'}, {'name': 'verified_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'gold', 'beneficial_owner_verifications', {'chk_beneficial_owner_verifications_verification_method': "verification_method IN ('customer_declaration', 'public_register', 'central_register', 'reliable_source')", 'chk_beneficial_owner_verifications_verification_outcome': "verification_outcome IN ('verified', 'failed', 'discrepancy_found')"})
else:
    print('skipped table: beneficial_owner_verifications')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.ownership_structures`  (EVENT · writer: kyc)
# MAGIC
# MAGIC Ownership-chain edges — APPEND-ONLY evidence snapshots ("what the registry said at resolution time"), party facts inlined per edge. Each ultimate-beneficial-owner (UBO) resolution run appends its full edge set under one resolution_id; the latest resolution per customer is the current chain, historical resolutions stay queryable. Party ids are source-registry identifiers, NOT foreign keys. Dedup key (resolution_id, parent_party_id, child_party_id).

# COMMAND ----------

if not selected_tables or 'ownership_structures' in selected_tables:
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
else:
    print('skipped table: ownership_structures')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.customer_relationships`  (STATE · writer: kyc)
# MAGIC
# MAGIC Inter-customer relationships (both parties are customers; non-customer PEP relatives live in pep_lists via linked_pep_entry_id) — established by the accelerator during CDD/screening (AMLR Art. 46 family/associate from screening, director/ubo from resolution, correspondent from AMLR Art. 39 EDD). The single transitioning attribute is relationship_status — so state, not versioned — an ended relationship stays as a row (a terminated correspondent relationship is still screening-relevant history), and ended_at carries the timing.

# COMMAND ----------

if not selected_tables or 'customer_relationships' in selected_tables:
    # create customer_relationships
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.customer_relationships (
      relationship_id STRING NOT NULL COMMENT 'Stable identifier for the relationship',
      customer_id_1 STRING NOT NULL COMMENT 'Directional: customer_id_1 has relationship_type toward customer_id_2 (e.g. is director of)',
      customer_id_2 STRING NOT NULL,
      relationship_type STRING NOT NULL COMMENT 'pep_family/close_associate per AMLR Art. 46; ubo = the counterpart is a registered beneficial owner (full ownership detail lives in beneficial_owners); correspondent = correspondent-banking counterpart (AMLR Art. 39 EDD applies); one of: pep_family, close_associate, director, ubo, correspondent',
      relationship_status STRING NOT NULL COMMENT 'ended rows stay queryable — a terminated correspondent relationship is still screening-relevant history; one of: active, ended',
      established_at TIMESTAMP NOT NULL COMMENT 'When the relationship was recorded',
      ended_at TIMESTAMP COMMENT 'When the relationship ended; NULL while active',
      created_at TIMESTAMP NOT NULL COMMENT 'When this row was first written. established_at is the business event; created_at/updated_at are the row-lifecycle CDC signal',
      updated_at TIMESTAMP COMMENT 'When any field of this row was last changed — the ''touched since I last read'' signal; NULL = unchanged since created',
      CONSTRAINT pk_customer_relationships PRIMARY KEY (relationship_id) NOT ENFORCED
    )
    COMMENT 'Inter-customer relationships (both parties are customers; non-customer PEP relatives live in pep_lists via linked_pep_entry_id) — established by the accelerator during CDD/screening (AMLR Art. 46 family/associate from screening, director/ubo from resolution, correspondent from AMLR Art. 39 EDD). The single transitioning attribute is relationship_status — so state, not versioned — an ended relationship stays as a row (a terminated correspondent relationship is still screening-relevant history), and ended_at carries the timing. [STATE: mutable, single writer. Writer: kyc. Readers: screening, monitoring, investigations, risk_engine]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'customer_relationships', [{'name': 'relationship_id', 'type': 'STRING', 'not_null': True, 'comment': 'Stable identifier for the relationship'}, {'name': 'customer_id_1', 'type': 'STRING', 'not_null': True, 'comment': 'Directional: customer_id_1 has relationship_type toward customer_id_2 (e.g. is director of)'}, {'name': 'customer_id_2', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'relationship_type', 'type': 'STRING', 'not_null': True, 'comment': 'pep_family/close_associate per AMLR Art. 46; ubo = the counterpart is a registered beneficial owner (full ownership detail lives in beneficial_owners); correspondent = correspondent-banking counterpart (AMLR Art. 39 EDD applies); one of: pep_family, close_associate, director, ubo, correspondent'}, {'name': 'relationship_status', 'type': 'STRING', 'not_null': True, 'comment': 'ended rows stay queryable — a terminated correspondent relationship is still screening-relevant history; one of: active, ended'}, {'name': 'established_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': 'When the relationship was recorded'}, {'name': 'ended_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': 'When the relationship ended; NULL while active'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': 'When this row was first written. established_at is the business event; created_at/updated_at are the row-lifecycle CDC signal'}, {'name': 'updated_at', 'type': 'TIMESTAMP', 'not_null': False, 'comment': "When any field of this row was last changed — the 'touched since I last read' signal; NULL = unchanged since created"}])
    reconcile_constraints(spark, catalog, 'gold', 'customer_relationships', {'chk_customer_relationships_relationship_type': "relationship_type IN ('pep_family', 'close_associate', 'director', 'ubo', 'correspondent')", 'chk_customer_relationships_relationship_status': "relationship_status IN ('active', 'ended')"})
else:
    print('skipped table: customer_relationships')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.cdd_records`  (STATE · writer: kyc)
# MAGIC
# MAGIC CDD/EDD actions and outcomes (AMLR Arts. 19-26) — one row per due-diligence action; the monotonic timestamps (created_at = started, completed_at) ARE the lifecycle history ("was EDD still in progress when the account opened?" = completed_at check). next_review_date is the perpetual-KYC hook.

# COMMAND ----------

if not selected_tables or 'cdd_records' in selected_tables:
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
else:
    print('skipped table: cdd_records')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.cdd_evidence_plans`  (EVENT · writer: kyc)
# MAGIC
# MAGIC What the agent's review established for each CDD verdict (AMLR Arts. 20/33/34-41 risk-based diligence) — append-only, one row per case per run, FK'd to the verdict it produced. Whether the review judged the file sufficient, which checks it ran and why, what remained unanswered, the confidence measured from that evidence, and whether the review ran at all. Without this row a reviewer sees the verdict but not the reasoning behind it, and an auditor cannot tell a thin file from a deliberately deep one. A fallback row (fallback_used) records that the review could not be performed — never silent. Dedup key (cdd_id). DELIBERATE OVERLAP WITH THE AGENT LEDGER. The Agent Ledger (agent_steps / agent_summary) holds the same review in far more detail: per-step, with span-level provenance and verbatim quotes. This table exists anyway because it is DECISION-ADJACENT and must not depend on the ledger: (a) it is the only join from a governed verdict to its reasoning — the ledger keys on session_id, in another schema, populated by a SEPARATE job that may not have run or may have failed; (b) it records facts no trace contains, because they are about the review rather than in it — the measured confidence that lands on cdd_records, whether the compliance gate was evaluated, and whether the review happened at all (a review that never ran leaves no trace to read). Where the two disagree on what ran, the LEDGER is the finer record; this row is the one that always exists beside the verdict. Read mlflow_session_id to get from here to the full trace.

# COMMAND ----------

if not selected_tables or 'cdd_evidence_plans' in selected_tables:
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
else:
    print('skipped table: cdd_evidence_plans')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.cdd_dispositions`  (EVENT · writer: kyc)
# MAGIC
# MAGIC Reviewer dispositions of CDD/EDD decisions (AMLR/AMLD6) — a human's judgement of a machine verdict; append-only events, the latest disposition per cdd_record is its current human outcome. The machine verdict on cdd_records stays immutable (rule 7 machine/human split): the verdict is one event by the agent, the disposition a separate event by a person. Mirrors screening_dispositions, plus two decision-provenance columns (system_decision/human_decision). Dedup key (cdd_id, reviewed_at).

# COMMAND ----------

if not selected_tables or 'cdd_dispositions' in selected_tables:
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
else:
    print('skipped table: cdd_dispositions')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.customer_risk_profiles`  (EVENT · writer: risk_engine)
# MAGIC
# MAGIC APPEND-ONLY score history. Sole writer is the Risk Engine — modules invoke it, never insert here. Each row pins the score recipe (scoring model + risk-factor configuration + country-risk version) AND snapshots the current-state inputs it scored (segment, nationalities, residence country, product risk, PEP status) — so the score is fully reproducible and perpetual-KYC diffs current customer state against this baseline; the accelerator never reconstructs customer or product attributes by timestamp. Dedup key (customer_id, scored_at).

# COMMAND ----------

if not selected_tables or 'customer_risk_profiles' in selected_tables:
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
else:
    print('skipped table: customer_risk_profiles')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.documents`  (EVENT · writer: kyc)
# MAGIC
# MAGIC Document artifacts the KYC agent parses and review UIs display. Binaries live in the UC volume; this is the metadata. A row is inserted only after parsing completes (upload + parse land as one write, keeping the table append-only). Retention of copies is an AMLR Art. 77 obligation (5 years from relationship end, then GDPR deletion). Dedup key (customer_id, document_path).

# COMMAND ----------

if not selected_tables or 'documents' in selected_tables:
    # create documents
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.documents (
      document_id STRING NOT NULL COMMENT 'ULID',
      customer_id STRING NOT NULL,
      document_type STRING NOT NULL COMMENT 'Superset of the identity-verification document types; edd_evidence = documents gathered during enhanced due diligence; one of: passport, national_id, residence_permit, utility_bill, source_of_wealth, registry_extract, corporate_registry, edd_evidence',
      document_path STRING NOT NULL COMMENT 'UC volume path to the binary; never exposed to clients',
      parsed_fields VARIANT COMMENT 'Extraction output — carries residual personal data (name, DOB, document number); any field a decision depends on must be promoted to a real column; PII',
      extraction_quality STRING COMMENT 'Document AI extraction quality — poor/unreadable prompts the agent to request re-upload; one of: good, poor, unreadable',
      uploaded_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_documents PRIMARY KEY (document_id) NOT ENFORCED
    )
    COMMENT 'Document artifacts the KYC agent parses and review UIs display. Binaries live in the UC volume; this is the metadata. A row is inserted only after parsing completes (upload + parse land as one write, keeping the table append-only). Retention of copies is an AMLR Art. 77 obligation (5 years from relationship end, then GDPR deletion). Dedup key (customer_id, document_path). [EVENT: append-only, never UPDATE. Writer: kyc. Readers: investigations, reporting]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'documents', [{'name': 'document_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'document_type', 'type': 'STRING', 'not_null': True, 'comment': 'Superset of the identity-verification document types; edd_evidence = documents gathered during enhanced due diligence; one of: passport, national_id, residence_permit, utility_bill, source_of_wealth, registry_extract, corporate_registry, edd_evidence'}, {'name': 'document_path', 'type': 'STRING', 'not_null': True, 'comment': 'UC volume path to the binary; never exposed to clients'}, {'name': 'parsed_fields', 'type': 'VARIANT', 'not_null': False, 'comment': 'Extraction output — carries residual personal data (name, DOB, document number); any field a decision depends on must be promoted to a real column; PII'}, {'name': 'extraction_quality', 'type': 'STRING', 'not_null': False, 'comment': 'Document AI extraction quality — poor/unreadable prompts the agent to request re-upload; one of: good, poor, unreadable'}, {'name': 'uploaded_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'gold', 'documents', {'chk_documents_document_type': "document_type IN ('passport', 'national_id', 'residence_permit', 'utility_bill', 'source_of_wealth', 'registry_extract', 'corporate_registry', 'edd_evidence')", 'chk_documents_extraction_quality': "extraction_quality IS NULL OR extraction_quality IN ('good', 'poor', 'unreadable')"})
else:
    print('skipped table: documents')
