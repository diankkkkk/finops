# Databricks notebook source
# MAGIC %md
# MAGIC # Agent Ledger -- Schema & Resource Setup
# MAGIC
# MAGIC Creates the `agent_ledger` Unity Catalog schema, the internal span tables (`clean_spans`,
# MAGIC `combined_spans`), Lakebase synced tables, the Vector Search index on `agent_summary`, the
# MAGIC UC `search_traces` function, and the "Agent Ledger Investigation Audit" Genie Space. Fully
# MAGIC idempotent. The three OUTPUT tables (`agent_steps`, `agent_summary`, `agent_decisions`) are
# MAGIC created by the suite's `afc_data_model_setup` job (declared external in
# MAGIC contracts/08_agent_ledger.yaml) and verified to exist here before the layers above are built.

# COMMAND ----------

# MAGIC %pip install "databricks-vectorsearch>=0.40" "psycopg[binary]>=3.0" "databricks-sdk>=0.81" -q

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration

# COMMAND ----------

import json
import uuid as _uuid

dbutils.widgets.text("catalog", "michael_uryukin", "Unity Catalog name")
dbutils.widgets.text("app_name", "agent-ledger", "Databricks App name (for SP grants)")
dbutils.widgets.text("lakebase_instance_name", "agent-ledger-db", "Lakebase instance name")
dbutils.widgets.text("warehouse_id", "", "SQL warehouse id (provided by bundle)")
# AFC fold-in: the schema the source OTEL spans live in (KYC intake app writes audit.kyc_otel_spans).
# Granted SELECT-only to the ledger SP below so the extractor can read the traces.
dbutils.widgets.text("source_schema", "audit", "Schema holding the source *_otel_spans (SELECT grant)")
dbutils.widgets.text("operator_principal", "", "Optional job operator receiving read-only source access")
# CONSUMING apps read the synced tables directly from Lakebase for fast ledger views. In the AFC
# fold-in, SURFACE *is* the Agent Ledger's own app (this app SP already gets full access below), so
# there is NO separate consuming app to grant — the default is EMPTY. A future module that wanted to
# read the ledger's Lakebase directly (rather than via the SQL warehouse) would list its SP here.
dbutils.widgets.text(
    "reader_sp_client_ids",
    "",  # AFC: no external consumer — the ledger app is the surface
    "Comma-separated SP client ids of consuming apps (read-only)",
)

catalog = dbutils.widgets.get("catalog")
# --- single-schema physical layout adapter (mirrors agent_framework.schema) -------------------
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
def _fq(schema, table):
    """Single-mode-aware fully-qualified name (mirrors agent_framework.schema.fq)."""
    if _single:
        return f"{catalog}.{_demo_schema}.{_PREFIX[schema]}{table}"
    return f"{catalog}.{schema}.{table}"

app_name = dbutils.widgets.get("app_name")
lakebase_instance_name = dbutils.widgets.get("lakebase_instance_name")
warehouse_id = dbutils.widgets.get("warehouse_id")
reader_sp_client_ids = [s.strip() for s in dbutils.widgets.get("reader_sp_client_ids").split(",") if s.strip()]

for _param_name, _param_val in [("catalog", catalog), ("app_name", app_name), ("lakebase_instance_name", lakebase_instance_name)]:
    if not _param_val:
        raise ValueError(f"'{_param_name}' parameter is required")

SCHEMA = "agent_ledger"
FQN = f"{catalog}.{SCHEMA}"
def _fqschema(logical):
    """Physical schema reference (single mode folds every logical schema into the one schema)."""
    return f"{catalog}.{_demo_schema}" if _single else f"{catalog}.{logical}"
_FQN_SCHEMA = _fqschema(SCHEMA)

print(f"Using catalog: {catalog}")
print(f"Schema: {_FQN_SCHEMA}")
print(f"App name: {app_name}")
print(f"Lakebase instance: {lakebase_instance_name}")

# COMMAND ----------

# CREATE CATALOG removed: catalog is expected to pre-exist (Default Storage workspaces
# require an explicit MANAGED LOCATION; we don't have metastore-level perms anyway).
# spark.sql(f"CREATE CATALOG IF NOT EXISTS {catalog}")
spark.sql(f"USE CATALOG {catalog}")


# COMMAND ----------

# MAGIC %md
# MAGIC ## Create Schema

# COMMAND ----------

_single or spark.sql(f"CREATE SCHEMA IF NOT EXISTS {_FQN_SCHEMA}")
print(f"Schema {_FQN_SCHEMA} ready")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Grant App Service Principal Access

# COMMAND ----------

from databricks.sdk import WorkspaceClient

_w = WorkspaceClient()

# Resolve the service principal (SP) client ID from the Databricks App.
# The app's SP is the identity used by the backend to access UC tables and Lakebase.
_app = _w.apps.get(app_name)
_sp_client_id = _app.service_principal_client_id
if not _sp_client_id:
    raise ValueError(f"App '{app_name}' has no service principal assigned")

print(f"Found app '{app_name}' with SP client_id: {_sp_client_id}")

# Grant the SP read/write access to the agent_ledger UC schema so the backend app can query
# agent_steps and agent_summary tables.
# USE CATALOG is the institution's to grant, not ours: the catalog is bank-owned (we typically lack
# MANAGE), so we do NOT blind-grant it (that raises PERMISSION_DENIED and masks the real prerequisite).
# The app SP normally inherits USE CATALOG via `account users`; verify effective access, try to grant it
# only if we can, else fail loud naming the one-time handoff (grant the deploy identity MANAGE).
# In a managed catalog the deploy identity may lack MANAGE (and even READ METADATA to inspect grants),
# so issue each grant best-effort and surface the ones an admin must run rather than aborting. The app
# SP may already carry these from provisioning; if not, the ledger fails loud at read time and the list
# below is the fix. SELECT-only on the source trace schema (the MLflow exporter is its single writer).
_source_schema = dbutils.widgets.get("source_schema").strip() or "audit"
_operator_principal = dbutils.widgets.get("operator_principal").strip()
if _operator_principal and "`" in _operator_principal:
    raise ValueError("operator_principal contains an invalid identifier character")
_ungranted = []
_grants = [
    f"GRANT USE CATALOG ON CATALOG {catalog} TO `{_sp_client_id}`",
    f"GRANT USE SCHEMA ON SCHEMA {_FQN_SCHEMA} TO `{_sp_client_id}`",
    f"GRANT SELECT ON SCHEMA {_FQN_SCHEMA} TO `{_sp_client_id}`",
    f"GRANT MODIFY ON SCHEMA {_FQN_SCHEMA} TO `{_sp_client_id}`",
    f"GRANT USE SCHEMA ON SCHEMA {_fqschema(_source_schema)} TO `{_sp_client_id}`",
    f"GRANT SELECT ON SCHEMA {_fqschema(_source_schema)} TO `{_sp_client_id}`",
]
if _operator_principal:
    _grants += [
        f"GRANT USE CATALOG ON CATALOG {catalog} TO `{_operator_principal}`",
        f"GRANT USE SCHEMA ON SCHEMA {_fqschema(_source_schema)} TO `{_operator_principal}`",
        f"GRANT SELECT ON SCHEMA {_fqschema(_source_schema)} TO `{_operator_principal}`",
    ]
for _stmt in _grants:
    try:
        spark.sql(_stmt)
    except Exception as exc:  # noqa: BLE001
        if any(k in str(exc) for k in ("PERMISSION_DENIED", "does not have MANAGE", "READ METADATA", "UNAUTHORIZED_ACCESS")):
            _ungranted.append(_stmt)
        else:
            raise
if _ungranted:
    print("WARNING: deploy identity lacks MANAGE on the shared catalog/schema — these ledger grants were "
          "NOT applied. If the app SP was not already granted at provisioning, an admin must run them:")
    for _s in _ungranted:
        print("  " + _s)
else:
    print(f"Granted ledger + source-trace access to {_sp_client_id}")

# --- M2M OAuth secrets ---
# Store SP credentials in a secret scope so the extraction pipeline job
# can authenticate to the App's API endpoint using OAuth client credentials.
_scope = "agent-ledger"
_host = _w.config.host.rstrip("/")

_existing_scopes = {s.name for s in _w.secrets.list_scopes()}
if _scope in _existing_scopes:
    print(f"\nSecret scope '{_scope}' already exists")
else:
    _w.secrets.create_scope(_scope)
    print(f"\nCreated secret scope '{_scope}'")

_existing_keys = {s.key for s in dbutils.secrets.list(_scope)}

_required_keys = {"app-sp-client-id", "app-sp-client-secret", "oidc-token-url"}
if _required_keys.issubset(_existing_keys):
    print(f"OAuth secrets already present in scope '{_scope}' -- skipping creation")
else:
    # Resolve the SP's numeric ID (needed for the credentials/secrets REST endpoint).
    # Try the App object first; fall back to a SCIM filter lookup.
    _sp_numeric_id = _app.service_principal_id
    if not _sp_numeric_id:
        for _sp in _w.service_principals.list(
            filter=f"applicationId eq '{_sp_client_id}'"
        ):
            _sp_numeric_id = _sp.id
            break
    if not _sp_numeric_id:
        raise ValueError(
            f"Cannot resolve numeric SP ID for client_id {_sp_client_id}"
        )
    print(f"SP numeric ID: {_sp_numeric_id}")

    # Generate a new OAuth client secret for the SP via the account-level REST API (not in the typed
    # SDK). Creating an SP secret is an ACCOUNT-admin operation; the deploy identity often lacks it in a
    # bank-provisioned workspace. This secret feeds ONLY the live extraction pipeline's M2M auth to the
    # app API — the demo seeds the ledger directly (seed_ledger_demo_records) — so a missing entitlement
    # must not block the Lakebase / synced-table / Genie setup below. Best-effort + fail-loud remediation.
    _sp_secret_value = None
    try:
        _secret_resp = _w.api_client.do(
            "POST",
            f"/api/2.0/accounts/servicePrincipals/{_sp_numeric_id}/credentials/secrets",
        )
        _sp_secret_value = _secret_resp.get("secret") or _secret_resp.get("secretValue")
        if not _sp_secret_value:
            raise ValueError(f"No secret in response: {_secret_resp}")
        print(f"Created OAuth secret for SP {_sp_client_id}")
    except Exception as exc:  # noqa: BLE001
        if any(k in str(exc) for k in ("not authorized", "PERMISSION_DENIED", "PermissionDenied",
                                       "UNAUTHORIZED_ACCESS")):
            print("WARNING: the deploy identity is not authorized to mint an OAuth secret for the app SP "
                  "(an account-admin operation). The live Agent Ledger extraction pipeline (extract_agent_"
                  "steps) needs it; the demo's seeded ledger does not. To enable live extraction, an "
                  f"account admin must create an SP secret for {_sp_client_id} and store app-sp-client-id/"
                  f"app-sp-client-secret/oidc-token-url in the '{_scope}' secret scope.")
        else:
            raise

    # Persist the three values the pipeline needs to obtain an M2M token:
    #   app-sp-client-id     -> OAuth client_id
    #   app-sp-client-secret -> OAuth client_secret
    #   oidc-token-url       -> token endpoint for the workspace
    if _sp_secret_value:
        for _key, _val in [
            ("app-sp-client-id", _sp_client_id),
            ("app-sp-client-secret", _sp_secret_value),
            ("oidc-token-url", f"{_host}/oidc/v1/token"),
        ]:
            _w.secrets.put_secret(scope=_scope, key=_key, string_value=_val)
        print(f"Stored client_id, client_secret, and token URL in scope '{_scope}'")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Output tables — created by the suite's DDL job, verified here (fail-loud)
# MAGIC
# MAGIC The ledger's three OUTPUT tables — `agent_steps`, `agent_summary`, `agent_decisions` — are the
# MAGIC ledger's cross-module interface (the suite reads them), so their schema is owned by the suite's
# MAGIC contracts (`data_model/contracts/08_agent_ledger.yaml`, declared EXTERNAL/adopted) and CREATEd
# MAGIC by the `afc_data_model_setup` job — see docs/decisions/2026-07-28-contracts-central-vs-federated.md. This setup
# MAGIC notebook builds everything layered ON TOP of them (Vector Search index, Lakebase synced tables,
# MAGIC Genie space), so it REQUIRES them to already exist. Fail loud (fail-closed) if the DDL job
# MAGIC hasn't run, rather than surfacing a raw TABLE_DOES_NOT_EXIST deep in the VS-index step.

# COMMAND ----------

_required_output_tables = ["agent_steps", "agent_summary", "agent_decisions"]
_missing = [t for t in _required_output_tables
            if not spark.catalog.tableExists(f"{_fq('agent_ledger', t)}")]
if _missing:
    raise RuntimeError(
        f"Agent Ledger output tables missing in {_FQN_SCHEMA}: {_missing}. These are created by the suite's "
        f"data-model DDL job (they are declared as external tables in "
        f"data_model/contracts/08_agent_ledger.yaml). Run `databricks bundle run afc_data_model_setup -t "
        f"<target>` BEFORE afc_agent_ledger_setup, then re-run this job.")
print(f"Verified Agent Ledger output tables exist: {_required_output_tables}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Create Intermediate / Audit Tables
# MAGIC
# MAGIC These tables persist raw and intermediate pipeline data across runs
# MAGIC for debugging, auditing, and reprocessing.

# COMMAND ----------

print(f"Table {_fq('agent_ledger', 'raw_spans')} — schema inferred from source on first extraction run")

# COMMAND ----------

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {_fq('agent_ledger', 'clean_spans')} (
    trace_id              STRING,
    session_id            STRING    COMMENT 'Logical workflow ID — COALESCE(mlflow.trace.session, trace_id)',
    parent_run_id         STRING    COMMENT 'Parent application run copied from trace metadata when present',
    use_case_name         STRING,
    span_id               STRING,
    parent_span_id        STRING,
    name                  STRING,
    kind                  STRING,
    start_time_unix_nano  LONG,
    end_time_unix_nano    LONG,
    span_type             STRING,
    function_name         STRING,
    inputs                STRING,
    outputs               STRING,
    model_name            STRING,
    input_tokens          LONG,
    output_tokens         LONG,
    total_tokens          LONG,
    extracted_at          TIMESTAMP
)
USING DELTA
COMMENT 'Cleaned spans with extracted fields and deep-cleaned I/O'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')
""")
print(f"Table {_fq('agent_ledger', 'clean_spans')} ready")

if "parent_run_id" not in spark.table(f"{_fq('agent_ledger', 'clean_spans')}").columns:
    spark.sql(
        f"ALTER TABLE {_fq('agent_ledger', 'clean_spans')} ADD COLUMNS "
        "(parent_run_id STRING COMMENT 'Parent application run copied from trace metadata when present')"
    )
    print(f"Added parent_run_id to {_fq('agent_ledger', 'clean_spans')}")

# COMMAND ----------

spark.sql(f"""
CREATE TABLE IF NOT EXISTS {_fq('agent_ledger', 'combined_spans')} (
    session_id              STRING    NOT NULL COMMENT 'Logical workflow ID — COALESCE(mlflow.trace.session, trace_id)',
    parent_run_id           STRING    COMMENT 'Parent application run copied from trace metadata when present',
    trace_ids               ARRAY<STRING> COMMENT 'All trace_ids belonging to this session',
    use_case_name           STRING,
    _verbosity_instruction  STRING,
    _prompt_guide           STRING,
    trace_span_count        BIGINT,
    trace_start_time        BIGINT,
    trace_end_time          BIGINT,
    combined_spans          STRING,
    span_id_map             STRING    COMMENT 'JSON array mapping span_index to span_id for post-processing linkage',
    extracted_at            TIMESTAMP
)
USING DELTA
COMMENT 'Non-redundant spans combined into a single JSON array per trace — the exact ai_query input'
TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')
""")
print(f"Table {_fq('agent_ledger', 'combined_spans')} ready")

if "parent_run_id" not in spark.table(f"{_fq('agent_ledger', 'combined_spans')}").columns:
    spark.sql(
        f"ALTER TABLE {_fq('agent_ledger', 'combined_spans')} ADD COLUMNS "
        "(parent_run_id STRING COMMENT 'Parent application run copied from trace metadata when present')"
    )
    print(f"Added parent_run_id to {_fq('agent_ledger', 'combined_spans')}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Create UC Volume for Checkpoints

# COMMAND ----------

spark.sql(f"""
CREATE VOLUME IF NOT EXISTS {_fq('agent_ledger', 'checkpoints')}
COMMENT 'Streaming checkpoints for sync_to_lakebase incremental sync'
""")
print(f"Volume {_fq('agent_ledger', 'checkpoints')} ready")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Vector Search Index

# COMMAND ----------

from databricks.vector_search.client import VectorSearchClient
vsc = VectorSearchClient(disable_notice=True)

_VS_ENDPOINT = "agent_ledger_vs"
_VS_INDEX = f"{_fq('agent_ledger', 'agent_summary_idx')}"
_VS_SOURCE = f"{_fq('agent_ledger', 'agent_summary')}"

if vsc.endpoint_exists(_VS_ENDPOINT):
    print(f"Vector Search endpoint exists: {_VS_ENDPOINT}")
else:
    vsc.create_endpoint(name=_VS_ENDPOINT, endpoint_type="STANDARD")
    print(f"Created Vector Search endpoint: {_VS_ENDPOINT}")

_create_vs_index = not vsc.index_exists(endpoint_name=_VS_ENDPOINT, index_name=_VS_INDEX)
if not _create_vs_index:
    try:
        # A setup rerun must preserve a healthy index and its continuous-sync pipeline.
        # Rebuilding it on every run creates avoidable downtime and races the platform's
        # asynchronous deletion lifecycle.
        vsc.get_index(endpoint_name=_VS_ENDPOINT, index_name=_VS_INDEX).describe()
        print(f"Vector Search index exists; preserving it: {_VS_INDEX}")
    except Exception as exc:
        # Recover from an interrupted older setup that already requested deletion.
        if "pending deletion" not in str(exc).lower() and "pipeline not found" not in str(exc).lower():
            raise
        print(f"Vector Search index deletion is still settling: {_VS_INDEX}")
        import time as _vs_time
        for _wait in range(60):
            _vs_time.sleep(10)
            if not vsc.index_exists(endpoint_name=_VS_ENDPOINT, index_name=_VS_INDEX):
                _create_vs_index = True
                print(f"Vector Search index deletion completed after {(_wait + 1) * 10}s")
                break
        else:
            raise RuntimeError(f"VS index {_VS_INDEX} is still pending deletion after 600s") from exc

if _create_vs_index:
    import time as _vs_time
    for _attempt in range(61):
        try:
            vsc.create_delta_sync_index(
                endpoint_name=_VS_ENDPOINT,
                index_name=_VS_INDEX,
                source_table_name=_VS_SOURCE,
                pipeline_type="CONTINUOUS",
                primary_key="session_id",
                embedding_source_column="summary",
                embedding_model_endpoint_name="databricks-gte-large-en",
                columns_to_sync=["session_id", "agent_run_timestamp"],
            )
            print(f"Created Vector Search index: {_VS_INDEX}")
            break
        except Exception as exc:
            if "pending deletion" not in str(exc).lower() or _attempt == 60:
                raise
            print(f"Vector Search name is pending deletion; retrying create ({_attempt + 1}/60)")
            _vs_time.sleep(10)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Register search_traces UC Function

# COMMAND ----------

# The search_traces UC function powers the ledger's semantic-search box. It layers on the Vector
# Search index; the Lakebase synced tables below (the ledger scene's core read path) do NOT depend on
# it, so a failure to create it (e.g. the index still provisioning, or an engine-version quirk binding
# the TVF argument) must not block the sync. Best-effort + fail-loud.
try:
    spark.sql(f"""
CREATE OR REPLACE FUNCTION {_fq('agent_ledger', 'search_traces')}(
  query_text STRING
    COMMENT 'Semantic search query. Example: "data collection and risk assessment"'
)
RETURNS TABLE
COMMENT 'Semantic search over agent session summaries using Vector Search embeddings. '
        'Returns the top 5 most relevant sessions ranked by similarity score. '
        'Return columns: session_id STRING, agent_run_timestamp TIMESTAMP, search_score DOUBLE. '
        'Call: SELECT * FROM {_fq('agent_ledger', 'search_traces')}("your search text"). '
        'JOIN the results with {_fq('agent_ledger', 'agent_steps')} ON session_id for step details, '
        'or with {_fq('agent_ledger', 'agent_summary')} ON session_id for the full summary. '
        'Use ONLY for fuzzy, conceptual, or meaning-based questions. '
        'For exact filters, counts, or aggregations, query agent_steps directly.'
RETURN
  SELECT session_id, agent_run_timestamp, search_score
  FROM vector_search(
    index => '{_VS_INDEX}',
    query_text => query_text,
    num_results => 1
  )
""")
    print(f"Function registered: {_fq('agent_ledger', 'search_traces')}")
    spark.sql(f"GRANT EXECUTE ON FUNCTION {_fq('agent_ledger', 'search_traces')} TO `{_sp_client_id}`")
    print(f"Granted EXECUTE on {_fq('agent_ledger', 'search_traces')} to {_sp_client_id}")
except Exception as _vs_exc:  # noqa: BLE001
    print(f"WARNING: search_traces semantic-search function not created ({str(_vs_exc)[:160]}). The "
          "ledger's Lakebase views below are unaffected; re-run this setup once the Vector Search index "
          "is ONLINE to enable the semantic-search box.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Lakebase Synced Tables (reverse ETL)
# MAGIC
# MAGIC Uses the Synced Tables API to create managed Lakeflow pipelines that keep
# MAGIC Lakebase Postgres tables in sync with the Delta sources. No manual psycopg
# MAGIC inserts, runs on serverless, handles schema evolution and retries.

# COMMAND ----------

from databricks.sdk.errors import AlreadyExists, BadRequest, InvalidParameterValue, NotFound
from databricks.sdk.service.database import (
    SyncedDatabaseTable,
    SyncedTableSpec,
    SyncedTableSchedulingPolicy,
)

import psycopg
import uuid

# Synced tables live in a separate UC schema (<catalog>.agent_ledger_pg) so
# they don't pollute the main agent_ledger schema with external table metadata.
_SYNCED_SCHEMA = f"{SCHEMA}_pg"
_single or spark.sql(f"CREATE SCHEMA IF NOT EXISTS {_fqschema('agent_ledger_pg')}")
print(f"Synced table UC schema ready: {_fqschema('agent_ledger_pg')}")

# Obtain a short-lived credential to connect directly to the Lakebase
# Postgres instance via psycopg (needed for cleanup and permission grants).
_lb_instance = _w.database.get_database_instance(name=lakebase_instance_name)
_lb_host = _lb_instance.read_write_dns
_lb_cred = _w.database.generate_database_credential(
    request_id=str(uuid.uuid4()),
    instance_names=[lakebase_instance_name],
)
_lb_token = _lb_cred.token
_lb_user = _w.current_user.me().user_name

# Each entry maps a Delta source table to a Postgres destination table.
# pk = primary key columns used for upsert deduplication by the sync pipeline.
_synced_tables = [
    {
        "name": f"{_fq('agent_ledger_pg', 'agent_steps')}",
        "source": f"{_fq('agent_ledger', 'agent_steps')}",
        "pk": ["session_id", "step_id"],
        "pg_table": "agent_steps",
    },
    {
        "name": f"{_fq('agent_ledger_pg', 'agent_summary')}",
        "source": f"{_fq('agent_ledger', 'agent_summary')}",
        "pk": ["session_id"],
        "pg_table": "agent_summary",
    },
    {
        "name": f"{_fq('agent_ledger_pg', 'clean_spans')}",
        "source": f"{_fq('agent_ledger', 'clean_spans')}",
        "pk": ["session_id", "span_id"],
        "pg_table": "clean_spans",
    },
    {
        "name": f"{_fq('agent_ledger_pg', 'agent_decisions')}",
        "source": f"{_fq('agent_ledger', 'agent_decisions')}",
        "pk": ["session_id", "event_seq"],
        "pg_table": "agent_decisions",
    },
]

# A Lakebase sync reads its source through Change Data Feed and REFUSES to build without it
# ("Change Data Feed must be enabled on the source table"), failing this whole job. Every source is
# declared with the property — but CREATE TABLE IF NOT EXISTS skips an EXISTING table, TBLPROPERTIES
# included, so a table created before the property was declared (or by an extraction run inferring the
# schema from source) silently has it OFF. Assert it here for every source: idempotent on a table that
# already has it, a repair on one that does not.
for _tbl in _synced_tables:
    spark.sql(f"ALTER TABLE {_tbl['source']} "
              f"SET TBLPROPERTIES ('delta.enableChangeDataFeed' = 'true')")
    print(f"Change Data Feed enabled on {_tbl['source']}")

_synced_pipeline_ids = []

import time as _sync_t

def _ensure_synced_table(_tbl):
    """Reuse a healthy synced table, else create it (TRIGGERED policy auto-starts the initial sync).

    Idempotent and self-healing across re-runs: a synced table's create/delete are ASYNCHRONOUS, so a
    forced delete-then-create races itself. Reuse-if-present avoids the teardown race. The wedge case is
    an orphaned destination: the UC synced-table object is gone (get -> NotFound) but its Postgres table
    survives, so create -> AlreadyExists forever. When that happens, DROP the Postgres table and retry —
    recreating the synced object cleanly. (To rebuild after a source was CREATE OR REPLACE'd, the drop
    below handles it on the next run.)
    """
    _spec = SyncedDatabaseTable(
        name=_tbl["name"],
        database_instance_name=lakebase_instance_name,
        logical_database_name="databricks_postgres",
        spec=SyncedTableSpec(
            source_table_full_name=_tbl["source"],
            primary_key_columns=_tbl["pk"],
            scheduling_policy=SyncedTableSchedulingPolicy.TRIGGERED,
            create_database_objects_if_missing=True,
        ),
    )
    _dropped_pg = False
    for _attempt in range(30):
        try:
            _s = _w.database.get_synced_database_table(name=_tbl["name"])
            print(f"Reusing existing synced table: {_tbl['name']}")
            return _s
        except NotFound:
            pass
        try:
            _s = _w.database.create_synced_database_table(_spec)
            print(f"Created synced table: {_tbl['name']} (source: {_tbl['source']})")
            return _s
        except AlreadyExists:
            # get says gone, create says exists -> the Postgres destination is orphaned. Drop it once,
            # then retry create; if it is a genuine async settle instead, the sleep covers it.
            if not _dropped_pg:
                try:
                    with psycopg.connect(host=_lb_host, dbname="databricks_postgres", user=_lb_user,
                                         password=_lb_token, sslmode="require", autocommit=True) as _c:
                        _c.execute(f'DROP TABLE IF EXISTS {_SYNCED_SCHEMA}.{_tbl["pg_table"]} CASCADE')
                    print(f"Dropped orphaned Postgres table {_SYNCED_SCHEMA}.{_tbl['pg_table']}; retrying create")
                    _dropped_pg = True
                except Exception as _pg_exc:  # noqa: BLE001
                    print(f"  (could not drop {_SYNCED_SCHEMA}.{_tbl['pg_table']}: {str(_pg_exc)[:80]})")
            _sync_t.sleep(10)  # racing an async teardown/create — settle, then re-get
    raise RuntimeError(f"could not ensure synced table {_tbl['name']} after lifecycle settling")

for _tbl in _synced_tables:
    _synced = _ensure_synced_table(_tbl)
    _synced_pipeline_ids.append(_synced.data_synchronization_status.pipeline_id)

print(f"Synced table pipeline IDs: {_synced_pipeline_ids}")

import time as _time

# Wait for the auto-started initial sync to complete before granting
# Postgres permissions (tables must exist first).
for _i, _pid in enumerate(_synced_pipeline_ids):
    _tbl_name = _synced_tables[_i]["name"]
    _elapsed = 0
    _timeout = 300
    while _elapsed < _timeout:
        _upd = _w.pipelines.get(pipeline_id=_pid)
        _state = _upd.latest_updates[0].state.value if _upd.latest_updates else "UNKNOWN"
        if _state in ("COMPLETED", "IDLE"):
            print(f"Initial sync completed for {_tbl_name} ({_elapsed}s)")
            break
        if _state in ("FAILED", "CANCELED"):
            raise RuntimeError(f"Initial sync FAILED for {_tbl_name} (pipeline: {_pid}, state: {_state})")
        _time.sleep(10)
        _elapsed += 10
    else:
        raise RuntimeError(f"Initial sync TIMED OUT for {_tbl_name} after {_timeout}s (pipeline: {_pid})")

# Grant the App's SP read access to the synced Postgres tables so the
# FastAPI backend can query them via psycopg. Uses the databricks_auth
# extension to create a Postgres role mapped to the SP identity.
with psycopg.connect(
    host=_lb_host, dbname="databricks_postgres", user=_lb_user,
    password=_lb_token, sslmode="require", autocommit=True,
) as conn:
    conn.execute("CREATE EXTENSION IF NOT EXISTS databricks_auth")
    _role_exists = conn.execute(
        "SELECT 1 FROM pg_roles WHERE rolname = %s", (_sp_client_id,)
    ).fetchone()
    if not _role_exists:
        conn.execute("SELECT databricks_create_role(%s, 'SERVICE_PRINCIPAL')", (_sp_client_id,))
        print(f"Lakebase: created role for SP {_sp_client_id}")
    else:
        print(f"Lakebase: role for SP {_sp_client_id} already exists")
    # The onboarding app owns its Lakebase read-models (the Risk Model case-search projection creates its
    # own risk_model schema at runtime). On a dedicated instance the app is superuser; on this shared
    # ledger instance it is a granted role, so it needs CREATE on the database to make that schema.
    conn.execute(f'GRANT CREATE ON DATABASE databricks_postgres TO "{_sp_client_id}"')
    print(f"Lakebase: granted CREATE ON DATABASE to SP {_sp_client_id}")
    # A synced table's Postgres destination mirrors its Unity Catalog name. In multi mode that is
    # already agent_ledger_pg.<bare-name>; in single mode it becomes <demo_schema>.pg_<bare-name> (one
    # physical schema, pg_-prefixed). The app + seed query the logical agent_ledger_pg.<bare-name>, so
    # bridge the single-mode layout with a schema of auto-updatable views — no app query changes. The
    # app-managed registered_use_cases table (created below) also lives in agent_ledger_pg.
    conn.execute(f'CREATE SCHEMA IF NOT EXISTS {_SYNCED_SCHEMA}')
    _phys_schemas = {_SYNCED_SCHEMA}
    for _t in _synced_tables:
        _phys_schema, _phys_table = _t["name"].split(".")[-2], _t["name"].split(".")[-1]
        _phys_schemas.add(_phys_schema)
        if (_phys_schema, _phys_table) != (_SYNCED_SCHEMA, _t["pg_table"]):
            conn.execute(f'CREATE OR REPLACE VIEW {_SYNCED_SCHEMA}.{_t["pg_table"]} '
                         f'WITH (security_invoker = true) AS SELECT * FROM {_phys_schema}.{_phys_table}')
            print(f'Bridged view {_SYNCED_SCHEMA}.{_t["pg_table"]} -> {_phys_schema}.{_phys_table}')
    # Grant on every schema involved (the logical view schema + the physical synced-table schema, which
    # differ only in single mode): USAGE + SELECT everywhere; INSERT/UPDATE/DELETE on the physical synced
    # tables (security_invoker views pass writes through to them — agent_summary status, step re-processing).
    for _pg_schema in _phys_schemas:
        conn.execute(f'GRANT USAGE ON SCHEMA {_pg_schema} TO "{_sp_client_id}"')
        conn.execute(f'GRANT SELECT ON ALL TABLES IN SCHEMA {_pg_schema} TO "{_sp_client_id}"')
        conn.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA {_pg_schema} GRANT SELECT ON TABLES TO "{_sp_client_id}"')
    for _t in _synced_tables:
        _phys_schema, _phys_table = _t["name"].split(".")[-2], _t["name"].split(".")[-1]
        conn.execute(f'GRANT INSERT, UPDATE, DELETE ON {_phys_schema}.{_phys_table} TO "{_sp_client_id}"')
        if _phys_schema != _SYNCED_SCHEMA:  # the bridging view, when there is one
            conn.execute(f'GRANT INSERT, UPDATE, DELETE ON {_SYNCED_SCHEMA}.{_t["pg_table"]} TO "{_sp_client_id}"')
    print(f"Lakebase: granted schema access to SP {_sp_client_id}")

    # Consuming apps (read-only): USAGE + SELECT on the synced schema so they can
    # query the ledger directly from Lakebase (fast views) without touching the
    # warehouse. No write grants — they only read.
    for _reader_sp in reader_sp_client_ids:
        if _reader_sp == _sp_client_id:
            continue  # the ledger's own SP already has full access above
        if not conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (_reader_sp,)).fetchone():
            conn.execute("SELECT databricks_create_role(%s, 'SERVICE_PRINCIPAL')", (_reader_sp,))
        conn.execute(f'GRANT USAGE ON SCHEMA {_SYNCED_SCHEMA} TO "{_reader_sp}"')
        conn.execute(f'GRANT SELECT ON ALL TABLES IN SCHEMA {_SYNCED_SCHEMA} TO "{_reader_sp}"')
        conn.execute(f'ALTER DEFAULT PRIVILEGES IN SCHEMA {_SYNCED_SCHEMA} GRANT SELECT ON TABLES TO "{_reader_sp}"')
        print(f"Lakebase: granted read-only access to consuming SP {_reader_sp}")

    # -- registered_use_cases: app-managed table (not synced from Delta) ------
    conn.execute(f"""
        CREATE TABLE IF NOT EXISTS {_SYNCED_SCHEMA}.registered_use_cases (
            id              SERIAL PRIMARY KEY,
            name            TEXT NOT NULL UNIQUE,
            description     TEXT,
            source_catalog  TEXT NOT NULL,
            source_schema   TEXT NOT NULL,
            source_table    TEXT NOT NULL DEFAULT 'mlflow_experiment_trace_otel_spans',
            verbosity       REAL NOT NULL DEFAULT 0.5,
            prompt_guide    TEXT NOT NULL DEFAULT '',
            display_name    TEXT,
            process_path    TEXT[],
            business_key_attribute TEXT,
            trace_tag_key TEXT,
            trace_tag_value TEXT,
            created_at      TIMESTAMPTZ DEFAULT now(),
            updated_at      TIMESTAMPTZ DEFAULT now()
        )
    """)
    conn.execute(f"ALTER TABLE {_SYNCED_SCHEMA}.registered_use_cases ADD COLUMN IF NOT EXISTS display_name TEXT")
    conn.execute(f"ALTER TABLE {_SYNCED_SCHEMA}.registered_use_cases ADD COLUMN IF NOT EXISTS process_path TEXT[]")
    conn.execute(f"ALTER TABLE {_SYNCED_SCHEMA}.registered_use_cases ADD COLUMN IF NOT EXISTS business_key_attribute TEXT")
    conn.execute(f"ALTER TABLE {_SYNCED_SCHEMA}.registered_use_cases ADD COLUMN IF NOT EXISTS trace_tag_key TEXT")
    conn.execute(f"ALTER TABLE {_SYNCED_SCHEMA}.registered_use_cases ADD COLUMN IF NOT EXISTS trace_tag_value TEXT")
    conn.execute(f"""
        UPDATE {_SYNCED_SCHEMA}.registered_use_cases
        SET process_path = ARRAY[name]
        WHERE process_path IS NULL OR cardinality(process_path) = 0
    """)
    conn.execute(f'GRANT SELECT, INSERT, UPDATE, DELETE ON {_SYNCED_SCHEMA}.registered_use_cases TO "{_sp_client_id}"')
    conn.execute(f'GRANT USAGE, SELECT ON SEQUENCE {_SYNCED_SCHEMA}.registered_use_cases_id_seq TO "{_sp_client_id}"')
    print(f"Lakebase: registered_use_cases table ready (no seed rows — register use cases in the app)")

    conn.execute(f"DROP TABLE IF EXISTS {_SYNCED_SCHEMA}.review_actions CASCADE")
    print(f"Lakebase: dropped review_actions table (replaced by direct Delta writes)")

    conn.execute(f"DROP TABLE IF EXISTS {_SYNCED_SCHEMA}.agent_reviews CASCADE")
    print(f"Lakebase: dropped agent_reviews table (no longer used)")

# Register the app-managed registered_use_cases table in UC so it is
# visible from Databricks SQL, Genie, and Catalog Explorer.
from databricks.sdk.service.database import DatabaseTable

for _uc_tbl in ["registered_use_cases"]:
    _uc_table_name = f"{_fqschema('agent_ledger_pg')}.{_uc_tbl}"
    for _del_fn in [
        lambda n=_uc_table_name: _w.database.delete_database_table(name=n),
        lambda n=_uc_table_name: _w.tables.delete(full_name=n),
    ]:
        try:
            _del_fn()
        except (NotFound, InvalidParameterValue, BadRequest):
            pass
    # This registers a UC foreign table over the Postgres registered_use_cases table purely for
    # Databricks SQL / Genie / Catalog Explorer visibility — the app + register_use_case job read and
    # write the Postgres table directly. A UC foreign table's Postgres destination mirrors its UC name,
    # so in single mode it would resolve to <demo_schema>.registered_use_cases, which is NOT where the
    # table lives (agent_ledger_pg.registered_use_cases). There is no UC name that maps to the
    # agent_ledger_pg Postgres schema in single mode, so skip the cosmetic registration there (the app
    # is unaffected). Register normally in multi mode.
    if _single:
        print(f"Single mode: skipping UC foreign-table registration for {_uc_tbl} "
              f"(app reads agent_ledger_pg.{_uc_tbl} over Postgres directly)")
    else:
        _w.database.create_database_table(
            DatabaseTable(
                name=_uc_table_name,
                database_instance_name=lakebase_instance_name,
                logical_database_name="databricks_postgres",
            )
        )
        print(f"Registered UC foreign table: {_uc_table_name}")

print(f"Lakebase synced tables ready on instance '{lakebase_instance_name}'")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Create or Update "Agent Ledger Investigation Audit" Genie Space

# COMMAND ----------

import requests

db_host = spark.conf.get("spark.databricks.workspaceUrl")
api_base = f"https://{db_host}/api/2.0/genie/spaces"
headers = {
    "Authorization": f"Bearer {dbutils.notebook.entry_point.getDbutils().notebook().getContext().apiToken().get()}",
    "Content-Type": "application/json",
}

def _find_genie_space(title: str) -> str:
    page_token = None
    while True:
        params = {}
        if page_token:
            params["page_token"] = page_token
        resp = requests.get(api_base, headers=headers, params=params, timeout=30)
        resp.raise_for_status()
        body = resp.json()
        for space in body.get("spaces", []):
            if space.get("title") == title:
                return space.get("space_id", space.get("id", ""))
        page_token = body.get("next_page_token")
        if not page_token:
            return ""

if not warehouse_id:
    raise RuntimeError(
        "warehouse_id parameter is empty. The bundle must pass "
        "${resources.sql_warehouses.agent_ledger_warehouse.id} into the setup job."
    )
print(f"Using SQL warehouse: {warehouse_id}")

# COMMAND ----------

_GENIE_TITLE = "Agent Ledger Investigation Audit"

_sample_questions = [
    "Show the full reasoning chain and key facts for a specific trace, step by step",
    "Which agent steps referenced external data sources or called third-party tools during processing?",
    "Find traces where the agent reached a final decision in fewer than 3 steps without detailed analysis",
    "How many traces were processed per use case in the last 30 days, and what is the average step count?",
    "Find traces where the agent appears to have skipped a required verification or validation step before deciding",
    "Show cases where the agent overrode or directly contradicted its own earlier reasoning in a subsequent step",
    "Find traces where the agent made assumptions or drew conclusions without citing supporting evidence or data",
    "Find traces where the agent repeated the same step or action multiple times, possibly indicating a loop or retry",
    "What is the straight-through onboarding rate by line?",
    "What is the escalation rate by line?",
    "What is the wealth PEP false-positive rate?",
]

_steps_columns = sorted([
    {"column_name": "session_id"},
    {"column_name": "trace_ids"},
    {"column_name": "step_id"},
    {"column_name": "step_number"},
    {"column_name": "step_name", "enable_format_assistance": True, "enable_entity_matching": True},
    {"column_name": "step_type", "enable_entity_matching": True},
    {"column_name": "inputs_summary"},
    {"column_name": "key_facts"},
    {"column_name": "output_summary"},
    {"column_name": "reasoning"},
    {"column_name": "parent_steps"},
    {"column_name": "step_run_timestamp"},
    {"column_name": "extracted_at"},
], key=lambda c: c["column_name"])

_summary_columns = sorted([
    {"column_name": "session_id"},
    {"column_name": "trace_ids"},
    {"column_name": "use_case_name", "enable_entity_matching": True},
    {"column_name": "agent_run_timestamp"},
    {"column_name": "summary", "enable_format_assistance": True},
    {"column_name": "app_link", "enable_format_assistance": True},
    {"column_name": "created_at"},
], key=lambda c: c["column_name"])

_clean_spans_columns = sorted([
    {"column_name": "trace_id"},
    {"column_name": "session_id"},
    {"column_name": "use_case_name", "enable_entity_matching": True},
    {"column_name": "span_id"},
    {"column_name": "parent_span_id"},
    {"column_name": "name", "enable_entity_matching": True},
    {"column_name": "kind", "enable_entity_matching": True},
    {"column_name": "span_type", "enable_entity_matching": True},
    {"column_name": "function_name", "enable_entity_matching": True},
    {"column_name": "inputs"},
    {"column_name": "outputs"},
    {"column_name": "model_name", "enable_entity_matching": True},
    {"column_name": "input_tokens"},
    {"column_name": "output_tokens"},
    {"column_name": "total_tokens"},
    {"column_name": "extracted_at"},
], key=lambda c: c["column_name"])

_decisions_columns = sorted([
    {"column_name": "session_id"},
    {"column_name": "event_seq"},
    {"column_name": "actor", "enable_entity_matching": True},
    {"column_name": "outcome", "enable_entity_matching": True},
    {"column_name": "confidence"},
    {"column_name": "supersedes"},
    {"column_name": "attributes"},
    {"column_name": "decided_at"},
    {"column_name": "extracted_at"},
], key=lambda c: c["column_name"])

_general_instructions = (
    "Agent Ledger audit interface for inspecting AI agent execution sessions.\n\n"
    "A session_id groups one or more MLflow trace_ids that belong to the same logical workflow. "
    "Use session_id as the primary join key.\n\n"
    "TABLES:\n"
    f"* {_fq('agent_ledger', 'agent_steps')} -- one row per conceptual step per session. "
    "Columns: session_id, trace_ids (ARRAY<STRING>), step_id (UUID), step_number, step_name, "
    "step_type (one of: trigger, reasoning, tool, guardrail, human_review, decision), "
    "inputs_summary, key_facts (ARRAY<STRING>), output_summary, reasoning, "
    "parent_steps (ARRAY<STRING> of step_ids), step_run_timestamp, extracted_at. "
    "Use for exact filters, counts, aggregations, and step-level analysis. "
    "Filter by step_type to find specific kinds of steps (e.g. all 'decision' or 'guardrail' steps).\n"
    f"* {_fq('agent_ledger', 'agent_summary')} -- one row per session with an LLM-generated use-case summary. "
    "Columns: session_id, trace_ids (ARRAY<STRING>), use_case_name, agent_run_timestamp, summary, app_link, "
    "created_at. "
    "use_case_name identifies which registered use case the session belongs to. "
    "app_link is a clickable URL to the session's detail page in the Agent Ledger app.\n"
    f"* {_fq('agent_ledger', 'clean_spans')} -- cleaned OTEL spans with extracted fields and deep-cleaned I/O. "
    "Columns: trace_id, session_id, use_case_name, span_id, parent_span_id, name, kind, "
    "start_time_unix_nano, end_time_unix_nano, span_type, function_name, "
    "inputs, outputs, model_name, input_tokens, output_tokens, total_tokens, extracted_at.\n"
    f"* {_fq('agent_ledger', 'agent_decisions')} -- one row per governed DECISION event per session (the promoted "
    "decision facts behind the portfolio / operations-cockpit metrics). Columns: session_id, "
    "event_seq, actor (agent | human), outcome (onboard | escalate | reject), confidence, supersedes, "
    "attributes MAP<STRING,STRING>, decided_at, extracted_at. attributes keys: line "
    "(retail_sme | wealth | corporate), risk_rating, screening_pep (hit | clear), risk_scored, policy_ref. "
    "Access map values as attributes['line'], attributes['screening_pep'], etc. "
    "actor='agent' is the agent's own decision; actor='human' is a reviewer's resolution of an escalation "
    "(join to the agent row by session_id). Straight-through rate by line = share of agent decisions with "
    "outcome='onboard'. A wealth PEP false positive = a session with attributes['screening_pep']='hit' that "
    "a human later resolved as outcome='onboard'.\n\n"
    "SEMANTIC SEARCH FUNCTION:\n"
    f"* {_fq('agent_ledger', 'search_traces')}(query_text STRING) -- semantic search over session summaries. "
    "Returns columns: session_id, agent_run_timestamp, search_score. "
    "Use ONLY for fuzzy, conceptual, or meaning-based questions.\n\n"
    "RULES:\n"
    "* ALWAYS include app_link in result sets when querying agent_summary or joining with it.\n"
    "* In your text summary below the table, you MUST include a clickable markdown link for EVERY session mentioned. "
    "Format: [View Case](app_link_value) — use the actual app_link value from the query results. "
    "NEVER omit the link. NEVER show the raw URL. Always use markdown link syntax.\n"
    "* For exact filters, counts, or aggregations -- query agent_steps directly.\n"
    "* For fuzzy/conceptual search -- call search_traces and JOIN with agent_steps.\n"
    "* key_facts is an array -- use EXPLODE or array_contains for filtering.\n"
    "* parent_steps is an array of step_ids -- self-join agent_steps to trace dependency chains.\n"
    "* Steps are ordered by step_number within each session_id."
)

_example_sqls = [
    {
        "id": _uuid.uuid4().hex,
        "question": ["Find traces related to a concept using semantic search"],
        "sql": [
            f"SELECT s.session_id, s.agent_run_timestamp, s.search_score, "
            f"a.summary, a.app_link "
            f"FROM {_fq('agent_ledger', 'search_traces')}('data collection and risk assessment') s "
            f"JOIN {_fq('agent_ledger', 'agent_summary')} a ON s.session_id = a.session_id "
            f"ORDER BY s.search_score DESC"
        ],
    },
    {
        "id": _uuid.uuid4().hex,
        "question": ["Search for sessions and show their steps"],
        "sql": [
            f"SELECT s.session_id, s.search_score, t.step_number, t.step_name, "
            f"t.reasoning, t.output_summary "
            f"FROM {_fq('agent_ledger', 'search_traces')}('credit evaluation final decision') s "
            f"JOIN {_fq('agent_ledger', 'agent_steps')} t ON s.session_id = t.session_id "
            f"WHERE s.search_score > 0.5 "
            f"ORDER BY s.search_score DESC, t.step_number"
        ],
    },
    {
        "id": _uuid.uuid4().hex,
        "question": ["Show all steps with reasoning for a specific session"],
        "sql": [
            f"SELECT step_number, step_name, inputs_summary, "
            f"reasoning, parent_steps, output_summary "
            f"FROM {_fq('agent_ledger', 'agent_steps')} "
            f"WHERE session_id = :session_id "
            f"ORDER BY step_number"
        ],
    },
    {
        "id": _uuid.uuid4().hex,
        "question": ["Which sessions have the most agentic steps?"],
        "sql": [
            f"SELECT a.session_id, COUNT(*) AS step_count, "
            f"s.summary, s.app_link "
            f"FROM {_fq('agent_ledger', 'agent_steps')} a "
            f"JOIN {_fq('agent_ledger', 'agent_summary')} s ON a.session_id = s.session_id "
            f"GROUP BY a.session_id, s.summary, s.app_link "
            f"ORDER BY step_count DESC LIMIT 20"
        ],
    },
    {
        "id": _uuid.uuid4().hex,
        "question": ["Show the dependency chain between steps in a session"],
        "sql": [
            f"SELECT child.step_number, child.step_name, "
            f"child.reasoning, "
            f"TRANSFORM(child.parent_steps, ps -> "
            f"(SELECT p.step_name FROM {_fq('agent_ledger', 'agent_steps')} p "
            f"WHERE p.session_id = child.session_id AND p.step_id = ps)) AS depends_on "
            f"FROM {_fq('agent_ledger', 'agent_steps')} child "
            f"WHERE child.session_id = :session_id "
            f"ORDER BY child.step_number"
        ],
    },
    {
        "id": _uuid.uuid4().hex,
        "question": ["List recent agent summaries"],
        "sql": [
            f"SELECT session_id, use_case_name, agent_run_timestamp, summary, app_link "
            f"FROM {_fq('agent_ledger', 'agent_summary')} "
            f"ORDER BY agent_run_timestamp DESC "
            f"LIMIT 20"
        ],
    },
    {
        "id": _uuid.uuid4().hex,
        "question": ["Straight-through onboarding rate by line"],
        "sql": [
            f"SELECT attributes['line'] AS line, COUNT(*) AS cases, "
            f"SUM(CASE WHEN outcome='onboard' THEN 1 ELSE 0 END) AS onboarded, "
            f"ROUND(AVG(CASE WHEN outcome='onboard' THEN 1.0 ELSE 0.0 END), 3) AS stp_rate "
            f"FROM {_fq('agent_ledger', 'agent_decisions')} "
            f"WHERE actor='agent' AND attributes['line'] IS NOT NULL "
            f"GROUP BY attributes['line'] ORDER BY line"
        ],
    },
    {
        "id": _uuid.uuid4().hex,
        "question": ["Escalation rate by line (share sent to a human)"],
        "sql": [
            f"SELECT attributes['line'] AS line, "
            f"ROUND(AVG(CASE WHEN outcome='escalate' THEN 1.0 ELSE 0.0 END), 3) AS escalation_rate "
            f"FROM {_fq('agent_ledger', 'agent_decisions')} "
            f"WHERE actor='agent' AND attributes['line'] IS NOT NULL "
            f"GROUP BY attributes['line'] ORDER BY line"
        ],
    },
    {
        "id": _uuid.uuid4().hex,
        "question": ["Wealth PEP false-positive rate — hits an analyst cleared on review"],
        "sql": [
            f"WITH pep AS (SELECT DISTINCT session_id FROM {_fq('agent_ledger', 'agent_decisions')} "
            f"WHERE actor='agent' AND attributes['line']='wealth' AND attributes['screening_pep']='hit'), "
            f"human AS (SELECT DISTINCT session_id, outcome FROM {_fq('agent_ledger', 'agent_decisions')} WHERE actor='human') "
            f"SELECT COUNT(*) AS pep_hits, "
            f"SUM(CASE WHEN h.outcome='onboard' THEN 1 ELSE 0 END) AS false_positives "
            f"FROM pep p LEFT JOIN human h ON p.session_id = h.session_id"
        ],
    },
]

_join_specs = sorted([
    {
        "id": _uuid.uuid4().hex,
        "left": {"identifier": f"{_fq('agent_ledger', 'agent_summary')}", "alias": "agent_summary"},
        "right": {"identifier": f"{_fq('agent_ledger', 'agent_steps')}", "alias": "agent_steps"},
        "sql": ["agent_summary.session_id = agent_steps.session_id", "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--"],
    },
    {
        "id": _uuid.uuid4().hex,
        "left": {"identifier": f"{_fq('agent_ledger', 'agent_summary')}", "alias": "agent_summary"},
        "right": {"identifier": f"{_fq('agent_ledger', 'clean_spans')}", "alias": "clean_spans"},
        "sql": ["agent_summary.session_id = clean_spans.session_id", "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--"],
    },
    {
        "id": _uuid.uuid4().hex,
        "left": {"identifier": f"{_fq('agent_ledger', 'agent_steps')}", "alias": "agent_steps"},
        "right": {"identifier": f"{_fq('agent_ledger', 'clean_spans')}", "alias": "clean_spans"},
        "sql": ["agent_steps.session_id = clean_spans.session_id", "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--"],
    },
    {
        "id": _uuid.uuid4().hex,
        "left": {"identifier": f"{_fq('agent_ledger', 'agent_summary')}", "alias": "agent_summary"},
        "right": {"identifier": f"{_fq('agent_ledger', 'agent_decisions')}", "alias": "agent_decisions"},
        "sql": ["agent_summary.session_id = agent_decisions.session_id", "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--"],
    },
], key=lambda j: j["id"])

_space_config = json.dumps({
    "version": 2,
    "data_sources": {
        "tables": sorted([
            {
                "identifier": f"{_fq('agent_ledger', 'agent_steps')}",
                "column_configs": _steps_columns,
            },
            {
                "identifier": f"{_fq('agent_ledger', 'agent_summary')}",
                "column_configs": _summary_columns,
            },
            {
                "identifier": f"{_fq('agent_ledger', 'clean_spans')}",
                "column_configs": _clean_spans_columns,
            },
            {
                "identifier": f"{_fq('agent_ledger', 'agent_decisions')}",
                "column_configs": _decisions_columns,
            },
        ], key=lambda t: t["identifier"]),
    },
    "instructions": {
        "text_instructions": [
            {"id": _uuid.uuid4().hex, "content": [_general_instructions]},
        ],
        "example_question_sqls": sorted(_example_sqls, key=lambda x: x["id"]),
        "join_specs": _join_specs,
    },
    "config": {
        "sample_questions": [
            {"id": _uuid.uuid4().hex, "question": [q]}
            for q in _sample_questions
        ],
    },
})

_genie_description = (
    "Agent Ledger audit interface for inspecting AI agent execution traces. "
    "Query agent_steps for step-level analysis with reasoning and dependencies, "
    "agent_summary for trace-level summaries and token usage, agent_decisions for "
    "governed decision facts (outcome, line, PEP screening — the portfolio/cockpit "
    "metrics), and use the search_traces function for semantic search."
)

genie_space_id = _find_genie_space(_GENIE_TITLE)

if genie_space_id:
    resp = requests.patch(
        f"{api_base}/{genie_space_id}",
        headers=headers,
        json={
            "title": _GENIE_TITLE,
            "description": _genie_description,
            "warehouse_id": warehouse_id,
            "serialized_space": _space_config,
        },
        timeout=60,
    )
    if not resp.ok:
        print(f"Genie PATCH failed ({resp.status_code}): {resp.text}")
    resp.raise_for_status()
    print(f"Updated Genie Space: {genie_space_id}")
else:
    resp = requests.post(
        api_base,
        headers=headers,
        json={
            "warehouse_id": warehouse_id,
            "title": _GENIE_TITLE,
            "description": _genie_description,
            "serialized_space": _space_config,
        },
        timeout=120,
    )
    if not resp.ok:
        print(f"Genie POST failed ({resp.status_code}): {resp.text}")
    resp.raise_for_status()
    data = resp.json()
    genie_space_id = data.get("space_id", data.get("id", ""))
    print(f"Created Genie Space: {genie_space_id}")

if not genie_space_id:
    raise RuntimeError("Failed to create or find Genie Space")
print(f"\nGenie Space ID: {genie_space_id}")

_perm_resp = requests.patch(
    f"https://{db_host}/api/2.0/permissions/genie/{genie_space_id}",
    headers=headers,
    json={"access_control_list": [{"service_principal_name": _sp_client_id, "permission_level": "CAN_MANAGE"}]},
    timeout=30,
)
_perm_resp.raise_for_status()
print(f"Granted CAN_MANAGE on Genie Space {genie_space_id} to SP {_sp_client_id}")

_wh_perm_resp = requests.patch(
    f"https://{db_host}/api/2.0/permissions/sql/warehouses/{warehouse_id}",
    headers=headers,
    json={"access_control_list": [{"service_principal_name": _sp_client_id, "permission_level": "CAN_USE"}]},
    timeout=30,
)
_wh_perm_resp.raise_for_status()
print(f"Granted CAN_USE on warehouse {warehouse_id} to SP {_sp_client_id}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Summary

# COMMAND ----------

tables = spark.sql(f"SHOW TABLES IN {_FQN_SCHEMA}").collect()
table_names_list = [t.tableName for t in tables]
print(f"\n{_FQN_SCHEMA} ({len(table_names_list)} tables):")
for tn in sorted(table_names_list):
    print(f"  - {tn}")

print(f"\nVolumes: {_fq('agent_ledger', 'checkpoints')}")
print(f"Vector Search endpoint: {_VS_ENDPOINT}")
print(f"Vector Search index: {_VS_INDEX}")
print(f"UC Function: {_fq('agent_ledger', 'search_traces')}")
print(f"Genie Space: {genie_space_id}")

dbutils.notebook.exit(json.dumps({
    "schema": FQN,
    "tables": len(table_names_list),
    "vs_index": _VS_INDEX,
    "genie_space_id": genie_space_id,
}))
