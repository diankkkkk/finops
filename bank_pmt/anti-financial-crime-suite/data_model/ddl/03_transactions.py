# Databricks notebook source

# COMMAND ----------

# MAGIC %md
# MAGIC # transactions — DDL
# MAGIC GENERATED from `contracts/03_transactions.yaml` — do not hand-edit; regenerate with `python3 data_model/generate_ddl_erd_from_contracts.py`.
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
# MAGIC ## `silver.transactions`  (EVENT · writer: integration)
# MAGIC
# MAGIC Transaction events as booked and delivered by the bank — append-only, never updated (this table is the screening pipeline's streaming source; no state column may ever be added to it). The suite's verdict per screen lives in screening_checks.screening_verdict; execution and holds are the bank's own systems. Dedup key transaction_id (source-assigned).

# COMMAND ----------

if not selected_tables or 'transactions' in selected_tables:
    # create transactions
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.silver.transactions (
      transaction_id STRING NOT NULL COMMENT 'ULID',
      customer_id STRING NOT NULL COMMENT 'The customer this transaction belongs to — screening resolves transaction → customer directly',
      counterparty_customer_id STRING COMMENT 'Internal customer on the other side of an on-us payment; NULL for an external counterparty. Monitoring uses this governed identity to construct relationship graphs without fuzzy name matching',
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
    reconcile_table(spark, catalog, 'silver', 'transactions', [{'name': 'transaction_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'customer_id', 'type': 'STRING', 'not_null': True, 'comment': 'The customer this transaction belongs to — screening resolves transaction → customer directly'}, {'name': 'counterparty_customer_id', 'type': 'STRING', 'not_null': False, 'comment': 'Internal customer on the other side of an on-us payment; NULL for an external counterparty. Monitoring uses this governed identity to construct relationship graphs without fuzzy name matching'}, {'name': 'transaction_type', 'type': 'STRING', 'not_null': True, 'comment': 'one of: sepa, swift, domestic, card, crypto, cash'}, {'name': 'amount', 'type': 'DECIMAL(18,2)', 'not_null': True, 'comment': 'DECIMAL, never FLOAT — threshold logic breaks under binary float'}, {'name': 'currency', 'type': 'STRING', 'not_null': True, 'comment': 'ISO 4217'}, {'name': 'originator_name', 'type': 'STRING', 'not_null': False, 'comment': 'Originator party name — Transfer of Funds Regulation (TFR) AMLR Arts. 4-5; maps to ISO 20022 Dbtr; PII'}, {'name': 'beneficiary_name', 'type': 'STRING', 'not_null': False, 'comment': 'Beneficiary party name (TFR AMLR Arts. 4-5); maps to ISO 20022 Cdtr; PII'}, {'name': 'originator_country', 'type': 'STRING', 'not_null': False, 'comment': 'ISO 3166-1 alpha-2'}, {'name': 'beneficiary_country', 'type': 'STRING', 'not_null': False, 'comment': 'ISO 3166-1 alpha-2'}, {'name': 'transaction_channel', 'type': 'STRING', 'not_null': False, 'comment': 'one of: online, branch, atm, api'}, {'name': 'event_ts', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'silver', 'transactions', {'chk_transactions_transaction_type': "transaction_type IN ('sepa', 'swift', 'domestic', 'card', 'crypto', 'cash')", 'chk_transactions_transaction_channel': "transaction_channel IS NULL OR transaction_channel IN ('online', 'branch', 'atm', 'api')"})
else:
    print('skipped table: transactions')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.payment_messages`  (EVENT · writer: integration)
# MAGIC
# MAGIC Structured payment message data — a named ISO 20022 pacs.008 core subset (TFR AMLR Arts. 4-5 validation, SCR-030), not a full ISO 20022 replication. Dedup key (transaction_id, message_type).

# COMMAND ----------

if not selected_tables or 'payment_messages' in selected_tables:
    # create payment_messages
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.silver.payment_messages (
      message_id STRING NOT NULL COMMENT 'ULID',
      transaction_id STRING NOT NULL,
      message_type STRING NOT NULL COMMENT 'one of: swift_mt103, sepa_pacs008, domestic',
      debtor_name STRING COMMENT 'Originator party (ISO 20022 pacs.008 Dbtr); PII',
      debtor_account STRING COMMENT 'IBAN; PII',
      debtor_agent_bic STRING COMMENT 'Originator bank BIC (DbtrAgt)',
      creditor_name STRING COMMENT 'Beneficiary party (Cdtr); PII',
      creditor_account STRING COMMENT 'IBAN; PII',
      creditor_agent_bic STRING COMMENT 'Beneficiary bank BIC (CdtrAgt)',
      intermediary_agent_bic STRING COMMENT 'Intermediary bank BIC when the payment is routed',
      remittance_info STRING COMMENT 'Free-text payment purpose — input to fraud and AML screening; can carry personal data; PII',
      created_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_payment_messages PRIMARY KEY (message_id) NOT ENFORCED
    )
    COMMENT 'Structured payment message data — a named ISO 20022 pacs.008 core subset (TFR AMLR Arts. 4-5 validation, SCR-030), not a full ISO 20022 replication. Dedup key (transaction_id, message_type). [EVENT: append-only, never UPDATE. Writer: integration. Readers: screening]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'silver', 'payment_messages', [{'name': 'message_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'transaction_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'message_type', 'type': 'STRING', 'not_null': True, 'comment': 'one of: swift_mt103, sepa_pacs008, domestic'}, {'name': 'debtor_name', 'type': 'STRING', 'not_null': False, 'comment': 'Originator party (ISO 20022 pacs.008 Dbtr); PII'}, {'name': 'debtor_account', 'type': 'STRING', 'not_null': False, 'comment': 'IBAN; PII'}, {'name': 'debtor_agent_bic', 'type': 'STRING', 'not_null': False, 'comment': 'Originator bank BIC (DbtrAgt)'}, {'name': 'creditor_name', 'type': 'STRING', 'not_null': False, 'comment': 'Beneficiary party (Cdtr); PII'}, {'name': 'creditor_account', 'type': 'STRING', 'not_null': False, 'comment': 'IBAN; PII'}, {'name': 'creditor_agent_bic', 'type': 'STRING', 'not_null': False, 'comment': 'Beneficiary bank BIC (CdtrAgt)'}, {'name': 'intermediary_agent_bic', 'type': 'STRING', 'not_null': False, 'comment': 'Intermediary bank BIC when the payment is routed'}, {'name': 'remittance_info', 'type': 'STRING', 'not_null': False, 'comment': 'Free-text payment purpose — input to fraud and AML screening; can carry personal data; PII'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'silver', 'payment_messages', {'chk_payment_messages_message_type': "message_type IN ('swift_mt103', 'sepa_pacs008', 'domestic')"})
else:
    print('skipped table: payment_messages')

# COMMAND ----------

# MAGIC %md
# MAGIC ## `silver.crypto_transfers`  (EVENT · writer: integration)
# MAGIC
# MAGIC Crypto-asset transfer data per the Transfer of Funds Regulation (TFR) Travel Rule (AMLR Arts. 14-16; no de-minimis threshold). Dedup key transaction_id.

# COMMAND ----------

if not selected_tables or 'crypto_transfers' in selected_tables:
    # create crypto_transfers
    spark.sql("""
    CREATE TABLE IF NOT EXISTS {catalog}.silver.crypto_transfers (
      transfer_id STRING NOT NULL COMMENT 'ULID',
      transaction_id STRING NOT NULL,
      originator_casp STRING COMMENT 'Crypto-asset service provider',
      beneficiary_casp STRING COMMENT 'Beneficiary crypto-asset service provider',
      wallet_type STRING COMMENT 'self_hosted triggers risk assessment; one of: hosted, self_hosted',
      originator_data STRING COMMENT 'Travel Rule originator information (TFR AMLR Arts. 14-16, no de-minimis threshold); PII',
      beneficiary_data STRING COMMENT 'Travel Rule beneficiary information (TFR AMLR Arts. 14-16); PII',
      created_at TIMESTAMP NOT NULL,
      CONSTRAINT pk_crypto_transfers PRIMARY KEY (transfer_id) NOT ENFORCED
    )
    COMMENT 'Crypto-asset transfer data per the Transfer of Funds Regulation (TFR) Travel Rule (AMLR Arts. 14-16; no de-minimis threshold). Dedup key transaction_id. [EVENT: append-only, never UPDATE. Writer: integration. Readers: screening]'
    TBLPROPERTIES ('delta.columnMapping.mode' = 'name')
    """.replace("{catalog}", catalog))
    reconcile_table(spark, catalog, 'silver', 'crypto_transfers', [{'name': 'transfer_id', 'type': 'STRING', 'not_null': True, 'comment': 'ULID'}, {'name': 'transaction_id', 'type': 'STRING', 'not_null': True, 'comment': ''}, {'name': 'originator_casp', 'type': 'STRING', 'not_null': False, 'comment': 'Crypto-asset service provider'}, {'name': 'beneficiary_casp', 'type': 'STRING', 'not_null': False, 'comment': 'Beneficiary crypto-asset service provider'}, {'name': 'wallet_type', 'type': 'STRING', 'not_null': False, 'comment': 'self_hosted triggers risk assessment; one of: hosted, self_hosted'}, {'name': 'originator_data', 'type': 'STRING', 'not_null': False, 'comment': 'Travel Rule originator information (TFR AMLR Arts. 14-16, no de-minimis threshold); PII'}, {'name': 'beneficiary_data', 'type': 'STRING', 'not_null': False, 'comment': 'Travel Rule beneficiary information (TFR AMLR Arts. 14-16); PII'}, {'name': 'created_at', 'type': 'TIMESTAMP', 'not_null': True, 'comment': ''}])
    reconcile_constraints(spark, catalog, 'silver', 'crypto_transfers', {'chk_crypto_transfers_wallet_type': "wallet_type IS NULL OR wallet_type IN ('hosted', 'self_hosted')"})
else:
    print('skipped table: crypto_transfers')
