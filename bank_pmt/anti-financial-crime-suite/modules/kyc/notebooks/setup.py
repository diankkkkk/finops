# Databricks notebook source
# MAGIC %md
# MAGIC # KYC — register the module's Unity Catalog functions
# MAGIC Registers KYC's onboarding-time tools (screening against the effective-dated list/reference
# MAGIC tables; entity/ownership enrichment against customers_legal_entities + the gold ownership
# MAGIC tables) into `${catalog}.<kyc_schema>`. The conversational agent binds these via
# MAGIC UCFunctionToolkit; the batch path calls them by name. Idempotent (CREATE OR REPLACE).
# MAGIC
# MAGIC NOT registered here: risk scoring (delegated to the afc-risk-engine endpoint) and account
# MAGIC creation (no accounts table — the cdd_records decision row is the onboarding outcome).

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_suite", "Target catalog")
dbutils.widgets.text("kyc_schema", "gold", "Schema to register KYC functions into")
catalog = dbutils.widgets.get("catalog")
kyc_schema = dbutils.widgets.get("kyc_schema")

# `kyc` is provided by the afc-kyc wheel installed on this job's serverless environment
# (see kyc_batch_job.yml environments.dependencies) — no repo-root sys.path shim needed.
from kyc.functions import all_function_ddl

# COMMAND ----------
# MAGIC %md ## Documents volume
# MAGIC The intake app + batch store uploaded/seeded document binaries here (the AMLR Art. 77 retained copy);
# MAGIC ai_parse_document reads them; gold.documents holds the metadata. Idempotent.

# COMMAND ----------
spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.{kyc_schema}.documents "
          f"COMMENT 'KYC customer documents (identity/address/source-of-wealth); parsed via ai_parse_document'")
print(f"documents volume ready: {catalog}.{kyc_schema}.documents")

# COMMAND ----------
# MAGIC %md ## Publish the agent-framework wheel for the intake app
# MAGIC The KYC intake App needs the shared `agent_framework` package at runtime. The app's
# MAGIC source_code_path is the KYC module, so `kyc` is present as source but `agent_framework` (in
# MAGIC `libs/`) is not. We build the wheel here from the synced bundle source and publish it to a UC
# MAGIC Volume in the DEPLOYING BANK'S OWN catalog — `${catalog}.${kyc_schema}.artifacts` — the same
# MAGIC managed-volume pattern as the `documents` volume above. The app downloads it from there at boot
# MAGIC (via the Files API, using its injected SP creds) and pip-installs it before uvicorn starts (see
# MAGIC resources/kyc_app.yml). Publishing into the user catalog (not a separate one) keeps the suite
# MAGIC portable: it needs no CREATE CATALOG (which fails on a default-storage metastore) and no
# MAGIC deploy-time Volume binding (which would create a bootstrap cycle: the app can't bind a volume
# MAGIC the setup task hasn't created yet). Version pinned in libs/pyproject.toml → stable filename.

# COMMAND ----------
import glob
import os
import shutil
import subprocess
import tempfile

dbutils.widgets.text("bundle_files_path", "", "Workspace path of the synced bundle files (${workspace.file_path})")
_files_path = dbutils.widgets.get("bundle_files_path").strip()

# artifacts volume in the bank's own catalog/gold — a managed volume, same as documents (idempotent).
spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.{kyc_schema}.artifacts "
          f"COMMENT 'First-party wheels the intake app installs at boot (afc-agent-framework).'")
_artifacts_dir = f"/Volumes/{catalog}/{kyc_schema}/artifacts"

if _files_path:
    # the synced source is a /Workspace path (FUSE-mounted on serverless); build the wheel from it.
    _libs_src = f"/Workspace{_files_path}/libs" if not _files_path.startswith("/Workspace") else f"{_files_path}/libs"
    with tempfile.TemporaryDirectory() as _tmp:
        subprocess.run(["python", "-m", "build", "--wheel", "--outdir", _tmp, _libs_src], check=True)
        _built = glob.glob(f"{_tmp}/afc_agent_framework-*.whl")
        if not _built:
            raise RuntimeError(f"agent-framework wheel build produced nothing in {_tmp}")
        # Keep the REAL wheel filename — pip rejects a renamed .whl (PEP 427 requires
        # name-version-...-none-any.whl). The version is pinned in libs/pyproject.toml, so the
        # filename is stable across deploys and requirements.txt can reference the exact name. Clear
        # the dir first so exactly one version lingers.
        for _old in glob.glob(f"{_artifacts_dir}/afc_agent_framework-*.whl"):
            os.remove(_old)
        _wheel_dst = f"{_artifacts_dir}/{os.path.basename(_built[0])}"
        shutil.copyfile(_built[0], _wheel_dst)
    print(f"published agent-framework wheel → {_wheel_dst}")
else:
    # fail loud rather than let the app's requirements.txt install 404 on a missing wheel
    raise RuntimeError("bundle_files_path not set — cannot publish the agent-framework wheel the intake app needs")

# COMMAND ----------
# MAGIC %md ## Register the functions

# COMMAND ----------
ddls = all_function_ddl(catalog, kyc_schema)
created = []
for ddl in ddls:
    spark.sql(ddl)
    # function name is the token after CREATE OR REPLACE FUNCTION <catalog>.<schema>.<name>(
    name = ddl.split("FUNCTION", 1)[1].split("(", 1)[0].strip().split(".")[-1]
    created.append(name)
    print(f"  registered {catalog}.{kyc_schema}.{name}")

print(f"\nKYC: registered {len(created)} UC functions in {catalog}.{kyc_schema}")

# COMMAND ----------
# MAGIC %md ## Grants (best-effort — schema-level, we own the schema)

# COMMAND ----------
# Grants split by OWNERSHIP, so a failure means the right thing (fail-loud — never a swallowed
# skip printed as success):
#   • _grant_owned — a grant on a schema/table/volume WE created (afc_data_model_setup ran as the
#     deploying identity, so we own them + have MANAGE). It MUST succeed; failures are collected and
#     RAISED at the end. No silent skip.
#   • USE CATALOG is NOT ours to grant — the catalog is the deploying institution's to provision, and we
#     may lack MANAGE on it. We do not fake-grant it; we VERIFY effective access (below) and fail loud
#     with the exact admin action if it is genuinely absent.
_grant_failures: list[str] = []

def _grant_owned(stmt: str) -> None:
    try:
        spark.sql(stmt)
    except Exception as exc:
        _grant_failures.append(f"{stmt} -> {type(exc).__name__}: {exc}")

def _has_use_catalog(principal: str) -> bool:
    """True if `principal` has effective USE CATALOG on the catalog — directly, or via `account users`
    (every service principal is a member), or by holding ALL PRIVILEGES. Read-only check."""
    rows = spark.sql(f"SHOW GRANTS ON CATALOG {catalog}").collect()
    granted = {(r[0], r[1]) for r in rows}  # (Principal, ActionType)
    ok = {"USE CATALOG", "ALL PRIVILEGES"}
    return any(p in (principal, "account users") and a in ok for (p, a) in granted)

_grant_owned(f"GRANT USE SCHEMA ON SCHEMA {catalog}.{kyc_schema} TO `account users`")
_grant_owned(f"GRANT EXECUTE ON SCHEMA {catalog}.{kyc_schema} TO `account users`")
# Trace tables (audit.kyc_otel_spans/kyc_otel_logs/…) are created by MLflow on the app's first span
# export and are OWNED BY THE APP SP — so a human reading the Agent Ledger can't SELECT them by
# default. A SCHEMA-level grant covers those not-yet-created tables too (applies to future tables),
# so devs/analysts can read traces without a per-table grant after each fresh export.
_grant_owned(f"GRANT USE SCHEMA ON SCHEMA {catalog}.audit TO `account users`")
_grant_owned(f"GRANT SELECT ON SCHEMA {catalog}.audit TO `account users`")
# Governance schema (the BWRA table pair, written by the risk_engine module). Firm-wide risk
# assessments the reporting/monitoring/kyc/screening modules and human reviewers read — a schema-level
# SELECT so the assessment of record is readable without a per-table grant. The risk_engine job writes
# as the schema-owning deploy identity (created by afc_data_model_setup).
_grant_owned(f"GRANT USE SCHEMA ON SCHEMA {catalog}.governance TO `account users`")
_grant_owned(f"GRANT SELECT ON SCHEMA {catalog}.governance TO `account users`")

# COMMAND ----------
# MAGIC %md ## Grant the intake app's service principal the UC access it needs
# MAGIC The batch runs as the deploying user, but the live intake app runs as ITS OWN service
# MAGIC principal — which needs UC grants the batch never did: USE on the catalog + the schemas it
# MAGIC reads/writes, SELECT on silver/reference/gold (feature reads + tier read), MODIFY on the two
# MAGIC gold tables it writes live (cdd_records, screening_checks), and EXECUTE on the KYC functions.
# MAGIC The app SP is auto-resolved from the app (or via the `app_service_principal` override widget).
# MAGIC Idempotent, but FAIL-LOUD: grants on objects we own must succeed (we raise on any failure), and
# MAGIC USE CATALOG is granted to the SP here — which needs the institution to have granted our deploying
# MAGIC identity MANAGE on the catalog (the one-time handoff). A missing prerequisite raises with the exact
# MAGIC admin action, never a swallowed skip printed as success.

# COMMAND ----------
dbutils.widgets.text("app_name", "afc-kyc-intake", "Intake app (its SP is resolved automatically)")
dbutils.widgets.text("app_service_principal", "", "Override: app SP client id (blank = auto-resolve from app_name)")
app_name = dbutils.widgets.get("app_name").strip()
app_sp = dbutils.widgets.get("app_service_principal").strip()
# Auto-resolve the app's SP from the app itself (the SP does not exist until the app is created, so it
# can't be a static param). The widget is an override. If the app isn't deployed yet, skip the grants
# with a loud note rather than fail the whole setup — a later re-run (after the app exists) applies them.
if not app_sp and app_name:
    try:
        from databricks.sdk import WorkspaceClient as _WC
        app_sp = (getattr(_WC().apps.get(name=app_name), "service_principal_client_id", None) or "").strip()
        if app_sp:
            print(f"resolved app SP for {app_name}: {app_sp}")
    except Exception as _e:
        print(f"could not resolve app SP for {app_name} ({_e}) — app not deployed yet; "
              f"re-run this setup task after the app exists to apply its grants")
if app_sp:
    sp = f"`{app_sp}`"
    # USE CATALOG for the app SP: the app SP only exists at deploy time, so the INSTITUTION cannot grant
    # it directly (it doesn't know the SP). The handoff instead is: the institution provisions the catalog
    # and grants OUR deploying identity MANAGE on it (one-time) — then WE grant the SP here. So:
    #   1. if the SP already has effective USE CATALOG (direct / via `account users` / ALL PRIVILEGES) → done;
    #   2. else grant it ourselves (works iff we hold MANAGE);
    #   3. if that grant fails → fail loud naming the real missing prerequisite: MANAGE for the deploy identity.
    if not _has_use_catalog(app_sp):
        try:
            spark.sql(f"GRANT USE CATALOG ON CATALOG {catalog} TO {sp}")
        except Exception as exc:
            raise SystemExit(
                f"app SP {app_sp} lacks USE CATALOG on {catalog} and this identity cannot grant it "
                f"({type(exc).__name__}). The institution's one-time catalog handoff is missing: a catalog "
                f"admin must grant the DEPLOYING identity MANAGE (or ownership) on {catalog}, e.g.\n"
                f"    GRANT MANAGE ON CATALOG {catalog} TO `<deploy-principal>`;\n"
                f"then re-run this setup — it will grant the app SP itself. (Alternatively grant USE CATALOG "
                f"to `account users`.) The intake app cannot start without it.")
    # Everything below is on schemas/tables/volumes WE own (afc_data_model_setup created them as this
    # identity) — so these MUST succeed; _grant_owned collects any failure and we raise at the end.
    for sch in ("silver", "reference", kyc_schema):
        _grant_owned(f"GRANT USE SCHEMA ON SCHEMA {catalog}.{sch} TO {sp}")
        _grant_owned(f"GRANT SELECT ON SCHEMA {catalog}.{sch} TO {sp}")
    _grant_owned(f"GRANT EXECUTE ON SCHEMA {catalog}.{kyc_schema} TO {sp}")
    # the gold tables the live app writes (KYC owns them): the decision, its screens, the identity
    # verification from the document parse, the documents metadata row, the purpose-and-nature profile,
    # (corporate lane) the declared beneficial owners + ownership edges, and — for the human review
    # surface — the reviewer's disposition, which is the ONLY way a review is ever closed. Without MODIFY
    # on cdd_dispositions the app returns 500 on every decision and every case stays open.
    for tbl in ("cdd_records", "screening_checks", "customer_identity_verifications", "documents",
                "customer_profiles", "beneficial_owners", "ownership_structures",
                "cdd_dispositions", "cdd_evidence_plans"):
        _grant_owned(f"GRANT MODIFY ON TABLE {catalog}.{kyc_schema}.{tbl} TO {sp}")
    # the documents volume: the app writes the uploaded binary (AMLR Art. 77 copy) + reads it back to parse
    _grant_owned(f"GRANT READ VOLUME, WRITE VOLUME ON VOLUME {catalog}.{kyc_schema}.documents TO {sp}")
    # the artifacts volume: the app downloads afc-agent-framework from it at boot and pip-installs it
    # (Files API, read-only).
    _grant_owned(f"GRANT READ VOLUME ON VOLUME {catalog}.{kyc_schema}.artifacts TO {sp}")
    # MLflow UC-backed tracing (the Agent Ledger's basis): mlflow.set_experiment(trace_location=...)
    # binds the experiment to audit.kyc_otel_* and MLflow creates those trace tables on the app's
    # first span export, then INSERTs spans — running AS the app SP. USE SCHEMA + CREATE TABLE is what
    # the create needs; the SP then OWNS the tables it created, so read/write follow from ownership.
    # SELECT + MODIFY + MANAGE are granted explicitly too so the SP's access to the whole audit schema
    # is self-contained and identical across deployments (not reliant on per-table ownership after a
    # trace-table rebuild), matching what the deployed app runs with.
    _grant_owned(f"GRANT USE SCHEMA ON SCHEMA {catalog}.audit TO {sp}")
    _grant_owned(f"GRANT CREATE TABLE ON SCHEMA {catalog}.audit TO {sp}")
    _grant_owned(f"GRANT SELECT, MODIFY, MANAGE ON SCHEMA {catalog}.audit TO {sp}")
    print(f"Granted intake app SP {app_sp} its UC read/write privileges")
else:
    print("app_service_principal not set — skipping app-SP UC grants (set it when deploying the app)")

# Fail-loud gate (rule 4): every grant above is on an object THIS setup owns, so a failure is a real
# error, never a permission-model choice. Raise with the full list rather than print "complete" over a
# swallowed skip — a false success here strands the app with missing grants it only discovers at runtime.
if _grant_failures:
    raise SystemExit(
        "KYC setup: grants FAILED on objects this setup owns (the app/consumers would break at runtime):\n  "
        + "\n  ".join(_grant_failures))

print("KYC setup complete.")
