"""Demo teardown
Deletes the supervisors, Knowledge Assistants and Genie spaces created by `agents.py`, then drops every
table and volume created by `setup.py`, `agents.py` and the `VA_Valuation` job, and revokes the app service
principal's grants. The schema/catalog are dropped only if `setup.py` created them (tagged with its marker
comment); a pre-provisioned schema (e.g. from the FINS Demo Gateway) is kept. Safe to re-run: only existing
objects are removed.
Jobs and the app are bundle resources; remove them with `databricks bundle destroy`.
"""

import argparse
import json
import os
from databricks.sdk import WorkspaceClient
from databricks.sdk.runtime import dbutils
from pyspark.sql import SparkSession

parser = argparse.ArgumentParser()
for name in ['catalog', 'schema', 'name_prefix', 'app_service_principal', 'setup_dir']:
  parser.add_argument(f'--{name}', default='')
args = parser.parse_args()
spark = SparkSession.builder.getOrCreate()

catalog = args.catalog
schema = args.schema
name_prefix = args.name_prefix
app_service_principal = args.app_service_principal
CREATED_BY_MARKER = 'Created by actuarial-val demo_setup'  # must match setup.py
assert catalog and schema and name_prefix, 'catalog, schema and name_prefix job parameters are required'

tables = ['va_inforce', 'va_fund_fee', 'va_payoff_seriatim', 'va_disc_fac', 'va_fund_map', 'va_products',
          'va_scenarios_cumulative', 'va_disc_fac_long', 'va_pv_seriatim', 'va_pv_seriatim_long',
          'ltc_incidence_w_comment', 'ltc_termination_w_comment']
volumes = ['app_config']


api = WorkspaceClient().api_client
spec = json.load(open(os.path.join(args.setup_dir, 'agents', 'agents.json')))

def list_all(path, key):
  items, token = [], None
  while True:
    res = api.do('GET', path, query={'page_token': token} if token else None)
    items += res.get(key, [])
    token = res.get('next_page_token')
    if not token:
      return items

sa_names = {f"{name_prefix}-{sa['display_name']}" for sa in spec['supervisors'].values()}
for sa in list_all('/api/2.1/supervisor-agents', 'supervisor_agents'):
  if sa['display_name'] in sa_names:
    api.do('DELETE', f"/api/2.1/{sa['name']}")
    print(f"Deleted supervisor {sa['display_name']}")

ka_names = {f"{name_prefix}-{ka['display_name']}" for ka in spec['knowledge_assistants'].values()}
for ka in list_all('/api/2.1/knowledge-assistants', 'knowledge_assistants'):
  if ka['display_name'] in ka_names:
    api.do('DELETE', f"/api/2.1/{ka['name']}")
    print(f"Deleted Knowledge Assistant {ka['display_name']}")

genie_titles = {f"{gs['title']} ({name_prefix})" for gs in spec['genie_spaces'].values()}
for gs in list_all('/api/2.0/genie/spaces', 'spaces'):
  if gs['title'] in genie_titles:
    api.do('DELETE', f"/api/2.0/genie/spaces/{gs['space_id']}")
    print(f"Deleted Genie space {gs['title']}")


for t in tables:
  spark.sql(f'DROP TABLE IF EXISTS `{catalog}`.`{schema}`.`{t}`')
  print(f'Dropped {catalog}.{schema}.{t}')

for v in volumes:
  spark.sql(f'DROP VOLUME IF EXISTS `{catalog}`.`{schema}`.`{v}`')
  print(f'Dropped volume {catalog}.{schema}.{v}')


def comment_of(kind, name):
  rows = spark.sql(f'DESCRIBE {kind} EXTENDED {name}').collect()
  return next((r[1] for r in rows if r[0].lower() == 'comment'), None)

catalog_exists = catalog in [r[0] for r in spark.sql('SHOW CATALOGS').collect()]
schema_exists = catalog_exists and schema in [r[0] for r in spark.sql(f'SHOW SCHEMAS IN `{catalog}`').collect()]
drop_catalog = catalog_exists and comment_of('CATALOG', f'`{catalog}`') == CREATED_BY_MARKER
drop_schema = schema_exists and comment_of('SCHEMA', f'`{catalog}`.`{schema}`') == CREATED_BY_MARKER

# Revoke the grants setup.py gave the app service principal on objects that stay behind.
if app_service_principal:
  if schema_exists and not drop_schema:
    try:
      spark.sql(f'REVOKE USE SCHEMA, SELECT, READ VOLUME ON SCHEMA `{catalog}`.`{schema}` FROM `{app_service_principal}`')
      print(f'Revoked {app_service_principal} on {catalog}.{schema}')
    except Exception as e:
      print(f'Could not revoke on {catalog}.{schema} (schema owner may need to revoke it): {e}')
  if catalog_exists and not drop_catalog:
    try:
      spark.sql(f'REVOKE USE CATALOG ON CATALOG `{catalog}` FROM `{app_service_principal}`')
      print(f'Revoked {app_service_principal} on {catalog}')
    except Exception as e:
      print(f'Could not revoke USE CATALOG (catalog owner may need to revoke it): {e}')

if drop_schema:
  spark.sql(f'DROP SCHEMA IF EXISTS `{catalog}`.`{schema}` CASCADE')
  print(f'Dropped schema {catalog}.{schema} (created by setup)')
if drop_catalog:
  spark.sql(f'DROP CATALOG IF EXISTS `{catalog}` CASCADE')
  print(f'Dropped catalog {catalog} (created by setup)')
