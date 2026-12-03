# Databricks notebook source
# MAGIC %md
# MAGIC # Agent Ledger — register a use case (reproducible, idempotent)
# MAGIC
# MAGIC The stock Agent Ledger registers use cases by clicking **Register** in the app UI, which writes
# MAGIC a row to the `registered_use_cases` control table in the ledger's Lakebase Postgres. A UI click
# MAGIC does not survive a fresh bank deploy — so the AFC fold-in registers via THIS job instead (no
# MAGIC ad-hoc: everything through the DAB + a job).
# MAGIC
# MAGIC `registered_use_cases` is a Lakebase **Postgres** table (its Unity Catalog foreign-table face is
# MAGIC SELECT-only), so we open a psycopg connection with Databricks credential-generation — the exact
# MAGIC pattern in `modules/kyc/notebooks/lakebase_grant.py` and the ledger's own `setup.py` — and run an
# MAGIC `INSERT ... ON CONFLICT (name) DO UPDATE`. The `UNIQUE(name)` constraint makes the upsert clean
# MAGIC and idempotent: re-running never duplicates, it refreshes the row.
# MAGIC
# MAGIC The connecting identity (the bundle run_as / deploying user) OWNS `registered_use_cases` because
# MAGIC the same identity created it in `setup.py` — so it has INSERT/UPDATE. (The app SP additionally
# MAGIC has INSERT/UPDATE, granted in setup, so the app UI can register too.) Fail-loud: if the ledger's
# MAGIC Lakebase instance or the table is unreachable, we raise — a silently-unregistered use case would
# MAGIC mean the extractor finds nothing and the audit ledger stays empty.
# MAGIC
# MAGIC Run AFTER `afc_agent_ledger_setup` (which creates the table). Register KYC first; screening /
# MAGIC investigations / SAR register the same way later (re-run with their own name + source table).

# COMMAND ----------
# MAGIC %pip install "psycopg[binary]>=3.0" "databricks-sdk>=0.81" -q

# COMMAND ----------
dbutils.library.restartPython()

# COMMAND ----------
dbutils.widgets.text("lakebase_instance_name", "agent-ledger-db", "Agent Ledger Lakebase instance")
dbutils.widgets.text("use_case_name", "AFC KYC Onboarding", "Human-readable use case name (UNIQUE)")
dbutils.widgets.text("source_catalog", "", "UC catalog holding the OTEL spans")
dbutils.widgets.text("source_schema", "audit", "Schema where the intake app writes traces")
dbutils.widgets.text("source_table", "kyc_otel_spans", "The <prefix>_otel_spans table to extract")
dbutils.widgets.text("verbosity", "0.6", "Extraction detail 0.0 (concise) .. 1.0 (verbose)")
dbutils.widgets.text("prompt_guide", "", "Optional domain hints for the extraction LLM")
dbutils.widgets.text("display_name", "", "Optional business-facing label")
dbutils.widgets.text("process_path", "", "Optional JSON array of process labels")
dbutils.widgets.text("business_key_attribute", "", "Optional decision attribute containing the business key")
dbutils.widgets.text("description", "", "Optional use-case description")
dbutils.widgets.text("trace_tag_key", "", "Optional trace tag key selecting source traces")
dbutils.widgets.text("trace_tag_value", "", "Required trace tag value when a key is configured")

lakebase_instance_name = dbutils.widgets.get("lakebase_instance_name").strip()
use_case_name = dbutils.widgets.get("use_case_name").strip()
source_catalog = dbutils.widgets.get("source_catalog").strip()
source_schema = dbutils.widgets.get("source_schema").strip()
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
_single = (dbutils.widgets.get("schema_mode").strip() or "multi") == "single"
_demo_schema = dbutils.widgets.get("demo_schema").strip()
import os as _os
_os.environ["SCHEMA_MODE"] = dbutils.widgets.get("schema_mode").strip() or "multi"
_os.environ["DEMO_SCHEMA"] = _demo_schema
if _single and not _demo_schema:
    raise ValueError("schema_mode=single requires demo_schema")
_PREFIX = {"silver": "silver_", "gold": "gold_", "reference": "reference_", "audit": "audit_",
           "reporting": "reporting_", "governance": "governance_", "agent_ledger": "agent_ledger_",
           "agent_ledger_pg": "pg_", "investigations_demo": "inv_", "reporting_demo": "rep_"}
def _fq3(cat, schema, table):
    """Single-mode-aware fully-qualified name for an arbitrary catalog (mirrors agent_framework.schema.fq)."""
    if _single:
        return f"{cat}.{_demo_schema}.{_PREFIX[schema]}{table}"
    return f"{cat}.{schema}.{table}"

source_table = dbutils.widgets.get("source_table").strip()
prompt_guide = dbutils.widgets.get("prompt_guide")
display_name = dbutils.widgets.get("display_name").strip() or None
business_key_attribute = dbutils.widgets.get("business_key_attribute").strip() or None
description = dbutils.widgets.get("description").strip() or None
trace_tag_key = dbutils.widgets.get("trace_tag_key").strip() or None
trace_tag_value = dbutils.widgets.get("trace_tag_value").strip() or None
if bool(trace_tag_key) != bool(trace_tag_value):
    raise ValueError("trace_tag_key and trace_tag_value must either both be set or both be blank")

import json
_process_path_raw = dbutils.widgets.get("process_path").strip()
try:
    process_path = json.loads(_process_path_raw) if _process_path_raw else [use_case_name]
except json.JSONDecodeError as exc:
    raise ValueError("process_path must be a JSON array of non-empty strings") from exc
if not isinstance(process_path, list) or not process_path or not all(
    isinstance(part, str) and part.strip() for part in process_path
):
    raise ValueError("process_path must be a non-empty JSON array of non-empty strings")
process_path = [part.strip() for part in process_path]

# Fail-loud on the required identifiers — a blank source would register a use case that reads nothing.
for _name, _val in [
    ("lakebase_instance_name", lakebase_instance_name),
    ("use_case_name", use_case_name),
    ("source_catalog", source_catalog),
    ("source_schema", source_schema),
    ("source_table", source_table),
]:
    if not _val:
        raise ValueError(f"'{_name}' is required and was blank")

try:
    verbosity = float(dbutils.widgets.get("verbosity"))
except ValueError as e:
    raise ValueError(f"verbosity must be a float 0.0..1.0: {e}")
if not (0.0 <= verbosity <= 1.0):
    raise ValueError(f"verbosity must be in [0.0, 1.0], got {verbosity}")

_SYNCED_SCHEMA = "agent_ledger_pg"  # where setup.py created registered_use_cases

print(f"Registering use case '{use_case_name}'")
print(f"  source: {source_catalog}.{source_schema}.{source_table}")
print(f"  verbosity: {verbosity}")
print(f"  lakebase: {lakebase_instance_name} (schema {_SYNCED_SCHEMA})")

# COMMAND ----------
import uuid as _uuid

import psycopg
from databricks.sdk import WorkspaceClient

w = WorkspaceClient()

# The source spans table is the input to LIVE extraction (afc_agent_ledger_extract). The AFC demo
# instead seeds the ledger directly (agent_summary / agent_decisions / agent_steps), because live
# extraction needs an account-admin SP OAuth secret this workspace does not grant, and the app's UC
# tracing is degraded to experiment-only where the app SP lacks CREATE TABLE — so the spans table may
# not exist. Registration only writes the registered_use_cases control row (the app's ledger views join
# on the use-case name), so proceed regardless; warn loudly that extraction would be empty until the
# source exists, rather than blocking the seeded demo.
_src_fqn = _fq3(source_catalog, source_schema, source_table)
if spark.catalog.tableExists(_src_fqn):
    print(f"Confirmed source table exists: {_src_fqn}")
else:
    print(f"WARNING: source spans table {_src_fqn} does not exist. Live extraction "
          f"(afc_agent_ledger_extract) would be empty until the producing app emits UC traces; the AFC "
          f"demo seeds the ledger directly, so registration proceeds and points at this future source.")

# Short-lived credential to connect to the ledger's Lakebase Postgres directly (the foreign-table
# face is SELECT-only, so the write must be a real psycopg INSERT).
_instance = w.database.get_database_instance(name=lakebase_instance_name)
_cred = w.database.generate_database_credential(
    request_id=str(_uuid.uuid4()), instance_names=[lakebase_instance_name])
_user = w.current_user.me().user_name

with psycopg.connect(
    host=_instance.read_write_dns, dbname="databricks_postgres", user=_user,
    password=_cred.token, sslmode="require", autocommit=True,
) as conn:
    # Fail-loud if setup hasn't created the control table yet.
    _exists = conn.execute(
        "SELECT 1 FROM information_schema.tables WHERE table_schema = %s AND table_name = %s",
        (_SYNCED_SCHEMA, "registered_use_cases"),
    ).fetchone()
    if not _exists:
        raise RuntimeError(
            f"{_SYNCED_SCHEMA}.registered_use_cases does not exist — run afc_agent_ledger_setup first.")

    # Idempotent upsert on the UNIQUE(name) constraint: re-running refreshes the row, never dupes.
    row = conn.execute(
        f"""
        INSERT INTO {_SYNCED_SCHEMA}.registered_use_cases
            (name, description, source_catalog, source_schema, source_table, verbosity, prompt_guide,
             display_name, process_path, business_key_attribute, trace_tag_key, trace_tag_value)
        VALUES (%(name)s, %(description)s, %(source_catalog)s, %(source_schema)s,
                %(source_table)s, %(verbosity)s, %(prompt_guide)s,
                %(display_name)s, %(process_path)s, %(business_key_attribute)s,
                %(trace_tag_key)s, %(trace_tag_value)s)
        ON CONFLICT (name) DO UPDATE SET
            description    = EXCLUDED.description,
            source_catalog = EXCLUDED.source_catalog,
            source_schema  = EXCLUDED.source_schema,
            source_table   = EXCLUDED.source_table,
            verbosity      = EXCLUDED.verbosity,
            prompt_guide   = EXCLUDED.prompt_guide,
            display_name  = EXCLUDED.display_name,
            process_path  = EXCLUDED.process_path,
            business_key_attribute = EXCLUDED.business_key_attribute,
            trace_tag_key = EXCLUDED.trace_tag_key,
            trace_tag_value = EXCLUDED.trace_tag_value,
            updated_at     = now()
        RETURNING id, name, source_catalog, source_schema, source_table, verbosity
        """,
        {
            "name": use_case_name,
            "description": description,
            "source_catalog": source_catalog,
            "source_schema": source_schema,
            "source_table": source_table,
            "verbosity": verbosity,
            "prompt_guide": prompt_guide or "",
            "display_name": display_name,
            "process_path": process_path,
            "business_key_attribute": business_key_attribute,
            "trace_tag_key": trace_tag_key,
            "trace_tag_value": trace_tag_value,
        },
    ).fetchone()
    print(f"Registered/updated use case row: id={row[0]} name={row[1]!r} "
          f"source={row[2]}.{row[3]}.{row[4]} verbosity={row[5]}")

    # Verify fail-loud: the row must be readable back.
    _check = conn.execute(
        f"SELECT count(*) FROM {_SYNCED_SCHEMA}.registered_use_cases WHERE name = %s",
        (use_case_name,),
    ).fetchone()
    if not (_check and _check[0] == 1):
        raise RuntimeError(f"post-register verification failed: expected 1 row for {use_case_name!r}, "
                           f"got {_check}")

print(f"Use case '{use_case_name}' registered. Run afc_agent_ledger_extract to build the ledger.")
