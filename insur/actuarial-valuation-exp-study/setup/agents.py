"""Demo agents setup
Creates (or updates) everything behind the app's Data Assistant and Augmented Actuary pages, as defined in
`agents/agents.json`:
1. Checks the Knowledge Assistant documents are in `source_data_path/va_docs` and `source_data_path/ltc_docs`
2. Genie spaces (VA, LTC) from `agents/genie_*.json`, pointed at this demo's catalog/schema
3. Knowledge Assistants over those document folders
4. Multi-agent supervisors combining each Genie space with its Knowledge Assistant
5. Grants for the app service principal, and `app_config/agents.json` so the app can find the resources

Safe to re-run: resources are matched by name and updated in place. Runs after `VA_Valuation` because the
Genie spaces reference the tables it builds.
"""

import argparse
import json
import os
import time
from databricks.sdk import WorkspaceClient
from databricks.sdk.runtime import dbutils
from pyspark.sql import SparkSession

parser = argparse.ArgumentParser()
for name in ['catalog', 'schema', 'source_data_path', 'name_prefix', 'warehouse_id', 'app_service_principal', 'setup_dir']:
  parser.add_argument(f'--{name}', default='')
args = parser.parse_args()
spark = SparkSession.builder.getOrCreate()

catalog = args.catalog
schema = args.schema
source_data_path = args.source_data_path.rstrip('/')
name_prefix = args.name_prefix
warehouse_id = args.warehouse_id
app_service_principal = args.app_service_principal
assert catalog and schema and name_prefix, 'catalog, schema and name_prefix job parameters are required'
assert source_data_path.startswith('/Volumes/'), 'source_data_path must be a Unity Catalog volume path'

w = WorkspaceClient()
api = w.api_client
here = args.setup_dir  # setup/ folder of the deployed bundle
spec = json.load(open(os.path.join(here, 'agents', 'agents.json')))

def prefixed(name):
  return f'{name_prefix}-{name}'

def list_all(path, key):
  items, token = [], None
  while True:
    res = api.do('GET', path, query={'page_token': token} if token else None)
    items += res.get(key, [])
    token = res.get('next_page_token')
    if not token:
      return items


# ---- 1. Knowledge Assistant documents ----


for ka in spec['knowledge_assistants'].values():
  docs_path = f"{source_data_path}/{ka['source']['source_dir']}"
  docs = [f.name for f in dbutils.fs.ls(docs_path)] if os.path.isdir(docs_path) else []
  assert docs, f'No documents found in {docs_path}'
  print(f'{len(docs)} documents in {docs_path}')


# ---- 2. Genie spaces ----


assert warehouse_id, 'warehouse_id job parameter is required'

existing_spaces = {s['title']: s['space_id'] for s in list_all('/api/2.0/genie/spaces', 'spaces')}
genie_ids = {}
for key, gs in spec['genie_spaces'].items():
  title = f"{gs['title']} ({name_prefix})"
  serialized = (open(os.path.join(here, 'agents', gs['template'])).read()
                .replace('__CATALOG__', catalog).replace('__SCHEMA__', schema))
  space = json.loads(serialized)
  # Templates store per-column settings once per table (default_column_config) to stay small; expand them to
  # every column the table actually has, alongside any column-specific entries.
  for table in space.get('data_sources', {}).get('tables', []):
    default = table.pop('default_column_config', None)
    if default:
      explicit = {c['column_name'] for c in table.get('column_configs', [])}
      columns = spark.table('.'.join(f'`{p}`' for p in table['identifier'].split('.'))).columns
      table['column_configs'] = sorted(
        table.get('column_configs', []) + [{'column_name': c, **default} for c in columns if c not in explicit],
        key=lambda c: c['column_name'])
  serialized = json.dumps(space)
  body = {'title': title, 'description': gs['description'], 'warehouse_id': warehouse_id,
          'serialized_space': serialized}
  if title in existing_spaces:
    space_id = existing_spaces[title]
    api.do('PATCH', f'/api/2.0/genie/spaces/{space_id}', body=body)
    print(f'Updated Genie space {title}: {space_id}')
  else:
    space_id = api.do('POST', '/api/2.0/genie/spaces', body=body)['space_id']
    print(f'Created Genie space {title}: {space_id}')
  genie_ids[key] = space_id


# ---- 3. Knowledge Assistants ----


existing_kas = {k['display_name']: k for k in list_all('/api/2.1/knowledge-assistants', 'knowledge_assistants')}
kas = {}
for key, ka in spec['knowledge_assistants'].items():
  display_name = prefixed(ka['display_name'])
  body = {'display_name': display_name, 'description': ka['description'], 'instructions': ka['instructions']}
  if display_name in existing_kas:
    res = api.do('PATCH', f"/api/2.1/{existing_kas[display_name]['name']}",
                 query={'update_mask': 'description,instructions'}, body=body)
    print(f'Updated Knowledge Assistant {display_name}')
  else:
    res = api.do('POST', '/api/2.1/knowledge-assistants', body=body)
    print(f'Created Knowledge Assistant {display_name}')
  kas[key] = res

  src = ka['source']
  sources = {s['display_name'] for s in list_all(f"/api/2.1/{res['name']}/knowledge-sources", 'knowledge_sources')}
  if src['display_name'] not in sources:
    api.do('POST', f"/api/2.1/{res['name']}/knowledge-sources", body={
      'display_name': src['display_name'], 'description': src['description'], 'source_type': 'files',
      'files': {'path': f"{source_data_path}/{src['source_dir']}/"}})
    print(f"  Added knowledge source {src['display_name']}")
  api.do('POST', f"/api/2.1/{res['name']}/knowledge-sources:sync")


# ---- 4. Multi-agent supervisors ----


existing_sas = {s['display_name']: s for s in list_all('/api/2.1/supervisor-agents', 'supervisor_agents')}
supervisors = {}
for key, sa in spec['supervisors'].items():
  display_name = prefixed(sa['display_name'])
  body = {'display_name': display_name, 'description': sa['description']}
  if display_name in existing_sas:
    res = api.do('PATCH', f"/api/2.1/{existing_sas[display_name]['name']}",
                 query={'update_mask': 'description'}, body=body)
    print(f'Updated supervisor {display_name}')
  else:
    res = api.do('POST', '/api/2.1/supervisor-agents', body=body)
    print(f'Created supervisor {display_name}')

  tools = {t['tool_id']: t for t in list_all(f"/api/2.1/{res['name']}/tools", 'tools')}
  for tool in sa['tools']:
    tool_body = {'tool_type': tool['tool_type'], 'description': tool['description']}
    if tool['tool_type'] == 'genie_space':
      tool_body['genie_space'] = {'id': genie_ids[tool['ref']]}
    else:
      tool_body['knowledge_assistant'] = {'knowledge_assistant_id': kas[tool['ref']]['knowledge_assistant_id']}
    if tool['tool_id'] in tools:
      api.do('PATCH', f"/api/2.1/{tools[tool['tool_id']]['name']}",
             query={'update_mask': ','.join(k for k in tool_body if k != 'tool_type')}, body=tool_body)
    else:
      api.do('POST', f"/api/2.1/{res['name']}/tools", query={'tool_id': tool['tool_id']}, body=tool_body)
    print(f"  Tool {tool['tool_id']} -> {tool['tool_type']}")
  supervisors[key] = res

# The serving endpoint is provisioned asynchronously; wait for its name.
for key, res in supervisors.items():
  for _ in range(60):
    res = api.do('GET', f"/api/2.1/{res['name']}")
    if res.get('endpoint_name'):
      break
    time.sleep(20)
  assert res.get('endpoint_name'), f"Supervisor {res['display_name']} has no serving endpoint yet"
  supervisors[key] = res
  print(f"Supervisor {res['display_name']} endpoint: {res['endpoint_name']}")


# ---- 5. App access and config ----


if app_service_principal:
  def grant(path, level):
    api.do('PATCH', path, body={'access_control_list': [
      {'service_principal_name': app_service_principal, 'permission_level': level}]})

  grant(f'/api/2.0/permissions/sql/warehouses/{warehouse_id}', 'CAN_USE')
  for space_id in genie_ids.values():
    grant(f'/api/2.0/permissions/genie/{space_id}', 'CAN_RUN')
  for ka in kas.values():
    grant(f"/api/2.0/permissions/knowledge-assistants/{ka['knowledge_assistant_id']}", 'CAN_QUERY')
  for sa in supervisors.values():
    grant(f"/api/2.0/permissions/supervisor-agents/{sa['supervisor_agent_id']}", 'CAN_QUERY')
  print(f'Granted the app service principal {app_service_principal} access to the warehouse, Genie spaces, '
        'Knowledge Assistants and supervisors')

spark.sql(f'CREATE VOLUME IF NOT EXISTS `{catalog}`.`{schema}`.app_config')
app_config = {
  'genie_space_ids': genie_ids,
  'mas_endpoints': {key: sa['endpoint_name'] for key, sa in supervisors.items()},
}
with open(f'/Volumes/{catalog}/{schema}/app_config/agents.json', 'w') as f:
  json.dump(app_config, f, indent=2)
print(json.dumps(app_config, indent=2))
