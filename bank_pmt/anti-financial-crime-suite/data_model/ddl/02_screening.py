# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # screening — DDL
# MAGIC GENERATED from `contracts/02_screening.yaml` — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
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
# MAGIC ## `silver.sanctions_list_versions`  (REFERENCE_EFFECTIVE · writer: integration)
# MAGIC
# MAGIC Sanctions-list publications as first-class rows (header/lines split, same pattern as risk_factor_versions) — a list version is published and activated AS A WHOLE. published_at→activated_at computes the targeted-financial-sanctions (TFS) implementation-speed metric in hours.

# COMMAND ----------

if not selected_tables or 'sanctions_list_versions' in selected_tables:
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
else:
    print('skipped table: sanctions_list_versions')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.sanctions_lists`  (REFERENCE · writer: integration)
# MAGIC
# MAGIC Consolidated sanctions entries (EU, UN, OFAC) — one row per designated party PER LIST VERSION; publication metadata lives on the version header. Dedup key (list_version, designated_name).

# COMMAND ----------

if not selected_tables or 'sanctions_lists' in selected_tables:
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
else:
    print('skipped table: sanctions_lists')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.pep_lists`  (REFERENCE_EFFECTIVE · writer: integration)
# MAGIC
# MAGIC PEP entries incl. family members and close associates (AMLR Art. 46). pep_entry_id is the stable business key for a person across versions (a PEP going current→former is a new version of the SAME entry); relative linkage uses the business key so it survives re-versioning of either side.
# MAGIC
# MAGIC **Business-key references:** business-key reference: pep_lists.linked_pep_entry_id -> silver.pep_lists.pep_entry_id (join via the _current view)

# COMMAND ----------

if not selected_tables or 'pep_lists' in selected_tables:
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
else:
    print('skipped table: pep_lists')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.watchlists`  (REFERENCE_EFFECTIVE · writer: integration)
# MAGIC
# MAGIC Watchlist entries — internal and external — supplied by the bank as a list feed, same as sanctions_lists and pep_lists; the internal/external flag records provenance within the supplied feed, not a second writer. Effective-dated — additions and removals are audit-relevant facts (an entry removed from the watchlist is history, not a deleted row).

# COMMAND ----------

if not selected_tables or 'watchlists' in selected_tables:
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
else:
    print('skipped table: watchlists')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.adverse_media`  (EVENT · writer: integration)
# MAGIC
# MAGIC Adverse-media articles about persons and organisations — the negative-news screening source. Dedup key (subject_name, url).

# COMMAND ----------

if not selected_tables or 'adverse_media' in selected_tables:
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
else:
    print('skipped table: adverse_media')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.travel_rule_validations`  (EVENT · writer: screening)
# MAGIC
# MAGIC Transfer of Funds Regulation (TFR, Reg (EU) 2023/1113) Travel Rule data-completeness checks per transfer (SCR-030 fund transfers >= EUR 1,000; SCR-031 all crypto transfers, no de-minimis). This is a VALIDATION event, not a list match — it records whether the accompanying originator/beneficiary information was present and structured, not whether a name hit a list — so it is a separate table from screening_checks (which pins a matched_entry_id). Append-only: a re-validation after missing data is supplied is a NEW row, never an UPDATE, so the as-received completeness state stays on record. The recommended handling (hold/reject/request per SCR-032) is the suite's recommendation; execution and returns are the bank's own systems. Dedup key (transaction_id, validated_at).

# COMMAND ----------

if not selected_tables or 'travel_rule_validations' in selected_tables:
    # create travel_rule_validations
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.travel_rule_validations (
      travel_rule_validation_id STRING NOT NULL COMMENT 'ULID',
      transaction_id STRING NOT NULL COMMENT 'The transfer validated — the transfer, not a customer, is the TFR subject',
      transfer_regime STRING NOT NULL COMMENT 'fund_transfer = TFR Arts. 4-5 (>= EUR 1,000 threshold applies); crypto_transfer = TFR Arts. 14-16 (no de-minimis threshold, SCR-031); one of: fund_transfer, crypto_transfer',
      threshold_applicable BOOLEAN NOT NULL COMMENT 'Whether the EUR 1,000 fund-transfer threshold gated this validation (always FALSE for crypto — no de-minimis); records WHY a low-value fund transfer was or was not validated',
      originator_data_complete BOOLEAN NOT NULL COMMENT 'Required originator (Dbtr) information was present and structured per TFR Arts. 4/14',
      beneficiary_data_complete BOOLEAN NOT NULL COMMENT 'Required beneficiary (Cdtr) information was present and structured per TFR Arts. 5/16',
      missing_fields ARRAY<STRING> COMMENT 'The specific required fields found absent or unstructured (e.g. originator_account, beneficiary_name) — empty array when both sides are complete; drives the SCR-032 request-missing-data handling',
      validation_outcome STRING NOT NULL COMMENT 'complete = all required accompanying information present; incomplete = at least one required field missing (data quality of the transfer, distinct from a sanctions/PEP hit); one of: complete, incomplete',
      recommended_handling STRING COMMENT 'The suite''s SCR-032 recommendation for an incomplete incoming transfer (request missing data / hold-suspend / reject-return); pass when complete. NULL leaves handling to the bank. Execution and returns are the bank''s own systems of record; one of: pass, request_data, hold, reject',
      tfr_ruleset_version STRING COMMENT 'Version of the TFR validation ruleset that produced this outcome — pins the required-field definition so a past validation stays reproducible after the ruleset is re-tuned (rules 6+8)',
      validated_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_travel_rule_validations PRIMARY KEY (travel_rule_validation_id) NOT ENFORCED
    )
    CLUSTER BY (validated_at, transaction_id)
    COMMENT 'Transfer of Funds Regulation (TFR, Reg (EU) 2023/1113) Travel Rule data-completeness checks per transfer (SCR-030 fund transfers >= EUR 1,000; SCR-031 all crypto transfers, no de-minimis). This is a VALIDATION event, not a list match — it records whether the accompanying originator/beneficiary information was present and structured, not whether a name hit a list — so it is a separate table from screening_checks (which pins a matched_entry_id). Append-only: a re-validation after missing data is supplied is a NEW row, never an UPDATE, so the as-received completeness state stays on record. The recommended handling (hold/reject/request per SCR-032) is the suite''s recommendation; execution and returns are the bank''s own systems. Dedup key (transaction_id, validated_at). [EVENT: append-only, never UPDATE. Writer: screening. Readers: investigations, reporting]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'travel_rule_validations', [{'name': 'travel_rule_validation_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'transaction_id', 'type': 'STRING', 'not_null': True, 'comment': 'The transfer validated — the transfer, not a customer, is the TFR subject'}, {'name': 'transfer_regime', 'type': 'STRING', 'not_null': True, 'comment': 'fund_transfer = TFR Arts. 4-5 (>= EUR 1,000 threshold applies); crypto_transfer = TFR Arts. 14-16 (no de-minimis threshold, SCR-031); one of: fund_transfer, crypto_transfer'}, {'name': 'threshold_applicable', 'type': 'BOOLEAN', 'not_null': True, 'comment': 'Whether the EUR 1,000 fund-transfer threshold gated this validation (always FALSE for crypto — no de-minimis); records WHY a low-value fund transfer was or was not validated'}, {'name': 'originator_data_complete', 'type': 'BOOLEAN', 'not_null': True, 'comment': 'Required originator (Dbtr) information was present and structured per TFR Arts. 4/14'}, {'name': 'beneficiary_data_complete', 'type': 'BOOLEAN', 'not_null': True, 'comment': 'Required beneficiary (Cdtr) information was present and structured per TFR Arts. 5/16'}, {'name': 'missing_fields', 'type': 'ARRAY<STRING>', 'not_null': False, 'comment': 'The specific required fields found absent or unstructured (e.g. originator_account, beneficiary_name) — empty array when both sides are complete; drives the SCR-032 request-missing-data handling'}, {'name': 'validation_outcome', 'type': 'STRING', 'not_null': True, 'comment': 'complete = all required accompanying information present; incomplete = at least one required field missing (data quality of the transfer, distinct from a sanctions/PEP hit); one of: complete, incomplete'}, {'name': 'recommended_handling', 'type': 'STRING', 'not_null': False, 'comment': "The suite's SCR-032 recommendation for an incomplete incoming transfer (request missing data / hold-suspend / reject-return); pass when complete. NULL leaves handling to the bank. Execution and returns are the bank's own systems of record; one of: pass, request_data, hold, reject"}, {'name': 'tfr_ruleset_version', 'type': 'STRING', 'not_null': False, 'comment': 'Version of the TFR validation ruleset that produced this outcome — pins the required-field definition so a past validation stays reproducible after the ruleset is re-tuned (rules 6+8)'}, {'name': 'validated_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'gold', 'travel_rule_validations', {'chk_travel_rule_validations_transfer_regime': "transfer_regime IN ('fund_transfer', 'crypto_transfer')", 'chk_travel_rule_validations_validation_outcome': "validation_outcome IN ('complete', 'incomplete')", 'chk_travel_rule_validations_recommended_handling': "recommended_handling IS NULL OR recommended_handling IN ('pass', 'request_data', 'hold', 'reject')"})
else:
    print('skipped table: travel_rule_validations')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.screening_checks`  (EVENT · writer: screening, kyc)
# MAGIC
# MAGIC Every screen, pass or hit — append-only; reviewer dispositions of hits are separate events in screening_dispositions. Dedup key (transaction_id|customer_id, list_type, screened_against_version, screened_at).

# COMMAND ----------

if not selected_tables or 'screening_checks' in selected_tables:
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
else:
    print('skipped table: screening_checks')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `gold.screening_dispositions`  (EVENT · writer: screening)
# MAGIC
# MAGIC Reviewer dispositions of screening hits — a human's judgement of a machine hit; append-only events, the latest disposition per screening check is its current outcome. Dedup key (screening_id, reviewed_at).

# COMMAND ----------

if not selected_tables or 'screening_dispositions' in selected_tables:
    # create screening_dispositions
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.gold.screening_dispositions (
      screening_disposition_id STRING NOT NULL COMMENT 'ULID',
      screening_id STRING NOT NULL,
      disposition_outcome STRING NOT NULL COMMENT 'cleared = reviewed as false positive; whitelisted = additionally suppressed for future screens; one of: cleared, whitelisted',
      rationale STRING NOT NULL COMMENT 'Mandatory — a hit is never dismissed without a recorded reason; PII',
      reviewed_by STRING NOT NULL COMMENT 'Opaque identity string',
      reviewed_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_screening_dispositions PRIMARY KEY (screening_disposition_id) NOT ENFORCED
    )
    COMMENT 'Reviewer dispositions of screening hits — a human''s judgement of a machine hit; append-only events, the latest disposition per screening check is its current outcome. Dedup key (screening_id, reviewed_at). [EVENT: append-only, never UPDATE. Writer: screening. Readers: investigations]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'gold', 'screening_dispositions', [{'name': 'screening_disposition_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'screening_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'disposition_outcome', 'type': 'STRING', 'not_null': True, 'comment': 'cleared = reviewed as false positive; whitelisted = additionally suppressed for future screens; one of: cleared, whitelisted'}, {'name': 'rationale', 'type': 'STRING', 'not_null': True, 'comment': 'Mandatory — a hit is never dismissed without a recorded reason; PII'}, {'name': 'reviewed_by', 'type': 'STRING', 'not_null': True, 'comment': 'Opaque identity string'}, {'name': 'reviewed_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'gold', 'screening_dispositions', {'chk_screening_dispositions_disposition_outcome': "disposition_outcome IN ('cleared', 'whitelisted')"})
else:
    print('skipped table: screening_dispositions')
