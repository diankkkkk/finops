# Databricks notebook source
dbutils.widgets.text('catalog', '')
dbutils.widgets.text('schema', '')
dbutils.widgets.text('source_data_path', '')
catalog = dbutils.widgets.get('catalog')
schema = dbutils.widgets.get('schema')
assert catalog and schema, 'catalog and schema job parameters are required'
volume_path = dbutils.widgets.get('source_data_path').rstrip('/') or f'/Volumes/{catalog}/{schema}/source_data'
dst_schema = f'{catalog}.{schema}'
table_name = 'va_scenarios_cumulative'

# COMMAND ----------

if spark.catalog.tableExists(dst_schema + '.' + table_name):
  spark.sql(f"DELETE FROM {dst_schema}.{table_name}")

# COMMAND ----------

from pyspark.sql.types import StructType, StructField, DoubleType
from pyspark.sql.functions import lit, monotonically_increasing_id, expr, regexp_replace, col

file_list = ['FixedIncome', 'IntlEquity', 'LargeCapEquity', 'Money', 'SmallCapEquity']

for f in file_list:
  file_name = '/' + f + '.csv'
  columns = ['T' + str(n) for n in range(361)]
  schema = StructType([StructField(col, DoubleType(), True) for col in columns])
  data = (spark.read.format('csv').options(header='false').schema(schema).load(volume_path + file_name)
              .withColumn('Portfolio', lit(f))
              .withColumn('rwpath', monotonically_increasing_id() + 1)
              )
  for i in range(1, 361):
    col_name = 'T' + str(i)
    prev_col_name = 'T' + str(i-1)
    data = data.withColumn(col_name, data[col_name] * data[prev_col_name])
  
  # Define the id_vars and value_vars
  id_vars = ["rwpath", "Portfolio"]
  value_vars = [f"T{n}" for n in range(361)]

  # Create the stack expression
  melt_expr = f"stack({len(value_vars)}, " + ", ".join([f"'{col}', {col}" for col in value_vars]) + ") as (Time, cumulativeReturn)"

  # Apply the melt operation
  melted_df = data.selectExpr(*id_vars, melt_expr)

  scn_df = melted_df.withColumn('Month', regexp_replace(col('Time'), 'T', '').cast('integer'))
  scn_df = scn_df.drop('Time')

  scn_df.write.format('delta').mode('append').saveAsTable(dst_schema + '.' + table_name)

