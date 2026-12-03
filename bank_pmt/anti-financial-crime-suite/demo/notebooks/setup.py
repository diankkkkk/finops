# Databricks notebook source
# MAGIC %md
# MAGIC # AFC Demo — onboarding setup
# MAGIC Seeds only the three narrative customers, registers KYC UC functions, and grants the demo app
# MAGIC the least privileges required for current-run execution, governed persistence, and tracing.

# COMMAND ----------
dbutils.widgets.text("catalog", "afc_demo", "Demo catalog")
dbutils.widgets.text("app_name", "afc-demo-onboarding", "Demo app")
dbutils.widgets.text("risk_endpoint", "afc-demo-risk-engine", "Demo risk endpoint")
dbutils.widgets.text("risk_challenger_endpoint", "afc-demo-risk-engine-challenger", "Demo challenger endpoint")
dbutils.widgets.text("bundle_files_path", "", "Synced bundle files root")
dbutils.widgets.text("schema_mode", "multi", "multi | single")
dbutils.widgets.text("demo_schema", "", "single-mode physical schema")
catalog = dbutils.widgets.get("catalog").strip()
import os as _os
_os.environ["SCHEMA_MODE"] = dbutils.widgets.get("schema_mode").strip() or "multi"
_os.environ["DEMO_SCHEMA"] = dbutils.widgets.get("demo_schema").strip()
app_name = dbutils.widgets.get("app_name").strip()
risk_endpoint = dbutils.widgets.get("risk_endpoint").strip()
risk_challenger_endpoint = dbutils.widgets.get("risk_challenger_endpoint").strip()
bundle_files_path = dbutils.widgets.get("bundle_files_path").strip()
if not catalog or not app_name or not risk_endpoint or not risk_challenger_endpoint:
    raise RuntimeError("catalog, app_name, risk_endpoint and risk_challenger_endpoint are required")

# Single-schema mode folds every logical schema into one physical schema. This wrapper rewrites the
# 3-part table/function/volume references in the MERGE/UPDATE/CREATE VOLUME/UC-function DDL below;
# the explicit GRANT list uses fq() directly. No-op in the default multi mode.
from agent_framework.schema import fq, physical_schema, physical_table, is_single, remap_sql
if is_single():
    _orig_spark_sql = spark.sql
    spark.sql = lambda q, *a, **k: _orig_spark_sql(remap_sql(q, catalog), *a, **k)

# COMMAND ----------
# Same framework publication mechanism as the production KYC app.
import glob
import os
import shutil
import subprocess
import tempfile

if not bundle_files_path:
    raise RuntimeError("bundle_files_path is required to publish the shared framework wheel")
spark.sql(f"CREATE VOLUME IF NOT EXISTS {catalog}.gold.artifacts")
workspace_root = f"/Workspace{bundle_files_path}" if not bundle_files_path.startswith("/Workspace") else bundle_files_path
destination_dir = f"/Volumes/{catalog}/{physical_schema('gold')}/{physical_table('gold', 'artifacts')}"
for source, wheel_prefix in (
    (f"{workspace_root}/libs", "afc_agent_framework"),
    (f"{workspace_root}/modules/kyc", "afc_kyc"),
    (f"{workspace_root}/modules/risk_engine", "afc_risk_engine"),
):
    with tempfile.TemporaryDirectory() as directory:
        subprocess.run(["python", "-m", "build", "--wheel", "--outdir", directory, source], check=True)
        wheels = glob.glob(f"{directory}/{wheel_prefix}-*.whl")
        if len(wheels) != 1:
            raise RuntimeError(f"Expected one {wheel_prefix} wheel, found {len(wheels)}")
        for old in glob.glob(f"{destination_dir}/{wheel_prefix}-*.whl"):
            os.remove(old)
        shutil.copyfile(wheels[0], f"{destination_dir}/{os.path.basename(wheels[0])}")

# COMMAND ----------
# Idempotent institution-side integration fixtures. These are prospects because the KYC decision in the
# demo is what completes their onboarding.
spark.sql(f"""
MERGE INTO {catalog}.silver.customers t
USING (SELECT customer_id,customer_type,segment,customer_status,onboarding_date,offboarding_date,tax_id FROM VALUES
 ('CUST-US-4471902','individual','retail_sme','prospect',NULL,NULL,'999-00-8841'),
 ('CUST-US-SKYLER','individual','retail_sme','active',DATE'2024-04-01',NULL,'999-00-8872'),
 ('CUST-US-FLYNN','individual','retail_sme','active',DATE'2024-06-15',NULL,'999-00-8803'),
 ('ORG-US-2207','legal_entity','corporate','prospect',NULL,NULL,'85-4721902'),
 ('ORG-US-0417','legal_entity','corporate','prospect',NULL,NULL,'88-0417041')
 AS s(customer_id,customer_type,segment,customer_status,onboarding_date,offboarding_date,tax_id)) s
ON t.customer_id=s.customer_id
WHEN NOT MATCHED THEN INSERT (customer_id,customer_type,segment,customer_status,onboarding_date,
 offboarding_date,tax_id,created_at,updated_at)
VALUES (s.customer_id,s.customer_type,s.segment,s.customer_status,s.onboarding_date,s.offboarding_date,
 s.tax_id,current_timestamp(),NULL)
""")

spark.sql(f"""
MERGE INTO {catalog}.silver.customers_individuals t
USING (SELECT customer_id,full_name,place_of_birth,date_of_birth,nationalities,national_id_number,residence_address,country_of_residence FROM VALUES
 ('CUST-US-4471902','Walter Hartwell White','Albuquerque, New Mexico, US',DATE'1958-09-07',array('US'),'WHW-584-1902','308 Negra Arroyo Lane, Albuquerque, NM 87104','US'),
 ('CUST-US-SKYLER','Skyler White','Albuquerque, New Mexico, US',DATE'1970-08-11',array('US'),'SW-811-1970','308 Negra Arroyo Lane, Albuquerque, NM 87104','US'),
 ('CUST-US-FLYNN','Walter White Jr. (Flynn)','Albuquerque, New Mexico, US',DATE'1993-07-08',array('US'),'WWJ-708-1993','308 Negra Arroyo Lane, Albuquerque, NM 87104','US')
 AS s(customer_id,full_name,place_of_birth,date_of_birth,nationalities,national_id_number,residence_address,country_of_residence)) s
ON t.customer_id=s.customer_id
WHEN MATCHED THEN UPDATE SET full_name=s.full_name, place_of_birth=s.place_of_birth,
 date_of_birth=s.date_of_birth, nationalities=s.nationalities, national_id_number=s.national_id_number,
 residence_address=s.residence_address, country_of_residence=s.country_of_residence, updated_at=current_timestamp()
WHEN NOT MATCHED THEN INSERT (customer_id,full_name,place_of_birth,date_of_birth,nationalities,special_status,
 national_id_number,residence_address,country_of_residence,created_at,updated_at)
VALUES (s.customer_id,s.full_name,s.place_of_birth,s.date_of_birth,s.nationalities,NULL,s.national_id_number,
 s.residence_address,s.country_of_residence,current_timestamp(),NULL)
""")

spark.sql(f"""
MERGE INTO {catalog}.silver.customers_legal_entities t
USING (SELECT customer_id,legal_name,legal_form,registered_office_address,country_of_creation,registration_number,representatives FROM VALUES
 ('ORG-US-2207','A1A Car Wash LLC','LLC','9516 Snow Heights Circle NE, Albuquerque, NM 87112','US','7022207',array('Walter Hartwell White','Skyler White')),
 ('ORG-US-0417','Blue Sky Trust Inc.','501(c)(3) public charity','1200 Central Avenue SE, Albuquerque, NM 87106','US','88-0417041',array('Walter Hartwell White','Skyler White'))
 AS s(customer_id,legal_name,legal_form,registered_office_address,country_of_creation,registration_number,representatives)) s
ON t.customer_id=s.customer_id
WHEN MATCHED THEN UPDATE SET legal_name=s.legal_name, legal_form=s.legal_form,
 registered_office_address=s.registered_office_address, principal_place_of_business=s.registered_office_address,
 country_of_creation=s.country_of_creation, registration_number=s.registration_number,
 legal_representatives=s.representatives, updated_at=current_timestamp()
WHEN NOT MATCHED THEN INSERT (customer_id,legal_name,legal_form,registered_office_address,
 principal_place_of_business,country_of_creation,registration_number,lei,legal_representatives,
 nominee_shareholders,nominee_directors,ownership_graph,created_at,updated_at)
VALUES (s.customer_id,s.legal_name,s.legal_form,s.registered_office_address,s.registered_office_address,
 s.country_of_creation,s.registration_number,NULL,s.representatives,array(),array(),NULL,current_timestamp(),NULL)
""")

# Rich registry facts for the scripted CDD graph to inspect. A1A has one ownership UBO and a separate
# authorised manager; the charity has controllers but no shareholders (a public charity is not "owned").
spark.sql(f"""
UPDATE {catalog}.silver.customers_legal_entities
SET ownership_graph = parse_json('[{{"owner_name":"Walter Hartwell White","owner_type":"individual","owner_ref":"CUST-US-4471902","owns_ref":"ORG-US-2207","pct":100.0,"control_via_other_means":false,"is_nominee":false}}]'),
    updated_at = current_timestamp()
WHERE customer_id = 'ORG-US-2207'
""")

# A current empty OFAC publication lets a clean sanctions result pin exactly what was screened.
spark.sql(f"""
MERGE INTO {catalog}.silver.sanctions_list_versions t
USING (SELECT 'ofac-demo-2026.08-v1' list_version, 'ofac' list_source) s
ON t.list_version=s.list_version
WHEN NOT MATCHED THEN INSERT (list_version,list_source,published_at,activated_at,effective_from,effective_to)
VALUES (s.list_version,s.list_source,current_timestamp(),current_timestamp(),current_timestamp(),NULL)
""")

# COMMAND ----------
from kyc.functions import all_function_ddl
for ddl in all_function_ddl(catalog, "gold"):
    spark.sql(ddl)
print("Registered demo KYC Unity Catalog functions")

# COMMAND ----------
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import ServingEndpointAccessControlRequest, ServingEndpointPermissionLevel

w = WorkspaceClient()
app = w.apps.get(name=app_name)
app_sp = (app.service_principal_client_id or "").strip()
if not app_sp:
    raise RuntimeError(f"App {app_name} has no service principal")
principal = f"`{app_sp}`"

_WRITABLE_GOLD = ('screening_checks', 'cdd_records', 'cdd_evidence_plans', 'cdd_dispositions',
                  # The embedded monitoring runtime appends the analyst event and advances the alert;
                  # the risk_engine_runtime writer boundary appends the governed online-score row.
                  'alerts', 'customer_risk_profiles')
if is_single():
    # Single physical schema, bank-provisioned: the deploy identity OWNS the objects it just created
    # (so it can grant on them) but has no MANAGE on the schema (so schema-level GRANTs fail). Grant at
    # OBJECT level instead — the app SP already holds USE CATALOG / USE SCHEMA from provisioning. Every
    # logical schema folds into this one physical schema, so a SELECT on each table covers all reads;
    # the writable gold tables plus the trace/investigation/reporting tables also get MODIFY.
    ps = physical_schema('gold')
    fqs = f"{catalog}.{ps}"
    _writable_phys = {physical_table('gold', t) for t in _WRITABLE_GOLD}
    grants = []
    for _row in spark.sql(f"SHOW TABLES IN {fqs}").collect():
        _t = _row['tableName']
        if _row['isTemporary']:
            continue
        grants.append(f"GRANT SELECT ON TABLE {fqs}.`{_t}` TO {principal}")
        if _t in _writable_phys or _t.startswith(('audit_', 'inv_', 'rep_', 'agent_ledger_')):
            grants.append(f"GRANT MODIFY ON TABLE {fqs}.`{_t}` TO {principal}")
    for _row in spark.sql(f"SHOW USER FUNCTIONS IN {fqs}").collect():
        grants.append(f"GRANT EXECUTE ON FUNCTION {_row[0]} TO {principal}")
    for _row in spark.sql(f"SHOW VOLUMES IN {fqs}").collect():
        grants.append(f"GRANT READ VOLUME ON VOLUME {fqs}.`{_row['volume_name']}` TO {principal}")
else:
    grants = [
        f"GRANT USE CATALOG ON CATALOG {catalog} TO {principal}",
        f"GRANT USE SCHEMA ON SCHEMA {fq(catalog, 'silver')} TO {principal}",
        f"GRANT SELECT ON SCHEMA {fq(catalog, 'silver')} TO {principal}",
        f"GRANT USE SCHEMA ON SCHEMA {fq(catalog, 'reference')} TO {principal}",
        f"GRANT SELECT ON SCHEMA {fq(catalog, 'reference')} TO {principal}",
        f"GRANT USE SCHEMA ON SCHEMA {fq(catalog, 'gold')} TO {principal}",
        f"GRANT SELECT ON SCHEMA {fq(catalog, 'gold')} TO {principal}",
        f"GRANT EXECUTE ON SCHEMA {fq(catalog, 'gold')} TO {principal}",
    ] + [f"GRANT MODIFY ON TABLE {fq(catalog, 'gold', t)} TO {principal}" for t in _WRITABLE_GOLD] + [
        f"GRANT USE SCHEMA ON SCHEMA {fq(catalog, 'audit')} TO {principal}",
        f"GRANT CREATE TABLE ON SCHEMA {fq(catalog, 'audit')} TO {principal}",
        f"GRANT SELECT, MODIFY ON SCHEMA {fq(catalog, 'audit')} TO {principal}",
        f"GRANT READ VOLUME ON VOLUME {fq(catalog, 'gold', 'artifacts')} TO {principal}",
    ]
# Issue each grant best-effort and surface the ones that did not apply, rather than aborting the whole
# setup. Object-level grants above are owner-grantable; a residual failure names the exact handoff.
_ungranted = []
for statement in grants:
    try:
        spark.sql(statement)
    except Exception as e:  # noqa: BLE001
        if "PERMISSION_DENIED" in str(e) or "does not have MANAGE" in str(e) or "UNAUTHORIZED_ACCESS" in str(e):
            _ungranted.append(statement)
        else:
            raise
if _ungranted:
    print("WARNING: the deploy identity lacks MANAGE on the shared catalog/schema, so these grants were "
          "NOT applied. If the app service principal was not already granted access at provisioning, a "
          "metastore/schema admin must run them for the app to read the demo:")
    for statement in _ungranted:
        print("  " + statement)

for endpoint_name in (risk_endpoint, risk_challenger_endpoint):
    endpoint = w.serving_endpoints.get(name=endpoint_name)
    endpoint_id = (endpoint.id or "").strip()
    if not endpoint_id:
        raise RuntimeError(f"Serving endpoint {endpoint_name!r} has no immutable endpoint ID")
    w.serving_endpoints.update_permissions(
        serving_endpoint_id=endpoint_id,
        access_control_list=[ServingEndpointAccessControlRequest(
            service_principal_name=app_sp,
            permission_level=ServingEndpointPermissionLevel.CAN_QUERY,
        )],
    )
print(f"AFC Demo setup complete; app SP {app_sp} can execute onboarding")
