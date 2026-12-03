"""Demo setup
Prepares the schema for the VA valuation demo and checks that every source file the jobs read in place from
`source_data_path` is present (the VA CSVs and the raw LTC experience files used by `src/Load_LTC_data.py`). Safe to re-run: every object is created with `IF NOT EXISTS` and files are overwritten.
The `demo_setup` job runs this script and then the `VA_Valuation` job, which builds the tables.
"""

import argparse
import os
from databricks.sdk.runtime import dbutils
from pyspark.sql import SparkSession

parser = argparse.ArgumentParser()
for name in ['catalog', 'schema', 'source_data_path', 'app_service_principal']:
  parser.add_argument(f'--{name}', default='')
args = parser.parse_args()
spark = SparkSession.builder.getOrCreate()
catalog = args.catalog
schema = args.schema
source_data_path = args.source_data_path.rstrip('/')
app_service_principal = args.app_service_principal
assert catalog and schema, 'catalog and schema job parameters are required'
assert source_data_path, 'source_data_path job parameter is required'

# Files read by the VA_Valuation notebooks in src/
scenario_files = ['FixedIncome.csv', 'IntlEquity.csv', 'LargeCapEquity.csv', 'Money.csv', 'SmallCapEquity.csv']
payoff_files = ['payoff_pol1_pol1000.csv', 'payoff_pol1001_pol2000.csv', 'payoff_pol2001_pol3000.csv',
                'payoff_pol3001_pol4000.csv', 'payoff_pol4001_pol5000.csv', 'payoff_pol5001_pol6000.csv',
                'payoff_pol6001_pol7000.csv', 'payoff_pol7001_pol8000.csv', 'payoff_pol8001_pol9000.csv',
                'payoff_pol9001_pol9550.csv']
# SOA LTC 2000-2016 intercompany experience files, read by src/Load_LTC_data.py
ltc_files = ['ltc/SOA_LTC_2000_16_Incidence.txt', 'ltc/SOA_LTC_2000_16_Termination.txt']
required_files = ['inforce_9550.csv', 'FundMap.csv'] + scenario_files + payoff_files + ltc_files


# The catalog and schema are usually pre-provisioned (e.g. by the FINS Demo Gateway). If setup has to create
# either one, it tags it with CREATED_BY_MARKER so teardown.py drops it again; pre-existing ones are left alone.
CREATED_BY_MARKER = 'Created by actuarial-val demo_setup'
if catalog not in [r[0] for r in spark.sql('SHOW CATALOGS').collect()]:
  spark.sql(f"CREATE CATALOG IF NOT EXISTS `{catalog}` COMMENT '{CREATED_BY_MARKER}'")
if schema not in [r[0] for r in spark.sql(f'SHOW SCHEMAS IN `{catalog}`').collect()]:
  spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{catalog}`.`{schema}` COMMENT '{CREATED_BY_MARKER}'")


missing = [f for f in required_files if not os.path.isfile(f'{source_data_path}/{f}')]
assert not missing, f'Missing source files in {source_data_path}: {missing}'
print(f'All {len(required_files)} source files present in {source_data_path}')




# Let the app's service principal read the demo data (no per-user grants needed).
if app_service_principal:
  try:
    spark.sql(f'GRANT USE CATALOG ON CATALOG `{catalog}` TO `{app_service_principal}`')
  except Exception as e:
    print(f'Could not grant USE CATALOG (catalog owner may need to grant it): {e}')
  try:
    spark.sql(f'GRANT USE SCHEMA, SELECT, READ VOLUME ON SCHEMA `{catalog}`.`{schema}` TO `{app_service_principal}`')
    print(f'Granted read access on {catalog}.{schema} to {app_service_principal}')
  except Exception as e:
    # Without MANAGE on a pre-provisioned schema the grant fails; read access then has to come from the
    # catalog (in go/fins-demo, `account users` already have USE/SELECT/READ VOLUME on the sub-industry catalog).
    print(f'Could not grant on {catalog}.{schema} (schema owner may need to grant it): {e}')
