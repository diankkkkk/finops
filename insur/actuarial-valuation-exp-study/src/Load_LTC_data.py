# Databricks notebook source
# Builds the LTC experience study tables from the SOA 2000-2016 LTC intercompany text files that
# sit in the source_data volume (source_data/ltc/). Safe to re-run: tables are overwritten and
# the primary keys are dropped before being re-added.
dbutils.widgets.text('catalog', '')
dbutils.widgets.text('schema', '')
dbutils.widgets.text('source_data_path', '')
catalog = dbutils.widgets.get('catalog')
schema = dbutils.widgets.get('schema')
assert catalog and schema, 'catalog and schema job parameters are required'
volume_path = (dbutils.widgets.get('source_data_path').rstrip('/') or f'/Volumes/{catalog}/{schema}/source_data') + '/ltc'
dst_schema = f'`{catalog}`.`{schema}`'

# COMMAND ----------

# Cohort columns that form each table's primary key (all other columns are measures).
tables = {
  'ltc_incidence_w_comment': {
    'file_name': 'SOA_LTC_2000_16_Incidence.txt',
    'primary_key': ['Group_Indicator', 'Gender', 'Issue_Age_Bucket', 'Incurred_Age_Bucket', 'Issue_Year_Bucket',
                    'Policy_Year', 'Marital_Status', 'Premium_Class', 'Underwriting_Type', 'Coverage_Type_Bucket',
                    'Tax_Qualification_Status', 'Inflation_Rider', 'Rate_Increase_Flag', 'Restoration_of_Benefits',
                    'NH_Orig_Daily_Ben_Bucket', 'ALF_Orig_Daily_Ben_Bucket', 'HHC_Orig_Daily_Ben_Bucket',
                    'NH_Ben_Period_Bucket', 'ALF_Ben_Period_Bucket', 'HHC_Ben_Period_Bucket', 'NH_EP_Bucket',
                    'ALF_EP_Bucket', 'HHC_EP_Bucket', 'Region'],
  },
  'ltc_termination_w_comment': {
    'file_name': 'SOA_LTC_2000_16_Termination.txt',
    'primary_key': ['Gender', 'Incurred_Age_Bucket', 'Region', 'Incurred_Year_Bucket', 'Claim_Type',
                    'Diagnosis_Category', 'Claim_Duration'],
  },
}

# COMMAND ----------

for table_name, t in tables.items():
  data = (spark.read.format('csv').options(header='true', inferSchema='true').option('delimiter', '\t')
               .load(f"{volume_path}/{t['file_name']}"))
  table = f'{dst_schema}.{table_name}'
  data.write.format('delta').mode('overwrite').option('overwriteSchema', 'true').saveAsTable(table)

  pk_name = f'{table_name}_pk'
  spark.sql(f'ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {pk_name}')
  for c in t['primary_key']:
    spark.sql(f'ALTER TABLE {table} ALTER COLUMN `{c}` SET NOT NULL')
  spark.sql(f"ALTER TABLE {table} ADD CONSTRAINT {pk_name} PRIMARY KEY ({', '.join(f'`{c}`' for c in t['primary_key'])})")
  print(f'Loaded {table}: {spark.table(table).count()} rows')

